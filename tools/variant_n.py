"""Adaptive neighborhood search, binary exchanges and synthetic roster proposals."""
from __future__ import annotations

import time
from concurrent.futures import ThreadPoolExecutor

import numpy as np
from numba import njit
from scipy import sparse
from scipy.optimize import Bounds, LinearConstraint, milp

from tools.variant_hplus import packet_keys, schedule, search

# The five age bands and the number of workers are distinct base-nine digits.
BAND = np.array([1, 1, 1, 9, 9, 81, 81, 729, 6561, 6561]*2, dtype=np.int64)
BASE = 9**5


class Policy:
    """Online tabular Q-learning shared between squares of one run only."""

    def __init__(self, seed):
        self.rng = np.random.default_rng(seed)
        self.q = np.zeros((4, 4))
        self.count = np.zeros_like(self.q, dtype=int)

    def choose(self, state):
        row = self.q[state]
        if self.rng.random() < .20:
            return int(self.rng.integers(4))
        return int(self.rng.choice(np.flatnonzero(row == row.max())))

    def learn(self, state, action, reward, nxt):
        self.count[state, action] += 1
        target = reward+.55*self.q[nxt].max()
        self.q[state, action] += .22*(target-self.q[state, action])


def profiles(x, inactive):
    """Learn a discrete joint distribution on household composition."""
    if (inactive.shape != x[:, 13:].shape or (inactive < 0).any()
            or (inactive > x[:, 13:]).any() or (inactive % 1).any()
            or not np.array_equal(x[:, 13:].sum(axis=1), x[:, 0])):
        raise ValueError("Invalid working and nonworking members")
    workers = x[:, 0]-inactive.sum(axis=1)
    types = (x[:, 13:] @ BAND+BASE*workers).astype(np.int64)
    freq = np.bincount(types, minlength=9*BASE)
    # A new roster needs at least one adult, even for sparse observed types.
    freq[np.arange(len(freq)) % BASE < 9] = 0
    return freq, types


@njit(nogil=True, cache=True)
def propose(x, inactive, offsets, types, support, cap, seed):
    """Sample feasible transfers within a cell, weighted by empirical support."""
    np.random.seed(seed)
    options = np.empty((len(offsets)*64, 3), dtype=np.int64)
    used = 0
    for c in range(len(offsets)-1):
        a, b = offsets[c], offsets[c+1]
        if b-a < 2:
            continue
        best = np.full((9, 9), -1.)
        index = np.empty((9, 9), dtype=np.int64)
        for i in range(a, b):
            s = x[i, 0]
            if s < 2:
                continue
            for age in range(20):
                count = inactive[i, age]
                if count == 0:
                    continue
                senior = age % 10 >= 8
                if x[i, 8]:
                    old = x[i, 21]+x[i, 22]+x[i, 31]+x[i, 32]
                    if (senior and old == 1) or (not senior and s-old == 1):
                        continue
                f = support[types[i]-BAND[age]]
                if f == 0:
                    continue
                for draw in range(min(b-a, 32)):
                    j = a+draw if b-a <= 32 else np.random.randint(a, b)
                    t = x[j, 0]
                    if i == j or s == t+1 or t >= cap:
                        continue
                    if (senior and x[j, 9]) or (not senior and x[j, 7]):
                        continue
                    g = support[types[j]+BAND[age]]
                    if g == 0:
                        continue
                    # Weighted reservoir, one alternative per size transition.
                    w = count*np.sqrt(f*g)
                    score = np.random.random()**(1./w)
                    if best[s, t] < 0:
                        index[s, t] = used
                        used += 1
                    if score > best[s, t]:
                        best[s, t] = score
                        options[index[s, t], 0] = i
                        options[index[s, t], 1] = j
                        options[index[s, t], 2] = age
    return options[:used].copy()


def apply_moves(x, inactive, moves):
    """Return modified rows in original order and the destination permutation."""
    updated, people = x.copy(), inactive.copy()
    order = np.arange(len(x))
    if len(moves):
        if len(np.unique(moves[:, :2])) != 2*len(moves):
            raise ValueError("Overlapping exchanges")
        for a, b, age in moves:
            if age < 0:
                order[a], order[b] = b, a
                continue
            if people[a, age] < 1:
                raise ValueError("Transfer of unavailable person")
            for i, inc in ((a, -1), (b, 1)):
                people[i, age] += inc
                updated[i, age+13] += inc
                updated[i, min(6, updated[i, 0])] = 0
                updated[i, 0] += inc
                updated[i, min(6, updated[i, 0])] = 1
    return updated, people, order


