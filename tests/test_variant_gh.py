import numpy as np
import pytest


def test_milp_preserves_people_and_workers_including_open_class():
    from tools.variant_gh import size_target
    target = np.array([1., 0, 0, 0, 0, 1])
    hist = np.array([1, 0, 0, 1, 0, 0, 0])
    np.testing.assert_array_equal(size_target(target, 9, hist, 8), target)
    np.testing.assert_array_equal(size_target(target, 9, hist, 6), [0, 0, 1, 0, 0, 1])
    # Both households have two workers, so neither may be a single.
    two = np.array([0, 0, 2, 0, 0, 0, 0])
    np.testing.assert_array_equal(size_target(target, 4, two, 6), [0, 2, 0, 0, 0, 0])
    np.testing.assert_array_equal(size_target(target, 0, np.zeros(7), 6), np.zeros(6))
    with pytest.raises(ValueError):
        size_target(target, 3, two, 6)


def test_block_reorders_complete_households_with_fixed_counts():
    pytest.importorskip("ortools")
    from tools.variant_gh import solve_block
    # 1+1+4 and 2+2+2 have exactly the same population, with different size mixes.
    sizes = np.array([1, 1, 4, 2, 2, 2])
    x = np.zeros((6, 33), dtype=int)
    x[:, 0] = x[:, 13] = sizes
    x[np.arange(6), sizes] = 1
    jobs = np.zeros((6, 2), dtype=int)
    jobs[[0, 3], 0] = 1
    goal = np.stack([x[3:].sum(axis=0), x[:3].sum(axis=0)]).astype(float)
    side, status, gain = solve_block(x, jobs, 3, goal, .1)
    assert status == "OPTIMAL" and gain == pytest.approx(12)
    np.testing.assert_array_equal(x[side].sum(axis=0), goal[0])
    assert side.tolist() == [False]*3 + [True]*3
    jobs[3] = [0, 1]
    fixed, _, gain = solve_block(x, jobs, 3, goal, .1)
    assert gain == 0
    np.testing.assert_array_equal(fixed, np.arange(6) < 3)


def test_block_cannot_improve_sizes_by_losing_age_fit():
    pytest.importorskip("ortools")
    from tools.variant_gh import solve_block
    x = np.zeros((4, 33), dtype=int)
    x[:, 0] = [1, 3, 2, 2]
    x[np.arange(4), x[:, 0]] = 1
    x[:2, 13] = [1, 3]
    x[2:, 14] = [2, 2]
    goal = np.stack([x[:2].sum(axis=0), x[2:].sum(axis=0)]).astype(float)
    goal[:, 1:7] = goal[::-1, 1:7].copy()
    side, _, gain = solve_block(x, np.zeros((4, 1), dtype=int), 2, goal, .1)
    assert gain == 0 and side.tolist() == [True, True, False, False]


def test_matching_respects_budget_and_avoids_overlapping_cells():
    from tools.variant_gh import select_pairs
    a, b = np.triu_indices(6, 1)
    ids = select_pairs(a, b, np.arange(len(a)), 2)
    assert len(ids) == 2 and ids[0] == len(a)-1
    assert len(set(a[ids]) | set(b[ids])) == 4


def test_learning_excludes_held_out_square_and_uses_actual_gains():
    pytest.importorskip("sklearn")
    from tools.variant_gh import predict_gains
    x = np.tile(np.arange(20)[:, None], (5, 1))
    groups = np.repeat(np.arange(5), 20)
    gain = (x[:, 0] > 9).astype(float)
    pred, fold = predict_gains(x, groups, np.arange(len(x)), gain, 42)
    assert pred[17] > pred[0] + .5
    changed = gain.copy()
    changed[groups == 0] += 1000
    other, _ = predict_gains(x, groups, np.arange(len(x)), changed, 42)
    np.testing.assert_array_equal(pred[groups == 0], other[groups == 0])
    assert len(np.unique(fold[groups == 0])) == 1
    with pytest.raises(ValueError):
        predict_gains(x, groups*0, np.arange(len(x)), gain, 42)


