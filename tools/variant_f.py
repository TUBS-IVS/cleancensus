"""Refine a fixed stock of whole households at both 100 m and 1 km."""
from __future__ import annotations

import numpy as np

from tools.synpop_pilot import AGE, BUILDING, FEATURES, SENIOR, SIZES


def partners(key, indices, rng):
    """Match random disjoint pairs within each integer key, omitting odd remainders."""
    if len(indices) < 2:
        return np.empty((0, 2), dtype=int)
    shuffled = rng.permutation(indices)
    order = shuffled[np.argsort(key[shuffled], kind="stable")]
    labels = key[order]
    edges = labels[1:] != labels[:-1]
    pos = np.arange(len(edges))
    starts = np.maximum.accumulate(np.where(np.r_[True, edges[:-1]], pos, 0))
    left = pos[~edges & ((pos-starts) % 2 == 0)]
    return np.column_stack([order[left], order[left+1]])


def candidates(mode, idx, cell, square, jobs, vehicles, sizes, rng):
    """Return pairs of equal-profile blocks, with one or two slots on each side."""
    width = jobs.max()+1
    if mode == "pairs":
        blocks = partners(cell, idx, rng)
        a, b = blocks.T
        blocks = np.where((jobs[a] > jobs[b])[:, None], blocks[:, ::-1], blocks)
        a, b = blocks.T
        key = ((square[a]*width + jobs[a])*width + jobs[b]) * (2*sizes.max()+1) + sizes[a]+sizes[b]
        matched = partners(key, np.arange(len(key)), rng)
        return blocks[matched[:, 0]], blocks[matched[:, 1]]
    key = square*width + jobs if mode == "local" else vehicles*width + jobs
    pairs = partners(key, idx, rng)
    if mode == "cross":
        pairs = pairs[square[pairs[:, 0]] != square[pairs[:, 1]]]
    return pairs[:, :1], pairs[:, 1:]


def complementary(cell, km, jobs, sizes, residual, rng):
    """Propose reciprocal size changes with equal person and employment totals.

    Draw one representative per size and cell (two for identical sizes), then
    look up a counterpart by square, size pattern and the two employment codes.
    A slot can appear in several proposals; the caller accepts only disjoint cells.
    """
    limit = int(sizes.max())
    small, large = np.triu_indices(limit)
    total = small + large
    u, v = np.nonzero(np.triu(total[:, None] == total[None, :], k=1))
    empty = np.empty((0, 2), dtype=int)
    if not len(u):
        return empty, empty
    # First and last occurrence in random order are distinct if two exist.
    order = rng.permutation(len(cell))
    keys = cell[order]*limit + sizes[order]-1
    pos = np.arange(len(order))
    low = np.full((len(km), limit), len(cell), dtype=int)
    high = np.full_like(low, -1)
    np.minimum.at(low.ravel(), keys, pos)
    np.maximum.at(high.ravel(), keys, pos)
    width = jobs.max()+1
    sides = []
    for own, desired in ((u, v), (v, u)):
        first, last = low[:, small[own]], high[:, large[own]]
        area, pat = np.nonzero((first < len(order)) & (last >= 0) & (first != last))
        pair = np.column_stack([order[first[area, pat]], order[last[area, pat]]])
        swap = jobs[pair[:, 0]] > jobs[pair[:, 1]]
        pair[swap] = pair[swap, ::-1]
        key = ((km[area]*len(u) + pat)*width + jobs[pair[:, 0]])*width + jobs[pair[:, 1]]
        # Evaluate how much this cell alone would gain, including the open 6+ class.
        counts = np.eye(6)[np.minimum(small, 5)] + np.eye(6)[np.minimum(large, 5)]
        change = (counts[desired]-counts[own])[pat]
        local = residual[area, 1:7]
        gain = (np.abs(local) - np.abs(local + change)).sum(axis=1)
        keep = gain > -1.
        sides.append((key[keep], pair[keep], gain[keep]))
    (left, a, ga), (right, b, gb) = sides
    order = np.argsort(right)
    begin = np.searchsorted(right[order], left)
    end = np.searchsorted(right[order], left, side="right")
    i = np.flatnonzero(end > begin)
    j = order[rng.integers(begin[i], end[i])]
    keep = (ga[i]+gb[j] > 1e-8) & (cell[a[i, 0]] != cell[b[j, 0]])
    return a[i[keep]], b[j[keep]]


def gains(residual, a, b, delta):
    """Absolute error decrease per feature family, with each pair scored independently."""
    left, right = residual[a], residual[b]
    diff = np.abs(left) + np.abs(right) - np.abs(left+delta) - np.abs(right-delta)
    # FEATURES is ordered as persons, six sizes, senior status, building and age by sex.
    return np.add.reduceat(diff, [0, 1, 7, 10, 13], axis=1)


