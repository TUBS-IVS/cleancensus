"""Tests for adaptive, integer and recombined household pilots."""
import numpy as np
import pytest

pytest.importorskip("numba")


def households(sizes):
    x = np.zeros((len(sizes), 33), dtype=np.int64)
    x[:, 0] = x[:, 18] = sizes
    x[np.arange(len(x)), np.minimum(sizes, 6)] = 1
    x[:, [9, 10]] = 1
    return x


def test_q_values_use_immediate_and_future_reward():
    from tools.variant_n import Policy
    model = Policy(3)
    model.learn(0, 1, 4., 1)
    model.learn(2, 0, 0., 0)
    assert model.q[2, 0] > 0
    assert model.q[0, 1] > model.q[0, 0]
    assert sum(model.choose(0) == 1 for _ in range(100)) > 60


def test_integer_model_selects_joint_balance_and_rejects_reuse():
    from tools.variant_n import select
    x = households([1, 3, 2, 2])
    cell = np.array([0, 0, 1, 1])
    target = np.stack([x[2:].sum(axis=0), x[:2].sum(axis=0)]).astype(float)
    proposals = np.array([[0, 2, -1], [1, 3, -1], [1, 2, -1]])
    ix, _ = select(x, cell, target, proposals, 1.)
    assert sorted(ix) == [0, 1]
    ix, _ = select(x, cell, target, proposals[:1], 1.)
    assert not len(ix)


def test_new_sizes_only_accepted_if_square_inventory_matches():
    from tools.variant_n import select, apply_moves
    x = households([1, 3, 2, 2])
    cell = np.array([0, 0, 1, 1])
    target = np.stack([x[2:].sum(axis=0), x[:2].sum(axis=0)]).astype(float)
    candidates = np.array([[1, 0, 5], [2, 3, 5]])
    ix, _ = select(x, cell, target, candidates, 1.)
    assert sorted(ix) == [0, 1]
    moved, inactive, order = apply_moves(x, x[:, 13:], candidates[ix])
    np.testing.assert_array_equal(moved[:, 0], [2, 2, 1, 3])
    np.testing.assert_array_equal(moved[:, 13:], inactive)
    np.testing.assert_array_equal(order, np.arange(4))
    np.testing.assert_array_equal(x[:, 0], [1, 3, 2, 2])
    ix, _ = select(x, cell, target, candidates[:1], 1.)
    assert not len(ix)


def test_empirical_support_and_nonworking_people_are_required():
    from tools.variant_n import profiles, propose
    x = households([1, 3, 2, 2])
    inactive = x[:, 13:].copy()
    offsets = np.array([0, 2, 4])
    support, types = profiles(x, inactive)
    choices = propose(x, inactive, offsets, types, support, 6, 42)
    assert any(tuple(move) == (1, 0, 5) for move in choices)
    assert not len(propose(x, inactive, offsets, types, support*0, 6, 42))
    assert not len(propose(x, inactive*0, offsets, types, support, 6, 42))


def test_age_sampler_uses_only_supported_nonworkers_and_preserves_seniors():
    from tools.variant_n import condition, profiles
    x = households([1, 1, 1])
    x[1, 18], x[1, 19] = 0, 1
    inactive = x[:, 13:].copy()
    inactive[2] = 0
    freq, types = profiles(x, inactive)
    target = x[[1, 0, 2]].astype(float)
    expected = target.copy()
    row, people, count = condition(x.copy(), inactive.copy(), np.arange(3), target, types.copy(), freq, 88)
    assert count == 1
    np.testing.assert_array_equal(row, expected)
    np.testing.assert_array_equal(people[2], 0)
    np.testing.assert_array_equal(people.sum(axis=0), inactive.sum(axis=0))
    _, _, count = condition(x.copy(), inactive.copy(), np.arange(3), target, types.copy(), freq*0, 88)
    assert count == 0


def test_catalog_search_respects_job_classes_and_greedy_balances_supply():
    from tools.variant_n import offers, greedy, propose, profiles
    x = households([1, 3, 2, 2])
    cell = np.array([0, 0, 1, 1])
    target = np.stack([x[2:].sum(axis=0), x[:2].sum(axis=0)]).astype(float)
    inactive = x[:, 13:]
    support, types = profiles(x, inactive)
    candidates = propose(x, inactive, np.array([0, 2, 4]), types, support, 6, 42)
    chosen = greedy(x, cell, target, candidates)
    assert len(chosen) == 2
    assert not len(offers(x, cell, np.arange(4), target, 42))
    assert len(offers(x, cell, np.zeros(4, int), target, 42)) >= 2


