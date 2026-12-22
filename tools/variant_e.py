"""Hierarchical household IPU, integer sampling and constrained spatial assignment."""
from __future__ import annotations

import numpy as np
import pandas as pd

from tools.synpop_pilot import AGE, BUILDING, FEATURES, SENIOR, SIZES, improve


def fit_ipu(x, prior, groups, slots, targets, importance, *, fixed_stock, diagnostics=None):
    """Update whole-household weights for simultaneous household and member margins.

    A row is a geography and a column is a household profile. In child areas
    every profile has a fixed supply, in the city the donor prior can change.
    Slots by employment stratum are hard. Other margins are soft and can conflict.
    """
    x, prior, slots, targets, importance = [
        np.asarray(a, dtype=float) for a in (x, prior, slots, targets, importance)]
    if not all(np.isfinite(a).all() and (a >= 0).all() for a in (x, prior, slots, targets, importance)):
        raise ValueError("Invalid IPU values")
    n, m = slots.shape
    if (len(groups) != len(prior) or x.shape != (len(prior), len(importance))
            or targets.shape != (n, len(importance)) or not len(groups)
            or not np.array_equal(np.unique(groups), np.arange(m)) or (prior <= 0).any()):
        raise ValueError("Missing or invalid donor support")
    order = np.argsort(groups, kind="stable")
    g, prior, x = groups[order], prior[order], x[order]
    starts = np.r_[0, np.flatnonzero(np.diff(g)) + 1]
    supply = np.add.reduceat(prior, starts)
    if fixed_stock and not np.allclose(supply, slots.sum(axis=0), rtol=0, atol=1e-8):
        raise ValueError("Parent and child totals differ")
    fitted = (slots / supply)[:, g] * prior
    # Simultaneous damped IPU updates. Each household receives a share of the
    # log ratios for every member it contributes, including repeated categories.
    influence = (x * importance) / np.maximum((x @ importance)[:, None], 1e-12)
    strength = np.where(targets > 0, targets, 0.) + .02
    limit = 18 if fixed_stock else 256
    for iteration in range(limit):
        margins = fitted @ x
        if iteration == limit-8:
            checkpoint = margins
        correction = np.log(strength / (margins + .02))
        fitted *= np.exp(.85 * (correction @ influence.T))
        mass = np.add.reduceat(fitted, starts, axis=1)
        fitted *= (slots / np.maximum(mass, 1e-100))[:, g]
        if fixed_stock:
            fitted *= prior / np.maximum(fitted.sum(axis=0), 1e-100)
    if fixed_stock:
        # Redistribute each stratum's remaining row surplus proportionally.
        # This gives exact slot and stock sums even with incompatible features.
        mass = np.add.reduceat(fitted, starts, axis=1)
        factor = np.minimum(1., slots / np.maximum(mass, 1e-100))
        fitted *= factor[:, g]
        shortage = np.maximum(0., slots - mass)
        share = shortage / np.maximum(shortage.sum(axis=0), 1e-100)
        fitted += share[:, g] * np.maximum(0., prior - fitted.sum(axis=0))
        np.testing.assert_allclose(fitted.sum(axis=0), prior, atol=1e-7, rtol=0)
    np.testing.assert_allclose(np.add.reduceat(fitted, starts, axis=1), slots, atol=1e-7, rtol=0)
    if diagnostics is not None:
        final = fitted @ x
        scale = max(1., targets.sum())
        diagnostics.append({"areas": n, "iterations": limit,
                            "relative_change": float(np.abs(final-checkpoint).sum()/scale),
                            "relative_error": float(np.abs(final-targets).sum()/scale)})
    return fitted[:, np.argsort(order)]


def systematic(weights, count, rng):
    """Draw integer occurrences with at most one rounding unit per donor."""
    cdf = np.cumsum(weights, dtype=float)
    if not np.isfinite(cdf[-1]) or cdf[-1] <= 0:
        raise ValueError("Missing probability mass")
    cdf *= count / cdf[-1]
    return np.searchsorted(cdf, np.arange(count) + rng.random(), side="right")


