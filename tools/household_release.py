#!/usr/bin/env python
"""Measure a household release against its reference and decide whether it is the new standard.

Both inputs are finished 100 m cell files with the same cells in the same order. The facts about a cell (residents,
residents outside private households, households, mean household size) are taken from the candidate. The summary goes
to a JSON file; pairs are ``[reference, candidate]``. The exit code is 1 if one of the eight acceptance conditions fails.

    python -m tools.household_release --reference CELLS --candidate CELLS --raw DIR --out JSON

``--raw`` holds the Destatis grid archives of the four household tables.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Sequence

import numpy as np
import pandas as pd
import pyarrow.parquet as pq

from cleancensus import households as h
from cleancensus.ab90_grid import OUTSIDE, RAW_POP, RULE_2022, private_residents
from cleancensus.ab90_inputs import load_published, load_sizes
from cleancensus.plausibility import HH_RAW
from cleancensus.yardstick import mean_age_error

AVG_SIZE = "DurchschnHHGroesse_Durchschn_Haushaltsgroesse_100m-Gitter"
AVG_AGE = "Durchschnittsalter_Durchschnittsalter_100m-Gitter"
COLUMNS = [h._CELL, RAW_POP, HH_RAW, h._POP, h.HH_ADJ_100, OUTSIDE, AVG_SIZE, AVG_AGE, *h._CATEGORIES]
MIN_HOUSEHOLDS = 15          # below this the published mean household size says too little about a cell
NOISE_PERSONS = RULE_2022.gap_tolerance  # a smaller shortfall of a cell can come from the census noise alone
MAX_SHORTFALL_RATIO = 0.45   # missing persons beyond the noise, as a share of the reference's
MAX_DISTANCE_RATIO = 1.035   # distance to the published size rows: half of the increase that v10 had over v8

# In these six acceptance conditions the candidate must not exceed the reference.
_NOT_ABOVE = (("emptied_sizes", "Published size classes below 0.5"),
              ("emptied_other", "Published values of the three other tables below 0.5"),
              ("six_plus_in_home_cells", "Households of six or more persons in cells with homes"),
              ("size_error_home", "Error of the mean household size in cells with homes"),
              ("size_error_other", "Error of the mean household size in all other cells"),
              ("mean_age_error", "Error of the published mean age, years"))


def _short(gap: np.ndarray, persons: int) -> int:
    return int(np.count_nonzero(gap > persons))


def _mean_error(need, households, published, mask) -> float:
    """Household-weighted absolute error of the mean household size, NaN without a cell to judge."""
    if not mask.any():
        return float("nan")
    return float(np.average(np.abs(need[mask] / households[mask] - published[mask]), weights=households[mask]))


def mean_ages(path: Path) -> np.ndarray:
    """Mean age of every cell of a file from its single ages, NaN without persons."""
    out = []
    for batch in pq.ParquetFile(path).iter_batches(columns=h._AGES, batch_size=131072):
        ages = np.nan_to_num(np.column_stack([batch.column(a).to_numpy(zero_copy_only=False) for a in h._AGES]))
        persons = ages.sum(axis=1)
        out.append(np.divide(ages @ np.arange(len(h._AGES)), persons, out=np.full(len(ages), np.nan), where=persons > 0))
    return np.concatenate(out)


def summarize(reference: pd.DataFrame, candidate: pd.DataFrame, sizes: np.ndarray, published: np.ndarray,
              ages: Sequence[np.ndarray]) -> dict:
    """Compare two releases; sizes and published come from load_sizes and load_published for their cells.

    ``ages`` are the ``mean_ages`` of the reference and the candidate. The published mean age is no input of any
    step. It is compared where all residents of a cell live in private households.

    The pairs ``at_most_one_sizes`` and ``below_half_sizes`` are reported only. The lower bound of one household
    keeps neither of them from growing.
    """
    if not np.array_equal(reference[h._CELL].to_numpy(), candidate[h._CELL].to_numpy()):
        raise ValueError("Reference and candidate need the same cells in the same order")
    before, after = values = [frame[h._CATEGORIES].to_numpy(dtype=float) for frame in (reference, candidate)]
    population, households, raw_pop, hh_raw, outside, average, average_age = (
        candidate[column].to_numpy(dtype=float, na_value=np.nan)
        for column in (h._POP, h.HH_ADJ_100, RAW_POP, HH_RAW, OUTSIDE, AVG_SIZE, AVG_AGE))
    # A missing count would pass every comparison below unnoticed.
    if not all(np.isfinite(array).all() for array in (before, after, population, households)):
        raise ValueError("Household counts and residents must be finite")

    private = private_residents(population, outside)
    need = [v[:, :6] @ h._k for v in values]
    gap_private = [n - private for n in need]
    gap_all = [n - population for n in need]
    home = outside > 0
    comparable = (raw_pop > 0) & (hh_raw > 0)
    judged = (households >= MIN_HOUSEHOLDS) & (average > 0)
    aged = comparable & ~home & np.isfinite(average_age) & np.isfinite(ages[0]) & np.isfinite(ages[1])
    rows = hh_raw > 0
    stated_sizes = sizes > 0
    stated_other = published[:, 6:]
    six = [float(v[:, 5].sum()) for v in values]

    return {
        "cells": len(candidate),
        "households": float(households.sum()),
        "home_cells": int(home.sum()),
        "outside_residents": float(outside[home].sum()),
        "comparable_cells": int(comparable.sum()),
        "above_one": _short(gap_private[1][comparable], 1),
        "above_five": _short(gap_private[1][comparable], 5),
        "above_one_all": _short(gap_all[1][comparable], 1),
        "above_five_all": _short(gap_all[1][comparable], 5),
        "shortfall_private": [float(np.maximum(0., gap).sum()) for gap in gap_private],
        "shortfall_beyond_noise": [float(np.maximum(0., gap - NOISE_PERSONS).sum()) for gap in gap_private],
        "shortfall_all": [float(np.maximum(0., gap).sum()) for gap in gap_all],
        "short_cells_gt1": [_short(gap, 1) for gap in gap_private],
        "short_cells_gt5": [_short(gap, 5) for gap in gap_private],
        "short_cells_gt1_all": [_short(gap, 1) for gap in gap_all],
        "short_cells_gt5_all": [_short(gap, 5) for gap in gap_all],
        "six_plus_in_home_cells": [float(v[home, 5].sum()) for v in values],
        "size_error_home": [_mean_error(n, households, average, judged & home) for n in need],
        "size_error_other": [_mean_error(n, households, average, judged & ~home) for n in need],
        "published_sizes": int(stated_sizes.sum()),
        "emptied_sizes": [int((v[:, :6][stated_sizes] < .5).sum()) for v in values],
        "distance_sizes": [float(np.abs(v[:, :6][stated_sizes] - sizes[stated_sizes]).sum()) for v in values],
        "distance_rows": [float(np.abs(v[rows, :6] - np.nan_to_num(sizes[rows])).sum()) for v in values],
        "mean_age_cells": int(aged.sum()),
        "mean_age_error": [mean_age_error(age[aged], average_age[aged], raw_pop[aged]) for age in ages],
        "at_most_one_sizes": [int((v[:, :6][stated_sizes] <= 1 + 1e-6).sum()) for v in values],
        "below_half_sizes": [int((v[:, :6][stated_sizes] < .5 * sizes[stated_sizes]).sum()) for v in values],
        "published_other": int(stated_other.sum()),
        "emptied_other": [int((v[:, 6:][stated_other] < .5).sum()) for v in values],
        "moved_share": float(np.abs(after[:, :6] - before[:, :6]).sum() / 2 / before[:, :6].sum()),
        "moved_share_six": float(np.abs(after[:, 5] - before[:, 5]).sum() / 2 / six[0]),
    }


def accept(summary: dict) -> list[str]:
    """The acceptance conditions 1 to 8 that the candidate fails, empty if it is accepted."""
    failed = []
    for key, what in _NOT_ABOVE:
        reference, candidate = summary[key]
        if not candidate <= reference:  # not "candidate > reference": a NaN must fail
            failed.append(f"{what}: {candidate:.6g}, allowed at most {reference:.6g} as in the reference.")
    for key, what, ratio in (
            ("shortfall_beyond_noise", f"Missing persons above {NOISE_PERSONS} per cell", MAX_SHORTFALL_RATIO),
            ("distance_rows", "Distance to the published rows of household sizes", MAX_DISTANCE_RATIO)):
        reference, candidate = summary[key]
        if not candidate <= ratio * reference:
            failed.append(f"{what}: {candidate:.0f}, allowed at most {ratio:.1%} of the reference's {reference:.0f}.")
    return failed


def main(argv: Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--reference", type=Path, required=True, help="100 m cell file of the reference (parquet)")
    ap.add_argument("--candidate", type=Path, required=True, help="100 m cell file to be accepted (parquet)")
    ap.add_argument("--raw", type=Path, required=True, help="folder with the Destatis grid archives")
    ap.add_argument("--out", type=Path, required=True, help="JSON file for the summary")
    args = ap.parse_args(argv)

    reference, candidate = (pq.read_table(path, columns=COLUMNS).to_pandas()
                            for path in (args.reference, args.candidate))
    cells = candidate[[h._CELL, HH_RAW]]
    summary = summarize(reference, candidate, load_sizes(cells, args.raw), load_published(cells, args.raw),
                        [mean_ages(args.reference), mean_ages(args.candidate)])
    args.out.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    failed = accept(summary)
    print("\n".join(failed) or "All eight acceptance conditions are met.", flush=True)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
