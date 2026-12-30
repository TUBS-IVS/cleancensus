import json

import numpy as np
import pandas as pd
import pytest

from cleancensus.estimation.households import (
    ARS, CELL, PARENT, POP, SIZE, LIVING, FAMILY, SENIOR, MINORS, OUTSIDE, HH_ADJ_100,
    fit_private, export_year, check_private,
)
from cleancensus.estimation.population import AGES, estimate_population


def sample():
    frame = pd.DataFrame({
        CELL: ["a", "b"], PARENT: ["p", "p"], ARS: ["031010000000"] * 2,
        POP: [12., 12.], OUTSIDE: [2., 0.], HH_ADJ_100: [4., 4.],
        "complete_parent": [True, True],
    })
    for col in SIZE + LIVING + FAMILY + SENIOR:
        frame[col] = 0.
    frame[SIZE[1]] = 4.
    frame[LIVING[1]] = 4.
    frame[FAMILY[2]] = 4.
    frame[SENIOR[1]] = 4.
    source = pd.DataFrame(0., index=range(2), columns=AGES)
    source["M_AGE_25"] = 12.
    source["cell_id"], source["ars"] = frame[CELL], frame[ARS]
    controls = pd.DataFrame([dict(ars="031010000000", age_min=25, sex="male",
                                  residents=26, year=2025)])
    pop = estimate_population(source, controls, year=2025, method="fixed")
    rates = pd.DataFrame({
        "ars": "031010000000", "sex": ["male"] * 6 + ["all"],
        "lower_age": 25, "size_code": [f"PERSON0{i}" for i in range(1, 6)] +
        ["PERSON06UM", "PERSON01"], "persons": [1, 2, 0, 0, 0, 0, 1000],
    })
    return frame, pop, rates


def test_adult_exchange_preserves_local_age_totals_and_municipal_household_sizes():
    frame, pop, rates = sample()
    # The first cell has five adults and eight minors. The second has only adults.
    frame.loc[:, OUTSIDE] = 0.
    frame.loc[0, SIZE] = [12., 0., 0., 0., 0., 0.]
    frame.loc[1, SIZE] = [0., 0., 4., 0., 0., 0.]
    pop.loc[(pop.cell_id == "a") & (pop.sex == "male") & (pop.age == 17), "residents"] = 8.
    pop.loc[(pop.cell_id == "a") & (pop.sex == "male") & (pop.age == 25), "residents"] -= 8.
    rates = rates[rates.sex == "male"].copy()
    rates["persons"] = [5., 0., 8., 0., 0., 0.]
    rates = pd.concat([rates, rates.assign(lower_age=15)], ignore_index=True)
    original = fit_private(frame, pop, rates)
    assert original.loc[0, HH_ADJ_100] > 5.
    fitted = fit_private(frame, pop, rates, balance_adults=True)
    assert fitted.loc[0, HH_ADJ_100] == pytest.approx(5.)
    np.testing.assert_allclose(fitted[SIZE].sum(), original[SIZE].sum(), atol=1e-8)
    np.testing.assert_allclose(fitted[AGES], original[AGES])
    assert fitted.adult_shortfall.max() < 1e-7
    check_private(fitted)


def test_adult_exchange_reports_impossible_cells_without_moving_people():
    frame, pop, rates = sample()
    pop.loc[(pop.cell_id == "a") & (pop.sex == "male") & (pop.age == 17), "residents"] = 13.
    pop.loc[(pop.cell_id == "a") & (pop.sex == "male") & (pop.age == 25), "residents"] = 0.
    rates = pd.concat([rates, rates.assign(lower_age=15)], ignore_index=True)
    fitted = fit_private(frame, pop, rates, balance_adults=True)
    assert fitted.loc[0, "adult_shortfall"] == pytest.approx(fitted.loc[0, HH_ADJ_100])
    assert fitted.loc[0, "private_M_AGE_17"] == pytest.approx(13 * 5 / 6)
    check_private(fitted)


