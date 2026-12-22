import numpy as np
import pandas as pd
import pytest

from tools.synpop_pilot import FEATURES


def households(sizes):
    out = pd.DataFrame(0, columns=FEATURES, index=range(len(sizes)))
    out["persons"] = sizes
    out["F5"] = sizes
    out["younger"] = 1
    out["building1"] = 1
    for i, size in enumerate(sizes):
        out.loc[i, f"size{min(size, 6)}"] = 1
    return out.to_numpy(dtype=float)


def test_paired_move_unlocks_an_exact_size_fit_at_constant_population():
    from tools.variant_f import exchange
    x = households([1, 3, 2, 2])
    cell = np.array([0, 0, 1, 1])
    target = np.stack([x[2:].sum(axis=0), x[:2].sum(axis=0)])
    jobs = np.array([[0], [1], [1], [0]])
    take, stats = exchange(x, cell, np.array([0, 0]), target, jobs, None, 1234)
    np.testing.assert_array_equal(np.sort(take), np.arange(4))
    np.testing.assert_array_equal(jobs[take], jobs)
    np.testing.assert_array_equal(x[take[:2]].sum(axis=0), target[0])
    assert stats["pairs"] == 1


@pytest.mark.parametrize("same_jobs,same_cars,should_move", [
    (True, True, True), (False, True, False), (True, False, False)])
def test_cross_square_exchange_respects_every_profile(same_jobs, same_cars, should_move):
    from tools.variant_f import exchange
    x = households([1, 3])
    jobs = np.array([[1, 0], [1, 0] if same_jobs else [0, 1]])
    vehicles = np.array([[0, 1], [0, 1] if same_cars else [1, 0]])
    take, stats = exchange(x, np.arange(2), np.arange(2), x[::-1], jobs, vehicles, 1234)
    assert take.tolist() == ([1, 0] if should_move else [0, 1])
    assert stats["cross"] == int(should_move)


def test_refuse_size_gain_that_increases_age_error():
    from tools.variant_f import exchange
    x = households([1, 2])
    goal = x.copy()
    goal[:, :7] = goal[::-1, :7].copy()
    take, _ = exchange(x, np.arange(2), np.zeros(2, int), goal, np.ones((2, 1)), None, 42)
    np.testing.assert_array_equal(take, [0, 1])


def test_cross_exchange_considers_the_residual_in_the_entire_square():
    from tools.variant_f import exchange
    x = households([1, 2, 2, 1])
    # Each square already fits perfectly, with opposite deviations inside it.
    # Only the two first slots have matching employment profiles.
    goal = x[[1, 0, 3, 2]]
    take, _ = exchange(x, np.arange(4), np.array([0, 1, 0, 1]), goal,
                       np.array([[0], [0], [1], [2]]), None, 42)
    np.testing.assert_array_equal(take, np.arange(4))


def test_rebuild_preserves_instance_identity_and_checks_cached_counts(tmp_path):
    from tools.variant_e_pilot import WORK8
    from tools.variant_f_pilot import refine, check_result
    pool = pd.DataFrame(households([1, 3, 2]).astype(int), columns=FEATURES, index=[8, 2, 6])
    pool[WORK8] = 0
    mapping = pd.DataFrame({"donor_id": [8, 2, 6, 6], "cell": list("aabb")}, index=[7, 2, 18, 19])
    ref = pd.DataFrame([2*pool.loc[6], pool.loc[2]+pool.loc[8]], index=["a", "b"])
    ref["quota"], ref["parent"] = 2, "p"
    before, after, stats = refine(mapping, pool, ref, "synpop", 42, tmp_path)
    check_result(ref, before, after, "synpop")
    saved = pd.read_parquet(tmp_path / "assignment.parquet")
    pd.testing.assert_series_equal(saved.donor_id, mapping.donor_id)
    assert saved.cell.tolist() == list("bbaa")
    assert stats["changed"] == 4
    with pytest.raises(ValueError):
        check_result(ref, before, after.iloc[:1], "synpop")
    with pytest.raises(AssertionError):
        check_result(ref, after, before, "synpop")
    with pytest.raises(ValueError):
        refine(mapping.assign(cell="x"), pool, ref, "synpop", 42, tmp_path)


def test_detect_forged_profiles_even_if_city_totals_match():
    from tools.variant_e_pilot import WORK8
    from tools.variant_f_pilot import check_result
    frame = pd.DataFrame(households([1, 1]).astype(int), columns=FEATURES)
    frame["households"] = 1
    frame[WORK8] = 0
    frame[WORK8[0]] = [0, 1]
    ref = frame.assign(quota=1, parent="p")
    with pytest.raises(AssertionError):
        check_result(ref, frame, frame.assign(**{WORK8[0]: [1, 0]}), "synpop")


