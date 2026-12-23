"""Parse Zensus Regionaltabellen (P2/P4) into Gemeinde- and Kreis-level control tables.

Source file: Regionaltabelle_Bildung_Erwerbstaetigkeit.xlsx
Three CSV-sheets are parsed:
  - CSV-Erwerbsstatus         -> erwerbsstatus.parquet
  - CSV-Hoechster_Schulabschluss -> schulabschluss.parquet
  - CSV-Hoechster_berufl_Abschluss -> berufl_abschluss.parquet

Each Gemeinde output table contains only Gemeinde-level rows (Regionalebene == 'Gemeinde'),
identified by 12-digit ARS key. Suppressed values ('/' in the source) become NaN.

Each Kreis output table contains only Kreis-level rows (Regionalebene contains
'Stadtkreis/kreisfreie Stadt/Landkreis'), identified by a 5-digit ARS prefix.
All 400 Kreise are there. Erwerbsstatus is complete, the Bildung tables have a few suppressed
values in fine categories.

Optional fill (--fill harmonize): suppressed Gemeinde values get what the published ones leave
of their Kreis. Published values stay, apart from the rounding differences between the two levels.
An is_estimated bool column flags rows where the total or a main category was suppressed.

These tables are NOT pipeline stages — they are Gemeinde-level, not grid cells.
They serve as PopulationSim (eqasim) Gemeinde-level controls, not as inputs to
the grid harmonization pipeline.

Coverage note:
  - Erwerbsstatus universe: residents of all ages by employment status (80,777,360 total)
  - Schulabschluss universe: persons 15+ by highest school qualification (69,439,520 total)
  - Berufl. Abschluss universe: persons 15+ by highest vocational qualification (same total)
"""
from __future__ import annotations

import warnings
from pathlib import Path

import numpy as np
import pandas as pd

from cleancensus.logsetup import get_logger

log = get_logger("gemeinde-controls")


# --- Category code -> label maps -------------------------------------------
# These are derived from the named sheets in the Excel workbook.

# Erwerbsstatus (ERWERBSTAT_KURZ_STP)
# Total code: ERWERBSTAT_KURZ_STP (no suffix)
# Category codes correspond to the suffix after __ in the column name
ERWERBSSTATUS_CATS = {
    "Insgesamt": "ERWERBSTAT_KURZ_STP",           # Personen aller Altersgruppen
    "Erwerbspersonen": "ERWERBSTAT_KURZ_STP__1",   # Erwerbspersonen gesamt
    "Erwerbstaetige": "ERWERBSTAT_KURZ_STP__11",   # Erwerbstätige
    "Erwerbslose": "ERWERBSTAT_KURZ_STP__12",      # Erwerbslose (ILO)
    "Nichterwerbspersonen": "ERWERBSTAT_KURZ_STP__2",  # Nichterwerbspersonen
}
# Including gender breakdowns
ERWERBSSTATUS_ALL_CATS = [
    "ERWERBSTAT_KURZ_STP",       # Insgesamt
    "ERWERBSTAT_KURZ_STP__M",    # Männlich
    "ERWERBSTAT_KURZ_STP__W",    # Weiblich
    "ERWERBSTAT_KURZ_STP__1",    # Erwerbspersonen gesamt
    "ERWERBSTAT_KURZ_STP__1_M",  # EP männlich
    "ERWERBSTAT_KURZ_STP__1_W",  # EP weiblich
    "ERWERBSTAT_KURZ_STP__11",   # Erwerbstätige
    "ERWERBSTAT_KURZ_STP__11_M", # ET männlich
    "ERWERBSTAT_KURZ_STP__11_W", # ET weiblich
    "ERWERBSTAT_KURZ_STP__12",   # Erwerbslose
    "ERWERBSTAT_KURZ_STP__12_M", # EL männlich
    "ERWERBSTAT_KURZ_STP__12_W", # EL weiblich
    "ERWERBSTAT_KURZ_STP__2",    # Nichterwerbspersonen
    "ERWERBSTAT_KURZ_STP__2_M",  # NEP männlich
    "ERWERBSTAT_KURZ_STP__2_W",  # NEP weiblich
]

