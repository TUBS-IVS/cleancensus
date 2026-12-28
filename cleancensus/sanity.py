"""Invariant checks for the extended cell files.

Port of sanity_extend.py, parameterized by Config instead of module constants.
`run_sanity(cfg)` returns 0 on full pass, or the count of failures.

National-mass checks are SKIPPED (printed) in subset mode.
When cfg.derived_tenure is True, tenure checks are appended via check_tenure().
When cfg.derived_vacancy is True, vacancy checks are appended via check_vacancy().
Cells whose persons and household sizes contradict each other are reported, not counted.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
import pyarrow.parquet as pq

from cleancensus.consistency import report_consistency
from cleancensus.hierarchy import fitting_specs
from cleancensus.logsetup import get_logger
from cleancensus.plausibility import report_person_household_conflicts
from cleancensus.stages import load_frame
from cleancensus.topics import build_new_topic_specs

log = get_logger("sanity")

ANCHOR_GEB_HEIZ = "Insgesamt_Heizungsart_Gebaeude_nach_ueberwiegender_Heizungsart_100m-Gitter_adj"
ANCHOR_HH_GROESSE = "Insgesamt_Haushalte_Groesse_des_privaten_Haushalts_100m-Gitter_adj"
ANCHOR_POP = "POP_TOTAL_100m_adj"


def _check_squares(cfg, path_100, available, check, tol=0.1):
    """The cells of every square add up to its adjusted 1 km total, in every table that has one.

    Unlike the other checks this one also covers cells without a published total. Orphans have no
    square at 1 km, and squares without a cell in the 100 m file have nothing to compare.
    """
    in_squares = set(pq.read_schema(cfg.out_1).names) if cfg.out_1.exists() else set()
    totals = {c: c.replace("_100m-", "_1km-") for c in sorted(available) if c.endswith("_100m-Gitter_adj")}
    totals = {cell: square for cell, square in totals.items() if square in in_squares}
    if not totals:
        log.info(f"[SKIP] cells==square: no adjusted totals in {cfg.out_1.name}")
        return

    def ids(path):
        return pd.read_parquet(path, columns=["GITTER_ID_1km"])["GITTER_ID_1km"].astype(str).str.strip()

    inside = np.ones(pq.read_metadata(path_100).num_rows, dtype=bool)
    if "is_orphan" in available:
        inside = ~pd.read_parquet(path_100, columns=["is_orphan"])["is_orphan"].to_numpy(bool)
    square_of_cell, squares = ids(path_100).to_numpy()[inside], pd.Index(ids(cfg.out_1))
    for cell_total, square_total in totals.items():
        cells = pd.read_parquet(path_100, columns=[cell_total])[cell_total].to_numpy(float)[inside]
        wanted = pd.Series(pd.read_parquet(cfg.out_1, columns=[square_total])[square_total].to_numpy(float), squares)
        sums = pd.Series(cells).groupby(square_of_cell).sum()
        sums = sums[sums.index.isin(squares)]
        gap = (sums - wanted[squares.isin(sums.index)]).abs()
        wrong = int((~(gap <= tol)).sum())  # a missing value is wrong, too
        check(f"{cell_total.removesuffix('_100m-Gitter_adj')}: cells==square", wrong == 0,
              f"max|d|={gap.max():.4f} squares>{tol}={wrong}")


def run_sanity(cfg, *, national_controls=None) -> int:
    """Run invariant checks on the extended 100m file.

    Returns 0 on full pass, otherwise the total failure count.
    """
    fail = 0

    def check(label, cond, detail=""):
        nonlocal fail
        status = "OK " if cond else "FAIL"
        if not cond:
            fail += 1
        log.info(f"[{status}] {label} {detail}")

    # Determine path to check
    if cfg.mode == "subset":
        path_100 = cfg.out_100.with_name(cfg.out_100.stem + "_SUBSET.parquet")
    else:
        path_100 = cfg.out_100

    specs = build_new_topic_specs("100m", names=cfg.topics)
    need = set()
    for s in specs:
        need.add(s.child_row_total_col + "_adj")
        need.add(s.child_row_total_col)
        need.update(s.child_cat_cols)

    anchors = [ANCHOR_GEB_HEIZ, ANCHOR_HH_GROESSE, ANCHOR_POP]

    # Determine which anchors are actually present in the file (subset runs may omit them)
    avail = set(f.name for f in pq.ParquetFile(path_100).schema_arrow)
    missing_anchors = [a for a in anchors if a not in avail]
    for a in missing_anchors:
        log.info(f"[SKIP] anchor not in file (subset run?): {a}")
    anchors = [a for a in anchors if a in avail]
    need.difference_update(missing_anchors)
    need.update(anchors)

    # Pre-check: report missing required columns and remove from need
    missing_cols = set()
    for c in sorted(need - avail):
        if c not in missing_anchors:
            check(f"column present: {c}", False)
            missing_cols.add(c)
    need -= missing_cols

    df = pd.read_parquet(path_100, columns=sorted(c for c in need if c in avail))
    n = len(df)
    log.info(f"rows: {n:,}")

    # 1) per-topic: sum(categories) == *_adj total (core harmonization invariant)
    # Two-level topics: the first step against the adjusted total, the groups against the
    # foreign count (their total column is that category, so it carries no _adj).
    for i, s in enumerate(fitting_specs(specs, two_level=cfg.two_level_topics)):
        groups = i >= len(specs)
        adj = s.child_row_total_col if groups else s.child_row_total_col + "_adj"
        label = f"{s.name}: sum(groups)==foreign" if groups else f"{s.name}: sum(cats)==adj"
        missing_topic_cols = [c for c in s.child_cat_cols + [adj] if c not in df.columns]
        if missing_topic_cols:
            check(label, False, f"missing columns: {missing_topic_cols}")
            continue
        cats = df[s.child_cat_cols].sum(axis=1)
        d = (cats - df[adj]).abs()
        check(
            label,
            int((d > 0.5).sum()) == 0,
            f"max|d|={d.max():.4f} cells>0.5={(d > 0.5).sum()}",
        )

    # 2) universe equality of *_adj totals across topics that share a universe
    def same(a, b, label, tol):
        d = (a - b).abs()
        check(label, int((d > tol).sum()) == 0, f"max|d|={d.max():.4f}")

    def pair(a, b, label, tol=0.5):
        same(df[a], df[b], label, tol)

    by_name = {s.name: s for s in specs}

    def adj_of(name):
        return by_name[name].child_row_total_col + "_adj"

    def types_pair(other, label, tol=0.5):
        """The buildings by type against another building table.

        With building_types_from_dwellings only the types have a total in cells that publish none, and
        the other cells of the square make room for it. The cells with a published total must still
        have the same shares of their square, so there the types are scaled to the other table.
        What this cannot see, a wrong sum of a square, is for ``_check_squares``.
        """
        types, others = df[adj_of("Geb_Gebaeudetyp")], df[other]
        if cfg.building_types_from_dwellings:
            published = (df[by_name["Geb_Gebaeudetyp"].child_row_total_col] > 0).to_numpy()
            square = pd.read_parquet(path_100, columns=["GITTER_ID_1km"])["GITTER_ID_1km"].astype(str)
            square = square.to_numpy()[published]
            types, others = types[published].astype(float), others[published].astype(float)
            of_square = types.groupby(square).transform("sum")
            scale = others.groupby(square).transform("sum") / of_square.where(of_square > 0)
            types = types * scale.fillna(1.0)
        same(types, others, label, tol)

    if {"Geb_Gebaeudetyp", "Geb_AnzahlWohnungen"} <= by_name.keys():
        types_pair(adj_of("Geb_AnzahlWohnungen"), "Gebaeude adj: Typ==AnzWhg")
    if {"Geb_Gebaeudetyp", "Geb_Baujahr"} <= by_name.keys():
        types_pair(adj_of("Geb_Baujahr"), "Gebaeude adj: Typ==Baujahr")
    if "Geb_Gebaeudetyp" in by_name and ANCHOR_GEB_HEIZ in df.columns:
        types_pair(ANCHOR_GEB_HEIZ, "Gebaeude adj: new==existing Heizungsart(Geb) adj", tol=1.0)
    if {"Whg_Gebaeudetyp", "Whg_Heizungsart"} <= by_name.keys():
        pair(adj_of("Whg_Gebaeudetyp"), adj_of("Whg_Heizungsart"),
             "Wohnungen-B adj: Typ==Heizungsart")
    if "HH_Seniorenstatus" in by_name and ANCHOR_HH_GROESSE in df.columns:
        pair(adj_of("HH_Seniorenstatus"), ANCHOR_HH_GROESSE,
             "Haushalte adj: Seniorenstatus==HH_Groesse", tol=1.0)
    if "Pers_Staatsangehoerigkeit" in by_name and ANCHOR_POP in df.columns:
        pair(adj_of("Pers_Staatsangehoerigkeit"), ANCHOR_POP,
             "Personen adj: Staatsang==POP_TOTAL", tol=1.0)

    # 3) global mass: 100m adj sum vs 10km raw national sum per topic (within 2%)
    #    SKIPPED in subset mode — the subset sum will never match the national 10km total.
    if cfg.mode == "national":
        df10 = national_controls
        if df10 is None:
            df10 = load_frame(cfg.resolved_path_10).reset_index(drop=False)
        for s in build_new_topic_specs("1km", names=cfg.topics):
            adj_col = adj_of(s.name)
            if adj_col not in df.columns:
                check(f"{s.name}: national mass within 2%", False,
                      f"missing columns: {adj_col}")
                continue
            tot10 = s.child_row_total_col.replace("_1km-Gitter", "_10km-Gitter")
            nat = pd.to_numeric(df10[tot10], errors="coerce").fillna(0).sum()
            got = df[adj_col].sum()
            rel = abs(got - nat) / max(nat, 1.0)
            check(
                f"{s.name}: national mass within 2%",
                rel < 0.02,
                f"100m={got:,.0f} 10km={nat:,.0f} rel={rel:.4f}",
            )
    else:
        for s in build_new_topic_specs("1km", names=cfg.topics):
            log.info(f"[SKIP] national mass check for {s.name} (subset mode)")

    # 4) hygiene: no NaN in the harmonized columns, no negatives in the new categories.
    #    Comparisons with NaN are false, so the checks above do not notice a missing value.
    nan = df.drop(columns=[s.child_row_total_col for s in specs], errors="ignore").isna().sum()
    check("no NaN in *_adj totals and categories", not nan.any(),
          ", ".join(f"{c}: {n}" for c, n in nan[nan > 0].items()))
    sub = df[[c for s in specs for c in s.child_cat_cols if c in df.columns]]
    check("no negatives in new categories", float(sub.min().min()) >= 0)

    # 5) the 100 m totals of every square against its 1 km total
    _check_squares(cfg, path_100, avail, check)

    # 6) tenure checks (optional)
    if cfg.derived_tenure:
        from cleancensus.tenure import check_tenure
        tenure_fail = check_tenure(cfg)
        fail += tenure_fail

    # 7) vacancy checks (optional)
    if cfg.derived_vacancy:
        from cleancensus.vacancy import check_vacancy
        vacancy_fail = check_vacancy(cfg)
        fail += vacancy_fail

    # 8) persons vs. household sizes: a report, never a failure
    report_person_household_conflicts(cfg)

    # 9) accounting rules of the finished files: a report, never a failure
    if cfg.consistency_report:
        try:
            report_consistency(cfg)
        except Exception as exc:  # noqa: BLE001 - after hours of work the run must reach its manifest
            log.warning(f"[WARN] the consistency report failed ({type(exc).__name__}: {exc}). "
                        f"The cell files are complete, only the report of this run is missing")

    log.info(f"\n{fail} failures")
    return fail
