"""Group supervision and graph attention for the time-limited H+ search."""
from __future__ import annotations

import time
from concurrent.futures import ThreadPoolExecutor

import numpy as np
from tools.variant_hplus import packet_keys, schedule, search


def graph(stock, target, hist, workers):
    """Project typed cell-category-cell paths to directed message channels.

    An excess in one cell sends mass to cells with a deficit in the same
    category. Worker counts are protected, so those paths encode overlap.
    Only aggregate data of a single square enter this projection.
    """
    residual = stock-target
    counts = stock[:, 1:7].sum(axis=1, keepdims=True)
    nodes = [np.log1p(counts), np.log1p(stock[:, :1]), np.arcsinh(residual[:, 1:7]),
             np.log1p(stock[:, 1:7]), np.log1p(hist), np.log1p(workers)]
    channels = []
    for sl in (slice(1, 7), slice(7, 10), slice(10, 13), slice(13, 33)):
        delta = residual[:, sl]
        supply = np.maximum(delta, 0)
        demand = np.maximum(-delta, 0)
        flow = np.log1p(demand @ supply.T)
        channels.extend([flow, flow.T])
        nodes.append(np.log1p(np.abs(delta).sum(axis=1, keepdims=True)))
    for values in (stock[:, 1:7], hist, workers):
        overlap = np.minimum(values[:, None], values[None, :]).sum(axis=2)
        channels.append(np.log1p(overlap))
    return np.column_stack(nodes), np.stack(channels, axis=2)


def initialize(x, edges, seed):
    """Eight hidden channels, two cell projections and one edge projection."""
    width = 8
    rows = 2*x.shape[-1] + edges.shape[-1] + 3
    return np.random.default_rng(seed).normal(0., .12, rows*width+1)


def forward(params, x, edges):
    """One edge-conditioned GATv2-style layer over each induced subgraph."""
    n = x.shape[1]
    if n < 2:
        raise ValueError("Attention requires a neighbor")
    d = x.shape[-1]
    w = params[:-1].reshape(-1, 8)
    query, key = x @ w[:d], x @ w[d:2*d]
    hidden = np.tanh(query[:, :, None] + key[:, None] + edges @ w[2*d:-3] + w[-3])
    logits = hidden @ w[-2]
    diag = np.arange(n)
    logits[:, diag, diag] = -np.inf
    att = np.exp(logits-logits.max(axis=2, keepdims=True))
    att /= att.sum(axis=2, keepdims=True)
    value = hidden @ w[-1]
    messages = (att*value).sum(axis=2)
    return params[-1]+messages.mean(axis=1), att, hidden, value, messages


def predict(params, x, edges):
    return forward(params, x, edges)[:2]


def objective(params, x, edges, y):
    """Differentiate the group loss through both values and attention weights."""
    pred, att, hidden, value, messages = forward(params, x, edges)
    err = pred-y
    loss = np.mean(err**2)/2
    w = params[:-1].reshape(-1, 8)
    d = x.shape[-1]
    dv = att * (err[:, None, None] / (len(x)*x.shape[1]))
    dl = dv * (value-messages[:, :, None])
    dh = (dv[..., None]*w[-1] + dl[..., None]*w[-2]) * (1.-hidden**2)
    grad = np.empty_like(w)
    grad[:d] = np.einsum("bid,bih->dh", x, dh.sum(axis=2))
    grad[d:2*d] = np.einsum("bjd,bjh->dh", x, dh.sum(axis=1))
    grad[2*d:-3] = edges.reshape(-1, edges.shape[-1]).T @ dh.reshape(-1, 8)
    grad[-3] = dh.sum(axis=(0, 1, 2))
    grad[-2] = dl.ravel() @ hidden.reshape(-1, 8)
    grad[-1] = dv.ravel() @ hidden.reshape(-1, 8)
    return loss, np.r_[grad.ravel(), err.mean()]


def fit(x, edges, y, seed):
    """Fit the small graph model with Adam on log-transformed group gains."""
    w = initialize(x, edges, seed)
    rng = np.random.default_rng(seed)
    m, v = np.zeros_like(w), np.zeros_like(w)
    for step in range(1, 81):
        idx = rng.integers(len(y), size=min(48, len(y)))
        _, grad = objective(w, x[idx], edges[idx], y[idx])
        m = .9*m+.1*grad
        v = .999*v+.001*grad**2
        w -= .015 * (m/(1.-.9**step)) / (np.sqrt(v/(1.-.999**step))+1.e-8)
    if not np.isfinite(w).all():
        raise ValueError("Non-finite graph weights")
    return w