def select(x, cell, target, candidates, seconds, slack=None, single_thread=False):
    """Minimize joint L1 by a sparse binary program for the entire square.

    A variable swaps two intact templates or transfers one inactive member
    within a cell. In both cases each template can participate at most once.
    Continuous epigraph variables represent errors of affected bins only.
    """
    n = len(candidates)
    if n == 0:
        return np.empty(0, dtype=int), "empty"
    a, b, age = candidates.T
    i, j = cell[a], cell[b]
    gen = age >= 0
    if np.any(i[gen] != j[gen]):
        raise ValueError("A generated transfer must be local")
    # Columns of the occurrence, population and inventory constraints.
    idx = np.arange(n)
    rows = np.r_[a, b]
    occupancy = sparse.coo_matrix((np.ones(2*n), (rows, np.tile(idx, 2))), shape=(len(x), n)).tocsr()
    occupancy = occupancy[np.unique(rows)]
    delta = (x[b, 0]-x[a, 0])*(~gen)
    balance = sparse.coo_matrix((np.r_[delta, -delta], (np.r_[i, j], np.tile(idx, 2))),
                                 shape=(len(target), n))
    supply = np.zeros((8, n))
    cols = idx[gen]
    for h, inc in ((a[gen], -1), (b[gen], 1)):
        supply[x[h, 0]-1, cols] -= 1
        supply[x[h, 0]-1+inc, cols] += 1
    hard = sparse.vstack([balance, sparse.csr_matrix(supply), occupancy], format="csr")
    equal = len(target)+8
    lower = np.r_[np.zeros(equal), np.full(occupancy.shape[0], -np.inf)]
    upper = np.r_[np.zeros(equal), np.ones(occupancy.shape[0])]
    # Actual changes in all 32 demographic and building columns.
    diff = x[b, 1:]-x[a, 1:]
    diff[gen] = 0
    var, dim = np.nonzero(diff)
    impacts = sparse.coo_matrix((np.r_[diff[var, dim], -diff[var, dim]],
                                 (np.r_[32*i[var]+dim, 32*j[var]+dim], np.tile(var, 2))),
                                shape=(len(target)*32, n)).tocsr()
    d, k = np.nonzero(supply)
    impacts += sparse.coo_matrix((supply[d, k], (32*i[k]+np.minimum(5, d), k)), shape=impacts.shape)
    impacts.eliminate_zeros()
    mask = np.diff(impacts.indptr) > 0
    if not mask.any():
        return np.empty(0, dtype=int), "empty"
    impacts = impacts[mask]
    current = np.zeros_like(target, dtype=float)
    np.add.at(current, cell, x)
    r = (current-target)[:, 1:].ravel()[mask]
    weight = np.tile(np.repeat([6., .1, 1.], [6, 6, 20]), len(target))[mask]
    eye = sparse.eye(len(r))
    # Secant across the two integer counts around each fractional target.
    whole = np.floor(-r)
    frac = -r-whole
    slope = 1.-2.*frac
    mat = sparse.bmat([[hard, None], [impacts, -eye], [-impacts, -eye],
                       [sparse.diags(slope) @ impacts, -eye]], format="csc")
    lo, hi = np.r_[lower, np.full(3*len(r), -np.inf)], np.r_[upper, -r, r, slope*whole-frac]
    if slack is not None:
        group = np.repeat(np.arange(4), [6, 3, 3, 20])[np.flatnonzero(mask) % 32]
        summation = sparse.coo_matrix((np.ones(len(r)), (group, np.arange(len(r)))), shape=(4, len(r)))
        ceilings = summation @ np.abs(r) + np.maximum(0., slack)
        mat = sparse.vstack([mat, sparse.hstack([sparse.csr_matrix((4, n)), summation])], format="csc")
        lo, hi = np.r_[lo, np.full(4, -np.inf)], np.r_[hi, ceilings]
    limits = LinearConstraint(mat, lo, hi)
    # Standalone benchmark processes own the solver thread pool. Library
    # callers can already have a different HiGHS scheduler via linprog.
    execution = {"threads": 1} if single_thread else {}

    def solve(presolve):
        return milp(np.r_[np.full(n, .0001), weight], constraints=limits,
                    integrality=np.r_[np.ones(n), np.zeros(len(r))],
                    bounds=Bounds(0., np.r_[np.ones(n), np.full(len(r), np.inf)]),
                    options={"time_limit": seconds, "mip_rel_gap": .001, "node_limit": 60,
                             "presolve": presolve, **execution})

    result = solve(True)
    if result.status == 2:
        # A zero exchange with the original absolute errors is feasible.
        witness = mat @ np.r_[np.zeros(n), np.abs(r)]
        if not (np.all(witness >= lo-1.e-7) and np.all(witness <= hi+1.e-7)):
            raise ValueError("The integer model excludes the starting assignment")
        result = solve(False)
        if result.status == 2:
            return np.empty(0, dtype=int), "incumbent"
        if result.status in (0, 1) and result.x is not None:
            status = "recovered"
        else:
            status = "timeout"
    else:
        status = "solved" if result.status == 0 else "limited"
    if result.status not in (0, 1):
        raise RuntimeError(result.message)
    if result.x is None:
        return np.empty(0, dtype=int), "timeout"
    binary = result.x[:n].round()
    if (np.max(abs(result.x[:n]-binary)) > 1.e-5
            or np.any(hard@binary < lower) or np.any(hard@binary > upper)):
        raise ValueError("Invalid assignment returned by MILP")
    return np.flatnonzero(binary), status


