"""Exercise the annual CLI with local, versioned inputs and both output grids."""

import json

import pandas as pd
import pytest

from cleancensus import households as production
from cleancensus.config import CLEANCENSUS_2022, V8, V81, V82, V9, V10
from cleancensus.estimation import __main__ as cli
from cleancensus.estimation.households import (
    ARS, BANDS, CELL, CODES, DWELLINGS_BY_TYPE, FAMILY, HH_ADJ_100, LIVING, OUTSIDE, PARENT, POP, RESIDENTS,
    SENIOR, SIZE, sha256,
)
from cleancensus.estimation.population import AGES
from cleancensus.stages import write_frame
from test_estimation_year import DISTRICTS, _keys, _tables


CITY, OTHER = "031010000000", "031020000000"
FREE = "031519501501"
NEW = "CRS3035RES100mN3172300E4366800"
FIT = {"ab90_reference": V8, "residual_reference": V81}
# What the 100 m file of the default national chain v8 -> v8.2 -> v10 carries.
FIT10 = {"ab90_reference": V8, "household_rule": "private_floors", "residual_reference": V82}


def _raw(study, national=False):
    root = study / "results/update-2025"
    raw = root / "annual/raw/2025"
    raw.mkdir(parents=True)
    for name, data in _tables(national=national).items():
        (raw / name).write_bytes(data)
    return root


def _run(study, method, name, *options):
    out = study / name
    cli.main(["--study", str(study), "--year", "2025", "--region", "zgb",
              "--method", method, "--out", str(out), *options])
    return out, json.loads((out / "manifest.json").read_text())


def _manifest(s01):
    (s01 / "manifest.json").write_text(json.dumps({
        "source": "fixture", "geography": "fixture",
        "outputs_sha256": {file.name: sha256(file) for file in s01.iterdir()
                           if file.name != "manifest.json"},
    }))


def test_national_controls_without_a_grid(tmp_path, capsys):
    root = _raw(tmp_path, national=True)
    args = ["--study", str(tmp_path), "--year", "2025", "--region", "de"]
    cli.main([*args, "--controls-only"])
    folder, = (root / "annual/2025/de").iterdir()
    assert str(folder) in capsys.readouterr().out
    assert pd.read_csv(folder / "municipalities.csv").residents_2025_12_31.sum() == 800
    with pytest.raises(SystemExit):
        cli.main([*args, "--method", "fixed", "--out", str(tmp_path / "de")])
    assert "controls-only" in capsys.readouterr().err
    assert not (tmp_path / "de").exists()


@pytest.fixture
def study(tmp_path):
    from test_estimation_territory import A, annual, change

    root = _raw(tmp_path)
    territory = root / "territory"
    territory.mkdir()
    for year in range(2022, 2026):
        annual(territory, year, change(f"01.07.{year}", A, A, 4))
    inputs = tmp_path / "results/inputs"
    s01 = tmp_path / "results/S01"
    inputs.mkdir()
    s01.mkdir()
    keys = [_keys(d)[0] for d in DISTRICTS]
    ars = keys + [CITY, CITY, FREE, FREE, "032410011011"]
    cells = pd.DataFrame(0., index=range(len(ars)), columns=[*AGES, *SIZE, *LIVING, *FAMILY, *SENIOR])
    cells[CELL] = list("abcdefghijklm")
    cells[ARS] = ars
    cells[PARENT] = cells[CELL]
    cells[POP] = cells[RESIDENTS] = cells["M_AGE_25"] = 10.
    cells[OUTSIDE] = 0.
    cells[DWELLINGS_BY_TYPE] = 12.
    cells[HH_ADJ_100] = cells[SIZE[0]] = cells[LIVING[0]] = cells[FAMILY[0]] = cells[SENIOR[2]] = 10.
    write_frame(cells, inputs / "v9_100m_complete.parquet", FIT)
    cells[[PARENT, POP]].rename(columns={POP: "POP_TOTAL_1km_adj"}).to_parquet(
        inputs / "v9_1km_complete.parquet")
    totals = [30] + [10] * 7
    pd.DataFrame(dict(ars=keys, groups=0, sex="all", complete=True, date="2022-05-15",
                      total=totals, private=totals, private_2081=totals, difference=0)).to_csv(
        s01 / "universe_audit.csv", index=False)
    pd.DataFrame(dict(ars=[*keys, FREE], cells=[3, *([1] * 7), 2], crossing_cells=0,
                      published_population=[*totals, 20], harmonized=[*totals, 20],
                      regional_population=[*totals, 0],
                      area_type=["Stadt"] * 8 + ["Gemeindefreies Gebiet"])).to_csv(
        s01 / "geography.csv", index=False)
    rates = pd.MultiIndex.from_product([keys, ["male", "female"], BANDS, CODES],
                                       names=["ars", "sex", "lower_age", "size_code"]).to_frame(index=False)
    rates["persons"] = rates.size_code.eq("PERSON01").astype(int)
    rates.to_parquet(s01 / "private_size.parquet")
    _manifest(s01)
    return tmp_path