def test_cached_result_bound_to_exact_seed_and_checked_values(tmp_path):
    import json
    from tools.variant_e_pilot import fingerprint, WORK8
    from tools.variant_f_pilot import cached_result
    data = pd.DataFrame(households([1, 2]).astype(int), columns=FEATURES)
    data["households"] = 1
    data[WORK8] = 0
    ref = data.assign(quota=1, parent="p")
    path = tmp_path / "synpop"
    path.mkdir()
    data.to_parquet(path / "after.parquet")
    mapping = pd.DataFrame({"donor_id": [7, 9], "cell": [0, 1], "before_cell": [0, 1]})
    mapping.to_parquet(path / "assignment.parquet")
    meta = {"source": "synpop", "seed": 1234, "per_cell": True, "output": fingerprint(data),
            "controls": fingerprint(ref), "baseline": fingerprint(data), "assignment": fingerprint(mapping)}
    (path / "run.json").write_text(json.dumps(meta))
    pd.testing.assert_frame_equal(data, cached_result(tmp_path, "synpop", 1234, ref, data))
    with pytest.raises(ValueError):
        cached_result(tmp_path, "synpop", 1235, ref, data)
    mapping.assign(cell=[1, 0]).to_parquet(path / "assignment.parquet")
    with pytest.raises(ValueError, match="assignment"):
        cached_result(tmp_path, "synpop", 1234, ref, data)
    mapping.to_parquet(path / "assignment.parquet")
    data.iloc[::-1].to_parquet(path / "after.parquet")
    with pytest.raises(ValueError):
        cached_result(tmp_path, "synpop", 1234, ref, data)


def test_cell_protection_cannot_spend_another_cells_population_gain():
    from tools.variant_e_pilot import WORK8
    from tools.variant_f_pilot import check_result
    before = pd.DataFrame(households([1, 3, 2, 1]).astype(int), columns=FEATURES)
    after = pd.DataFrame(households([3, 1, 1, 2]).astype(int), columns=FEATURES)
    for frame in (before, after):
        frame["households"] = 1
        frame[WORK8] = 0
    goal = before.iloc[[1, 0, 2, 3]].reset_index(drop=True).assign(quota=1, parent="p")
    check_result(goal, before, after, "synpop", per_cell=False)
    with pytest.raises(AssertionError, match="population"):
        check_result(goal, before, after, "synpop")


def test_protected_exchange_never_sacrifices_a_locally_exact_cell():
    from tools.variant_f import exchange
    x = households([1, 3, 2, 1])
    target = x[[1, 0, 3, 2]].copy()
    target[:, 0] = [3, 1, 2, 1]
    take, _ = exchange(x, np.arange(4), np.zeros(4, int), target,
                       np.array([[0], [0], [1], [1]]), None, 1234, per_cell=True)
    np.testing.assert_array_equal(take, [1, 0, 2, 3])


def test_targeted_pairs_find_a_complement_among_unrelated_sizes():
    from tools.variant_f import complementary
    cell = np.array([0]*6 + [1]*6)
    size = np.array([1, 3, 5, 6, 6, 5, 2, 2, 6, 5, 6, 5])
    jobs = np.array([1, 0, 5, 4, 3, 2, 0, 1, 9, 8, 7, 6])
    residual = np.zeros((2, len(FEATURES)))
    residual[0, 1:4] = [1, -2, 1]
    residual[1] = -residual[0]
    a, b = complementary(cell, np.array([0, 0]), jobs, size, residual, np.random.default_rng(42))
    assert len(a) == 1
    assert {tuple(sorted(a[0])), tuple(sorted(b[0]))} == {(0, 1), (6, 7)}
    np.testing.assert_array_equal(jobs[a], jobs[b])
    a, b = complementary(cell, np.array([0, 1]), jobs, size, residual, np.random.default_rng(42))
    assert not len(a)


def test_archive_rejects_lost_comparator_row(tmp_path, monkeypatch):
    from tools import variant_e_pilot
    from tools.variant_f_pilot import verify_previous

    monkeypatch.setattr(variant_e_pilot, "ARCHIVE", tmp_path)
    (tmp_path / "protected").mkdir()
    metrics = pd.DataFrame({"arm": ["A", "B", "D"], "abs_error": [4, 3, 2]})
    metrics.to_csv(tmp_path / "metrics.csv", index=False)
    metrics.to_csv(tmp_path / "protected" / "metrics.csv", index=False)
    original = variant_e_pilot.old_metrics("metrics.csv")
    assert original.arm.tolist() == ["A", "B", "D", "B_protected", "D_protected"]
    verify_previous("metrics.csv", original)
    with pytest.raises(AssertionError):
        verify_previous("metrics.csv", original.iloc[1:])
