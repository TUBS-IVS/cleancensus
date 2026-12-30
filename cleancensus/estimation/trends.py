"""Opt-in annual adjustment of private household membership probabilities."""
import numpy as np
import pandas as pd

from .households import AGES, ARS, BANDS, CELL, OUTSIDE, POP, _ratio
from .population import AGE_MIN, GROUP

# Shared lower bounds of the census and survey age intervals.
AGE_CUTS = (0, 25, 30, 40, 50, 65, 75)


def _observations(table, years, keys, key, columns):
    if not table.year.isin(years).all() or table[key].isna().any():
        raise ValueError("Expected lagged observations only")
    expected = pd.MultiIndex.from_product([years, keys])
    indexed = table.set_index(["year", key], verify_integrity=True)
    data = indexed.reindex(expected)[columns].to_numpy(dtype=float)
    if not np.isfinite(data).all() or (data < 0).any():
        raise ValueError("Incomplete or invalid previous observations")
    return data.reshape(2, len(keys), -1)


def _age_profile(shares, exposure, counts):
    groups = np.searchsorted(AGE_CUTS, np.tile(BANDS, 2), side="right") - 1
    for i, target in enumerate(counts):
        rows = groups == i
        p = shares[:, rows]
        weight = exposure[:, rows, None]
        if not weight.any():
            continue
        # The survey pools sizes five and up. Retain the local split between
        # five and six-plus while iteratively matching the five proportions.
        for _ in range(8):
            current = (p * weight).sum(axis=(0, 1))
            factors = _ratio(target, np.r_[current[:4], current[4:].sum()])
            scaled = p * np.r_[factors, factors[-1]]
            mass = scaled.sum(axis=2, keepdims=True)
            np.divide(scaled, mass, out=p, where=mass > 0)
        shares[:, rows] = p


def _regional_profile(q, exposure, index, history):
    total = np.bincount(index, exposure.sum(axis=1))

    def share(p):
        return _ratio(np.bincount(index, (p * exposure).sum(axis=1)), total)

    def tilt(a, b, weight, target):
        # Bound extrapolation in sparse groups, retaining structural zeros.
        low, high = np.full(len(total), .25), np.full(len(total), 4.)
        for _ in range(30):
            mid = np.sqrt(low * high)
            scaled = mid[index, None] * a
            below = share(weight * _ratio(scaled, scaled + b)) < target
            low, high = np.where(below, mid, low), np.where(below, high, mid)
        return np.where(total > 0, np.sqrt(low * high), 1.)[index, None]

    singles = q[:, :, 0]
    others = q[:, :, 1:].sum(axis=2)
    target = .5 * (share(singles) + history[:, 0] / history[:, 2])
    scaled = singles * tilt(singles, others, 1., target)
    singles[:] = _ratio(scaled, scaled + others)
    pairs = q[:, :, 1]
    rest = q[:, :, 2:].sum(axis=2)
    pairs *= tilt(pairs, rest, 1 - singles, 2 * history[:, 1] / history[:, 2])
    q[:, :, 1:] *= _ratio(1 - singles, pairs + rest)[:, :, None]


def membership_trend(prior, exposure, context, history, age_history, *, year):
    """Return adjusted shares and the fraction retained by the dwelling safeguard.

    The first axis of both arrays follows the unique municipal index of context.
    Use both sexes in census order and BANDS within sex, then six size classes.
    Exposure counts private residents. The prior must already cover empty rows.
    History contains household counts (one, two) and private residents (private)
    per group. Age history contains national counts of people by size.
    """
    prior, exposure = np.asarray(prior, dtype=float), np.asarray(exposure, dtype=float)
    stock = context.dwellings.to_numpy(dtype=float)
    occupancy = context.open_size_mean.to_numpy(dtype=float)
    if (context.empty or not context.index.is_unique or context.index.hasnans
            or context.group.isna().any() or prior.shape != (len(context), 22, 6)
            or exposure.shape != prior.shape[:2] or (occupancy < 6).any()
            or any(not np.isfinite(a).all() or (a < 0).any()
                   for a in (prior, exposure, stock, occupancy))
            or not np.allclose(prior.sum(axis=2), 1., rtol=0, atol=1e-10)):
        raise ValueError("Invalid municipality, exposure or membership prior")

    index, keys = pd.factorize(context.group)
    years = (year - 2, year - 1)
    past = _observations(history, years, keys, "id", ["one", "two", "private"])
    ages = _observations(age_history, years, AGE_CUTS, "age_min",
                         ["n1", "n2", "n3", "n4", "n5plus"])
    if ((ages.sum(axis=2) <= 0).any() or (past[:, :, 2] <= 0).any()
            or (past[:, :, 0] + 2 * past[:, :, 1] > past[:, :, 2]).any()):
        raise ValueError("Inconsistent age or household observations")
    q = prior.copy()
    _age_profile(q, exposure, ages.sum(axis=0))
    _regional_profile(q, exposure, index, past[0] + 2 * past[1])

    def households(p):
        members = (p * exposure[:, :, None]).sum(axis=1)
        return (members[:, :5] / np.arange(1, 6)).sum(axis=1) + members[:, 5] / occupancy

    before = households(prior)
    extra = households(q) - before
    # Limit only increases. An existing shortage remains visible in the balance.
    strength = np.where(extra > 0, np.clip(_ratio(stock - before, extra), 0, 1), 1.)
    alpha = strength[:, None, None]
    return (1 - alpha) * prior + alpha * q, strength


def stabilize_care(cells, projection, sites):
    """Blend continuing care sites with their original age profile.

    Both inputs must cover complete municipalities in the same row order.
    Projection has axes cell, sex and single age (0 through 100 inclusive).
    Sites are cell IDs with independent evidence of continuing care use.
    """
    annual = np.asarray(projection, dtype=float)
    sites = set(sites)
    if (annual.shape != (len(cells), 2, 101) or not np.isfinite(annual).all()
            or (annual < 0).any() or cells[[CELL, ARS]].isna().any().any()
            or cells[CELL].duplicated().any() or not sites.issubset(cells[CELL])):
        raise ValueError("Invalid annual population or care site keys")
    result = annual.copy()
    selected = cells[CELL].isin(sites).to_numpy()
    reference = cells.loc[selected, AGES].to_numpy(dtype=float).reshape(-1, 2, 101)
    residents = cells.loc[selected, POP].to_numpy(dtype=float)
    outside = cells.loc[selected, OUTSIDE].to_numpy(dtype=float)
    if (any(not np.isfinite(a).all() or (a < 0).any() for a in (reference, residents, outside))
            or not np.allclose(reference.sum(axis=(1, 2)), residents, rtol=1e-6, atol=1e-5)
            or (outside > residents + 1e-4).any()):
        raise ValueError("Invalid care reference counts")
    share = np.minimum(1, _ratio(outside, residents))[:, None, None]
    result[selected] = (1 - share) * annual[selected] + share * reference

    areas, keys = pd.factorize(cells[ARS])

    def totals(values):
        bands = np.zeros((len(keys), 2, len(AGE_MIN)))
        np.add.at(bands, areas, np.add.reduceat(values, AGE_MIN, axis=2))
        return bands

    target, seed = totals(annual), totals(result)
    # A fully institutional cell may be the only support for a new age band.
    # In that case retain the calibrated annual distribution for that band.
    for i, band in enumerate(GROUP):
        denominator = seed[areas, :, band]
        factor = _ratio(target[areas, :, band], denominator)
        result[:, :, i] = np.where(denominator > 0, result[:, :, i] * factor, annual[:, :, i])
    return result