def test_federal_lists_alone_do_not_certify_regional_boundaries(study):
    out, info = _run(study, "fixed", "federal")
    assert info["release_status"] == "draft"
    assert "unverified_territory" in info["release_blockers"]
    assert info["territory_status"] == "unverified"
    assert pd.read_csv(out / "balance.csv").territory_status.eq("unverified").all()


def test_single_age_totals_must_match_each_cell_before_calibration(study):
    grid = study / "results/inputs/v9_100m_complete.parquet"
    frame = pd.read_parquet(grid)
    frame.loc[0, "M_AGE_25"] = 0.
    write_frame(frame, grid, FIT)
    with pytest.raises(ValueError, match="single ages"):
        _run(study, "cohort", "bad_age")


@pytest.mark.parametrize("invalid", ["date", "grid", "old_audit", "parent"])
def test_territory_evidence_must_match_the_actual_study_inventory(study, invalid):
    results = study / "results"
    manifest = results / "update-2025/territory/sources.json"
    digest = sha256(results / "inputs/v9_100m_complete.parquet")
    version = "v8" if invalid == "old_audit" else "v9"
    hashes = {f"../../inputs/{version}_100m_complete.parquet": "wrong" if invalid == "grid" else digest}
    if invalid == "parent":
        hashes["../../inputs/v9_1km_complete.parquet"] = "wrong"
    manifest.write_text(json.dumps({
        "date": "2024-12-31" if invalid == "date" else "2025-12-31",
        "sha256": {},
        "audit_sha256": hashes,
    }))
    with pytest.raises(ValueError, match="Territorial"):
        _run(study, "fixed", "mismatched")
    assert not (study / "mismatched").exists()


@pytest.mark.parametrize("fit", [{}, {"ab90_reference": V8}, {"residual_reference": V81},
                                 {"ab90_reference": V8, "residual_reference": V8}])
def test_v9_filename_alone_does_not_establish_production_lineage(study, fit):
    path = study / "results/inputs/v9_100m_complete.parquet"
    write_frame(pd.read_parquet(path), path, fit)
    with pytest.raises(ValueError, match=V9):
        _run(study, "fixed", "mislabeled")
    assert not (study / "mislabeled").exists()


@pytest.mark.parametrize("invalid", ["national_file", "sha256"])
def test_parent_must_match_the_production_extract_report(study, invalid):
    inputs = study / "results/inputs"
    report = {}
    for level in ("100m", "1km"):
        path = inputs / f"v9_{level}_complete.parquet"
        report[level] = {"national_file": f"zensus2022_grid_{level}_de_{V9}.parquet",
                         "file": path.name, "sha256": sha256(path)}
    report["1km"][invalid] = f"zensus2022_grid_1km_de_{V8}.parquet" if invalid == "national_file" else "wrong"
    (inputs / "extract.json").write_text(json.dumps(report))
    with pytest.raises(ValueError, match="Extract report.*1km"):
        _run(study, "fixed", "mixed")
    assert not (study / "mixed").exists()


