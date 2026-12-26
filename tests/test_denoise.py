"""Tests for the census denoising module: registry, noise, profile, features, models."""
from __future__ import annotations

import json
import logging
from dataclasses import replace

import numpy as np
import pandas as pd
import pytest

from cleancensus import denoise
from cleancensus.denoise import (
    AVERAGE_FIELDS,
    COUNT_FIELDS,
    FIVE_CLASS,
    HOUSEHOLDS,
    POPULATION,
    SIZE_CLASS_EDGES,
    SIZES,
    TARGETS,
    TEN_YEAR,
    YARDSTICK_BASES,
    LinearModel,
    Noise,
    SharedNoiseError,
    applied_variance,
    build_features,
    column,
    combine,
    denoise_cells,
    fit,
    hidden_value_error,
    local_profile,
    mix_small_cells,
    predict,
    published_given_true,
    same_group,
    shared_groups,
    size_class,
)
from tests._synthetic_census import (
    FIVE_CLASS_COLUMNS,
    SIZE_COLUMNS,
    TEN_YEAR_COLUMNS,
    U10,
    U18,
    make_census,
    publish,
    rmse,
)

POPULATION_COLUMN = column(POPULATION, "100m")
HOUSEHOLD_COLUMN = column(HOUSEHOLDS.base, "100m")
TARGET_COLUMNS = [column(t.base, "100m") for t in TARGETS]


@pytest.fixture
def caplog(caplog, monkeypatch):
    """caplog on the module logger itself: after setup_logging in any earlier test the
    ``cleancensus`` logger no longer passes records on to the root logger."""
    logger = logging.getLogger("cleancensus.denoise")
    monkeypatch.setattr(logger, "propagate", False)  # else a record could arrive twice
    logger.addHandler(caplog.handler)
    yield caplog
    logger.removeHandler(caplog.handler)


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
    assert t[:, :3].sum(axis=0) == pytest.approx([1, 1, 1])
    assert t[1].sum() == 0 and t[2].sum() == 0


def test_true_three_and_four_can_become_zero():
    t = published_given_true(Noise())
    assert t[[0, 3, 4], 3] == pytest.approx([0.147, 0.511, 0.255], abs=1e-3)
    assert t[[0, 3, 4], 4] == pytest.approx([0.0455, 0.3215, 0.303], abs=1e-3)
    assert (t[0, 5:] == 0).all()  # farther from 0 than the largest shift
    assert t[8, 8] == pytest.approx(0.2819, abs=1e-4)


# sd, max_shift and how closely the clipped normal of the large counts keeps the variance
@pytest.mark.parametrize("sd, max_shift, closely", [
    (1.385, 4, 0.01), (0.6, 4, 0.01), (1.0, 3, 0.01), (1.385, 6, 0.01), (2.0, 7, 0.01),
    (1.7, 3, None), (2.5, 4, None), (2.81, 4, None),  # narrow limits, up to just solvable
])
def test_noise_from_three_on_has_mean_zero_and_the_variance_of_the_model(sd, max_shift, closely):
    noise = Noise(sd=sd, max_shift=max_shift, gauss_from=40)  # a row for every published value
    t = published_given_true(noise)
    np.testing.assert_allclose(t.sum(axis=0), 1, rtol=1e-12)
    assert (t >= 0).all() and (t[1:3] == 0).all()
    for true in range(3, noise.grid_max + 1):
        shift, p = np.arange(40) - true, t[:, true]
        assert np.abs(shift[p > 0]).max() == max_shift
        assert p @ shift == pytest.approx(0, abs=1e-9)
        if true < 3 + max_shift:
            assert p @ shift**2 == pytest.approx(noise.variance, abs=1e-9)
            # as spread out as the conditions allow: ln p is a parabola over all possible shifts
            possible = (np.abs(shift) <= max_shift) & ((shift == -true) | (shift >= 3 - true))
            assert (p[possible] > 0).all() and (p[~possible] == 0).all()
            fitted = np.polyval(np.polyfit(shift[possible], np.log(p[possible]), 2), shift[possible])
            np.testing.assert_allclose(fitted, np.log(p[possible]), atol=1e-6)
        elif closely:
            assert p @ shift**2 == pytest.approx(noise.variance, rel=closely)


def test_small_and_large_counts_have_the_same_kind_of_noise():
    # At the first count without an excluded value both descriptions give the same column.
    values, p = denoise._small_count_noise(7, Noise())
    assert values.tolist() == list(range(3, 12))
    np.testing.assert_allclose(p, denoise._shift_probabilities(Noise()), atol=0.002)


@pytest.mark.parametrize("sd, max_shift", [(1.385, 0), (1.385, 1), (0.1, 2), (1.71, 3), (2.82, 4)])
def test_noise_that_cannot_average_to_zero_is_an_error(sd, max_shift):
    with pytest.raises(ValueError, match=rf"sd {sd} .*max_shift {max_shift}\b"):
        published_given_true(Noise(sd=sd, max_shift=max_shift))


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


UNITS = ("persons", "persons", "persons", "households", "households", "buildings")


def _publish(rng, truth):
    """Published values of true counts under the noise model."""
    return publish(truth, rng.random(truth.shape)).astype(float)


def _synthetic_cells(seed=0, n=6000):
    """Cells whose 6 fields depend on two hidden quantities, published with independent noise."""
    rng = np.random.default_rng(seed)
    pop = np.rint(np.exp(rng.uniform(np.log(3), np.log(400), n)))
    hidden = rng.normal(0, 0.35, (n, 2))
    loading = np.array([[1, 0], [0, 1], [-1, 0.5], [1, 1], [0.5, -1], [0, 1]], dtype=float)
    share = np.array([0.3, 0.25, 0.45, 0.3, 0.2, 0.15])
    truth = rng.poisson(pop[:, None] * share * np.exp(hidden @ loading.T))
    own = _publish(rng, truth)
    average = 5 * hidden[:, :1] + rng.normal(0, 1, (n, 1))
    average[rng.random(n) < 0.1] = np.nan
    features = build_features(
        own=own, averages=average, parent_averages=np.zeros((n, 1)), pop=pop,
        profile=np.tile(share, (n, 1)), parent_pop_of_cell=np.full(n, 900.0),
        noise=Noise(), targets=(0, 2, 3),
    )
    return {"features": features, "own": own, "truth": truth, "learn": rng.random(n) < 0.8}


def _fit(cells, units=UNITS, min_class_cells=300, calibrated_households=False, **changed):
    c = {**cells, **changed}
    return fit(c["features"], c["own"], c["learn"], units, Noise(), min_class_cells=min_class_cells,
               calibrated_households=calibrated_households)