def test_balanced_middle_cell_can_pass_on_an_adult_exchange():
    from cleancensus.estimation.households import _balance_adults

    members = np.array([[0., 2., 0., 0., 0., 0.],
                        [1., 0., 3., 0., 0., 0.],
                        [0., 2., 0., 0., 0., 0.]])
    occupancy = np.tile(np.arange(1., 7.), (3, 1))
    adults = np.array([5 / 6, 2., 2.])
    _balance_adults(pd.Series(["A"] * 3), members, np.zeros_like(members), occupancy, adults)
    np.testing.assert_allclose(members.sum(axis=0), [1., 4., 3., 0., 0., 0.])
    np.testing.assert_allclose(members.sum(axis=1), [2., 4., 2.])
    assert ((members / occupancy).sum(axis=1) <= adults + 1e-8).all()


def test_household_identity():
    frame, pop, rates = sample()
    result = fit_private(frame, pop, rates)
    for row in result.to_dict("records"):
        assert row[SIZE[0]] == row[LIVING[0]] == row[FAMILY[0]]
        assert row["private_estimate"] + row[OUTSIDE] == pytest.approx(row[POP])
        assert row[SIZE[0]] == pytest.approx(row["private_estimate"] / 3)
        assert row[SIZE[1]] == pytest.approx(row["private_estimate"] / 3)
        assert row[FAMILY[2]] == 0
        assert row[SENIOR[2]] == pytest.approx(row[HH_ADJ_100])
    assert result[OUTSIDE].sum() == pytest.approx(13 / 6)
    result.loc[0, SIZE] = [0, 0, 0, 0, 0, 2]
    result.loc[0, "private_estimate"] = 11
    with pytest.raises(ValueError, match="minimum"):
        check_private(result)


def test_minor_families_require_children_in_private_households():
    frame, pop, rates = sample()
    frame[SIZE[1]], frame[SIZE[2]] = 0., 4.
    frame[MINORS] = 0.
    frame[MINORS[0]] = 4.
    # One child in cell a before the outside share, only adults in b.
    pop.loc[(pop.cell_id == "a") & (pop.sex == "male") & (pop.age == 17), "residents"] = 1.
    pop.loc[(pop.cell_id == "a") & (pop.sex == "male") & (pop.age == 25), "residents"] -= 1.
    rates["persons"] = rates.size_code.eq("PERSON03").astype(int)
    rates = pd.concat([rates, rates.iloc[:6].assign(lower_age=15)], ignore_index=True)
    result = fit_private(frame, pop, rates)
    np.testing.assert_allclose(result[MINORS].sum(axis=1), [10 / 12, 0.])
    assert result["reference_2022_" + MINORS[0]].eq(4.).all()
    result.loc[1, MINORS[0]] = 1.
    with pytest.raises(ValueError, match="minor"):
        check_private(result)


def test_minor_families_move_only_to_eligible_cells_and_balance_the_rest(tmp_path):
    frame, pop, rates = sample()
    frame[OUTSIDE] = 0.
    frame[SIZE[1]], frame[SIZE[2]] = 0., 4.
    frame[MINORS] = 0.
    frame[MINORS[0]] = [4., 0.]
    pop.loc[pop.sex.eq("male") & pop.age.eq(17), "residents"] = [1., 2.]
    pop.loc[pop.sex.eq("male") & pop.age.eq(25), "residents"] = [11., 10.]
    rates["persons"] = rates.size_code.eq("PERSON03").astype(int)
    rates = pd.concat([rates, rates.iloc[:6].assign(lower_age=15)], ignore_index=True)
    result = fit_private(frame, pop, rates)
    np.testing.assert_allclose(result[MINORS[0]], [1., 2.])
    assert result[MINORS[1:]].sum().sum() == 0
    export_year(result, tmp_path, 2025)
    row = pd.read_csv(tmp_path / "balance.csv").iloc[0]
    assert row.minor_families_prior == pytest.approx(4.)
    assert row.minor_families_capped == pytest.approx(3.)
    assert row.minor_families_redistributed == pytest.approx(2.)
    assert row.minor_families_unallocated == pytest.approx(1.)
    assert row.minor_families == pytest.approx(3.)
    # There are no single parents, even though the number of children fits.
    result.loc[0, [MINORS[0], MINORS[3]]] = [0., 1.]
    with pytest.raises(ValueError, match="minor"):
        check_private(result)