@pytest.mark.parametrize("invalid", ["missing", "nan", "negative", "wrong_sum"])
def test_invalid_ab90_categories_fail_before_calibration(study, invalid):
    path = study / "results/inputs/v9_100m_complete.parquet"
    frame = pd.read_parquet(path)
    if invalid == "missing":
        frame = frame.drop(columns=SENIOR[1])
    else:
        frame.loc[0, SIZE[1]] = {"nan": float("nan"), "negative": -1., "wrong_sum": 1.}[invalid]
    write_frame(frame, path, FIT)
    with pytest.raises(ValueError, match="Missing v9|Invalid AB90"):
        _run(study, "fixed", "invalid")
    assert not (study / "invalid").exists()


def test_production_ab90_sizes_seed_local_shares_with_fixed_s01_margins(study):
    assert SIZE + LIVING + FAMILY + SENIOR == production._CATEGORIES
    results = study / "results"
    grid = results / "inputs/v9_100m_complete.parquet"
    frame = pd.read_parquet(grid)
    # Three identical population profiles. Only the last two cells contain pairs.
    cols = [HH_ADJ_100, *SIZE[:2], *LIVING[:2], *FAMILY[:2], SENIOR[2]]
    frame.loc[frame[CELL].isin(["i", "j"]), cols] = [5, 0, 5, 0, 5, 0, 5, 5]
    write_frame(frame, grid, FIT)
    s01 = results / "S01"
    rates = pd.read_parquet(s01 / "private_size.parquet")
    rates.loc[rates.ars.eq(CITY) & rates.size_code.eq("PERSON02"), "persons"] = 1
    rates.to_parquet(s01 / "private_size.parquet", index=False)
    _manifest(s01)
    (results / "update-2025/territory/sources.json").write_text(json.dumps({
        "date": "2025-12-31", "sha256": {}, "audit_sha256": {"../../inputs/" + grid.name: sha256(grid)},
    }))
    out, _ = _run(study, "fixed", "prior")
    # 30 census residents, half in pairs under S01, against 50 annual residents.
    row = pd.read_csv(out / "balance.csv", dtype={"ars": str}).set_index("ars").loc[CITY]
    assert row.households_v9 == 20
    assert row.households_model_2022 == pytest.approx(22.5)
    assert row.household_method_effect == pytest.approx(2.5)
    assert row.household_change == pytest.approx(15.)
    cells = pd.read_parquet(out / "cells_100m.parquet").set_index(CELL).loc[["a", "i", "j"]]
    assert cells["reference_2022_" + SIZE[0]].tolist() == [10, 0, 0]
    assert cells.loc["a", SIZE[0]] > cells.loc["i", SIZE[0]] > 0
    assert cells[SIZE[0]].sum() == pytest.approx(25)
    assert cells[SIZE[1]].sum() == pytest.approx(12.5)


