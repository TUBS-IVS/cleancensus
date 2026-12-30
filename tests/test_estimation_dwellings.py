import pandas as pd
import pytest

from cleancensus.estimation.households import (
    ARS, CELL, DWG_ADJ_100, HH_ADJ_100, PARENT, SPECS, fit_dwellings,
)

TYPE = SPECS["Whg_Gebaeudetyp"].child_row_total_col + "_adj"


def cells():
    return pd.DataFrame({
        ARS: ["a", "a", "a", "b"], PARENT: ["q", "q", "r", "q"], CELL: list("wxyz"),
        TYPE: [494., 4., 10., 8.], DWG_ADJ_100: [52., 4., 10., 8.],
        HH_ADJ_100: [465., 9., 7., 8.],
    }, index=[3, 8, 2, 1])


def test_housing_uses_all_building_types_and_balances_locally():
    frame = cells()
    fit_dwellings(frame, pd.Series({"a": 508., "b": 8.}))
    assert frame.dwelling_prior.tolist() == pytest.approx([494, 4, 10, 8])
    assert frame.dwelling_shortfall.tolist() == pytest.approx([0, 5, 0, 0])
    assert frame.dwellings.tolist() == pytest.approx([489, 9, 10, 8])
    assert frame[DWG_ADJ_100].tolist() == [52, 4, 10, 8]


def test_cross_square_transfer_stays_in_municipality():
    frame = cells()
    frame[HH_ADJ_100] = [494., 10., 2., 2.]
    fit_dwellings(frame, pd.Series({"a": 508., "b": 8.}))
    assert frame.dwellings.tolist() == pytest.approx([494, 10, 4, 8])


def test_housing_uses_confirmed_growth_and_excludes_demolition():
    frame = cells()
    frame[HH_ADJ_100] = [465., 0., 7., 2.]
    changes = pd.DataFrame({"cell_id": ["x", "y"], "status": ["demolished", "changed"],
                            "volume_change": [-100., 25.]})
    fit_dwellings(frame, pd.Series({"a": 510., "b": 7.}), changes)
    assert frame.dwelling_prior.tolist() == pytest.approx([494, 0, 16, 7])
    assert frame.dwellings.tolist() == pytest.approx([494, 0, 16, 7])


def test_capacity_limits_site_growth_even_after_household_transfers():
    frame = cells()
    frame[HH_ADJ_100] = [465., 9., 7., 8.]
    changes = pd.DataFrame({"cell_id": ["x", "y"], "status": ["changed", "changed"],
                            "volume_change": [100., 100.], "change": [1., 3.]})
    fit_dwellings(frame, pd.Series({"a": 518., "b": 8.}), changes)
    assert frame.dwelling_prior.tolist() == pytest.approx([500, 5, 13, 8])
    assert frame.dwelling_growth_site.tolist() == pytest.approx([0, 1, 3, 0])
    assert frame.dwelling_growth_stock.tolist() == pytest.approx([6, 0, 0, 0])
    assert frame.dwellings.tolist() == pytest.approx([500, 5, 13, 8])
    assert frame.uncovered_households.tolist() == pytest.approx([0, 4, 0, 0])


def test_capacity_does_not_overload_only_site_without_other_stock():
    changes = pd.DataFrame({"cell_id": ["z"], "status": ["changed"],
                            "volume_change": [100.], "change": [1.]})
    with pytest.raises(ValueError, match="spatial support"):
        fit_dwellings(cells(), pd.Series({"a": 508., "b": 10.}), changes)


def test_short_municipality_is_visible_without_taking_from_its_neighbour():
    frame = cells()
    fit_dwellings(frame, pd.Series({"a": 508., "b": 6.}))
    assert frame.dwellings.iloc[-1] == pytest.approx(6)
    assert frame.uncovered_households.sum() == pytest.approx(2)


def test_positive_target_requires_stock_or_confirmed_growth():
    frame = cells()
    frame.loc[1, TYPE] = 0.
    targets = pd.Series({"a": 508., "b": 8.})
    changes = pd.DataFrame({"cell_id": ["z"], "status": ["unconfirmed"], "volume_change": [25.]})
    with pytest.raises(ValueError, match="spatial support"):
        fit_dwellings(frame, targets, changes)
    fit_dwellings(frame, targets, changes.assign(status="new"))
    assert frame.dwelling_prior.iloc[-1] == pytest.approx(8)


def test_missing_municipal_stock_is_not_treated_as_zero():
    with pytest.raises(ValueError, match="dwelling inputs"):
        fit_dwellings(cells(), pd.Series({"a": 508.}))


@pytest.mark.parametrize("value", [-1., float("nan"), float("inf")])
def test_bad_census_stock_rejected(value):
    frame = cells()
    frame.loc[8, TYPE] = value
    with pytest.raises(ValueError, match="dwelling"):
        fit_dwellings(frame, pd.Series({"a": 508., "b": 6.}))
