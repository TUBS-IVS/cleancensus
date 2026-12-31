"""Build a standalone annual CleanCensus grid from the study extracts."""
import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import pandas as pd

from cleancensus import names
from cleancensus.config import CLEANCENSUS_2022, REFERENCES, V8, V9, V10
from cleancensus.harmonization import CONSISTENCY_ATOL, CONSISTENCY_RTOL
from cleancensus.ingest_totals import parent_gitter_id
from cleancensus.stages import read_fit

from .annual import _register, prepare_year
from .conservative import assign, profiles
from .controls import load_controls
from .households import (ARS, CELL, DWELLING_FIELDS, DWELLINGS_BY_TYPE, FAMILY, HH_ADJ_100,
                         LIVING, MINORS, OUTSIDE, OWN_100, PARENT, POP, RENT_100, RESIDENTS,
                         SENIOR, SIZE, _matrix, export_year, fit_dwellings, fit_private, release_label,
                         sha256)
from .population import AGES, estimate_population
from .spatial import blend_change, capacity_change
from .territory import reconcile_territory


# The finished releases an annual estimate can start from, with the metadata of their 100 m
# file: the household fit of v8, its rule, and the release whose residuals were corrected.
BASELINES = {
    CLEANCENSUS_2022: {"ab90_reference": V8, "residual_reference": REFERENCES[CLEANCENSUS_2022],
                       "household_rule": "noise_anchors", "household_strength": .75,
                       "household_gap_tolerance": 1.41, "cell_ages": "fine_age_groups"},
    V9: {"ab90_reference": V8, "household_rule": None, "residual_reference": REFERENCES[V9]},
    V10: {"ab90_reference": V8, "household_rule": "private_floors", "residual_reference": REFERENCES[V10]},
}


def _extracts(inputs):
    """The release the study holds and its two extracts, which are named after it."""
    grids = {tag: inputs / f"{release_label(tag)}_100m_complete.parquet" for tag in BASELINES}
    found = [tag for tag, path in grids.items() if path.exists()]
    if not found:
        raise FileNotFoundError(f"Missing {' or '.join(p.name for p in grids.values())} in {inputs}")
    if len(found) > 1:
        raise ValueError(f"Keep the extracts of one release in {inputs}, found "
                         f"{' and '.join(grids[tag].name for tag in found)}")
    release = found[0]
    return release, grids[release], inputs / f"{release_label(release)}_1km_complete.parquet"


def _read_baseline(path, release):
    """Verify the two production passes on the 100 m grid. The 1 km file is copied unchanged."""
    label = release_label(release)
    fit = read_fit(path)
    if not isinstance(fit, dict) or any(fit.get(key) != value for key, value in BASELINES[release].items()):
        raise ValueError(f"Expected {release} production metadata in {path}. Accepted releases are "
                         f"{' and '.join(BASELINES)}, each in extracts named after it")
    frame = pd.read_parquet(path)
    required = [CELL, PARENT, ARS, POP, RESIDENTS, OUTSIDE, *AGES, HH_ADJ_100,
                *SIZE, *LIVING, *FAMILY, *SENIOR, DWELLINGS_BY_TYPE]
    missing = [key for key in required if key not in frame]
    if missing:
        raise ValueError(f"Missing {label} column: {missing[0]}")
    if not np.allclose(frame[AGES].to_numpy(dtype=float).sum(axis=1), frame[POP],
                       atol=CONSISTENCY_ATOL, rtol=CONSISTENCY_RTOL):
        raise ValueError(f"The {label} single ages do not match the cell population")
    for cols in (SIZE, LIVING, FAMILY, SENIOR):
        counts = frame[cols].to_numpy(dtype=float)
        if (not np.isfinite(counts).all() or (counts < 0).any()
                or not np.allclose(counts.sum(axis=1), frame[HH_ADJ_100],
                                   atol=CONSISTENCY_ATOL, rtol=CONSISTENCY_RTOL)):
            raise ValueError(f"Invalid AB90 household counts for {cols[0]}")
    return frame


