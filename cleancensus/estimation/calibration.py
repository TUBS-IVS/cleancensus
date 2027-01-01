"""Fit prior district shares with one bounded multiplier per eligible cell."""

import logging

import numpy as np
import pandas as pd
from scipy import linalg, optimize
from scipy.sparse import csr_matrix

from . import households as h

logger = logging.getLogger(__name__)

BANDS = np.array([0, 3, 6, 10, 15, 18, 20, 25, 30, 35, 40, 45, 50, 55, 60, 65, 75])
PRIV = ["private_" + k for k in h.AGES]
HOUSE = [
    *h.SIZE,
    *h.LIVING,
    *h.FAMILY,
    *h.SENIOR,
    *h.MINORS,
    h.OWN_100,
    h.RENT_100,
    "size_6plus_members",
]
AGETOTAL = [h.POP, "private_estimate", *h.AGES, *PRIV]
HH = [*h.HOUSEHOLDS, *[k.removesuffix("_adj") for k in h.HOUSEHOLDS], *HOUSE]
CAP = 0.05


def available(z):
    return (
        z.outside_estimate.eq(0)
        & z.has_reference_2022
        & z[h.HH_ADJ_100].gt(1e-8)
        & z.private_estimate.gt(1e-8)
        & z.adult_shortfall.le(1e-9)
        & ~z.pooled
    ).values


def weights_for(z, prior, weights):
    """Use fractional overlaps for district totals. Each cell has unit mass."""
    rows = prior.index.get_indexer(weights.district)
    loc = pd.Index(z[h.CELL]).get_indexer(weights.cell_id)
    if (
        len(rows) == 0
        or min(rows) < 0
        or min(loc) < 0
        or weights.duplicated(["district", "cell_id"]).any()
        or not np.isfinite(weights.weight).all()
        or (weights.weight < 0).any()
    ):
        raise ValueError("Invalid district crosswalk")
    w = csr_matrix((weights.weight.to_numpy(), (rows, loc)), shape=(len(prior), len(z)))
    if not np.allclose(w.sum(axis=0), 1.0, atol=1.0e-8, rtol=0.0):
        raise ValueError("District weights must sum to one per cell")
    return w


def constrained(q, b, target, lower, upper, damping, *, rounds=100):
    """The same fit by an interior point method, for municipalities with many cells at their limits.

    Minimizes x'x / 2 + |b'x - target|^2 / (2 damping) with q'x = 0 within the limits. Each round solves one linear
    system with a row per sum and per goal, so several thousand cells take seconds. Predictor and corrector after Mehrotra.
    """
    links = np.column_stack([q, b])
    soft = np.r_[np.zeros(q.shape[1]), np.full(b.shape[1], damping)]
    want = np.r_[np.zeros(q.shape[1]), target]
    x, price = (lower + upper) / 2, np.zeros(links.shape[1])
    hold_low, hold_high = np.ones(len(x)), np.ones(len(x))  # multipliers of the limits
    for _ in range(rounds):
        low, high = x - lower, upper - x
        gap = (hold_low @ low + hold_high @ high) / (2 * len(x))
        slope = links @ price + hold_low - hold_high - x
        miss = want - links.T @ x - soft * price
        if gap < 1e-11 and np.abs(slope).max() < 1e-9 and np.abs(miss).max() < 1e-10:
            return x
        weight = 1 / (1 + hold_low / low + hold_high / high)
        system = (links.T * weight) @ links
        system[np.diag_indices_from(system)] += soft + 1e-13 * np.trace(system) / len(system)
        factor = linalg.cho_factor(system)

        def direction(aim_low, aim_high):
            pull = slope + aim_low / low - hold_low - aim_high / high + hold_high
            dprice = linalg.cho_solve(factor, miss - links.T @ (weight * pull))
            rest = miss - links.T @ (weight * (pull + links @ dprice)) - soft * dprice
            dprice += linalg.cho_solve(factor, rest)
            dx = weight * (pull + links @ dprice)
            return dx, dprice, (aim_low - hold_low * dx) / low - hold_low, (aim_high + hold_high * dx) / high - hold_high

        def longest(pairs):
            return min([1.0, *(float((-v[d < 0] / d[d < 0]).min()) for v, d in pairs if (d < 0).any())])

        dx, _, dlow, dhigh = direction(0.0, 0.0)
        first, second = longest([(low, dx), (high, -dx)]), longest([(hold_low, dlow), (hold_high, dhigh)])
        ahead = (low + first * dx) @ (hold_low + second * dlow) + (high - first * dx) @ (hold_high + second * dhigh)
        centre = gap * (ahead / (2 * len(x)) / gap) ** 3
        dx, dprice, dlow, dhigh = direction(centre - dx * dlow, centre + dx * dhigh)
        far = 0.995 * longest([(low, dx), (high, -dx), (hold_low, dlow), (hold_high, dhigh)])
        x, price = x + far * dx, price + far * dprice
        hold_low, hold_high = hold_low + far * dlow, hold_high + far * dhigh
    raise ValueError("Constrained district fit failed")