def test_milp_sparse_target_beats_known_feasible_size_counts():
    from tools.variant_gh import size_target
    # A presolved relaxation incorrectly discarded a feasible 16+15 allocation.
    t = np.array([14.702228546, 13.221662521, 0., 0., 3.262322426, 0.])
    optimum = size_target(t, 46, [18, 7, 6, 0, 0, 0, 0], 8)
    np.testing.assert_array_equal(optimum, [16, 15, 0, 0, 0, 0])


def test_pair_screen_requires_reciprocal_person_neutral_improvement():
    from tools.variant_gh import size_exchange_room
    held = np.array([[1, 0, 1, 0, 0, 0], [0, 2, 0, 0, 0, 0], [0, 0, 0, 2, 0, 0]])
    desired = held[[1, 0, 2]].astype(float)
    gain = size_exchange_room(held, desired, np.array([0, 0]), np.array([1, 2]))
    np.testing.assert_array_equal(gain, [8, 0])


def test_audit_rejects_leakage_and_unequal_budgets():
    import pandas as pd
    from tools.variant_gh_pilot import audit
    log = pd.DataFrame({"arm": ["G", "H", "G", "H"], "square": [0, 0, 1, 1],
                        "fold": [0, 0, 1, 1], "left": [0, 0, 2, 2], "right": [1, 1, 3, 3],
                        "gain": [0., 0., 1., 1.], "predicted": [1., 1., 0., 0.],
                        "status": ["OPTIMAL", "OPTIMAL", "FEASIBLE", "FEASIBLE"]})
    audit(log, np.array([0, 0, 1, 1]))
    for invalid in [log.iloc[:-1], log.assign(fold=[0, 1, 1, 1]), log.assign(left=0),
                    log.drop(columns="status"), log.assign(status="UNKNOWN"), log.assign(status="BROKEN"),
                    pd.concat([log, log], ignore_index=True)]:
        with pytest.raises(ValueError):
            audit(invalid, np.array([0, 0, 1, 1]))


def test_cached_output_detects_altered_trial_log(tmp_path):
    import pandas as pd
    from tools.variant_e_pilot import fingerprint
    from tools.variant_gh_pilot import checked_tables
    frames = {name: pd.DataFrame({"n": [2, 1]}) for name in ("trials", "G", "H")}
    digests = {name+".parquet": fingerprint(df) for name, df in frames.items()}
    for name, df in frames.items():
        df.to_parquet(tmp_path / (name+".parquet"))
    checked_tables(tmp_path, "mid", digests)
    frames["trials"].assign(n=0).to_parquet(tmp_path / "trials.parquet")
    with pytest.raises(ValueError, match="trials"):
        checked_tables(tmp_path, "mid", digests)


def test_cache_requires_destination_name_and_solver_budget(tmp_path):
    import pandas as pd
    from tools.variant_e_pilot import fingerprint
    from tools.variant_gh_pilot import checked_tables, audit
    for name in ("G", "H", "trials", "G_assignment", "H_assignment"):
        data = pd.DataFrame({"donor_id": [7], "before_cell": ["c1"], "renamed": ["c1"]})
        data.to_parquet(tmp_path / (name+".parquet"))
    digests = {p.name: fingerprint(pd.read_parquet(p)) for p in tmp_path.glob("*.parquet")}
    with pytest.raises(ValueError, match="assignment"):
        checked_tables(tmp_path, "synpop", digests)
    with pytest.raises(ValueError, match="budget"):
        audit(pd.DataFrame(), np.array([]), limit=1.5)


def test_prepare_refuses_sample_without_touching_city_files(monkeypatch):
    from tools import variant_gh_pilot as pilot
    monkeypatch.setattr("sys.argv", ["pilot", "--source", "prepare", "--sample"])
    monkeypatch.setattr(pilot, "prepare", lambda seeds: pytest.fail("Touched city targets"))
    with pytest.raises(SystemExit) as exc:
        pilot.main()
    assert exc.value.code == 2
