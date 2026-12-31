"""Second measurement of the ages of the 100 m cells: the census table with eleven age groups.

The denoising (``denoise.py``) corrects the ten-year groups and the five age classes. The table with the eleven groups
counts the same persons once more, with noise of its own, so it still carries information about the cell. It cannot be an
input of the denoising: in a small cell a group of one table and a group of the other are often the same persons and carry
the same altered number, so the target would be handed its own noise.

``refine_ages`` therefore uses it after the fit. The fitted ages are the expectation, the published groups the measurement,
and the best linear estimate combines the two. The error of the fitted ages has two parts: the ten-year totals are known
well, their division into single ages is not.
"""
from __future__ import annotations

from concurrent.futures import ProcessPoolExecutor, as_completed

import numpy as np
import pyarrow.parquet as pq

from cleancensus import households as h, parallel
from cleancensus.ab90_inputs import load_fine_ages
from cleancensus.denoise import Noise
from cleancensus.enrich import AGE_BINS
from cleancensus.hidden_cells import residents_column
from cleancensus.logsetup import get_logger

log = get_logger("fine_ages")

GROUP_STARTS = (0, 3, 6, 10, 16, 19, 25, 40, 60, 67, 75)  # youngest age of each of the eleven groups
_ATOMS = np.array([0, 3, 6, 10, 16, 19, 20, 25, 30, 40, 50, 60, 67, 70, 75, 80])  # borders of both tables
_GROUP = np.searchsorted(GROUP_STARTS, _ATOMS, side="right") - 1
_DECADE = np.minimum(_ATOMS // 10, 8)
_IN_GROUP = (_GROUP == np.arange(len(GROUP_STARTS))[:, None]).astype(float)  # (11, 16)
_IN_DECADE = (_DECADE[:, None] == np.arange(9)).astype(float)  # (16, 9)

TOTAL_ERROR = 1.4  # error variance of a denoised ten-year total: mean of the ten-year groups in the denoising report
TOTAL_ERROR_PER_PERSON = 0.3  # the same for small totals, per person. ASSUMPTION, 0.1 to 0.3 change the result little
SPLIT_ERROR = 0.7  # error variance of the division inside a ten-year group, per person
_SMALLEST_FACTOR = 0.02  # a linear estimate can fall below 0
_BLOCK = 6000
_RAKE_ROUNDS = 5000  # most squares need fewer than 30, a few with ages in a single cell need many
_RAKE_TOL = 1e-6  # persons of one age in a square
_MAX_MISS = 0.01  # persons of one age in a square that may be left after the last round


def refine_ages(ages: np.ndarray, residents: np.ndarray, groups: np.ndarray, noise_variance: float) -> np.ndarray:
    """Single ages (n, 101) after the measurement, with unchanged row totals.

    ``ages`` are the fitted ages, ``residents`` the published residents and ``groups`` (n, 11) the published numbers of
    the eleven groups, NaN for a dash. Cells without published residents or fitted persons stay as they are. The ages
    of a square have to be raked to its totals afterwards.
    """
    ages, residents = np.asarray(ages, dtype=float), np.nan_to_num(np.asarray(residents, dtype=float))
    if ages.ndim != 2 or ages.shape[1] != 101 or residents.shape != (len(ages),) or groups.shape != (len(ages), 11):
        raise ValueError(f"refine_ages: ages {ages.shape}, residents {residents.shape}, groups {groups.shape}")
    out, totals = ages.copy(), ages.sum(axis=1)
    atom_of_age = np.searchsorted(_ATOMS, np.arange(101), side="right") - 1
    used = np.flatnonzero((residents > 0) & (totals > 0))
    for start in range(0, len(used), _BLOCK):
        rows = used[start:start + _BLOCK]
        # The published numbers belong to the published residents, the fitted ages to the adjusted ones.
        x = np.add.reduceat(ages[rows], _ATOMS, axis=1) * (residents[rows] / totals[rows])[:, None]
        expected = x @ _IN_GROUP.T
        decade = x @ _IN_DECADE
        error = np.minimum(TOTAL_ERROR_PER_PERSON * decade, TOTAL_ERROR)
        share = np.divide(x, decade @ _IN_DECADE.T, out=np.zeros_like(x), where=x > 0)
        # Covariance of the fitted ages: error of the totals, error of the division, and no error of the cell total.
        cov = share[:, :, None] * share[:, None, :] * (_IN_DECADE @ _IN_DECADE.T)
        cov *= ((error - SPLIT_ERROR * decade) @ _IN_DECADE.T)[:, :, None]
        cov[:, np.arange(16), np.arange(16)] += SPLIT_ERROR * x
        with_total = share * (error @ _IN_DECADE.T)
        cov -= with_total[:, :, None] * with_total[:, None, :] / np.maximum(error.sum(axis=1), 1e-9)[:, None, None]
        # A true 0 is published without noise, so the noise fades out with the expected number.
        measured = cov @ _IN_GROUP.T
        spread = _IN_GROUP @ measured
        spread[:, np.arange(11), np.arange(11)] += noise_variance * -np.expm1(-expected) + 1e-3
        innovation = np.nan_to_num(np.asarray(groups[rows], dtype=float)) - expected
        change = (measured @ np.linalg.solve(spread, innovation[:, :, None]))[:, :, 0]
        factor = np.divide(np.maximum(x + change, _SMALLEST_FACTOR * x), x, out=np.ones_like(x), where=x > 0)
        new = ages[rows] * factor[:, atom_of_age]
        out[rows] = new * (totals[rows] / new.sum(axis=1))[:, None]
    return out


def _rake(block, cells, persons):
    """Scale ``block`` in place to the persons per age and the residents per cell (IPF). The cells hold exactly."""
    for _ in range(_RAKE_ROUNDS):
        sums = block.sum(axis=0)
        if np.abs(sums - persons).max() < _RAKE_TOL:
            break
        block *= np.divide(persons, sums, out=np.ones_like(sums), where=sums > 0)
        sums = block.sum(axis=1)
        block *= np.divide(cells, sums, out=np.ones_like(sums), where=sums > 0)[:, None]
    return np.abs(block.sum(axis=0) - persons).max()


def _squares(ages, residents, groups, starts, noise_variance):
    """``refine_ages`` for whole squares, raked to the persons per age of each square."""
    out = refine_ages(ages, residents, groups, noise_variance)
    worst = 0.
    for lo, hi in zip(starts, [*starts[1:], len(ages)]):
        worst = max(worst, _rake(out[lo:hi], ages[lo:hi].sum(axis=1), ages[lo:hi].sum(axis=0)))
    return out, worst


def refine_grid(source, destatis_dir, workers: int) -> np.ndarray:
    """New single ages for a finished 100 m file, (cells, 101) in the order of the file.

    Every 1 km square keeps its persons per age and every cell its residents. Two kinds of cells stay as they are and
    do not enter the totals of their square: those without published residents, which have no measurement, and those
    without a square in the 1 km table (``is_orphan``), which were not fitted to one.
    """
    grid, population = pq.ParquetFile(source), residents_column("100m")
    cells = grid.read(columns=[h._CELL, h._GROUP, population, "is_orphan"]).to_pandas()
    ages = np.empty((len(cells), 101))
    pos = 0
    for batch in grid.iter_batches(columns=h._AGES, batch_size=65536):
        ages[pos:pos + len(batch)] = np.column_stack([batch.column(a).to_numpy() for a in h._AGES])
        pos += len(batch)
    if pos != len(cells) or not np.isfinite(ages).all() or ages.min() < 0:
        raise ValueError(f"Incomplete or invalid ages in {source}")
    groups = load_fine_ages(cells, destatis_dir)
    residents = cells[population].to_numpy(dtype=float)

    fitted = np.flatnonzero(~cells["is_orphan"].to_numpy(dtype=bool) & (np.nan_to_num(residents) > 0))
    order = fitted[np.argsort(cells[h._GROUP].to_numpy(dtype=str)[fitted], kind="stable")]
    squares = cells[h._GROUP].to_numpy(dtype=str)[order]
    edges = np.r_[np.flatnonzero(np.r_[True, squares[1:] != squares[:-1]]), len(order)]
    chunks = parallel.partition_contiguous(np.diff(edges), 1 + len(order) // 20000)
    out, worst, variance = ages.copy(), 0., Noise().variance
    log.info("%d cells in %d squares, %d chunks, %d workers", len(order), len(edges) - 1, len(chunks), workers)
    with ProcessPoolExecutor(max_workers=workers, mp_context=parallel.mp_context()) as pool:
        jobs = {}
        for a, b in chunks:
            rows = order[edges[a]:edges[b]]
            jobs[pool.submit(_squares, ages[rows], residents[rows], groups[rows], edges[a:b] - edges[a], variance)] = rows
        for job in as_completed(jobs):
            out[jobs[job]], miss = job.result()
            worst = max(worst, miss)
    if worst > _MAX_MISS or np.abs(out.sum(axis=1) - ages.sum(axis=1)).max() > 1e-6:
        raise ValueError(f"The new ages miss the persons per age of a square by up to {worst:.1e}")
    log.info("%.0f of %.0f persons get another age, largest miss of an age in a square %.1e",
             np.abs(out - ages).sum() / 2, ages.sum(), worst)
    return out


def age_columns(batch, new: np.ndarray) -> dict[str, np.ndarray]:
    """All columns of a finished file that follow from the single ages, for the rows of ``batch``.

    The share of men at an age belongs to the municipality, so men and women change like the age itself. Their sum is
    the new age exactly, while the former columns met the former age only up to the rounding of the shares.
    """
    def read(names):
        return np.column_stack([batch.column(name).to_numpy() for name in names])

    names = {sex: [f"{sex}_{age}" for age in h._AGES] for sex in "MF"}
    former = {sex: read(names[sex]) for sex in "MF"}
    both = former["M"] + former["F"]
    if ((both <= 0) & (new > 0)).any():
        raise ValueError("Ages without men and women")
    factor = np.divide(new, both, out=np.zeros_like(new), where=both > 0)
    out = dict(zip(h._AGES, new.T))
    out |= {f"AGE_{label}_agg": new[:, low:high + 1].sum(axis=1) for label, low, high in AGE_BINS}
    for sex in "MF":
        persons = former[sex] * factor
        out |= dict(zip(names[sex], persons.T))
        out[f"{sex}_TOTAL"] = persons.sum(axis=1)
        for label, low, high in AGE_BINS:
            out[f"{sex}_AGE_{label}_agg"] = persons[:, low:high + 1].sum(axis=1)
    forgotten = [name for name in batch.schema.names if "AGE_" in name and name not in out]
    if forgotten:
        raise ValueError(f"Columns that follow from the ages would keep their former values: {forgotten}")
    return out
