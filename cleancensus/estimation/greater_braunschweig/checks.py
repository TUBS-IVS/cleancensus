"""Checks of a finished grid. Nothing here takes part in the estimate.

``audit`` adds the exported files up again with its own sums and holds them against the official tables and the inputs.
Only the rules between the household tables of a cell come from the estimate itself (``households.check_private``).
``feasible`` looks for real households behind every group of controls. Whether people live in the right place is not
decided here: ``compare`` holds the districts against registers.
"""
import json
import re
import warnings
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache

import numpy as np
import pandas as pd
from scipy.optimize import OptimizeWarning, linprog

from .. import bs2025, households as h
from ..controls import AGE_MIN, SEX

EPS = 1e-6
YEAR = 2025
PRIVATE = ["private_" + name for name in h.AGES]
SIZES = ["hh_1", "hh_2", "hh_3", "hh_4", "hh_5", "hh_6plus"]
TOPICS = [*h.SENIOR, *h.FAMILY, *h.LIVING, h.OWN_100, h.RENT_100]
ADULT, SENIOR = 18, 65


def _largest(actual, expected):
    gap = np.abs(np.asarray(actual, float) - np.asarray(expected, float))
    if not np.isfinite(gap).all():
        raise ValueError("Missing values in the finished grid")
    return float(gap.max(initial=0))


def exactly(found, wanted, table):
    """Every wanted row once and no other. Otherwise a lost row drops out on both sides of a comparison, and nobody sees it."""
    found, wanted = pd.Index(found), pd.Index(wanted).unique()
    if len(found) != len(wanted) or not found.is_unique or not found.isin(wanted).all():
        raise ValueError(f"Lost, double or unknown rows in {table}")


def check_rows(cells, squares, keys, controls, pools, minors, goals, towns, districts):
    """Hold the rows of every table against the cells and the inputs.

    cells by their id, squares, controls, pools and minors as ids, goals and districts by ars and district, towns as keys.
    """
    pairs = lambda table: pd.MultiIndex.from_frame(table[["ars", "district"]])
    exactly(cells[h.ARS].unique(), towns, "cells_100m, by municipality")
    exactly(squares, cells[h.PARENT], "cells_1km")
    exactly(keys.cell_id, cells.index, "control_keys")
    exactly(controls, keys.control_id, "household_controls")
    exactly(pools, keys.control_id[~keys.control_id.isin(keys.cell_id)], "pooled_controls")
    exactly(minors, keys.control_id, "with_minors_soft")
    exactly(pairs(goals), pairs(districts), "goals.csv")


def _age_range(name):
    """First and last age and the sexes of a column of age totals, None for any other column."""
    sexes = [0, 1] if name[:2] not in ("M_", "F_") else ["MF".index(name[0])]
    if name in ("M_TOTAL", "F_TOTAL"):
        return 0, 100, sexes
    patterns = (r"(?:[MF]_)?AGE_(\d+)_(\d+)_agg", r"(?:[MF]_)?AGE_(\d+)_plus_agg", r"AGE_(\d+)", r"Unter(\d+)_Alter_in_.*",
                r"a(\d+)bis(\d+)_Alter_in_.*", r"a(\d+)undaelter_Alter_in_.*")
    for kind, pattern in enumerate(patterns):
        found = re.fullmatch(pattern, name)
        if found:
            numbers = [int(n) for n in found.groups()]
            return (*{0: numbers, 1: [numbers[0], 100], 2: numbers * 2, 3: [0, numbers[0] - 1], 4: numbers,
                      5: [numbers[0], 100]}[kind], sexes)
    return None


def _age_totals(frame):
    """Largest error of the exported age totals against the single ages of both sexes."""
    single = frame[h.AGES].to_numpy().reshape(-1, 2, 101)
    found = {name: _age_range(name) for name in frame}
    return max((_largest(frame[name], single[:, ages[2], ages[0]:ages[1] + 1].sum((1, 2)))
                for name, ages in found.items() if ages), default=0.0)


