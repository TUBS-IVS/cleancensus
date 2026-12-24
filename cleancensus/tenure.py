"""Derive and harmonize household tenure (owner/renter) as a synthetic 2-category
topic from the Eigentuemerquote ratio, anchored to the harmonized household totals.

Dash in the quote: the published table lists cells without owners with a dash. It is a value, not a
gap; cells that are not listed have no value. Only the raw table tells them apart, so this stage
reads it ([harmonize] owner_quote_dash_as_zero; docs/METHOD.md, "Quote semantics").
Every square and cell gets the owners expected for its kind of row, from its quote, its published households and
its rented dwellings ([harmonize] expected_owners; docs/METHOD.md, "Expected owners"). These owners count in
full in the fit, whatever the size of the cell.

Universe: the quote is the share of owner-occupied dwellings among the occupied dwellings in
residential buildings, without dormitories and homes. Where a cell has clearly more households
than dwellings in the rooms table, the households beyond that count are taken out before the
quote is applied, at 1 km and at 100 m, and are added to the renters at the end. Reasons,
assumptions and national size: docs/METHOD.md, "Households beyond the rooms table".

Port of tenure_v3.py, parameterized by Config instead of module constants. With owner_quote_dash_as_zero
and expected_owners both false, squares without such households, in 10 km groups without them, get the
numbers of the legacy script.

In the new pipeline, tenure extends the SAME version files (cfg.out_1 / cfg.out_100)
rather than writing separate v3 outputs.

100m streaming strategy (avoid reading and writing the same file):
  National mode: stream cfg.out_100 -> .tmp.parquet, then os.replace to cfg.out_100.
  Subset mode:   read/mutate/overwrite the _SUBSET.parquet frame in memory.
"""
from __future__ import annotations

from dataclasses import replace

import numpy as np
import pandas as pd
import pyarrow.parquet as pq

from cleancensus.atomic import replacing
from cleancensus.config import check_expected_owners
from cleancensus.expected_owners import RENTED, check_columns, expected_owners
from cleancensus.harmonization import (
    TopicSpec, TrustBlend, BLEND_OWN, BLEND_STD, downscale_topics_parallel, impute_orphan_rows_100m,
)
from cleancensus.logsetup import get_logger
from cleancensus.stages import DOWNSCALE_KW, fit_metadata, missing_columns, read_fit, write_frame
from cleancensus.vacancy import DWG_ADJ_100
from cleancensus.z22 import dash_cells, raw_dir

log = get_logger("tenure")

# Column name constants (single source of truth for both levels)
QUOTE_1 = "Eigentuemerquote_Eigentuemerquote_1km-Gitter"
QUOTE_100 = "Eigentuemerquote_Eigentuemerquote_100m-Gitter"
HH_ADJ_1 = "Insgesamt_Haushalte_Groesse_des_privaten_Haushalts_1km-Gitter_adj"
HH_ADJ_100 = "Insgesamt_Haushalte_Groesse_des_privaten_Haushalts_100m-Gitter_adj"
HH_1 = HH_ADJ_1.removesuffix("_adj")
HH_100, DWG_100 = HH_ADJ_100.removesuffix("_adj"), DWG_ADJ_100.removesuffix("_adj")
COUNT_COLS = [HH_ADJ_100, DWG_ADJ_100, HH_100, DWG_100]
RENTED_1, RENTED_100 = f"{RENTED}_1km-Gitter", f"{RENTED}_100m-Gitter"
QUOTE_FEATURE = ("owner_occupier", 0)     # the quote in the raw z22data files
OWN_1, RENT_1 = "EigentuemerHH_Tenure_1km-Gitter", "MieterHH_Tenure_1km-Gitter"
OWN_100, RENT_100 = "EigentuemerHH_Tenure_100m-Gitter", "MieterHH_Tenure_100m-Gitter"