@njit(nogil=True, cache=True)
def offers(x, cell, codes, target, seed):
    """Offer the most promising exchange in each direction per pair of cells."""
    np.random.seed(seed)
    n = len(target)
    residual = -target.copy()
    for i in range(len(x)):
        residual[cell[i]] += x[i]
    best = np.full((n, n), -1.e9)
    pairs = np.zeros((n, n, 2), dtype=np.int64)
    order = np.argsort(codes)
    start = 0
    while start < len(x):
        end = start+1
        while end < len(x) and codes[order[end]] == codes[order[start]]:
            end += 1
        for a in range(start, end):
            i = order[a]
            c = cell[i]
            for b in range(min(end-start, 36)):
                j = order[start+b] if end-start <= 36 else order[np.random.randint(start, end)]
                d = cell[j]
                if c == d or x[i, 0] <= x[j, 0]:
                    continue
                value = 0.
                for k in range(1, 33):
                    inc = x[j, k]-x[i, k]
                    if inc != 0:
                        w = 6. if k <= 6 else (.1 if k < 13 else 1.)
                        u, v = residual[c, k], residual[d, k]
                        value += w*(abs(u)+abs(v)-abs(u+inc)-abs(v-inc))
                if value > best[c, d]:
                    best[c, d] = value
                    pairs[c, d, 0], pairs[c, d, 1] = i, j
        start = end
    # Cap the column count but keep outbound arcs for every cell.
    result = np.full((n*3, 3), -1, dtype=np.int64)
    count = 0
    for i in range(n):
        for j in np.argsort(-best[i])[:3]:
            if best[i, j] > -1.e8:
                result[count, :2] = pairs[i, j]
                count += 1
    return result[:count].copy()


