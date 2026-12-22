"""Yardsticks for the denoised census estimate.

M1 compares with the published average age, which no pipeline step uses.  M2 is a
consistency check, not independent evidence: the published average household size is
never an input itself, but it is inhabitants divided by households, and the estimate
uses both.  M2 shows whether household sizes and inhabitants fit together, not
whether the result is closer to the truth.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

import numpy as np
import pandas as pd


def _arr(x) -> np.ndarray:
    return np.asarray(x, dtype=float)


def mean_age_error(model_age, census_age, weight) -> float:
    """Weighted mean of |model + offset - census|; offset = weighted mean of census - model."""
    m, c, w = _arr(model_age), _arr(census_age), _arr(weight)
    if m.size == 0 or w.sum() <= 0:
        return float("nan")
    offset = np.sum(w * (c - m)) / w.sum()
    return float(np.sum(w * np.abs(m + offset - c)) / w.sum())


def household_size_error(persons, households, census_size, census_households) -> float:
    """Percent difference to the published household size, weighted by the census households.

    A consistency check (see the module docstring).
    """
    p, h = _arr(persons), _arr(households)
    s, ch = _arr(census_size), _arr(census_households)
    denom = np.sum(s * ch)
    if p.size == 0 or denom <= 0:
        return float("nan")
    return float(100.0 * np.sum(np.abs(p / h - s) * ch) / denom)


def calibration_slope(model_age, census_age, weight) -> float:
    """Slope of the weighted regression of census on model."""
    m, c, w = _arr(model_age), _arr(census_age), _arr(weight)
    if m.size == 0 or w.sum() <= 0:
        return float("nan")
    mm, cm = np.average(m, weights=w), np.average(c, weights=w)
    var = np.sum(w * (m - mm) ** 2)
    if var <= 0:
        return float("nan")
    return float(np.sum(w * (m - mm) * (c - cm)) / var)


@dataclass(frozen=True)
class Yardstick:
    """M1 (years; all cells and small ones), the consistency check M2 (percent) and the slope."""

    m1: float
    m1_small: float
    m2: float
    slope: float
    n_cells: int


def score(cells: pd.DataFrame, *, scope: Literal["targets", "population"]) -> Yardstick:
    """Score cells; NaN values fail every validity condition (comparisons are False)."""
    if scope not in ("targets", "population"):
        raise ValueError(f"unknown scope: {scope!r}")
    c = cells
    base = (c["census_age"] > 0) & (c["census_persons"] > 0) & (c["persons"] > 0)
    extra = (
        (c["census_households"] > 0)
        & (c["households"] > 0)
        & (c["census_size"] > 0)
        & (c["census_persons"] - c["census_size"] * c["census_households"] <= 10)
    )
    valid = base & extra if scope == "population" else base
    small = valid & (c["census_households"] > 0) & (c["census_households"] <= 10)
    m2_sel = base & extra & (c["census_households"] >= 15)
    slope_sel = valid & (c["census_persons"] >= 30)

    def age_err(sel: pd.Series) -> float:
        d = c[sel]
        return mean_age_error(d["mean_age"], d["census_age"], d["census_persons"]) if len(d) else float("nan")

    d2 = c[m2_sel]
    m2 = (
        household_size_error(d2["persons"], d2["households"], d2["census_size"], d2["census_households"])
        if len(d2) else float("nan")
    )
    ds = c[slope_sel]
    slope = (
        calibration_slope(ds["mean_age"], ds["census_age"], ds["census_persons"])
        if len(ds) else float("nan")
    )
    return Yardstick(m1=age_err(valid), m1_small=age_err(small), m2=m2, slope=slope, n_cells=int(valid.sum()))
