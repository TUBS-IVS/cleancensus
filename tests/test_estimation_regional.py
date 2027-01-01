"""Regression tests for the optional regional calibration."""

import json

import numpy as np
import pandas as pd
import pytest
from scipy.optimize import linprog

from cleancensus.estimation import (
    calibration as cal,
    households as h,
    regional,
    seniors,
)


def test_nearly_dependent_free_cells_do_not_force_an_unbounded_correction():
    # One constraint can only be adjusted through a near-zero coefficient.
    # Solving it exactly would move the second cell beyond the housing limit.
    q = np.array([[1., 0.], [0., 1e-8], [0., 1.]])
    step = np.array([3e-7, 0., 1e-8])
    hi = np.array([0.05, 0.05, 1e-8])
    fixed, path = cal._polish(step, q, -hi, hi)
    assert path == "1e-06"
    assert np.abs(q.T @ fixed).max() < 1e-7
    assert np.all(np.abs(fixed) <= hi)
    np.testing.assert_array_equal(fixed[1:], step[1:])


def test_the_exact_fit_finds_the_optimum_with_many_cells_at_their_limits():
    """Half of the cells cannot grow, and one sum rests on them almost alone. This is where the quick fit misses the sums."""
    rng = np.random.default_rng(4)
    n, m = 2000, 25
    lower, upper = np.full(n, -.05), np.where(rng.random(n) < .5, 0., .05)
    sums = rng.normal(size=(n, 12))
    sums[:, 0] = np.where(upper == 0, 1., 1e-6)
    q = np.linalg.qr(sums)[0]
    b, target = rng.normal(size=(n, m)) / 10, rng.normal(size=m) * 2
    x = cal.constrained(q, b, target, lower, upper, .1)
    assert (x >= lower).all() and (x <= upper).all() and np.abs(q.T @ x).max() < 1e-8
    # No other allowed choice is better: the best one against the slope of the misfit gains nothing.
    slope = x + b @ (b.T @ x - target) / .1
    best = linprog(slope, A_eq=q.T, b_eq=np.zeros(12), bounds=np.column_stack([lower, upper]))
    misfit = x @ x / 2 + ((b.T @ x - target) ** 2).sum() / .2
    assert best.success and slope @ x - best.fun < 1e-6 * misfit


def test_local_shares_capacity_and_fixed_cells(monkeypatch):
    # Identical local profiles leave one transferable direction between districts.
    n = 6
    cols = list(dict.fromkeys([*cal.AGETOTAL, *cal.HH]))
    z = pd.DataFrame(0.0, index=range(n), columns=cols)
    z[h.CELL] = list("abcdef")
    z[
        [
            h.POP,
            "private_estimate",
            "M_AGE_40",
            "private_M_AGE_40",
            h.SIZE[0],
            h.HH_ADJ_100,
        ]
    ] = 10.0
    z["dwellings"] = [12.0, 12.0, 10.1, 10.0, 12.0, 12.0]
    z["adult_shortfall"] = z["outside_estimate"] = z["children_target"] = 0.0
    z["pooled"] = [False] * 4 + [True, False]
    z["has_reference_2022"] = [True] * 5 + [False]
    prior = pd.DataFrame(
        {"population": [8.0, 52.0], "hh": np.nan, "one": np.nan, "two": np.nan},
        index=["A", "B"],
    )
    weights = pd.DataFrame(
        {"cell_id": z[h.CELL], "weight": 1.0, "district": list("AABBBB")}
    )
    diagnostics = []
    out = cal.calibrate(z, cal.weights_for(z, prior, weights), prior, diagnostics=diagnostics)
    assert len(diagnostics) == 1
    assert diagnostics[0]["path"] in {"1e-11", "1e-06", "none", "constrained"}
    assert diagnostics[0]["max_abs_margin_residual"] < 1e-6
    assert out[h.POP].sum() == pytest.approx(60)
    assert out.loc[2, h.POP] == pytest.approx(10.1)
    assert out.loc[3:, h.POP].eq(10).all()
    np.testing.assert_allclose(out[h.SIZE[0]], out[h.POP])
    # If the quick fit misses the sums, the exact one finds the same grid.
    with monkeypatch.context() as patch:
        patch.setattr(cal, "_polish", lambda step, *_: (step + 1e-3, "none"))
        exact = cal.calibrate(z, cal.weights_for(z, prior, weights), prior, diagnostics=diagnostics)
    assert diagnostics[1]["path"] == "constrained"
    np.testing.assert_allclose(exact[h.POP], out[h.POP], atol=1e-5)
    weights.loc[0, "weight"] = 0.75
    with pytest.raises(ValueError, match="sum to one"):
        cal.weights_for(z, prior, weights)


