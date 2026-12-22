"""Synthetic checks of the local household reconciliation."""

import numpy as np
import pandas as pd
import pytest

from cleancensus import households
from cleancensus.harmonization import build_topic_specs_for_level
from cleancensus.households import share_singles
from cleancensus.tenure import HH_ADJ_100
from cleancensus.topics import build_new_topic_specs


SPECS = {s.name: s for s in build_topic_specs_for_level("100m") + build_new_topic_specs("100m")}
TOPICS = [SPECS[n] for n in ("Haushaltsgroesse", "Lebensform", "HH_Familientyp", "HH_Seniorenstatus")]
SIZE, LIFE, FAMILY, STATUS = [s.child_cat_cols for s in TOPICS]
TOTALS = [s.child_row_total_col + "_adj" for s in TOPICS]
CATEGORIES = SIZE + LIFE + FAMILY + STATUS
PARENT_COLS = [c for s in TOPICS for c in s.parent_cat_cols]
SINGLES = [SIZE[0], LIFE[0], FAMILY[0]]
POP = "POP_TOTAL_100m_adj"


def cell(key, sizes, *, young=0, old=0, group="K"):
    """Build matching margins with couples without children as all non-singles."""
    total = sum(sizes)
    pairs = total - sizes[0]
    return {
        "GITTER_ID_100m": key, "GITTER_ID_1km": group,
        POP: young + old, "AGE_64_M": young,
        **{f"AGE_{i}": 0.0 for i in range(101)},
        "AGE_64": young, "AGE_65": old,
        **dict.fromkeys(TOTALS, total),
        **dict.fromkeys(CATEGORIES, 0.0),
        **dict(zip(SIZE, sizes)),
        LIFE[0]: sizes[0], LIFE[1]: pairs,
        FAMILY[0]: sizes[0], FAMILY[1]: pairs,
        STATUS[2]: total,
    }


def parent(cells):
    return pd.Series({
        "GITTER_ID_1km": "K",
        **dict(zip(PARENT_COLS, cells[CATEGORIES].sum())),
    })


def test_share_singles_scales_local_mix_and_falls_back_within_parent():
    cells = pd.DataFrame([
        cell("A", [1, 3]), cell("B", [2, 2]), cell("C", [0, 3], group="J")
    ])
    cells.loc[0, LIFE[:3]] = [0, 1, 3]
    cells.loc[0, FAMILY[:3]] = [0, 0, 4]
    cells.loc[1, LIFE[:2]] = [4, 0]
    cells.loc[1, FAMILY[:2]] = [4, 0]
    before = cells.copy()
    result = share_singles(cells)
    np.testing.assert_allclose(result[LIFE[:3]], [[1, .75, 2.25], [2, .5, 1.5], [0, 3, 0]])
    np.testing.assert_allclose(result[FAMILY[:3]], [[1, 0, 3], [2, 0, 2], [0, 3, 0]])
    pd.testing.assert_frame_equal(cells, before)


def test_share_singles_missing_signal_is_explicit():
    cells = pd.DataFrame([cell("A", [0, 2])])
    cells.loc[0, LIFE[:2]] = [2, 0]
    with pytest.raises(ValueError, match="K.*Lebensform"):
        share_singles(cells)


def inconsistent():
    cells = pd.DataFrame([cell("A", [3, 7], young=17)])
    cells.loc[0, LIFE[:2]] = [4, 6]
    cells.loc[0, FAMILY[:2]] = [5, 5]
    return cells


def test_shared_household_counts():
    cells = inconsistent()
    cells.loc[0, TOTALS[1:]] = [11, 12, 13]
    result, _ = households.fit_households(cells, parent(cells), relief=None)
    # The median minimizes parent deviations for this single inhabited cell.
    np.testing.assert_allclose(result[SINGLES], [[4, 4, 4]], atol=1e-6)
    assert (result[SINGLES] - cells[SINGLES]).abs().sum().sum() >= 2 - 1e-7
    np.testing.assert_allclose(result[TOTALS], [[10] * 4])
    for spec in TOPICS:
        np.testing.assert_allclose(result[spec.child_cat_cols].sum(axis=1), [10])


def test_incompatible_parent():
    cells = inconsistent()
    _, deviations = households.fit_households(cells, parent(cells), relief=None)
    assert set(deviations["category"]) == set(PARENT_COLS)
    assert set(deviations["GITTER_ID_1km"]) == {"K"}
    singles = deviations.set_index("category").loc[[s.parent_cat_cols[0] for s in TOPICS[:3]]]
    np.testing.assert_allclose(singles["old"], [3, 4, 5])
    np.testing.assert_allclose(singles["new"], [4, 4, 4], atol=1e-6)
    np.testing.assert_allclose(singles["delta"], [1, 0, -1], atol=1e-6)
    assert deviations["delta"].abs().sum() == pytest.approx(4, abs=2e-7)


