import numpy as np
import pandas as pd
import pytest

from cleancensus import buildings
from cleancensus.topics import build_new_topic_specs


_TOPICS = ("Geb_Gebaeudetyp", "Whg_Gebaeudetyp", "Geb_AnzahlWohnungen")
_SPECS = {
    spec.name: spec for spec in build_new_topic_specs("100m", names=_TOPICS)
}


def _group(building_types, dwellings, size_classes):
    cells = pd.DataFrame({
        "GITTER_ID_100m": [f"cell-{i}" for i in range(len(building_types))],
        "GITTER_ID_1km": "group",
    })
    parent = pd.Series(name="group", dtype=float)
    for topic, rows in zip(_TOPICS, (building_types, dwellings, size_classes)):
        spec = _SPECS[topic]
        for child_col, parent_col in zip(spec.child_cat_cols, spec.parent_cat_cols):
            prefix = child_col.split("_Geb_", 1)[0].split("_Wohnung_Gebaeudetyp", 1)[0]
            prefix = prefix.split("_Gebaeude_nach_Anzahl", 1)[0]
            cells[child_col] = [row.get(prefix, 0) for row in rows]
            parent[parent_col] = cells[child_col].sum()
        cells[spec.child_row_total_col + "_adj"] = cells[spec.child_cat_cols].sum(axis=1)
    return cells, parent


def _totals(diagnostics, metric):
    return diagnostics.loc[diagnostics["metric"].eq(metric), ["before", "after"]].sum()


@pytest.mark.parametrize(("building", "size", "stock", "lower", "upper", "missing"), [
    ({"MFH_3bis6Wohnungen": 2}, {"3bis6_Wohnungen": 2}, 5, 1, 0, 0),
    ({"MFH_3bis6Wohnungen": 2}, {"3bis6_Wohnungen": 2}, 14, 0, 2, 0),
    ({"MFH_13undmehrWohnungen": 1}, {"13undmehr_Wohnungen": 1}, 30, 0, 0, 0),
    ({"AndererGebaeudetyp": 1}, {"1_Wohnung": 1}, 30, 0, 0, 0),
    ({}, {}, 30, 0, 0, 30),
    ({"FreiEFH": 3.0}, {"1_Wohnung": 3.0}, 3.0 - 1e-10, 0, 0, 0),
])
def test_building_capacity(building, size, stock, lower, upper, missing):
    kind = next(iter(building), "MFH_13undmehrWohnungen")
    cells, parent = _group([building], [{kind: stock}], [size])
    _, deviations = buildings.fit_buildings(cells, parent)
    assert _totals(deviations, "capacity_shortfall").tolist() == [lower, lower]
    assert _totals(deviations, "capacity_excess").tolist() == [upper, upper]
    assert _totals(deviations, "dwellings_without_buildings").tolist() == [missing, missing]


def test_unclassified_buildings_can_explain_size_class_discrepancies():
    cells, parent = _group(
        [{"FreiEFH": 2, "AndererGebaeudetyp": 5}],
        [{"FreiEFH": 2}],
        [{"1_Wohnung": 2, "2_Wohnungen": 5}],
    )
    _, deviations = buildings.fit_buildings(cells, parent)
    assert _totals(deviations, "size_class_shortfall").tolist() == [0, 0]

    cells, parent = _group(
        [{"FreiEFH": 2, "AndererGebaeudetyp": 5}],
        [{"FreiEFH": 2}],
        [{"1_Wohnung": 1, "2_Wohnungen": 6}],
    )
    _, deviations = buildings.fit_buildings(cells, parent)
    assert _totals(deviations, "size_class_shortfall").tolist() == [1, 1]


def test_separate_stocks():
    cells, parent = _group(
        [{"FreiEFH": 1}, {"MFH_3bis6Wohnungen": 2}],
        [{"MFH_3bis6Wohnungen": 6}, {"FreiEFH": 6}],
        [{"1_Wohnung": 2}, {"3bis6_Wohnungen": 3}],
    )
    cells["dwelling_stock_a"], cells["vacant"], cells["owner_occupied"] = [5, 7], [1, 0], [3, 5]
    cells["households"], cells["population"] = [4, 7], [10, 19]
    cells.index = [29, 11]
    baseline = cells.copy()
    result, deviations = buildings.fit_buildings(cells, parent)

    pd.testing.assert_frame_equal(cells, baseline)
    changed = [col for spec in _SPECS.values() for col in spec.child_cat_cols]
    pd.testing.assert_frame_equal(result.drop(columns=changed), cells.drop(columns=changed))
    for spec in _SPECS.values():
        np.testing.assert_allclose(
            result[spec.child_cat_cols].sum(axis=1), cells[spec.child_row_total_col + "_adj"],
            atol=1e-7, rtol=0,
        )
        np.testing.assert_allclose(
            result[spec.child_cat_cols].sum(), parent[spec.parent_cat_cols], atol=1e-7, rtol=0,
        )
    assert _totals(deviations, "capacity_excess")["after"] < 6
    assert _totals(deviations, "building_stock_gap").tolist() == [2, 2]


def test_inconsistent_parent_has_minimal_absolute_deviation():
    cells, parent = _group(
        [{"FreiEFH": 1}, {"MFH_3bis6Wohnungen": 1}],
        [{"FreiEFH": 1}, {"MFH_3bis6Wohnungen": 4}],
        [{"1_Wohnung": 1}, {"3bis6_Wohnungen": 1}],
    )
    parent["EFH_DHH_Geb_Gebaeudetyp_Groesse_1km-Gitter"] = 2
    _, deviations = buildings.fit_buildings(cells, parent)
    assert _totals(deviations, "parent_margin").tolist() == [2, 2]