def _goal_gap(inputs, goals, links, census, totals):
    """Largest error of the district goals, computed again from the census, the registers and the official totals."""
    given = goals.set_index(["ars", "district"])
    seen = inputs.csv("districts/residents.csv").set_index(["ars", "district"])
    homes = inputs.csv("districts/new_housing.csv").set_index(["ars", "district"])
    worst = 0.0
    for ars, group in given.groupby(level="ars"):
        local = links[links.ars.eq(ars)]
        share = local.pivot(index="district", columns="cell_id", values="weight").fillna(0.0)
        start = pd.Series(share.to_numpy() @ census.reindex(share.columns).fillna(0.0).to_numpy(), index=share.index)
        names = group.index.get_level_values("district")
        then, now, new = (v.loc[ars].reindex(names) for v in (seen.p22, seen.p24, homes.added))
        if then.notna().all():
            base = start.reindex(names) * now / then
            goal = base / base.sum() * (totals[ars] - new.sum()) + new
        else:
            goal = homes.E.loc[ars].reindex(names)
        worst = max(worst, _largest(group.target, goal))
    return worst


def _age_gaps(people, adults, seniors, sizes, private):
    """Necessary conditions: every household has an adult, and seniors fit into the homes counted for them."""
    old, mixed, young = (people[name] for name in h.SENIOR)
    homes = sizes.sum(axis=1)
    smaller = sizes.iloc[:, :-1].cumsum(axis=1).to_numpy()
    members = lambda n: n + (n.to_numpy()[:, None] - smaller).clip(min=0).sum(axis=1)
    return pd.DataFrame({
        "adults": homes - adults, "age18_64": young - (adults - seniors), "age65plus": members(old) + mixed - seniors,
        "under65": members(young) + mixed - (private - seniors), "mixed": mixed - (homes - sizes.iloc[:, 0])}).clip(lower=0)


