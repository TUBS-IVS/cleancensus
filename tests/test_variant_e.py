import numpy as np
import pandas as pd
import pytest


def test_ipu_updates_members_jointly_with_employment_constraints():
    from tools.variant_e import fit_ipu
    # Same age and sex totals, different joint distributions.
    x = np.eye(4)
    goal = np.array([[8., 2., 2., 8.]])
    fitted = fit_ipu(x, np.ones(4), np.array([0, 0, 1, 1]), np.array([[10, 10]]),
                     goal, np.ones(4), fixed_stock=False)
    np.testing.assert_allclose(fitted, goal, atol=.02)


def test_child_calibration_preserves_parent_stock_and_zeros():
    from tools.variant_e import fit_ipu
    x = np.eye(3)
    stock = np.array([5., 7., 2.])
    demand = np.array([[6, 2], [6, 0], [0, 0]])
    desired = np.array([[4., 2., 2.], [1., 5., 0.], [0., 0., 0.]])
    fitted = fit_ipu(x, stock, np.array([0, 0, 1]), demand, desired, np.ones(3), fixed_stock=True)
    np.testing.assert_allclose(fitted, desired, atol=.06)
    np.testing.assert_allclose(fitted.sum(axis=0), stock, atol=1e-6)
    assert fitted[1, 2] == 0 and not fitted[2].any()
    with pytest.raises(ValueError):
        fit_ipu(x, stock+1, np.array([0, 0, 1]), demand, desired, np.ones(3), fixed_stock=True)
    with pytest.raises(ValueError):
        fit_ipu(x, stock, np.array([0, 0, 0]), demand, desired, np.ones(3), fixed_stock=False)


def test_fixed_private_population_with_open_size_and_strata():
    from tools.variant_e import city_draw
    counts = np.array([3, 1])
    groups = np.array([0, 0, 0, 1])
    sizes = np.array([1, 2, 3, 7])
    draw = city_draw(np.array([2.4, .4, .2, 1]), groups, sizes, counts, 13, np.random.default_rng(42))
    assert sizes[draw].sum() == 13
    np.testing.assert_array_equal(np.bincount(groups[draw]), counts)
    with pytest.raises(ValueError, match="population"):
        city_draw(np.ones(4), groups, sizes, counts, 25, np.random.default_rng(42))


def test_integer_assignment_preserves_each_profile_and_entire_households():
    from tools.variant_e import allocate_children
    x = np.array([[1., 1., 0.], [1., 0., 1.], [1., 1., 0.], [1., 0., 1.]])
    zones = np.array([[2., 2., 0.], [2., 0., 2.], [0., 0., 0.]])
    strata = np.array([4, 4, 9, 9])
    slots = np.zeros((3, 10), dtype=int)
    slots[:2, [4, 9]] = 1
    placed = allocate_children(x, strata, slots, zones, np.ones(3), np.random.default_rng(42))
    np.testing.assert_array_equal(placed, [0, 1, 0, 1])
    with pytest.raises(ValueError):
        allocate_children(x, strata, slots+1, zones, np.ones(3), np.random.default_rng(42))


def test_hierarchy_keeps_people_and_households_after_separate_layer():
    from tools.variant_e import hierarchy, FEATURES, AGE
    people = pd.DataFrame(0, columns=FEATURES + ["employment"], index=range(3))
    people["persons"] = [1, 2, 1]
    people["size1"] = [1, 0, 1]
    people["size2"] = [0, 1, 0]
    people["younger"] = 1
    people["building0"] = 1
    people["M0"] = [1, 1, 0]
    people["F1"] = [0, 1, 1]
    people["employment"] = [0, 0, 1]
    ref = people.iloc[[0,1,2,0]].copy().astype(float)
    ref.index = list("abcd")
    ref["parent"] = ["P","P","Q","R"]
    ref["quota"] = [1,1,1,0]
    slots = np.array([[1,0],[1,0],[0,1],[0,0]])
    before, after, assignment, stats = hierarchy(
        people, np.ones(3), np.array([0,0,1]), slots, ref, [], ["employment"], 1234)
    for result in (before, after):
        np.testing.assert_array_equal(result.households, ref.quota)
        assert result.persons.sum() == 4 and result[AGE].sum().sum() == 4
        assert result.loc["d"].sum() == 0
    assert len(assignment) == 3 and stats["private_population"] == 4
    np.testing.assert_array_equal(before.employment, after.employment)
    with pytest.raises(ValueError):
        hierarchy(people, np.ones(3), np.array([0,0,1]), slots, ref.assign(quota=2), [], ["employment"], 1234)



