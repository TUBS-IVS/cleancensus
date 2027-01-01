"""Fit the cells to the districts of seven towns and export the finished grid.

Five towns published their districts at the end of 2022 and 2024. There the census share of a district follows the
change of the register, and homes finished in 2025 add their expected residents. Two towns only published 2024.
The fit changes residents, households and dwellings of a census cell by at most 5 percent.
"""
import json
from collections import Counter

import numpy as np
import pandas as pd

from .. import bs2025, calibration, households as h, regional, seniors
from .inputs import WOLFSBURG

YEAR = 2025
KEY = ["ars", "district"]
EPS = 1e-6
SITE_FLAGS = ["osm_home", "other_use", "all_moved"]
SITE_WEIGHTS = ["weight_before", "weight_after", "inherited_across"]


def _normalize(x, totals):
    mass = x.index.get_level_values("ars").map(totals).to_numpy(float)
    return x * mass / x.groupby(level="ars").transform("sum")


def goals(inputs, cells, links):
    """Residents of 189 districts at the end of 2025 from the census, the registers up to 2024 and new homes."""
    prior = inputs.csv("districts/prior_2024.csv")
    table = prior.merge(inputs.csv("districts/new_housing.csv"), on=KEY, how="left", validate="1:1").set_index(KEY)
    seen = inputs.csv("districts/residents.csv").set_index(KEY, verify_integrity=True).reindex(table.index)
    if table.E.isna().any() or not table.population.eq(seen.p24).all() or not table.prior_date.str.startswith("2024-12").all():
        raise ValueError("The district tables do not belong together")
    census = links.weight * links.cell_id.map(cells.set_index(h.CELL)[h.REF + h.POP])
    table["z"] = census.groupby([links.ars, links.district]).sum().reindex(table.index)
    table["p22"] = seen.p22
    table["target"] = table.E
    table["goal_type"] = "E"
    change = table.p22.groupby(level="ars").transform("count").gt(0)
    x = table.loc[change]
    towns = cells.groupby(h.ARS)[h.POP].sum().round()
    if not (np.isfinite(x[["z", "p22", "p24", "added"]]).all().all() and (x[["z", "p22", "p24"]] > 0).all().all()):
        raise ValueError("Missing residents in a district")
    base = _normalize(x.z * x.p24 / x.p22, towns)
    fixed = x.added.groupby(level="ars").transform("sum")
    table.loc[change, "target"] = (
        base * (1 - fixed / x.index.get_level_values("ars").map(towns).to_numpy()) + x.added)
    table.loc[change, "goal_type"] = "change"
    return table.reset_index(), prior.columns


def calibrate(cells, prior, ages, links, zones):
    """Solve for the districts with at most 5 percent more households per cell, then spread the spare dwellings.

    Returns how each town was solved, which cells are new, and the residents and households before.
    """
    known, new = cells[h.ARS].isin(prior.ars), ~cells.has_reference_2022
    people, homes = cells[h.POP].to_numpy(copy=True), cells[h.HH_ADJ_100].to_numpy(copy=True)
    occupied = cells.loc[known, h.HH_ADJ_100]
    cells.loc[known, "dwellings"] = occupied + (cells.loc[known, "dwellings"] - occupied).clip(lower=0.0)
    actual = cells.dwellings.copy()
    rows = known & ~new & cells[h.POP].gt(1e-8)
    cap = (1 + calibration.CAP) * np.minimum(
        homes[rows], people[rows] * cells.loc[rows, h.HH_ADJ_100] / cells.loc[rows, h.POP])
    cells.loc[rows, "dwellings"] = np.minimum(cap, actual[rows])
    fits = regional.fit(cells, prior.assign(stock=np.nan), ages, links, zones)
    solver = dict(municipalities=fits, paths=dict(Counter(fit["path"] for fit in fits)))
    if "skipped" in solver["paths"]:
        raise ValueError(f"No district fit for a town: {fits}")
    cells["dwellings"] = actual
    for ars, g in prior.loc[prior.stock.notna()].groupby("ars"):
        g = g.set_index("district")
        z = cells.loc[cells[h.ARS] == ars]
        w = calibration.weights_for(z, g, links.loc[links.ars == ars])
        zone = g.index.get_indexer(zones.loc[z[h.CELL], "district"])
        if min(zone) < 0:
            raise ValueError("Unknown district of a dwelling")
        cells.loc[z.index, "dwellings"] = calibration.redistribute(
            z.dwellings.to_numpy(), z[h.HH_ADJ_100].to_numpy(), zone, w, g.stock, z.get("dwelling_site_limit"))
    cells["uncovered_households"] = (cells[h.HH_ADJ_100] - cells.dwellings).clip(lower=0.0)
    if cells.uncovered_households.sum() >= EPS:
        raise ValueError("Households without a dwelling")
    return solver, new, people, homes


def check_limits(cells, new, people, homes):
    for column, old in ((h.POP, people), (h.HH_ADJ_100, homes)):
        change = np.abs(cells[column].to_numpy() - old) - calibration.CAP * old
        if change[~new].max() >= 1e-7:
            raise ValueError(f"A census cell changed by more than the limit: {column}")
    h.check_private(cells)


