"""Reconcile one v8 household square with the AB90 excess and anchor limits."""

import warnings

import numpy as np
from scipy import sparse
from scipy.optimize import OptimizeWarning, linprog

from cleancensus import households as h


# noise_anchors: a published count is off by census noise of a few households. Bound and loss in households.
# The noise shifts a count by at most 4 (noise_max_shift). ASSUMPTION: the two cost values are set by hand, so that
# several small distances are cheaper than one large distance.
MAX_SHIFT = 4.0    # farthest a value may end from a published number, unless v8 is already farther
COST_STEP = 2.0    # up to this distance a household costs 1
COST_FACTOR = 4.0  # beyond it a household costs this much


_PEOPLE = h._k @ h._size
_RULES = np.vstack([_PEOPLE, h._UPPER])
_FULL = _PEOPLE + h._status[1]


def _age_facets():
    """Bound each age group's demand by filling pure households smallest first."""
    rows = []
    for pure in (h._status[2], h._status[0]):  # Under 65, then 65 and older.
        for k in h._k:
            # Each mixed household needs one of each age. Sizes below k save k-j people.
            rows.append(h._status[1] + k * pure + np.minimum(h._k - k, 0) @ h._size)
    return np.array(rows)


_AGE = _age_facets()


def _constraints(x, fixed):
    # Work in changes to preserve the original rounding residuals in all four tables.
    n = len(x)
    equal = sparse.vstack([
        sparse.kron(sparse.eye(n), h._EQUAL),
        sparse.kron(np.ones((1, n)), sparse.eye(h._COUNT)),
    ], format="csr")
    upper = sparse.kron(sparse.eye(n), np.vstack([_RULES, _AGE]), format="csr")
    capacity = -(x @ _RULES.T)
    capacity[:, 0] += fixed[:, 0]
    requirements = x @ _AGE.T
    need = requirements.reshape(n, 2, 6).max(axis=2)
    ceilings = np.maximum(need, fixed[:, 2:])
    rhs = np.column_stack([capacity.clip(min=0), np.repeat(ceilings, 6, axis=1) - requirements])

    # Independent rounding can leave more pure households than sizes. Assignment
    # stops at the last size, so actual demand is min(max(facets), full).
    limit = np.maximum(fixed[:, 2:], (x @ _FULL)[:, None])
    cases = []
    for cell, band in zip(*np.nonzero(need > limit + 1e-9)):
        rows = np.vstack([_AGE[6 * band:6 * (band + 1)], _FULL])
        cases.append((cell, rows, limit[cell, band] - rows @ x[cell]))
    return equal, upper, rhs.ravel(), cases


def _minimize(key, name, cost, equal, upper, rhs, bounds, cases):
    """Split a rounded age bound only if the relaxed optimum violates both alternatives."""
    for presolve in (True, False):
        # SciPy forwards the native HiGHS thread limit to each worker's solver.
        with warnings.catch_warnings():
            warnings.filterwarnings("ignore", category=OptimizeWarning,
                                    message="Unrecognized options detected: .*threads.*")
            sol = linprog(
                cost, A_eq=equal, b_eq=np.zeros(equal.shape[0]), A_ub=upper, b_ub=rhs,
                bounds=bounds, method="highs-ds",
                options={"threads": 1, "presolve": presolve, "primal_feasibility_tolerance": 1e-9,
                         "dual_feasibility_tolerance": 1e-9},
            )
        if sol.success:
            break
    if sol.status == 2:
        return None  # An age branch can be infeasible under an earlier objective.
    if not sol.success:
        raise RuntimeError(f"{key}: AB90/{name} status {sol.status}, {sol.message}")

    for index, (cell, rows, limits) in enumerate(cases):
        start = cell * h._COUNT
        end = start + h._COUNT
        residual = rows @ sol.x[start:end] - limits
        if min(residual[:-1].max(), residual[-1]) <= 1e-8:
            continue
        remaining = cases[:index] + cases[index + 1:]
        extra = sparse.hstack([sparse.csr_matrix((7, start)), sparse.csr_matrix(rows),
                               sparse.csr_matrix((7, len(cost) - end))], format="csr")
        best = None
        for branch in (slice(None, -1), slice(-1, None)):
            child = _minimize(
                key, name, cost, equal, sparse.vstack([upper, extra[branch]], format="csr"),
                np.r_[rhs, limits[branch]], bounds, remaining,
            )
            if child is not None and (best is None or child.fun < best.fun):
                best = child
                if best.fun <= sol.fun + 1e-9:
                    break  # Already at the lower bound of the relaxed problem.
        return best
    return sol


