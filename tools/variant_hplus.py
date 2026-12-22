"""Joint constrained household assignments in larger spatial neighborhoods."""
from __future__ import annotations

import numpy as np
from numba import njit


def packet_keys(sizes, jobs):
    """Additive mixed-radix encoding for packets of at most three households.

    Each digit has space for the sum of three members of the packet, so sums
    compare without carries. The zero-worker class follows from packet length.
    """
    if (len(sizes) != len(jobs) or (sizes < 1).any() or (sizes > 8).any()
            or (jobs < 0).any() or (jobs % 1).any() or (sizes % 1).any()
            or (jobs.sum(axis=1) > sizes).any()):
        raise ValueError("Invalid household or workforce counts")
    workers = jobs.sum(axis=1)
    if workers.max() > 6:
        raise ValueError("Unsupported worker histogram")
    key = sizes.astype(np.int64)
    maximum = 3*int(key.max())
    for col in list(jobs.T) + [workers == k for k in range(1, 7)]:
        radix = 3*int(col.max())+1
        maximum = maximum*radix + radix-1
        if maximum > np.iinfo(np.int64).max:
            raise OverflowError("Packet key overflow")
        key = key*radix + col.astype(np.int64)
    return key


@njit(nogil=True, cache=True)
def hungarian(cost):
    """Find a minimum-cost permutation, one recipient per donor and vice versa."""
    n = len(cost)
    u = np.zeros(n+1)
    v = np.zeros(n+1)
    matched = np.zeros(n+1, dtype=np.int64)
    prev = np.zeros(n+1, dtype=np.int64)
    used = np.zeros(n+1, dtype=np.bool_)
    best = np.empty(n+1)
    for i in range(1, n+1):
        matched[0] = i
        used[:] = False
        best[:] = np.inf
        j = 0
        while matched[j] != 0:
            used[j] = True
            row = matched[j]
            delta = np.inf
            nxt = 0
            for k in range(1, n+1):
                if not used[k]:
                    diff = cost[row-1, k-1]-u[row]-v[k]
                    if diff < best[k]:
                        best[k] = diff
                        prev[k] = j
                    if best[k] < delta:
                        delta = best[k]
                        nxt = k
            for k in range(n+1):
                if used[k]:
                    u[matched[k]] += delta
                    v[k] -= delta
                else:
                    best[k] -= delta
            j = nxt
        while j:
            k = prev[j]
            matched[j] = matched[k]
            j = k
    chosen = np.empty(n, dtype=np.int64)
    for j in range(1, n+1):
        chosen[matched[j]-1] = j-1
    return chosen


