"""Tests for independently checked building changes and EstIP corrections."""

import numpy as np
import pandas as pd
import pytest

from cleancensus.estimation.spatial import blend_change, capacity_change


def _buildings(year, volumes):
    return pd.DataFrame(
        {
            "ars": "031010000000",
            "cell_id": list(volumes),
            "year": year,
            "residential_volume": list(volumes.values()),
        }
    )


def test_missing_is_not_demolition():
    before = _buildings(2022, {"missing": 8, "gap": 8, "zero": 8, "gone": 8, "stable": 8})
    after = _buildings(2025, {"gap": np.nan, "zero": 0, "gone": 0, "stable": 8, "new_id": 8})
    after["demolished"] = after.cell_id.eq("gone")
    after["residents_per_m3"] = 0.125
    changes = capacity_change(before, after).set_index("cell_id")
    missing = changes.loc["missing"]
    assert missing.status == "unknown"
    assert changes.loc[["gap", "new_id"], "status"].eq("unknown").all()
    assert changes.loc["zero", "status"] == "zero"
    assert changes.loc["stable", "status"] == "unchanged"
    assert changes.loc["gone", "status"] == "demolished"
    assert changes.loc["gone", "volume_change"] == -8
    assert changes.loc["gone", "change"] == -1
    assert changes.loc[["zero", "missing", "new_id", "gap"], "volume_change"].isna().all()


def test_only_confirmed_volume_changes_are_used():
    before = _buildings(2022, {"a": 0, "b": 10, "c": 5, "d": 7})
    after = _buildings(2025, {"a": 4, "b": 6, "c": 7, "d": 8})
    after["confirmed"] = [True, True, True, False]
    after["residents_per_m3"] = [0.25, 0.5, 0.5, np.nan]
    result = capacity_change(before, after).set_index("cell_id")
    assert result.loc["a", "status"] == "new"
    assert result.loc["d", "status"] == "unconfirmed"
    assert pd.isna(result.loc["d", "volume_change"])
    np.testing.assert_allclose(result.loc[["a", "b", "c"], "volume_change"], [4, -4, 2])
    np.testing.assert_allclose(result.loc[["a", "b", "c"], "change"], [1, -2, 1])


def test_reject_invalid_building_evidence():
    before = _buildings(2022, {"a": 10})
    after = _buildings(2025, {"a": 5})
    for invalid in (
        after.assign(demolished=True),
        after.assign(confirmed="no"),
        after.assign(confirmed=True),
        after.assign(residential_volume=-1),
        after.assign(year=2021),
        pd.concat([after, after]),
    ):
        with pytest.raises(ValueError):
            capacity_change(before, invalid)


def _cells(start, end, *, ars="031010000000", year=2025):
    return pd.DataFrame(
        {
            "ars": ars,
            "cell_id": list("abcd"[: len(start)]) * 2,
            "year": [2023] * len(start) + [year] * len(end),
            "residents": start + end,
        }
    )


def test_no_double_count():
    base = _cells([30, 70], [40, 60])
    estip = _cells([10, 40], [60, 140]).assign(source="estip")
    combined = blend_change(base, estip, 1).sort_values("cell_id").share
    base_2025 = [0.4, 0.6]
    np.testing.assert_allclose(combined, base_2025)


def test_partial_overlap_and_independent_municipalities():
    base = pd.concat([_cells([20, 20, 60], [20, 20, 60]), _cells([1, 1], [1, 3], ars="other")])
    estip = _cells([5, 5, 9], [0, 20, np.nan]).assign(source="estip")
    result = blend_change(base, estip.iloc[::-1], 0.5).sort_values(["ars", "cell_id"])
    np.testing.assert_allclose(result.share, [0.1, 0.3, 0.6, 0.25, 0.75])
    assert result.status.tolist() == ["zero", "covered", "unknown", "unknown", "unknown"]
    np.testing.assert_allclose(
        blend_change(base, estip, 0).sort_values(["ars", "cell_id"]).share,
        [0.2, 0.2, 0.6, 0.25, 0.75],
    )


