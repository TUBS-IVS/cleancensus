import itertools

import numpy as np
import pandas as pd
import pytest


def test_assignment_matches_brute_force_and_can_make_a_cycle():
    pytest.importorskip("numba")
    from tools.variant_hplus import hungarian
    cost = np.array([[0., -5., 7.], [7., 0., -4.], [-3., 7., 0.]])
    np.testing.assert_array_equal(hungarian(cost), [1, 2, 0])
    rng = np.random.default_rng(42)
    for n in range(2, 7):
        a = rng.normal(size=(n, n))
        best = min(a[np.arange(n), perm].sum() for perm in itertools.permutations(range(n)))
        chosen = hungarian(a)
        assert sorted(chosen) == list(range(n))
        assert a[np.arange(n), chosen].sum() == pytest.approx(best)


def test_packet_keys_keep_counts_and_workers_with_open_sizes():
    pytest.importorskip("numba")
    from tools.variant_hplus import packet_keys
    sizes = np.array([1, 3, 2, 2, 7, 8, 2, 2])
    jobs = np.array([[0, 0], [1, 0], [1, 0], [0, 0], [0, 1], [0, 1], [0, 1], [1, 1]])
    code = packet_keys(sizes, jobs)
    assert code[0]+code[1] == code[2]+code[3]
    assert code[4] != code[5]
    assert code[0]+code[7] != code[0]+code[6]
    assert code[0]+code[7]+code[1] != code[3]+code[2]+code[6]


def test_five_cells_are_optimized_jointly():
    pytest.importorskip("numba")
    from tools.variant_hplus import search
    rows = np.zeros((5, 33), dtype=np.int64)
    rows[:, [0, 1, 9, 10]] = 1
    rows[np.arange(5), 13+np.arange(5)] = 1
    target = np.roll(rows, 1, axis=0).astype(float)
    blocks = np.zeros((2, 5), dtype=np.int64)
    take, count = search(rows, np.zeros(5, np.int64), np.arange(6), target, blocks, 17)
    np.testing.assert_array_equal(rows[take], target)
    assert count[2] >= 1


def test_multi_household_exchange_uses_whole_occurrences():
    pytest.importorskip("numba")
    from tools.variant_hplus import search, packet_keys
    x = np.zeros((6, 33), dtype=np.int64)
    x[:, 0] = x[:, 13] = [1, 3, 2, 2, 1, 1]
    x[np.arange(6), x[:, 0]] = 1
    x[:, [9, 10]] = 1
    keys = packet_keys(x[:, 0], np.zeros((6, 1), dtype=int))
    target = x.reshape(3, 2, -1).sum(axis=1)[[1, 0, 2]].astype(float)
    take, _ = search(x, keys, np.arange(0, 7, 2), target, np.zeros((3, 3), np.int64), 13)
    np.testing.assert_array_equal(np.sort(take), np.arange(6))
    np.testing.assert_array_equal(x[take].reshape(3, 2, -1).sum(axis=1), target)


def test_balance_through_three_neighbors_with_different_job_profiles():
    pytest.importorskip("numba")
    from tools.variant_hplus import circulation
    x = np.zeros((6, 33), dtype=np.int64)
    x[:, 0] = x[:, 13] = [2, 3, 3, 1, 4, 2]
    x[np.arange(6), x[:, 0]] = 1
    x[:, [9, 10]] = 1
    jobs = np.array([0, 2, 1, 0, 2, 1])
    target = x[[3, 4, 5, 0, 1, 2]].reshape(3, 2, -1).sum(axis=1)
    residual = (x.reshape(3, 2, -1).sum(axis=1)-target).astype(float)
    take = np.arange(6)
    credit, stats = np.zeros(4), np.zeros(4, dtype=int)
    circulation(x, jobs, np.arange(0, 7, 2), take, residual, np.arange(3), 1,
                np.ones(33), credit, stats, np.arange(6) % 2 == 0)
    np.testing.assert_array_equal(np.sort(take), np.arange(6))
    np.testing.assert_array_equal(jobs[take], jobs)
    np.testing.assert_array_equal(x[take].reshape(3, 2, -1).sum(axis=1), target)
    np.testing.assert_array_equal(residual, 0)
    assert stats[3] == 3 and credit[0] == 12


def test_out_of_fold_ensemble_cannot_see_own_target():
    pytest.importorskip("numba")
    pytest.importorskip("sklearn")
    from tools.variant_hplus import ensemble
    rng = np.random.default_rng(22)
    features = rng.normal(size=(500, 7))
    fold = np.repeat(np.arange(5), 100)
    gain = (features[:, 2] > .5).astype(float)
    a = ensemble(features, fold, np.arange(500), gain, 42)
    assert a.shape == (500, 3) and np.isfinite(a).all()
    assert (a[gain == 1].mean(axis=0) > a[gain == 0].mean(axis=0)).all()
    gain[fold == 2] += 3
    b = ensemble(features, fold, np.arange(500), gain, 42)
    np.testing.assert_array_equal(a[fold == 2], b[fold == 2])


def test_group_schedules_cover_every_cell_and_use_same_capacity():
    pytest.importorskip("numba")
    from tools.variant_hplus import schedule
    rng = np.random.default_rng(42)
    score = rng.uniform(size=(79, 79))
    learned = schedule(79, score, 16, 1234)
    control = schedule(79, None, 16, 1234)
    assert not np.array_equal(learned, control)
    for a, b in zip(learned, control):
        np.testing.assert_array_equal(np.bincount(a), np.bincount(b))
        assert np.bincount(a).min() >= 5
    assert control[3].max() == 0