def test_no_change_if_consistent():
    cells = pd.DataFrame([cell("Z", [0.25, 1.5]), cell("A", [0, 0])], index=[12, 8])
    cells[CATEGORIES] = cells[CATEGORIES].astype("float32")
    result, deviations = households.fit_households(cells, parent(cells), relief=None)
    pd.testing.assert_frame_equal(result, cells, check_exact=True)
    assert (deviations["delta"] == 0).all()


def test_joint_rules_and_order():
    cells = pd.DataFrame([cell("B", [2, 1]), cell("A", [0, 1, 1])], index=[5, 3])
    cells.loc[5, LIFE] = [2, 0, 0, 0, 0, 0, 1]
    cells.loc[3, LIFE] = [0, 0, 0, 0, .5, 1.5, 0]
    cells.loc[3, FAMILY] = [0, 0, 2, 0, 0]
    cells.loc[5, STATUS] = [0, 3, 0]
    before = cells.copy()
    result, _ = households.fit_households(cells, parent(cells), relief=None)
    again, _ = households.fit_households(cells.iloc[::-1], parent(cells), relief=None)
    pd.testing.assert_frame_equal(result, again.iloc[::-1], check_exact=True)
    pd.testing.assert_frame_equal(cells, before)
    pd.testing.assert_frame_equal(result.drop(columns=CATEGORIES), before.drop(columns=CATEGORIES))
    assert (result[CATEGORIES] >= 0).all().all()
    np.testing.assert_allclose(result[LIFE[-1]], result[FAMILY[-1]], atol=1e-7)
    np.testing.assert_allclose(result[LIFE[4:6]].sum(axis=1), result[FAMILY[3]], atol=1e-7)
    np.testing.assert_allclose(result[LIFE[1:4]].sum(axis=1), result[FAMILY[1:3]].sum(axis=1), atol=1e-7)
    assert (result[FAMILY[2]] <= result[SIZE[2:]].sum(axis=1) + 1e-7).all()
    assert (result[STATUS[1]] <= result[SIZE[1:]].sum(axis=1) + 1e-7).all()


def test_parent_objective_precedes_local_changes():
    cells = pd.DataFrame([cell("A", [1, 0]), cell("B", [1, 0])])
    targets = parent(pd.DataFrame([cell("A", [0, 2])]))
    result, deviations = households.fit_households(cells, targets, relief=None)
    np.testing.assert_allclose(result[SINGLES], 0, atol=1e-7)
    assert deviations["delta"].abs().sum() <= 1.1e-7


@pytest.mark.parametrize("column", [SIZE[1], HH_ADJ_100])
def test_non_finite_input_identifies_group(column):
    cells = inconsistent()
    cells.loc[0, column] = np.nan
    with pytest.raises(ValueError, match="K.*finite"):
        households.fit_households(cells, parent(cells), relief=None)


def test_wrong_parent_rejected():
    cells = inconsistent()
    targets = parent(cells)
    targets["GITTER_ID_1km"] = "D"
    with pytest.raises(ValueError, match="D"):
        households.fit_households(cells, targets, relief=None)


@pytest.mark.parametrize("relief", [1, .5, 0])
def test_size_swap(relief):
    cells = pd.DataFrame([cell("B", [1, 1], young=4), cell("A", [0, 2], young=3)], index=[8, 1])
    result, report = households.fit_households(cells, parent(cells), relief=relief)
    np.testing.assert_allclose(report["F0"], 1)
    np.testing.assert_allclose(report["Fmin"], 0, atol=1e-7)
    np.testing.assert_allclose(report["delta"], 0, atol=1.1e-7)
    np.testing.assert_allclose(result[SIZE] @ np.arange(1, 7), [3 + relief, 4 - relief], atol=3e-7)
    fixed = cells.columns.difference(CATEGORIES)
    pd.testing.assert_frame_equal(cells[fixed], result[fixed], check_exact=True)


def test_fixed_conflict():
    cells = pd.DataFrame([cell("A", [2, 0], young=1), cell("B", [0], old=8)])
    result, report = households.fit_households(cells, parent(cells), relief=1)
    np.testing.assert_allclose(report[["F0", "Fmin"]], 1, atol=1e-7)
    pd.testing.assert_frame_equal(result, cells, check_exact=True)
    by_cell = households.household_shortages(result)
    np.testing.assert_allclose(by_cell["floor"], [1, 0])
    np.testing.assert_allclose(by_cell["excess"], [0, 0])


def test_tiny_size_classes_remain_feasible_with_fixed_status():
    # Each small margin is below the solver tolerance, but their sum exceeds it.
    cells = pd.DataFrame([cell("A", [1, 6e-10, 6e-10], young=1)])
    result, report = households.fit_households(cells, parent(cells), relief=1)
    pd.testing.assert_frame_equal(result, cells, check_exact=True)
    assert report["F0"].iloc[0] == pytest.approx(3e-9, abs=1e-12)
    assert households.household_shortages(result)["shortage"].iloc[0] == pytest.approx(3e-9, abs=1e-12)