SPEC = TopicSpec(
    name="HH_Tenure",
    parent_cat_cols=[OWN_1, RENT_1],
    child_cat_cols=[OWN_100, RENT_100],
    child_row_total_col=HH_ADJ_100,
    alpha=0.90,
    blend=BLEND_STD,
)
# With dashes read as zero, every listed cell has its own quote. Owners cluster, so it counts more than in the
# other household tables, but not in full: it is the ratio of two small counts that are both perturbed. The
# weight stays below 1 so that cells without owners can still take some where the square has more than its
# other cells hold.
SPEC_DASH = replace(SPEC, blend=TrustBlend(w_min=0.80, t_pc=10.0, w_max=0.999))
# The expected owners already hold what the perturbation hides: after them the quote of the square says nothing
# more about a cell with a quote (docs/METHOD.md, "Expected owners").
SPEC_EXPECTED = replace(SPEC, blend=BLEND_OWN)

# Households a cell must have beyond its dwellings before the rule applies. Smaller differences
# are noise: the published counts are perturbed, and counts below 3 are not published.
MIN_HH_BEYOND = 10.0
_INSIDE = "_households_in_dwellings"


def households_beyond_dwellings(cells: pd.DataFrame) -> pd.Series:
    """Harmonized households beyond the dwellings of the rooms table, 0 below MIN_HH_BEYOND.

    The published counts must show the difference, too: scaling to the 1 km total alone can
    create one in a cell without any. Needs COUNT_COLS.
    """
    counts = cells[COUNT_COLS].apply(pd.to_numeric, errors="coerce").fillna(0.0)
    beyond = counts[HH_ADJ_100] - counts[DWG_ADJ_100]
    published = counts[HH_100] - counts[DWG_100]
    return beyond.where((beyond >= MIN_HH_BEYOND) & (published >= MIN_HH_BEYOND), 0.0)


def _inside_by_square(cells: pd.DataFrame) -> pd.Series:
    """Households within the rooms table by 1km square, for the squares with others beyond it."""
    cells = cells[~cells["is_orphan"].astype(bool)]
    beyond = households_beyond_dwellings(cells)
    pids = cells["GITTER_ID_1km"]
    mixed = pids.isin(set(pids[beyond > 0]))
    total = pd.to_numeric(cells[HH_ADJ_100], errors="coerce").fillna(0.0)
    dwellings = pd.to_numeric(cells[DWG_ADJ_100], errors="coerce").fillna(0.0)
    inside = total.where(beyond == 0, dwellings.astype(total.dtype))
    return inside[mixed].astype(float).groupby(pids[mixed]).sum()


def _owners_by_square(cells: pd.DataFrame) -> pd.Series:
    """Owner households that the cells of each square publish, by GITTER_ID_1km."""
    cells = cells[~cells["is_orphan"].astype(bool)]
    quote = pd.to_numeric(cells[QUOTE_100], errors="coerce").fillna(0.0).clip(0.0, 100.0)
    total = pd.to_numeric(cells[HH_ADJ_100], errors="coerce").fillna(0.0)
    dwellings = pd.to_numeric(cells[DWG_ADJ_100], errors="coerce").fillna(0.0)
    inside = total.where(households_beyond_dwellings(cells) == 0, dwellings.astype(total.dtype))
    return (quote / 100.0 * inside).groupby(cells["GITTER_ID_1km"]).sum()


def tenure_fit(cfg) -> dict:
    """The settings that change the tenure columns, as stored in the output files."""
    return {"owner_quote_dash_as_zero": cfg.owner_quote_dash_as_zero, "expected_owners": cfg.expected_owners}


def _fit(cfg, path) -> dict:
    return {**read_fit(path), **tenure_fit(cfg)}