def test_minor_families_require_the_matching_parent_type_and_adults():
    frame, pop, rates = sample()
    frame[OUTSIDE] = 0.
    frame[SIZE[1]], frame[SIZE[2]] = 0., 4.
    frame[MINORS] = 0.
    frame[MINORS[0]] = 4.
    frame.loc[1, LIVING[1:3]] = [0., 4.]
    pop.loc[pop.sex.eq("male") & pop.age.eq(17), "residents"] = [10., 4.]
    pop.loc[pop.sex.eq("male") & pop.age.eq(25), "residents"] = [2., 8.]
    rates["persons"] = rates.size_code.eq("PERSON03").astype(int)
    rates = pd.concat([rates, rates.iloc[:6].assign(lower_age=15)], ignore_index=True)
    result = fit_private(frame, pop, rates)
    np.testing.assert_allclose(result[MINORS].sum(axis=1), [1., 0.])


def test_comparison_replays_private_shares_and_balances_after_csv_roundtrip(tmp_path):
    frame, pop, rates = sample()
    frame = frame.join(pd.DataFrame(0., index=frame.index, columns=AGES))
    frame["M_AGE_25"] = 12.
    frame[HH_ADJ_100] = np.array([4.123456, 4.234567], dtype=np.float32)
    export_year(fit_private(frame, pop, rates), tmp_path, 2025)
    row = pd.read_csv(tmp_path / "balance.csv").iloc[0]
    assert row.households_v9 == pytest.approx(frame[HH_ADJ_100].astype(float).sum(), abs=1e-10)
    assert row.households_model_2022 == pytest.approx(22 * 2 / 3)
    assert row.households_v9 + row.household_method_effect + row.household_change == pytest.approx(
        row.households, abs=1e-10)


def test_parent_totals(tmp_path):
    result = fit_private(*sample())
    out = tmp_path / "estimate"
    export_year(result, out, 2025)
    children = pd.read_parquet(out / "cells_100m.parquet")
    parent = pd.read_parquet(out / "cells_1km.parquet").iloc[0]
    assert children.columns[0] == CELL
    assert children.households_rounded.sum() == parent.households_rounded == 16
    assert children.private_rounded.sum() == parent.private_rounded == 24
    assert parent["POP_TOTAL_1km_adj"] == 26
    assert parent["M_AGE_20_29_agg"] == parent["M_AGE_25"] == 26
    assert parent["DurchschnHHGroesse_Durchschn_Haushaltsgroesse_1km-Gitter"] == pytest.approx(1.5)
    assert parent.complete_parent
    assert "reference_2022_" + POP in children
    manifest = json.loads((out / "manifest.json").read_text())
    assert manifest["year"] == 2025 and manifest["method"] == "fixed"
    assert manifest["population"]["residents"] == 26
    assert manifest["conflicts"]["unresolved_persons"] == 0
    assert manifest["coverage"]["complete_parents"] == 1
    assert pd.read_csv(out / "balance.csv").residents.sum() == 26
    with pytest.raises(FileExistsError):
        export_year(result, out, 2025)


def test_missing_household_support_is_not_private(tmp_path):
    frame, pop, rates = sample()
    frame.loc[0, HH_ADJ_100] = 0
    frame["complete_parent"] = False
    result = fit_private(frame, pop, rates)
    assert result.loc[0, "private_estimate"] == 0
    assert result.loc[0, "unresolved"] == pytest.approx(13 - 13 / 6)
    export_year(result, tmp_path, 2025)
    manifest = json.loads((tmp_path / "manifest.json").read_text())
    assert manifest["conflicts"]["unresolved_persons"] > 10
    assert manifest["coverage"]["complete_parents"] == 0
    assert not pd.read_parquet(tmp_path / "cells_1km.parquet").complete_parent.any()