def city_draw(weights, groups, sizes, counts, population, rng):
    """Round size counts within each employment group, keeping the person budget."""
    if (not np.isfinite(weights).all() or (weights < 0).any() or (sizes < 1).any()
            or np.any(sizes != np.rint(sizes)) or (counts < 0).any() or np.any(counts != np.rint(counts))):
        raise ValueError("Invalid city weights or counts")
    width = int(sizes.max()) + 1
    key = groups * width + sizes.astype(int)
    target = np.bincount(key, weights, minlength=len(counts)*width).reshape(-1, width)
    if (target.sum(axis=1) <= 0).any():
        raise ValueError("Missing employment stratum")
    target *= (counts / target.sum(axis=1))[:, None]
    chosen = np.zeros_like(target, dtype=int)
    for i, count in enumerate(counts):
        v = systematic(target[i], int(count), rng)
        chosen[i] = np.bincount(v, minlength=width)
    gap = int(population - chosen.sum(axis=0) @ np.arange(width))
    # A replacement is always another supported household of the same stratum.
    # Prefer the smallest standardized increase in squared deviation.
    while gap:
        cost = (chosen-target) / (1. + target)
        penalty = 1. / (1. + target)
        for jump in range(1, min(width, abs(gap)+1)):
            step = jump if gap > 0 else -jump
            options = (chosen > 0) & (np.roll(target, -step, axis=1) > 0)
            if step > 0:
                options[:, -jump:] = False
            else:
                options[:, :jump] = False
            if options.any():
                break
        else:
            raise ValueError(f"No direct correction for population gap {gap}")
        delta = penalty - 2*cost + np.roll(penalty + 2*cost, -step, axis=1)
        i, j = np.unravel_index(np.argmin(np.where(options, delta, np.inf)), options.shape)
        chosen[i, j] -= 1
        chosen[i, j+step] += 1
        gap -= step

    order = np.argsort(key, kind="stable")
    starts = np.searchsorted(key[order], np.arange(chosen.size+1))
    picks = []
    for code in np.flatnonzero(chosen.ravel()):
        pool = order[starts[code]:starts[code+1]]
        picks.append(pool[systematic(weights[pool], chosen.ravel()[code], rng)])
    draw = np.concatenate(picks)
    np.testing.assert_array_equal(np.bincount(groups[draw], minlength=len(counts)), counts)
    if sizes[draw].sum() != population:
        raise RuntimeError("Private population not balanced")
    return draw


def allocate_children(x, strata, slots, targets, weights, rng, diagnostics=None):
    """Fit child areas jointly, then assign each occurrence to one allowed location."""
    if (np.any(slots < 0) or not np.array_equal(slots.sum(axis=0),
            np.bincount(strata, minlength=slots.shape[1]))):
        raise ValueError("Child slots do not match selected households")
    if len(slots) == 1:
        return np.zeros(len(x), dtype=int)
    # Aggregate only identical profiles. Keep actual occurrences for the assignment.
    profiles, code, prior = np.unique(np.column_stack([strata, x]).astype(np.int32),
                                      axis=0, return_inverse=True, return_counts=True)
    code = code.ravel()
    features = profiles[:, 1:].astype(float)
    active, group_id = np.unique(profiles[:, 0], return_inverse=True)
    flow = fit_ipu(features, prior, group_id.ravel(), slots[:, active], targets,
                   weights, fixed_stock=True, diagnostics=diagnostics)
    # The IPU preference is relative to the available slots. Use the remaining
    # local deficits to break conflicts while integerizing the transportation table.
    share = slots[:, active] / slots[:, active].sum(axis=0)
    preference = np.log((flow / prior + 1e-10) / (share[:, group_id.ravel()] + 1e-10))
    preference = preference.T.clip(-6., 6.)
    remaining = slots.copy()
    # Reserve the expected contribution of each unfilled slot. Otherwise large
    # cells attract large households even when their other slots already cover
    # the target. Recompute the mean of the available stock after each draw.
    counts = slots.sum(axis=0)
    totals = np.zeros((len(counts), x.shape[1]))
    np.add.at(totals, strata, x)
    residual = targets - slots @ (totals / np.maximum(counts[:, None], 1))
    chosen = np.empty(len(x), dtype=int)
    order = np.lexsort((rng.random(len(x)), -x[:, 0]))
    for j in order:
        group = strata[j]
        options = np.flatnonzero(remaining[:, group])
        old_mean = totals[group] / counts[group]
        totals[group] -= x[j]
        counts[group] -= 1
        new_mean = totals[group] / max(1, counts[group])
        residual[options] += remaining[options, group, None] * (old_mean-new_mean)
        change = x[j]-new_mean
        if len(options) == 1:
            area = options[0]
        else:
            local = residual[options]
            gain = (np.abs(local) - np.abs(local-change)) @ weights
            score = gain + .5 * preference[code[j], options]
            area = options[score.argmax()]
        chosen[j] = area
        remaining[area, group] -= 1
        residual[area] -= change
    if remaining.any():
        raise RuntimeError("Household slots left unfilled")
    return chosen


def aggregate(rows, where, ref, fields):
    values = np.zeros((len(ref), len(fields)), dtype=np.int64)
    np.add.at(values, where, rows)
    result = pd.DataFrame(values, index=ref.index, columns=fields)
    result["households"] = np.bincount(where, minlength=len(ref))
    np.testing.assert_array_equal(result.households, ref.quota)
    np.testing.assert_array_equal(result[SIZES].sum(axis=1), result.households)
    np.testing.assert_array_equal(result[AGE].sum(axis=1), result.persons)
    return result


