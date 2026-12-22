"""Integer household targets and spatially cross-fitted block selection for G/H."""
from __future__ import annotations

import numpy as np
from scipy.optimize import LinearConstraint, milp


def size_target(target, persons, hist, cap):
    """Minimize L1 over counts of 1, 2, ..., 6+ households in one cell.

    Hist[k] is the number of households with k employed members. At least
    as many households must fit k people as have k or more workers. The
    open class allows any integer total from six to cap per household.
    """
    hist = np.asarray(hist)
    target = np.asarray(target, float)
    if (hist.shape != (7,) or target.shape != (6,) or not np.isfinite(target).all()
            or np.any(target < 0) or np.any(hist < 0) or np.any(hist % 1) or cap not in (6, 8)
            or persons % 1 or persons < hist @ np.maximum(1, np.arange(7)) or persons > cap*hist.sum()):
        raise ValueError("Invalid or infeasible cell controls")
    low = np.arange(1, 7)
    high = low.copy()
    high[-1] = cap
    jobs = hist[::-1].cumsum()[:5][::-1]
    quota = hist.sum()

    def fits(x):
        return (x.sum() == quota and x @ low <= persons <= x @ high
                and (x[::-1].cumsum()[:5][::-1] >= jobs).all())

    nearest = np.rint(target).astype(int)
    if fits(nearest):
        return nearest
    coeff = np.vstack([np.ones(6), low, high, np.triu(np.ones((6, 6)))[1:]])
    eye = np.eye(6)
    mat = np.block([[coeff, np.zeros_like(coeff)], [eye, -eye], [-eye, -eye]])
    lower = np.r_[quota, -np.inf, persons, jobs, np.full(12, -np.inf)]
    upper = np.r_[quota, persons, np.full(6, np.inf), target, -target]
    cost = np.repeat([0, 1], 6)
    sol = milp(cost, integrality=1-cost, constraints=LinearConstraint(mat, lower, upper),
               # The sparse 46-person regression is suboptimal with HiGHS presolve.
               options={"mip_rel_gap": 0., "presolve": False})
    if not sol.success:
        raise RuntimeError(sol.message)
    x = sol.x[:6].round().astype(int)
    if not fits(x) or abs(np.abs(x-target).sum()-sol.fun) > 1e-5:
        raise RuntimeError("Invalid integer solution")
    return x


def solve_block(x, jobs, cut, goal, limit):
    """Reassign any number of whole households between two cells in one square.

    A variable counts occurrences of a signature in the first cell. Conservation
    gives the remainder to the second. Employment *counts* per band and the
    histogram of workers per household are exact, as are both populations.
    """
    from ortools.sat.python import cp_model

    original = np.arange(len(x)) < cut
    if (not 0 < cut < len(x) or len(jobs) != len(x) or goal.shape != (2, 33)
            or not np.isfinite(goal).all() or (jobs < 0).any() or (jobs.sum(axis=1) > x[:, 0]).any()):
        raise ValueError("Invalid block")
    raw = np.column_stack([x, jobs]).astype(np.int64)
    kinds, inverse, count = np.unique(raw, axis=0, return_inverse=True, return_counts=True)
    inverse = inverse.ravel()
    initial = np.bincount(inverse[:cut], minlength=len(count))
    model = cp_model.CpModel()
    assign = [model.new_int_var(0, int(n), "") for n in count]
    for var, prev in zip(assign, initial):
        model.add_hint(var, int(prev))

    def expression(col):
        ix = np.flatnonzero(col)
        return cp_model.LinearExpr.weighted_sum([assign[i] for i in ix], col[ix].tolist())

    model.add(sum(assign) == cut)
    workers = kinds[:, 33:].sum(axis=1)
    constraints = np.column_stack([kinds[:, 0], kinds[:, 33:],
                                   workers[:, None] == np.unique(workers)[1:]])
    for col in constraints.T:
        if np.any(col):
            model.add(expression(col) == int(initial @ col))

    scale = 10000
    total = x.sum(axis=0)
    baseline = np.stack([x[:cut].sum(axis=0), x[cut:].sum(axis=0)])
    rounded = np.rint(goal*scale).astype(np.int64)
    weighted = []
    for sl, weight in ((slice(1, 7), 40), (slice(13, 33), 5), (slice(7, 13), 1)):
        loss = []
        bound = 0
        for k in range(sl.start, sl.stop):
            if not total[k]:
                continue
            value = expression(kinds[:, k])
            for side, part in enumerate((value, int(total[k])-value)):
                t = int(rounded[side, k])
                d = model.new_int_var(0, int(total[k])*scale+abs(t), "")
                model.add(d >= part*scale - t)
                model.add(d >= t - part*scale)
                # The chord between adjacent integer counts tightens the LP
                # relaxation without excluding any integer allocation.
                whole, rem = divmod(t, scale)
                if rem:
                    model.add(d >= (scale-2*rem)*(part-whole)+rem)
                error = abs(int(baseline[side, k])*scale-t)
                model.add_hint(d, error)
                loss.append(d)
                bound += error
        if weight > 1:
            model.add(sum(loss) <= bound)
        weighted.append(weight * sum(loss))
    model.minimize(sum(weighted))
    solver = cp_model.CpSolver()
    solver.parameters.num_search_workers = 1
    solver.parameters.max_deterministic_time = limit
    solver.parameters.random_seed = 1234
    solver.parameters.cp_model_presolve = False
    status = solver.solve(model)
    if status == cp_model.UNKNOWN:
        return original, "UNKNOWN", 0.
    if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        raise RuntimeError(f"Unexpected CP-SAT status {solver.status_name(status)}")
    desired = np.array([solver.value(var) for var in assign])
    left = original.copy()
    for i in np.flatnonzero(initial != desired):
        # Prefer existing occupants to avoid unnecessary movement among duplicates.
        left[inverse == i] = np.arange(count[i]) < desired[i]
    actual = np.stack([x[left].sum(axis=0), x[~left].sum(axis=0)])
    improvement = np.abs(baseline-goal) - np.abs(actual-goal)
    gain = float(improvement[:, 1:7].sum())
    # Check unrounded losses, even when tied at the internal solver precision.
    if gain <= 1e-8 or improvement[:, 13:].sum() < -1e-9:
        return original, solver.status_name(status), 0.
    if (left.sum() != cut or actual[0, 0] != baseline[0, 0]
            or not np.array_equal(jobs[left].sum(axis=0), jobs[:cut].sum(axis=0))
            or not np.array_equal(np.sort(jobs[left].sum(axis=1)), np.sort(jobs[:cut].sum(axis=1)))):
        raise RuntimeError("Protected block margin drift")
    return left, solver.status_name(status), gain


