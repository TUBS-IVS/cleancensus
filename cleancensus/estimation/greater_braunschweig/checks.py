"""Independent checks of a finished grid. Nothing here takes part in the estimate.

``audit`` adds everything up again from the exported files. ``feasible`` looks for real households behind every group
of controls.
"""
import json
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache

import numpy as np
import pandas as pd
from scipy.optimize import linprog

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
        seed = [*h.AGES, h.HH_ADJ_100, "private_estimate", h.OWN_100]
        again = h._grid(frame[seed].reset_index(drop=True), "100m").drop(columns=seed)
        result[f"{level}_derived_error"] = _largest(frame[again.columns], again)

    # Control groups of the synthesis against their cells.
    keys = load("control_keys").set_index("cell_id").loc[cells.index]
    controls, pools = load("household_controls"), load("pooled_controls")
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
    gaps = _age_gaps(controls, controls.adults, group(seniors), controls[SIZES], controls.private_estimate)
    result.update(controls=len(controls), pools=len(pools), pooled_cells=int(joined.sum()),
                  controls_with_age_gap=int(gaps.gt(1e-7).any(axis=1).sum()))
    late = [name for name in bs2025.ERRORS if not 0 <= result[name] < EPS]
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
        found = linprog(np.zeros(a.shape[1]), A_eq=a, b_eq=b, bounds=(0, None), method="highs-ds", options=options)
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