# Schulabschluss (SCHULABS_STP)
SCHULABSCHLUSS_CATS = {
    "Insgesamt": "SCHULABS_STP",        # 15+ Personen
    "InAusbildung": "SCHULABS_STP__1",  # noch in schulischer Ausbildung
    "MitAbschluss": "SCHULABS_STP__2",  # mit allgemeinbildendem Schulabschluss
    "Hauptschule": "SCHULABS_STP__21",  # Haupt-/Volksschulabschluss
    "Polytechnisch": "SCHULABS_STP__22",  # Abschluss POS (DDR)
    "Realschule": "SCHULABS_STP__23",   # Realschule / Mittlere Reife
    "Abitur": "SCHULABS_STP__24",       # Fachhochschul- oder Hochschulreife
    "OhneAbschluss": "SCHULABS_STP__3", # ohne allgemeinbildenden Schulabschluss
}

# Berufl. Abschluss (BERUFABS_AUSF_STP)
BERUFL_ABSCHLUSS_CATS = {
    "Insgesamt": "BERUFABS_AUSF_STP",        # 15+ Personen
    "MitBerufsabs": "BERUFABS_AUSF_STP__1",  # mit beruflichem Bildungsabschluss
    "Lehre": "BERUFABS_AUSF_STP__11",        # Lehre / duales System
    "Fachschule": "BERUFABS_AUSF_STP__12",   # Fachschulabschluss (West)
    "FachschuleDDR": "BERUFABS_AUSF_STP__13",  # Fachschulabschluss DDR
    "Bachelor": "BERUFABS_AUSF_STP__14",     # Bachelor
    "Master": "BERUFABS_AUSF_STP__15",       # Master
    "Diplom": "BERUFABS_AUSF_STP__16",       # Diplom
    "Promotion": "BERUFABS_AUSF_STP__17",    # Promotion
    "OhneBerufsabs": "BERUFABS_AUSF_STP__2", # ohne beruflichen Bildungsabschluss
}

# Sheets to parse: logical_name -> (sheet_name, suppression_marker)
DEFAULT_SHEETS = {
    "erwerbsstatus": "CSV-Erwerbsstatus",
    "schulabschluss": "CSV-Hoechster_Schulabschluss",
    "berufl_abschluss": "CSV-Hoechster_berufl_Abschluss",
}

SUPPRESSION_MARKERS = {"/", "-", "–", "—", "x", "X", "."}

# The Regionaltabellen use '/' as the suppression marker.

# Regionalebene value for Kreis/Stadtkreis rows (contains this substring)
_KREIS_EBENE_SUBSTR = "Stadtkreis/kreisfreie Stadt/Landkreis"


def _parse_sheet(
    xlsx_path: Path,
    sheet_name: str,
    *,
    dtype_str_cols: tuple[str, ...] = ("_RS",),
) -> pd.DataFrame:
    """Parse a single CSV-sheet from the Regionaltabellen workbook.

    Returns a tidy DataFrame with:
    - ARS column ('_RS') zero-padded to 12 characters
    - 'Name' and 'Regionalebene' preserved
    - All data columns coerced to float64; suppression markers -> NaN
    """
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        df = pd.read_excel(
            xlsx_path,
            sheet_name=sheet_name,
            header=0,
            dtype={col: str for col in dtype_str_cols},
        )

    # Zero-pad ARS to 12 digits (pandas reads numeric columns dropping leading zeros)
    if "_RS" in df.columns:
        df["_RS"] = df["_RS"].astype(str).str.strip().str.zfill(12)

    # Coerce data columns to numeric, suppression -> NaN
    meta_cols = {"Berichtszeitpunkt", "_RS", "Name", "Regionalebene"}
    data_cols = [c for c in df.columns if c not in meta_cols]
    for col in data_cols:
        df[col] = pd.to_numeric(df[col], errors="coerce")

    return df