def test_open_size():
    cells = pd.DataFrame([cell("A", [0, 0, 0, 0, 0, 1], young=8)])
    result, report = households.fit_households(cells, parent(cells), relief=1)
    pd.testing.assert_frame_equal(result, cells, check_exact=True)
    np.testing.assert_allclose(report[["F0", "Fmin"]], 0)


def test_mixed_status():
    cells = pd.DataFrame([cell("A", [1, 0], young=1)])
    cells.loc[0, STATUS] = [0, 1, 0]
    result, _ = households.fit_households(cells, parent(cells), relief=1)
    assert result.loc[0, STATUS[1]] == pytest.approx(0, abs=1e-7)


def test_status_swap_at_65():
    cells = pd.DataFrame([cell("A", [1], young=1), cell("B", [1], old=1)])
    cells.loc[0, STATUS] = [1, 0, 0]
    result, report = households.fit_households(cells, parent(cells), relief=1)
    np.testing.assert_allclose(report["F0"], 2)
    np.testing.assert_allclose(report["Fmin"], 0, atol=1e-7)
    np.testing.assert_allclose(result[STATUS], [[0, 0, 1], [1, 0, 0]], atol=2e-7)


@pytest.mark.parametrize(("young", "old", "need"), [(1, 3, 0), (3, 1, 0), (4, 0, 1), (0, 4, 1)])
def test_mixed_household_needs_both_ages(young, old, need):
    cells = pd.DataFrame([cell("A", [0, 0, 0, 1], young=young, old=old)])
    cells.loc[0, STATUS] = [0, 1, 0]
    result, report = households.fit_households(cells, parent(cells), relief=1)
    np.testing.assert_allclose(report[["F0", "Fmin"]], need, atol=2e-7)
    by_cell = households.household_shortages(result)
    np.testing.assert_allclose(by_cell["excess"], need, atol=2e-7)


def test_tiny_float32_mismatch_keeps_fixed_values():
    cells = pd.DataFrame([cell("A", [0.1, 0.2], young=0.5)])
    cells[CATEGORIES + [HH_ADJ_100]] = cells[CATEGORIES + [HH_ADJ_100]].astype("float32")
    cells.loc[0, "AGE_64"] += 1e-6
    result, report = households.fit_households(cells, parent(cells), relief=1)
    pd.testing.assert_series_equal(result[HH_ADJ_100], cells[HH_ADJ_100], check_exact=True)
    np.testing.assert_allclose(report["F0"], 0, atol=1e-7)


@pytest.mark.parametrize("issue", ["missing", "inconsistent", "invalid"])
def test_age_comparison_rejects_bad_age_counts(issue):
    cells = pd.DataFrame([cell("A", [1], young=1)])
    if issue == "missing":
        del cells["AGE_37"]
    elif issue == "inconsistent":
        cells[POP] = cells[POP] + .01
    else:
        cells.loc[0, "AGE_100"] = np.nan
    targets = parent(cells)
    households.fit_households(cells, targets, relief=None)
    with pytest.raises(ValueError, match="K.*age"):
        households.fit_households(cells, targets, relief=1)


@pytest.mark.parametrize("relief", [-.01, 1.01, np.nan])
def test_invalid_relief_rejected(relief):
    cells = inconsistent()
    with pytest.raises(ValueError, match="relief"):
        households.fit_households(cells, parent(cells), relief=relief)


def test_consistent_decimals_are_not_perturbed():
    cells = pd.DataFrame([cell("A", [.1, .2], young=.5), cell("B", [.3, .7], young=1.7)])
    result, _ = households.fit_households(cells, parent(cells), relief=1)
    pd.testing.assert_frame_equal(cells, result, check_exact=True)


def test_share_singles_uses_supplied_parent_shares_first():
    cells = pd.DataFrame([cell("A", [1, 3]), cell("B", [2, 2])])
    cells.loc[1, LIFE[:2]] = [4, 0]
    cells[TOPICS[1].parent_cat_cols] = [3., 1., 4., 0., 0., 0., 0.]
    result = share_singles(cells)
    np.testing.assert_allclose(result.loc[1, LIFE[:3]].astype(float), [2, .4, 1.6])


def test_share_singles_roundoff_does_not_create_negative_categories():
    cells = pd.DataFrame([cell("A", [1., 0.])])
    cells.loc[0, SIZE[0]] += 1e-8
    cells.loc[0, LIFE[:2]] = [0., 1.]
    result = share_singles(cells)
    assert (result[CATEGORIES] >= 0).all().all()
    np.testing.assert_allclose(result[SINGLES], 1, atol=1e-7)


def test_share_singles_rejects_nonfinite_weights():
    cells = pd.DataFrame([cell("A", [1, 1])])
    cells.loc[0, FAMILY[1]] = np.nan
    with pytest.raises(ValueError, match="K.*finite"):
        share_singles(cells)