def test_regional_housing_cannot_exceed_confirmed_site_capacity():
    cells = pd.DataFrame({
        h.CELL: ["a", "b"], h.ARS: ["town", "town"], h.PARENT: ["P", "P"],
        h.DWELLINGS_BY_TYPE: [100., 98.], h.HH_ADJ_100: [50., 50.],
    })
    changes = pd.DataFrame({
        "cell_id": ["a"], "status": ["changed"], "volume_change": [100.], "change": [1.],
    })
    h.fit_dwellings(cells, pd.Series({"town": 200.}), changes)
    np.testing.assert_allclose(cells.dwellings, [101., 99.])
    result = cal.redistribute(
        cells.dwellings.to_numpy(), cells[h.HH_ADJ_100].to_numpy(),
        np.array([0, 1]), np.eye(2), [180., 20.], cells.dwelling_site_limit.to_numpy(),
    )
    np.testing.assert_allclose(result, [101., 99.])


def test_age_refinement_keeps_status_even_with_empty_age_columns():
    cells = pd.DataFrame(0.0, index=range(2), columns=[*h.AGES, *cal.PRIV])
    cells["F_AGE_80"] = [5.0, 3.0]
    cells["private_F_AGE_80"] = [3.0, 2.0]
    totals = pd.DataFrame(0.0, index=range(101), columns=["male", "female"])
    totals.loc[[80, 85], "female"] = [2.0, 6.0]
    out = cal.refine(cells, totals)
    np.testing.assert_allclose(out["F_AGE_85"].sum(), 6.0)
    np.testing.assert_allclose(out[cal.PRIV].sum(axis=1), [3, 2])
    np.testing.assert_allclose(out[h.AGES].sum(axis=1), [5, 3])
    totals.loc[85, "female"] = 5.0
    with pytest.raises(ValueError, match="margins"):
        cal.refine(cells, totals)


def test_status_is_balanced_between_cells_of_one_parent_only():
    frame = pd.DataFrame(
        {
            "ars": ["town"] * 2,
            "parent": "P",
            "resolution": "100m",
            "households": 1.0,
            "hh_1": 1.0,
            "private_estimate": 1.0,
            "adults": 1.0,
        }
    )
    for key in ["hh_2", "hh_3", "hh_4", "hh_5", "hh_6plus", "size_6plus_members"]:
        frame[key] = 0.0
    for sex in ("male", "female"):
        for band in ("65_69", "70_74", "75_79", "80_100"):
            frame[f"private_{sex}_{band}"] = 0.0
    frame["private_male_65_69"] = [1.0, 0.0]
    frame[h.SENIOR] = [[0.0, 0.0, 1.0], [1.0, 0.0, 0.0]]
    result, n = seniors.balance(frame, 0.0)
    assert n == 2
    np.testing.assert_allclose(result, [[1.0, 0.0, 0.0], [0.0, 0.0, 1.0]])
    frame.loc[1, "ars"] = "other"
    with pytest.raises(ValueError, match="municipal"):
        seniors.balance(frame, 0.0)


def test_wrong_prior_date_and_compounded_run_are_rejected(tmp_path):
    (tmp_path / "prior.csv").write_text(
        "ars,district,prior_date\n000000000001,A,2025-12\n"
    )
    (tmp_path / "ages.csv").write_text(
        "ars,start,year,male,female\n000000000001,0,2025,2,2\n"
    )
    with pytest.raises(ValueError, match="previous December"):
        regional.load_inputs(tmp_path, 2025, {"000000000001"})
    (tmp_path / "manifest.json").write_text(
        json.dumps(dict(year=2025, reference_date="2025-12-31", method=regional.METHOD))
    )
    with pytest.raises(ValueError, match="uncalibrated"):
        regional.run(tmp_path, tmp_path, tmp_path / "out")
    assert not (tmp_path / "out").exists()