def scaled(v, n):
    v = np.asarray(v, dtype=float)
    if not np.isfinite(v).all() or v.min() < 0 or v.sum() <= 0:
        raise ValueError("Expected non-negative district counts with a positive sum")
    return v * (n / v.sum())


def household_targets(z, w, g):
    """Weak prior on household counts, without changing size shares in a cell."""
    other = []
    for field, name in [(h.HH_ADJ_100, "hh"), (h.SIZE[0], "one"), (h.SIZE[1], "two")]:
        obs = g[name].to_numpy(dtype=float)
        ok = ~np.isnan(obs)
        if not ok.any():
            continue
        current = w @ z[field].values
        previous = current.copy()
        previous[ok] = scaled(obs[ok], current[ok].sum())
        target = current + np.clip(previous - current, -CAP * current, CAP * current)
        other.append((field, target, 0.25))
    return other


def _polish(step, q, lower, upper):
    """Reduce numerical residuals without leaving the available housing bounds."""
    free = (step > lower + 1e-8) & (step < upper - 1e-8)
    if not free.any():
        return step, "none"
    residual = q.T @ step
    # A direction supported almost entirely by cells at their limits can
    # amplify round-off. Retry without those directions before the primal fit.
    for cutoff in (1e-11, 1e-6):
        fix = step.copy()
        fix[free] -= linalg.lstsq(q[free].T, residual, cond=cutoff)[0]
        if (
            (fix >= lower - 1.0e-10).all()
            and (fix <= upper + 1.0e-10).all()
            and np.linalg.norm(q.T @ fix) < np.linalg.norm(residual)
        ):
            return fix, f"{cutoff:g}"
    return step, "none"