def test_synpop_uses_reported_workers_and_shared_age_boundaries():
    from tools.variant_e_pilot import worker_proxy
    people = pd.DataFrame({"household_id": [21, 21, 5, 5, 5, 8], "gender": [1, 2, 1, 1, 2, 1],
                           "age_group": [4, 5, 6, 7, 9, 3], "employment": [3, 4, 5, 4, 1, 2]})
    proxy = worker_proxy(people)
    assert proxy.loc[21].tolist() == [1, 0, 0, 0, 0, 1, 0, 0]
    assert proxy.loc[5].tolist() == [0, 0, 1, 1, 0, 0, 0, 0]
    assert proxy.loc[8].sum() == 0
    with pytest.raises(ValueError):
        worker_proxy(people.assign(employment=0))


def test_replay_checks_cell_assignment_including_repeated_donors():
    from tools.variant_e_pilot import replay
    pool = pd.DataFrame({"persons": [1, 2]}, index=[4, 5])
    mapping = pd.DataFrame({"donor_id": [4, 4, 5], "before_cell": list("aab"), "cell": list("baa")})
    before = pd.DataFrame({"persons": [2, 2, 0], "households": [2, 1, 0]}, index=list("abc"))
    after = before.assign(persons=[3, 1, 0])
    replay(pool, mapping, before, after)
    with pytest.raises(AssertionError):
        replay(pool, mapping, before, before)


def test_validation_rejects_same_total_with_wrong_employment_profile():
    from tools.variant_e_pilot import EMPLOYED, AGE, SIZES, validate
    frame = pd.DataFrame(0, columns=EMPLOYED+AGE+SIZES, index=["a"])
    frame[["persons", "households", "M4", "size1", EMPLOYED[0]]] = 1
    ref = frame.assign(quota=1, parent="P")
    validate(ref, "mid", frame, frame)
    invalid = frame.copy()
    invalid[EMPLOYED[0]], invalid[EMPLOYED[1]] = 0, 1
    with pytest.raises(AssertionError):
        validate(ref, "mid", invalid, invalid)


def test_archive_checks_include_small_cells_and_both_population_layers():
    from tools.variant_e_pilot import verify_baseline
    original = pd.DataFrame({"arm": ["D", "D"], "population": ["private", "including_residual"],
                             "level": ["1-5", "100m"], "metric": ["persons"]*2, "n": [2, 4],
                             "wape_pct": [2.4, 3.2]})
    verify_baseline(original.iloc[::-1], original)
    with pytest.raises(AssertionError):
        verify_baseline(original.iloc[:1], original)
    with pytest.raises(AssertionError):
        verify_baseline(original.assign(wape_pct=0), original)


def test_city_fit_resolves_slow_margin_with_skewed_donors():
    from tools.variant_e import fit_ipu
    x = np.array([[2, 1, 0], [2, 0, 1]])
    result = fit_ipu(x, [9, 1], np.array([0, 0]), [[100]], [[200, 20, 80]], [3, 1, 1],
                     fixed_stock=False)
    np.testing.assert_allclose(result, [[20, 80]], atol=.01)


def test_larger_household_goes_where_unfilled_slots_will_leave_a_deficit():
    from tools.variant_e import allocate_children
    # Ten triples must go to the first cell, three singles to the second.
    # Only the four-person and three-person households have a choice.
    x = np.array([[4], [3]] + [[3]]*10 + [[1]]*3, dtype=float)
    where = allocate_children(x, np.repeat([0, 1, 2], [2, 10, 3]),
                              np.array([[1, 10, 0], [1, 0, 3]]), np.array([[33], [7]]),
                              np.array([2.]), np.random.default_rng(42))
    np.testing.assert_array_equal(np.bincount(where, weights=x[:, 0]), [33, 7])


def test_city_draw_can_bridge_unsupported_intermediate_size():
    from tools.variant_e import city_draw
    result = city_draw(np.array([.99, .01]), np.zeros(2, dtype=int), np.array([1, 3]),
                       np.array([1]), 3, np.random.default_rng(42))
    np.testing.assert_array_equal(result, [1])


def test_ipu_reports_change_of_soft_margins_and_final_fit():
    from tools.variant_e import fit_ipu
    diagnostics = []
    fit_ipu(np.eye(2), [4., 1.], np.zeros(2, int), [[10]], [[4., 6.]], [1., 1.],
            fixed_stock=False, diagnostics=diagnostics)
    assert diagnostics[0]["relative_change"] < 1e-6
    assert diagnostics[0]["relative_error"] < 1e-6


def test_reject_modified_workforce_slots_even_with_matching_totals(tmp_path):
    import json
    from tools.variant_e_pilot import fingerprint, read_slots
    freq = pd.DataFrame([[1, 0, 1, 0, 0, 0, 0]], columns=list("0123456"))
    (tmp_path/"run.json").write_text(json.dumps({"slots_digest": fingerprint(freq)}))
    freq.to_parquet(tmp_path/"slots.parquet")
    pd.testing.assert_frame_equal(freq, read_slots(tmp_path))
    freq.iloc[0, :3] = [0, 2, 0]
    freq.to_parquet(tmp_path/"slots.parquet")
    with pytest.raises(ValueError, match="slots"):
        read_slots(tmp_path)