def _listed_with_dash(cfg, level: str, ids: pd.Series, quote: pd.Series) -> np.ndarray:
    """Which rows the raw quote table lists with a dash, as a mask in row order. ``ids``: all cells of the level."""
    listed, raw = dash_cells(cfg, level, QUOTE_FEATURE), raw_dir(cfg, level) / "owner_occupier_0.parquet"
    dash = ids.astype(str).str.strip().isin(listed).to_numpy()
    way_out = "or set [harmonize] owner_quote_dash_as_zero = false"
    if not len(listed):
        raise ValueError(
            f"{raw} lists no cell with a dash. The published table has many of them, so this file has lost which "
            f"cells have no owner. Download it again (delete it and start the run again), {way_out}")
    if not dash.any():
        raise ValueError(
            f"none of the {len(listed):,} cells that {raw} lists with a dash is in the table at {level}: the names "
            f"of the cells do not fit together ({listed[0]!r} there, {ids.iloc[0]!r} in the table). "
            f"Compute the table again from this raw file, {way_out}")
    wrong = int((dash & (pd.to_numeric(quote, errors="coerce") > 0).to_numpy()).sum())
    if wrong:
        raise ValueError(
            f"{wrong:,} cells at {level} have an owner quote in the table but a dash in the raw file {raw}: "
            f"the two come from different versions of the census table. "
            f"Compute the table again from this raw file, {way_out}")
    return dash


def _owners_from_quotes(df1: pd.DataFrame, q: pd.Series, hh: pd.Series, no_owner: np.ndarray | None) -> pd.Series:
    """Quote x households. Missing quotes (==0) with households get the HH-weighted mean quote of
    their 10km group (national mean as last resort)."""
    has_quote = q > 0 if no_owner is None else (q > 0) | no_owner
    missing = ~has_quote & (hh > 0)
    have = has_quote & (hh > 0)
    nat_mean = float((q[have] * hh[have]).sum() / max(hh[have].sum(), 1e-9))

    g10 = df1["GITTER_ID_10km"].astype(str).str.strip()
    grp_num = (q.where(have, 0.0) * hh.where(have, 0.0)).groupby(g10).sum()
    grp_den = hh.where(have, 0.0).groupby(g10).sum()
    grp_mean = grp_num / grp_den.replace(0, np.nan)

    fill = g10.map(grp_mean)
    n_natfill = int((missing & fill.isna()).sum())
    fill = fill.fillna(nat_mean)
    q_eff = q.where(~missing, fill)

    log.info(
        f"inhabited={int((hh > 0).sum()):,} | quote present={int(have.sum()):,} "
        f"| filled from 10km group={int(missing.sum()) - n_natfill:,} "
        f"| filled national mean={n_natfill:,} (nat mean={nat_mean:.1f}%)"
    )
    return q_eff / 100.0 * hh


def build_parent_tenure(df1: pd.DataFrame, inside: pd.Series | None = None,
                        no_owner: np.ndarray | None = None, in_cells: pd.Series | None = None,
                        expected: bool = False) -> pd.DataFrame:
    """Derive owner/renter counts at 1km, from the quotes or, if ``expected``, by the rule for every kind of row.

    ``inside``: households within the rooms table, indexed by GITTER_ID_1km, for the squares
    that also have households beyond it. The quote, its means and the rule use only these.
    ``no_owner``: mask of the squares listed with a dash. Their quote is 0, not missing.
    ``in_cells``: _owners_by_square of all cells. Squares without a number get at least these."""
    q = pd.to_numeric(df1[QUOTE_1], errors="coerce").fillna(0.0).clip(0.0, 100.0)
    total = pd.to_numeric(df1[HH_ADJ_1], errors="coerce").fillna(0.0)
    hh = total
    known = pd.Series(np.nan, index=df1.index) if inside is None else df1["GITTER_ID_1km"].map(inside)
    if inside is not None:
        hh = total.where(known.isna(), known.astype(total.dtype))

    if expected:
        published = pd.to_numeric(df1[HH_1], errors="coerce").where(known.isna(), known)
        own = pd.Series(expected_owners("1km", q, no_owner, published, df1[RENTED_1], hh), index=df1.index)
    else:
        own = _owners_from_quotes(df1, q, hh, no_owner)
    if in_cells is not None:
        least = df1["GITTER_ID_1km"].map(in_cells).fillna(0.0).clip(upper=hh)
        raised = (q <= 0) & (least > own)
        own = own.where(~raised, least)
        log.info(f"squares without a number raised to the owners that their cells publish={int(raised.sum()):,}")
    df1[OWN_1] = own.astype(np.float32)
    df1[RENT_1] = (total - df1[OWN_1]).clip(lower=0).astype(np.float32)
    return df1


