"""Reconcile 65+ household status with sizes, private ages and children.

Only status counts move. Try each 1 km / municipality intersection first.
"""

from functools import lru_cache
import warnings

import numpy as np
from scipy import sparse
from scipy.optimize import OptimizeWarning, linprog

from . import households as h


@lru_cache(None)
def matrix(lengths):
    # For each senior count the endpoints span all intermediate minor counts.
    cols = []
    m = len(lengths)
    for j, n in enumerate(lengths):
        for senior in range(n + 1):
            bound = min(n - 1, n - senior)
            for young in sorted(set([0, 1, bound]) if bound > 0 else {0}):
                v = [0.0] * (m + 6)
                v[j] = 1.0
                v[m : m + 3] = [senior, young, int(young > 0)]
                v[m + 3 :] = [int(senior == n), int(0 < senior < n), int(senior == 0)]
                cols.append(v)
    original = np.array(cols).T
    # Only the three mutually exclusive senior-status counts may be relaxed.
    ext = np.zeros((len(original), 6))
    ext[-3:, :3] = np.eye(3)
    ext[-3:, 3:] = -np.eye(3)
    objective = np.r_[np.zeros(original.shape[1]), np.full(6, 0.5)]
    return np.column_stack([original, ext]), objective


def equations(row):
    counts = list(row[:5])
    sizes = [1, 2, 3, 4, 5]
    if row[5] > 1.0e-10:
        avg = max(6.0, row[6] / row[5])
        lo = int(avg)
        frac = avg - lo
        sizes.extend([lo, lo + 1])
        counts.extend([row[5] * (1 - frac), row[5] * frac])
    a, c = matrix(tuple(sizes))
    goal = np.array([*counts, *row[7:]])
    if not np.isfinite(goal).all() or goal.min() <= -1.0e-7:
        raise ValueError("Invalid household counts")
    goal = goal.clip(0.0)
    return a, c, goal


def _minimize(cost, matrix, goal):
    # HiGHS shares a scheduler within a process. Match the census household solver.
    options = {
        "threads": 1,
        "primal_feasibility_tolerance": 1.0e-8,
        "dual_feasibility_tolerance": 1.0e-8,
    }
    with warnings.catch_warnings():
        warnings.filterwarnings(
            "ignore",
            category=OptimizeWarning,
            message="Unrecognized options detected: .*threads.*",
        )
        result = linprog(cost, A_eq=matrix, b_eq=goal, options=options)
    if result.status == 4 and "HiGHS Status 0: Not Set" in result.message:
        # A previous caller may already have initialized the default scheduler.
        del options["threads"]
        return linprog(cost, A_eq=matrix, b_eq=goal, options=options)
    return result


def solve(row):
    a, c, goal = equations(row)
    r = _minimize(c, a, goal)
    if not r.success:
        raise ValueError(f"Incompatible ages and household sizes: {r.message}")
    error = np.abs(a @ r.x - goal).max()
    if error >= 1.0e-6 or r.x.min() <= -1.0e-7:
        raise ValueError("Unreliable household solution")
    return r.fun


def fit(data):
    items = [equations(row) for row in data]
    matrices, obj, right = zip(*items)
    whole = sparse.block_diag(matrices, format="csr")
    totals = [sparse.csr_matrix(a[-3:, :-6]) for a in matrices]
    agg = sparse.hstack([sparse.hstack([a, sparse.csr_matrix((3, 6))]) for a in totals])
    target = np.sum(data[:, -3:], axis=0)
    # The third class follows from the fixed household totals and the other two.
    a = sparse.vstack([whole, agg.tocsr()[:2]], format="csr")
    goal = np.concatenate([*right, target[:2]])
    result = _minimize(np.concatenate(obj), a, goal)
    if result.status == 2:
        return None
    if not result.success or np.abs(a @ result.x - goal).max() >= 1.0e-6:
        raise ValueError(f"Unreliable joint fit: {result.message}")
    ix = np.cumsum([len(x) for x in obj])
    steps = np.array([result.x[i - 3 : i] - result.x[i - 6 : i - 3] for i in ix])
    return steps


def balance(v, children):
    """Return feasible senior counts by control unit and the number of initial conflicts."""
    y = v[["ars", "parent", "resolution", "households"]].copy()
    y["minors"] = v.private_estimate - v.adults
    y["seniors"] = v[
        [
            f"private_{sex}_{k}"
            for sex in ("male", "female")
            for k in ("65_69", "70_74", "75_79", "80_100")
        ]
    ].sum(1)
    y["children"] = children
    names = ["hh_1", "hh_2", "hh_3", "hh_4", "hh_5", "hh_6plus", "size_6plus_members"]
    data = np.c_[
        v[names].values, y[["seniors", "minors", "children"]].values, v[h.SENIOR].values
    ]
    if not np.isfinite(data).all() or data.min() < -1.0e-7:
        raise ValueError("Invalid senior status inputs")
    mask = np.array([solve(row) > 1.0e-6 for row in data])
    towns = y.ars.values
    delta = np.zeros((len(data), 3))
    stages = np.full(len(y), "kept", dtype=object)
    rest = np.zeros(len(y), bool)
    for (_, parent), idx in y.groupby(["ars", "parent"]).indices.items():
        if not mask[idx].any():
            continue
        pos = idx[y.households.to_numpy()[idx] > 1.0e-7]
        z = fit(data[pos])
        if z is None:
            rest[pos] = True
        else:
            delta[pos] = z
            stages[pos] = "km"
    # Pool only the problematic groups of the same town, then try the largest unmodified units there.
    for ars in np.unique(towns[rest]):
        active = np.flatnonzero(rest & (towns == ars))
        reserve = np.flatnonzero(
            (~rest)
            & (towns == ars)
            & (stages == "kept")
            & (y.households.to_numpy() > 1.0e-7)
        )
        reserve = reserve[np.argsort(-data[reserve, :6].sum(1))]
        for limit in sorted(set([0, min(10, len(reserve)), len(reserve)])):
            idx = np.r_[active, reserve[:limit]]
            z = fit(data[idx])
            if z is None:
                continue
            delta[idx] = z
            stages[idx] = "municipal"
            rest[active] = False
            break
        if rest[active].any():
            # Release the km quotas only if needed for a feasible municipal solution.
            ii = np.flatnonzero((towns == ars) & (y.households.to_numpy() > 1.0e-7))
            z = fit(data[ii])
            if z is not None:
                delta[ii] = z
                rest[active] = False
                stages[ii] = "municipal"

    shifted = np.maximum(data[:, -3:] + delta, 0.0)
    out = v[h.SENIOR].copy()
    out[:] = shifted
    if (
        rest.any()
        or (out.sum(1) - v.households).abs().max() >= 1.0e-6
        or (out - v[h.SENIOR]).groupby(v.ars).sum().abs().to_numpy().max() >= 1.0e-6
    ):
        raise ValueError("Cannot preserve municipal senior counts")
    for idx in np.flatnonzero(mask | (np.abs(delta).max(1) > 1.0e-8)):
        if solve(np.r_[data[idx, :-3], shifted[idx]]) > 1.0e-6:
            raise ValueError(f"Incompatible senior counts for {v.index[idx]}")
    return out, int(mask.sum())