def test_joint_search_keeps_occurrences_in_square_and_frozen_cells():
    pytest.importorskip("numba")
    from tools.variant_hplus import optimize
    x = np.zeros((8, 33), dtype=np.int64)
    x[:, 0] = x[:, 13] = [1, 3, 2, 2, 1, 1, 3, 3]
    x[np.arange(8), x[:, 0]] = 1
    x[:, [9, 10]] = 1
    target = x.reshape(4, 2, -1).sum(axis=1)[[1, 0, 3, 2]].astype(float)
    km = np.array([0, 0, 1, 2])
    cell = np.repeat(np.arange(4), 2)
    result, log = optimize(x, np.zeros((8, 1), dtype=int), cell, km, target,
                           np.array([0]), np.array([1]), np.array([.5]), 42, 2, 4)
    assert set(result) == {"Control", "ML", "Hplus"}
    for assignment in result.values():
        np.testing.assert_array_equal(assignment, [1, 1, 0, 0, 2, 2, 3, 3])
    assert len(log) == 3
    target[0, 1] = np.nan
    with pytest.raises(ValueError):
        optimize(x, np.zeros((8, 1), dtype=int), cell, km, target,
                 np.array([0]), np.array([1]), np.array([.5]), 42, 2, 4)


def test_verify_rejects_local_regression_despite_city_gain():
    pytest.importorskip("numba")
    from tools.variant_hplus_pilot import verify, FEATURES, WORK8
    original = pd.DataFrame(0, columns=FEATURES+WORK8+["households"], index=range(5))
    original[["persons", "households", "size1", "M0", "younger"]] = 1
    original.loc[[0, 2, 4], "building0"] = 1
    original.loc[[1, 3], "building1"] = 1
    goal = original.assign(parent=[0, 0, 0, 1, 1], quota=1)
    goal.loc[[0, 1], ["building0", "building1"]] = [[0, 1], [1, 0]]
    improved = goal[original.columns].copy()
    verify(goal, original, improved, "synpop")
    improved.loc[[3, 4], ["building0", "building1"]] = [[1, 0], [0, 1]]
    with pytest.raises(ValueError, match="building0"):
        verify(goal, original, improved, "synpop")


def test_audit_rejects_missing_square_and_discarded_checkpoint():
    pytest.importorskip("numba")
    from tools.variant_hplus_pilot import audit
    log = pd.DataFrame(dict(square=[0, 1], cells=[1, 2], households=[2, 5],
                            H_loss=[10., 9.], Control_loss=[10., 8.], ML_loss=[10., 7.],
                            Hplus_loss=[10., 6.], start=["H", "ML"]))
    goal = pd.DataFrame(dict(parent=["a", "a", "b", "b"], quota=[0, 2, 4, 1]))
    audit(log, goal)
    with pytest.raises(ValueError):
        audit(log.iloc[:1], goal)
    with pytest.raises(ValueError):
        audit(log.assign(Hplus_loss=[10., 7.5]), goal)


def test_floor_accounts_for_stock_that_cannot_match_cell_optima():
    pytest.importorskip("numba")
    from tools.variant_hplus_pilot import stock_floor
    target = np.array([[0., 2., 0., 0., 0., 0.]]*2)
    hist = np.array([[2, 0, 0, 0, 0, 0, 0]]*2)
    people = np.array([4, 4])
    floor = stock_floor(target, people, hist, np.array([1, 2, 1, 0, 0, 0]), 6, np.zeros(2))
    assert floor == pytest.approx(4.)
    assert stock_floor(target, people, hist, target.sum(axis=0), 6, np.zeros(2)) == pytest.approx(0.)
    # One single-worker household may be any size, but a three-worker one needs three people.
    hist[0] = [1, 0, 0, 1, 0, 0, 0]
    with pytest.raises(ValueError):
        stock_floor(target, people, hist, target.sum(axis=0), 6, np.zeros(2))


def test_stock_floor_handles_open_tail_and_fractional_targets():
    pytest.importorskip("numba")
    from tools.variant_hplus_pilot import stock_floor
    target = np.array([[0., 0., 0., 0., .25, .75]])
    hist = np.array([[1, 0, 0, 0, 0, 0, 0]])
    stock = np.array([0, 0, 0, 0, 0, 1])
    assert stock_floor(target, np.array([8]), hist, stock, 8, np.array([.5])) == pytest.approx(.5)
    with pytest.raises(ValueError):
        stock_floor(target, np.array([8]), hist, stock, 6, np.array([.5]))


def test_size_breakdown_keeps_class_denominators_and_zero_targets():
    pytest.importorskip("numba")
    from tools.variant_hplus_pilot import size_breakdown, SIZES
    goal = pd.DataFrame([[2., 0., 0., 0., 0., 0.], [0., 1., 0., 0., 0., 0.]], columns=SIZES)
    after = pd.DataFrame([[0, 1, 1, 0, 0, 0], [1, 0, 0, 0, 0, 0]], columns=SIZES)
    out = size_breakdown(goal, {"Hplus": after}).set_index("category")
    assert out.loc["size1", "wape_pct"] == 150
    assert out.loc["size2", "wape_pct"] == 200
    assert np.isnan(out.loc["size3", "wape_pct"])
    assert out.absolute_error.sum() == 6


def test_stock_floor_chords_exclude_fractional_zero_error_without_cell_minima():
    pytest.importorskip("numba")
    from tools.variant_hplus_pilot import stock_floor
    # Without the integer chords the fractional target fits every other constraint.
    target = np.array([[.5, 1., .5, 0., 0., 0.]]*2)
    hist = np.array([[2, 0, 0, 0, 0, 0, 0]]*2)
    assert stock_floor(target, np.array([4, 4]), hist, target.sum(axis=0), 6, np.zeros(2)) == pytest.approx(2.)