@pytest.mark.parametrize("method", ["fixed", "cohort"])
def test_checked_replay_preserves_inputs_and_separates_territory(study, method):
    grid = study / "results/inputs/v9_100m_complete.parquet"
    baseline = pd.read_parquet(grid)
    baseline["RegioStaR7"] = baseline[ARS].map({CITY: 72}).fillna(74)
    baseline["RegioStaR2"] = baseline[ARS].map({CITY: 1}).fillna(2)
    write_frame(baseline, grid, FIT)
    territory = study / "results/update-2025/territory"
    pd.DataFrame([dict(source="gazette", level="Gemeinde", old=FREE, new=CITY, kind=2, name="City",
                       legal="2024-03-01", effective="2024-03-01")]).to_csv(
        territory / "supplement.csv", index=False)
    proof = pd.DataFrame([dict(cell_id="k", effective="2024-03-01", ars=CITY, source="map")])
    proof.to_csv(territory / "evidence.csv", index=False)
    out, info = _run(study, method, "first")
    assert info["baseline_version"] == "v9_ab90_midctrl_dn"
    for level in ("100m", "1km"):
        key = f"inputs/v9_{level}_complete.parquet"
        assert info["inputs_sha256"][key] == sha256(study / "results" / key)
    balance = pd.read_csv(out / "balance.csv")
    assert balance.dwellings.to_numpy() == pytest.approx(balance.dwellings_2025.to_numpy())
    # All 400 residents in this fixture live alone, with 21 dwellings per municipality.
    assert balance.uncovered_households.sum() == pytest.approx(400 - 8 * 21)
    assert "uncovered_households" in info["release_blockers"]
    for level in ("100m", "1km"):
        grid = pd.read_parquet(out / f"cells_{level}.parquet")
        assert grid.dwellings.sum() == pytest.approx(balance.dwellings_2025.sum())
        assert grid.dwelling_prior.sum() == pytest.approx(grid.dwellings.sum())
    assert {"residents_v9", "outside_v9", "households_v9", "minimum_gap_v9",
            "open_size_residual_v9", "open_size_households_v9"} <= set(balance)
    assert not any(c.endswith("_v8") for c in balance)
    assert info["release_status"] == "draft"
    assert info["territory_status"] == "unresolved"
    assert "unresolved_territory" in info["release_blockers"]
    assert info["control_count"] == 272 and info["max_abs_error"] < 1e-6
    assert info["population"]["residents"] == pytest.approx(400)
    assert info["coverage"]["unassigned_cells_2022"] == 1
    assert info["coverage"]["context_cells_2022"] == 1
    for name in ("supplement.csv", "evidence.csv"):
        assert info["inputs_sha256"][f"update-2025/territory/{name}"] == sha256(territory / name)
    excluded = pd.read_parquet(out / "excluded_2022.parquet")
    assert set(excluded[CELL]) == {"l", "m"}
    frame = pd.read_parquet(out / "cells_100m.parquet").set_index(CELL)
    assert frame.index.is_unique and set(frame.index) == set("abcdefghijk")
    assert frame["reference_2022_" + HH_ADJ_100].eq(10).all()
    assert frame[DWELLINGS_BY_TYPE].eq(12).all()
    assert frame.loc["k", ARS] == CITY and frame.loc["k", POP] == pytest.approx(12.5)
    assert frame.loc["k", ["RegioStaR7", "RegioStaR2"]].tolist() == [72, 1]
    assert frame.loc["b", ["RegioStaR7", "RegioStaR2"]].tolist() == [74, 2]
    assert frame.method.unique().tolist() == [method]
    assert pd.read_csv(out / "territory_unresolved.csv").cell_id.tolist() == ["l"]
    free = pd.read_csv(out / "unincorporated.csv", dtype={"ars": str}).iloc[0]
    assert free.ars == FREE and free.cells == 2 and free.transferred == free.unassigned == 1
    for name, digest in info["outputs_sha256"].items():
        assert sha256(out / name) == digest
    repeat, replay = _run(study, method, "repeat")
    assert info["inputs_sha256"] == replay["inputs_sha256"]
    pd.testing.assert_frame_equal(frame, pd.read_parquet(repeat / "cells_100m.parquet").set_index(CELL))
    with pytest.raises(FileExistsError):
        _run(study, method, "first")


def test_partial_boundary_does_not_remove_or_double_existing_cells(study):
    from test_estimation_territory import annual, change

    folder = study / "results/update-2025/territory"
    annual(folder, 2024, change("01.03.2024", CITY, OTHER, 2),
           change("01.03.2024", CITY, CITY, 2))
    out, info = _run(study, "fixed", "draft")
    unresolved = pd.read_csv(out / "territory_unresolved.csv")
    assert set(unresolved.cell_id) == {"a", "i", "j"}
    assert info["release_status"] == "draft"
    frame = pd.read_parquet(out / "cells_100m.parquet")
    assert frame.loc[frame[ARS].eq(CITY), POP].tolist() == pytest.approx([50 / 3] * 3)
    assert frame[POP].sum() == pytest.approx(400)
    balance = pd.read_csv(out / "balance.csv", dtype={"ars": str}).set_index("ars")
    assert pd.isna(balance.loc[CITY, "s01_2022_total"])