def inventory(frame, parents, targets, controls, exceptions, baseline="v9"):
    """Partition the source cells on their reconciled geography, checking the original parents."""
    if (frame[CELL].duplicated().any() or targets.has_duplicates or
            not targets.isin(frame[CELL]).all() or frame[[CELL, ARS, PARENT]].isna().any().any()):
        raise ValueError("Invalid source cell inventory")
    included = frame[CELL].isin(targets)
    unassigned = included & ~frame[ARS].isin(controls)
    if set(frame.loc[unassigned, ARS]) != set(exceptions):
        raise ValueError("Unexpected ARS without municipal targets")
    selected = included & ~unassigned
    # The complete baseline extract includes siblings outside the region. A partial
    # parent or an orphan can never serve as evidence of spatial consistency.
    reference = parents.set_index(PARENT, verify_integrity=True)["POP_TOTAL_1km_adj"]
    if (reference.index.hasnans or not np.isfinite(reference).all() or (reference < 0).any()
            or not np.isfinite(frame[POP]).all() or (frame[POP] < 0).any()):
        raise ValueError(f"Invalid {baseline} parent inventory")
    actual = frame.groupby(PARENT)[POP].sum()
    delta = (actual - reference.reindex(actual.index)).abs()
    if (delta > 1e-6).any():
        raise ValueError(f"Incomplete {baseline} parent inventory")
    complete = selected.groupby(frame[PARENT]).all() & delta.notna()
    cells = frame.loc[selected].copy()
    cells["complete_parent"] = cells[PARENT].map(complete)
    excluded = frame.loc[~selected, [CELL, PARENT, ARS, POP]].copy()
    excluded["reason"] = np.where(unassigned[~selected], "unassigned_ars", "context")
    for col in (RESIDENTS, OUTSIDE):
        if col in frame:
            excluded[col] = frame.loc[~selected, col]
    excluded["reference_date"] = "2022-05-15"
    return cells, excluded


def _reference(folder, audit, geo, rates, original, year):
    """Only whole municipalities have transferable S01 totals and member counts."""
    source = audit.loc[audit.groups.eq(0) & audit.sex.eq("all")].set_index("ars", verify_integrity=True)
    source = source.loc[source.complete]
    historical = geo.index[geo.area_type.ne("Gemeindefreies Gebiet")]
    if (set(source.index) != set(historical) or not source.date.eq("2022-05-15").all()
            or not source.private.eq(source.private_2081).all()
            or not source.total.eq(geo.regional_population.reindex(source.index)).all()):
        raise ValueError("S01 totals or keys do not match the municipal inventory")
    municipalities = pd.read_csv(folder / "municipalities.csv", dtype={"ars": str, "ags": str})
    annual = municipalities.set_index("ars")
    comparison = annual.residents_2022_05_15.reindex(source.index).dropna()
    if not source.total.loc[comparison.index].eq(comparison).all():
        raise ValueError("Different census baseline in the annual extract")
    by_origin = original.groupby(ARS)
    split = by_origin.target_ars.nunique().ne(1) | by_origin.partial.any()
    whole = by_origin.target_ars.first().mask(split).reindex(source.index)
    history = source[["total", "private", "difference"]].assign(target_ars=whole)
    # Never present a fragment or the unaffected remainder as a municipal total.
    affected = original.loc[original[ARS].map(split), "target_ars"]
    totals = history.groupby("target_ars").sum().drop(index=affected.unique(), errors="ignore")
    cols = ["municipality", f"residential_buildings_{year}", f"dwellings_{year}"]
    result = annual[cols].join(totals.add_prefix("s01_2022_"))

    # For split areas keep the historical proportions only on a surviving key.
    # Never copy a predecessor's absolute counts to several successors.
    mapping = whole.fillna(source.index.to_series())
    detail = rates.loc[rates.lower_age.notna() & rates.sex.ne("all")].copy()
    keys = ["ars", "sex", "lower_age", "size_code"]
    if detail.duplicated(keys).any() or set(detail.ars) != set(source.index):
        raise ValueError("Invalid historical S01 membership keys")
    detail["ars"] = detail.ars.map(mapping)
    detail = detail.loc[detail.ars.isin(annual.index)]
    if set(detail.ars) != set(annual.index):
        raise ValueError("No transferable S01 membership rates for new municipal boundaries")
    members = detail.groupby(keys, as_index=False).persons.sum(min_count=1)
    return result, members, history.reset_index()


