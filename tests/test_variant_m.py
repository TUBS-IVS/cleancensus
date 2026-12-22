"""Tests for the equal-time graph search on whole household occurrences."""
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pytest

pytest.importorskip("numba")


def graphs():
    rng = np.random.default_rng(42)
    return rng.normal(size=(6, 4, 3)), rng.normal(size=(6, 4, 4, 2))


def test_attention_excludes_self_and_commutes_with_permutations():
    from tools.variant_m import predict, initialize
    x, e = graphs()
    params = initialize(x, e, 8)
    base, a = predict(params, x, e)
    np.testing.assert_allclose(a.sum(axis=2), 1.)
    assert not np.diagonal(a, axis1=1, axis2=2).any()
    order = [2, 0, 3, 1]
    result, other = predict(params, x[:, order], e[:, order][:, :, order])
    np.testing.assert_allclose(result, base)
    np.testing.assert_allclose(other, a[:, order][:, :, order])
    e[:, 0, 1] += 5
    assert not np.allclose(predict(params, x, e)[0], base)


def test_backward_matches_numerical_gradient():
    from tools.variant_m import initialize, objective
    x, e = graphs()
    w = initialize(x, e, 7)
    y = np.linspace(0, 1, len(x))
    loss, grad = objective(w, x, e, y)
    assert np.isfinite(loss)
    for k in range(len(w)):
        h = np.zeros_like(w)
        h[k] = 1.e-5
        plus = objective(w+h, x, e, y)[0]
        minus = objective(w-h, x, e, y)[0]
        assert grad[k] == pytest.approx((plus-minus)/2.e-5, abs=1.e-7)


def test_spatial_crossfit_cannot_see_held_out_gains():
    from tools.variant_m import crossfit
    x, e = graphs()
    area = np.array([3, 3, 5, 5, 8, 8])
    y = np.arange(6, dtype=float)
    a, fold, weights = crossfit(x, e, y, area, 42)
    y[:2] += 10.
    b, _, _ = crossfit(x, e, y, area, 42)
    assert len(weights) == 3 and fold[0] == fold[1]
    np.testing.assert_array_equal(a[:2], b[:2])
    assert not np.allclose(a[2:], b[2:])
    with pytest.raises(ValueError):
        crossfit(x, e, y, np.zeros(6), 42)


def test_typed_edges_detect_supply_matching_demand():
    from tools.variant_m import graph
    stock = np.zeros((3, 33))
    stock[:, 0] = [4, 4, 4]
    stock[0, [1, 3]] = 1
    stock[1:, 2] = 2
    target = stock[[1, 0, 2]]
    nodes, edges = graph(stock, target, np.zeros((3, 7)), np.zeros((3, 8)))
    assert np.isfinite(nodes).all() and np.isfinite(edges).all()
    assert edges[0, 1, 0] > edges[0, 2, 0]
    assert edges[1, 0, 0] > edges[1, 2, 0]


def example():
    # The first two cells improve by exchanging a 1+3 for a 2+2 packet.
    sizes = np.tile([1, 3, 2, 2], 12)
    rows = np.zeros((48, 33), dtype=np.int64)
    rows[:, 0] = rows[:, 13] = sizes
    rows[np.arange(len(rows)), sizes] = 1
    rows[:, [9, 10]] = 1
    cell = np.repeat(np.arange(24), 2)
    km = np.repeat(np.arange(3), 8)
    target = rows.reshape(24, 2, -1).sum(axis=1)[np.arange(24)^1].astype(float)
    hist = np.zeros((24, 7), dtype=int)
    hist[:, 0] = 2
    return rows, np.zeros((48, 8), dtype=int), cell, km, target, hist


def test_graph_prior_uses_measured_group_gains_and_respects_boundaries():
    from tools.variant_m import graph_prior, squares
    inputs = example()
    blocks = squares(*inputs)
    with ThreadPoolExecutor(2) as pool:
        scores, trials = graph_prior(blocks, 1234, pool)
    assert len(trials) >= 3
    assert {t["square"] for t in trials} == {0, 1, 2}
    assert max(t["gain"] for t in trials) == 32
    for score in scores:
        assert score.shape == (8, 8) and np.isfinite(score).all()
        np.testing.assert_allclose(score, score.T)


def test_late_improvement_is_excluded_and_quota_is_unchanged():
    from tools.variant_m import keep
    base = (np.arange(2), 5.)
    better = (np.array([1, 0]), 3.)
    assert keep(base, better, 10.1, 10.) is base
    assert keep(base, better, 9.9, 10.) is better
    assert keep(better, base, 9.9, 10.) is better


def test_timed_engine_preserves_complete_households_and_protects_square():
    from tools.variant_m import squares, race, warmup
    rows, jobs, cell, km, goal, hist = example()
    blocks = squares(rows, jobs, cell, km, goal, hist)
    warmup()
    updated, stats, _ = race(blocks, cell, "Random", None, 42, 2, .15)
    np.testing.assert_array_equal(km[updated], km[cell])
    actual = np.zeros_like(goal)
    np.add.at(actual, updated, rows)
    np.testing.assert_array_equal(actual, goal)
    np.testing.assert_array_equal(np.bincount(updated), 2)
    assert 0 < stats["last_accepted"] <= stats["budget"]
    assert stats["elapsed"] >= stats["budget"]