@njit(nogil=True, cache=True)
def greedy(x, cell, target, candidates):
    """Pair inverse size transfers in different cells without a MILP."""
    state = -target.copy()
    for i in range(len(x)):
        state[cell[i]] += x[i]
    table = np.full((9, 9), -1, dtype=np.int64)
    gains = np.full((9, 9), -1.e9)
    used = np.zeros(len(target), dtype=np.bool_)
    result = np.empty(len(candidates), dtype=np.int64)
    n = 0
    for pos in range(len(candidates)):
        a, b = candidates[pos, 0], candidates[pos, 1]
        c = cell[a]
        if used[c]:
            continue
        s, t = x[a, 0], x[b, 0]
        delta = np.zeros(7)
        delta[min(s, 6)] -= 1
        delta[min(t, 6)] -= 1
        delta[min(s-1, 6)] += 1
        delta[min(t+1, 6)] += 1
        gain = 0.
        for k in range(1, 7):
            gain += abs(state[c, k])-abs(state[c, k]+delta[k])
        p = table[t+1, s-1]
        if p >= 0:
            other = cell[candidates[p, 0]]
            if c != other and not used[other] and gain+gains[t+1, s-1] > 1.e-7:
                result[n], result[n+1] = p, pos
                used[c] = used[other] = True
                n += 2
                continue
        old = table[s, t]
        if old < 0 or used[cell[candidates[old, 0]]] or gains[s, t] < gain:
            table[s, t], gains[s, t] = pos, gain
    return result[:n].copy()


@njit(nogil=True, cache=True)
def condition(x, inactive, cell, goal, types, support, seed):
    """Draw replacements from observed contexts, keeping all member totals.

    Match two nonworkers across cells. Neither household may change its
    senior status. Only accept swaps which reduce age-by-sex L1 and never
    increase it on either side. Each household participates at most once.
    """
    np.random.seed(seed)
    err = -goal[:, 13:].copy()
    pool = np.empty((20, len(x)), dtype=np.int64)
    sizes = np.zeros(20, dtype=np.int64)
    used = np.zeros(len(x), dtype=np.bool_)
    for i in range(len(x)):
        err[cell[i]] += x[i, 13:]
        for k in range(20):
            if inactive[i, k]:
                pool[k, sizes[k]] = i
                sizes[k] += 1
    count = 0
    for i in np.random.permutation(len(x)):
        if used[i]:
            continue
        c = cell[i]
        best = 0.
        p, q, jbest = 0, 0, -1
        for a in range(20):
            if inactive[i, a] == 0 or err[c, a] <= 0.:
                continue
            for b in range(20):
                if a == b or (a % 10 >= 8) != (b % 10 >= 8) or err[c, b] >= 0.:
                    continue
                left = abs(err[c, a])+abs(err[c, b])-abs(err[c, a]-1)-abs(err[c, b]+1)
                if left < -1.e-8:
                    continue
                diff = BAND[b]-BAND[a]
                f = support[types[i]+diff]
                if not f:
                    continue
                for draw in range(min(sizes[b], 24)):
                    j = pool[b, draw] if sizes[b] <= 24 else pool[b, np.random.randint(sizes[b])]
                    d = cell[j]
                    if c == d or used[j] or err[d, b] <= 0. or err[d, a] >= 0.:
                        continue
                    g = support[types[j]-diff]
                    if not g:
                        continue
                    right = abs(err[d, a])+abs(err[d, b])-abs(err[d, a]+1)-abs(err[d, b]-1)
                    if right < -1.e-8 or right+left < 1.e-7:
                        continue
                    # Break ties in favor of common supported household profiles.
                    score = left+right+.01*np.random.random()**(1./np.sqrt(f*g))
                    if score > best:
                        best, p, q, jbest = score, a, b, j
        if jbest >= 0:
            for h, minus, plus in ((i, p, q), (jbest, q, p)):
                inactive[h, minus] -= 1
                inactive[h, plus] += 1
                x[h, minus+13] -= 1
                x[h, plus+13] += 1
                err[cell[h], minus] -= 1
                err[cell[h], plus] += 1
                types[h] += BAND[plus]-BAND[minus]
                used[h] = True
            count += 1
    return x, inactive, count


def verify_profiles(before, original, after, inactive, area, cap):
    """Check all modified rosters independently from candidate selection."""
    freq, _ = profiles(before, original)
    _, codes = profiles(after, inactive)
    changed = np.any(before != after, axis=1)
    if (np.any(freq[codes[changed]] == 0) or (after[:, 0] > cap).any() or (after[:, 0] < 1).any()
            or not np.array_equal(before[:, 13:]-original, after[:, 13:]-inactive)):
        raise ValueError("Unsupported profile or altered workers")
    np.testing.assert_array_equal(before[:, 7:13], after[:, 7:13])
    np.testing.assert_array_equal(after[:, 1:7], np.eye(6)[np.minimum(after[:, 0], 6)-1])
    old = after[:, [21, 22, 31, 32]].sum(axis=1)
    np.testing.assert_array_equal(after[:, 7:10], np.column_stack(
        [old == after[:, 0], (old > 0) & (old < after[:, 0]), old == 0]))
    def sums(rows):
        totals = np.zeros((int(area.max())+1, rows.shape[1]), dtype=np.int64)
        np.add.at(totals, area, rows)
        return totals
    np.testing.assert_array_equal(sums(before), sums(after))
    np.testing.assert_array_equal(sums(original), sums(inactive))