def _region_codes(data, column):
    codes = data[[ARS, column]].dropna().drop_duplicates()
    return codes.set_index(ARS, verify_integrity=True)[column]


def _territory(data, parents, geo, controls, folder, year, decisions=None, current_free=None,
               baseline="v9"):
    """Keep the original footprint and account for each cell before calibration."""
    target = data[ARS].isin(geo.index)
    original = data.loc[target, [CELL, ARS, POP, RESIDENTS]].copy()
    result = reconcile_territory(data[[CELL, ARS]], folder, year)
    issues = result.unresolved
    # A missing annual record is not a spatial ambiguity. Only keyed cells
    # with a last known assignment can be retained in a working draft.
    if issues.empty or not issues.cell_id.isin(original[CELL]).all():
        result.require_resolved()
    current = result.cells.set_index(CELL, verify_integrity=True)[ARS]
    original["target_ars"] = original[CELL].map(current)
    original["unresolved"] = original[CELL].isin(issues.cell_id)
    # All observed cells may lie on one side of a partial transfer. Only a
    # whole-area change can carry the administrative reference counts with it.
    original["partial"] = original.unresolved | original[CELL].isin(result.partial_cells)
    if not current.index.equals(pd.Index(data[CELL])) or original.target_ars.isna().any():
        raise ValueError("Incomplete territorial inventory")
    if current.loc[data.loc[~target, CELL]].isin(controls.ars).any():
        raise ValueError("Territory now includes context outside the verified study footprint")
    historical_free = geo.index[geo.area_type.eq("Gemeindefreies Gebiet")]
    free = historical_free if current_free is None else current_free
    outside = []
    if decisions is not None:
        assign(original, decisions, free, controls.ars)
        outside = decisions.loc[decisions.kind.eq("outside"), "cell_id"]
    # RegioStaR classifies municipalities. Use the receiving municipality's
    # census code after a transfer. Unknown successor codes remain missing.
    for column in ("RegioStaR7", "RegioStaR2"):
        if column in data:
            data.loc[target, column] = original.target_ars.map(_region_codes(data, column))
    data.loc[target, ARS] = original.target_ars
    included = ~original[CELL].isin(outside)
    unassigned = original.loc[included & ~original.target_ars.isin(controls.ars)]
    if not unassigned.target_ars.isin(free).all():
        raise ValueError("Territorial change has no matching municipal control")
    cells, excluded = inventory(data, parents, pd.Index(original.loc[included, CELL]), controls.ars,
                                unassigned.target_ars.unique(), baseline)
    excluded.loc[excluded[CELL].isin(outside), "reason"] = "model_outside_region"
    historical = original.loc[original[ARS].isin(historical_free)].copy()
    historical["unassigned"] = historical[CELL].isin(unassigned[CELL])
    historical["transferred"] = ~historical.unassigned & ~historical.unresolved
    summary = historical.groupby(ARS).agg(
        cells=(CELL, "size"), published_2022=(RESIDENTS, "sum"), residents=(POP, "sum"),
        transferred=("transferred", "sum"), unassigned=("unassigned", "sum"),
        unresolved=("unresolved", "sum"),
    ).rename(columns={"residents": f"residents_{baseline}"}).rename_axis("ars").reset_index()
    changed = original[ARS].ne(original.target_ars) | original.unresolved
    changes = original.loc[changed].drop(columns="partial")
    reports = {"territory_events.csv": result.events, "territory_unresolved.csv": issues,
               "territory_cells.csv": changes.rename(columns={CELL: "cell_id", ARS: "ars_2022"}),
               "unincorporated.csv": summary}
    return cells, excluded, reports, original


def _snapshot(folder, name, year, hashes):
    path = folder / f"{name}_{year}.parquet"
    hashes[path.relative_to(folder.parent.parent).as_posix()] = sha256(path)
    frame = pd.read_parquet(path)
    if frame.empty or "year" not in frame or not frame.year.eq(year).all():
        raise ValueError(f"Expected a non-empty {name} snapshot for {year}")
    if not {"cell_id", "ars"}.issubset(frame) or frame.cell_id.duplicated().any():
        raise ValueError(f"Expected unique cells and ARS in {path}")
    return frame


