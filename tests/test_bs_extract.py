import pandas as pd
import pytest


def test_repeated_donor_and_cell_quota():
    from tools.bs_extract import aggregate_mid

    expanded = pd.DataFrame({"H_ID": [11, 11], "ZENSUS100m": ["A", "A"]})
    persons = pd.DataFrame({"H_ID": [11, 11], "HP_ALTER": [64, 65], "HP_SEX": [1, 2]})
    households = pd.DataFrame({"H_ID": [11], "H_GR": [2], "haustyp": [2]})
    result = aggregate_mid(expanded, persons, households)
    assert result.loc["A", ["households", "persons", "mixed", "size2", "M7", "F8"]].tolist() == [2, 4, 2, 2, 2, 2]
    with pytest.raises(ValueError, match="roster"):
        aggregate_mid(expanded, persons.head(1), households)


def test_donors_in_unsorted_expansion_order():
    from tools.bs_extract import aggregate_mid

    expanded = pd.DataFrame({"H_ID": [23, 11], "ZENSUS100m": ["B", "A"]})
    persons = pd.DataFrame({"H_ID": [11, 23], "HP_ALTER": [64, 65], "HP_SEX": [1, 2]})
    households = pd.DataFrame({"H_ID": [11, 23], "H_GR": [1, 1], "haustyp": [1, 2]})
    result = aggregate_mid(expanded, persons, households)
    assert result.loc["B", "older"] == result.loc["A", "younger"] == 1


def test_replay_preserves_integer_quota_and_other_targets():
    from tools.bs_replay import rescale

    raw = pd.DataFrame({"first": [1., 0.], "second": [2., 0.]}, index=["a", "b"])
    quota = pd.Series([0, 6], index=["b","a"])
    pd.testing.assert_frame_equal(rescale(raw, quota), raw.loc[quota.index] * 2)
    with pytest.raises(ValueError):
        rescale(raw, quota + 1)