def test_normal_export_derives_missing_support_without_marking_new_sites_as_old():
    cells = pd.DataFrame(0.0, index=range(2), columns=cal.PRIV)
    cells["private_M_AGE_40"] = [1.0, 2.0]
    cells[h.HH_ADJ_100] = 2.0
    cells[h.REF + h.POP] = [2.0, np.nan]
    cells["method"] = "cohort"
    regional.add_support(cells)
    assert cells.has_reference_2022.tolist() == [True, False]
    assert cells.adult_shortfall.tolist() == [1.0, 0.0]
    cells["has_reference_2022"] = False
    regional.add_support(cells)
    assert not cells.has_reference_2022.any()


def test_legacy_capacity_zero_is_ambiguous():
    cells = pd.DataFrame({h.REF + h.POP: [0.0], "method": ["capacity"]})
    with pytest.raises(ValueError, match="has_reference_2022"):
        regional.add_support(cells)


def test_child_targets_must_match_both_year_and_grid(tmp_path):
    path = tmp_path / "with_minors_soft.parquet"
    data = pd.DataFrame(dict(year=[2025], grid_sha256=["abc"], with_minors_by_size=[1.0]))
    data.to_parquet(path)
    assert regional.load_children(path, 2025, "abc").with_minors_by_size.item() == 1
    for year, checksum in [(2024, "abc"), (2025, "old")]:
        with pytest.raises(ValueError, match="year and annual grid"):
            regional.load_children(path, year, checksum)


CHECKED = dict(
    release_status="checked",
    release_blockers=[],
    coverage_status="complete",
    territory_status="checked",
    conflict_status="clear",
)


@pytest.mark.parametrize(
    "field",
    ["release_status", "release_blockers", "coverage_status", "territory_status"],
)
def test_missing_status_blocks_calibration(tmp_path, field):
    status = CHECKED.copy()
    del status[field]
    assert_blocked(tmp_path, status)


@pytest.mark.parametrize(
    "change",
    [
        {"release_status": "draft"},
        {"release_status": "unknown"},
        {"release_blockers": ["unresolved_persons"]},
        {"release_blockers": None},
        {"release_blockers": {}},
        {"coverage_status": "partial"},
        {"territory_status": "unverified"},
        {"territory_status": "unresolved"},
        {"territory_status": "modelled"},
        {"conflict_status": "open"},
        {"conflicts": dict(unassigned_ars=["031010000000"], unresolved_cells=0)},
    ],
)
def test_annual_blocker_survives_calibration(tmp_path, change):
    assert_blocked(tmp_path, CHECKED | change)


def assert_blocked(tmp_path, status):
    meta = dict(
        year=2025,
        reference_date="2025-12-31",
        method="cohort",
        coverage={},
        conflicts=dict(unassigned_ars=[], unresolved_cells=0),
    )
    (tmp_path / "manifest.json").write_text(json.dumps(meta | status))
    with pytest.raises(ValueError, match="coverage"):
        regional.run(tmp_path, tmp_path, tmp_path / "out")
    assert not (tmp_path / "out").exists()