def test_size_rates_align_age_and_sex():
    frame, pop, rates = sample()
    other = rates.iloc[:6].assign(sex="female", persons=[0, 0, 3, 0, 0, 0])
    senior = rates.iloc[:6].assign(lower_age=75, persons=[0, 0, 0, 0, 0, 6])
    pop.loc[(pop.sex == "male") & (pop.age == 25), "residents"] = 0
    pop.loc[(pop.sex == "female") & (pop.age == 29), "residents"] = 3
    pop.loc[(pop.sex == "male") & (pop.age == 100), "residents"] = 6
    frame[OUTSIDE] = 0
    result = fit_private(frame, pop, pd.concat([rates, other, senior]))
    np.testing.assert_allclose(result[SIZE].to_numpy(), [[0, 0, 1, 0, 0, 1]] * 2)
    np.testing.assert_allclose(result[SENIOR].sum(axis=1), 2)


def test_nearly_unchanged_population_keeps_household_estimates_continuous():
    frame, pop, rates = sample()
    frame[OUTSIDE] = 0.
    frame[SIZE[0]], frame[SIZE[1]] = [12., 0.], [0., 6.]
    frame[HH_ADJ_100] = [12., 6.]
    rates.loc[rates.sex.eq("male"), "persons"] = [1, 1, 0, 0, 0, 0]
    pop.loc[pop.residents.gt(0), "residents"] = 12.
    baseline = fit_private(frame, pop, rates)
    pop.loc[pop.cell_id.eq("a") & pop.residents.gt(0), "residents"] += 1e-7
    result = fit_private(frame, pop, rates)
    np.testing.assert_allclose(result[SIZE], baseline[SIZE], atol=1e-6, rtol=0)


def test_same_age_neighbourhoods_keep_local_sizes():
    frame, pop, rates = sample()
    frame[PARENT] = ["central", "outer"]
    frame[OUTSIDE] = 0.
    frame[SIZE[0]], frame[SIZE[1]] = [12., 0.], [0., 6.]
    frame[HH_ADJ_100] = [12., 6.]
    rates.loc[rates.sex.eq("male"), "persons"] = [1, 1, 0, 0, 0, 0]
    fitted = fit_private(frame, pop, rates)
    singles = fitted[SIZE[0]].to_numpy()
    doubles = fitted[SIZE[1]].to_numpy()
    assert 0 < singles[1] < singles[0] < 13
    assert 0 < doubles[0] < doubles[1] < 6.5
    np.testing.assert_allclose(singles + 2 * doubles, [13., 13.], atol=1e-9)
    np.testing.assert_allclose([singles.sum(), 2 * doubles.sum()], [13., 13.], atol=1e-9)
    np.testing.assert_allclose(fitted.private_estimate, [13., 13.])


def test_local_sizes_preserve_senior_margins():
    frame, pop, rates = sample()
    frame[OUTSIDE] = 0.
    frame[SIZE[0]], frame[SIZE[1]] = [12., 0.], [0., 6.]
    frame[SENIOR[1]] = 0.
    senior = rates.iloc[:6].assign(lower_age=65, persons=[3, 1, 0, 0, 0, 0])
    rates.loc[rates.sex.eq("male"), "persons"] = [1, 3, 0, 0, 0, 0]
    pop.loc[(pop.sex == "male") & (pop.age == 25), "residents"] = [12, 4]
    pop.loc[(pop.sex == "male") & (pop.age == 65), "residents"] = [4, 12]
    fitted = fit_private(frame, pop, pd.concat([rates, senior]))
    # With no mixed households and sizes 1 and 2, the senior-only household
    # count must cover at least half the seniors and at most all of them.
    only = fitted[SENIOR[0]].to_numpy()
    assert (only >= [2, 6]).all() and (only <= [4, 12]).all()
    # Twelve senior singles and two senior pairs are fixed across the city.
    # The first cell can host at most four senior and four younger singles.
    assert only.sum() == pytest.approx(14.)
    assert 6 < fitted[SIZE[0]].iloc[0] <= 8
    np.testing.assert_allclose(fitted[SIZE[:2]].sum(axis=0), [16., 8.], atol=1e-9)
    np.testing.assert_allclose(fitted.private_M_AGE_65, [4., 12.])


