"""Tests for the census denoising module: registry, noise table, profile, features."""
from __future__ import annotations

import numpy as np
import pytest

from cleancensus.denoise import (
    AVERAGE_FIELDS,
    COUNT_FIELDS,
    TARGETS,
    YARDSTICK_BASES,
    Noise,
    build_features,
    local_profile,
    published_given_true,
)


def test_field_registry():
    assert len(COUNT_FIELDS) == 126 and len(TARGETS) == 21 and len(AVERAGE_FIELDS) == 6
    assert len({f.base for f in COUNT_FIELDS}) == 126
    assert set(TARGETS) <= set(COUNT_FIELDS)


def test_yardsticks_are_never_inputs():
    used = {f.base for f in COUNT_FIELDS} | set(AVERAGE_FIELDS)
    assert not used & set(YARDSTICK_BASES)
    assert not any(b.startswith(("AnteilUnter18", "AnteilUeber65")) for b in used)


def test_small_true_values_become_zero_or_three():
    t = published_given_true(Noise())
    assert t[0, 0] == 1.0
    assert t[[0, 3], 1] == pytest.approx([2 / 3, 1 / 3])
    assert t[[0, 3], 2] == pytest.approx([1 / 3, 2 / 3])
    assert t[1].sum() == 0 and t[2].sum() == 0
    assert t[3, 3] == pytest.approx(0.6410, abs=1e-4)
    assert t[8, 8] == pytest.approx(0.2819, abs=1e-4)


def test_noise_variance_is_two():
    assert Noise().variance == pytest.approx(2.0, abs=0.01)


@pytest.fixture
def world():
    """3 km squares (two adjacent, one far away) with 4 cells each and 2 fields."""
    own = np.array([
        [4, 10], [0, 6], [7, 3], [5, 12],
        [3, 0], [9, 8], [0, 0], [6, 5],
        [11, 4], [3, 3], [0, 7], [8, 9],
    ], dtype=float)
    pop = np.array([30, 12, 18, 40, 9, 33, 4, 21, 35, 10, 16, 28], dtype=float)
    parent = np.repeat([0, 1, 2], 4)
    counts = np.array([own[parent == s].sum(axis=0) for s in range(3)])
    parent_pop = np.array([pop[parent == s].sum() for s in range(3)])
    return {
        "own": own, "pop": pop, "parent": parent,
        "parent_counts": counts, "parent_pop": parent_pop,
        "parent_km": np.array([[4350, 3240], [4351, 3241], [4400, 3300]]),
        "national": np.array([0.2, 0.25]),
    }


def _random_world(rng, n_cells=400):
    """Squares on an 8 x 6 km block with holes, in random row order."""
    km = np.array([(e, n) for e in range(8) for n in range(6)]) + [4350, 3240]
    km = rng.permutation(km)[:33]
    return {
        "own": rng.integers(0, 40, (n_cells, 3)).astype(float),
        "pop": rng.integers(3, 90, n_cells).astype(float),
        "parent": rng.integers(0, len(km), n_cells),
        "parent_counts": rng.integers(0, 200, (len(km), 3)).astype(float),
        "parent_pop": rng.integers(3, 900, len(km)).astype(float),
        "parent_km": km,
        "national": np.array([0.1, 0.3, 0.02]),
    }


def test_profile_never_sees_the_cells_own_value(world):
    before = local_profile(**world)
    changed = {**world, "own": world["own"].copy(), "parent_counts": world["parent_counts"].copy()}
    changed["own"][0, 0] += 5
    changed["parent_counts"][world["parent"][0], 0] += 5
    after = local_profile(**changed)
    np.testing.assert_allclose(after[0], before[0], rtol=1e-12)


def test_single_cell_square_uses_its_surroundings(world):
    # the only populated cell of its square: rest of the square is empty
    p = local_profile(**{**world, "own": world["parent_counts"][:1].copy(), "pop": world["parent_pop"][:1].copy(), "parent": np.array([0])})
    assert np.isfinite(p).all() and (p > 0).all()