def test_clip_and_rebalance_or_fall_back():
    base = _cells([10, 60, 30], [20, 20, 60], year=2024)
    estip = _cells([70, 20, 10], [10, 50, 40], year=2024).assign(source="estip")
    result = blend_change(base, estip, 1).sort_values("cell_id")
    np.testing.assert_allclose(result.share, [0, 0.6, 0.4])
    estip.loc[estip.year == 2023, "residents"] = 0
    fallback = blend_change(base, estip, 1).sort_values("cell_id")
    np.testing.assert_allclose(fallback.share, [0.2, 0.2, 0.6])
    assert fallback.status.eq("empty").all()


def test_same_source_both_years():
    base = _cells([1, 2], [2, 1])
    estip = base.assign(source="estip")
    for invalid in (
        estip.replace(2023, 2022),
        estip.replace(2025, 2024),
        estip.assign(source=["census", "census", "estip", "estip"]),
        pd.concat([estip, estip]),
        estip.assign(residents=-1),
    ):
        with pytest.raises(ValueError):
            blend_change(base, invalid, 0.5)
    with pytest.raises(ValueError):
        blend_change(base, estip, 1.1)
    with pytest.raises(ValueError):
        blend_change(base.replace(2023, 2022), estip.replace(2023, 2022), 1)


def _districts(year, counts):
    return pd.DataFrame(
        {
            "district_id": ["01", "02", "03", "04"],
            "year": year,
            "residents": counts,
            "split": ["development", "development", "holdout", "holdout"],
            "block": ["west", "west", "north", "south"],
        }
    )


def test_unseen_districts():
    from tools.evaluate_estimation import select_alpha

    observations = pd.concat(
        [
            _districts(2023, [20, 20, 10, 50]),
            _districts(2024, [24, 16, 5, 55]),
            _districts(2025, [24, 16, 6, 54]),
        ],
        ignore_index=True,
    )
    candidates = pd.concat(
        [
            pd.concat(
                [
                    _districts(2023, [20, 20, 10, 50]),
                    _districts(2024, [20 + 8 * a, 20 - 8 * a, 10, 50]),
                ]
            ).assign(alpha=a)
            for a in (1, 0.5, 0.25, 0)
        ]
    ).drop(columns=["split", "block"])
    weights_before = select_alpha(candidates, observations)
    observations.loc[observations.year.eq(2025), "residents"] = 0
    weights_after = select_alpha(candidates, observations)
    assert weights_before == weights_after == 0.5

    observations.loc[observations.split.eq("holdout"), "residents"] = 100000
    assert select_alpha(candidates, observations) == 0.5
    assert select_alpha(candidates.assign(residents=10), observations) == 0
    with pytest.raises(ValueError):
        select_alpha(candidates.replace({"alpha": {0.25: 0.3}}), observations)


def test_uniform_scale_has_zero_share_error():
    from tools.evaluate_estimation import score_districts

    observed = pd.concat([_districts(2022, [10, 20, 30, 40]), _districts(2025, [20, 30, 40, 10])])
    pred = observed[["district_id", "year", "residents"]].copy()
    pred["residents"] *= np.where(pred.year == 2025, 3, 2)
    result = score_districts(pred.assign(method="A"), observed)
    np.testing.assert_allclose(result[["change_error", "stock_error"]], 0, atol=1e-8)
    assert result.pred_2022.sum() == 200 and result.obs_2022.sum() == 100
    assert result.pred_2025.sum() == 300 and result.obs_2025.sum() == 100