def audit(inputs, out):
    clean = out / "clean"
    receipt = json.loads((clean / "manifest.json").read_bytes())
    for name, digest in receipt["outputs_sha256"].items():
        if h.sha256(clean / name) != digest:
            raise ValueError(f"Changed after the export: {name}")
    load = lambda name: pd.read_parquet(clean / f"{name}.parquet")
    cells, squares = load("cells_100m").set_index(h.CELL, verify_integrity=True), load("cells_1km")
    keys, controls, pools, soft = (load(name) for name in ("control_keys", "household_controls", "pooled_controls", "with_minors_soft"))
    goals = pd.read_csv(out / "goals.csv", dtype={"ars": str}, float_precision="round_trip")
    check_rows(cells, squares[h.PARENT], keys, controls.index, pools.index, soft.index, goals, inputs.csv("towns/ages.csv").ars,
               inputs.csv("districts/prior_2024.csv"))
    h.check_private(cells.reset_index())
    result = dict(manifest_sha256=h.sha256(clean / "manifest.json"))

    # Towns against the official tables of 2025.
    towns = inputs.csv("towns/dwellings.csv").set_index("ars")
    sums = cells.groupby(h.ARS)[[h.POP, "dwellings"]].sum()
    result["population_max_error"] = _largest(sums[h.POP], towns.residents_2025_12_31.loc[sums.index])
    result["dwellings_max_error"] = _largest(sums.dwellings, towns.dwellings_2025.loc[sums.index])
    single = cells.groupby(h.ARS)[h.AGES].sum()
    fine = inputs.csv("towns/ages.csv").set_index(["ars", "start"])
    errors = [_largest(np.add.reduceat(single.loc[ars].to_numpy().reshape(2, 101), rows.index.get_level_values("start"), axis=1).T,
                       rows[list(SEX)]) for ars, rows in fine.groupby(level="ars")]
    result.update(max_fine_error=max(errors), fine_targets=2 * len(fine))
    bands = inputs.parquet("towns/age_targets.parquet").set_index(["ars", "sex", "age_min"]).residents
    wanted = bands.reindex(pd.MultiIndex.from_product([single.index, SEX, AGE_MIN]))
    measured = np.add.reduceat(single.to_numpy().reshape(-1, 2, 101), AGE_MIN, axis=2).ravel()
    result.update(max_export_error=_largest(measured, wanted), exported_targets=receipt["control_count"])

    # Squares against their cells, and every age total and ratio computed again.
    squares = squares.set_index(h.PARENT, verify_integrity=True).rename(columns=lambda name: name.replace("1km", "100m"))
    fixed = {"child_count", "year", "open_size_mean", h.AVERAGE_SIZE, h.QUOTE_100}
    additive = [name for name in squares.select_dtypes("number") if name not in fixed]
    result["max_parent_error"] = _largest(squares[additive], cells.groupby(h.PARENT)[additive].sum().loc[squares.index])
    for level, frame in (("100m", cells), ("1km", squares)):
        homes, size = frame[h.HH_ADJ_100].to_numpy(), h._ratio(frame.private_estimate.to_numpy(), frame[h.HH_ADJ_100].to_numpy())
        owners = 100 * h._ratio(frame[h.OWN_100].to_numpy(), homes)
        result[f"{level}_derived_error"] = max(_age_totals(frame), _largest(frame[h.AVERAGE_SIZE], size), _largest(frame[h.QUOTE_100], owners))
    place = cells.index.to_series().str.extract(r"N(\d+)E(\d+)$").astype(int) // 1000 * 1000
    if not cells[h.PARENT].eq("CRS3035RES1000mN" + place[0].astype(str) + "E" + place[1].astype(str)).all():
        raise ValueError("A cell belongs to another km square")
    if (cells[PRIVATE].to_numpy() > cells[h.AGES].to_numpy() + 1e-7).any() or (cells[PRIVATE].to_numpy() < -1e-9).any():
        raise ValueError("More residents of an age in private households than in the cell")
    result["max_goal_error"] = _goal_gap(inputs, goals, pd.read_parquet(out / "district_weights.parquet"), cells[h.REF + h.POP],
                                         towns.residents_2025_12_31)

    # Control groups of the synthesis against their cells.
    keys = keys.set_index("cell_id").loc[cells.index]
    private = cells[PRIVATE].to_numpy().reshape(-1, 2, 101)
    adults = pd.Series(private[:, :, ADULT:].sum((1, 2)), index=cells.index)
    seniors = pd.Series(private[:, :, SENIOR:].sum((1, 2)), index=cells.index)
    sizes = cells[h.SIZE].set_axis(SIZES, axis=1)
    short = _age_gaps(cells, adults, seniors, sizes, cells.private_estimate).adults > 1e-7
    label = cells[h.ARS] + "_" + cells[h.PARENT]
    joined = label.isin(label[short])
    if not keys.control_id.eq(cells.index.to_series().where(~joined, label)).all():
        raise ValueError("Cells are joined without need or across a border")
    group = lambda frame: frame.groupby(keys.control_id).sum().loc[controls.index]
    result["max_control_error"] = max(_largest(controls[SIZES], group(sizes)), _largest(controls[TOPICS], group(cells[TOPICS])),
                                      _largest(controls.private_estimate, group(cells.private_estimate)))
    starts = sorted({int(name.split("_")[2]) for name in controls.filter(regex=r"^private_(male|female)_\d+_")})
    grouped = pd.DataFrame(np.add.reduceat(private, starts, axis=2).reshape(len(cells), -1), index=cells.index)
    columns = [name for sex in SEX for first in starts for name in controls.filter(regex=rf"^private_{sex}_{first}_")]
    result["max_control_age_error"] = _largest(controls[columns], group(grouped))
    result["max_pool_age_error"] = _largest(pools[h.AGES + PRIVATE], group(cells[h.AGES + PRIVATE]).loc[pools.index]) if len(pools) else 0.0
    minors = soft.with_minors_by_size.loc[controls.index]
    young = controls.private_estimate - controls.adults
    if (minors > np.minimum(young, controls[SIZES[1:]].sum(axis=1)) + 1e-6).any() or (minors < -1e-9).any():
        raise ValueError("More households with minors than minors or than households of two and more")
    gaps = _age_gaps(controls, controls.adults, group(seniors), controls[SIZES], controls.private_estimate)
    result.update(controls=len(controls), pools=len(pools), pooled_cells=int(joined.sum()),
                  controls_with_age_gap=int(gaps.gt(1e-7).any(axis=1).sum()))
    late = [name for name in (*bs2025.ERRORS, "max_goal_error") if not 0 <= result[name] < EPS]
    if late or result["controls_with_age_gap"]:
        raise ValueError(f"The finished grid fails its audit: {late or 'ages and households of a control group'}")
    (out / "audit").mkdir(exist_ok=True)
    (out / "audit/summary.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    return result


@lru_cache(None)
def _compositions(sizes):
    """Every household of these sizes by minors, adults under 65 and seniors, with at least one adult."""
    found = []
    for n in sizes:
        for minors in range(n):
            for younger in range(n - minors + 1):
                older = n - younger - minors
                found.append([*(int(n == m) for m in sizes), minors, younger, int(minors > 0),
                              int(older == n), int(0 < older < n), int(older == 0)])
    return np.array(found, dtype=float).T


def residual(numbers):
    """Smallest error with which weighted real households reproduce one control group, infinite if none do.

    numbers: households of 1 to 5 and of 6 and more, members of the last, minors, adults under 65, households with
    minors, households with seniors only, with both and without seniors.
    """
    wanted = {n: w for n, w in enumerate(numbers[:5], 1) if w > 1e-10}
    large, members = numbers[5:7]
    if large > 1e-10:
        mean = max(members / large, 6.0)
        low = int(mean)
        wanted[low], wanted[low + 1] = (1 - (mean - low)) * large, (mean - low) * large
    if not wanted:
        return float(np.max(np.abs(numbers)))
    a, b = _compositions(tuple(wanted)), np.r_[list(wanted.values()), numbers[7:]]
    strict = {"presolve": False, "primal_feasibility_tolerance": 1e-9, "dual_feasibility_tolerance": 1e-9}
    for options in ({}, strict):
        # One thread, as in ab90.py: the solver keeps the number of threads of its first call for the whole process.
        with warnings.catch_warnings():
            warnings.filterwarnings("ignore", category=OptimizeWarning, message="Unrecognized options detected: .*threads.*")
            found = linprog(np.zeros(a.shape[1]), A_eq=a, b_eq=b, bounds=(0, None), method="highs-ds", options={"threads": 1} | options)
        if found.success:
            error = float(np.max(np.abs(a @ np.maximum(found.x, 0.0) - b)))
            if error < EPS or options:
                return error
    return np.inf


def feasible(out, workers=4):
    clean = out / "clean"
    controls = pd.read_parquet(clean / "household_controls.parquet")
    minors = pd.read_parquet(clean / "with_minors_soft.parquet").loc[controls.index]
    private = controls.filter(regex=r"^private_(male|female)_\d+_")
    first = np.array([int(name.split("_")[2]) for name in private])
    young, middle = private.loc[:, first < ADULT].sum(axis=1), private.loc[:, (first >= ADULT) & (first < SENIOR)].sum(axis=1)
    table = np.c_[controls[[*SIZES, "size_6plus_members"]].to_numpy(), young, middle, minors.with_minors_by_size,
                  controls[h.SENIOR].to_numpy()]
    with ProcessPoolExecutor(workers) as pool:
        errors = np.array(list(pool.map(residual, table, chunksize=180)))
    pd.DataFrame({"control_id": controls.index, "error": errors}).to_csv(out / "enumeration.csv", index=False)
    if not (errors < EPS).all():
        raise ValueError(f"No households exist for {int((~(errors < EPS)).sum())} control groups")
    return errors
