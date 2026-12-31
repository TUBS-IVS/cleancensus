"""The second measurement of the ages of the 100 m cells."""
import numpy as np
import pandas as pd
import pytest

from cleancensus import fine_ages, households as h
from cleancensus.denoise import Noise
from cleancensus.enrich import AGE_BINS
from cleancensus.fine_ages import GROUP_STARTS, refine_ages, refine_grid
from cleancensus.hidden_cells import residents_column
from tests.test_ab90_inputs import write_ages

VARIANCE = Noise().variance
RESIDENTS = residents_column("100m")


def by_group(ages):
    return np.add.reduceat(ages, GROUP_STARTS, axis=1)


def test_ages_move_towards_the_table_and_the_residents_stay():
    ages = np.full((3, 101), 40 / 101)
    groups = by_group(ages)
    groups[0, 7] += 6                                   # more persons from 40 to 59 than fitted
    groups[1] = np.nan                                  # only dashes: every group is small
    new = refine_ages(ages, np.array([40., 40., np.nan]), groups, VARIANCE)
    before, after = by_group(ages), by_group(new)
    assert before[0, 7] < after[0, 7] < groups[0, 7]
    assert (np.delete(after[0], 7) < np.delete(before[0], 7)).all()
    np.testing.assert_allclose(new.sum(axis=1), 40)
    assert new.min() > 0 and after[1].max() < before[1].max()
    np.testing.assert_array_equal(new[2], ages[2])      # no published residents, no measurement


def test_a_ten_year_total_is_trusted_more_than_its_division():
    ages = np.zeros((2, 101))
    ages[:, 10:20], ages[:, 30:60] = 2., 2.             # 20 persons from 10 to 19, 60 from 30 to 59
    groups = by_group(ages)
    groups[0, 3] += 4                                   # 10 to 15: only the division of the ten years changes much
    groups[1, 7] += 4                                   # 40 to 59: two whole ten-year totals
    new = refine_ages(ages, np.full(2, 80.), groups, VARIANCE)
    division, total = by_group(new)[0, 3] - 12, by_group(new)[1, 7] - 40
    assert division > 1.3 * total > 0
    assert abs(new[0, 10:20].sum() - 20) < division / 2


def test_known_truth_comes_closer_and_a_shuffled_table_does_not_help():
    # The fitted ages know the ten-year totals up to their error and divide them by the mean of the square.
    rng, n = np.random.default_rng(5), 4000
    mean = np.interp(np.arange(101), [0, 20, 45, 60, 80, 100], [1, 1.2, 1.4, 1.7, .8, .05])
    truth = rng.poisson(mean / mean.sum() * rng.integers(5, 60, n)[:, None])
    truth[truth.sum(axis=1) == 0, 40] = 3
    totals = np.add.reduceat(truth, range(0, 90, 10), axis=1)
    known = np.maximum(.2, totals + rng.normal(0, np.sqrt(np.minimum(.3 * totals, 1.4))))
    share = mean / np.repeat(np.add.reduceat(mean, range(0, 90, 10)), [10] * 8 + [21])
    fitted = np.repeat(known, [10] * 8 + [21], axis=1) * share
    fitted *= (truth.sum(axis=1) / fitted.sum(axis=1))[:, None]
    count = by_group(truth)
    published = np.where(count > 2, count + rng.choice([-1, 0, 1], count.shape), 3. * (rng.random(count.shape) < count / 3))
    published[published == 0] = np.nan

    def error(ages):
        return ((np.cumsum(ages - truth, axis=1)) ** 2).sum()

    residents = truth.sum(axis=1).astype(float)
    assert error(refine_ages(fitted, residents, published, VARIANCE)) < .9 * error(fitted)
    assert error(refine_ages(fitted, residents, published[rng.permutation(n)], VARIANCE)) > error(fitted)


