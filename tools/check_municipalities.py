#!/usr/bin/env python
"""Compare a finished 100 m cell file with the municipal tables of the census.

Per table (household size, way of living, family type, senior status, owners, rooms, energy source, age in eleven
groups) the tool sums the classes of the cells by municipality, scales them to the total of the municipality's table
and reports the share in the wrong class: half the sum of the absolute differences between the classes of the cells
and of the table, summed over the municipalities and divided by the sum of the table.  The share is given for all
municipalities and for four size classes (residents of the table: below 500, 500 to 2,000, 2,000 to 10,000, above
10,000).  With ``--persons`` the persons outside private households (column ``Pers_ausserhalb_HH_100m-Gitter``) are
compared with residents minus persons in private households (table 1000A-2081): sum and absolute deviation.

The municipal tables do not enter the harmonization, so this is a check from outside.  A municipality that is in only
one of the two sources is counted and named, not scored.  A table or column that is missing is named and skipped.
A second cell file (``--compare``) stands next to the first.

    PYTHONPATH=. python -m tools.check_municipalities CELLS [--compare CELLS_2] --tables DIR [--persons ZIP] [--out CSV]

``--tables`` holds the Regionaltabelle_*.xlsx workbooks.  Size classes and measure: docs/METHOD.md.
"""
from __future__ import annotations

import argparse
import io
import sys
import warnings
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Sequence

import numpy as np
import pandas as pd
import pyarrow.parquet as pq

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

KEY = "RegionalSchlüssel_ARS"
SUFFIX = "_100m-Gitter"
OUTSIDE = "Pers_ausserhalb_HH" + SUFFIX
POPULATION = "Einwohner_Bevoelkerungszahl" + SUFFIX
HOUSEHOLDS = "Insgesamt_Haushalte_Groesse_des_privaten_Haushalts" + SUFFIX
RESIDENTS = ("Bevoelkerung", "CSV-Einwohnerzahl", "EWZ")  # workbook, sheet, column: the size of a municipality

# Size classes by residents of the municipality (docs/METHOD.md): name, lower edge (included), upper edge (excluded).
SIZE_CLASSES = (("below_500", 0, 500), ("500_2000", 500, 2000), ("2000_10000", 2000, 10000),
                ("above_10000", 10000, np.inf))
BATCH_ROWS = 250_000
AGE_GROUPS = ((0, 2), (3, 5), (6, 9), (10, 15), (16, 18), (19, 24), (25, 39), (40, 59), (60, 66), (67, 74), (75, 100))


@dataclass(frozen=True)
class Topic:
    """One table: where the table's classes are, and which cell columns hold the same classes."""

    name: str
    workbook: str  # Regionaltabelle_<workbook>.xlsx
    sheet: str
    table_columns: tuple[str, ...]
    cell_columns: tuple[tuple[str, ...], ...]  # per class: the cell columns that add up to it


def _topic(name, workbook, sheet, table, cells) -> Topic:
    return Topic(name, workbook, sheet, tuple(table), tuple(tuple(c) for c in cells))


def _own(names: Sequence[str]) -> list[list[str]]:
    return [[n + SUFFIX] for n in names]