def crossfit(x, edges, gains, areas, seed):
    """Assign entire squares to folds before fitting each model from scratch."""
    unique, ix = np.unique(areas, return_inverse=True)
    if len(unique) < 3 or not np.isfinite(gains).all() or (gains < 0).any():
        raise ValueError("Need valid gains in at least three squares")
    fold = np.random.default_rng(seed).permutation(len(unique))[ix.ravel()] % 3
    out = np.empty(len(gains))
    models = []
    for k in range(3):
        train = fold != k
        w = fit(x[train], edges[train], np.log1p(gains[train]), seed+k)
        models.append(w)
        out[~train] = predict(w, x[~train], edges[~train])[0]
    return np.maximum(0., np.expm1(out)), fold, models


class Square:
    """Fixed roster in the slot order of the H assignment."""

    def __init__(self, k, cs, pos, quota, x, codes, keys, goal, hist, workers):
        self.k, self.cs, self.pos = int(k), cs, pos
        self.x, self.codes, self.keys = x[pos], codes[pos], keys[pos]
        self.goal = goal[cs]
        self.offset = np.r_[0, np.cumsum(quota[cs])]
        self.stock = np.add.reduceat(self.x, self.offset[:-1], axis=0)
        self.hist, self.workers = hist[cs], workers[cs]
        self.initial = np.arange(len(pos))
        self.weights = np.repeat([0., 6., .1, 1.], [1, 6, 6, 20])

    def loss(self, order):
        actual = np.add.reduceat(self.x[order], self.offset[:-1], axis=0)
        return float(np.abs(actual-self.goal).sum(axis=0) @ self.weights)

    def trial(self, ids, seed):
        """Measure the size gain of a whole random group starting from H."""
        pieces = [self.initial[self.offset[i]:self.offset[i+1]] for i in ids]
        pos = np.concatenate(pieces)
        offset = np.r_[0, np.cumsum([len(p) for p in pieces])]
        target = self.goal[ids]
        groups = np.zeros((3, len(ids)), dtype=np.int64)
        take, _ = search(self.x[pos], self.keys[pos], offset, target, groups,
                         seed, self.codes[pos], 10.)
        before = self.stock[ids, 1:7]
        after = np.add.reduceat(self.x[pos[take], 1:7], offset[:-1], axis=0)
        goal = target[:, 1:7]
        gain = np.abs(before-goal).sum()-np.abs(after-goal).sum()
        if gain < -1.e-7:
            raise AssertionError("Training trial lost size accuracy")
        return max(0., float(gain))


def squares(x, jobs, cell, km, goal, hist):
    """Prepare identical inputs for every method, with no proposal scores."""
    if (goal.shape != (len(km), 33) or x.shape != (len(cell), 33)
            or not np.isfinite(goal).all() or not np.isfinite(x).all()
            or (cell < 0).any() or (cell >= len(km)).any() or (km < 0).any()):
        raise ValueError("Invalid spatial or household inputs")
    quota = np.bincount(cell, minlength=len(goal))
    np.testing.assert_array_equal(quota, hist.sum(axis=1))
    keys = packet_keys(x[:, 0], jobs)
    codes = np.unique(jobs, axis=0, return_inverse=True)[1].ravel()
    workers = np.zeros((len(goal), jobs.shape[1]), dtype=np.int64)
    np.add.at(workers, cell, jobs)
    by_square = km[cell]
    occupied, volumes = np.unique(by_square, return_counts=True)
    parts = []
    for k in occupied[np.argsort(-volumes)]:
        cs = np.flatnonzero((km == k) & (quota > 0))
        pos = np.flatnonzero(by_square == k)
        pos = pos[np.argsort(cell[pos], kind="stable")]
        parts.append(Square(k, cs, pos, quota, x, codes, keys, goal, hist, workers))
    return parts