def hierarchy(pool, prior, strata, slots, ref, auxiliary, protect, seed):
    """Fit city weights, distribute the selected stock to 1 km then 100 m, swap locally."""
    if (not ref.index.is_unique or not pool.index.is_unique or ref.parent.isna().any()
            or np.any(slots < 0) or np.any(slots != np.rint(slots))
            or not np.array_equal(slots.sum(axis=1), ref.quota)):
        raise ValueError("Invalid grid, donors or slot quotas")
    rng = np.random.default_rng(seed)
    used = slots.sum(axis=0) > 0
    slots = slots[:, used].astype(int)
    eligible = used[strata] & (prior > 0)
    groups = (np.cumsum(used)-1)[strata[eligible]]
    donors = pool.iloc[np.flatnonzero(eligible)]
    fields = FEATURES + auxiliary
    all_cols = list(dict.fromkeys(fields + protect))
    values = donors[fields].to_numpy(dtype=float)
    if (values % 1 != 0).any() or not np.isfinite(values).all() or (values < 0).any():
        raise ValueError("Non-integer or invalid household features")
    np.testing.assert_array_equal(donors[AGE].sum(axis=1), donors.persons)
    np.testing.assert_array_equal(donors[SIZES].sum(axis=1), 1)
    target = ref[fields].to_numpy(dtype=float, copy=True)
    target[ref.quota.to_numpy() == 0] = 0.
    if not ref.quota.sum() or (target < 0).any() or not np.isfinite(target).all():
        raise ValueError("Empty or invalid study area")
    city = target.sum(axis=0, keepdims=True)
    counts = slots.sum(axis=0)
    # Split the priority between resident count, crossed age-sex bands and sizes.
    weight = np.array([3., *([2.]*len(SIZES)), *([1.]*len(SENIOR)), *([1.]*len(BUILDING)),
                       *([1.5]*len(AGE)), *([1.5]*len(auxiliary))])
    diagnostics = []
    city_weights = fit_ipu(values, prior[eligible], groups, counts[None, :], city,
                           weight, fixed_stock=False, diagnostics=diagnostics)[0]
    population = round(city[0, 0])
    draw = city_draw(city_weights, groups, values[:, 0].astype(int), counts, population, rng)
    stock = donors.iloc[draw]
    integer = stock[all_cols].to_numpy(dtype=np.int64)
    x = values[draw]
    profile = groups[draw]
    km, labels = pd.factorize(ref.parent, sort=True)
    km_goal = np.zeros((len(labels), len(fields)))
    km_slots = np.zeros((len(labels), slots.shape[1]), dtype=int)
    np.add.at(km_goal, km, target)
    np.add.at(km_slots, km, slots)
    parent = allocate_children(x, profile, km_slots, km_goal, weight, rng, diagnostics)
    # Household swaps at 1 km can improve allocation of the fixed city stock.
    pick = improve(x, parent, km_goal, weight, rng, strata=profile[:, None])
    parent[pick] = parent.copy()
    location = np.full(len(draw), -1, dtype=int)
    take = np.arange(len(draw))
    protected = stock[protect].to_numpy()
    local_weight = weight.copy()
    for i, col in enumerate(fields):
        if col.startswith("OWN_"):
            local_weight[i] = 0.  # Vehicle ownership controls are only available at 1 km.
    for j in range(len(labels)):
        pos = np.flatnonzero(parent == j)
        if not len(pos):
            continue
        ix = np.flatnonzero((km == j) & (slots.sum(axis=1) > 0))
        local = allocate_children(x[pos], profile[pos], slots[ix], target[ix], local_weight, rng, diagnostics)
        location[pos] = ix[local]
        chosen = improve(x[pos], local, target[ix], local_weight, rng, strata=protected[pos])
        take[pos] = pos[chosen]
    if (location < 0).any() or not np.array_equal(np.sort(take), np.arange(len(draw))):
        raise RuntimeError("Incomplete household assignment")
    np.testing.assert_array_equal(km[location], parent[take])
    np.testing.assert_array_equal(protected, protected[take])
    realized = np.zeros_like(slots)
    np.add.at(realized, (location, profile[take]), 1)
    np.testing.assert_array_equal(realized, slots)
    before = aggregate(integer, location, ref, all_cols)
    after = aggregate(integer[take], location, ref, all_cols)
    pd.testing.assert_frame_equal(before[protect], after[protect])
    pd.testing.assert_frame_equal(before.groupby(ref.parent).sum(), after.groupby(ref.parent).sum())
    if int(after.persons.sum()) != population:
        raise RuntimeError("Private population drift")
    original_location = np.empty_like(location)
    original_location[take] = location
    mapping = pd.DataFrame({"donor_id": stock.index, "before_cell": ref.index.take(location),
                            "cell": ref.index.take(original_location)})
    expected = city_weights @ values
    stats = {"private_population": population, "households": len(draw), "pool": len(donors),
             "distinct": int(stock.index.nunique()), "max_reuse": int(stock.index.value_counts().max()),
             "cell_changes": int((original_location != location).sum()),
             "ipu": diagnostics, "city_weighted": dict(zip(fields, expected.tolist()))}
    return before, after, mapping, stats