def test_generator_rejects_modified_workers_and_unsupported_rosters():
    from tools.variant_n import verify_profiles
    x = households([2, 2])
    inactive = x[:, 13:].copy()
    inactive[:, 5] = 1
    altered = x.copy()
    altered[0, 18], altered[0, 19] = 1, 1
    with pytest.raises(ValueError):
        verify_profiles(x, inactive, altered, inactive, np.zeros(2, int), 6)
    with pytest.raises(ValueError):
        verify_profiles(x, inactive, altered, altered[:, 13:], np.zeros(2, int), 6)


def test_all_arms_start_from_same_h_and_preserve_counts_before_deadline():
    from tools.variant_m import squares
    from tools.variant_n import experiment, VARIANTS
    from tools.variant_n_pilot import warm_kernels
    # Compile every kernel first, the budget below is only 0.2 s.
    warm_kernels(single_thread=False)
    x = households([1, 3, 2, 2])
    cell = np.array([0, 0, 1, 1])
    km = np.array([0, 0])
    goal = np.stack([x[2:].sum(axis=0), x[:2].sum(axis=0)]).astype(float)
    hist = np.zeros((2, 7), dtype=int)
    hist[:, 0] = 2
    jobs = np.zeros((4, 8), dtype=np.int64)
    parts = squares(x, jobs, cell, km, goal, hist)
    for arm in (*VARIANTS, "Repeat", "Loop"):
        where, new, people, cost = experiment(parts, cell, x, x[:, 13:].copy(), jobs, arm, 42, 2, .2, 8)
        np.testing.assert_array_equal(np.bincount(where), 2)
        np.testing.assert_array_equal(np.bincount(where, weights=new[:, 0]), 4)
        np.testing.assert_array_equal(new[:, 13:], people)
        assert cost["elapsed"] >= .2 and cost["last"] <= .2
        assert cost["covered"] == 1
        assert (cost["q_updates"] > 0) == (arm in ("RL", "Fusion", "Repeat"))
        np.testing.assert_array_equal(parts[0].x, x)


def test_ilp_limits_absolute_age_regressions():
    from tools.variant_n import select
    x = households([1, 3, 2, 2])
    x[1, 18:20] = [1, 2]
    cell = np.array([0, 0, 1, 1])
    target = np.stack([x[:2].sum(axis=0), x[2:].sum(axis=0)]).astype(float)
    target[:, 1:7] = target[::-1, 1:7]
    pairs = np.array([[0, 2, -1], [1, 3, -1]])
    ix, _ = select(x, cell, target, pairs, .5, np.zeros(4))
    assert not len(ix)


def test_greedy_arm_applies_selected_rows_after_refinement():
    from tools.variant_m import squares
    from tools.variant_n import enrich, profiles
    x = households([1, 3, 2, 2])
    cell = np.array([0, 0, 1, 1])
    target = np.stack([x[2:].sum(axis=0), x[:2].sum(axis=0)]).astype(float)
    hist = np.zeros((2, 7), dtype=int)
    hist[:, 0] = 2
    jobs = np.zeros((4, 8), dtype=np.int64)
    part, = squares(x, jobs, cell, np.zeros(2, int), target, hist)
    inactive = x[:, 13:].copy()
    support, _ = profiles(x, inactive)
    new, _, _, _, info = enrich(part, part.initial, inactive, jobs, support, 6, "Generate", 42, .5)
    np.testing.assert_array_equal(new[:2, 0], [2, 2])
    assert info["transfers"] == 2