def site_evidence(inputs, cells, grid_sha256):
    """Floor area of homes in the cadastre, and the building weights of the cells the census counted as empty."""
    fields = ["ars", "local_housing_m2"]
    known = inputs.parquet("buildings/cadastre_housing.parquet")[fields]
    decisions = pd.read_csv(inputs.path("cells/decisions.csv"), dtype=str).set_index("cell_id", verify_integrity=True)
    revised = decisions[decisions.decision.eq("housing")]
    revised = revised.loc[revised.index.intersection(known.index)]
    known.loc[revised.index, "ars"] = revised.target
    known.loc[revised.index, "local_housing_m2"] = revised.cad_m2.astype(float)
    added = cells.loc[~cells.has_reference_2022, [h.CELL, h.ARS]].set_index(h.CELL)
    weights = inputs.parquet("buildings/weights.parquet").set_index("cell_id", verify_integrity=True).loc[added.index]
    land = inputs.parquet("buildings/residential_land.parquet").set_index("cell_id", verify_integrity=True).loc[added.index]
    if not land.covered.all() or not (weights.w25 > weights.w22).all():
        raise ValueError("New residents without new buildings or outside the land register")
    new = pd.DataFrame({"ars": added[h.ARS], "local_housing_m2": land.housing_m2, **dict.fromkeys(SITE_FLAGS, False),
                        "weight_before": weights.w22, "weight_after": weights.w25, "inherited_across": 0.0})
    both = decisions.index[decisions.decision.eq("housing")].intersection(new.index)
    new.loc[both, "local_housing_m2"] = decisions.cad_m2.loc[both].astype(float)
    known = known.drop(index=known.index.intersection(new.index)).reindex(pd.Index(cells.loc[cells.has_reference_2022, h.CELL]))
    if known.ars.isna().any():
        raise ValueError("A census cell is missing in the cadastre")
    known = known.assign(**dict.fromkeys(SITE_FLAGS, False), **dict.fromkeys(SITE_WEIGHTS, 0.0))
    evidence = pd.concat([known, new[known.columns]], verify_integrity=True)
    evidence.index.name = "cell_id"
    return evidence.assign(year=YEAR, grid_sha256=grid_sha256).reset_index()


def official_ages(inputs):
    table = inputs.csv("towns/ages.csv")
    return {ars: g.sort_values("start").set_index("start")[["male", "female"]] for ars, g in table.groupby("ars")}


def finish(inputs, annual, out, keys, minors, links, zones, meta):
    """From the annual estimate to the exported grid with its household controls."""
    receipt = json.loads((annual / "manifest.json").read_bytes())
    grid_sha256 = receipt["outputs_sha256"]["cells_100m.parquet"]
    cells, before = regional.prepare_cells(annual, YEAR)
    table, columns = goals(inputs, cells, links)
    table.to_csv(out / "goals.csv", index=False)
    prior = table[columns].assign(population=table.target)
    initial = cells[[h.POP, h.HH_ADJ_100, "dwellings"]].copy()
    children = minors.drop(columns=["year", "grid_sha256"])
    keys = regional.attach(cells, keys, children)
    previous = cells[h.HH_ADJ_100].groupby(keys.control_id).sum()
    zone = zones[WOLFSBURG].rename_axis("cell_id").to_frame()
    solver, *limits = calibrate(cells, prior, official_ages(inputs), links, zone)
    controls, pooled = regional.aggregate(cells, keys)
    soft = regional.minor_controls(controls, children, previous)
    evidence = site_evidence(inputs, cells, grid_sha256)
    controls, pooled, soft, plan = regional.correct_sites(
        cells, keys, soft, initial, links, zone, evidence, YEAR, grid_sha256)
    check_limits(cells, *limits)
    if (cells.dwellings - 1.05 * initial.dwellings)[cells.has_reference_2022].max() >= 1e-7:
        raise ValueError("A census cell got too many dwellings")
    plan.to_csv(out / "site_transfers.csv", index=False)
    senior, issues = seniors.balance(controls, soft.with_minors_by_size)
    regional.apply_seniors(cells, keys, controls, pooled, senior)
    kept = ("baseline_version", "household_anchor", "reference_candidate", "release_status", "release_blockers",
            "territory_status", "coverage_status", "coverage", "study", "registers_by_age", "inputs_sha256", "code_sha256")
    meta = {name: receipt[name] for name in kept} | meta | dict(
        district_goal=bs2025.DISTRICT_GOAL, level_goal_E=sorted(table.loc[table.goal_type.eq("E"), "ars"].unique()),
        height_correction=False, anchored_2022=False, district_municipalities=int(table.ars.nunique()),
        districts=len(table), site_corrections=int(plan.source.nunique()), base_method=receipt["method"],
        annual_sha256=h.sha256(annual / "manifest.json"), cell_change_limit=calibration.CAP,
        solver=solver, senior_conflicts_resolved=issues, family_warnings=int(soft.core_conflict.sum()),
        household_controls=len(controls), pooled_controls=len(pooled))
    clean = out / "clean"
    h.export_year(cells, clean, YEAR, controls=regional.read_csv(annual / "controls.csv"), metadata=meta)
    after = regional.read_csv(clean / "balance.csv").set_index("ars")
    kept = ["residents", "private_estimate", "outside_estimate", "households", "dwellings"]
    np.testing.assert_allclose(after[kept], before.loc[after.index, kept], rtol=0, atol=EPS)
    final = json.loads((clean / "manifest.json").read_bytes())
    conflicts = final["conflicts"]
    if conflicts["unassigned_ars"] or conflicts["unresolved_cells"] or conflicts["unresolved_persons"]:
        raise ValueError("Residents without a municipality or household profile")
    final["conflict_status"] = "clear"
    for name, frame in (("control_keys", keys), ("pooled_controls", pooled), ("household_controls", controls),
                        ("with_minors_soft", soft)):
        path = clean / f"{name}.parquet"
        frame.to_parquet(path, compression="zstd", index=name != "control_keys")
        final["outputs_sha256"][path.name] = h.sha256(path)
    (clean / "manifest.json").write_text(json.dumps(final, indent=2, allow_nan=False), encoding="utf-8")
    return final