def _stages(x, gap, targets):
    """Minimize excess (B), anchor error (A), then total absolute change (L1)."""
    people = sparse.kron(sparse.eye(len(x)), _PEOPLE, format="csr")
    yield "B", people[gap > 0], -gap[gap > 0]
    eye = sparse.eye(x.size, format="csr")
    i, j = np.nonzero(np.isfinite(targets))
    if len(i):
        yield "A", eye[i * h._COUNT + j], targets[i, j] - x[i, j]
    yield "L1", eye, np.zeros(x.size)


def _anchor_loss(sizes, targets, noise_anchors):
    """Sum over all finite targets of the distance, or of the convex loss with noise_anchors."""
    distance = np.abs(sizes - targets)
    if noise_anchors:
        distance = np.maximum(distance, COST_FACTOR * distance - (COST_FACTOR - 1) * COST_STEP)
    return np.nansum(distance)


def _shift_bounds(x, targets):
    """Bounds of the change of each size count so that no published number ends farther than allowed.

    Only targets above zero are published numbers. Blank classes (0) and NaN stay unbounded. The unchanged
    value is always inside, also where rounding of |x - target| would exclude it.
    """
    sizes = x[:, :6]
    published = targets > 0
    reach = np.maximum(MAX_SHIFT, np.abs(sizes - targets))
    lower, upper = np.full(x.shape, -np.inf), np.full(x.shape, np.inf)
    lower[:, :6] = np.where(published, np.minimum(0., targets - reach - sizes), -np.inf)
    upper[:, :6] = np.where(published, np.maximum(0., targets + reach - sizes), np.inf)
    return lower, upper