@pytest.mark.parametrize("kind,renumber", [(1, False), (2, False), (2, True)])
def test_only_complete_mergers_pool_absolute_members_before_calculating_shares(study, kind, renumber):
    from test_estimation_territory import annual, change

    first, second = "031015401001", "031015401002"
    folder = study / "results/update-2025/territory"
    current = "031015401003" if renumber else first
    if renumber:
        annual(folder, 2023, change("01.03.2023", first, current, 3))
    annual(folder, 2024, change("01.03.2024", current, CITY, kind),
           change("01.03.2024", second, CITY, 1))
    if kind == 2:
        # A map can place every observed cell without proving a complete merger.
        pd.DataFrame([dict(cell_id="a", effective="2024-03-01", ars=CITY, source="map")]).to_csv(
            folder / "evidence.csv", index=False)
    path = study / "results/inputs/v9_100m_complete.parquet"
    frame = pd.read_parquet(path)
    changing = frame[CELL].isin(["a", "i", "j"])
    frame.loc[changing, ARS] = [first, second, second]
    frame.loc[changing, [HH_ADJ_100, SIZE[0], SIZE[1], LIVING[0], LIVING[1],
                         FAMILY[0], FAMILY[1], SENIOR[2]]] = [6, 2, 4, 2, 4, 2, 4, 6]
    write_frame(frame, path, FIT)
    s01 = study / "results/S01"
    for name in ("geography.csv", "universe_audit.csv"):
        path = s01 / name
        data = pd.read_csv(path, dtype={"ars": str})
        original = data.loc[data.ars.eq(CITY)]
        counts = (["regional_population", "harmonized", "published_population"]
                  if name == "geography.csv" else ["total", "private", "private_2081"])
        merged = pd.concat([original.assign(ars=first), original.assign(ars=second)], ignore_index=True)
        if name == "geography.csv":
            merged["cells"] = [1, 2]
        for column in counts:
            merged[column] = [10, 20]
        pd.concat([data.loc[data.ars.ne(CITY)], merged]).to_csv(path, index=False)
    rates = pd.read_parquet(s01 / "private_size.parquet")
    old = rates.loc[rates.ars.eq(CITY)]
    pairs = old.assign(ars=second, persons=3 * old.size_code.eq("PERSON02").astype(int))
    pd.concat([rates.loc[rates.ars.ne(CITY)], old.assign(ars=first), pairs]).to_parquet(
        s01 / "private_size.parquet", index=False)
    _manifest(s01)
    out, info = _run(study, "fixed", "merger")
    assert info["coverage"]["transferred_cells"] == 3
    balance = pd.read_csv(out / "balance.csv", dtype={"ars": str}).set_index("ars")
    assert balance.loc[CITY, "target"] == 50
    cells = pd.read_parquet(out / "cells_100m.parquet")
    city = cells.loc[cells[ARS].eq(CITY)]
    assert set(city[CELL]) == {"a", "i", "j"}
    if kind == 1:
        assert balance.loc[CITY, "s01_2022_total"] == 30
        assert city[SIZE[0]].sum() == pytest.approx(12.5)
        assert city[SIZE[1]].sum() == pytest.approx(18.75)
    else:
        assert pd.isna(balance.loc[CITY, "s01_2022_total"])
        assert city[SIZE[0]].sum() == pytest.approx(0)
        assert city[SIZE[1]].sum() == pytest.approx(25)


def _buildings(study, before, after):
    spatial = study / "results/update-2025/spatial"
    spatial.mkdir()
    for year, volumes in [(2022, before), (2025, after)]:
        buildings = pd.DataFrame(dict(ars=CITY, cell_id=list(volumes), year=year,
                                      residential_volume=list(volumes.values())))
        if year == 2025:
            buildings["confirmed"] = True
            buildings["demolished"] = buildings.residential_volume.eq(0)
            buildings["residents_per_m3"] = 1.
        buildings.to_parquet(spatial / f"buildings_{year}.parquet")
    return spatial