def test_city_denominator_and_leave_one_block_out(tmp_path):
    from tools.evaluate_estimation import write_scores, improves

    observed = pd.concat([_districts(y, [25] * 4) for y in (2022, 2025)])
    baseline = pd.concat([_districts(2022, [25] * 4), _districts(2025, [15, 25, 26, 34])])
    candidate = pd.concat([_districts(2022, [25] * 4), _districts(2025, [21, 25, 27, 27])])
    pred = pd.concat([baseline.assign(method="A"), candidate.assign(method="B")])
    write_scores(pred.drop(columns=["block", "split"]), observed, tmp_path)
    scores = pd.read_csv(tmp_path / "scores.csv")
    errors = pd.read_csv(tmp_path / "district_errors.csv")
    assert len(errors) == 8
    test = scores[scores.scope == "holdout"].set_index("method")
    assert test.at["A", "change_mae"] == pytest.approx(0.05 * 252811)
    assert test.at["B", "stock_mae"] == pytest.approx(0.02 * 252811)
    assert not improves(scores, "A", "B")  # Dropping south reverses the ranking.
    fixed = scores.copy()
    fixed.loc[fixed.method == "B", "change_mae"] = 0
    assert improves(fixed, "A", "B")
    fixed.loc[fixed.method == "B", "stock_mae"] = 20000
    assert not improves(fixed, "A", "B")


def test_unpaired_or_mislabelled_districts_stop_comparison():
    from tools.evaluate_estimation import score_districts

    observed = pd.concat([_districts(y, [25] * 4) for y in (2022, 2025)])
    pred = observed[["district_id", "year", "residents"]].assign(method="A")
    for invalid in (
        pred.iloc[:-1],
        pd.concat([pred, pred]),
        pred.assign(residents=0),
        pred.assign(residents=np.nan),
        pred.replace({"district_id": {"02": "42"}}),
    ):
        with pytest.raises(ValueError):
            score_districts(invalid, observed)
    with pytest.raises(ValueError):
        score_districts(pred, observed.assign(block="both"))
    with pytest.raises(ValueError):
        score_districts(pred, observed.replace({"year": {2022: 2023}}))


def test_grid_noise_cannot_repopulate_a_confirmed_demolition():
    base = _cells([25, 75], [0, 100])
    base["demolished"] = [False, False, True, False]
    grid = _cells([25, 75], [10, 90]).assign(source="estip")
    result = blend_change(base, grid, 1).set_index("cell_id")
    assert result.loc["a", "share"] == 0
    assert result.loc["a", "status"] == "demolished"
    assert result.loc["b", "share"] == 1
    with pytest.raises(ValueError):
        blend_change(base.assign(demolished=True), grid, 1)


def test_no_grid_coverage_leaves_the_full_base():
    base = _cells([25, 75], [40, 60])
    grid = base.iloc[:0].assign(source="estip")
    result = blend_change(base, grid, 1)
    np.testing.assert_allclose(result.share, [0.4, 0.6])
    assert result.status.eq("unknown").all()


def test_candidate_must_clear_the_full_five_percent():
    from tools.evaluate_estimation import improves

    rows = pd.DataFrame(
        {
            "method": ["A", "B"] * 3,
            "change_mae": [100, 96, 100, 95, 100, 97],
            "stock_mae": [20] * 6,
            "scope": ["holdout"] * 2 + ["omit"] * 4,
            "omitted_block": ["", "", "north", "north", "east", "east"],
        }
    )
    assert not improves(rows, "A", "B")
    rows.loc[1, "change_mae"] = 95
    assert improves(rows, "A", "B")


def test_tuning_block_cannot_be_relabelled_for_the_final_comparison():
    from tools.evaluate_estimation import score_districts

    observed = pd.concat([_districts(y, [25] * 4) for y in range(2022, 2026)])
    pred = observed[["district_id", "year", "residents"]].assign(method="A")
    observed.loc[observed.year.isin([2023, 2024]) & observed.block.eq("north"), "split"] = (
        "development"
    )
    with pytest.raises(ValueError):
        score_districts(pred, observed)