TOPICS = (
    _topic("household size", "Haushalte", "CSV-Haushalte", [f"HH_SIZE_NAT__{i}" for i in range(1, 7)],
           _own([x + "_Groesse_des_privaten_Haushalts" for x in (
               "1_Person", "2_Personen", "3_Personen", "4_Personen", "5_Personen", "6_Personen_und_mehr")])),
    _topic("way of living", "Haushalte", "CSV-Haushalte", [f"HHTYP_LEB__{i}" for i in range(1, 8)],
           _own([x + "_Typ_priv_HH_Lebensform" for x in (
               "EinpersHH_SingleHH", "Ehepaare", "EingetrLebensp", "NichtehelLebensg", "AlleinerzMuetter",
               "AlleinerzVaeter", "MehrpersHHohneKernfam")])),
    _topic("family type", "Haushalte", "CSV-Haushalte", [f"HHTYP_FAM__{i}" for i in range(1, 6)],
           _own([x + "_Typ_priv_HH_Familie" for x in (
               "EinpersHH_SingleHH", "Paare_ohneKind", "Paare_mitKind", "Alleinerziehende", "MehrpersHHohneKernfam")])),
    _topic("senior status", "Haushalte", "CSV-Haushalte", [f"HHTYP_SENIOR_HH__{i}" for i in range(1, 4)],
           _own([x + "_Seniorenstatus_eines_privaten_Haushalts" for x in (
               "HH_nurSenioren", "HH_mitSenioren", "HH_ohneSenioren")])),
    _topic("owners", "Gebaeude_Wohnungen", "CSV-Wohnungen", ["NUTZUNG__01", "NUTZUNG__02"],
           _own(["EigentuemerHH_Tenure", "MieterHH_Tenure"])),
    _topic("rooms", "Gebaeude_Wohnungen", "CSV-Wohnungen", [f"RAUMANZAHL__0{i}" for i in range(1, 8)],
           _own([x + "_Wohnungen_nach_Zahl_der_Raeume" for x in (
               "1Raum", "2Raeume", "3Raeume", "4Raeume", "5Raeume", "6Raeume", "7undmehrRaeume")])),
    # The census table names the eighth class NERGIETRAEGER (sic).
    _topic("energy source", "Gebaeude_Wohnungen", "CSV-Wohnungen",
           [f"{'N' if i == 8 else 'EN'}ERGIETRAEGER__{i}" for i in range(1, 10)],
           _own([x + "_Energietraeger" for x in (
               "Gas", "Heizoel", "Holz_Holzpellets", "Biomasse_Biogas", "Solar_Geothermie_Waermepumpen", "Strom",
               "Kohle", "Fernwaerme", "kein_Energietraeger")])),
    _topic("age (11 groups)", "Demografie", "CSV-Demografie", [f"Alter_infr__{i:02d}" for i in range(1, 12)],
           [[f"AGE_{a}" for a in range(lo, hi + 1)] for lo, hi in AGE_GROUPS]),
)


@dataclass
class Result:
    """What one cell file gave: one row per table, the municipalities of neither side, and what was skipped."""

    path: str
    rows: list[dict] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    only_in_file: list[str] = field(default_factory=list)
    only_in_tables: list[str] = field(default_factory=list)
    # table -> (file %, official %) per class
    shares: dict[str, list[tuple[float, float]]] = field(default_factory=dict)


# ---------------------------------------------------------------- the municipal tables

def _numbers(column: pd.Series) -> pd.Series:
    """Text of a census cell to a number: '/' (suppressed) and anything else that is not a number become NaN."""
    text = column.astype(str).str.replace("/", "", regex=False).str.strip().str.strip("()")
    return pd.to_numeric(text, errors="coerce")


def read_sheet(path: Path, sheet: str, columns: Sequence[str]) -> pd.DataFrame:
    """The numeric columns of a table sheet by 12-digit municipality key; columns the sheet lacks are left out."""
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        raw = pd.read_excel(path, sheet_name=sheet, dtype=str)
    raw.columns = [str(c).strip() for c in raw.columns]
    key = next((c for c in raw.columns if c.strip("_").upper() == "RS"), None)
    if key is None:
        raise ValueError(f"{path.name}, sheet {sheet!r}: no municipality key column (_RS)")
    raw = raw[raw[key].astype(str).str.strip().str.len() == 12]
    raw.index = raw[key].astype(str).str.strip()
    if raw.index.has_duplicates:
        twice = raw.index[raw.index.duplicated()][0]
        raise ValueError(f"{path.name}, sheet {sheet!r}: a municipality key occurs twice, e.g. {twice}")
    raw.index.name = "RS"
    return raw[[c for c in columns if c in raw.columns]].apply(_numbers)