def _expand(cells, new):
    """Keep new sites in the grid, with no prior household or residence evidence."""
    extra = new.loc[~new.cell_id.isin(cells[CELL]), ["cell_id", "ars"]].rename(
        columns={"cell_id": CELL, "ars": ARS})
    cells = cells.assign(has_reference_2022=True)
    if extra.empty:
        return cells
    coords = extra[CELL].str.extract(r"^CRS3035RES100mN([0-9]+00)E([0-9]+00)$")
    if coords.isna().any().any():
        raise ValueError("New construction requires a 100 m EPSG:3035 grid ID")
    extra["y_mp_100m"], extra["x_mp_100m"] = coords[0].astype(int) + 50, coords[1].astype(int) + 50
    for key, resolution in [(PARENT, 1000), ("GITTER_ID_10km", 10000)]:
        extra[key] = extra[CELL].map(lambda cell: parent_gitter_id(cell, resolution))
    extra["complete_parent"] = False
    extra["has_reference_2022"] = False
    for column in ("RegioStaR7", "RegioStaR2"):
        if column in cells:
            extra[column] = extra[ARS].map(_region_codes(cells, column))
    # Zero support sends residents to the explicit unresolved margin in fit_private.
    extra = pd.concat([extra, pd.DataFrame(0., index=extra.index, columns=AGES)], axis=1)
    for col in [POP, OUTSIDE, HH_ADJ_100, *SIZE, *LIVING, *FAMILY, *SENIOR, *MINORS, OWN_100, RENT_100,
                *DWELLING_FIELDS]:
        if col in cells:
            extra[col] = 0.
    return pd.concat([cells, extra], ignore_index=True)


def _capacity(cells, excluded, controls, folder, year, hashes, baseline):
    before = _snapshot(folder, "buildings", 2022, hashes)
    after = _snapshot(folder, "buildings", year, hashes)
    change = capacity_change(before, after)
    keys = cells.set_index(CELL)[ARS]
    new = change.loc[change.status.eq("new")]
    existing = change.cell_id.isin(keys.index)
    if (change.cell_id.duplicated().any() or not change.ars.isin(controls.ars).all()
            or change.cell_id.isin(excluded[CELL]).any()
            or not change.loc[existing, "cell_id"].map(keys).eq(change.loc[existing, "ars"]).all()):
        raise ValueError("Building cell or ARS conflicts with the target inventory")
    if (~existing & change.status.isin(["changed", "demolished"])).any():
        raise ValueError(f"Confirmed change lacks a {baseline} cell")
    if not (existing & change.volume_change.notna()).any() and new.empty:
        raise ValueError("No comparable building observations")
    base = cells[[CELL, ARS, *AGES]].rename(columns={CELL: "cell_id", ARS: "ars"})
    adjustments = change.set_index("cell_id").reindex(base.cell_id)
    occupied = base[AGES].sum(axis=1).to_numpy()
    delta = adjustments.change.fillna(0).to_numpy()
    building = adjustments.status.eq("new").to_numpy()
    changed = adjustments.status.eq("changed").to_numpy()
    if (building & (occupied > 0)).any() or (changed & ((occupied <= 0) | (occupied + delta <= 0))).any():
        raise ValueError("Incompatible changes to occupied capacity")
    scale = np.ones(len(base))
    scale[changed] += delta[changed] / occupied[changed]
    scale[adjustments.status.eq("demolished").to_numpy()] = 0
    base[AGES] = base[AGES].mul(scale, axis=0)
    population = estimate_population(base.loc[~building], controls, year=year, method="cohort",
                                     capacity=new if not new.empty else None)
    return _expand(cells, new), population, change