@pytest.fixture
def regional_case(tmp_path):
    annual, inputs = tmp_path / "annual", tmp_path / "inputs"
    inputs.mkdir()
    town, other = "031010000000", "031020000000"
    # Ten two-person households per cell, four with a minor. The separate
    # family signal accounts for only two of those households.
    cells = pd.DataFrame(0.0, index=range(5), columns=[*cal.AGETOTAL, *cal.HH])
    cells[h.CELL] = list("abcde")
    cells[h.ARS] = [town] * 2 + [other] * 3
    cells[h.PARENT] = list("PPQQQ")
    cells["year"], cells["method"] = 2025, "fixed"
    cells[h.POP] = cells["private_estimate"] = 20.0
    cells["M_AGE_40"] = cells["private_M_AGE_40"] = 16.0
    cells["F_AGE_10"] = cells["private_F_AGE_10"] = 4.0
    cells[h.OUTSIDE] = cells["outside_estimate"] = cells["unresolved"] = 0.0
    cells[[*h.HOUSEHOLDS, *[c.removesuffix("_adj") for c in h.HOUSEHOLDS]]] = 10.0
    cells[[h.SIZE[1], h.SENIOR[2], h.RENT_100]] = 10.0
    cells[[h.FAMILY[1], h.LIVING[1]]] = 6.0
    cells[[h.FAMILY[3], h.LIVING[4]]] = 4.0
    cells[h.MINORS[3]] = 2.0
    cells["dwelling_prior"] = cells["dwellings"] = 12.0
    cells["dwelling_shortfall"] = cells["uncovered_households"] = 0.0
    cells[h.REF + "minimum_gap"] = 0.0
    ref = [h.POP, h.OUTSIDE, h.HH_ADJ_100, *h.SIZE, *h.SENIOR, *h.LIVING, *h.FAMILY]
    cells = cells.join(cells[ref].add_prefix(h.REF))

    ages = pd.MultiIndex.from_product(
        [[town, other], h.AGE_MIN], names=["ars", "start"]
    ).to_frame(index=False)
    count = ages.ars.map({town: 2, other: 3})
    ages["year"] = 2025
    ages["male"] = ages.start.eq(40) * count * 16
    ages["female"] = ages.start.eq(10) * count * 4
    ages.to_csv(inputs / "ages.csv", index=False)
    targets = ages.rename(columns={"start": "age_min"}).melt(
        id_vars=["ars", "age_min", "year"], var_name="sex", value_name="residents"
    )
    h.export_year(cells, annual, 2025, controls=targets, metadata=CHECKED)

    (inputs / "prior.csv").write_text(
        "ars,district,prior_date,population,hh,one,two,stock\n"
        f"{town},A,2024-12,20,11,,,16\n"
        f"{town},B,2024-12,20,9,,,8\n"
        f"{other},C,2024-12,60,,,,\n"
    )
    keys = cells[[h.CELL, h.ARS, h.PARENT]].copy()
    keys.columns = ["cell_id", "ars", "parent"]
    weights = keys[["cell_id", "ars"]].assign(district=list("ABCCC"), weight=1.0)
    weights.to_parquet(inputs / "district_weights.parquet")
    weights.to_csv(inputs / "stock_zones.csv", index=False)
    keys["control_id"] = ["a", "b", "pool", "pool", "e"]
    keys["resolution"] = np.where(keys.control_id.eq("pool"), "1km_within_ars", "100m")
    keys.to_parquet(inputs / "control_keys.parquet")
    children = (
        keys.groupby("control_id").size().mul(4.0).to_frame("with_minors_by_size")
    )
    children["with_minors_soft"] = children.with_minors_by_size
    children["year"] = 2025
    children["grid_sha256"] = h.sha256(annual / "cells_100m.parquet")
    children.to_parquet(inputs / "with_minors_soft.parquet")
    return annual, inputs, tmp_path / "out"


def test_minor_bounds_use_the_same_six_plus_sizes_as_senior_solver():
    # One six-person and one seven-person household. The latter can include six minors.
    controls = pd.DataFrame([dict(hh_6plus=2., size_6plus_members=13.,
                                  hh_5=0., hh_4=0., hh_3=0., hh_2=0.,
                                  private_estimate=13., adults=7.)])
    lower, upper = regional.bounds(controls)
    assert lower.iloc[0] == pytest.approx(1.)
    assert upper.iloc[0] == pytest.approx(2.)


def test_optional_sites_transfer_private_and_child_profiles(regional_case):
    annual, inputs, out = regional_case
    path = annual / "cells_100m.parquet"
    cells = pd.read_parquet(path)
    cells["has_reference_2022"] = cells[h.CELL].ne("a")
    cells.to_parquet(path, index=False)
    manifest = json.loads((annual / "manifest.json").read_bytes())
    digest = h.sha256(path)
    manifest["outputs_sha256"][path.name] = digest
    (annual / "manifest.json").write_text(json.dumps(manifest))
    children = inputs / "with_minors_soft.parquet"
    pd.read_parquet(children).assign(grid_sha256=digest).to_parquet(children)
    prior = regional.read_csv(inputs / "prior.csv")
    prior.loc[0, "population"] = 40
    prior["stock"] = prior["hh"] = np.nan
    prior.drop(index=1).to_csv(inputs / "prior.csv", index=False)
    weights = inputs / "district_weights.parquet"
    d = pd.read_parquet(weights)
    d.loc[d.district.eq("B"), "district"] = "A"
    d.to_parquet(weights)
    evidence = pd.DataFrame(dict(
        cell_id=cells[h.CELL], ars=cells[h.ARS], year=2025, grid_sha256=digest,
        local_housing_m2=[0., 50., 2., 2., 0.], osm_home=False,
        other_use=True, all_moved=True, weight_before=0., weight_after=10.,
        inherited_across=10.,
    ))
    evidence.to_parquet(inputs / "site_evidence.parquet")
    regional.run(annual, inputs, out)
    adjusted = pd.read_parquet(out / path.name).set_index(h.CELL)
    np.testing.assert_allclose(adjusted.loc[["a", "b"], h.POP], [19, 21])
    np.testing.assert_allclose(adjusted.loc[["a", "b"], "dwellings"], [11.4, 12.6])
    soft = pd.read_parquet(out / children.name)
    np.testing.assert_allclose(soft.loc[["a", "b"], "with_minors_by_size"], [3.8, 4.2])
    receipt = json.loads((out / "manifest.json").read_bytes())
    assert receipt["site_corrections"] == 1
    assert receipt["outputs_sha256"]["site_transfers.csv"] == h.sha256(out / "site_transfers.csv")