@pytest.fixture(scope="module")
def cells():
    return _synthetic_cells()


@pytest.fixture(scope="module")
def fitted(cells):
    return _fit(cells), cells["features"]


def test_size_classes():
    pop = [np.nan, 0, 2, 3, 4, 5, 6, 7, 9, 10, 14, 19, 20, 29, 30, 44, 45, 70, 110, 199, 200, 9000]
    assert size_class(np.array(pop)).tolist() == [
        0, 0, 0, 0, 0, 1, 1, 2, 2, 3, 4, 4, 5, 5, 6, 6, 7, 8, 9, 9, 10, 10]


def test_own_value_has_no_weight(fitted):
    model, features = fitted
    for j, col in enumerate(features.target_columns):
        assert np.all(model.coefficients[:, j, col] == 0.0)


def test_prediction_ignores_the_own_value(fitted):
    model, features = fitted
    z = features.z.copy(); z[:, features.target_columns[0]] += 10
    a, _ = predict(model, features)
    b, _ = predict(model, replace(features, z=z))
    np.testing.assert_array_equal(a[:, 0], b[:, 0])


def test_shared_groups_compares_linked_units_and_keeps_persons_apart():
    rng = np.random.default_rng(0); n = 4000
    a = rng.integers(8, 30, n).astype(float); b = a + rng.integers(-5, 6, n); same = rng.random(n) < 0.2
    b[same] = a[same]; own = np.column_stack([a, np.maximum(b, 8)]); pop = np.full(n, 60.0)
    linked = ("households", "families", "buildings", "dwellings")
    for unit in linked:
        for other in linked:
            assert shared_groups(own, pop, (unit, other), (0,), Noise()) == {0: (1,)}
        assert shared_groups(own, pop, (unit, "persons"), (0, 1), Noise()) == {}
    assert shared_groups(own, pop, ("persons", "persons"), (0,), Noise()) == {0: (1,)}