def _blend(cells, population, controls, changes, folder, year, alpha, hashes):
    previous = _snapshot(folder, "capacity", 2023, hashes)
    if "method" not in previous or not previous.method.eq("capacity").all():
        raise ValueError("Expected the 2023 capacity estimate on the same geography")
    estip = pd.concat([_snapshot(folder, "estip", y, hashes) for y in (2023, year)])
    keys = cells.set_index(CELL)[ARS]
    for frame in (previous, estip):
        if not frame.cell_id.map(keys).eq(frame.ars).all():
            raise ValueError("EstIP or 2023 capacity cell has no matching target ARS")
    values = _matrix(cells, population).reshape(len(cells), -1)
    stock = values.sum(axis=1)
    removed = changes.loc[changes.status.eq("demolished"), "cell_id"]
    target = pd.DataFrame(dict(ars=cells[ARS], cell_id=cells[CELL], year=year, residents=stock,
                               demolished=cells[CELL].isin(removed)))
    base = pd.concat([previous.assign(demolished=False), target], ignore_index=True)
    blend = blend_change(base, estip, alpha)
    if not blend.status.isin(["covered", "zero"]).any():
        raise ValueError("No comparable EstIP observations")
    shares = blend.set_index("cell_id").share.reindex(cells[CELL]).to_numpy()
    weights = shares * target.groupby("ars").residents.transform("sum").to_numpy()
    if ((stock == 0) & (weights > 0)).any():
        raise ValueError("EstIP cannot create occupied cells without capacity support")
    factors = np.divide(weights, stock, out=np.zeros_like(stock), where=stock > 0)
    # The capacity estimate has already aged. Refit its single ages exactly once.
    weighted = pd.DataFrame(values * factors[:, None], columns=AGES)
    weighted["cell_id"], weighted["ars"] = cells[CELL].to_numpy(), cells[ARS].to_numpy()
    return estimate_population(weighted, controls, year=year, method="fixed"), blend


def _write_run(fitted, out, year, controls, metadata, references, excluded, reports):
    """Publish the manifest last, including the territorial audit files."""
    out.mkdir(parents=True, exist_ok=True)
    if any(out.iterdir()):
        raise FileExistsError(out)
    with TemporaryDirectory(dir=out) as folder:
        temp = Path(folder)
        export_year(fitted, temp, year, controls=controls, metadata=metadata,
                    references=references, excluded=excluded)
        manifest = json.loads((temp / "manifest.json").read_text(encoding="utf-8"))
        for name, report in reports.items():
            report.to_csv(temp / name, index=False)
            manifest["outputs_sha256"][name] = sha256(temp / name)
        for name in manifest["outputs_sha256"]:
            (temp / name).rename(out / name)
        (out / "manifest.json").write_text(json.dumps(manifest, indent=2, allow_nan=False),
                                           encoding="utf-8")