def read_tables(folder: Path, topics: Sequence[Topic], notes: list[str]) -> tuple[pd.DataFrame, list[Topic]]:
    """Residents and the classes of every table that can be read; the others are named in ``notes``."""
    workbook, sheet, column = RESIDENTS
    path = folder / f"Regionaltabelle_{workbook}.xlsx"
    if not path.exists():
        raise FileNotFoundError(f"{path}: the size of a municipality (residents) comes from this workbook; "
                                f"it is needed for every comparison")
    residents = read_sheet(path, sheet, [column])
    if column not in residents:
        raise ValueError(f"{path.name}, sheet {sheet!r}: column {column!r} (residents) is missing")
    frames = [residents.rename(columns={column: "residents"})]
    usable: list[Topic] = []
    for (book, name), group in _by_sheet(topics).items():
        path = folder / f"Regionaltabelle_{book}.xlsx"
        if not path.exists():
            notes += [f"skipped {t.name}: {path.name} is not in {folder}" for t in group]
            continue
        table = read_sheet(path, name, [c for t in group for c in t.table_columns])
        for topic in group:
            missing = [c for c in topic.table_columns if c not in table]
            if missing:
                notes.append(f"skipped {topic.name}: the table {path.name} lacks column(s) {', '.join(missing)}")
            else:
                usable.append(topic)
        frames.append(table.add_prefix(f"{name}|"))
    return pd.concat(frames, axis=1), [t for t in topics if t in usable]


def _by_sheet(topics: Sequence[Topic]) -> dict[tuple[str, str], list[Topic]]:
    groups: dict[tuple[str, str], list[Topic]] = {}
    for topic in topics:
        groups.setdefault((topic.workbook, topic.sheet), []).append(topic)
    return groups


def read_private_persons(archive: Path) -> pd.Series:
    """Persons in private households by municipality, from the census table 1000A-2081 (flat CSV in a zip)."""
    with zipfile.ZipFile(archive) as z:
        names = [n for n in z.namelist() if n.endswith(".csv")]
        if not names:
            raise ValueError(f"{archive}: no CSV file in the archive")
        table = pd.read_csv(io.BytesIO(z.read(names[0])), sep=";", dtype=str, encoding="utf-8-sig")
    needed = ("1_variable_attribute_code", "2_variable_attribute_label", "3_variable_attribute_label", "value")
    absent = [c for c in needed if c not in table.columns]
    if absent:
        raise ValueError(f"{archive}: column(s) {', '.join(absent)} missing; is this the flat table 1000A-2081?")
    is_total = ((table["2_variable_attribute_label"] == "Insgesamt")
                & (table["3_variable_attribute_label"] == "Insgesamt"))
    total = table[is_total]
    persons = pd.Series(pd.to_numeric(total["value"], errors="coerce").to_numpy(),
                        index=total["1_variable_attribute_code"].astype(str).str.strip(), name="persons_private")
    persons.index.name = "RS"
    return persons[persons.index.str.len() == 12]


# ---------------------------------------------------------------- the cell file

def read_cells(path: Path, wanted: Sequence[str], notes: list[str]) -> pd.DataFrame:
    """The wanted columns that exist, summed by municipality, read in batches (the file has 3 million rows)."""
    schema = pq.ParquetFile(path).schema_arrow.names
    if KEY not in schema:
        raise ValueError(f"{path}: municipality key column {KEY!r} is missing")
    columns = [c for c in dict.fromkeys(wanted) if c in schema]
    parts, no_key = [], 0
    for batch in pq.ParquetFile(path).iter_batches(batch_size=BATCH_ROWS, columns=[KEY, *columns]):
        frame = batch.to_pandas()
        key = frame.pop(KEY)
        has_key = key.notna().to_numpy()
        no_key += int((~has_key).sum())
        frame = frame[has_key]
        parts.append(frame.groupby(key[has_key].astype(str).str.zfill(12).to_numpy()).sum(numeric_only=True))
    if no_key:
        notes.append(f"{no_key} row(s) of {path.name} have no municipality key and are not counted")
    sums = pd.concat(parts).groupby(level=0).sum()
    sums.index.name = "RS"
    return sums


# ---------------------------------------------------------------- measures

def _share(values: np.ndarray, weights: np.ndarray, mask: np.ndarray) -> float:
    total = weights[mask].sum()
    return float("nan") if total == 0 else 100 * float((values[mask] * weights[mask]).sum() / total)