def _quotes_as_published(df100: pd.DataFrame, q: pd.Series, hh: pd.Series, no_owner: np.ndarray | None) -> None:
    """Start values of the cells: quote x households, nothing for a cell without a quote (the fit fills it)."""
    sig = q > 0
    if no_owner is not None:
        log.info(f"cells listed with a dash (no owner)={int((no_owner & (hh > 0)).sum()):,} "
                 f"| households in them={hh[no_owner].sum():,.0f}")
        sig = sig | no_owner
    log.info(
        f"inhabited={int((hh > 0).sum()):,} "
        f"| local signal={int((sig & (hh > 0)).sum()):,} "
        f"| no signal (parent-share fill)={int(((~sig) & (hh > 0)).sum()):,}"
    )
    df100[OWN_100] = np.where(sig, q / 100.0 * hh, 0.0).astype(np.float32)
    df100[RENT_100] = np.where(sig, (hh - df100[OWN_100]).clip(lower=0), 0.0).astype(np.float32)


def _add_tenure(df1: pd.DataFrame, df100: pd.DataFrame, inside: pd.Series,
                dashes: tuple[np.ndarray, np.ndarray] | None = None,
                in_cells: pd.Series | None = None, rented: np.ndarray | None = None) -> pd.DataFrame:
    """Add the tenure columns to both frames (df100 in place) and return the 1km frame.

    df100 needs GITTER_ID_1km, is_orphan, QUOTE_100 and COUNT_COLS. ``inside`` is
    _inside_by_square and ``in_cells`` _owners_by_square of all cells, also in subset mode:
    df1 holds all squares there. ``dashes`` are the masks of the rows of df1 and df100 listed
    with a dash (no owner). None for both reads every quote of 0 as missing.
    ``rented``: the published rented dwellings of the rows of df100. With them every row gets its
    expected owners, which also needs HH_1 and RENTED_1 in df1. None: [harmonize] expected_owners is off.
    """
    no_owner_1, no_owner_100 = dashes or (None, None)
    df100["is_orphan"] = df100["is_orphan"] | ~df100["GITTER_ID_1km"].isin(
        set(df1["GITTER_ID_1km"]))
    ok = ~df100["is_orphan"]
    q = pd.to_numeric(df100[QUOTE_100], errors="coerce").fillna(0.0).clip(0.0, 100.0)
    total = pd.to_numeric(df100[HH_ADJ_100], errors="coerce").fillna(0.0)
    dwellings = pd.to_numeric(df100[DWG_ADJ_100], errors="coerce").fillna(0.0)
    beyond = households_beyond_dwellings(df100)
    hh = total.where(beyond == 0, dwellings.astype(total.dtype))
    df100[_INSIDE] = hh
    log.info(
        f"cells with households beyond the rooms table={int((beyond > 0).sum()):,} "
        f"| these households (set to renters)={beyond.sum():,.0f} of {total.sum():,.0f}"
    )
    df1 = build_parent_tenure(df1, inside, no_owner_1, in_cells, expected=rented is not None)

    if rented is not None:
        published = df100[HH_100].where(beyond == 0, df100[DWG_100])
        df100[OWN_100] = expected_owners("100m", q, no_owner_100, published, rented, hh).astype(np.float32)
        df100[RENT_100] = (hh - df100[OWN_100]).clip(lower=0).astype(np.float32)
        spec = SPEC_EXPECTED
    else:
        _quotes_as_published(df100, q, hh, no_owner_100)
        spec = SPEC if dashes is None else SPEC_DASH

    # The downscale sees only the households within the rooms table, at both levels.
    spec = replace(spec, child_row_total_col=_INSIDE)
    df100_ok = df100.loc[ok].copy()
    df1_ok = df1.loc[df1["GITTER_ID_1km"].isin(df100_ok["GITTER_ID_1km"])].copy()
    known = df1_ok["GITTER_ID_1km"].map(inside)
    df1_ok[RENT_1] = df1_ok[RENT_1].where(
        known.isna(), (known - df1_ok[OWN_1]).clip(lower=0))
    res = downscale_topics_parallel(
        parent_df=df1_ok,
        child_df=df100_ok,
        parent_id_col="GITTER_ID_1km",
        child_parent_id_col="GITTER_ID_1km",
        specs=[spec],
        label="tenure/downscale",
        **DOWNSCALE_KW,
    )[spec.name]
    for c in spec.child_cat_cols:
        df100.loc[df100_ok.index, c] = res[c].values.astype(np.float32)

    impute_orphan_rows_100m(
        df=df100,
        specs=[spec],
        orphan_flag_col="is_orphan",
        dtype_out=np.float32,
        verbose=True,
    )
    df100[RENT_100] = (df100[RENT_100] + beyond).astype(np.float32)
    df100.drop(columns=_INSIDE, inplace=True)
    return df1