def run(study: Path, year: int, method: str, out: Path, *, alpha=None, conservative=False) -> None:
    if conservative and method != "cohort":
        raise ValueError("--conservative requires --method cohort")
    if out.exists() and any(out.iterdir()):
        raise FileExistsError(out)
    results = study / "results"
    root = results / f"update-{year}"
    annual = prepare_year(root, year, "zgb")
    controls = load_controls(annual, year)
    inputs, s01 = results / "inputs", results / "S01"
    paths = [annual / name for name in ("sources.json", "municipalities.csv", "age_sex.csv")]
    territory = root / ("territory-conservative" if conservative else "territory")
    decisions = None
    current_free = None
    if conservative:
        if not (territory / "sources.json").is_file():
            raise ValueError("Conservative assignment requires territorial evidence")
        paths.append(territory / "residential.csv")
        register = root / "annual" / "raw" / str(year) / f"3112{year}_Auszug_GV.xlsx"
        paths.append(register)
    paths += [territory / f"{y}.xlsx" for y in range(2022, year + 1)]
    paths += [territory / name for name in ("sources.json", "supplement.csv", "evidence.csv")
              if (territory / name).is_file()]
    paths += [s01 / name for name in ("manifest.json", "geography.csv", "universe_audit.csv",
                                      "private_size.parquet")]
    release, grid, parent_grid = _extracts(inputs)
    label = release_label(release)
    paths += [grid, parent_grid]
    hashes = {str(path.relative_to(results).as_posix()): sha256(path) for path in paths}
    # The 1 km file carries no release-specific fit metadata. Cross-check both
    # extracts against the national selection report when it accompanies them.
    report = inputs / "extract.json"
    if report.is_file():
        extracts = json.loads(report.read_text(encoding="utf-8-sig"))
        for level, path in (("100m", grid), ("1km", parent_grid)):
            item = extracts.get(level, {})
            if (item.get("national_file") != names.output(level, release) or item.get("file") != path.name
                    or item.get("sha256") != hashes["inputs/" + path.name]):
                raise ValueError(f"Extract report does not match {release} at {level}")
    territory_manifest = territory / "sources.json"
    audited = False
    if territory_manifest.is_file():
        evidence = json.loads(territory_manifest.read_text(encoding="utf-8-sig"))
        if conservative:
            path = territory / "residential.csv"
            if evidence.get("sha256", {}).get(path.name) != hashes[path.relative_to(results).as_posix()]:
                raise ValueError("Residential evidence checksum missing or invalid")
            decisions = pd.read_csv(path, dtype=str, keep_default_na=False)
            sources = json.loads((annual / "sources.json").read_text(encoding="utf-8-sig"))
            digest = hashes[register.relative_to(results).as_posix()]
            if not any(register.name in url and item.get("sha256") == digest
                       for url, item in sources["inputs"].items()):
                raise ValueError("Annual register checksum mismatch")
            cities, current_free = _register(register.read_bytes(), year, "de")
            if "target_ars" not in decisions or not decisions.target_ars.isin(cities).all():
                raise ValueError("Unknown residential destination in annual register")
        if evidence.get("date") != f"{year}-12-31":
            raise ValueError(f"Territorial evidence does not cover the end of {year}")
        audit_hashes = evidence.get("audit_sha256", {})
        grid_key = f"../../inputs/{grid.name}"
        if not isinstance(audit_hashes, dict) or grid_key not in audit_hashes:
            raise ValueError(f"Territorial audit lacks a checksum for {grid.name}")
        # Federal change lists alone miss local transfers and boundary evidence.
        required = {f"{y}.xlsx" for y in range(2022, year + 1)}
        required.update(("supplement.csv", "evidence.csv"))
        audited = (required.issubset(evidence.get("sha256", {}))
                   and {"../../S01/geography.csv", "../municipalities.csv"}.issubset(audit_hashes))
        for key, path in ((grid_key, grid), (f"../../inputs/{parent_grid.name}", parent_grid),
                          ("../../S01/geography.csv", s01 / "geography.csv"),
                          ("../municipalities.csv", annual / "municipalities.csv")):
            if key in audit_hashes and audit_hashes[key] != hashes[path.relative_to(results).as_posix()]:
                raise ValueError(f"Territorial audit used different inputs for {key}")
    s01_info = json.loads((s01 / "manifest.json").read_text(encoding="utf-8-sig"))
    for name in ("geography.csv", "universe_audit.csv", "private_size.parquet"):
        if hashes["S01/" + name] != s01_info["outputs_sha256"][name]:
            raise ValueError(f"S01 checksum mismatch for {name}")
    audit = pd.read_csv(s01 / "universe_audit.csv", dtype={"ars": str})
    geo = pd.read_csv(s01 / "geography.csv", dtype={"ars": str}).set_index("ars", verify_integrity=True)
    data = _read_baseline(grid, release)
    parents = pd.read_parquet(parent_grid, columns=[PARENT, "POP_TOTAL_1km_adj"])
    # Validate the original S01 footprint before applying any transitions.
    target = data[ARS].isin(geo.index)
    grouped = data.loc[target].groupby(ARS)
    if (not grouped.size().reindex(geo.index).eq(geo.cells).all()
            or not np.allclose(grouped[POP].sum().reindex(geo.index), geo.harmonized, rtol=0, atol=1e-6)
            or not grouped[RESIDENTS].sum().reindex(geo.index).eq(geo.published_population).all()):
        raise ValueError("S01 geography differs from the original grid")
    cells, excluded, reports, original = _territory(
        data, parents, geo, controls, territory, year, decisions, current_free, label)
    del data, grouped
    rates = pd.read_parquet(s01 / "private_size.parquet")
    references, rates, reports["s01_2022.csv"] = _reference(annual, audit, geo, rates, original, year)
    spatial = {}
    spatial_note = f"Extrapolated from {label}. No new housing locations or capacity changes."
    if method in ("capacity", "estip"):
        folder = root / "spatial"
        cells, population, changes = _capacity(cells, excluded, controls, folder, year, hashes, label)
        spatial["capacity"] = changes.status.value_counts().to_dict()
        spatial_note = ("Cohort estimate with confirmed volume changes and demolished sites excluded. "
                        "Allow at most one additional dwelling per added resident equivalent at a site. "
                        "Allocate remaining growth by other surviving census stock. dwelling_growth_site "
                        "and dwelling_growth_stock describe the prior before household transfers.")
        reports["capacity.csv"] = changes
        if method == "estip":
            population, blend = _blend(cells, population, controls, changes, folder, year, alpha, hashes)
            spatial.update(alpha=alpha, estip=blend.status.value_counts().to_dict())
            spatial_note += " Correct 2023-onward shares by the EstIP residual, then refit age and sex."
            reports["estip.csv"] = blend
        population["method"] = method
    else:
        population = estimate_population(cells.rename(columns={CELL: "cell_id", ARS: "ars"}),
                                         controls, year=year, method=method)
    prior = None
    if conservative:
        reports["residential.csv"] = decisions
        ids = decisions.loc[decisions.kind.eq("profile"), "cell_id"]
        prior, reports["profile_decisions.csv"] = profiles(cells, ids)
    fitted = fit_private(cells, population, rates, prior_cells=prior, baseline_label=label)
    fit_dwellings(fitted, references[f"dwellings_{year}"], reports.get("capacity.csv"))
    fallback = population["flags"].eq("inhabited_fallback")
    fallback_count = population.loc[fallback, "cell_id"].nunique()
    del population
    free_grid = excluded[excluded.reason.eq("unassigned_ars")]
    context = excluded[excluded.reason.eq("context")]
    issues = reports["territory_unresolved.csv"]
    unresolved = not issues.empty
    changes = reports["territory_cells.csv"]
    status = "checked" if audited else "unverified"
    if conservative:
        status = "modelled" if audited else "unverified"
    references["territory_status"] = np.where(
        references.index.isin(changes.loc[changes.unresolved, "target_ars"]), "unresolved", status)
    blockers = []
    if conservative:
        blockers.append("modelled_geography")
        if reports["profile_decisions.csv"].profile.eq("imputed").any():
            blockers.append("imputed_profile")
    if not audited:
        blockers.append("unverified_territory")
    if unresolved:
        blockers.append("unresolved_territory")
    if not free_grid.empty:
        blockers.append("unassigned_cells")
    if fitted.unresolved.sum() > 1e-7:
        blockers.append("unresolved_persons")
    if fitted.uncovered_households.sum() > 1e-7:
        blockers.append("uncovered_households")
    pooled = rates.groupby(["ars", "sex", "lower_age"]).persons.sum().eq(0)
    metadata = {
        "region": "zgb", "baseline_date": "2022-05-15",
        "product": f"CleanCensus annual estimate from {label}", "baseline_version": release,
        "territory_status": "unresolved" if unresolved else status,
        "coverage_status": "partial" if not free_grid.empty or unresolved else "complete",
        "conflict_status": "open" if blockers else "clear", "inputs_sha256": hashes,
        "release_status": "draft" if blockers else "checked", "release_blockers": blockers,
        "reports": list(reports), "spatial": spatial,
        "sources": json.loads((annual / "sources.json").read_text(encoding="utf-8-sig")),
        "census_source": s01_info["source"], "geography_source": s01_info["geography"],
        "coverage": {
            "target_cells_2022": int(target.sum()), "context_cells_2022": len(context),
            f"context_residents_{label}": float(context[POP].sum()),
            "unassigned_cells_2022": len(free_grid),
            "unassigned_ars": sorted(free_grid[ARS].unique()),
            "historical_unincorporated_cells": int(reports["unincorporated.csv"].cells.sum()),
            "unresolved_territory_cells": int(issues.cell_id.nunique()),
            "transferred_cells": int((~changes.unresolved).sum()),
            "unassigned_published_2022": float(free_grid[RESIDENTS].sum()),
            f"unassigned_residents_{label}": float(free_grid[POP].sum()),
            "crossing_cells_2022": int(geo.crossing_cells.sum()),
            "excluded_reference": "excluded_2022.parquet", "fallback_cells": int(fallback_count),
        },
        "assumptions": {
            "territory": "Replay statistical changes from 15 May 2022. Unresolved cells retain "
                         "the last known ARS for draft estimates only. No extra population targets.",
            "spatial": spatial_note,
            "population": ("Fixed shares per municipal age and sex group." if method == "fixed" else
                           "Shift by 230/365 plus whole years since 2022. Open age 100+. "
                           f"Uniform missing cohorts within each band, allocated by {label} ages 0-2. "
                           "No state single ages or vital events. Calibration absorbs net changes."),
            "fallback": "Empty groups use occupied-cell shares and uniform ages.",
            "residence": f"Constant {label} outside share across ages. No household support leaves "
                         "the remaining residents unresolved. S01 differences are diagnostics only.",
            "membership": "Pool absolute S01 members for complete mergers before computing shares. "
                          "For splits retain historical rates on surviving keys. Dashes excluded. "
                          "Empty rows use pooled age and sex shares.",
            "size_dashes": int(rates.persons.isna().sum()), "pooled_rows": int(pooled.sum()),
            "open_size": f"Use municipal {label} residual occupancy if stable to one added household. "
                         "Otherwise pool at district, then region level. Minimum six.",
            "household_comparison": "Replay the household model on unchanged census ages on the same "
                                    "geography. household_method_effect = households_model_2022 minus "
                                    f"households_{label}. household_change = households minus "
                                    "households_model_2022.",
            "households": f"Seed local {label} AB90 size profiles with one person's weight from local S01 "
                          "estimates. Rake members below 65 and 65+ separately within municipalities, "
                          f"preserving cell persons and municipal members per size. Rescale {label} living, "
                          "family and tenure shares. Bound mixed households by private age margins. "
                          "Families with minors are a separate family signal, bounded by living arrangement, "
                          "family group, private minors and adults. Redistribute capped amounts by available "
                          "room within type and municipality in column order. Report unallocated amounts.",
            "housing": "Annual dwellings use the municipal stock including vacancies and the broad "
                       f"{label} building-type baseline. The original room and building-type fields refer "
                       "to 2022. One dwelling per household is a balancing assumption.",
            "raw": "reference_2022_* carry baseline values. Other counts are annual estimates.",
            "rounding": "Rounded diagnostics use largest remainders within represented children only.",
        },
    }
    if conservative:
        metadata["coverage"]["model_outside_cells"] = int(excluded.reason.eq("model_outside_region").sum())
        metadata["assumptions"]["territory"] += " Model free-area cells using residential.csv."
        metadata["assumptions"]["residence"] = (
            "Retain fully non-private published cells and negligible residuals outside households. "
            "For documented gaps, borrow a private profile within the municipality, preferring "
            "the same kilometre square. Unsupported persons stay unresolved.")
    _write_run(fitted, out, year, controls, metadata, references, excluded, reports)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--study", required=True, type=Path)
    parser.add_argument("--year", required=True, type=int)
    parser.add_argument("--region", required=True, choices=["zgb", "de"])
    parser.add_argument("--controls-only", action="store_true",
                        help="Validate or prepare annual controls and print the extract directory")
    parser.add_argument("--method", choices=["fixed", "cohort", "capacity", "estip"])
    parser.add_argument("--alpha", type=float, choices=[0, .25, .5, 1],
                        help="Previously selected EstIP weight")
    parser.add_argument("--out", type=Path)
    parser.add_argument("--conservative", action="store_true",
                        help="Use documented residential decisions for a draft cohort estimate")
    args = parser.parse_args(argv)
    if args.controls_only:
        if args.method or args.out or args.alpha is not None or args.conservative:
            parser.error("--controls-only does not write a grid. Omit --method, --alpha and --out.")
        root = args.study / "results" / f"update-{args.year}"
        print(prepare_year(root, args.year, args.region))
        return
    if args.region != "zgb":
        parser.error("The study grid covers ZGB only. Use --region de --controls-only.")
    if not args.method or not args.out:
        parser.error("Grid estimation requires --method and --out")
    if (args.method == "estip") != (args.alpha is not None):
        parser.error("--alpha is required only with --method estip")
    if args.method == "estip" and args.year <= 2023:
        parser.error("EstIP comparisons require a target year after 2023")
    run(args.study, args.year, args.method, args.out, alpha=args.alpha, conservative=args.conservative)


if __name__ == "__main__":
    main()