def test_profile_matches_the_written_out_formula():
    w = _random_world(np.random.default_rng(0))
    expected = np.empty_like(w["own"])
    for i, s in enumerate(w["parent"]):
        near = (np.abs(w["parent_km"] - w["parent_km"][s]) <= 1).all(axis=1)
        around = np.maximum(w["parent_counts"][near].sum(axis=0) - w["own"][i], 0)
        around_pop = max(w["parent_pop"][near].sum() - w["pop"][i], 0)
        area = (around + 300 * w["national"]) / (around_pop + 300)
        rest = np.maximum(w["parent_counts"][s] - w["own"][i], 0)
        rest_pop = max(w["parent_pop"][s] - w["pop"][i], 0)
        expected[i] = (rest + 60 * area) / (rest_pop + 60)
    np.testing.assert_allclose(local_profile(**w), expected, rtol=1e-12)


def test_profile_in_blocks_equals_the_whole():
    w = _random_world(np.random.default_rng(1))
    blocks = [
        local_profile(**{**w, **{k: w[k][a:a + 70] for k in ("own", "pop", "parent")}})
        for a in range(0, len(w["own"]), 70)
    ]
    np.testing.assert_array_equal(np.vstack(blocks), local_profile(**w))


def test_profile_treats_missing_counts_as_zero_and_keeps_its_inputs(world):
    gaps = {**world, "own": np.where(world["own"] == 0, np.nan, world["own"])}
    kept = {k: v.copy() for k, v in gaps.items()}
    np.testing.assert_array_equal(local_profile(**gaps), local_profile(**world))
    for k, v in kept.items():
        np.testing.assert_array_equal(gaps[k], v)


def test_profile_rejects_cells_without_a_square(world):
    world["parent"][3] = -1
    with pytest.raises(ValueError, match="square"):
        local_profile(**world)


def test_features_are_standardised(world):
    f = build_features(own=np.array([[14.0]]), averages=np.array([[np.nan]]), parent_averages=np.array([[5.0]]),
                       pop=np.array([40.0]), profile=np.array([[0.25]]), parent_pop_of_cell=np.array([900.0]), noise=Noise())
    assert f.expected[0, 0] == pytest.approx(10.0)
    assert f.z[0, 0] == pytest.approx(4 / np.sqrt(Noise().variance + 10))
    assert np.isfinite(f.z).all()


def test_feature_columns_in_order():
    f = build_features(
        own=np.array([[14.0, np.nan]] * 4),
        averages=np.array([[7.0], [np.nan], [7.0], [500.0]]),
        parent_averages=np.array([[5.0], [5.0], [np.nan], [5.0]]),
        pop=np.full(4, 40.0), profile=np.tile([0.25, 0.1], (4, 1)),
        parent_pop_of_cell=np.array([900.0, 900.0, 900.0, np.nan]), noise=Noise(), targets=(1,),
    )
    assert f.z.dtype == np.float32 and f.z.shape == (4, len(f.names)) == (4, 8)
    np.testing.assert_allclose(f.z[:, 1], -4 / np.sqrt(Noise().variance + 4), rtol=1e-6)
    np.testing.assert_array_equal(f.z[:, 2], [2, 0, 0, 60])  # difference, clipped
    np.testing.assert_array_equal(f.z[:, 3], [0, 1, 1, 0])  # missing flag
    np.testing.assert_allclose(f.z[:, 4], np.log(40), rtol=1e-6)
    np.testing.assert_allclose(f.z[:, 5], [np.log(901)] * 3 + [0], rtol=1e-6)
    np.testing.assert_allclose(f.z[:, 6], 3.0, rtol=1e-6)  # 30 * share of the target
    np.testing.assert_array_equal(f.z[:, 7], 1)
    np.testing.assert_array_equal(f.target_columns, [1])


def test_full_registry_gives_readable_unique_names():
    rng = np.random.default_rng(2)
    n, k = 5, len(COUNT_FIELDS)
    f = build_features(
        own=rng.integers(0, 30, (n, k)).astype(float), averages=rng.random((n, 6)),
        parent_averages=rng.random((n, 6)), pop=np.full(n, 50.0),
        profile=rng.random((n, k)), parent_pop_of_cell=np.full(n, 700.0), noise=Noise(),
    )
    assert f.names[:k] == tuple(c.base for c in COUNT_FIELDS)
    assert f.names[k:k + 6] == AVERAGE_FIELDS
    assert [f.names[c] for c in f.target_columns] == [t.base for t in TARGETS]
    assert len(set(f.names)) == len(f.names) == f.z.shape[1] == k + 6 + 6 + 2 + 21 + 1
    assert not any(y in name for name in f.names for y in YARDSTICK_BASES)
