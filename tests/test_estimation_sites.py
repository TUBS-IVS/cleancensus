"""Tests for guarded transfers of inherited non-residential site weight."""
import numpy as np
import pandas as pd
import pytest

from cleancensus.estimation import households as h, regional


def example():
    # The last two cells are in another district and another municipality.
    cells = pd.DataFrame({
        h.CELL: list("abcd"), h.ARS: list("1112"), h.PARENT: ["p"] * 4,
        h.POP: [4., 80., 60., 80.], h.HH_ADJ_100: [2., 40., 30., 40.],
        "dwellings": [2., 42., 33., 41.], "has_reference_2022": [False, True, True, True],
        "outside_estimate": 0., "unresolved": 0., "adult_shortfall": 0.,
    })
    evidence = pd.DataFrame({
        "cell_id": list("abcd"), "ars": list("1112"), "year": 2025, "grid_sha256": "a" * 64,
        "local_housing_m2": [0., 25., 20., 100.], "osm_home": False,
        "other_use": [True, False, False, False], "all_moved": [True, False, False, False],
        "weight_before": [0., 3., 1., 1.], "weight_after": [10., 4., 3., 1.],
        "inherited_across": [9., 0., 0., 0.],
    })
    return cells, evidence


def plan(cells, evidence):
    return regional.sites.transfers(cells, evidence, pd.Series(list("xxzx")),
                                    pd.Series(False, index=cells.index), cells, 2025, "a" * 64)


def test_school_releases_only_inherited_weight_in_same_district():
    cells, evidence = example()
    moves = plan(cells, evidence.iloc[::-1])
    assert len(moves) == 1
    assert moves[0][:2] == (0, 1)
    assert moves[0][2] == pytest.approx(.9)


@pytest.mark.parametrize("column,value", [
    ("local_housing_m2", .1), ("osm_home", True), ("other_use", False),
    ("all_moved", False), ("weight_before", 2.), ("inherited_across", 0.),
])
def test_no_blanket_exclusion_of_service_housing_or_mixed_sites(column, value):
    cells, evidence = example()
    evidence.loc[0, column] = value
    assert plan(cells, evidence) == []


@pytest.mark.parametrize("column,value", [
    ("year", 2024), ("grid_sha256", "stale"), ("ars", "2"),
    ("weight_after", np.nan), ("inherited_across", 11.), ("local_housing_m2", -1.),
])
def test_reject_stale_or_invalid_site_evidence(column, value):
    cells, evidence = example()
    evidence.loc[0, column] = value
    with pytest.raises(ValueError):
        plan(cells, evidence)


def test_transfer_respects_existing_capacity_and_never_uses_another_district():
    cells, evidence = example()
    cells["dwelling_site_limit"] = [2., 42.5, 50., 50.]
    moves = plan(cells, evidence)
    assert len(moves) == 1 and moves[0][:2] == (0, 1)
    assert moves[0][2] == pytest.approx(.25)


def test_stock_calibration_already_used_the_annual_headroom():
    cells, evidence = example()
    initial = cells[[h.POP, h.HH_ADJ_100, "dwellings"]].copy()
    initial.loc[1, "dwellings"] = 40.
    # 42 dwellings already exhaust the 5% budget, even with ample site capacity.
    cells["dwelling_site_limit"] = 50.
    assert regional.sites.transfers(cells, evidence, pd.Series(list("xxzx")),
                                    pd.Series(False, index=cells.index), initial,
                                    2025, "a" * 64) == []


def test_prior_identity_and_all_contributing_uses_must_agree():
    objects = pd.DataFrame({
        "cell_id": list("aabcd"), "oid": [1, 2, 3, 4, 5], "anchor": True,
        "use": [0, -1, -1, -1, 1], "shop": ["", "", "supermarket", "", ""],
        "amenity": ["", "", "", "nursing_home", ""],
        "x": 150, "x22": [50, 50, 50, 150, 50], "y": 50, "y22": 50,
        "prob": 1., "prob22": 1., "from_elsewhere": [1., 1., .9, 0., 1.],
    })
    result = regional.sites.building_evidence(objects)
    assert result.other_use.tolist() == [False, True, False, False]
    assert result.all_moved.tolist() == [True, True, False, True]
    assert result.weight_after.tolist() == [2., 1., 1., 1.]
    assert result.inherited_across.tolist() == [2., .9, 0., 1.]
    objects.loc[2, "anchor"] = False
    assert not regional.sites.building_evidence(objects).loc["b", "other_use"]
    with pytest.raises(ValueError):
        regional.sites.building_evidence(pd.concat([objects, objects]))


def test_split_districts_and_distinct_stock_districts_cannot_exchange():
    cells, _ = example()
    weights = pd.DataFrame({"cell_id": list("aabc"), "district": list("xyxx"),
                            "weight": [.6, .4, 1., 1.]})
    zones = pd.DataFrame({"district": ["x", "x", "y"]}, index=list("abc"))
    group = regional.sites.areas(cells, weights, zones)
    assert pd.isna(group[0]) and group[1] != group[2]
    with pytest.raises(ValueError):
        regional.sites.areas(cells, weights.iloc[:3], zones)


def test_remaining_capacity_follows_each_source_profile():
    cells, evidence = example()
    cells.loc[2, [h.POP, h.HH_ADJ_100, "dwellings", "has_reference_2022"]] = [3., 3., 3., False]
    cells.loc[0, [h.HH_ADJ_100, "dwellings"]] = 1.
    evidence.loc[2, evidence.columns[4:]] = evidence.loc[0, evidence.columns[4:]]
    evidence.loc[[0, 2], "inherited_across"] = 5.
    moves = regional.sites.transfers(cells, evidence, pd.Series(list("xxxx")),
                                     pd.Series(False, index=cells.index), cells, 2025, "a" * 64)
    assert [f for i, j, f in moves] == pytest.approx([.5, .5])