def select_pairs(a, b, scores, budget):
    """Use a deterministic maximal matching up to a common number of CP calls."""
    used = set()
    selected = []
    for k in np.argsort(-scores, kind="stable"):
        if len(selected) >= budget:
            break
        if a[k] not in used and b[k] not in used:
            used.update([a[k], b[k]])
            selected.append(k)
    return np.asarray(selected, dtype=int)


def predict_gains(features, groups, tried, gains, seed):
    """Cross-fit regressors on G trials outside each test square's fold."""
    from sklearn.ensemble import ExtraTreesRegressor

    unique, code = np.unique(groups, return_inverse=True)
    if len(unique) < 2:
        raise ValueError("Need at least two training and evaluation areas")
    folds = min(5, len(unique))
    fold = np.random.default_rng(seed).permutation(len(unique))[code.ravel()] % folds
    pred = np.zeros(len(groups))
    for k in range(folds):
        train = fold[tried] != k
        if not train.any():
            raise ValueError("No independent training examples")
        model = ExtraTreesRegressor(n_estimators=64, min_samples_leaf=4, max_features=.8,
                                    n_jobs=1, random_state=seed+k)
        model.fit(features[tried[train]], gains[train])
        pred[fold == k] = model.predict(features[fold == k])
    return pred, fold


def size_exchange_room(held, target, a, b):
    """Best reciprocal 2-for-2 size change before imposing roster constraints.

    The 6+ class counts as six only for this ranking heuristic. CP-SAT always
    uses actual person counts and may move any number of households.
    """
    u, v = np.triu_indices(6)
    mixes = np.eye(6)[u]+np.eye(6)[v]
    sizes = u+v
    best = np.zeros(len(a))
    loss = np.abs(held-target).sum(axis=1)
    for i, j in zip(*np.nonzero(np.triu(sizes[:, None] == sizes[None, :], k=1))):
        diff = mixes[j]-mixes[i]
        forward = loss - np.abs(held+diff-target).sum(axis=1)
        backward = loss - np.abs(held-diff-target).sum(axis=1)
        forward[(held < mixes[i]).any(axis=1)] = -np.inf
        backward[(held < mixes[j]).any(axis=1)] = -np.inf
        best = np.maximum(best, np.maximum(forward[a]+backward[b], backward[a]+forward[b]))
    return best


