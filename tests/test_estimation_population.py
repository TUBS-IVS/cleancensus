import numpy as np
import pandas as pd
import pytest

from cleancensus.estimation.population import estimate_population


def cells():
    frame = pd.DataFrame(0.0, index=range(3),
                         columns=[f"{sex}_AGE_{age}" for sex in "MF" for age in range(101)])
    frame["M_AGE_12"] = [30, 70, 99]
    frame["M_AGE_10_19_agg"] = [15, 20, 99]
    return frame.assign(cell_id=["border", "inside", "context"], ars="031010000000",
                        is_target=[True, True, False])


def estimate(frame, *, age=10, residents=120, method="fixed", capacity=None, year=2025):
    control = pd.DataFrame([dict(ars="031010000000", age_min=age, sex="male",
                                 year=year, residents=residents)])
    return estimate_population(frame, control, year=year, method=method, capacity=capacity)


def test_fixed_shares():
    pop = estimate(cells())
    result = pop.groupby("cell_id", sort=False, observed=True).residents.sum()
    np.testing.assert_allclose(result, [36, 84])
    assert pop.loc[pop.residents > 0, "age"].unique().tolist() == [12]


def test_support_and_context():
    capacity = pd.DataFrame([dict(cell_id="new", ars="031010000000", status="new", change=20)])
    pop = estimate(cells(), method="cohort", age=15, capacity=capacity)
    totals = pop.groupby("cell_id", observed=True).residents.sum()
    assert totals.sum() == pytest.approx(120)
    assert "context" not in totals
    assert totals["new"] > 0


def test_open_age():
    frame = cells().assign(old=lambda x: x.M_AGE_12, M_AGE_12=0)
    frame["M_AGE_96"] = frame.old
    frame["M_AGE_100"] = [5, 15, 0]
    oldest = estimate(frame, age=75, method="cohort")
    assert oldest.age.max() == 100
    assert oldest.residents.sum() == pytest.approx(120)
    assert oldest.loc[oldest.age == 100, "residents"].sum() == pytest.approx(20 + 100 * 230 / 365)


def test_new_cohorts_and_fallback():
    frame = cells()
    frame["F_AGE_1"] = [2, 1, 0]
    young = estimate(frame, age=0, method="cohort")
    per_cell = young.groupby("cell_id", sort=False, observed=True).residents.sum()
    np.testing.assert_allclose(per_cell, [80, 40])
    np.testing.assert_allclose(young.groupby("age").residents.sum().loc[0:2], [40] * 3)
    fallback = estimate(cells(), age=30)
    assert set(fallback.loc[fallback.residents > 0, "flags"]) == {"inhabited_fallback"}
    with pytest.raises(ValueError, match="support"):
        estimate(cells().assign(M_AGE_12=0))
    with pytest.raises(ValueError, match="duplicate"):
        estimate(pd.concat([frame, frame]))