def build_gemeinde_controls(
    xlsx_path: Path | str,
    sheets: dict[str, str] | None = None,
) -> dict[str, pd.DataFrame]:
    """Parse each CSV-sheet into a tidy Gemeinde-only DataFrame.

    Args:
        xlsx_path: Path to Regionaltabelle_Bildung_Erwerbstaetigkeit.xlsx
        sheets: Override sheet mapping {logical_name: sheet_name}.
                Defaults to DEFAULT_SHEETS (erwerbsstatus, schulabschluss, berufl_abschluss).

    Returns:
        dict mapping logical name -> DataFrame with columns:
          ARS (str, 12-digit), Name (str), + all data columns (float64, NaN for suppressed).
          Rows = Gemeinde-level only (Regionalebene == 'Gemeinde').
    """
    xlsx_path = Path(xlsx_path)
    if sheets is None:
        sheets = DEFAULT_SHEETS

    result: dict[str, pd.DataFrame] = {}
    for logical_name, sheet_name in sheets.items():
        df = _parse_sheet(xlsx_path, sheet_name)

        # Keep Gemeinde rows only
        gem = df[df["Regionalebene"] == "Gemeinde"].copy()
        gem = gem.reset_index(drop=True)

        # Rename _RS to ARS and drop non-essential meta columns
        gem = gem.rename(columns={"_RS": "ARS"})
        drop_cols = {"Berichtszeitpunkt", "Regionalebene"}
        gem = gem.drop(columns=[c for c in drop_cols if c in gem.columns])

        result[logical_name] = gem

    return result


def build_kreis_controls(
    xlsx_path: Path | str,
    sheets: dict[str, str] | None = None,
) -> dict[str, pd.DataFrame]:
    """Parse each CSV-sheet into a tidy Kreis-only DataFrame.

    All 400 Kreise are there; a few fine categories of the Bildung tables are suppressed (NaN).
    The ARS key for Kreis rows is 5 digits (Land 2 + RB 1 + Kreis 2), zero-padded to 12
    then truncated to 5 for use as a join key.

    Args:
        xlsx_path: Path to Regionaltabelle_Bildung_Erwerbstaetigkeit.xlsx
        sheets: Override sheet mapping {logical_name: sheet_name}.

    Returns:
        dict mapping logical name -> DataFrame with columns:
          ARS_kreis (str, 5-digit), Name (str), + all data columns (float64, NaN for suppressed).
    """
    xlsx_path = Path(xlsx_path)
    if sheets is None:
        sheets = DEFAULT_SHEETS

    result: dict[str, pd.DataFrame] = {}
    for logical_name, sheet_name in sheets.items():
        df = _parse_sheet(xlsx_path, sheet_name)

        # Keep Kreis rows: Regionalebene contains the Kreis-level label
        kreis = df[df["Regionalebene"] == _KREIS_EBENE_SUBSTR].copy()
        kreis = kreis.reset_index(drop=True)

        # Rename _RS -> ARS_kreis.
        # After _parse_sheet zero-pads to 12, a 5-digit Kreis code "01001" becomes
        # "000000001001". Take the last 5 chars to recover the original 5-digit code.
        # This is consistent with how Gemeinde rows encode the Kreis: their first 5
        # chars of the 12-digit ARS are the Kreis code (e.g. "010010000000"[:5]="01001").
        kreis = kreis.rename(columns={"_RS": "ARS_kreis"})
        kreis["ARS_kreis"] = kreis["ARS_kreis"].str[-5:]

        drop_cols = {"Berichtszeitpunkt", "Regionalebene"}
        kreis = kreis.drop(columns=[c for c in drop_cols if c in kreis.columns])

        result[logical_name] = kreis

    return result


def _load_gemeinde_population(bevoelkerung_xlsx: Path) -> pd.Series:
    """Load Gemeinde Einwohnerzahl (EWZ) from Regionaltabelle_Bevoelkerung.xlsx.

    Returns a Series indexed by 12-digit ARS string.
    """
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        df = pd.read_excel(
            bevoelkerung_xlsx,
            sheet_name="CSV-Einwohnerzahl",
            header=0,
            dtype={"_RS": str},
        )

    df["_RS"] = df["_RS"].astype(str).str.strip().str.zfill(12)
    gem = df[df["Regionalebene"] == "Gemeinde"].copy()
    ewz = pd.to_numeric(gem["EWZ"], errors="coerce").fillna(0.0)
    return pd.Series(ewz.values, index=gem["_RS"].values, name="EWZ")