def pair_features(current, goal, optimum, hist, km):
    """Build features using only F and controls, before seeing any trial results."""
    size = current[:, 1:7]
    slack = size - optimum
    loss = np.abs(size-goal[:, 1:7]).sum(axis=1)
    room = np.maximum(0., loss - np.abs(optimum-goal[:, 1:7]).sum(axis=1))
    age = current[:, 13:] - goal[:, 13:]
    households = size.sum(axis=1)
    pairs = []
    for group in np.unique(km):
        cells = np.flatnonzero((km == group) & (households > 0))
        i, j = np.triu_indices(len(cells), 1)
        pairs.append((cells[i], cells[j]))
    a, b = [np.concatenate(sides) for sides in zip(*pairs)]
    valid = ((room[a] > 1e-6) | (room[b] > 1e-6)) & (households[a] > 1) & (households[b] > 1)
    a, b = a[valid], b[valid]
    offset = np.abs(slack).sum(axis=1)
    shared = (offset[a]+offset[b]-np.abs(slack[a]+slack[b]).sum(axis=1)) / 2
    age_error = np.abs(age).sum(axis=1)
    age_shared = (age_error[a]+age_error[b]-np.abs(age[a]+age[b]).sum(axis=1)) / 2
    # The reference policy prioritizes MILP headroom and reciprocal size deficits.
    potential = size_exchange_room(size, goal[:, 1:7], a, b)
    priority = potential + .08*(room[a]+room[b]+shared)
    features = [priority, potential, shared, age_shared, np.minimum(hist[a], hist[b]).sum(axis=1),
                np.minimum(size[a], size[b]).sum(axis=1)]
    for v in (room, households, loss, age_error, offset, current[:, 0], hist[:, 0], hist[:, 1],
              size[:, 0], size[:, 1], size[:, 3:].sum(axis=1)):
        features.extend([np.minimum(v[a], v[b]), np.maximum(v[a], v[b])])
    return a, b, np.column_stack(features)


def optimize(x, jobs, cell, km, goal, optimum, hist, seed, workers, limit):
    """Compare two policies from the same frozen F assignment with disjoint pairs."""
    from concurrent.futures import ThreadPoolExecutor
    import time

    start = time.perf_counter()
    current = np.zeros_like(goal)
    np.add.at(current, cell, x)
    a, b, features = pair_features(current, goal, optimum, hist, km)
    active = (np.abs(current[:, 1:7]-goal[:, 1:7]).sum(axis=1)
              - np.abs(optimum-goal[:, 1:7]).sum(axis=1)) > 1e-6
    groups = km[a]
    blocks = [np.flatnonzero(groups == k) for k in np.unique(groups)]
    slots = np.argsort(cell, kind="stable")
    positions = np.split(slots, np.cumsum(np.bincount(cell, minlength=len(goal)))[:-1])

    def choose(scores):
        selected = []
        for ix in blocks:
            cells = np.unique(np.r_[a[ix], b[ix]])
            # A disjoint pair can use up to two cells with positive headroom.
            # Even a greedy matching must reach this cap, regardless of score.
            budget = min(max(1, len(cells)//3), (int(active[cells].sum())+1)//2)
            selected.extend(ix[select_pairs(a[ix], b[ix], scores[ix], budget)])
        return np.asarray(selected, dtype=int)

    def trial(k):
        left, right = positions[a[k]], positions[b[k]]
        ix = np.concatenate([left, right])
        t = time.perf_counter()
        side, status, gain = solve_block(x[ix], jobs[ix], len(left), goal[[a[k], b[k]]], limit)
        return ix, side, status, gain, time.perf_counter()-t

    def apply(chosen):
        updated = cell.copy()
        changed = 0
        for k in chosen:
            ix, side, _, gain, _ = solved[k]
            if gain > 0:
                updated[ix] = np.where(side, a[k], b[k])
                changed += 1
        return updated, changed

    if len(blocks) < 2:
        raise ValueError("Need multiple independent squares for H")
    chosen_g = choose(features[:, 0])
    stats = {"eligible_pairs": len(a), "areas": len(blocks), "workers": workers,
             "deterministic_limit": limit, "feature_seconds": time.perf_counter()-start}
    with ThreadPoolExecutor(max_workers=workers) as executor:
        t = time.perf_counter()
        solved = dict(zip(chosen_g, executor.map(trial, chosen_g)))
        result_g, stats["G_improved"] = apply(chosen_g)
        stats["G_seconds"] = time.perf_counter()-t
        t = time.perf_counter()
        labels = np.array([solved[k][3] for k in chosen_g])
        pred, fold = predict_gains(features, groups, chosen_g, labels, seed)
        chosen_h = choose(pred)
        np.testing.assert_array_equal(np.bincount(groups[chosen_g]), np.bincount(groups[chosen_h]))
        stats["training_selection_seconds"] = time.perf_counter()-t
        missing = [k for k in chosen_h if k not in solved]
        t = time.perf_counter()
        solved.update(zip(missing, executor.map(trial, missing)))
        result_h, stats["H_improved"] = apply(chosen_h)
        stats["H_extra_seconds"] = time.perf_counter()-t
    stats["attempts_each"] = len(chosen_g)
    stats["common"] = len(chosen_g)-len(missing)
    records = []
    for policy, chosen in (("G", chosen_g), ("H", chosen_h)):
        for k in chosen:
            ix, _, status, gain, seconds = solved[k]
            records.append(dict(arm=policy, left=int(a[k]), right=int(b[k]), fold=int(fold[k]),
                                square=int(groups[k]), households=len(ix), priority=float(features[k, 0]),
                                predicted=float(pred[k]), gain=gain, status=status, seconds=seconds))
    return {"G": result_g, "H": result_h}, records, stats