def test_no_free_search_after_expensive_training():
    from tools.variant_m import squares, race
    parts = example()
    with pytest.raises(TimeoutError):
        race(squares(*parts), parts[2], "M", None, 42, 2, .000001)


def test_audit_catches_time_and_holdout_leaks():
    import pandas as pd
    from tools.variant_m_pilot import audit
    arms = ["Random", "M"]
    rows = [dict(arm=k, budget=30., workers=4, elapsed=30.05, covered=3,
                 completed=9, last_accepted=29., setup=1., guided=0 if k=="Random" else 3) for k in arms]
    trials = pd.DataFrame([dict(square=k, fold=k, gain=1., predicted=.5,
                                **{f"cell{i}": k*24+i for i in range(8)})
                           for k in range(3) for _ in range(9)])
    km = np.repeat(np.arange(3), 24)
    quota = np.ones(72)
    audit(rows, trials, km, quota, arms, 30., 4)
    for col, value in (("last_accepted", 30.01), ("budget", 31.), ("covered", 2),
                       ("guided", 0), ("elapsed", 28.), ("workers", 5)):
        with pytest.raises(ValueError):
            audit([rows[0], dict(rows[1], **{col:value})], trials, km, quota, arms, 30., 4)
    for col, value in (("fold", 2), ("cell3", 5), ("cell1", 45)):
        bad = trials.copy()
        bad.loc[0, col] = value
        with pytest.raises(ValueError):
            audit(rows, bad, km, quota, arms, 30., 4)


def test_timed_ensemble_uses_only_g_trials_for_ranking():
    from tools.variant_m_pilot import matching_trials
    import pandas as pd
    a, b = np.array([0, 1, 4, 6]), np.array([1, 2, 5, 7])
    logs = pd.DataFrame(dict(arm=["G", "H", "G"], left=[0, 1, 4], right=[1, 2, 5],
                             square=[0, 0, 1], fold=[2, 2, 1], gain=[2., 200., 4.]))
    km = np.repeat([0, 1], 4)
    tried, fold, gain = matching_trials(a, b, km, logs)
    np.testing.assert_array_equal(tried, [0, 2])
    np.testing.assert_array_equal(fold, [2, 2, 1, 1])
    np.testing.assert_array_equal(gain, [2., 4.])


def test_short_budgets_leave_room_for_a_guided_wave():
    from tools.variant_m import wave_size
    # A full 96-epoch wave took almost five seconds for the largest square.
    assert 4 <= wave_size(0, 6.) <= 16
    assert 4 <= wave_size(1, 4.) <= 16
    assert wave_size(0, 30.) == 96
    assert wave_size(1, 18.) == 96
    assert wave_size(2, 9.) == 48
    assert wave_size(1, .1) == 1


def test_model_guidance_is_in_the_result_before_deadline():
    from tools.variant_m import squares, race, warmup
    rows, jobs, cell, _, goal, hist = example()
    km = np.zeros(24, dtype=int)
    parts = squares(rows, jobs, cell, km, goal, hist)
    warmup()
    _, stats, _ = race(parts, cell, "HplusTime", lambda p: [np.ones((24, 24))], 42, 2, .15)
    assert stats["guided"] > 0
    assert stats["guided_covered"] == 1


def test_cached_timing_rejects_partial_guidance_and_unknown_tables(tmp_path):
    import pandas as pd
    from tools.variant_m_pilot import checked_frame, check_coverage
    from tools.variant_e_pilot import fingerprint
    f = pd.DataFrame({"first": [1], "second": [2]})
    f.to_parquet(tmp_path / "M.parquet")
    digests = {"M.parquet": fingerprint(f)}
    pd.testing.assert_frame_equal(checked_frame(tmp_path, "M", digests), f)
    f.assign(first=3).to_parquet(tmp_path / "M.parquet")
    with pytest.raises(ValueError):
        checked_frame(tmp_path, "M", digests)
    km = np.repeat([0, 1, 2], [12, 17, 18])
    quota = np.ones(len(km))
    quota[-1] = 0
    check_coverage([{"arm":"Random","guided_covered":0}, {"arm":"M","guided_covered":2}], km, quota)
    with pytest.raises(ValueError):
        check_coverage([{"arm":"M","guided_covered":1}], km, quota)


def test_paired_results_use_resident_layer_and_equal_budgets():
    import pandas as pd
    from tools.variant_m_pilot import paired
    times = pd.DataFrame({"arm":["Random","M","Ensemble","HplusTime"],"budget":[30.]*4})
    rows = [dict(arm=k+"_MiD", level="100m", population="including_residual", metric=metric, wape_pct=i)
            for i, k in enumerate(times.arm) for metric in ("sizes","age_sex","age_and_size")]
    results = pd.DataFrame(rows)
    extra = results.assign(population="private", wape_pct=99.)
    out = paired(pd.concat([results, extra]), times, "MiD")
    assert out.set_index("arm").loc["M","sizes"] == 1.
    assert out.set_index("arm").loc["M","sizes_vs_Hplus_pp"] == -2.
    with pytest.raises(ValueError):
        paired(results.iloc[1:], times, "MiD")
    with pytest.raises(ValueError):
        paired(results, times.assign(budget=[30, 30, 20, 30]), "MiD")
