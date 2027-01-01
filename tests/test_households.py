"""Shared household groups of a cell and the age groups of its residents."""

import numpy as np
import pandas as pd
import pytest

from cleancensus.harmonization import build_topic_specs_for_level
from cleancensus.households import _available, share_singles
from cleancensus.topics import build_new_topic_specs


SPECS = {s.name: s for s in build_topic_specs_for_level("100m") + build_new_topic_specs("100m")}
TOPICS = [SPECS[n] for n in ("Haushaltsgroesse", "Lebensform", "HH_Familientyp", "HH_Seniorenstatus")]
SIZE, LIFE, FAMILY, STATUS = [s.child_cat_cols for s in TOPICS]
TOTALS = [s.child_row_total_col + "_adj" for s in TOPICS]
CATEGORIES = SIZE + LIFE + FAMILY + STATUS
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


@pytest.mark.parametrize("issue", ["missing", "inconsistent", "invalid", "negative"])
def test_age_groups_reject_ages_that_do_not_match_the_residents(issue):
    cells = pd.DataFrame([cell("A", [1], young=1, old=2), cell("B", [1], young=3)])
    np.testing.assert_array_equal(_available(cells, "K"), [[1, 2], [3, 0]])
    if issue == "missing":
        del cells["AGE_37"]
    elif issue == "inconsistent":
        cells[POP] = cells[POP] + .01
    else:
        cells.loc[0, "AGE_100"] = np.nan if issue == "invalid" else -1.
    with pytest.raises(ValueError, match="K.*age"):
        _available(cells, "K")