def exchange(x, cell, km, target, employment, vehicle_classes, seed, per_cell=True):
    """Permute E households over fixed slots, protecting errors on both spatial scales.

    The first three tracked losses are population, size and crossed age/sex at
    100 m. The other three represent the corresponding 1 km losses. Only a
    previously earned improvement can offset a loss in the same metric.
    """
    if (FEATURES != ["persons", *SIZES, *SENIOR, *BUILDING, *AGE]
            or x.shape != (len(cell), len(FEATURES)) or target.shape != (len(km), len(FEATURES))
            or len(employment) != len(x) or not len(x) or cell.min() < 0 or cell.max() >= len(km)
            or km.min() < 0 or not np.isfinite(target).all() or not np.isfinite(x).all()):
        raise ValueError("Invalid exchange inputs")
    rng = np.random.default_rng(seed)
    take = np.arange(len(cell))
    jobs = np.unique(employment, axis=0, return_inverse=True)[1].ravel()
    cars = (np.zeros(len(x), dtype=int) if vehicle_classes is None
            else np.unique(vehicle_classes, axis=0, return_inverse=True)[1].ravel())
    square = km[cell]
    local = -target.astype(float)
    np.add.at(local, cell, x)
    population_limit = np.abs(local[:, 0]) + 1e-9
    parent = np.zeros((km.max()+1, x.shape[1]))
    np.add.at(parent, km, local)
    size = x[:, 0].astype(int)
    # One exchange round may touch a cell once. A cross-square round may also
    # touch a parent only once so the accepted gains remain additive.
    counts = dict(local=0, pairs=0, cross=0)
    credit = np.zeros(6)
    weight = np.array([3., 4., 1., 1., 1.5])
    indices = np.arange(len(x))
    for cycle in range(32):
        for mode in ("cross", "local", "pairs", "cross", "local"):
            cross = mode == "cross"
            if cross and km.max() == 0:
                continue
            idx = indices
            if cycle % 2 == 0:
                cls = size[take].clip(max=6)
                idx = indices[local[cell, cls] > .5]
            if mode == "pairs" and cycle % 2 == 0:
                a, b = complementary(cell, km, jobs, size[take], local, rng)
            else:
                a, b = candidates(mode, idx, cell, square, jobs, cars[take], size[take], rng)
            i, j = cell[a[:, 0]], cell[b[:, 0]]
            keep = i != j
            if not keep.any():
                continue
            a, b, i, j = a[keep], b[keep], i[keep], j[keep]
            move = x[take[b[:, 0]]] - x[take[a[:, 0]]]
            if mode == "pairs":
                move += x[take[b[:, 1]]] - x[take[a[:, 1]]]
            if per_cell:
                valid = ((np.abs(local[i, 0] + move[:, 0]) <= population_limit[i])
                         & (np.abs(local[j, 0] - move[:, 0]) <= population_limit[j]))
                if not valid.any():
                    continue
                a, b, i, j, move = a[valid], b[valid], i[valid], j[valid], move[valid]
            change = gains(local, i, j, move)
            score = change @ weight
            tracked = change[:, [0, 1, 4]]
            if cross:
                other = gains(parent, km[i], km[j], move)
                score += other @ weight
                tracked = np.column_stack([tracked, other[:, [0, 1, 4]]])
            room = credit[:tracked.shape[1]]
            # The last rounds only accept moves that preserve every gain.
            viable = (score > 1e-8) & (tracked >= -(room if cycle < 26 else 0.)-1e-9).all(axis=1)
            eligible = np.flatnonzero(viable)
            if not len(eligible):
                continue
            ranked = eligible[np.argsort(-score[eligible], kind="stable")]
            left, right = (km[i], km[j]) if cross else (i, j)
            busy = np.zeros(len(target), dtype=bool)
            chosen = []
            for p in ranked:
                if busy[left[p]] or busy[right[p]]:
                    continue
                new = room + tracked[p]
                if (new < -1e-8).any():
                    continue
                room[:] = new
                busy[left[p]] = busy[right[p]] = True
                chosen.append(p)
            chosen = np.asarray(chosen, dtype=int)
            u, v, delta = i[chosen], j[chosen], move[chosen]
            local[u] += delta
            local[v] -= delta
            if cross:
                parent[km[u]] += delta
                parent[km[v]] -= delta
            take[a[chosen]], take[b[chosen]] = take[b[chosen]], take[a[chosen]]
            counts[mode] += len(chosen)
    np.testing.assert_array_equal(np.sort(take), indices)
    np.testing.assert_array_equal(jobs[take], jobs)
    return take, counts
