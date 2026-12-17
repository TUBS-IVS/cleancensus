"""add_gender_split() applied to an already enriched frame (review R1-12).

On bab5899 the per-column assignments replaced existing M_AGE_*/F_AGE_* columns. The
concatenation in this PR appended a second copy, and the reconstruction check then
failed with a broadcasting error. A second call must give the same frame.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from cleancensus.gender_stage import AGE_COLS, ARS_COL, F_COLS, M_COLS, add_gender_split

ARS = ["010010000000", "010020000000"]


def _inputs():
    ages_cols = {f"AGE_{a}": [float(a % 7), float(a % 3), 0.5] for a in range(101)}
    cells = pd.DataFrame({ARS_COL: [ARS[0], ARS[1], "099990000000"], "POP": [1.0, 2.0, 3.0],
                          **ages_cols})
    ages = [str(a) for a in range(101)]
    gem_m = pd.DataFrame({ARS[0]: np.arange(101.0), ARS[1]: np.full(101, 4.0)}, index=ages)
    gem_f = pd.DataFrame({ARS[0]: np.full(101, 9.0), ARS[1]: np.arange(101.0)}, index=ages)
    return cells, gem_m, gem_f


def test_second_call_replaces_the_output_columns():
    cells, gem_m, gem_f = _inputs()
    once = add_gender_split(cells, gem_m, gem_f)
    twice = add_gender_split(once, gem_m, gem_f)

    assert once.columns.is_unique and twice.columns.is_unique
    assert len(twice.columns) == len(cells.columns) + 2 * 101 + 2
    assert list(twice.columns) == list(once.columns)
    pd.testing.assert_frame_equal(twice, once, check_exact=True)


def test_first_call_output_is_unchanged():
    """Column layout of a first call: inputs, then M_AGE_a, F_AGE_a pairs, then totals."""
    cells, gem_m, gem_f = _inputs()
    once = add_gender_split(cells, gem_m, gem_f)
    pairs = [c for a in range(101) for c in (f"M_AGE_{a}", f"F_AGE_{a}")]
    assert list(once.columns) == list(cells.columns) + pairs + ["M_TOTAL", "F_TOTAL"]
    np.testing.assert_array_equal(
        once[M_COLS].to_numpy() + once[F_COLS].to_numpy(),
        once[AGE_COLS].to_numpy())