def test_regional_run_preserves_margins_and_counts_pool_once(regional_case, caplog):
    annual, inputs, out = regional_case
    regional.run(annual, inputs, out)
    cells = pd.read_parquet(out / "cells_100m.parquet").set_index(h.CELL)
    # Unchanged population prior. Shifting d households from B to A minimizes
    # (1 + 0.1) * (2d)^2 / 20 + 0.25 * (d - 0.5)^2 / 10 after clipping.
    d = 5 / 98
    expected = np.array([10 + d, 10 - d, 10, 10, 10])
    np.testing.assert_allclose(cells[h.HH_ADJ_100], expected)
    np.testing.assert_allclose(cells[h.POP], 2 * expected)
    np.testing.assert_allclose(cells.dwellings, [12.6, 11.4, 12, 12, 12])
    assert cells.loc[["a", "b"], "spatial_model"].eq("prior_district_shares").all()
    assert cells.loc[["c", "d", "e"], "spatial_model"].eq("fixed").all()
    balance = regional.read_csv(out / "balance.csv").set_index("ars")
    np.testing.assert_allclose(
        balance.loc[
            ["031010000000", "031020000000"],
            [
                "residents",
                "private_estimate",
                "outside_estimate",
                "households",
                "dwellings",
            ],
        ],
        [[40, 40, 0, 20, 24], [60, 60, 0, 30, 36]],
    )
    controls = pd.read_parquet(out / "household_controls.parquet")
    pooled = pd.read_parquet(out / "pooled_controls.parquet")
    assert pooled.index.tolist() == ["pool"]
    assert controls.source_cells.to_dict() == {"a": 1, "b": 1, "pool": 2, "e": 1}
    assert controls.households.sum() == pytest.approx(50)
    assert controls.loc["pool", "adults"] == 32
    assert controls.loc["pool", "households"] == pooled.loc["pool", h.HH_ADJ_100] == 20
    minors = pd.read_parquet(out / "with_minors_soft.parquet")
    assert minors.with_minors_by_size.sum() == pytest.approx(20)
    assert minors.loc["pool", "with_minors_by_size"] == 8
    for bound in ["lower", "upper"]:
        np.testing.assert_allclose(minors.with_minors_by_size, minors[bound])
    parents = pd.read_parquet(out / "cells_1km.parquet").set_index(h.PARENT)
    families = [c.replace("100m", "1km") for c in h.MINORS]
    np.testing.assert_allclose(parents.loc[["P", "Q"], families].sum(axis=1), [4, 6])
    manifest = json.loads((out / "manifest.json").read_text())
    solver = manifest["solver"]
    assert sum(solver["paths"].values()) == len(solver["municipalities"]) > 0
    for item in solver["municipalities"]:
        assert solver["paths"][item["path"]] > 0
        assert item["ars"] in set(cells[h.ARS])
        assert item["max_abs_margin_residual"] < 1e-6
    assert {key: manifest[key] for key in CHECKED} == CHECKED
    assert manifest["annual_sha256"] == h.sha256(annual / "manifest.json")
    for folder, name in [(inputs, "inputs_sha256"), (out, "outputs_sha256")]:
        assert manifest[name] == {
            p.name: h.sha256(p) for p in folder.iterdir() if p.name != "manifest.json"
        }
    assert set(h.MINORS).isdisjoint(controls)
    assert set(h.MINORS).isdisjoint(pooled)
    assert "031020000000" in caplog.text and "eligible" in caplog.text