def test_capacity_retains_new_cells_and_keeps_demolitions_empty_even_for_missing_cohorts(study):
    grid = study / "results/inputs/v9_100m_complete.parquet"
    baseline = pd.read_parquet(grid)
    baseline["RegioStaR7"] = baseline[ARS].map({CITY: 72}).fillna(74)
    baseline["RegioStaR2"] = baseline[ARS].map({CITY: 1}).fillna(2)
    write_frame(baseline, grid, FIT)
    _buildings(study, {"a": 10, "i": 10, "j": 10, NEW: 0}, {"a": 0, "i": 20, NEW: 10})
    out, info = _run(study, "capacity", "capacity")
    cells = pd.read_parquet(out / "cells_100m.parquet").set_index(CELL)
    assert info["method"] == "capacity" and info["max_abs_error"] < 1e-6
    assert cells.loc["a", POP] == 0
    assert cells.loc["a", "dwellings"] == 0
    assert cells.loc[NEW, DWELLINGS_BY_TYPE] == 0
    assert cells.loc["i", POP] > cells.loc["j", POP] > 0
    assert cells.loc[NEW, POP] > 0 and cells.loc[NEW, POP] == cells.loc[NEW, "unresolved"]
    assert cells.loc[NEW, PARENT] == "CRS3035RES1000mN3172000E4366000"
    assert not cells.loc[NEW, "complete_parent"]
    assert not cells.loc[NEW, "has_reference_2022"]
    assert cells.loc[NEW, ["RegioStaR7", "RegioStaR2"]].tolist() == [72, 1]
    assert cells.loc["a", "has_reference_2022"]
    assert info["release_status"] == "draft"
    assert cells.loc["a", "reference_2022_" + POP] == 10
    assert cells[POP].sum() == pytest.approx(400)
    assert info["spatial"]["capacity"]["unknown"] == 1


def test_estip_blends_the_difference_from_capacity_without_reaging(study):
    folder = _buildings(study, {"a": 10, "i": 10, "j": 10}, {"a": 0, "i": 10, "j": 10})
    baseline = pd.DataFrame(dict(ars=CITY, cell_id=["a", "i", "j"], year=2023,
                                 residents=[20., 10., 10.], method="capacity"))
    baseline.to_parquet(folder / "capacity_2023.parquet")
    for year, counts in [(2023, [0., 10., 10.]), (2025, [20., 20., 0.])]:
        baseline.drop(columns="method").assign(year=year, source="estip", residents=counts).to_parquet(
            folder / f"estip_{year}.parquet")
    out, info = _run(study, "estip", "estip", "--alpha", "0.5")
    frame = pd.read_parquet(out / "cells_100m.parquet").set_index(CELL)
    assert info["method"] == "estip" and info["spatial"]["alpha"] == 0.5
    assert frame.loc[["a", "i", "j"], POP].tolist() == pytest.approx([0, 37.5, 12.5])
    assert frame.loc["i", "M_AGE_29"] > 0
    assert frame.loc["b", POP] == pytest.approx(50)
    assert info["max_abs_error"] < 1e-6


def test_missing_or_unmatched_spatial_data_cannot_be_substituted(study):
    with pytest.raises(FileNotFoundError, match="buildings_2022"):
        _run(study, "capacity", "missing")
    folder = _buildings(study, {"a": 10}, {"a": 10})
    with pytest.raises(FileNotFoundError, match="2023"):
        _run(study, "estip", "missing", "--alpha", "0.25")
    path = folder / "buildings_2025.parquet"
    pd.read_parquet(path).assign(year=2024).to_parquet(path)
    with pytest.raises(ValueError, match="2025"):
        _run(study, "capacity", "wrong")
    pd.read_parquet(path).assign(year=2025, ars=OTHER).to_parquet(path)
    with pytest.raises(ValueError, match="ARS"):
        _run(study, "capacity", "wrong")
    assert not (study / "wrong").exists() and not (study / "missing").exists()