@njit(nogil=True, cache=True)
def sweep(x, keys, offsets, take, residual, cells, width, weights, credit, stats):
    """Partition slots into disjoint packets and match within compatible groups."""
    sum_slots = 0
    for c in cells:
        sum_slots += offsets[c+1]-offsets[c]
    capacity = sum_slots // width
    source = np.empty(capacity, dtype=np.int64)
    slot = np.empty((capacity, width), dtype=np.int64)
    signature = np.empty(capacity, dtype=np.int64)
    n = 0
    for c in cells:
        order = np.arange(offsets[c], offsets[c+1])
        np.random.shuffle(order)
        for k in range(0, len(order)-width+1, width):
            source[n] = c
            key = 0
            for e in range(width):
                pos = order[k+e]
                slot[n, e] = pos
                key += keys[take[pos]]
            signature[n] = key
            n += 1
    if n < 2:
        return
    priority = np.argsort(signature[:n])
    # Linked lists allow repeated assignments for common packet types. Each
    # subproblem draws at most one packet per cell, making costs additive.
    link = np.empty(n, dtype=np.int64)
    head = np.full(len(residual), -1, dtype=np.int64)
    active = np.empty(len(cells), dtype=np.int64)
    packets = np.empty((len(cells), width), dtype=np.int64)
    places = np.empty(len(cells), dtype=np.int64)
    features = np.zeros((len(cells), 33))
    costs = np.zeros((len(cells), len(cells)))
    first = 0
    while first < n:
        last = first + 1
        while last < n and signature[priority[last]] == signature[priority[first]]:
            last += 1
        m = 0
        if last > first+1:
            for index in range(first, last):
                p = priority[index]
                c = source[p]
                if head[c] < 0:
                    active[m] = c
                    m += 1
                link[p] = head[c]
                head[c] = p
        first = last
        while m >= 2:
            for i in range(m):
                c = active[i]
                p = head[c]
                places[i] = p
                head[c] = link[p]
                for e in range(width):
                    who = take[slot[p, e]]
                    packets[i, e] = who
                    for k in range(1, 33):
                        if e == 0:
                            features[i, k] = x[who, k]
                        else:
                            features[i, k] += x[who, k]
            for i in range(m):
                c = active[i]
                for j in range(m):
                    if i == j:
                        costs[i, j] = 0.
                        continue
                    cost = 1e-7
                    for k in range(1, 33):
                        delta = features[j, k]-features[i, k]
                        if delta != 0:
                            r = residual[c, k]
                            cost += weights[k]*(abs(r+delta)-abs(r))
                    costs[i, j] = cost
            choice = hungarian(costs[:m, :m])
            moved = 0
            for i in range(m):
                j = choice[i]
                if i == j:
                    continue
                moved += 1
                c = active[i]
                for k in range(1, 33):
                    change = features[j, k]-features[i, k]
                    if change != 0:
                        old = residual[c, k]
                        residual[c, k] = old+change
                        group = 0 if k < 7 else (1 if k < 10 else (2 if k < 13 else 3))
                        credit[group] += abs(old)-abs(old+change)
                for e in range(width):
                    take[slot[places[i], e]] = packets[j, e]
            stats[0] += 1
            if moved:
                stats[1] += 1
                if moved >= 3:
                    stats[2] += 1
                stats[3] = max(stats[3], moved)
            remaining = 0
            for i in range(m):
                if head[active[i]] >= 0:
                    active[remaining] = active[i]
                    remaining += 1
            m = remaining
        if m:
            head[active[0]] = -1


@njit(nogil=True, cache=True)
def circulation(x, jobs, offsets, take, residual, cells, delta, weights, credit, stats, offers):
    """Cover cells by directed cycles of balanced single-household exchanges.

    Each edge swaps two same-profile households differing by delta persons.
    Each participating cell gives delta on one edge and receives it on another.
    The two roles are disjoint. The matching uses marginal costs; check the
    true joint loss for every cycle because incoming changes can interact.
    """
    m = len(cells)
    costs = np.full((m, m), 1e9)
    give = np.zeros((m, m), dtype=np.int64)
    receive = np.zeros((m, m), dtype=np.int64)
    head = np.full((jobs.max()+1, 9), -1, dtype=np.int64)
    link = np.empty(len(take), dtype=np.int64)
    owner = np.empty(len(take), dtype=np.int64)
    for i in range(m):
        costs[i, i] = 0.
        c = cells[i]
        for p in range(offsets[c], offsets[c+1]):
            if not offers[p]:
                code, size = jobs[take[p]], x[take[p], 0]
                owner[p] = i
                link[p] = head[code, size]
                head[code, size] = p
    for i in range(m):
        c = cells[i]
        for p in range(offsets[c], offsets[c+1]):
            if not offers[p]:
                continue
            who = take[p]
            size = x[who, 0]
            if size <= delta:
                continue
            q = head[jobs[who], size-delta]
            while q >= 0:
                j = owner[q]
                if j != i:
                    d = cells[j]
                    other = take[q]
                    value = 1e-6
                    for k in range(1, 33):
                        inc = x[other, k]-x[who, k]
                        if inc != 0:
                            a, b = residual[c, k], residual[d, k]
                            value += weights[k]*(abs(a+inc)-abs(a)+abs(b-inc)-abs(b))
                    if value < costs[i, j]:
                        costs[i, j] = value
                        give[i, j] = p
                        receive[i, j] = q
                q = link[q]
    chosen = hungarian(costs)
    stats[0] += 1
    visited = np.zeros(m, dtype=np.bool_)
    changes = np.zeros((m, 33))
    cycle = np.empty(m, dtype=np.int64)
    for start in range(m):
        if visited[start] or chosen[start] == start:
            continue
        i = start
        n = 0
        while not visited[i]:
            visited[i] = True
            j = chosen[i]
            p, q = give[i, j], receive[i, j]
            cycle[n] = i
            n += 1
            for k in range(1, 33):
                inc = x[take[q], k]-x[take[p], k]
                changes[i, k] += inc
                changes[j, k] -= inc
            i = j
        score = 0.
        gains = np.zeros(4)
        for t in range(n):
            i = cycle[t]
            for k in range(1, 33):
                old = residual[cells[i], k]
                gain = abs(old)-abs(old+changes[i, k])
                group = 0 if k < 7 else (1 if k < 10 else (2 if k < 13 else 3))
                gains[group] += gain
                score += weights[k]*gain
        if score <= 1e-7:
            continue
        for t in range(n):
            i = cycle[t]
            j = chosen[i]
            p, q = give[i, j], receive[i, j]
            take[p], take[q] = take[q], take[p]
            residual[cells[i]] += changes[i]
        credit += gains
        stats[1] += 1
        if n >= 3:
            stats[2] += 1
        stats[3] = max(stats[3], n)