def test_no_eligible_cells_reports_municipality(regional_case, caplog):
    annual, inputs, _ = regional_case
    cells, _ = regional.prepare_cells(annual, 2025)
    z = cells.iloc[:2].assign(pooled=True)
    prior = regional.read_csv(inputs / "prior.csv").iloc[:2].set_index("district")
    weights = pd.read_parquet(inputs / "district_weights.parquet").iloc[:2]
    fitted = cal.calibrate(z, cal.weights_for(z, prior, weights), prior)
    pd.testing.assert_frame_equal(fitted, z)
    assert "031010000000" in caplog.text and "no eligible cells" in caplog.text


@pytest.mark.parametrize("name", ["cells_100m.parquet", "controls.csv", "balance.csv"])
def test_changed_annual_file_blocks_publication(regional_case, name):
    annual, inputs, out = regional_case
    # Keep every file readable and all totals valid to isolate the checksum check.
    path = annual / name
    if path.suffix == ".parquet":
        pd.read_parquet(path).assign(revised=True).to_parquet(path, index=False)
    else:
        with path.open("ab") as stream:
            stream.write(b"\n")
    with pytest.raises(ValueError, match=f"Annual checksum mismatch for {name}"):
        regional.run(annual, inputs, out)
    assert not out.exists()


def test_shift_between_municipalities_blocks_publication(regional_case):
    annual, inputs, out = regional_case
    path = annual / "balance.csv"
    balance = regional.read_csv(path)
    balance["dwellings"] += [1, -1]
    balance.to_csv(path, index=False)
    manifest = annual / "manifest.json"
    data = json.loads(manifest.read_text())
    data["outputs_sha256"][path.name] = h.sha256(path)
    manifest.write_text(json.dumps(data))
    with pytest.raises(ValueError, match="municipal margins"):
        regional.run(annual, inputs, out)
    assert not out.exists()


@pytest.mark.parametrize("shortage", ["adults", "dwellings"])
def test_insufficient_pool_capacity_is_rejected(regional_case, shortage):
    annual, inputs, _ = regional_case
    cells = pd.read_parquet(annual / "cells_100m.parquet")
    keys = pd.read_parquet(inputs / "control_keys.parquet")
    pool = keys.control_id.eq("pool")
    if shortage == "adults":
        cells.loc[pool, ["private_M_AGE_40", "private_F_AGE_10"]] = [9.0, 11.0]
    else:
        cells.loc[pool, "dwellings"] = 9.0
    with pytest.raises(ValueError, match="Insufficient adults or dwellings"):
        regional.aggregate(cells, keys)


def test_regional_run_keeps_the_baseline_release_of_the_annual_estimate(regional_case):
    annual, inputs, out = regional_case
    path = annual / "manifest.json"
    data = json.loads(path.read_text())
    data |= dict(baseline_version="v10_midctrl_dn", product="CleanCensus annual estimate from v10")
    path.write_text(json.dumps(data))
    regional.run(annual, inputs, out)
    receipt = json.loads((out / "manifest.json").read_text())
    assert receipt["baseline_version"] == "v10_midctrl_dn"
    assert receipt["product"] == "CleanCensus annual estimate from v10"
    balance = regional.read_csv(out / "balance.csv")
    assert {"residents_v10", "households_v10", "minimum_gap_v10"} <= set(balance)
    assert not any(c.endswith("_v9") for c in balance)


def test_regional_run_keeps_dwelling_growth_within_the_site_limit(regional_case):
    annual, inputs, out = regional_case
    # The stock prior moves dwellings towards cell a, up to 12.6 without a limit.
    path = annual / "cells_100m.parquet"
    cells = pd.read_parquet(path)
    cells["dwelling_site_limit"] = np.where(cells[h.CELL].eq("a"), 12.2, np.nan)
    cells.to_parquet(path, index=False)
    digest = h.sha256(path)
    manifest = json.loads((annual / "manifest.json").read_bytes())
    manifest["outputs_sha256"][path.name] = digest
    (annual / "manifest.json").write_text(json.dumps(manifest))
    children = inputs / "with_minors_soft.parquet"
    pd.read_parquet(children).assign(grid_sha256=digest).to_parquet(children)
    regional.run(annual, inputs, out)
    result = pd.read_parquet(out / path.name).set_index(h.CELL)
    np.testing.assert_allclose(result.dwellings, [12.2, 11.8, 12, 12, 12])