def calibrate(z, w, prior, *, diagnostics=None):
    """Minimize squared district misses plus a penalty on squared changes per resident."""
    damping = 0.1
    cap = CAP
    mask = available(z)
    goal = scaled(prior.population, z[h.POP].sum())
    other = household_targets(z, w, prior)
    p = z.loc[mask, "private_estimate"].values
    root = np.sqrt(p)
    start = w @ z[h.POP].values
    ars = z[h.ARS].iat[0] if h.ARS in z else "unknown municipality"

    def record(path, residual):
        logger.info("District fit %s: path=%s max_abs_margin_residual=%.10g", ars, path, residual)
        if diagnostics is not None:
            diagnostics.append({"ars": str(ars), "path": path, "max_abs_margin_residual": float(residual)})

    if not len(p):
        logger.warning(
            "Skipping district population fit for %s: no eligible cells", ars
        )
        record("skipped", 0.0)
        return z.copy()
    ages = z.loc[mask, h.AGES].to_numpy(dtype=float)
    ages = np.add.reduceat(ages.reshape(-1, 2, 101), BANDS, axis=2).reshape(len(p), -1)
    housing = z.loc[mask, [*HOUSE, "children_target"]].to_numpy(dtype=float)
    a = np.column_stack([ages, housing]) / root[:, None]
    u, s, _ = linalg.svd(a, full_matrices=False)
    q = u[:, s > s[0] * 1.0e-12]
    if q.shape[1] >= len(p):
        logger.warning(
            "Skipping district population fit for %s: eligible cells=%d, independent constraints=%d",
            ars,
            len(p),
            q.shape[1],
        )
        record("skipped", 0.0)
        return z.copy()
    upper = root * np.clip(
        (z.loc[mask, "dwellings"] / z.loc[mask, h.HH_ADJ_100]).to_numpy() - 1.0, 0, cap
    )
    lower = -cap * root
    sd = np.sqrt(np.maximum(start, 1.0))
    b = (w[:, mask].multiply(root).toarray() / sd[:, None]).T
    target = (np.asarray(goal) - start) / sd
    for field, want, strength in other:
        counts = z[field].to_numpy()
        current = w @ counts
        scale = np.sqrt(strength / np.maximum(current, 1.0))
        mat = (w[:, mask].multiply(counts[mask] / root).toarray() * scale[:, None]).T
        b = np.column_stack([b, mat])
        target = np.r_[target, scale * (np.asarray(want) - current)]
    # The dual has just one parameter per independent control and per district.
    mat = np.column_stack([q, b])
    k = q.shape[1]

    def objective(lam):
        price = mat @ lam
        step = np.clip(price, lower, upper)
        value = (
            step @ (price - 0.5 * step)
            + 0.5 * damping * (lam[k:] @ lam[k:])
            - lam[k:] @ target
        )
        grad = mat.T @ step
        grad[k:] += damping * lam[k:] - target
        return value, grad

    opt = optimize.minimize(
        objective,
        np.zeros(mat.shape[1]),
        method="BFGS",
        jac=True,
        options={"gtol": 1.0e-10, "maxiter": 500},
    )
    step = np.clip(mat @ opt.x, lower, upper)
    step, path = _polish(step, q, lower, upper)
    if np.abs(opt.jac).max() >= 2.0e-5 or np.abs(a.T @ step).max() >= 1.0e-7:
        step = constrained(q, b, target, lower, upper, damping)
        path = "constrained"
    residual = np.abs(a.T @ step).max()
    record(path, residual)
    if not np.isfinite(residual) or residual >= 1.0e-6:
        raise ValueError("District fit lost a municipal margin")
    factor = np.ones(len(z))
    factor[mask] += step / root
    out = z.copy()
    out["spatial_model"] = "prior_district_shares"
    out[AGETOTAL + HH] = z[AGETOTAL + HH].mul(factor, axis=0)
    out["adult_shortfall"] = z.adult_shortfall * factor
    if (
        np.max(abs(factor - 1)) > CAP + 1.0e-8
        or (out[h.HH_ADJ_100] - out.dwellings).max() > 1.0e-7
    ):
        raise ValueError("District fit violates the housing or weight limit")
    return out


def redistribute(units, hh, zones, weights, last, site_limit=None):
    """Move only available dwelling capacity and preserve the annual total."""
    cap = CAP
    # This is the existing residual-stock rule, optionally limited for every grid cell.
    spare = np.maximum(units - hh, 0.0)
    offset = scaled(last, units.sum()) - weights @ units
    slack = np.bincount(zones, spare, minlength=len(last))
    model = np.where(slack > 0.0, np.maximum(0.0, slack + offset), 0.0)
    ratio = np.divide(model, slack, out=np.zeros_like(slack), where=slack > 0.0)
    budget = units.sum() - hh.sum()
    if budget <= 1.0e-8 or model.sum() <= 0:
        return units.copy()
    preferred = spare * ratio[zones] * (budget / model.sum())
    bound = units * cap
    lower = np.maximum(-bound, -spare)
    upper = bound
    if site_limit is not None:
        limit = np.asarray(site_limit, dtype=float)
        if limit.shape != units.shape or np.any(limit < units - 1.0e-7):
            raise ValueError("Invalid annual dwelling site limit")
        # A missing ceiling means that the site has no confirmed growth cap.
        upper = np.fmin(bound, np.maximum(limit - units, 0.0))
    desired = preferred - spare

    # Find the smallest correction in proportion to stock that restores the municipal margin.
    def clipped(value):
        return np.clip(desired - value * units, lower, upper)

    from scipy.optimize import brentq

    limit = 2.0 + np.max(
        np.divide(abs(desired), units, out=np.zeros_like(units), where=units > 1.0e-9)
    )
    x = brentq(lambda x: clipped(x).sum(), -limit, limit, xtol=1.0e-14)
    result = units + clipped(x)
    if (
        np.max(abs(result - units) - bound) >= 1.0e-8
        or abs(units.sum() - result.sum()) >= 1.0e-6
        or np.min(result - hh) < -1.0e-7
    ):
        raise ValueError("Invalid stock redistribution")
    return result