@njit(nogil=True, cache=True)
def search(x, keys, offsets, target, blocks, seed, jobs=None, strength=4.):
    """Search one square and retain its best admissible checkpoint."""
    np.random.seed(seed)
    take = np.arange(len(x))
    saved = take.copy()
    residual = -target.copy()
    for c in range(len(target)):
        for j in range(offsets[c], offsets[c+1]):
            residual[c] += x[j]
    credit = np.zeros(4)
    weights = np.ones(33)
    stats = np.zeros(4, dtype=np.int64)
    best = 0.
    retained = stats.copy()
    for epoch in range(len(blocks)):
        labels = blocks[epoch]
        for step in range(12):
            route = jobs is not None and step in (1, 4, 7, 10)
            offers = np.random.random(len(take)) > .5
            width = 1 if step % 3 == 0 else (3 if step in (5, 11) else 2)
            weights[1:7] = strength if epoch < len(blocks)*.85 else 3.
            weights[7:10] = 1.5 if credit[1] < -.01 else .55
            weights[10:13] = 1.5 if credit[2] < -.01 else .55
            weights[13:] = max(2.5, strength/2) if credit[3] < -.01 else 1.
            for group in range(labels.max()+1):
                cells = np.flatnonzero(labels == group)
                if len(cells) >= 2:
                    if route:
                        delta = 1 if step in (1, 7) else (2 if step == 4 else 3)
                        circulation(x, jobs, offsets, take, residual, cells, delta, weights, credit, stats, offers)
                    else:
                        sweep(x, keys, offsets, take, residual, cells, width, weights, credit, stats)
            score = 6*credit[0] + credit[3] + .1*(credit[1]+credit[2])
            if credit.min() >= -1e-8 and score > best+1e-7:
                best = score
                saved[:] = take
                retained[:] = stats
    return saved, retained


def ensemble(features, fold, tried, gains, seed):
    """Fit three regressors on G gains outside each spatial holdout."""
    from sklearn.ensemble import ExtraTreesRegressor, HistGradientBoostingRegressor
    from sklearn.neural_network import MLPRegressor
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler

    pred = np.zeros((len(features), 3))
    for k in np.unique(fold):
        train = fold[tried] != k
        if train.sum() < 20:
            raise ValueError("Insufficient independent G trials")
        models = (
            ExtraTreesRegressor(n_estimators=80, min_samples_leaf=4, max_features=.8,
                                random_state=seed+k, n_jobs=1),
            HistGradientBoostingRegressor(max_iter=70, max_leaf_nodes=9, learning_rate=.08,
                                          min_samples_leaf=14, l2_regularization=1., random_state=seed+k),
            make_pipeline(StandardScaler(), MLPRegressor(
                hidden_layer_sizes=(32, 16), early_stopping=True, tol=.001, max_iter=400, random_state=seed+k)),
        )
        test = fold == k
        for i, model in enumerate(models):
            model.fit(features[tried[train]], gains[train])
            pred[test, i] = model.predict(features[test])
    if not np.isfinite(pred).all():
        raise ValueError("Invalid prediction")
    return np.maximum(pred, 0.)