def test_corrected_senior_status_reaches_cells_and_control_tables(regional_case, monkeypatch):
    annual, inputs, out = regional_case
    moved = ["a", "pool"]

    def corrected(controls, children):
        # One household turns into a mixed-age one, in a single cell and in the pool.
        senior = controls[h.SENIOR].copy()
        senior.loc[moved, h.SENIOR[1]] += 1.0
        senior.loc[moved, h.SENIOR[2]] -= 1.0
        return senior, len(moved)

    monkeypatch.setattr(seniors, "balance", corrected)
    regional.run(annual, inputs, out)
    cells = pd.read_parquet(out / "cells_100m.parquet")
    keys = pd.read_parquet(out / "control_keys.parquet")
    by_control = cells[h.SENIOR].groupby(keys.control_id.to_numpy()).sum()
    for name in ["household_controls", "pooled_controls"]:
        table = pd.read_parquet(out / f"{name}.parquet")
        np.testing.assert_allclose(table[h.SENIOR], by_control.loc[table.index])
    np.testing.assert_allclose(by_control.loc[moved, h.SENIOR[1]], 1.0)
    np.testing.assert_allclose(by_control.loc[["b", "e"], h.SENIOR[1]], 0.0)
    np.testing.assert_allclose(cells[h.SENIOR].sum(axis=1), cells[h.HH_ADJ_100])


def test_district_fit_keeps_the_children_target_total():
    cols = list(dict.fromkeys([*cal.AGETOTAL, *cal.HH]))
    z = pd.DataFrame(0.0, index=range(6), columns=cols)
    z[h.CELL] = list("abcdef")
    z[[h.POP, "private_estimate", "M_AGE_40", "private_M_AGE_40", h.SIZE[0], h.HH_ADJ_100]] = 10.0
    z["dwellings"] = 12.0
    z["adult_shortfall"] = z["outside_estimate"] = 0.0
    z["pooled"] = False
    z["has_reference_2022"] = True
    # Identical cells, except that two cells of district A carry the children target.
    z["children_target"] = [4.0, 4.0, 0.0, 0.0, 0.0, 0.0]
    prior = pd.DataFrame(
        {"population": [32.0, 28.0], "hh": np.nan, "one": np.nan, "two": np.nan},
        index=["A", "B"],
    )
    weights = pd.DataFrame({"cell_id": z[h.CELL], "weight": 1.0, "district": list("AAABBB")})
    out = cal.calibrate(z, cal.weights_for(z, prior, weights), prior)
    factor = out[h.POP] / z[h.POP]
    assert (z.children_target * factor).sum() == pytest.approx(z.children_target.sum(), abs=1e-6)
    # District A still grows, through the cell that leaves the protected total unchanged.
    assert factor[2] > 1.01
    np.testing.assert_allclose(factor[:2], 1.0, atol=1e-6)
    assert out[h.POP].sum() == pytest.approx(60)


def test_a_pooled_cell_never_gets_more_senior_households_than_seniors():
    """Splitting the seniors of a pool by households alone put 0.00008 more into one cell than live there."""
    cells = pd.DataFrame(0., index=range(3), columns=[h.CELL, *regional.cal.PRIV, *h.SIZE, *h.SENIOR])
    cells[h.CELL] = ["a", "b", "c"]
    cells[h.SIZE[0]], cells[h.SIZE[1]] = [1., 2., 1.], [1., 3., 0.]
    cells["private_M_AGE_70"], cells["private_F_AGE_40"] = [.5, 6., 1.], [2.5, 2., 0.]
    only, mixed, without = h.SENIOR
    cells[only], cells[mixed], cells[without] = [.5, 2., 1.], 0., [1.5, 3., 0.]
    keys = pd.DataFrame(dict(control_id=["pool", "pool", "single"], resolution=["1km_within_ars"] * 2 + ["100m"]))
    wanted = pd.DataFrame([[3.5, 0., 3.5], [1., 0., 0.]], index=["pool", "single"], columns=h.SENIOR)
    controls = pd.DataFrame(index=wanted.index)
    regional.apply_seniors(cells, keys, controls, pd.DataFrame(index=["pool"]), wanted)
    assert regional.senior_need(cells).le(cells["private_M_AGE_70"] + 1e-9).all()
    np.testing.assert_allclose(cells.loc[:1, h.SENIOR].sum(), wanted.loc["pool"], atol=1e-9)
    np.testing.assert_allclose(cells[h.SENIOR].sum(axis=1), cells[h.SIZE].sum(axis=1), atol=1e-9)
    assert cells[h.SENIOR].min().min() >= 0