def test_inventory_excludes_context_and_unassigned_areas():
    from cleancensus.estimation.__main__ import inventory

    frame = pd.DataFrame({
        CELL: ["a", "b", "c", "free", "other", "orphan"],
        PARENT: ["1", "2", "3", "1", "2", "4"],
        POP: [10., 20., 30., 5., 6., 1.],
        ARS: ["a", "a", "a", "free", "other", "a"],
    })
    parents = pd.DataFrame({PARENT: ["1", "2", "3"], "POP_TOTAL_1km_adj": [15., 26., 30.]})
    targets = pd.Index(["a", "b", "c", "free", "orphan"])
    cells, excluded = inventory(frame, parents, targets, ["a"], ["free"])
    assert cells[CELL].tolist() == ["a", "b", "c", "orphan"]
    assert cells.complete_parent.tolist() == [False, False, True, False]
    assert excluded.reason.tolist() == ["unassigned_ars", "context"]
    assert excluded[POP].sum() == 11
    with pytest.raises(ValueError, match="ARS"):
        inventory(frame, parents, targets, ["a"], [])
    with pytest.raises(ValueError, match="inventory"):
        inventory(frame.iloc[:-1], parents, targets, ["a"], ["free"])
    parents.loc[0, "POP_TOTAL_1km_adj"] = np.nan
    with pytest.raises(ValueError, match="parent inventory"):
        inventory(frame, parents, targets, ["a"], ["free"])


def test_open_size_pooling(tmp_path):
    from cleancensus.estimation.households import _open_sizes

    # Actual v8 residuals and fractional household counts, rounded to six decimals.
    # A well-supported high occupancy must survive unchanged.
    ars = pd.Series(["031585407032", "031585407031", "031545403005", "031580000001",
                     "031540000001", "031510000001", "031520000001"])
    residual = pd.Series([21.390, 47.080, 45.363, 700., 500., 1200., 0.])
    counts = pd.Series([0.231248, 3.229953, 3.585837, 100., 100., 100., 0.])
    rates = _open_sizes(ars, residual, counts).loc[ars]
    np.testing.assert_allclose(rates.open_size_raw_mean.iloc[:3], [92.50, 14.576, 12.65], atol=0.005)
    district = (21.390 + 47.080 + 700) / (0.231248 + 3.229953 + 100)
    region = (21.390 + 47.080 + 45.363 + 700 + 500 + 1200) / (0.231248 + 3.229953 + 3.585837 + 300)
    np.testing.assert_allclose(rates.open_size_mean, [district, district, 6, 7, 6, 12, region])
    assert rates.open_size_source.tolist() == [
        "district", "district", "district", "municipality", "municipality", "municipality", "region"]
    assert rates.open_size_pool_reason.iloc[:3].tolist() == [
        "below_one_household", "sensitive_to_one_household", "sensitive_to_one_household"]
    assert np.isnan(rates.open_size_raw_mean.iloc[-1])

    frame, pop, members = sample()
    frame[SIZE[1]] = 0.
    frame[SIZE[-1]] = [0.23, 0.]
    members.loc[members.sex.eq("male"), "persons"] = [0, 0, 0, 0, 0, 6]
    fitted = fit_private(frame, pop, members)
    np.testing.assert_allclose(fitted.size_6plus_members, [13 - 13 / 6, 13])
    np.testing.assert_allclose(fitted[SIZE[-1]] * 6, fitted.size_6plus_members)
    export_year(fitted, tmp_path, 2025)
    row = pd.read_csv(tmp_path / "balance.csv").iloc[0]
    assert row.open_size_raw_mean == pytest.approx(22 / .23)
    assert row.open_size_pool_reason == "below_one_household"
    assert row.open_size_source == "minimum"
    assert row.open_size_mean == 6
    assert row.residents == 26