def _as_release(study, prefix, fit, frame=None):
    """Name the extracts after a release and give the 100 m file its production metadata."""
    inputs = study / "results/inputs"
    grid = inputs / f"{prefix}_100m_complete.parquet"
    (inputs / "v9_100m_complete.parquet").rename(grid)
    (inputs / "v9_1km_complete.parquet").rename(inputs / f"{prefix}_1km_complete.parquet")
    write_frame(pd.read_parquet(grid) if frame is None else frame, grid, fit)


FIT_2022 = dict(ab90_reference=V8, household_rule="noise_anchors", residual_reference=V8,
                household_strength=.75, household_gap_tolerance=1.41, cell_ages="fine_age_groups")


@pytest.mark.parametrize("field", ["household_strength", "household_gap_tolerance", "cell_ages", "household_rule"])
def test_incomplete_2022_fit_is_rejected(study, field):
    _as_release(study, CLEANCENSUS_2022, {k: v for k, v in FIT_2022.items() if k != field})
    with pytest.raises(ValueError, match="production metadata"):
        _run(study, "fixed", "wrong")


@pytest.mark.parametrize("prefix,release,fit", [
    ("v9", V9, FIT), ("v10", V10, FIT10), ("cleancensus_2022", CLEANCENSUS_2022, FIT_2022)])
def test_release_chains_are_accepted_and_named(study, prefix, release, fit):
    inputs = study / "results/inputs"
    _as_release(study, prefix, fit)
    report = {}
    for level in ("100m", "1km"):
        path = inputs / f"{prefix}_{level}_complete.parquet"
        filename = (f"cleancensus_2022_{level}.parquet" if release == CLEANCENSUS_2022
                    else f"zensus2022_grid_{level}_de_{release}.parquet")
        report[level] = {"national_file": filename,
                         "file": path.name, "sha256": sha256(path)}
    (inputs / "extract.json").write_text(json.dumps(report))
    out, info = _run(study, "fixed", "release")
    assert info["baseline_version"] == release
    assert info["product"] == f"CleanCensus annual estimate from {prefix}"
    assert f"inputs/{prefix}_100m_complete.parquet" in info["inputs_sha256"]
    balance = pd.read_csv(out / "balance.csv")
    named = ["residents", "outside", "households", "minimum_gap", "open_size_residual", "open_size_households"]
    assert {f"{name}_{prefix}" for name in named} <= set(balance)
    assert {f"context_residents_{prefix}", f"unassigned_residents_{prefix}"} <= set(info["coverage"])
    assert f"residents_{prefix}" in pd.read_csv(out / "unincorporated.csv")
    # Nothing in the run names the other release.
    other = "v10" if prefix == "v9" else "v9"
    assert not any(c.endswith("_" + other) for c in balance)
    text = json.dumps([info["assumptions"], info["coverage"]])
    assert other not in text and prefix in text


@pytest.mark.parametrize("prefix,fit", [
    ("v10", {"ab90_reference": V8, "residual_reference": V82}),
    ("v10", {"ab90_reference": V8, "household_rule": "private_floors"}),
    ("v9", {**FIT, "household_rule": "private_floors"}),
    # Complete metadata of one release under the name of the other.
    ("v9", FIT10),
    ("v10", FIT),
])
def test_other_production_metadata_is_rejected_naming_the_accepted_releases(study, prefix, fit):
    _as_release(study, prefix, fit)
    with pytest.raises(ValueError, match=f"{V9}.*{V10}|{V10}.*{V9}"):
        _run(study, "fixed", "mislabeled")
    assert not (study / "mislabeled").exists()


def test_extracts_of_two_releases_side_by_side_are_rejected(study):
    inputs = study / "results/inputs"
    write_frame(pd.read_parquet(inputs / "v9_100m_complete.parquet"),
                inputs / "v10_100m_complete.parquet", FIT10)
    with pytest.raises(ValueError, match="one release"):
        _run(study, "fixed", "both")
    assert not (study / "both").exists()