def run_tenure(cfg) -> None:
    """Port of tenure_v3.run(): add owner/renter columns to cfg.out_1 and cfg.out_100.

    Reads cfg.out_1, adds the two tenure columns, overwrites cfg.out_1.
    For the 100m file:
      - National mode: streams cfg.out_100 -> .tmp.parquet, then replaces in place.
      - Subset mode:   reads/mutates/overwrites the _SUBSET.parquet frame.
    """
    check_expected_owners(cfg.expected_owners, cfg.owner_quote_dash_as_zero)
    rented_col = [RENTED_100] * cfg.expected_owners
    if cfg.expected_owners:
        source_100 = cfg.resolved_path_100 if cfg.mode == "subset" else cfg.out_100
        check_columns(pq.read_schema(cfg.out_1).names, [HH_1, RENTED_1], cfg.out_1)
        check_columns(pq.read_schema(source_100).names, rented_col, source_100)
    df1 = pd.read_parquet(cfg.out_1)
    df1["GITTER_ID_1km"] = df1["GITTER_ID_1km"].astype(str).str.strip()
    dash_as_zero, dashes, in_cells = cfg.owner_quote_dash_as_zero, None, None
    if dash_as_zero:
        dashes_1 = _listed_with_dash(cfg, "1km", df1["GITTER_ID_1km"], df1[QUOTE_1])

    if cfg.mode == "subset":
        subset_path = cfg.out_100.with_name(cfg.out_100.stem + "_SUBSET.parquet")
        # The SUBSET parquet only has the topic columns written by stage_b.
        # The columns read below live in the original path_100; read them from there
        # and align by row order (both are already filtered to the same parent set).
        df100 = pd.read_parquet(subset_path).reset_index(drop=True)
        df100["GITTER_ID_1km"] = df100["GITTER_ID_1km"].astype(str).str.strip()
        df100["is_orphan"] = df100["is_orphan"].astype(bool)

        # Row order is preserved: stage_b filtered path_100 to these parents in
        # parquet scan order; we replicate the same filter here.
        source_cols = [QUOTE_100, *COUNT_COLS]
        p_1km_sub = set(df100["GITTER_ID_1km"].unique())
        df_src = pd.read_parquet(
            cfg.resolved_path_100,
            columns=["GITTER_ID_1km", "is_orphan", *source_cols, *rented_col] + ["GITTER_ID_100m"] * dash_as_zero)
        df_src["GITTER_ID_1km"] = df_src["GITTER_ID_1km"].astype(str).str.strip()
        inside = _inside_by_square(df_src)
        used = df_src["GITTER_ID_1km"].isin(p_1km_sub)
        if dash_as_zero:
            in_cells = _owners_by_square(df_src)
            dashes_100 = _listed_with_dash(cfg, "100m", df_src.pop("GITTER_ID_100m"), df_src[QUOTE_100])
            dashes = dashes_1, dashes_100[used.to_numpy()]
        df_src = df_src[used].reset_index(drop=True)
        # Align by position (same scan order as stage_b)
        for c in source_cols:
            df100[c] = df_src[c].values
        rented = df_src[RENTED_100].to_numpy() if cfg.expected_owners else None  # not a column of the subset file

        df1 = _add_tenure(df1, df100, inside, dashes, in_cells, rented)
        write_frame(df1, cfg.out_1, _fit(cfg, cfg.out_1))
        log.info(f"wrote {cfg.out_1} cols={len(df1.columns)}")
        write_frame(df100, subset_path, _fit(cfg, subset_path))
        log.info(f"wrote subset {subset_path} (+2 cols, {len(df100):,} rows)")
        return

    # National mode: read the needed columns from cfg.out_100, then stream append
    import pyarrow as pa
    import pyarrow.dataset as ds

    cols = ["GITTER_ID_1km", "is_orphan", QUOTE_100, *COUNT_COLS, *rented_col] + ["GITTER_ID_100m"] * dash_as_zero
    df100 = pd.read_parquet(cfg.out_100, columns=cols).reset_index(drop=True)
    if dash_as_zero:
        dashes = dashes_1, _listed_with_dash(cfg, "100m", df100.pop("GITTER_ID_100m"), df100[QUOTE_100])
    df100["GITTER_ID_1km"] = df100["GITTER_ID_1km"].astype(str).str.strip()
    df100["is_orphan"] = df100["is_orphan"].astype(bool)
    if dash_as_zero:
        in_cells = _owners_by_square(df100)
    rented = df100.pop(RENTED_100).to_numpy() if cfg.expected_owners else None

    df1 = _add_tenure(df1, df100, _inside_by_square(df100), dashes, in_cells, rented)
    write_frame(df1, cfg.out_1, _fit(cfg, cfg.out_1))
    log.info(f"wrote {cfg.out_1} cols={len(df1.columns)}")

    # Stream cfg.out_100 -> tmp file, then atomically replace
    dataset = ds.dataset(cfg.out_100, format="parquet")
    keep_cols = [c for c in dataset.schema.names if c not in (OWN_100, RENT_100)]  # a second run replaces them
    full_schema = pa.schema(
        [dataset.schema.field(c) for c in keep_cols]
        + [pa.field(OWN_100, pa.float32()), pa.field(RENT_100, pa.float32())],
        metadata=fit_metadata(_fit(cfg, cfg.out_100)),
    )
    pos = 0
    scanner = dataset.scanner(columns=keep_cols, batch_size=1_000_000)
    with replacing(cfg.out_100) as tmp, pq.ParquetWriter(tmp, full_schema) as writer:
        for rb in scanner.to_reader():
            tbl = pa.Table.from_batches([rb])
            n = tbl.num_rows
            for c in (OWN_100, RENT_100):
                tbl = tbl.append_column(
                    c,
                    pa.array(df100[c].iloc[pos : pos + n].to_numpy(), type=pa.float32()),
                )
            tbl = tbl.select([f.name for f in full_schema])
            writer.write_table(tbl)
            pos += n
        assert pos == len(df100), f"row mismatch: streamed {pos} vs frame {len(df100)}"
    log.info(f"wrote {cfg.out_100} (+2 cols, {pos:,} rows)")