def schedule(n, score, epochs, seed):
    """Alternate balanced subgroups with full-square passes.

    The guided arm grows groups around random anchors. Random jitter creates
    different neighborhoods even for cells with many near-equal predictions.
    """
    rng = np.random.default_rng(seed)
    blocks = np.zeros((epochs, n), dtype=np.int64)
    for i in range(epochs):
        width = (16, 32, 64, n)[i % 4]
        groups = (n+width-1)//width
        if groups == 1:
            continue
        order = rng.permutation(n)
        if score is None:
            blocks[i, order] = np.arange(n) % groups
        else:
            remaining = np.ones(n, dtype=bool)
            noise = rng.uniform(0., .5, (groups-1, n))
            for g in range(groups-1):
                anchor = order[remaining[order]][0]
                weights = score[anchor] + noise[g]
                weights[~remaining] = -np.inf
                weights[anchor] = np.inf
                count = (n+groups-1-g)//groups
                chosen = np.argpartition(-weights, count-1)[:count]
                blocks[i, chosen] = g
                remaining[chosen] = False
            blocks[i, remaining] = groups-1
    return blocks


def optimize(x, jobs, cell, km, goal, left, right, score, seed, workers, epochs):
    """Compare matched search budgets, then refine the better start per square."""
    from concurrent.futures import ThreadPoolExecutor

    if (goal.shape != (len(km), 33) or x.shape != (len(cell), 33)
            or not np.isfinite(goal).all() or not np.isfinite(x).all() or not np.isfinite(score).all()
            or left.shape != right.shape or left.shape != score.shape
            or (left < 0).any() or (left >= right).any() or (right >= len(km)).any()
            or (cell < 0).any() or (cell >= len(km)).any()
            or (km[left] != km[right]).any() or epochs < 2):
        raise ValueError("Invalid group search inputs")
    quota = np.bincount(cell, minlength=len(goal))
    if (quota[left] == 0).any() or (quota[right] == 0).any():
        raise ValueError("Empty cell in affinity pairs")
    code = np.unique(jobs, axis=0, return_inverse=True)[1].ravel()
    keys = packet_keys(x[:, 0], jobs)
    by_square = km[cell]
    squares, volume = np.unique(by_square, return_counts=True)
    order = squares[np.argsort(-volume)]
    pairs = km[left]
    arms = ("Control", "ML", "Hplus")
    result = {arm: cell.copy() for arm in arms}

    def solve(k):
        cs = np.flatnonzero((km == k) & (quota > 0))
        pos = np.flatnonzero(by_square == k)
        pos = pos[np.argsort(cell[pos], kind="stable")]
        offsets = np.r_[0, np.cumsum(quota[cs])]
        n = len(cs)
        area = goal[cs]
        targets = np.zeros((n, n))
        ix = pairs == k
        a, b = np.searchsorted(cs, left[ix]), np.searchsorted(cs, right[ix])
        targets[a, b] = targets[b, a] = score[ix]
        initial = np.arange(len(pos))
        weights = np.repeat([0., 6., .1, 1.], [1, 6, 6, 20])

        def loss(take):
            actual = np.add.reduceat(x[pos[take]], offsets[:-1], axis=0)
            return np.abs(actual-area).sum(axis=0) @ weights

        best = initial
        record = dict(square=int(k), cells=n, households=len(pos), start="H")
        record["H_loss"] = low = loss(initial)
        for arm in arms:
            refine = arm == "Hplus"
            base = best if refine else initial
            rng = int(seed + 1009*k + 7919*refine)
            prior = None if arm == "Control" else targets
            blocks = schedule(n, prior, epochs if not refine else epochs//2, rng)
            rows = pos[base]
            take, stats = search(x[rows], keys[rows], offsets, area, blocks, rng,
                                 code[rows], 12. if refine else 10.)
            take = base[take]
            np.testing.assert_array_equal(np.sort(take), initial)
            result[arm][pos[take]] = cell[pos]
            record[arm+"_loss"] = value = loss(take)
            if not refine and value < low-1e-7:
                low, best = value, take
                record["start"] = arm
            for field, number in zip(("solved", "accepted", "multi", "largest"), stats):
                record[arm+"_"+field] = int(number)
        if record["Hplus_loss"] > low+1e-6:
            raise AssertionError("Lost best checkpoint")
        return record

    with ThreadPoolExecutor(max_workers=workers) as executor:
        records = list(executor.map(solve, order))
    return result, records