def graph_prior(parts, seed, pool):
    """Obtain spatially out-of-fold graph affinities from group outcomes."""
    def sample(part):
        nodes, edges = graph(part.stock, part.goal, part.hist, part.workers)
        rng = np.random.default_rng(seed+part.k)
        n = len(nodes)
        trials = []
        for i in range(3):
            groups = rng.permutation(n)[:n//8*8].reshape(-1, 8)
            for ids in groups:
                value = part.trial(ids, int(rng.integers(2**31)))
                trials.append((nodes[ids], edges[ids[:, None], ids], value, part.k, part.cs[ids]))
        return nodes, edges, trials

    data = list(pool.map(sample, parts))
    trials = [t for _, _, rows in data for t in rows]
    if not trials:
        raise ValueError("No complete graph training groups")
    x, e, y, area, members = [np.stack(column) for column in zip(*trials)]
    pred, fold, models = crossfit(x, e, y, area, seed)
    by_square = dict(zip(area, fold))
    scores = []
    for part, (nodes, edges, _) in zip(parts, data):
        if len(nodes) < 8:
            # No training group, and every H+ pass contains the full square.
            scores.append(None)
            continue
        model = models[by_square[part.k]]
        _, att = predict(model, nodes[None], edges[None])
        scores.append(np.log1p((att[0]+att[0].T)*(.5*(len(nodes)-1))))
    log = [dict(square=int(s), fold=int(k), gain=float(g), predicted=float(p),
                **{f"cell{i}": int(c) for i, c in enumerate(ids)})
           for s, k, g, p, ids in zip(area, fold, y, pred, members)]
    return scores, log


def keep(current, candidate, finished, deadline):
    """Apply the same admissibility cut to every method and every square."""
    if finished <= deadline and candidate[1] < current[1]-1.e-7:
        return candidate
    return current


def warmup():
    """Compile the shared Numba kernel on an artificial two-cell example."""
    x = np.zeros((2, 33), dtype=np.int64)
    x[:, [0, 1, 9, 10, 13]] = 1
    search(x, np.ones(2, dtype=np.int64), np.arange(3), x.astype(float),
           np.zeros((1, 2), dtype=np.int64), 1, np.zeros(2, dtype=np.int64), 10.)


def wave_size(wave, remaining):
    """Keep full H+ passes when possible, but shorten work near the cutoff."""
    desired = 96 if wave < 2 else (48 if wave == 2 else 16)
    for seconds, cap in ((16., 96), (8., 48), (3., 16), (1., 8), (.35, 4)):
        if remaining >= seconds:
            return min(desired, cap)
    return 1


def race(parts, cell, arm, learned, seed, workers, budget):
    """One timed arm from H, including the complete label/fit/inference cost.

    Each wave uses one immutable start per square. A late task can drain,
    but its proposal cannot enter the returned mapping.
    """
    if arm not in ("Random", "Ensemble", "HplusTime", "M") or budget <= 0:
        raise ValueError("Invalid algorithm or time limit")
    clock = time.perf_counter
    started = clock()
    deadline = started+budget
    best = [(p.initial, p.loss(p.initial)) for p in parts]
    log = []
    stats = dict(arm=arm, budget=budget, workers=workers, last_accepted=0., completed=0,
                 late=0, guided=0, updates=0, epochs=0, waves=0)
    covered = set()
    guided_squares = set()
    with ThreadPoolExecutor(max_workers=workers) as pool:
        if clock() >= deadline:
            raise TimeoutError("Insufficient time before training")
        if arm == "M":
            scores, log = graph_prior(parts, seed, pool)
        elif arm == "Random":
            scores = [None]*len(parts)
        else:
            scores = learned(parts)
        stats["setup"] = clock()-started
        if clock() >= deadline:
            raise TimeoutError("Model training exhausted the search budget")
        while clock() < deadline:
            wave = stats["waves"]
            refine = wave >= 2
            guided = arm == "Ensemble" or (arm in ("HplusTime", "M") and wave != 0)
            epochs = wave_size(wave, deadline-clock())

            def solve(i):
                part = parts[i]
                if clock() >= deadline:
                    return None
                base = best[i][0] if refine else part.initial
                # Preserve the H+ seed convention for the first three waves.
                offset = 0 if wave < 2 else 7919*(wave-1)
                if wave == 1 and arm in ("Random", "Ensemble"):
                    offset = 3571
                rng = seed + 1009*part.k + offset
                prior = scores[i] if guided else None
                groups = schedule(len(part.cs), prior, epochs, rng)
                taken, _ = search(part.x[base], part.keys[base], part.offset, part.goal, groups,
                                  rng, part.codes[base], 12. if refine else 10.)
                order = base[taken]
                loss = part.loss(order)
                return i, (order, loss), clock(), prior is not None and len(part.cs) > 16

            for proposal in pool.map(solve, range(len(parts))):
                if proposal is None:
                    continue
                i, candidate, finish, used = proposal
                if finish > deadline:
                    stats["late"] += 1
                    continue
                covered.add(i)
                if used:
                    guided_squares.add(i)
                stats["completed"] += 1
                stats["epochs"] += epochs
                stats["guided"] += int(used)
                winner = keep(best[i], candidate, finish, deadline)
                if winner is candidate:
                    stats["updates"] += 1
                    stats["last_accepted"] = max(stats["last_accepted"], finish-started)
                    best[i] = winner
            stats["waves"] += 1
    stats["elapsed"] = clock()-started
    stats["covered"] = len(covered)
    stats["guided_covered"] = len(guided_squares)
    if len(covered) != len(parts):
        raise TimeoutError("Budget too short to cover all occupied squares")
    out = cell.copy()
    for part, (order, _) in zip(parts, best):
        np.testing.assert_array_equal(np.sort(order), part.initial)
        out[part.pos[order]] = cell[part.pos]
    return out, stats, log