def complete_kreis(kreis_df: pd.DataFrame, total_col: str, cat_cols: list[str]) -> pd.DataFrame:
    """Fill suppressed categories of a Kreis with what the published ones leave of its total.

    Several gaps in one Kreis share that remainder like the Kreise without gaps do.
    """
    out = kreis_df.copy()
    cats = out[cat_cols]
    gaps = cats.isna()
    if not gaps.any(axis=None) or total_col not in out.columns:
        return out
    rest = (out[total_col] - cats.sum(axis=1)).clip(lower=0.0)
    usual = cats[~gaps.any(axis=1)].sum()
    if usual.sum() <= 0:
        usual[:] = 1.0
    weight = gaps * usual
    share = weight.div(weight.sum(axis=1).replace(0.0, np.nan), axis=0)
    share = share.where(share.notna(), gaps.div(gaps.sum(axis=1).clip(lower=1), axis=0))
    out[cat_cols] = cats.where(~gaps, share.mul(rest, axis=0))
    return out


def _spread(rows: np.ndarray, cols: np.ndarray, gaps: np.ndarray) -> np.ndarray:
    """Values for the cells in ``gaps`` that add up to ``cols`` and, as far as possible, to ``rows``.

    Published values are rounded, so the two can contradict each other by a few persons. The
    column sums win.
    """
    cols = np.where(gaps.any(axis=0), cols, 0.0)
    if cols.sum() <= 0:
        return np.zeros(gaps.shape)
    # A row without anything left can still have to take a rounding difference.
    rows = np.where(gaps.any(axis=1), np.maximum(rows, 1e-9 * cols.sum()), 0.0)
    rows = rows * cols.sum() / rows.sum()
    x = gaps * cols
    for _ in range(500):
        sums = x.sum(axis=1)
        if np.abs(sums - rows).max() < 1e-6:
            break
        x *= np.divide(rows, sums, out=np.zeros_like(rows), where=sums > 0)[:, None]
        sums = x.sum(axis=0)
        x *= np.divide(cols, sums, out=np.zeros_like(cols), where=sums > 0)
    return x


def fill_gemeinde_harmonize(
    gemeinde_df: pd.DataFrame,
    kreis_df: pd.DataFrame,
    *,
    table_name: str,
    total_col: str,
    cat_cols: list[str],
    ewz: pd.Series,
) -> pd.DataFrame:
    """Fill suppressed Gemeinde values with what the published ones leave of their Kreis.

    Per Kreis:
    1. A missing total gets a share of (Kreis total - published totals), by population.
    2. Missing categories get what the published ones leave of the Kreis category and of the
       Gemeinde total (IPF over the missing cells only).
    3. Where the sum still misses the published Kreis value, the category is scaled to it. These
       are the rounding differences of the published tables.

    Args:
        gemeinde_df: Gemeinde table with ARS (12-digit), Name, total_col, cat_cols.
                     NaN = suppressed.
        kreis_df: Kreis table with ARS_kreis (5-digit), total_col, cat_cols (same names).
        table_name: Logical name for logging.
        total_col: Name of the total/Insgesamt column.
        cat_cols: Categories that add up to total_col.
        ewz: Series indexed by 12-digit ARS with Gemeinde Einwohnerzahl.

    Returns:
        Copy of gemeinde_df without gaps in total_col and cat_cols, with is_estimated added
        (True where any of these values was suppressed).
    """
    gem = gemeinde_df.copy().reset_index(drop=True)
    cat_cols = [c for c in cat_cols if c in kreis_df.columns]
    estimated = gem[[total_col, *cat_cols]].isna().any(axis=1).to_numpy()

    published = kreis_df.set_index("ARS_kreis")
    kreis = complete_kreis(published, total_col, cat_cols)
    people = ewz.reindex(gem["ARS"]).fillna(0.0).to_numpy(float)
    totals = gem[total_col].to_numpy(float, copy=True)
    values = gem[cat_cols].to_numpy(float, copy=True)

    max_scale = 0.0
    for key, idx in gem.groupby(gem["ARS"].str[:5]).indices.items():
        if key not in kreis.index:
            raise ValueError(f"[{table_name}] no Kreis row for {key}")
        target = kreis.loc[key, cat_cols].to_numpy(float)
        total = float(kreis.loc[key, total_col])
        v, t = values[idx], totals[idx]
        gaps, known = np.isnan(v), np.nansum(v, axis=1)

        no_total = np.isnan(t)
        if no_total.any():
            w = people[idx] * no_total
            w = w if w.sum() > 0 else no_total.astype(float)
            t[no_total] = (max(0.0, total - np.nansum(t)) * w / w.sum())[no_total]
            t = np.maximum(t, np.where(no_total, known, 0.0))
        if gaps.any():
            v = np.where(gaps, _spread(np.maximum(t - known, 0.0),
                                       np.maximum(target - np.nansum(v, axis=0), 0.0), gaps), v)

        sums = v.sum(axis=0)
        off = (np.abs(sums - target) >= 0.5) & (sums > 0) & published.loc[key, cat_cols].notna().to_numpy()
        if off.any():
            scale = np.where(off, target / np.where(sums > 0, sums, 1.0), 1.0)
            max_scale = max(max_scale, float(np.abs(sums - target)[off].max()))
            v = v * scale
        values[idx], totals[idx] = v, t

    gem[total_col] = totals
    gem[cat_cols] = values
    gem["is_estimated"] = estimated

    est_pop, total_pop = people[estimated].sum(), people.sum()
    log.info(
        f"[{table_name}] estimated Gemeinden: "
        f"{int(estimated.sum()):,}/{len(gem):,} | pop share: {100.0 * est_pop / max(total_pop, 1.0):.1f}% | "
        f"largest rounding difference between Gemeinden and Kreis: {max_scale:.0f} persons"
    )
    return gem