def grid(tmp_path, order=None):
    """Two squares of three and two cells, a cell without a square (F) and one without published residents (G)."""
    rng = np.random.default_rng(1)
    residents = np.array([8., 20., 5., 30., 12., 7., np.nan])
    ages = rng.random((7, 101)) + .1
    ages *= (np.array([8.2, 19.5, 5.1, 30.4, 11.6, 7., 2.]) / ages.sum(axis=1))[:, None]
    frame = pd.DataFrame({h._CELL: list("ABCDEFG"), h._GROUP: ["1", "1", "1", "2", "2", "none", "1"], RESIDENTS: residents,
                          "is_orphan": [False] * 5 + [True, False]})
    frame = frame.join(pd.DataFrame(ages, columns=h._AGES))
    frame.iloc[order if order is not None else range(7)].to_parquet(tmp_path / "grid.parquet", index=False)
    write_ages(tmp_path, "A;8;–;–;–;–;–;–;–;6;–;–;–", "B;20;–;–;–;–;–;–;12;3;–;–;–", "C;5;–;–;–;–;–;–;–;–;–;–;4",
               "D;30;3;–;–;–;–;–;9;11;–;–;4", "E;12;–;–;–;–;–;–;–;–;–;3;7", "F;7;–;–;–;–;–;–;7;–;–;–;–")
    return ages


def test_squares_keep_their_ages_and_cells_their_residents_in_any_file_order(tmp_path):
    ages = grid(tmp_path)
    new = refine_grid(tmp_path / "grid.parquet", tmp_path, 1)
    np.testing.assert_allclose(new.sum(axis=1), ages.sum(axis=1), atol=1e-7)
    for square in (slice(0, 3), slice(3, 5)):
        np.testing.assert_allclose(new[square].sum(axis=0), ages[square].sum(axis=0), atol=1e-6)
    np.testing.assert_array_equal(new[5:], ages[5:])
    assert by_group(new)[4, 10] > by_group(ages)[4, 10] + .5
    order = [5, 3, 6, 0, 4, 2, 1]
    grid(tmp_path, order)
    np.testing.assert_allclose(refine_grid(tmp_path / "grid.parquet", tmp_path, 1), new[order], atol=1e-7)


def test_men_women_and_groups_follow_the_ages():
    import pyarrow as pa
    rng = np.random.default_rng(3)
    old, men = rng.random((4, 101)), rng.random(101)
    old[0, 30] = 0.
    men[40] = 1.                                        # no women of this age in the municipality
    noise = 1 + 1e-6 * rng.uniform(-1, 1, (2, 4, 101))  # the shares of the file are rounded to single precision
    frame = dict(zip(h._AGES, old.T)) | {f"M_{a}": (old * men * noise[0])[:, i] for i, a in enumerate(h._AGES)}
    frame |= {f"F_{a}": (old * (1 - men) * noise[1])[:, i] for i, a in enumerate(h._AGES)}
    batch, new = pa.RecordBatch.from_pydict(frame), old * rng.uniform(.5, 2, old.shape)
    out = fine_ages.age_columns(batch, new)
    groups = {f"{s}AGE_{label}_agg" for s in ("", "M_", "F_") for label, _, _ in AGE_BINS}
    assert set(out) == {*frame, "M_TOTAL", "F_TOTAL", *groups}
    m, f = (np.column_stack([out[f"{s}_{a}"] for a in h._AGES]) for s in "MF")
    np.testing.assert_allclose(m, new * men, rtol=3e-6)
    np.testing.assert_allclose(m + f, new, rtol=1e-14)
    assert (f[:, 40] == 0).all() and m.min() >= 0
    np.testing.assert_allclose(out["M_TOTAL"] + out["F_TOTAL"], new.sum(axis=1))
    np.testing.assert_allclose(out["F_AGE_80_plus_agg"], f[:, 80:].sum(axis=1))
    np.testing.assert_allclose(sum(out[f"M_AGE_{label}_agg"] for label, _, _ in AGE_BINS), m.sum(axis=1))
    for label, low, high in AGE_BINS:
        np.testing.assert_allclose(out[f"AGE_{label}_agg"], new[:, low:high + 1].sum(axis=1))
    with pytest.raises(ValueError, match="former values: .'AGE_65_plus'"):
        fine_ages.age_columns(pa.RecordBatch.from_pydict(frame | {"AGE_65_plus": np.zeros(4)}), new)
    frame["M_AGE_30"], frame["F_AGE_30"] = np.zeros(4), np.zeros(4)
    with pytest.raises(ValueError, match="without men and women"):
        fine_ages.age_columns(pa.RecordBatch.from_pydict(frame), new)


def test_shapes_that_do_not_fit_are_refused():
    with pytest.raises(ValueError, match="refine_ages"):
        refine_ages(np.ones((2, 101)), np.ones(2), np.ones((2, 9)), VARIANCE)
