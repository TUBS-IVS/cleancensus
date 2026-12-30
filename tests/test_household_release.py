"""Definitions of the household release summary on three hand-computed cells."""
import numpy as np
import pandas as pd
import pytest

from cleancensus import households as h
from cleancensus.ab90_grid import OUTSIDE, RAW_POP
from cleancensus.plausibility import HH_RAW
from tools import household_release as tool

AVG = "DurchschnHHGroesse_Durchschn_Haushaltsgroesse_100m-Gitter"


def frames():
    """a: short of people. b: a home with 14 of 20 residents outside households. c: unpublished."""
    ref = pd.DataFrame(0., index=range(3), columns=h._CATEGORIES)
    ref[h._CELL] = list("abc")
    ref[h._POP] = [4., 20., 12.]
    ref[OUTSIDE] = [0., 14., np.nan]
    ref[RAW_POP] = [4., 20., np.nan]
    ref[HH_RAW] = [3., 3., np.nan]
    ref[h.HH_ADJ_100] = 2.
    ref[AVG] = [2., 1.5, np.nan]
    sizes = h._CATEGORIES[:6]
    ref.loc[:, sizes] = [[0, 1, 0, 0, 0, 1], [1, 1, 0, 0, 0, 0], [0, 2, 0, 0, 0, 0]]
    ref.loc[0, h._CATEGORIES[7]] = 1.
    cand = ref.copy()                                   # the six-person household moves from a into the home
    cand.loc[:, sizes] = [[1, 1, 0, 0, 0, 0], [0, 1, 0, 0, 0, 1], [0, 2, 0, 0, 0, 0]]
    cand.loc[0, h._CATEGORIES[7]] = .2
    published_sizes = np.full((3, 6), np.nan)
    published_sizes[0, [1, 5]] = published_sizes[1, [0, 1]] = 3.
    published = np.zeros((3, 21), dtype=bool)
    published[:, :6] = published_sizes > 0
    published[0, 7] = True
    return ref, cand, published_sizes, published


def test_every_key_follows_its_definition(monkeypatch):
    monkeypatch.setattr(tool, "MIN_HOUSEHOLDS", 2)
    s = tool.summarize(*frames())
    assert (s["cells"], s["households"], s["home_cells"], s["outside_residents"]) == (3, 6., 1, 14.)
    assert (s["comparable_cells"], s["above_one"], s["above_five"]) == (2, 1, 0)
    assert (s["above_one_all"], s["above_five_all"]) == (0, 0)
    assert s["shortfall_private"] == [4., 2.] and s["shortfall_all"] == [4., 0.]
    assert s["short_cells_gt1"] == [1, 1] and s["short_cells_gt5"] == [0, 0]
    assert s["short_cells_gt1_all"] == [1, 0] and s["short_cells_gt5_all"] == [0, 0]
    assert s["six_plus_in_home_cells"] == [0., 1.]
    assert s["size_error_home"] == [0., 2.5] and s["size_error_other"] == [2., .5]
    assert (s["published_sizes"], s["emptied_sizes"], s["distance_sizes"]) == (4, [0, 2], [8., 10.])
    assert (s["published_other"], s["emptied_other"]) == (1, [0, 1])
    assert s["at_most_one_sizes"] == [4, 4] and s["below_half_sizes"] == [4, 4]
    assert s["moved_share"] == 2 / 6 and s["moved_share_six"] == 1.
    failed = tool.accept(s)
    assert len(failed) == 5 and not any("other cells" in text for text in failed)


def test_shrunken_classes_are_measured_against_one_household_and_half_the_published_count():
    ref, cand, published_sizes, published = frames()
    stated = [(0, 1), (0, 5), (1, 0), (1, 1)]                  # the four published size counts
    for (row, size), count, old, new in zip(stated, [3., 3., 8., 3.], [1., 1. + 5e-7, 4., 1.5], [.5, 1.2, 3.9, 3.]):
        published_sizes[row, size] = count
        ref.loc[row, h._CATEGORIES[size]] = old
        cand.loc[row, h._CATEGORIES[size]] = new
    s = tool.summarize(ref, cand, published_sizes, published)
    assert s["at_most_one_sizes"] == [2, 1]                    # 1 + 5e-7 still counts as one household
    assert s["below_half_sizes"] == [2, 3]                     # 1.5 of 3 is half, not below it


def test_a_candidate_within_all_limits_is_accepted():
    ref, cand, sizes, published = frames()
    s = tool.summarize(ref, cand, sizes, published)
    s.update(emptied_sizes=[2, 2], emptied_other=[1, 1], six_plus_in_home_cells=[1., 1.],
             size_error_home=[.3, .3], size_error_other=[.3, .2], shortfall_private=[100., 44.])
    assert tool.accept(s) == []
    s["shortfall_private"] = [100., 46.]
    assert len(tool.accept(s)) == 1


@pytest.mark.parametrize("key", ["emptied_sizes", "emptied_other", "six_plus_in_home_cells",
                                 "size_error_home", "size_error_other", "shortfall_private"])
def test_a_missing_value_is_never_accepted(key):
    s = dict.fromkeys(["emptied_sizes", "emptied_other", "six_plus_in_home_cells",
                       "size_error_home", "size_error_other"], [1., 1.]) | {"shortfall_private": [100., 44.]}
    assert tool.accept(s) == []
    for pair in ([np.nan, s[key][1]], [s[key][0], np.nan]):
        assert len(tool.accept(s | {key: pair})) == 1


def test_files_with_other_cells_or_order_are_refused():
    ref, cand, sizes, published = frames()
    for other in (cand.iloc[::-1], cand.iloc[:2], cand.assign(**{h._CELL: list("abd")})):
        with pytest.raises(ValueError, match="same cells"):
            tool.summarize(ref, other, sizes, published)


def test_a_missing_household_count_is_refused():
    ref, cand, sizes, published = frames()
    cand.loc[0, h._CATEGORIES[7]] = np.nan              # would otherwise not count as emptied
    with pytest.raises(ValueError, match="finite"):
        tool.summarize(ref, cand, sizes, published)
