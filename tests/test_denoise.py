"""Tests for the census denoising module: registry, noise, profile, features, models."""
from __future__ import annotations

import logging
from dataclasses import replace

import numpy as np
import pytest

from cleancensus import denoise
from cleancensus.denoise import (
    AVERAGE_FIELDS,
    COUNT_FIELDS,
    FIVE_CLASS,
    SIZE_CLASS_EDGES,
    SIZES,
    TARGETS,
    TEN_YEAR,
    YARDSTICK_BASES,
    LinearModel,
    Noise,
    SharedNoiseError,
    build_features,
    fit,
    hidden_value_error,
    local_profile,
    predict,
    published_given_true,
    shared_groups,
    size_class,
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


UNITS = ("persons", "persons", "persons", "households", "households", "buildings")


def _publish(rng, truth):
    """Published values of true counts under the noise model."""
    shift = np.clip(np.rint(rng.normal(0, Noise().sd, truth.shape)), -4, 4)
    small = np.where(rng.random(truth.shape) < truth / 3, 3, 0)
    return np.where(truth < 3, small, np.maximum(truth + shift, 3)).astype(float)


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


def _fit(cells, units=UNITS, min_class_cells=300, **changed):
    c = {**cells, **changed}
    return fit(c["features"], c["own"], c["learn"], units, Noise(), min_class_cells=min_class_cells)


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


def test_shared_groups_needs_the_same_unit():
    rng = np.random.default_rng(0); n = 4000
    a = rng.integers(8, 30, n).astype(float); b = a + rng.integers(-5, 6, n); same = rng.random(n) < 0.2
    b[same] = a[same]; own = np.column_stack([a, np.maximum(b, 8)]); pop = np.full(n, 60.0)
    assert shared_groups(own, pop, ("households", "households"), (0,)) == {0: (1,)}
    assert shared_groups(own, pop, ("households", "families"), (0,)) == {}


def test_shared_groups_follows_the_written_out_rule():
    # 1000 cells: d = 0 in 300, +1 in 200, -1 in 100, else 5
    d = np.repeat([0, 1, -1, 5], [300, 200, 100, 400])
    own = np.column_stack([np.full(1000, 20.0), 20.0 - d])
    pop = np.full(1000, 30.0)
    share = 0.3 - 1.05 * (0.2 + 0.1) / 2
    args = (own, pop, ("persons", "persons"), (0, 1))
    assert shared_groups(*args, min_share=share - 1e-9) == {0: (1,), 1: (0,)}
    assert shared_groups(*args, min_share=share + 1e-9) == {}
    assert shared_groups(*args, min_cells=1000) != {} and shared_groups(*args, min_cells=1001) == {}
    assert shared_groups(own, pop - 1, *args[2:]) == {}  # below 30 inhabitants
    # cells where one value is below 8 or unpublished do not count
    own[:600, 1] = np.repeat([7.0, np.nan], 300)
    assert shared_groups(own, *args[1:], min_cells=401) == {}


def test_negative_error_variance_is_an_alarm():
    own = np.full((200, 1), 20.0); exp = np.full((200, 1), 20.0); pop = np.full(200, 60.0)
    with pytest.raises(SharedNoiseError, match="Unter10"):
        hidden_value_error(own.copy(), own, exp, pop, Noise(), fields=("Unter10_Alter_in_10er-Jahresgruppen",))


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
    value, _ = predict(_fit(cells), f)
    new, c = ~cells["learn"], f.target_columns
    table = hidden_value_error(value[new], cells["own"][new][:, c], f.expected[new][:, c],
                               f.pop[new], Noise(), fields=("a", "b", "c"))
    for j in range(3):
        q = new & (f.pop >= 30) & (f.expected[:, c[j]] >= 8)
        assert table["n"][j] == q.sum() > 1000
        error = np.mean((value[q, j] - cells["truth"][q, c[j]]) ** 2)
        profile_error = np.mean((f.expected[q, c[j]] - cells["truth"][q, c[j]]) ** 2)
        assert table["error_variance"][j] == pytest.approx(error, rel=0.05, abs=0.5)
        assert error < 0.7 * profile_error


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
    value, _ = predict(_fit(twin, units=UNITS + ("dwellings",)), f)
    with pytest.raises(SharedNoiseError, match="first"):
        hidden_value_error(value[new][:, :1], twin["own"][new][:, :1], f.expected[new][:, :1], f.pop[new],
                           Noise(), fields=("first",))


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
    t = hidden_value_error(prediction, own, expected, pop, Noise(), fields=("a", "b", "c"))
    assert t.columns.tolist() == ["field", "n", "error_variance", "remaining_variance"]
    assert t["field"].tolist() == ["a", "b", "c"] and t["n"].tolist() == [160, 0, 100]
    v = 9 - nv
    assert t["error_variance"][0] == pytest.approx(v)
    assert t["remaining_variance"][0] == pytest.approx(v * nv / (v + nv))
    assert t.loc[1, ["error_variance", "remaining_variance"]].isna().all()
    # too few cells for an alarm: the negative estimate is shown, the rest counts as 0
    assert t["error_variance"][2] == pytest.approx(-nv) and t["remaining_variance"][2] == 0
    with pytest.raises(ValueError, match="shape"):
        hidden_value_error(prediction, own[:, :2], expected, pop, Noise(), fields=("a", "b", "c"))


@pytest.mark.parametrize("bad", [np.nan, np.inf])
def test_hidden_value_error_rejects_predictions_that_are_not_finite(bad):
    values = np.full((200, 2), 20.0)
    prediction = values + 3; prediction[7, 1] = bad
    with pytest.raises(ValueError, match="finite.*second") as error:
        hidden_value_error(prediction, values, values, np.full(200, 60.0), Noise(), fields=("first", "second"))
    assert not isinstance(error.value, SharedNoiseError)