# Per table the groups of categories that add up to a total, as (total, [categories]), in the order
# in which the fill completes them: a total is filled as a category of an earlier group. Erwerbsstatus:
# total = __11 + __12 + __2 = __1 + __2, Schulabschluss: total = __1 + __2 + __3 and __2 = __21 + ... + __24,
# Berufl. Abschluss: total = __1 + __2 and __1 = __11 + ... + __17. All: total = _M + _W.
_TABLE_PARTITION_GROUPS: dict[str, list[tuple[str, list[str]]]] = {
    "erwerbsstatus": [
        # Main coarse partition: ET + EL + NEP = total
        ("ERWERBSTAT_KURZ_STP",
         ["ERWERBSTAT_KURZ_STP__11", "ERWERBSTAT_KURZ_STP__12", "ERWERBSTAT_KURZ_STP__2"]),
        # Gender: M + W = total
        ("ERWERBSTAT_KURZ_STP",
         ["ERWERBSTAT_KURZ_STP__M", "ERWERBSTAT_KURZ_STP__W"]),
        # EP + NEP = total
        ("ERWERBSTAT_KURZ_STP",
         ["ERWERBSTAT_KURZ_STP__1", "ERWERBSTAT_KURZ_STP__2"]),
        # Gender sub-partitions (within sub-totals)
        ("ERWERBSTAT_KURZ_STP__1",
         ["ERWERBSTAT_KURZ_STP__1_M", "ERWERBSTAT_KURZ_STP__1_W"]),
        ("ERWERBSTAT_KURZ_STP__11",
         ["ERWERBSTAT_KURZ_STP__11_M", "ERWERBSTAT_KURZ_STP__11_W"]),
        ("ERWERBSTAT_KURZ_STP__12",
         ["ERWERBSTAT_KURZ_STP__12_M", "ERWERBSTAT_KURZ_STP__12_W"]),
        ("ERWERBSTAT_KURZ_STP__2",
         ["ERWERBSTAT_KURZ_STP__2_M", "ERWERBSTAT_KURZ_STP__2_W"]),
    ],
    "schulabschluss": [
        # Main partition: InAusb + MitAbschluss + OhneAbschluss = total
        ("SCHULABS_STP",
         ["SCHULABS_STP__1", "SCHULABS_STP__2", "SCHULABS_STP__3"]),
        # Gender: M + W = total
        ("SCHULABS_STP",
         ["SCHULABS_STP__M", "SCHULABS_STP__W"]),
        # Sub-partition within MitAbschluss: Haupt + POS + Real + Abitur = __2
        ("SCHULABS_STP__2",
         ["SCHULABS_STP__21", "SCHULABS_STP__22", "SCHULABS_STP__23", "SCHULABS_STP__24"]),
        # Gender within sub-groups
        ("SCHULABS_STP__1",
         ["SCHULABS_STP__1_M", "SCHULABS_STP__1_W"]),
        ("SCHULABS_STP__2",
         ["SCHULABS_STP__2_M", "SCHULABS_STP__2_W"]),
        ("SCHULABS_STP__21",
         ["SCHULABS_STP__21_M", "SCHULABS_STP__21_W"]),
        ("SCHULABS_STP__22",
         ["SCHULABS_STP__22_M", "SCHULABS_STP__22_W"]),
        ("SCHULABS_STP__23",
         ["SCHULABS_STP__23_M", "SCHULABS_STP__23_W"]),
        ("SCHULABS_STP__24",
         ["SCHULABS_STP__24_M", "SCHULABS_STP__24_W"]),
        ("SCHULABS_STP__3",
         ["SCHULABS_STP__3_M", "SCHULABS_STP__3_W"]),
    ],
    "berufl_abschluss": [
        # Main partition: MitBerufsabs + OhneBerufsabs = total (0 Kreis NaN)
        ("BERUFABS_AUSF_STP",
         ["BERUFABS_AUSF_STP__1", "BERUFABS_AUSF_STP__2"]),
        # Gender: M + W = total
        ("BERUFABS_AUSF_STP",
         ["BERUFABS_AUSF_STP__M", "BERUFABS_AUSF_STP__W"]),
        # Sub-partition within MitBerufsabs (leaf cats, may have Kreis NaN for __13)
        ("BERUFABS_AUSF_STP__1",
         ["BERUFABS_AUSF_STP__11", "BERUFABS_AUSF_STP__12", "BERUFABS_AUSF_STP__13",
          "BERUFABS_AUSF_STP__14", "BERUFABS_AUSF_STP__15", "BERUFABS_AUSF_STP__16",
          "BERUFABS_AUSF_STP__17"]),
        # Gender within sub-groups
        ("BERUFABS_AUSF_STP__1",
         ["BERUFABS_AUSF_STP__1_M", "BERUFABS_AUSF_STP__1_W"]),
        ("BERUFABS_AUSF_STP__11",
         ["BERUFABS_AUSF_STP__11_M", "BERUFABS_AUSF_STP__11_W"]),
        ("BERUFABS_AUSF_STP__12",
         ["BERUFABS_AUSF_STP__12_M", "BERUFABS_AUSF_STP__12_W"]),
        ("BERUFABS_AUSF_STP__13",
         ["BERUFABS_AUSF_STP__13_M", "BERUFABS_AUSF_STP__13_W"]),
        ("BERUFABS_AUSF_STP__14",
         ["BERUFABS_AUSF_STP__14_M", "BERUFABS_AUSF_STP__14_W"]),
        ("BERUFABS_AUSF_STP__15",
         ["BERUFABS_AUSF_STP__15_M", "BERUFABS_AUSF_STP__15_W"]),
        ("BERUFABS_AUSF_STP__16",
         ["BERUFABS_AUSF_STP__16_M", "BERUFABS_AUSF_STP__16_W"]),
        ("BERUFABS_AUSF_STP__17",
         ["BERUFABS_AUSF_STP__17_M", "BERUFABS_AUSF_STP__17_W"]),
        ("BERUFABS_AUSF_STP__2",
         ["BERUFABS_AUSF_STP__2_M", "BERUFABS_AUSF_STP__2_W"]),
    ],
}


