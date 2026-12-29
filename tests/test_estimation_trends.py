"""Checks for the optional annual residence and household-size adjustments."""
import numpy as np
import pandas as pd
import pytest

from cleancensus.estimation import households as h


def _example():
    context = pd.DataFrame({
        "group": ["A", "B"], "dwellings": [100., 100.], "open_size_mean": [6., 6.]},
        index=["031010000000", "031020000000"])
    history = pd.DataFrame([
        (2023, "A", 20, 10, 100), (2024, "A", 20, 25, 100),
        (2023, "B", 20, 15, 100), (2024, "B", 20, 15, 100)
    ], columns=["year", "id", "one", "two", "private"])
    ages = pd.DataFrame([
        (year, age, 20, 30, 20, 15, 15)
        for year in (2023, 2024) for age in (0, 25, 30, 40, 50, 65, 75)
    ], columns=["year", "age_min", "n1", "n2", "n3", "n4", "n5plus"])
    prior = np.broadcast_to([.2, .3, .2, .15, .1, .05], (2, 22, 6)).copy()
    exposure = np.full((2, 22), 100. / 22)
    return prior, exposure, context, history, ages


def test_pairs_count_members_and_do_not_mix_regions():
    from cleancensus.estimation.trends import membership_trend

    inputs = _example()
    q, strength = membership_trend(*inputs, year=2025)
    np.testing.assert_allclose(q.sum(axis=2), 1.)
    # One third 10 pairs and two thirds 25 pairs give 40 of 100 people.
    np.testing.assert_allclose(q[0, :, 1], .4, atol=1e-8)
    np.testing.assert_allclose(q[1], inputs[0][1], atol=1e-8)
    np.testing.assert_allclose(q[0, :, 4], q[0, :, 5] * 2)
    np.testing.assert_allclose(strength, [1., 1.])


def test_lagged_age_profile_changes_large_households_without_inventing_support():
    from cleancensus.estimation.trends import membership_trend

    prior, exposure, ctx, past, ages = _example()
    prior[0, 0, 2:4] = [0., .35]
    ages.loc[ages.age_min == 75, ["n3", "n4"]] = [15, 20]
    q, _ = membership_trend(prior, exposure, ctx, past, ages, year=2025)
    assert q[0, 0, 2] == 0
    assert q[1, 10, 3] > q[1, 10, 2]
    assert q[1, 9, 3] < q[1, 9, 2]


def test_shortage_limits_only_the_additional_households():
    from cleancensus.estimation.trends import membership_trend

    prior, exposure, ctx, past, ages = _example()
    prior[:] = [.2, .3, .5, 0, 0, 0]
    ages[["n3", "n4", "n5plus"]] = [50, 0, 0]
    ctx["dwellings"] = [52., 40.]
    past.loc[past.id == "B", "two"] = 20
    q, strength = membership_trend(prior, exposure, ctx, past, ages, year=2025)
    # From 51 2/3 to 53 1/3 without the safeguard. Municipality B already lacks stock.
    np.testing.assert_allclose(strength, [.2, 0.], atol=1e-7)
    np.testing.assert_allclose(q[1], prior[1])
    np.testing.assert_allclose((q[0] * exposure[0, :, None] / np.arange(1, 7)).sum(), 52.)


@pytest.mark.parametrize("bad", ["leak", "duplicate", "missing", "infinite", "invalid_row", "invalid_exposure"])
def test_invalid_or_leaking_inputs_are_rejected(bad):
    from cleancensus.estimation.trends import membership_trend

    q, exposure, ctx, past, ages = _example()
    if bad == "leak":
        past.loc[0, "year"] = 2025
    if bad == "duplicate":
        past = pd.concat([past, past.iloc[:1]])
    if bad == "missing":
        ages = ages.iloc[1:]
    if bad == "infinite":
        ctx.loc[ctx.index[0], "dwellings"] = np.inf
    if bad == "invalid_row":
        q[0, 0, 1] = 4
    if bad == "invalid_exposure":
        exposure[1, 0] = -1
    with pytest.raises(ValueError):
        membership_trend(q, exposure, ctx, past, ages, year=2025)


def _care():
    ages = np.zeros((3, 2, 101))
    ages[:, 1, 80] = [60., 40., 10.]
    cells = pd.DataFrame(ages.reshape(3, -1), columns=h.AGES)
    cells[h.ARS] = ["A", "A", "B"]
    cells[h.CELL] = ["home", "neighbour", "other"]
    cells[h.POP] = [60., 40., 10.]
    cells[h.OUTSIDE] = [30., 0., 10.]
    annual = np.zeros_like(ages)
    annual[:, 1, 83] = [20., 80., 12.]
    annual[:, 0, 25] = [0., 5., 8.]
    return cells, annual


def test_stable_care_uses_outside_fraction_and_keeps_municipal_sex_age_bands():
    from cleancensus.estimation.trends import stabilize_care

    cells, annual = _care()
    result = stabilize_care(cells, annual, {"home"})
    # Blend 60 and 20 equally, then normalize 40 + 80 to the annual total of 100.
    np.testing.assert_allclose(result[0, 1, [80, 83]], [25., 100 / 12])
    assert result[1, 1, 83] == pytest.approx(200 / 3)
    np.testing.assert_array_equal(result[:, 0], annual[:, 0])
    np.testing.assert_array_equal(result[2], annual[2])
    assert annual[0, 1, 83] == 20


def test_care_retains_annual_support_when_a_band_has_no_baseline_residents():
    from cleancensus.estimation.trends import stabilize_care

    cells, annual = _care()
    result = stabilize_care(cells, annual, {"other"})
    assert result[2, 0, 25] == 8
    assert result[2, 1, 80] == 12


def test_care_requires_known_sites_and_keeps_zero_outside_weight_unchanged():
    from cleancensus.estimation.trends import stabilize_care

    cells, annual = _care()
    with pytest.raises(ValueError):
        stabilize_care(cells, annual, {"unknown"})
    np.testing.assert_array_equal(stabilize_care(cells, annual, {"neighbour"}), annual)
    annual[1, 0, 0] = np.nan
    with pytest.raises(ValueError):
        stabilize_care(cells, annual, {"home"})