def wrong_class(official: np.ndarray, cells: np.ndarray, size: np.ndarray) -> dict:
    """Share in the wrong class: half the sum of |classes of the cells scaled to the table total - classes of the table|
    over the municipalities, divided by the sum of the table.
    A class without a number in the table counts as 0. Municipalities without a total on either side are left out."""
    official = np.nan_to_num(official)
    total_o, total_c = official.sum(1), cells.sum(1)
    ok = (total_o > 0) & (total_c > 0)
    p_o, p_c = official[ok] / total_o[ok, None], cells[ok] / total_c[ok, None]
    weight, half = total_o[ok], np.abs(p_o - p_c).sum(1) / 2
    size = size[ok]
    row = {"municipalities": int(ok.sum()), "all": _share(half, weight, size > 0)}
    for name, lo, hi in SIZE_CLASSES:
        row[name] = _share(half, weight, (size >= lo) & (size < hi) if lo else size < hi)
    row["total_diff_pct"] = float("nan")
    if total_o.sum():
        row["total_diff_pct"] = 100 * float(np.abs(total_o - total_c)[ok].sum() / total_o.sum())
    row["sum_file"], row["sum_official"] = float(total_c.sum()), float(total_o.sum())
    return row


def _gap_text(official: np.ndarray) -> str:
    """How many municipalities have a class without a number in the table, and how much of the table they hold."""
    gap = np.isnan(official).any(1)
    total = np.nansum(official)
    share = 100 * np.nansum(official[gap]) / total if total else 0.0
    return (f"{int(gap.sum()):,} of {len(gap):,} municipalities have a class without a number in the table, which "
            f"counts as 0 ({share:.1f} % of the table total)")


def absolute_deviation(official: np.ndarray, file: np.ndarray, size: np.ndarray) -> dict:
    """Sum of the absolute differences per municipality divided by the sum of the official numbers, in percent."""
    error = np.abs(file - official)
    row = {"municipalities": int(len(official)), "all": 100 * float(error.sum() / official.sum())}
    for name, lo, hi in SIZE_CLASSES:
        mask = (size >= lo) & (size < hi)
        row[name] = 100 * float(error[mask].sum() / official[mask].sum()) if official[mask].sum() else float("nan")
    row["total_diff_pct"] = 100 * float(abs(file.sum() - official.sum()) / official.sum())
    row["sum_file"], row["sum_official"] = float(file.sum()), float(official.sum())
    return row


def compare_file(path: Path, tables: pd.DataFrame, topics: Sequence[Topic], private: pd.Series | None,
                 notes: list[str]) -> Result:
    """Every table and the persons outside households of one cell file against the municipal tables."""
    result = Result(str(path), notes=list(notes))
    wanted = [c for t in topics for group in t.cell_columns for c in group] + [OUTSIDE, POPULATION, HOUSEHOLDS]
    cells = read_cells(path, wanted, result.notes)
    both = cells.index.intersection(tables.index)
    result.only_in_file = sorted(cells.index.difference(tables.index))
    result.only_in_tables = sorted(tables.index.difference(cells.index))
    unmatched = cells.loc[result.only_in_file]
    result.notes.append(
        f"municipalities in both: {len(both)}; only in the cell file: {len(result.only_in_file)} "
        f"({_unmatched_text(unmatched)}); only in the tables: {len(result.only_in_tables)}")
    matched, tab = cells.loc[both], tables.loc[both]
    size = tab["residents"].to_numpy(float)
    for topic in topics:
        missing = [c for group in topic.cell_columns for c in group if c not in cells]
        if missing:
            more = " ..." if len(missing) > 4 else ""
            result.notes.append(f"skipped {topic.name}: {path.name} lacks column(s) {', '.join(missing[:4])}{more}")
            continue
        official = tab[[f"{topic.sheet}|{c}" for c in topic.table_columns]].to_numpy(float)
        result.notes.append(f"{topic.name}: {_gap_text(official)}")
        counted = np.column_stack([matched[list(group)].sum(axis=1).to_numpy(float) for group in topic.cell_columns])
        result.rows.append({"file": result.path, "topic": topic.name, "measure": "wrong_class",
                            **wrong_class(official, counted, size)})
        official = np.nan_to_num(official)
        result.shares[topic.name] = list(zip(100 * counted.sum(0) / counted.sum(),
                                             100 * official.sum(0) / official.sum()))
    if private is None:
        result.notes.append("skipped persons outside private households: no --persons table given")
    elif OUTSIDE not in cells:
        result.notes.append(f"skipped persons outside private households: {path.name} lacks column {OUTSIDE}")
    else:
        official = (tab["residents"] - private.reindex(tab.index)).dropna()
        keep = tab.index.isin(official.index)
        counted = matched.loc[official.index, OUTSIDE].to_numpy(float)
        result.rows.append({"file": result.path, "topic": "persons outside private households",
                            "measure": "abs_deviation",
                            **absolute_deviation(official.to_numpy(float), counted, size[keep])})
    return result