def fill_table(name: str, df: pd.DataFrame, kreis_df: pd.DataFrame, ewz: pd.Series) -> pd.DataFrame:
    """Complete a Gemeinde table group by group. ``is_estimated`` refers to the first group, the
    main categories."""
    kreis = kreis_df.copy()
    out, estimated = df, None
    for i, (total_col, cats) in enumerate(_TABLE_PARTITION_GROUPS.get(name, [])):
        cats = [c for c in cats if c in df.columns]
        if not cats or total_col not in df.columns:
            continue
        # A total of this group may be a category that an earlier group completed.
        this = kreis_df.assign(**{total_col: kreis[total_col]})
        out = fill_gemeinde_harmonize(out, this, table_name=f"{name}[{i}]",
                                      total_col=total_col, cat_cols=cats, ewz=ewz)
        kreis = complete_kreis(kreis, total_col, cats)
        estimated = out["is_estimated"] if estimated is None else estimated
    return out if estimated is None else out.assign(is_estimated=estimated)


def run_gemeinde_controls(cfg, *, fill: str = "none") -> None:
    """Parse Regionaltabellen and write one parquet per table.

    Output directory: cfg.outputs_dir / "gemeinde_controls"/
    Files: erwerbsstatus.parquet, schulabschluss.parquet, berufl_abschluss.parquet
           kreis_erwerbsstatus.parquet, kreis_schulabschluss.parquet,
           kreis_berufl_abschluss.parquet

    The xlsx_path is resolved as:
    1. cfg.regionaltabellen_xlsx if set (explicit TOML override)
    2. data/raw/regionaltabellen/Regionaltabelle_Bildung_Erwerbstaetigkeit.xlsx
       (sibling of inputs_dir)

    Args:
        cfg: Config instance (cleancensus.config.Config).
        fill: "none" (default) — Gemeinde parquets keep NaN for suppressed cells.
              "harmonize" — fill suppressed cells using Kreis-level harmonization.
    """
    if fill not in ("none", "harmonize"):
        raise ValueError(f"[gemeinde-controls] fill must be 'none' or 'harmonize', got {fill!r}")

    # Resolve path
    xlsx_path = getattr(cfg, "regionaltabellen_xlsx", None)
    if xlsx_path is None:
        xlsx_path = (
            cfg.inputs_dir.parent / "raw" / "regionaltabellen"
            / "Regionaltabelle_Bildung_Erwerbstaetigkeit.xlsx"
        )
    xlsx_path = Path(xlsx_path)
    if not xlsx_path.exists():
        raise FileNotFoundError(
            f"[gemeinde-controls] Regionaltabelle not found at {xlsx_path}. "
            "Download from the Zensus 2022 portal and place it under "
            "data/raw/regionaltabellen/ (or set regionaltabellen_xlsx in your config)."
        )

    out_dir = cfg.outputs_dir / "gemeinde_controls"
    out_dir.mkdir(parents=True, exist_ok=True)

    # --- Parse Gemeinde tables ---
    tables = build_gemeinde_controls(xlsx_path)

    # --- Parse Kreis tables (always written) ---
    kreis_tables = build_kreis_controls(xlsx_path)

    # Write Kreis tables
    for name, df in kreis_tables.items():
        out_path = out_dir / f"kreis_{name}.parquet"
        df.to_parquet(out_path, index=False)
        data_cols = [c for c in df.columns if c not in ("ARS_kreis", "Name")]
        nan_count = int(df[data_cols].isna().sum().sum())
        n_cells = len(df) * len(data_cols)
        log.info(
            f"kreis_{name}: "
            f"{len(df):,} Kreise | suppressed {nan_count}/{n_cells} "
            f"({100.0 * nan_count / max(n_cells, 1):.1f}%) | "
            f"wrote {out_path}"
        )

    # --- Optional fill ---
    ewz: pd.Series | None = None
    if fill == "harmonize":
        bev_path = (
            cfg.inputs_dir.parent / "raw" / "regionaltabellen"
            / "Regionaltabelle_Bevoelkerung.xlsx"
        )
        bev_path = Path(bev_path)
        if not bev_path.exists():
            raise FileNotFoundError(
                f"[gemeinde-controls] Bevoelkerung file not found at {bev_path}. "
                "Required for fill=harmonize. Download from Zensus 2022 portal."
            )
        log.info(f"loading Gemeinde population from {bev_path.name} ...")
        ewz = _load_gemeinde_population(bev_path)

    for name, df in tables.items():
        if fill == "harmonize" and ewz is not None:
            df = fill_table(name, df, kreis_tables[name], ewz)

        out_path = out_dir / f"{name}.parquet"
        df.to_parquet(out_path, index=False)
        gem_count = len(df)
        data_cols = [c for c in df.columns if c not in ("ARS", "Name", "is_estimated")]
        total_vals = gem_count * len(data_cols)
        supp = int(df[data_cols].isna().sum().sum())
        supp_pct = 100.0 * supp / max(total_vals, 1)

        # National sum from total column (first data col)
        total_col = data_cols[0]
        nat_sum = float(df[total_col].sum(skipna=True))

        log.info(
            f"{name}: "
            f"{gem_count:,} Gemeinden | "
            f"suppressed {supp:,}/{total_vals:,} ({supp_pct:.1f}%) | "
            f"national sum ({total_col}) = {nat_sum:,.0f}"
        )
        log.info(f"wrote {out_path}")