def revise(a, goal):
    """Fit subdivision totals to the independent margins with minimum moved mass.

    If a subdivision is over-represented, release the same share in each row.
    Fill only the shortages and only within that row. This is feasible even
    with structural zeros and attains half the aggregate L1 difference.
    """
    have = a.sum(0)
    if abs(have.sum() - goal.sum()) >= 1.0e-6:
        raise ValueError("Age margins disagree with annual totals")
    if not have.sum():
        return a.copy()
    goal = goal * (have.sum() / goal.sum())
    excess = np.maximum(have - goal, 0)
    deficit = np.maximum(goal - have, 0)
    if excess.sum() < 1.0e-10 or deficit.sum() < 1.0e-10:
        return a.copy()
    ratio = np.divide(excess, have, out=np.zeros_like(have), where=have > 0.0)
    loss = a * ratio
    change = loss.sum(1)[:, None] * (deficit / deficit.sum()) - loss
    v = a + change
    return v


def split(x, goal):
    """Fit either one-year ages or locally observed finer groups within a band."""
    starts = goal.index.to_numpy()
    have = np.add.reduceat(x, starts, axis=1)
    target = goal.values.astype(float)
    part = revise(have, target)
    if len(starts) == x.shape[1]:
        return part
    v = x.copy()
    for j, (lo, hi) in enumerate(zip(starts, np.r_[starts[1:], x.shape[1]])):
        use = x[:, lo:hi]
        n = have[:, j : j + 1]
        q = use.sum(axis=0)
        if not q.sum():
            q = np.ones(hi - lo)
        ratio = np.divide(use, n, out=np.tile(q / q.sum(), (len(x), 1)), where=n > 0.0)
        v[:, lo:hi] = ratio * part[:, j : j + 1]
    return v


def refine(z, controls):
    """Hold each row's sex, household status and 17 age totals constant."""
    a = z[h.AGES].to_numpy().reshape(len(z), 2, 101)
    priv = z[PRIV].to_numpy().reshape(len(z), 2, 101)
    x = np.concatenate([priv, a - priv], axis=0)
    if x.min() <= -1.0e-8:
        raise ValueError("Negative resident count")
    x = np.maximum(x, 0.0)
    y = x.copy()
    starts = controls.index.to_numpy()
    if not set(BANDS) <= set(starts):
        raise ValueError("Incomplete age bands")
    for lower, upper in zip(BANDS, np.r_[BANDS[1:], 101]):
        t = controls.loc[lower : upper - 1].copy()
        t.index = t.index - lower
        if len(t) == 1:
            continue
        for sex in range(2):
            u = x[:, sex, lower:upper]
            y[:, sex, lower:upper] = split(u, t.iloc[:, sex])
    d = z.copy()
    after = y[: len(z)] + y[len(z) :]
    d[h.AGES] = after.reshape(len(d), -1)
    d[PRIV] = y[: len(z)].reshape(len(z), -1)
    new = np.add.reduceat(after.sum(0), starts, axis=1).T
    error = np.abs(new - controls.to_numpy()).max()
    preserved = np.abs(np.add.reduceat(y - x, BANDS, axis=2)).max()
    if error >= 1.0e-6 or preserved >= 1.0e-7 or y.min() <= -1.0e-9:
        raise ValueError("Refinement lost age or household status margins")
    return d