def solve_square(key: str, x: np.ndarray, fixed: np.ndarray, targets: np.ndarray,
                 floors: np.ndarray | None = None, *, noise_anchors: bool = False,
                 gap_tolerance: float = 0.0) -> np.ndarray:
    """Adjust sorted v8 rows in household category order for a single square.

    Fixed columns are population, households, under 65 and 65+. Targets follow
    the six size classes, with NaN for entries excluded from the anchor loss.
    Floors have the shape of x, 0 <= floors <= x, and no result falls below them.
    A floor above x by rounding (at most 1e-9) counts as x.

    With noise_anchors, targets above zero are published numbers and zeros are blank classes of a published
    row. Published numbers bound the result (MAX_SHIFT), and all finite targets carry the convex loss
    (COST_STEP, COST_FACTOR) instead of the distance. The rule for the anchor limit stays the same.
    With gap_tolerance, only the persons short beyond this number per cell count as excess in stage B.
    Run in fresh workers so HiGHS initializes with one thread per process.
    """
    n = len(x)
    if not n or x.shape != (n, h._COUNT) or fixed.shape != (n, 4) or targets.shape != (n, 6):
        raise ValueError(f"{key}: expected matching household, fixed and anchor rows")
    if (not np.isfinite(x).all() or (x < 0).any() or not np.isfinite(fixed).all()
            or (fixed < 0).any() or np.isinf(targets).any() or (targets < 0).any()):
        raise ValueError(f"{key}: invalid household, resident or anchor count")
    if floors is not None and (floors.shape != x.shape or not np.isfinite(floors).all()
                               or (floors < 0).any() or (floors > x + 1e-9).any()):
        raise ValueError(f"{key}: invalid floor")
    if not 0 <= gap_tolerance < np.inf:
        raise ValueError(f"{key}: invalid gap tolerance {gap_tolerance}")
    gap = x @ _PEOPLE - fixed[:, 0] - gap_tolerance
    b0 = np.maximum(0., gap).sum()
    if n == 1 or b0 == 0:
        return x

    equal, upper, rhs, cases = _constraints(x, fixed)
    if floors is None:
        kept, lower = 0., -x
    else:
        # A floor above x by rounding counts as x, or the fixed totals leave no solution.
        kept = np.minimum(floors, x)
        lower = kept - x
    highest = np.full(x.shape, np.inf)
    if noise_anchors:
        nearest, highest = _shift_bounds(x, targets)
        lower = np.maximum(lower, nearest)
    bounds = np.column_stack([lower.ravel(), highest.ravel()])
    a_limit = _anchor_loss(x[:, :6], targets, noise_anchors)
    for name, rows, offset in _stages(x, gap, targets):
        # Add one slack per loss term. Only excess is one-sided.
        count = len(offset)
        padded = sparse.hstack([rows, sparse.csr_matrix((count, upper.shape[1] - x.size))])
        slack = -sparse.eye(count)
        block = [[upper, None], [padded, slack]]
        rhs = np.r_[rhs, offset]
        if name != "B":
            block.append([-padded, slack])
            rhs = np.r_[rhs, -offset]
        if name == "A" and noise_anchors:
            # The steeper part of the convex loss, on the same slack: COST_FACTOR * distance - reserve.
            reserve = (COST_FACTOR - 1) * COST_STEP
            block += [[COST_FACTOR * padded, slack], [-COST_FACTOR * padded, slack]]
            rhs = np.r_[rhs, COST_FACTOR * offset + reserve, -COST_FACTOR * offset + reserve]
        upper = sparse.bmat(block, format="csr")
        equal = sparse.hstack([equal, sparse.csr_matrix((equal.shape[0], count))], format="csr")
        cost = np.r_[np.zeros(len(bounds)), np.ones(count)]
        bounds = np.vstack([bounds, np.tile([0., np.inf], (count, 1))])
        sol = _minimize(key, name, cost, equal, upper, rhs, bounds, cases)
        if sol is None or not np.isfinite(sol.fun):
            raise RuntimeError(f"{key}: AB90/{name} missing finite optimum")
        if name == "L1":
            break
        if name == "B":
            b_limit = b0 - 0.90 * (b0 - sol.fun)
            # Floors can leave almost nothing to move. B then gains a few 1e-9 through the solver
            # tolerance alone, and without a reserve the later stages may find no solution.
            cap = b_limit if floors is None else max(b_limit, sol.fun + 1e-7)
        else:
            # Keep v8 anchor error unless the excess quota forces a deterioration.
            cap = sol.fun + 1e-7 if sol.fun > a_limit else a_limit
            a_limit = max(a_limit, sol.fun)
        upper = sparse.vstack([upper, sparse.csr_matrix(cost)], format="csr")
        rhs = np.r_[rhs, cap]

    result = x + sol.x[:x.size].reshape(x.shape)
    margin = (result - kept).min()
    if not np.isfinite(result).all() or margin < -1e-7:
        raise RuntimeError(f"{key}: AB90 invalid counts, lowest margin to the floor {margin}")
    result = np.maximum(kept, result)
    # Check the returned counts, not the LP slacks. The 1e-7 reserve is part of the tolerance.
    excess = np.maximum(0., result @ _PEOPLE - fixed[:, 0] - gap_tolerance).sum()
    anchor_error = _anchor_loss(result[:, :6], targets, noise_anchors)
    if excess > b_limit + 1e-6:
        raise RuntimeError(f"{key}: AB90/B excess {excess} exceeds limit {b_limit}")
    if anchor_error > a_limit + 1e-6:
        raise RuntimeError(f"{key}: AB90/A anchor error {anchor_error} exceeds limit {a_limit}")
    return result