def _unmatched_text(unmatched: pd.DataFrame) -> str:
    kinds = ((HOUSEHOLDS, "households"), (POPULATION, "residents"))
    parts = [f"{int(unmatched[c].sum()):,} {label}" for c, label in kinds if c in unmatched]
    return ", ".join(parts) if parts else "no household or resident column"


# ---------------------------------------------------------------- output

COLUMNS = ["all", *(name for name, _, _ in SIZE_CLASSES)]


def format_result(result: Result) -> str:
    lines = [f"== {result.path}"]
    lines += [f"   {n}" for n in result.notes]
    for label, keys in (("only in the cell file", result.only_in_file), ("only in the tables", result.only_in_tables)):
        if keys:
            lines.append(f"   {label}: {', '.join(keys[:10])}{' ...' if len(keys) > 10 else ''}")
    lines.append(f"   {'table':36s} {'measure':13s} {'munic.':>7s} " + " ".join(f"{c:>11s}" for c in COLUMNS)
                 + f" {'total diff':>10s} {'file':>14s} {'official':>14s}")
    for r in result.rows:
        lines.append(f"   {r['topic']:36s} {r['measure']:13s} {r['municipalities']:7d} "
                     + " ".join(f"{r[c]:10.3f}%" for c in COLUMNS)
                     + f" {r['total_diff_pct']:9.3f}% {r['sum_file']:14,.0f} {r['sum_official']:14,.0f}")
    for topic, shares in result.shares.items():
        lines.append(f"   {topic}: file minus official in points, per class: "
                     + " ".join(f"{f - o:+.2f}" for f, o in shares))
    return "\n".join(lines)


def format_side_by_side(first: Result, second: Result) -> str:
    """Second file minus first file, per table and column (negative: the second file is closer)."""
    lines = [f"== difference: {second.path} minus {first.path}",
             f"   {'table':36s} " + " ".join(f"{c:>11s}" for c in COLUMNS)]
    other = {r["topic"]: r for r in second.rows}
    for r in first.rows:
        if r["topic"] in other:
            lines.append(f"   {r['topic']:36s} " + " ".join(f"{other[r['topic']][c] - r[c]:+10.3f}%" for c in COLUMNS))
    for r in second.rows:
        if r["topic"] not in {x["topic"] for x in first.rows}:
            lines.append(f"   {r['topic']}: only in the second file")
    return "\n".join(lines)


def run(cells: Path, tables_dir: Path, persons: Path | None = None, compare: Path | None = None) -> list[Result]:
    notes: list[str] = []
    tables, topics = read_tables(tables_dir, TOPICS, notes)
    private = read_private_persons(persons) if persons else None
    return [compare_file(p, tables, topics, private, notes) for p in (cells, compare) if p]


def main(argv: Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("cells", type=Path, help="finished 100 m cell file (parquet)")
    ap.add_argument("--compare", type=Path, help="a second cell file, shown next to the first")
    ap.add_argument("--tables", type=Path, required=True, help="folder with Regionaltabelle_*.xlsx")
    ap.add_argument("--persons", type=Path, help="1000A-2081_de_flat.zip: adds the persons outside private households")
    ap.add_argument("--out", type=Path, help="CSV with one row per file and table")
    args = ap.parse_args(argv)

    results = run(args.cells, args.tables, args.persons, args.compare)
    for result in results:
        print(format_result(result), flush=True)
    if len(results) == 2:
        print(format_side_by_side(*results), flush=True)
    rows = [r for result in results for r in result.rows]
    if args.out:
        frame = pd.DataFrame(rows)
        frame.insert(1, "role", ["cells" if r["file"] == results[0].path else "compare" for r in rows])
        frame.to_csv(args.out, index=False)
        print(f"wrote {args.out} ({len(rows)} rows)", flush=True)
    if not rows:
        print("nothing could be compared", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