VARIANTS = ("Fixed", "RL", "Integer", "Generate", "GenIP", "Fusion")
FOLLOWUPS = ("Repeat", "Loop")
SYNTHETIC = ("Generate", "GenIP", "Fusion", *FOLLOWUPS)


def losses(actual, goal):
    err = np.abs(actual-goal).sum(axis=0)
    return np.array([err[1:7].sum(), err[7:10].sum(), err[10:13].sum(), err[13:].sum()])


def refine(part, x, order, keys, epochs, action, rng):
    """Choose one of four H+ neighborhoods and maintain the slot mapping."""
    weights = (10., 4., 20., 12.)
    n = len(part.cs)
    if action == 3:
        blocks = np.zeros((epochs, n), dtype=np.int64)
    else:
        blocks = schedule(n, None, epochs, rng)
    change, _ = search(x[order], keys[order], part.offset, part.goal, blocks,
                       rng, part.codes[order], weights[action])
    return order[change]


def enrich(part, order, inactive, jobs, support, cap, arm, rng, effort, current=None, single_thread=False):
    """Build and solve each integer neighborhood against the common H limits."""
    n = len(part.cs)
    cell = np.repeat(np.arange(n), np.diff(part.offset))
    limit = losses(part.stock, part.goal)
    x, people = (part.x, inactive[part.pos]) if current is None else current
    info = dict(swaps=0, transfers=0, recombined=0, offered=0, solved=0, limited=0,
                timeout=0, empty=0, recovered=0, incumbent=0)
    phases = []
    if arm in ("Integer", "Fusion"):
        phases.append("whole")
    if arm in SYNTHETIC:
        phases.append("transfer")
    for mode in phases:
        local, free = x[order], people[order]
        if mode == "whole":
            options = offers(local, cell, part.codes[order], part.goal, rng)
        else:
            codes = local[:, 13:] @ BAND + (local[:, 0]-free.sum(axis=1))*BASE
            options = propose(local, free, part.offset, codes, support, cap, rng+1)
        info["offered"] += len(options)
        before = losses(np.add.reduceat(local, part.offset[:-1], axis=0), part.goal)
        if arm == "Generate":
            chosen = options[greedy(local, cell, part.goal, options)]
        else:
            ix, status = select(local, cell, part.goal, options, effort, limit-before, single_thread)
            info[status] += 1
            chosen = options[ix]
        if not len(chosen):
            continue
        new, rem, perm = apply_moves(local, free, chosen)
        after = losses(np.add.reduceat(new[perm], part.offset[:-1], axis=0), part.goal)
        if (after > limit+1.e-6).any() or (after-before) @ np.array([6., .1, .1, 1.]) >= -1.e-7:
            continue
        if mode == "whole":
            order = order[perm]
            info["swaps"] = len(chosen)
        else:
            x, people = new[np.argsort(order)], rem[np.argsort(order)]
            info["transfers"] = len(chosen)
    keys = part.keys
    if arm in SYNTHETIC:
        # Age exchanges do not affect any size or protected membership count.
        slots = np.empty_like(cell)
        slots[order] = cell
        codes = x[:, 13:] @ BAND + (x[:, 0]-people.sum(axis=1))*BASE
        x, people, count = condition(x.copy(), people.copy(), slots, part.goal, codes, support, rng+2)
        info["recombined"] = count
        keys = packet_keys(x[:, 0], jobs[part.pos])
    return x, people, order, keys, info


def resample(part, rows, free, order, jobs, support, cap, rng):
    """Revisit currently assigned households after an H+ refinement."""
    new, people, _, keys, info = enrich(part, order, None, jobs, support, cap, "Generate",
                                        rng, 0., current=(rows, free))
    return new, people, keys, info["transfers"], info["recombined"]


