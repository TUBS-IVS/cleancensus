import numpy as np
import pandas as pd
import pytest


def test_roster_and_open_size():
    from tools.synpop_pilot import donors
    persons = pd.DataFrame(dict(household_id=[7]*7, household_size=[7]*7, age_group=[7]*6+[8],
                                building_type=[3]*7, gender=[1]*6+[2], ags=["03101"]*7))
    result = donors(persons)
    assert result.loc[7, ["persons", "size6", "mixed", "M7", "F8", "building1"]].tolist() == [7,1,1,6,1,1]
    with pytest.raises(ValueError):
        donors(persons.iloc[:-1])


def test_transport_preserves_margins_and_integrality():
    from tools.synpop_pilot import transport, integerize
    prior = np.array([[1., 1., 0.1], [1., 1., 1.], [1., 1., 1.]])
    fitted = transport(prior, np.array([3, 0, 7]), np.array([1., 5., 4.]))
    np.testing.assert_allclose(fitted.sum(axis=0), [1., 5., 4.], atol=1e-7)
    out = integerize(fitted, np.array([3, 0, 7]), np.array([1, 5, 4]))
    np.testing.assert_array_equal(out.sum(axis=1), [3,0,7])
    np.testing.assert_array_equal(out.sum(axis=0), [1,5,4])
    assert (out >= 0).all() and np.issubdtype(out.dtype, np.integer)
    with pytest.raises(ValueError):
        transport(prior, np.array([3, 0, 7]), np.array([2., 5., 4.]))


def test_whole_household_assignment():
    from tools.synpop_pilot import assign
    donors = np.array([[1., 0.], [0., 1.]])
    rows = np.array([[0, 1], [1, 0], [1, 0]])
    slots = np.array([0, 0, 1])
    selected = assign(slots, np.array([0, 0, 1]), np.array([1, 0, 0]), rows, donors,
                      np.ones(2), np.random.default_rng(42))
    np.testing.assert_array_equal(rows[selected], np.array([[1,0],[1,0],[0,1]]))


def test_score_uses_same_cells_before_abs():
    from tools.synpop_pilot import errors
    obs = pd.DataFrame({"persons": [8, 2]}, index=["x","y"])
    target = pd.DataFrame({"persons": [4, 6]}, index=["y","x"])
    assert errors(obs, target, ["persons"])["wape_pct"] == 40
    with pytest.raises(ValueError):
        errors(obs.iloc[:1], target, ["persons"])


def test_two_parents_one_empty_cell():
    from tools.synpop_pilot import donors, allocate, FEATURES
    hh = donors(pd.DataFrame(dict(household_id=[7,8,8], household_size=[1,2,2],
                                   age_group=[5,7,9], gender=[2,2,1], ags=["03101"]*3,
                                   building_type=[3,1,1])))
    ref = hh.loc[[7,8,7],FEATURES].copy().astype(float)
    ref.iloc[2] = 0
    ref.index = ["A","B","C"]
    ref["households"] = [1.,1.,0.]
    ref["parent"] = ["P","Q","Q"]
    for mode in ("weighted", "original"):
        expected, chosen, mapping = allocate(hh, ref, np.array([1,1,0]), mode, 11)
        np.testing.assert_array_equal(chosen.households, [1,1,0])
        np.testing.assert_allclose(expected.households, [1.,1.,0.])
        assert len(mapping) == 2 and chosen.persons.sum() == 3


def test_swap_never_crosses_boundary_and_preserves_people():
    from tools.synpop_pilot import improve

    rows = np.array([[1], [3], [5]])
    target = np.array([[3], [1], [5]])
    result = improve(rows, np.array([0,1,2]), target, np.ones(1), np.random.default_rng(42))
    np.testing.assert_array_equal(rows[result], target)


def test_one_complete_transport_cell_with_zero_targets():
    from tools.synpop_pilot import transport
    np.testing.assert_array_equal(transport(np.array([[0.,0.]]), np.array([0]), np.zeros(2)), [[0,0]])


def test_exchange_preserves_parent_margins():
    from tools.mid_exchange import exchange
    from tools.synpop_pilot import FEATURES
    target = pd.DataFrame(0., index=list("abc"), columns=FEATURES)
    target["persons"] = [3., 1., 5.]
    target["parent"] = ["p", "p", "q"]
    assigned = target[FEATURES].copy()
    assigned["persons"] = [1., 3., 5.]
    before, after = exchange(target, assigned, 1234)
    assert before.persons.tolist() == [1,3,5]
    assert after.persons.tolist() == [3,1,5]
    assert after.households.tolist() == [1,1,1]



def test_shuffle_every_size_keeps_only_square_and_quotas():
    from tools.synpop_pilot import CELL, FEATURES, shuffle_within_size
    ref = pd.DataFrame({"parent": ["P", "P", "Q"]}, index=["a", "b", "c"])
    original = pd.DataFrame(0, index=[1, 2, 3], columns=FEATURES)
    original["persons"] = [1, 4, 9]
    mapping = pd.DataFrame({CELL: ref.index, "synpop_id": original.index})
    out = shuffle_within_size(mapping, ref, original, 3, keep_sizes=False)
    assert out.persons.tolist() == [4, 1, 9]
    assert out.households.tolist() == [1, 1, 1]



def test_age_groups_for_legacy_comparison():
    from tools.synpop_pilot import AGE, common_ages
    data = pd.DataFrame([range(20)], columns=AGE)
    result = common_ages(data)
    assert result.iloc[0].tolist() == [1, 2, 7, 5, 6, 24, 21, 12, 27, 15, 16, 54]