def _chain(n=6000):
    """Four fields of which only neighbours share a group: 0 with 1, 1 with 2, 2 with 3."""
    own = np.random.default_rng(1).integers(8, 60, (n, 4)).astype(float)
    for i in range(3):
        rows = slice(i * n // 5, (i + 1) * n // 5)
        own[rows, i + 1] = own[rows, i]
    return own, np.full(n, 60.0)


def test_shared_groups_goes_one_step_beyond_the_direct_fields():
    own, pop = _chain()
    units = ("households", "buildings", "dwellings", "families")
    # field 2 carries the noise of the excluded field 1; field 3 would need a second step
    assert shared_groups(own, pop, units, (0,), Noise()) == {0: (1, 2)}
    assert shared_groups(own, pop, units, (0, 1, 2, 3), Noise()) == {
        0: (1, 2), 1: (0, 2, 3), 2: (0, 1, 3), 3: (1, 2)}
    # the step stays among the linked units, and without a direct field there is none
    assert shared_groups(own, pop, ("households", "buildings", "persons", "families"), (0,), Noise()) == {0: (1,)}
    assert shared_groups(own, pop, ("households", "persons", "persons", "families"), (0,), Noise()) == {}


def test_shared_groups_takes_no_step_for_persons():
    own, pop = _chain()
    assert shared_groups(own, pop, ("persons",) * 4, (0, 1), Noise()) == {0: (1,), 1: (0, 2)}


def test_shared_groups_needs_300_cells_in_both_steps():
    own, pop = _chain()
    own = own[:, :3]
    units = ("households", "buildings", "dwellings")
    first, second = own.copy(), own.copy()
    # cells 0..1199 share fields 0 and 1, cells 1200..2399 fields 1 and 2
    first[300:, 0] = 7
    second[:1200, 2] = 7; second[1500:, 2] = 7
    assert shared_groups(first, pop, units, (0,), Noise()) == {0: (1, 2)}
    assert shared_groups(second, pop, units, (0,), Noise()) == {0: (1, 2)}
    first[0, 0] = 7; second[1200, 2] = 7  # 299 cells are left
    assert shared_groups(first, pop, units, (0,), Noise()) == {}
    assert shared_groups(second, pop, units, (0,), Noise()) == {0: (1,)}


def _pairs(*groups):
    """Two columns of values from groups of (value, value, number of cells)."""
    x, y, cells = np.array(groups).T
    return np.repeat(x, cells).astype(float), np.repeat(y, cells).astype(float)


def test_same_group_follows_the_written_out_formula():
    x, y = _pairs((8, 8, 40), (20, 20, 300), (8, 9, 20), (9, 8, 10), (20, 21, 100), (21, 20, 35),
                  (8, 10, 28), (22, 20, 100), (20, 25, 400))
    # from the mean 8.5 on: the pairs (8, 8) are left out and the pairs (8, 9) count half
    n0, n1, n2, total = 300, (135 + 30 / 2) / 2, 128 / 2, 1033 - 40 - 30 / 2
    c = (n1 / n2) ** (1 / 3)
    assert 1 < c < 1.133
    result = same_group(x, y, Noise())
    assert result.share == pytest.approx((n0 - c * n1) / total)
    assert result.error == pytest.approx(np.sqrt(n0 + c**2 * n1 / 2) / total)
    assert result.found and same_group(y, x, Noise()) == result
    assert not same_group(x, y, Noise(), min_share=result.share + 1e-9).found
    assert not same_group(x, y, Noise(), min_errors=result.share / result.error + 1e-9).found
    # smaller and unpublished values do not count, and neither edge is fixed at 8
    small = np.array([7.0, 7.0, 0.0]), np.array([7.0, 9.0, 30.0])
    assert same_group(np.r_[x, small[0]], np.r_[y, small[1]], Noise()) == result
    assert same_group(x + 3, y + 3, Noise(), min_value=11) == result


def test_chance_level_is_bounded_by_the_noise_model():
    # n1 = 100; the equal pairs by chance are at least n1 and at most K0 / K1 times n1
    def by_chance(pairs_two_apart, noise=Noise()):
        x, y = _pairs((20, 20, 400), (20, 21, 200), (20, 22, pairs_two_apart), (20, 30, 300))
        return (400 - same_group(x, y, noise).share * len(x)) / 100

    assert by_chance(400) == pytest.approx(1)
    rng = np.random.default_rng(0)
    for noise in (Noise(), Noise(sd=0.9), Noise(sd=3, max_shift=2)):
        shift = np.clip(np.rint(rng.normal(0, noise.sd, (2_000_000, 2))), -noise.max_shift, noise.max_shift)
        d = np.abs(shift[:, 0] - shift[:, 1])
        highest = np.mean(d == 0) / (np.mean(d == 1) / 2)
        for pairs_two_apart in (0, 10):
            assert by_chance(pairs_two_apart, noise) == pytest.approx(highest, rel=0.01)
    assert by_chance(0) == pytest.approx(1.133, abs=0.001)


def test_same_group_without_neighbouring_values():
    x, y = _pairs((8, 8, 100), (20, 20, 300))
    for noise in (Noise(), Noise(max_shift=0)):  # without any shift no difference of 1 is due to noise
        assert same_group(x, y, noise) == (1.0, pytest.approx(300**-0.5), True)
    # nothing can be said about equal values at the lower edge alone, or about too few cells
    assert same_group(*_pairs((8, 8, 400)), Noise()) is None
    assert same_group(x[:299], y[:299], Noise()) is None and same_group(x[:0], y[:0], Noise()) is None


def test_steeply_falling_independent_counts_are_not_the_same_group():
    # Independent counts that fall by a third per step pile up at equal small values.
    # True counts below 4 are never published as 8 or more.
    rng = np.random.default_rng(3)
    own = _publish(rng, 3 + rng.geometric(0.37, (150_000, 2)))
    result = same_group(own[:, 0], own[:, 1], Noise())
    assert abs(result.share) < 0.03 and not result.found
    assert shared_groups(own, np.full(len(own), 60.0), ("households", "buildings"), (0, 1), Noise()) == {}


def test_share_of_identical_groups_is_recovered():
    rng = np.random.default_rng(4); n = 40_000
    own = _publish(rng, rng.poisson(30, (n, 2)))
    same = rng.random(n) < 0.2
    own[same, 1] = own[same, 0]
    assert same_group(own[:, 0], own[:, 1], Noise()).share == pytest.approx(0.2, abs=0.015)


def test_a_share_needs_three_standard_errors():
    x, y = _pairs((20, 20, 40), (20, 21, 40), (20, 22, 40), (20, 30, 180))
    few, many = same_group(x, y, Noise()), same_group(np.tile(x, 10), np.tile(y, 10), Noise())
    assert few.share == many.share == pytest.approx(20 / 300)
    assert not few.found and many.found


def test_shared_groups_looks_only_at_large_cells():
    own, pop = _chain()
    units = ("persons",) * 4
    assert shared_groups(own, np.full(len(own), 30.0), units, (0,), Noise()) == {0: (1,)}
    assert shared_groups(own, np.full(len(own), 29.0), units, (0,), Noise()) == {}


def test_negative_error_variance_is_an_alarm():
    own = np.full((200, 1), 20.0); exp = np.full((200, 1), 20.0); pop = np.full(200, 60.0)
    with pytest.raises(SharedNoiseError, match="Unter10"):
        hidden_value_error(own.copy(), exp, own, exp, pop, Noise(), fields=("Unter10_Alter_in_10er-Jahresgruppen",))


def test_very_large_cell_gets_a_finite_prediction(fitted):
    model, f = fitted
    big = replace(f, pop=np.full_like(f.pop, 500.0))
    value, variance = predict(model, big)
    assert size_class(np.array([500.0]))[0] == 10
    assert np.isfinite(value).all() and (value >= 0).all() and (variance > 0).all()


def test_model_round_trip(fitted, tmp_path):
    model, f = fitted
    model.save(tmp_path / "m.npz")
    np.testing.assert_array_equal(predict(LinearModel.load(tmp_path / "m.npz"), f)[0], predict(model, f)[0])


def test_round_trip_keeps_names_and_exclusions(fitted, tmp_path):
    excluded = {"count_0": ("count_1", "count_2"), "count_3": ("count_4",)}
    for model in (fitted[0], replace(fitted[0], excluded=excluded)):
        model.save(tmp_path / "model")  # the path is used as given, without a suffix added
        loaded = LinearModel.load(tmp_path / "model")
        assert (loaded.names, loaded.targets, loaded.excluded) == (model.names, model.targets, model.excluded)
        np.testing.assert_array_equal(loaded.coefficients, model.coefficients)
        np.testing.assert_array_equal(loaded.error_ratio, model.error_ratio)


def test_coefficients_and_error_ratio_match_the_written_out_formula(cells, fitted):
    model, f = fitted
    assert model.coefficients.shape == (11, 3, len(f.names)) and model.error_ratio.shape == (11, 3)
    assert model.targets == ("count_0", "count_2", "count_3") and model.excluded == {}
    z, nv = f.z.astype(float), Noise().variance
    for b in (0, 4, 10):
        rows = np.flatnonzero(cells["learn"] & (size_class(f.pop) == b))
        penalty = 20 + 0.002 * len(rows)
        for j, c in enumerate(f.target_columns):
            others = np.delete(np.arange(z.shape[1]), c)
            # ridge regression as least squares with one extra row per input
            a = np.vstack([z[np.ix_(rows, others)], np.sqrt(penalty) * np.eye(len(others))])
            beta = np.linalg.lstsq(a, np.r_[z[rows, c], np.zeros(len(others))], rcond=None)[0]
            np.testing.assert_allclose(model.coefficients[b, j, others], beta, atol=1e-9)
            e = f.expected[rows, c]
            value = np.maximum(e + f.scale[rows, c] * (z[np.ix_(rows, others)] @ beta), 0)
            squared = (value - cells["own"][rows, c]) ** 2
            ratio = (squared - nv * (1 - np.exp(-e))).sum() / e.sum()
            assert model.error_ratio[b, j] == pytest.approx(max(ratio, 0.02), rel=1e-6)
            got, variance = predict(model, f)
            np.testing.assert_allclose(got[rows, j], value, rtol=1e-8, atol=1e-8)
            np.testing.assert_allclose(variance[rows, j], model.error_ratio[b, j] * e)


def test_a_published_3_is_learned_as_the_households_behind_it(cells, fitted):
    plain, f = fitted
    names = f.names[:2] + (HOUSEHOLDS.base,) + f.names[3:]  # the second target, count_2, as household total
    model = _fit(cells, features=replace(f, names=names), calibrated_households=True)
    assert model.calibrated_households and not plain.calibrated_households
    z, own = f.z.astype(float), cells["own"][:, 2]
    assert ((own == 3) & cells["learn"]).sum() > 300
    y = (np.where(own == 3, 2.72, own) - f.expected[:, 2]) / f.scale[:, 2]
    others = np.delete(np.arange(z.shape[1]), 2)
    for b in (0, 4, 10):
        rows = np.flatnonzero(cells["learn"] & (size_class(f.pop) == b))
        a = np.vstack([z[np.ix_(rows, others)], np.sqrt(20 + 0.002 * len(rows)) * np.eye(len(others))])
        beta = np.linalg.lstsq(a, np.r_[y[rows], np.zeros(len(others))], rcond=None)[0]
        np.testing.assert_allclose(model.coefficients[b, 1, others], beta, atol=1e-6)  # z is float32
    np.testing.assert_array_equal(model.coefficients[:, [0, 2]], plain.coefficients[:, [0, 2]])


def test_only_learning_cells_enter_the_model(cells, fitted):
    f, own = cells["features"], cells["own"].copy()
    z, expected = f.z.copy(), f.expected.copy()
    z[~cells["learn"]] = 7; expected[~cells["learn"]] = 7; own[~cells["learn"]] = 7
    other = _fit(cells, features=replace(f, z=z, expected=expected), own=own)
    np.testing.assert_array_equal(other.coefficients, fitted[0].coefficients)
    np.testing.assert_array_equal(other.error_ratio, fitted[0].error_ratio)


def test_unpublished_counts_are_zero_when_learning(cells, fitted):
    gaps = np.where(cells["own"] == 0, np.nan, cells["own"])
    np.testing.assert_array_equal(_fit(cells, own=gaps).error_ratio, fitted[0].error_ratio)


def test_blocks_do_not_change_the_result(cells, fitted, monkeypatch):
    monkeypatch.setattr(denoise, "_BLOCK", 97)
    model = _fit(cells)
    np.testing.assert_allclose(model.coefficients, fitted[0].coefficients, atol=1e-10)
    np.testing.assert_allclose(model.error_ratio, fitted[0].error_ratio, rtol=1e-9)
    for a, b in zip(predict(model, cells["features"]), predict(*fitted)):
        np.testing.assert_allclose(a, b, rtol=1e-9, atol=1e-9)


def test_error_against_hidden_values_is_the_error_against_the_truth():
    cells = _synthetic_cells(seed=5, n=20000)
    f = cells["features"]
    value, variance = predict(_fit(cells), f)
    new, c = ~cells["learn"], f.target_columns
    own, truth = cells["own"][:, c], cells["truth"][:, c]
    for smallest in (0.1, 0.45, 50.0):   # the last one leaves the prediction almost no weight
        used = applied_variance(value, variance, smallest)
        table = hidden_value_error(value[new], used[new], own[new], f.expected[new][:, c], f.pop[new],
                                   Noise(), fields=("a", "b", "c"))
        estimate = combine(value, used, own, Noise())
        for j in range(3):
            q = new & (f.pop >= 30) & (f.expected[:, c[j]] >= 8)
            assert table["n"][j] == q.sum() > 1000
            error = np.mean((value[q, j] - truth[q, j]) ** 2)
            profile_error = np.mean((f.expected[q, c[j]] - truth[q, j]) ** 2)
            assert table["error_variance"][j] == pytest.approx(error, rel=0.05, abs=0.5)
            assert error < 0.7 * profile_error
            left = np.mean((estimate[q, j] - truth[q, j]) ** 2)
            assert table["remaining_variance"][j] == pytest.approx(left, rel=0.08), (smallest, j)
            assert smallest < 50 or left > 0.95 * Noise().variance


def _with_copy(cells):
    """The same cells with a further field that always counts the group of field 0."""
    f, own = cells["features"], cells["own"]
    own = np.column_stack([own, own[:, 0]])
    n = len(own)
    share = np.r_[f.expected[0] / f.pop[0], f.expected[0, 0] / f.pop[0]]
    features = build_features(
        own=own, averages=np.zeros((n, 1)), parent_averages=np.zeros((n, 1)), pop=f.pop,
        profile=np.tile(share, (n, 1)), parent_pop_of_cell=np.full(n, 900.0), noise=Noise(), targets=(0, 2, 3),
    )
    return {**cells, "features": features, "own": own}


def test_field_that_counts_the_same_group_is_excluded(cells):
    twin = _with_copy(cells)
    model = _fit(twin, units=UNITS + ("persons",))
    assert model.excluded == {"count_0": ("count_6",)}
    assert (model.coefficients[:, 0, 6] == 0).all() and (model.coefficients[6:, 1, 6] != 0).all()


def test_alarm_when_a_shared_field_is_an_input(cells):
    twin = _with_copy(cells)
    f, new = twin["features"], ~twin["learn"]
    value, variance = predict(_fit(twin, units=UNITS + ("dwellings",)), f)
    with pytest.raises(SharedNoiseError, match="first"):
        hidden_value_error(value[new][:, :1], variance[new][:, :1], twin["own"][new][:, :1],
                           f.expected[new][:, :1], f.pop[new], Noise(), fields=("first",))


def test_building_field_with_the_noise_of_the_household_total_does_not_leak(cells, monkeypatch):
    # In half of the cells every building holds one household: there the buildings (field 5)
    # are the same group as the households (field 3) and carry the same published value.
    f, n = cells["features"], len(cells["own"])
    same = np.random.default_rng(7).random(n) < 0.5

    def published(shift):
        """The cells with ``shift`` more noise on the household total of the shared groups."""
        own = cells["own"].copy()
        own[same, 3] += shift
        own[same, 5] = own[same, 3]
        features = build_features(
            own=own, averages=np.zeros((n, 1)), parent_averages=np.zeros((n, 1)), pop=f.pop,
            profile=f.expected / f.pop[:, None], parent_pop_of_cell=np.full(n, 900.0), noise=Noise(),
            targets=(0, 2, 3))
        return {**cells, "own": own, "features": features}

    def noise_followed(model):
        """Part of the additional noise that the predicted household total repeats."""
        low, high = (predict(model, published(shift)["features"])[0][:, 2] for shift in (0, 2))
        return np.mean((high - low)[same & (f.pop >= 30)]) / 2

    with_rule = _fit(published(0))
    assert with_rule.excluded == {"count_3": ("count_5",)} and noise_followed(with_rule) == 0
    monkeypatch.setattr(denoise, "shared_groups", lambda *args, **kwargs: {})
    assert noise_followed(_fit(published(0))) > 0.2


def test_other_age_table_is_excluded_in_small_cells():
    rng = np.random.default_rng(3)
    n, k = 3300, len(COUNT_FIELDS)
    pop = np.repeat(np.array(SIZE_CLASS_EDGES, dtype=float), n // 11)
    profile = np.full((n, k), 0.2)
    own = rng.poisson(pop[:, None] * profile).astype(float)
    f = build_features(own=own, averages=rng.random((n, 6)), parent_averages=rng.random((n, 6)), pop=pop,
                       profile=profile, parent_pop_of_cell=np.full(n, 700.0), noise=Noise())
    model = fit(f, own, np.ones(n, dtype=bool), [c.unit for c in COUNT_FIELDS], Noise())
    where = {name: i for i, name in enumerate(f.names)}
    ten, five = ([where[c.base] for c in table] for table in (TEN_YEAR, FIVE_CLASS))
    assert model.targets == tuple(t.base for t in TARGETS) and model.excluded == {}
    used = model.coefficients != 0
    for j, target in enumerate(TARGETS):
        other = five if target in TEN_YEAR else ten if target in FIVE_CLASS else []
        assert not used[:6, j][:, other].any()  # classes that start below 30 inhabitants
        # every other input except the target itself has a weight
        assert used[6:, j].sum(axis=1).tolist() == [len(f.names) - 1 - (f.z == 0).all(axis=0).sum()] * 5
        assert used[:6, j].sum(axis=1).max() == len(f.names) - 1 - (f.z == 0).all(axis=0).sum() - len(other)
    assert used[:6, TARGETS.index(SIZES[0])][:, ten + five].all()


def test_size_class_without_learning_cells_uses_the_profile(cells, caplog):
    f = cells["features"]
    empty = np.isin(size_class(f.pop), (0, 6, 9, 10))
    with caplog.at_level(logging.WARNING, logger="cleancensus.denoise"):
        model = _fit(cells, learn=cells["learn"] & ~empty)
    assert "7 of 11 size classes" in caplog.text and "0 (0), 6 (0), 9 (0), 10 (0)" in caplog.text
    assert (model.coefficients[[0, 6, 9, 10]] == 0).all() and (model.coefficients[[1, 5, 7, 8]] != 0).any(axis=(1, 2)).all()
    assert np.isfinite(model.error_ratio).all() and (model.error_ratio > 0).all()
    # without coefficients the prediction is the profile, whose error exceeds that of a regression
    assert (model.error_ratio[[0, 6, 9, 10]] > model.error_ratio[[1, 7, 8, 8]]).all()
    value, variance = predict(model, f)
    np.testing.assert_array_equal(value[empty], f.expected[empty][:, f.target_columns])
    assert np.isfinite(variance).all()


def test_thinly_learned_size_class_is_treated_like_an_empty_one(cells, caplog):
    classes = size_class(cells["features"].pop)
    def keep(count):
        learn = cells["learn"].copy()
        learn[np.flatnonzero(learn & (classes == 10))[count:]] = False
        return learn
    with caplog.at_level(logging.WARNING, logger="cleancensus.denoise"):
        thin = _fit(cells, learn=keep(299))
    assert "10 of 11 size classes" in caplog.text and "10 (299)" in caplog.text
    empty = _fit(cells, learn=keep(0))
    assert (thin.coefficients[10] == 0).all()
    np.testing.assert_array_equal(thin.coefficients, empty.coefficients)
    np.testing.assert_array_equal(thin.error_ratio, empty.error_ratio)
    assert _fit(cells, learn=keep(300)).coefficients[10].any()
    assert _fit(cells, learn=keep(299), min_class_cells=299).coefficients[10].any()


def test_no_size_class_reaches_the_minimum(cells):
    model = _fit(cells, min_class_cells=5000)
    assert (model.coefficients == 0).all() and (model.error_ratio == 1).all()


def test_warning_when_few_cells_are_learned_from(cells, caplog, monkeypatch):
    with caplog.at_level(logging.WARNING, logger="cleancensus.denoise"):
        _fit(cells)
        assert [r.levelname for r in caplog.records] == ["WARNING"]
        assert f"{cells['learn'].sum():,} learning cells" in caplog.text
        caplog.clear()
        monkeypatch.setattr(denoise, "_FEW_LEARNING_CELLS", 1000)
        _fit(cells)
        assert not caplog.records


def test_model_keeps_what_it_was_learned_with(cells, tmp_path):
    f = cells["features"]
    model = fit(f, cells["own"], cells["learn"], UNITS, Noise(sd=1.5))
    model.save(tmp_path / "m.npz")
    for m in (model, LinearModel.load(tmp_path / "m.npz")):
        assert m.size_class_edges == SIZE_CLASS_EDGES and m.noise_variance == Noise(sd=1.5).variance


def test_predict_rejects_a_model_with_other_size_classes(fitted, tmp_path):
    model, f = fitted
    replace(model, size_class_edges=(3, 5, 7, 10, 14, 20, 30, 45, 70, 110, 250)).save(tmp_path / "m.npz")
    with pytest.raises(ValueError, match="size class"):
        predict(LinearModel.load(tmp_path / "m.npz"), f)


def test_no_learning_cells_at_all(cells):
    model = _fit(cells, learn=np.zeros(len(cells["own"]), dtype=bool))
    value, variance = predict(model, cells["features"])
    np.testing.assert_array_equal(value, cells["features"].expected[:, cells["features"].target_columns])
    np.testing.assert_array_equal(variance, value)


def test_predict_rejects_features_of_another_model(fitted):
    model, f = fitted
    names = f.names[:1] + ("something_else",) + f.names[2:]
    with pytest.raises(ValueError, match="something_else"):
        predict(model, replace(f, names=names))
    with pytest.raises(ValueError, match="target"):
        predict(model, replace(f, target_columns=np.array([0, 1, 3])))


def test_predict_rejects_values_that_are_not_finite(fitted):
    model, f = fitted
    z = f.z.copy(); z[3, 1] = np.nan
    with pytest.raises(ValueError, match="finite"):
        predict(model, replace(f, z=z))


def test_fit_rejects_inputs_that_do_not_fit_together(cells):
    n = len(cells["own"])
    for wrong in ({"own": cells["own"][:, :5]}, {"learn": np.arange(n)}, {"learn": cells["learn"][:-1]}, {"units": UNITS[:-1]}):
        with pytest.raises(ValueError, match="fit"):
            _fit(cells, **wrong)


def test_hidden_value_error_table():
    nv = Noise().variance
    n = 170
    own = np.full((n, 3), 20.0); own[0, 0] = np.nan
    expected = np.full((n, 3), 8.0); expected[:, 1] = 7.9; expected[100:, 2] = 7.9
    pop = np.full(n, 30.0); pop[-10:] = 29
    prediction = np.full((n, 3), 23.0); prediction[0, 0] = 3; prediction[-10:] = 999; prediction[:, 2] = 20
    v = 9 - nv
    variance = np.full((n, 3), v); variance[:, 2] = nv; variance[-10:] = 1e9
    t = hidden_value_error(prediction, variance, own, expected, pop, Noise(), fields=("a", "b", "c"))
    assert t.columns.tolist() == ["field", "n", "error_variance", "remaining_variance"]
    assert t["field"].tolist() == ["a", "b", "c"] and t["n"].tolist() == [160, 0, 100]
    assert t["error_variance"][0] == pytest.approx(v)
    assert t["remaining_variance"][0] == pytest.approx(v * nv / (v + nv))   # the least that is possible
    assert t.loc[1, ["error_variance", "remaining_variance"]].isna().all()
    # too few cells for an alarm: the negative estimate is shown and counts as 0 for the rest, where only half of the
    # noise of the published value is left
    assert t["error_variance"][2] == pytest.approx(-nv) and t["remaining_variance"][2] == pytest.approx(nv / 4)
    # a prediction that gets no weight leaves the whole noise, however exact it is
    t = hidden_value_error(prediction, np.full((n, 3), 1e9), own, expected, pop, Noise(), fields=("a", "b", "c"))
    np.testing.assert_allclose(t["remaining_variance"][[0, 2]], nv)
    for wrong in ({"own": own[:, :2]}, {"variance": variance[:, :2]}):
        with pytest.raises(ValueError, match="shape"):
            hidden_value_error(**{"prediction": prediction, "variance": variance, "own": own, **wrong},
                               expected=expected, pop=pop, noise=Noise(), fields=("a", "b", "c"))


@pytest.mark.parametrize("bad", [np.nan, np.inf])
def test_hidden_value_error_rejects_predictions_that_are_not_finite(bad):
    values = np.full((200, 2), 20.0)
    prediction = values + 3; prediction[7, 1] = bad
    with pytest.raises(ValueError, match="finite.*second") as error:
        hidden_value_error(prediction, values, values, values, np.full(200, 60.0), Noise(), fields=("first", "second"))
    assert not isinstance(error.value, SharedNoiseError)


def test_combine_weights_by_precision():
    out = combine(np.array([[12.0]]), np.array([[3.4]]), np.array([[14.0]]), Noise())
    assert out[0, 0] == pytest.approx(13.26, abs=0.01)


def test_combine_small_values_stay_possible():
    out = combine(np.array([[0.2, 1.0]]), np.array([[0.3, 0.5]]), np.array([[0.0, 3.0]]), Noise())
    assert 0 <= out[0, 0] < 1 and 1 < out[0, 1] < 3


def test_unpublished_value_can_stand_for_up_to_four():
    assert 3 < combine(np.array([[9.0]]), np.array([[4.0]]), np.array([[0.0]]), Noise())[0, 0] <= 4


def test_combine_matches_the_written_out_formula():
    noise, table = Noise(), published_given_true(Noise())
    prediction = np.array([[0.0, 2.5, 7.0], [30.0, 11.0, 4.0]])
    variance = np.array([[0.0, 1.0, 9.0], [2.0, 0.3, 0.1]])  # the floor applies to some
    published = np.array([[np.nan, 3.0, 8.0], [25.0, 9.0, 6.0]])
    expected = np.empty((2, 3))
    for at in np.ndindex(2, 3):
        p, y = prediction[at], np.nan_to_num(published[at])
        v = max(variance[at], 0.05 + 0.1 * p)
        if y >= 9:
            expected[at] = (p / v + y / noise.variance) / (1 / v + 1 / noise.variance)
        else:
            n = np.arange(25)
            weight = table[int(y)] * np.exp(-(n - p) ** 2 / (2 * v))
            expected[at] = (weight * n).sum() / weight.sum()
    out = combine(prediction, applied_variance(prediction, variance), published, noise)
    np.testing.assert_allclose(out, expected, rtol=1e-12)


def test_smallest_error_counts_where_the_measured_one_is_smaller():
    prediction, measured = np.array([[6.0, 30.0], [6.0, 0.0]]), np.array([[0.0, 0.0], [9.0, 0.0]])
    np.testing.assert_allclose(applied_variance(prediction, measured), [[0.65, 3.05], [9.0, 0.05]])
    # one value per column
    np.testing.assert_allclose(applied_variance(prediction, measured, np.array([0.1, 0.45])), [[0.65, 13.55], [9.0, 0.05]])


def test_household_total_is_combined_by_its_own_rule(census, monkeypatch):
    _, cells, parents, _ = census
    seen = []
    monkeypatch.setattr(denoise, "predict", lambda *a: seen.append(predict(*a)) or seen[-1])
    out = denoise_cells(cells, parents, Noise(), learn_share=0.5, seed=4).values[HOUSEHOLD_COLUMN]
    ((prediction, variance),), noise, true = seen, Noise(), np.arange(25)
    y, published = prediction[:, -1], cells[HOUSEHOLD_COLUMN].fillna(0).to_numpy()
    v = np.maximum(variance[:, -1], 0.05 + 0.45 * y)
    mean = (y / v + published / noise.variance) / (1 / v + 1 / noise.variance)
    weight = published_given_true(noise)[3] * np.exp(-(true - y[:, None]) ** 2 / (2 * v[:, None]))
    expected = np.where(published == 3, weight @ true / weight.sum(axis=1), np.where(published > 3, mean, 0))
    assert min((published == few).sum() for few in (0, 3, 4, 5)) > 20
    np.testing.assert_allclose(out, expected, rtol=1e-9)


def test_report_measures_the_household_total_with_the_weights_of_its_rule(census, monkeypatch):
    _, cells, parents, result = census

    def report(**changed):
        for name, value in changed.items():
            monkeypatch.setattr(denoise, name, value)
        table = denoise_cells(cells, parents, Noise(), learn_share=0.5, seed=4).report["hidden_values"]
        return {r["field"]: r for r in table}

    before, after = report(), report(_HOUSEHOLDS_ERROR=1000)   # the total practically keeps its published number
    assert list(before.values()) == result.report["hidden_values"]
    assert before[HOUSEHOLDS.base]["n"] > 150
    assert before[HOUSEHOLDS.base]["remaining_variance"] < 0.9 * Noise().variance
    assert after[HOUSEHOLDS.base]["remaining_variance"] == pytest.approx(Noise().variance, rel=0.01)
    assert after[HOUSEHOLDS.base]["error_variance"] == before[HOUSEHOLDS.base]["error_variance"]
    assert all(after[t.base] == before[t.base] for t in TARGETS[:-1])


def test_combine_is_finite_far_from_the_published_value():
    prediction = np.array([[5000.0, 5000.0, 0.0, 0.0]])
    out = combine(prediction, applied_variance(prediction, np.zeros((1, 4))), np.array([[0.0, 8.0, 8.0, 5000.0]]), Noise())
    assert np.isfinite(out).all()
    assert out[0, 0] == pytest.approx(4, abs=0.01) and out[0, 1] == pytest.approx(12, abs=0.2)


def test_combine_rejects_values_that_are_never_published():
    with pytest.raises(ValueError, match="published"):
        combine(np.array([[2.0]]), np.array([[1.0]]), np.array([[1.0]]), Noise())


def test_small_cells_are_mixed_half_and_half():
    estimate = np.array([[1.0, 3.0], [1.0, 3.0], [1.0, 3.0], [1.0, 3.0]])
    published = np.array([[3.0, np.nan], [3.0, 0.0], [np.nan, 0.0], [3.0, 3.0]])
    pop, households = np.array([5.0, 8.0, 5.0, 6.0]), np.array([3.0, np.nan, 3.0, 3.0])
    out = mix_small_cells(estimate, published, pop, households)
    np.testing.assert_allclose(out[0], [(1.25 + 5) / 2, 3.75 / 2])  # fewer than 6 inhabitants
    np.testing.assert_allclose(out[1], [(2 + 8) / 2, 6 / 2])  # no published households
    np.testing.assert_array_equal(out[2:], estimate[2:])  # no published class; not small
    np.testing.assert_allclose(
        mix_small_cells(estimate, published, pop, households, below=9, raw_weight=1.0)[3], [3, 3])


@pytest.fixture(scope="module")
def census():
    """A synthetic census and its denoised result; tests that change the tables copy them."""
    truth, cells, parents = make_census(2)
    return truth, cells, parents, denoise_cells(cells, parents, Noise(), learn_share=0.5, seed=4)


def test_same_group_gets_the_same_number():
    truth, cells, _ = make_census(1)   # cells where nobody is 10-17: "under 18" equals "under 10"
    q = truth["none_10_to_17"]
    assert q.sum() > 100
    assert (cells.loc[q, U18] == cells.loc[q, U10]).all()


def test_synthetic_census_covers_the_special_cases():
    truth, cells, parents = make_census(1)
    assert (cells[POPULATION_COLUMN] >= 3).all()
    assert (cells[POPULATION_COLUMN] < 6).sum() > 100 and cells[HOUSEHOLD_COLUMN].isna().sum() > 50
    counts = [column(f.base, "100m") for f in COUNT_FIELDS]
    big = truth[counts].to_numpy() >= 10
    shift = (cells[counts].to_numpy() - truth[counts].to_numpy())[big]
    assert abs(shift.mean()) < 0.05 and shift.var() == pytest.approx(Noise().variance, abs=0.05)
    # the km value is the noisy sum of the true counts, not the sum of the noisy cells
    total = truth[POPULATION_COLUMN].groupby(cells["GITTER_ID_1km"]).sum()
    published = parents.set_index("GITTER_ID_1km")[column(POPULATION, "1km")]
    assert (published - total).abs().max() <= 4


def test_denoising_moves_towards_the_truth(census):
    truth, cells, parents, result = census
    out = result.values
    for cols in (SIZE_COLUMNS, TEN_YEAR_COLUMNS):
        raw = rmse(cells[cols].fillna(0), truth[cols]); new = rmse(out[cols], truth[cols])
        assert new < 0.9 * raw


def test_small_household_totals_do_not_move_away_from_the_truth():
    """The averages of a small cell are hidden together with its households, so that the inputs know which cells
    show a number. The prediction then looks more accurate than it is, and a 3, which is too high on average, was
    raised further."""
    truth, cells, parents = make_census(5, cells_per_square=20, small=1.0)
    published, true = cells[HOUSEHOLD_COLUMN], truth[HOUSEHOLD_COLUMN]
    cells.loc[published.isna(), [column(b, "100m") for b in AVERAGE_FIELDS]] = np.nan
    out = denoise_cells(cells, parents, Noise(), learn_share=0.5, seed=4).values[HOUSEHOLD_COLUMN]
    for count in (3, 4, 5):
        q = published == count
        assert q.sum() > 500
        assert abs(out[q].mean() - true[q].mean()) <= abs(count - true[q].mean()), count
        assert rmse(out[q], true[q]) < 0.9 * rmse(published[q], true[q]), count


def test_result_has_the_rows_and_columns_of_the_cells():
    _, cells, parents = make_census(3)
    cells = cells.sample(frac=1, random_state=3)
    out = denoise_cells(cells, parents, Noise(), learn_share=0.5, seed=4).values
    assert out.columns.tolist() == ["GITTER_ID_100m"] + TARGET_COLUMNS
    pd.testing.assert_series_equal(out["GITTER_ID_100m"], cells["GITTER_ID_100m"])
    assert np.isfinite(out[TARGET_COLUMNS].to_numpy()).all() and (out[TARGET_COLUMNS] >= 0).all().all()


def test_no_households_where_none_are_published(census):
    _, cells, _, result = census
    none = cells[HOUSEHOLD_COLUMN].isna()
    assert (result.values.loc[none, SIZE_COLUMNS + [HOUSEHOLD_COLUMN]] == 0).all().all()
    assert (result.values.loc[~none, HOUSEHOLD_COLUMN] > 0).all()


def test_cell_without_square_keeps_its_raw_values():
    _, cells, parents = make_census(3)
    gone = cells["GITTER_ID_1km"].iloc[0]
    out = denoise_cells(cells, parents[parents["GITTER_ID_1km"] != gone], Noise(), learn_share=0.5, seed=4).values
    q = (cells["GITTER_ID_1km"] == gone).to_numpy()
    np.testing.assert_array_equal(out.loc[q, TEN_YEAR_COLUMNS], cells.loc[q, TEN_YEAR_COLUMNS].fillna(0))


@pytest.mark.parametrize("population", [np.nan, 0.0])
def test_cell_without_population_keeps_its_raw_values(census, population):
    _, cells, parents, before = census
    cells = cells.copy()
    q = cells.index[:40]
    cells.loc[q, POPULATION_COLUMN] = population
    result = denoise_cells(cells, parents, Noise(), learn_share=0.5, seed=4)
    np.testing.assert_array_equal(result.values.loc[q, TARGET_COLUMNS], cells.loc[q, TARGET_COLUMNS].fillna(0))
    assert result.report["cells"]["without_population"] == 40
    assert result.report["cells"]["predicted"] == len(cells) - 40
    assert result.report["cells"]["learned"] < before.report["cells"]["learned"]


def test_square_without_population_counts_as_empty():
    _, cells, parents = make_census(3)
    parents.loc[0, column(POPULATION, "1km")] = np.nan
    out = denoise_cells(cells, parents, Noise(), learn_share=0.5, seed=4).values
    assert np.isfinite(out[TARGET_COLUMNS].to_numpy()).all()


def test_cell_without_any_published_class_gets_finite_ages():
    _, cells, parents = make_census(3)
    cells.loc[5, TEN_YEAR_COLUMNS + FIVE_CLASS_COLUMNS] = np.nan
    out = denoise_cells(cells, parents, Noise(), learn_share=0.5, seed=4).values
    row = out.loc[5, TEN_YEAR_COLUMNS].to_numpy(float)
    assert np.isfinite(row).all() and row.sum() > 0


def test_result_does_not_depend_on_row_order():
    _, cells, parents = make_census(4)
    a = denoise_cells(cells, parents, Noise(), learn_share=0.5, seed=4).values.set_index("GITTER_ID_100m")
    b = denoise_cells(cells.sample(frac=1, random_state=1), parents, Noise(), learn_share=0.5, seed=4).values.set_index("GITTER_ID_100m")
    pd.testing.assert_frame_equal(a.sort_index(), b.sort_index(), rtol=1e-9)


def test_row_order_of_the_squares_does_not_matter(census):
    _, cells, parents, result = census
    other = denoise_cells(cells, parents.sample(frac=1, random_state=1), Noise(), learn_share=0.5, seed=4)
    pd.testing.assert_frame_equal(other.values, result.values, rtol=1e-9)
    assert other.report["cells"] == result.report["cells"]


def test_blocks_do_not_change_the_denoised_values(census, monkeypatch):
    _, cells, parents, result = census
    monkeypatch.setattr(denoise, "_PREDICTION_BLOCK", 700)
    other = denoise_cells(cells, parents, Noise(), learn_share=0.5, seed=4)
    pd.testing.assert_frame_equal(other.values, result.values, rtol=1e-9)


def test_excluded_cells_are_not_learned_from_and_do_not_change_the_draw(census):
    _, cells, parents, result = census
    exclude = np.arange(len(cells)) < 1200
    changed = cells.copy()
    changed.loc[exclude, SIZE_COLUMNS] = 50.0
    models = [
        denoise_cells(c, parents, Noise(), learn_share=0.5, seed=4, exclude_from_learning=exclude)
        for c in (cells, changed)
    ]
    np.testing.assert_array_equal(models[0].model.coefficients, models[1].model.coefficients)
    # the draw is made per square: the other cells are the same ones as without the mask
    drawn = np.random.default_rng(4).random(len(parents)) < 0.5
    of_square = pd.Series(drawn, index=np.sort(parents["GITTER_ID_1km"]))
    learned = cells["GITTER_ID_1km"].map(of_square).to_numpy()
    assert result.report["cells"]["learned"] == learned.sum()
    assert models[0].report["cells"]["learned"] == (learned & ~exclude).sum()


def test_hidden_values_come_from_cells_outside_the_learning(census):
    _, cells, parents, result = census

    def most(report):
        return max(r["n"] for r in report["hidden_values"])

    big = (cells[POPULATION_COLUMN] >= 30).to_numpy()
    sizes = result.report["cells"]
    assert sizes["hidden"] == sizes["predicted"] - sizes["learned"]
    assert 150 < most(result.report) <= big.sum()
    exclude = np.arange(len(cells)) < 1200
    masked = denoise_cells(cells, parents, Noise(), learn_share=0.5, seed=4, exclude_from_learning=exclude)
    assert masked.report["cells"]["hidden"] == 1200
    assert 0 < most(masked.report) <= big[:1200].sum()


def test_nothing_hidden_gives_an_empty_table(census):
    _, cells, parents, _ = census
    assert denoise_cells(cells, parents, Noise(), learn_share=1.0, seed=4).report["hidden_values"] == []


def test_report_can_be_written_as_json(census):
    report = census[3].report
    assert {"hidden_values", "excluded_pairs", "cells", "mixed_cells"} <= set(report)
    assert json.loads(json.dumps(report, allow_nan=False)) == report
    assert [r["field"] for r in report["hidden_values"]] == [t.base for t in TARGETS]


def test_mixed_cells_counts_small_cells_with_a_published_class(census):
    _, cells, _, result = census
    small = (cells[POPULATION_COLUMN] < 6) | cells[HOUSEHOLD_COLUMN].isna()
    published = cells[TEN_YEAR_COLUMNS + FIVE_CLASS_COLUMNS].notna().any(axis=1)
    assert result.report["mixed_cells"] == (small & published).sum() > 0


def test_loaded_model_gives_the_same_values(census, tmp_path):
    _, cells, parents, result = census
    result.model.save(tmp_path / "model.npz")
    again = denoise_cells(cells, parents, Noise(), learn_share=0.5, seed=4, model=LinearModel.load(tmp_path / "model.npz"))
    pd.testing.assert_frame_equal(again.values, result.values)
    assert again.report["cells"]["learned"] == 0
    assert again.report["hidden_values"] == result.report["hidden_values"]


def test_switch_changes_only_the_household_total(census):
    _, cells, parents, on = census
    off = denoise_cells(cells, parents, Noise(), learn_share=0.5, seed=4, calibrated_households=False)
    others = [c for c in on.values if c != HOUSEHOLD_COLUMN]
    pd.testing.assert_frame_equal(off.values[others], on.values[others], check_exact=True)
    assert (off.values[HOUSEHOLD_COLUMN] != on.values[HOUSEHOLD_COLUMN]).mean() > 0.5


def test_model_learned_with_the_other_switch_is_rejected(census, tmp_path):
    _, cells, parents, result = census
    result.model.save(tmp_path / "new.npz")
    with np.load(tmp_path / "new.npz") as data:  # a file from before the switch does not have the entry
        np.savez(tmp_path / "old.npz", **{k: data[k] for k in data if k != "calibrated_households"})
    assert LinearModel.load(tmp_path / "new.npz").calibrated_households is True
    assert LinearModel.load(tmp_path / "old.npz").calibrated_households is False
    for name, switch in (("new.npz", False), ("old.npz", True)):
        with pytest.raises(ValueError, match=f"calibrated_households = {not switch}, not {switch}"):
            denoise_cells(cells, parents, Noise(), learn_share=0.5, seed=4,
                          model=LinearModel.load(tmp_path / name), calibrated_households=switch)


def test_model_with_another_noise_is_rejected(census):
    _, cells, parents, result = census
    with pytest.raises(ValueError, match="noise"):
        denoise_cells(cells, parents, Noise(sd=2.0), learn_share=0.5, seed=4, model=result.model)


def test_mask_must_fit_the_cells(census):
    _, cells, parents, _ = census
    for wrong in (np.ones(3, dtype=bool), np.arange(len(cells))):
        with pytest.raises(ValueError, match="exclude_from_learning"):
            denoise_cells(cells, parents, Noise(), learn_share=0.5, seed=4, exclude_from_learning=wrong)


def test_yardsticks_do_not_enter_the_estimate(census):
    _, cells, parents, result = census
    without = [column(b, "100m") for b in YARDSTICK_BASES]
    out = denoise_cells(cells.drop(columns=without), parents, Noise(), learn_share=0.5, seed=4)
    pd.testing.assert_frame_equal(out.values, result.values)