def check_tenure(cfg) -> int:
    """Port of tenure_v3.check(): invariant checks on tenure columns.

    Refinement from validated run: Seniorenstatus comparison is evaluated on
    NON-ORPHAN cells only as the hard check (orphan deviations are a known benign
    artifact — their count is reported as info, not failure).

    National-share check [0.40, 0.50] only in national mode.
    """
    fail = 0

    def chk(label, cond, detail=""):
        nonlocal fail
        ok = bool(cond)
        if not ok:
            fail += 1
        log.info(f"[{'OK ' if ok else 'FAIL'}] {label} {detail}")

    if cfg.mode == "subset":
        path_100 = cfg.out_100.with_name(cfg.out_100.stem + "_SUBSET.parquet")
    else:
        path_100 = cfg.out_100

    senior_col = (
        "Insgesamt_Haushalte_Seniorenstatus_eines_privaten_Haushalts_100m-Gitter_adj"
    )
    rerun = "an output of an older version needs --from extend --force"
    available = set(pq.ParquetFile(path_100).schema_arrow.names)
    columns = [OWN_100, RENT_100, *COUNT_COLS, "is_orphan"]
    adds = {OWN_1, RENT_1, OWN_100, RENT_100}
    if cfg.mode == "subset" and OWN_100 not in available:
        adds |= set(COUNT_COLS)     # the stage copies them into the subset file
    missing = missing_columns(cfg, {cfg.out_1: [OWN_1, RENT_1], path_100: columns}, ("tenure",), adds)
    for text in missing:
        chk("tenure columns present", False, text)
    if missing:
        return fail
    has_senior = senior_col in available     # only with the topic HH_Seniorenstatus
    df = pd.read_parquet(path_100, columns=columns + [senior_col] * has_senior)

    s = df[OWN_100] + df[RENT_100]
    d = (s - df[HH_ADJ_100]).abs()
    chk(
        "owner+renter == HH_adj",
        int((d > 0.5).sum()) == 0,
        f"max|d|={d.max():.4f} cells>0.5={(d > 0.5).sum()}",
    )

    beyond = households_beyond_dwellings(df) > 0
    excess = (df[OWN_100] - df[DWG_ADJ_100].fillna(0.0))[beyond]
    above = int((excess > 0.5).sum())
    chk(
        "owner households <= dwellings where households go beyond the rooms table",
        above == 0,
        f"cells={int(beyond.sum()):,} above={above}" + (f"; {rerun}" if above else ""),
    )

    # Seniorenstatus check: hard on non-orphan cells, info-only on orphan cells
    if has_senior:
        is_orphan = df["is_orphan"].astype(bool)
        d2_all = (s - df[senior_col]).abs()
        d2_nonorphan = d2_all[~is_orphan]
        n_orphan_dev = int((d2_all[is_orphan] > 0.5).sum())
        if n_orphan_dev:
            log.info(
                f"[INFO] orphan cells with |owner+renter - Seniorenstatus_adj| > 0.5: "
                f"{n_orphan_dev} (benign artifact, not counted as failure)"
            )
        chk(
            "owner+renter == Seniorenstatus_adj (non-orphan)",
            int((d2_nonorphan > 0.5).sum()) == 0,
            f"max|d|={d2_nonorphan.max():.4f}",
        )
    else:
        log.info("[INFO] Seniorenstatus comparison left out: HH_Seniorenstatus is not in the run")

    if cfg.mode == "national":
        rate = float(df[OWN_100].sum() / max(df[HH_ADJ_100].sum(), 1e-9))
        chk(
            "national owner share in [0.40, 0.50]",
            0.40 <= rate <= 0.50,
            f"rate={rate:.4f}",
        )

    sub = df[[OWN_100, RENT_100]]
    # Comparisons with NaN are false, so the checks above do not notice a missing value.
    nan = df[[OWN_100, RENT_100, HH_ADJ_100, DWG_ADJ_100] + [senior_col] * has_senior].isna().sum()
    chk("no NaN", not nan.any(), ", ".join(f"{c}: {n}" for c, n in nan[nan > 0].items()))
    chk("no negatives", float(sub.min().min()) >= 0)

    # 1km margin echo (read cfg.out_1 which already has tenure cols)
    df1 = pd.read_parquet(cfg.out_1, columns=["GITTER_ID_1km", OWN_1])
    own100 = pd.read_parquet(path_100, columns=["GITTER_ID_1km", OWN_100])
    g = own100.groupby(own100["GITTER_ID_1km"].astype(str).str.strip())[OWN_100].sum()
    m = df1.set_index(df1["GITTER_ID_1km"].astype(str).str.strip())[OWN_1]
    joined = pd.concat([g, m], axis=1, join="inner")
    dd = (joined.iloc[:, 0] - joined.iloc[:, 1]).abs()
    chk(
        "1km owner margin (echo)",
        float(dd.quantile(0.999)) < 5.0,
        f"p99.9|d|={dd.quantile(0.999):.3f} max|d|={dd.max():.3f} parents={len(joined):,}",
    )

    log.info(f"\n{fail} failures")
    return fail