def test_false_infeasibility_with_feasible_incumbent_retries_without_presolve(monkeypatch):
    from types import SimpleNamespace
    from tools import variant_n as n
    real = n.milp
    calls = []

    def solver(*args, **kwargs):
        options = kwargs["options"]
        calls.append(options.get("presolve", True))
        if calls[-1]:
            return SimpleNamespace(status=2, x=None, message="infeasible")
        return real(*args, **kwargs)

    monkeypatch.setattr(n, "milp", solver)
    x = households([1, 3, 2, 2])
    target = np.stack([x[2:].sum(axis=0), x[:2].sum(axis=0)]).astype(float)
    ix, _ = n.select(x, np.array([0, 0, 1, 1]), target, np.array([[0, 2, -1], [1, 3, -1]]),
                     .5, np.zeros(4))
    assert calls == [True, False]
    assert sorted(ix) == [0, 1]


def test_stock_error_distinguishes_rounding_shortage_and_seats():
    from tools.variant_n_pilot import stock_error
    # Without a seat limit the second cell should receive the only large household.
    y = np.array([.15, .95])
    assert stock_error(y, 1, [1, 1]) == pytest.approx(.2)
    assert stock_error(y, 1, [1, 0]) == pytest.approx(1.8)
    assert stock_error(y, 0, [0, 0]) == pytest.approx(1.1)
    assert stock_error(y, 3, [2, 2]) == pytest.approx(1.9)
    with pytest.raises(ValueError):
        stock_error(y, 2, [1, 0])


def test_age_floor_keeps_residents_and_stock_with_negative_offset():
    from tools.variant_n_pilot import age_floor
    y = np.array([[.4, .6], [1.4, -.4]])
    # The residual population has already been subtracted from the target.
    assert age_floor(y, [1, 1], [1, 1]) == pytest.approx(1.6)
    assert age_floor(y, [1, 1], [0, 2]) == pytest.approx(3.6)
    with pytest.raises(ValueError):
        age_floor(y, [1, 1], [0, 3])


def test_pairing_refuses_unmatched_workers_and_missing_old_arms():
    import pandas as pd
    from tools.variant_n_pilot import match
    from tools.variant_m_pilot import ARMS
    from tools.variant_n import VARIANTS
    data = pd.DataFrame(dict(arm=list(ARMS)+list(VARIANTS)+["Repeat", "Loop"], workers=10, budget=30.))
    metrics = pd.DataFrame([dict(level="100m", population="including_residual", arm=arm+"_MiD",
                                  metric=metric, wape_pct=i)
                            for i, arm in enumerate(data.arm) for metric in ("sizes", "age_sex", "age_and_size")])
    result = match(metrics, data, "MiD")
    assert result.loc[result.arm == "M", "sizes_vs_M_pp"].item() == 0.
    with pytest.raises(ValueError):
        match(metrics, data.iloc[1:], "MiD")
    data.loc[0, "workers"] = 16
    with pytest.raises(ValueError):
        match(metrics, data, "MiD")


def test_repeat_improves_already_permuted_profiles_without_mutating_previous_state():
    from tools.variant_m import squares
    from tools.variant_n import profiles, resample
    x = households([1, 3, 2, 2])
    goal = np.stack([x[:2].sum(axis=0), x[2:].sum(axis=0)]).astype(float)
    hist = np.zeros((2, 7), dtype=int)
    hist[:, 0] = 2
    jobs = np.zeros((4, 8), dtype=np.int64)
    part, = squares(x, jobs, np.array([0, 0, 1, 1]), np.zeros(2, int), goal, hist)
    inactive = x[:, 13:].copy()
    support, _ = profiles(x, inactive)
    order = np.array([3, 2, 0, 1])
    new, free, keys, transfers, _ = resample(part, x, inactive, order, jobs, support, 6, 42)
    assert transfers == 2
    np.testing.assert_array_equal(np.add.reduceat(new[order], part.offset[:-1], axis=0), goal)
    np.testing.assert_array_equal(free, new[:, 13:])
    np.testing.assert_array_equal(x[:, 0], [1, 3, 2, 2])
    np.testing.assert_array_equal(keys, new[:, 0])


def test_integer_helper_composes_with_existing_scipy_scheduler():
    from scipy.optimize import linprog
    from tools.variant_n import select
    assert linprog([1.]).success
    x = households([1, 3, 2, 2])
    goal = np.stack([x[2:].sum(axis=0), x[:2].sum(axis=0)]).astype(float)
    ix, _ = select(x, np.array([0, 0, 1, 1]), goal, np.array([[0, 2, -1], [1, 3, -1]]), 1.)
    assert sorted(ix) == [0, 1]