def experiment(parts, cell, x, inactive, jobs, arm, seed, workers, budget, cap, solver_limit=.22, single_thread=False):
    """Match the 30-second budget of M including all variant-specific work."""
    if arm not in (*VARIANTS, *FOLLOWUPS) or not np.isfinite(budget) or budget <= 0:
        raise ValueError("Invalid arm or time budget")
    clock = time.perf_counter
    start = clock()
    stop = start+budget
    policy = Policy(seed)
    learn = arm in ("RL", "Fusion", "Repeat")
    support = profiles(x, inactive)[0] if arm in SYNTHETIC else None
    stats = dict(arm=arm, workers=workers, budget=budget, last=0., late=0, waves=0, updates=0,
                 solver_limit=solver_limit)
    state = np.array([int(len(part.cs) > 40) for part in parts])
    epochs = 32 if budget >= 20 else (8 if budget >= 2 else 1)

    def prepare(p):
        key = seed+1009*p.k
        base = refine(p, p.x, p.initial, p.keys, epochs, 0, key)
        record = enrich(p, base, inactive, jobs, support, cap, arm, key, min(solver_limit, budget/20),
                        single_thread=single_thread)
        return record, clock()

    with ThreadPoolExecutor(max_workers=workers) as pool:
        blocks = []
        for record, end in pool.map(prepare, parts):
            if end > stop:
                raise TimeoutError(f"{arm} passed {budget}s after {len(blocks)} of {len(parts)} squares")
            rows, people, order, keys, info = record
            blocks.append([rows, people, order, keys])
            stats["last"] = max(stats["last"], end-start)
            for k, v in info.items():
                stats[k] = stats.get(k, 0)+v
        stats["prepared"] = clock()-start
        stats["covered"] = len(blocks)
        while clock() < stop:
            wave = stats["waves"]
            left = stop-clock()
            length = 12 if left > 2.0 else (4 if left > .5 else 1)
            actions = [policy.choose(i) if learn else 0 for i in state]

            def solve(i):
                if clock() >= stop:
                    return None
                p = parts[i]
                rows, free, order, keys = blocks[i]
                rng = seed+1009*p.k+7919*(wave+1)
                new = refine(p, rows, order, keys, length, actions[i], rng)
                old_loss = losses(np.add.reduceat(rows[order], p.offset[:-1], axis=0), p.goal)
                transfers = recombined = 0
                if arm in FOLLOWUPS and left > .5:
                    rows, free, keys, transfers, recombined = resample(
                        p, rows, free, new, jobs, support, cap, rng+37)
                new_loss = losses(np.add.reduceat(rows[new], p.offset[:-1], axis=0), p.goal)
                gain = (old_loss-new_loss) @ np.array([6., .1, .1, 1.])
                return (rows, free, new, keys), transfers, recombined, gain, clock()

            for i, proposal in enumerate(pool.map(solve, range(len(parts)))):
                if proposal is None:
                    continue
                block, transfers, recombined, gain, end = proposal
                if end > stop:
                    stats["late"] += 1
                    continue
                if gain > 1.e-7:
                    blocks[i] = block
                    stats["transfers"] += transfers
                    stats["recombined"] += recombined
                    stats["last"] = max(stats["last"], end-start)
                    stats["updates"] += 1
                if learn:
                    nxt = int(state[i] % 2)+2*int(gain <= 1.e-7)
                    reward = np.log1p(max(0., gain)/np.sqrt(len(block[2])))
                    policy.learn(state[i], actions[i], reward, nxt)
                    state[i] = nxt
            stats["waves"] += 1
    stats["elapsed"] = clock()-start
    stats["q_updates"] = int(policy.count.sum())
    stats["actions"] = policy.count.tolist()
    stats["q_values"] = policy.q.tolist()
    dest, result, free = cell.copy(), x.copy(), inactive.copy()
    for part, (rows, people, order, _) in zip(parts, blocks):
        np.testing.assert_array_equal(np.sort(order), part.initial)
        dest[part.pos[order]] = cell[part.pos]
        result[part.pos] = rows
        free[part.pos] = people
    return dest, result, free, stats
