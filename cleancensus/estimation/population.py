"""Calibrate baseline single ages to annual municipal age and sex totals."""
from datetime import date

import numpy as np
import pandas as pd

from .controls import AGE_MIN, SEX

AGES = [f"{prefix}_AGE_{age}" for prefix in "MF" for age in range(101)]
BOUNDS = (*AGE_MIN, 101)
GROUP = np.searchsorted(AGE_MIN, np.arange(101), side="right") - 1
FRACTION = (date(2022, 12, 31) - date(2022, 5, 15)).days / 365


def _advance(values, years):
    """Shift the May cohorts once, retaining both tails of the open age."""
    advanced = np.zeros_like(values)
    for offset, share in ((years, 1 - FRACTION), (years + 1, FRACTION)):
        cut = max(0, 100 - offset)
        if cut:
            advanced[:, :, offset:100] += share * values[:, :, :cut]
        advanced[:, :, 100] += share * values[:, :, cut:].sum(axis=2)
    return advanced


def _calibrate(values, targets, year, method, added):
    """Fit one municipality, keeping the cell and single-age proportions within a band."""
    occupied = values.sum(axis=(1, 2)) + added
    if not occupied.sum() and targets.sum():
        raise ValueError("No inhabited support for positive population controls")
    flags = np.zeros_like(values, dtype="int8")
    if method == "cohort":
        young = values[:, :, :3].sum(axis=(1, 2))
        years = year - 2022
        values = _advance(values, years)
        # Fill just the missing fraction at the boundary with the May cohort.
        for age in range(min(years + 1, 100)):
            group = GROUP[age]
            births = targets[:, group] / (BOUNDS[group + 1] - BOUNDS[group])
            births *= FRACTION if age == years else 1
            if young.sum():
                values[:, :, age] += np.outer(young / young.sum(), births)
                flags[:, :, age] = 1
            else:
                values[:, :, age] += np.outer(occupied / max(occupied.sum(), 1e-12), births)
                flags[:, :, age] = 2
    if added.any():
        profile = values.sum(axis=0)
        if profile.sum():
            values += added[:, None, None] * (profile / profile.sum())
        flags[added > 0] = 3
    for i, (start, end) in enumerate(zip(AGE_MIN, BOUNDS[1:])):
        band = values[:, :, start:end]
        total = band.sum(axis=(0, 2))
        for sex, count in enumerate(total):
            target = targets[sex, i]
            if count:
                band[:, sex] *= target / count
            elif target:
                band[:, sex] = (occupied * (target / occupied.sum() / (end - start)))[:, None]
                flags[:, sex, start:end] = 2
        if not np.allclose(band.sum(axis=(0, 2)), targets[:, i], rtol=0, atol=1e-6):
            raise ValueError(f"Unbalanced age group starting at {start}")
    return values, flags


def estimate_population(cells: pd.DataFrame, controls: pd.DataFrame, *, year: int,
                        method: str, capacity: pd.DataFrame | None = None) -> pd.DataFrame:
    """Return all 202 single ages per target cell. Context never enters calibration.

    Optional confirmed new cells have status 'new' and change in resident equivalents.
    Existing cells use their unique source ARS, even in cross-border squares.
    """
    if method not in ("fixed", "cohort") or year < 2022 or not controls.year.eq(year).all():
        raise ValueError("Invalid method or year")
    if cells.cell_id.duplicated().any() or cells.cell_id.isna().any():
        raise ValueError("Missing or duplicate cell ID")
    if controls.empty or not controls.sex.isin(SEX).all() or not controls.age_min.isin(AGE_MIN).all():
        raise ValueError("Invalid age or sex controls")
    if not (np.isfinite(controls.residents) & (controls.residents >= 0)).all():
        raise ValueError("Invalid population controls")
    table = controls.set_index(["ars", "sex", "age_min"], verify_integrity=True).residents
    areas = pd.Index(controls.ars.unique())
    index = pd.MultiIndex.from_product([areas, SEX, AGE_MIN])
    targets = table.reindex(index, fill_value=0).to_numpy(float).reshape(-1, 2, len(AGE_MIN))

    frame = cells.loc[cells.is_target] if "is_target" in cells else cells
    added = np.zeros(len(frame))
    if capacity is not None:
        if method != "cohort":
            raise ValueError("Fixed shares cannot include a capacity adjustment")
        new = capacity.loc[capacity.status.eq("new")]
        if (new.cell_id.isin(cells.cell_id).any() or new.cell_id.duplicated().any()
                or not (np.isfinite(new.change) & (new.change > 0)).all()):
            raise ValueError("Invalid new cell capacity")
        frame = pd.concat([frame, new[["cell_id", "ars"]].reindex(
            columns=["cell_id", "ars", *AGES], fill_value=0)], ignore_index=True)
        added = np.r_[added, new.change.to_numpy(float)]
    if not frame.ars.isin(areas).all() or not areas.isin(frame.ars).all():
        raise ValueError("Municipality support differs from controls")
    values = frame[AGES].to_numpy(dtype=float, copy=True).reshape(-1, 2, 101)
    if not np.isfinite(values).all() or (values < 0).any():
        raise ValueError("Invalid single ages")
    flags = np.empty(values.shape, dtype="int8")
    for ars, rows in frame.groupby("ars").indices.items():
        values[rows], flags[rows] = _calibrate(
            values[rows], targets[areas.get_loc(ars)], year, method, added[rows])

    # Dictionary encoding keeps the full long table affordable on a regional run.
    n = len(frame)
    return pd.DataFrame({
        "cell_id": pd.Categorical.from_codes(np.repeat(np.arange(n), 202), frame.cell_id),
        "ars": pd.Categorical(frame.ars).repeat(202),
        "sex": pd.Categorical.from_codes(np.tile(np.repeat([0, 1], 101), n), SEX),
        "age": np.tile(np.arange(101, dtype="int8"), 2 * n),
        "residents": values.ravel(),
        "year": np.int16(year),
        "method": pd.Categorical.from_codes(np.zeros(202 * n, dtype="int8"), [method]),
        "flags": pd.Categorical.from_codes(flags.ravel(), [
            "", "new_cohort", "inhabited_fallback", "new_capacity"]),
    }, copy=False)
