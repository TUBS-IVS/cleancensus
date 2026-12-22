"""Link age-by-sex household profiles to complete observed MiD travel days."""
from __future__ import annotations

from collections import defaultdict
from pathlib import Path
import time

import numpy as np
import pandas as pd

# Codes 0..19: census age band within sex. Add 20 for employed people.
STARTS = [0, 6, 15, 18, 25, 30, 40, 50, 65, 75]
BANDS = (list(range(10)), [0, 1, 2, 3, 3, 5, 5, 7, 8, 8], [0, 1, 2, 3, 3, 3, 3, 3, 8, 8])
ROLE = tuple(tuple(10*(i//10)+band[i % 10] for i in range(40)) for band in BANDS)
KEY = ["H_ID", "P_ID"]


def diaries(trips):
    """Check direct trips in reported order, allowing an arrival after midnight."""
    if trips.duplicated(KEY+["W_ID"]).any() or trips[KEY+["W_ID"]].isna().any().any():
        raise ValueError("Invalid trip identifiers")
    trips.sort_values(KEY+["W_ID"], inplace=True, ignore_index=True)
    t = trips
    clock = (t.W_SZS.between(0, 23) & t.W_AZS.between(0, 23) & t.W_SZM.between(0, 59)
             & t.W_AZM.between(0, 59) & t.W_FOLGETAG.isin([0, 1]))
    dep, arr = t.W_SZS*60+t.W_SZM, t.W_AZS*60+t.W_AZM
    t["arrive"] = arr + 1440*t.W_FOLGETAG
    t["depart"] = dep + 1440*(t.W_FOLGETAG-(dep > arr).astype(int))
    g = t.groupby(KEY, sort=False)
    prior = g.arrive.shift().fillna(0)
    valid = clock & (t.depart >= prior) & (t.arrive > t.depart)
    return pd.DataFrame(dict(legs=g.size(), valid=valid.groupby([t.H_ID, t.P_ID], sort=False).all(),
                             closed=g.W_SO1.first().eq(1) & g.W_ZWECK.last().isin([8, 9])))


def reported(count, direct, summaries):
    return (count >= 0) & (count <= 50) & (count == direct) & (summaries == 0)


def roster(households, ids, codes):
    pos = households.get_indexer(ids)
    if (pos < 0).any() or not np.isin(codes, range(40)).all():
        raise ValueError("Unknown household or demographic code")
    q = np.zeros((len(households), 40), np.int16)
    np.add.at(q, (pos, np.asarray(codes, dtype=int)), 1)
    return q


def rebuild(q, households, assigned, delta):
    """Recover the actual profile, including the nonworker edits of Repeat."""
    pos = households.get_indexer(assigned.donor_id)
    if (pos < 0).any() or not assigned.index.is_unique:
        raise ValueError("Missing or repeated household instance")
    result = q[pos].copy()
    if delta is not None:
        where = assigned.index.get_indexer(delta.index)
        if ((where < 0).any() or not delta.index.is_unique or delta.shape[1] != 20
                or not np.isfinite(delta).all().all() or (delta % 1).any().any() or (delta.abs() > 8).any().any()):
            raise ValueError("Bad delta")
        result[where, :20] += delta.to_numpy(np.int16)
    if (result < 0).any() or not np.isin(result.sum(axis=1), range(1, 9)).all():
        raise ValueError("Invalid members after reconstruction")
    return result


def signatures(q):
    # Populate in household order with the lowest demographic code first.
    _, codes = np.nonzero(q)
    flat = np.repeat(codes, q[q != 0]).tolist()
    offsets = np.r_[0, np.cumsum(q.sum(axis=1))]
    return [tuple(flat[a:b]) for a, b in zip(offsets[:-1], offsets[1:])]


def signature(row, tier):
    if tier == 0:
        return row
    return tuple(sorted(ROLE[tier][i] for i in row))


def catalog(rows, resources, seed):
    """Randomize once, then rotate matching donors to limit concentrated reuse."""
    tables = [defaultdict(list) for _ in ROLE]
    for i in np.random.default_rng(seed).permutation(len(rows)):
        for level, table in enumerate(tables):
            table[(resources[i], signature(rows[i], level))].append(int(i))
    return tables


def assign(rows, resources, tables):
    where = np.full(len(rows), -1, dtype=int)
    grades = np.full(len(rows), -1, dtype=int)
    used = defaultdict(int)
    for i, row in enumerate(rows):
        if not any(k % 10 >= 3 for k in row):
            continue
        for level, table in enumerate(tables):
            key = resources[i], signature(row, level)
            choices = table.get(key)
            if choices:
                count = used[level, key]
                where[i] = choices[count % len(choices)]
                grades[i] = level
                used[level, key] += 1
                break
    return where, grades


def pair_members(target, donor, level):
    """Return one donor position for each target slot without splitting diaries."""
    if not 0 <= level < len(ROLE) or len(target) != len(donor):
        raise ValueError("Invalid tier or size")
    order = tuple(sorted(range(len(donor)), key=lambda j: donor[j]))
    if any(ROLE[level][a] != ROLE[level][donor[j]] for a, j in zip(target, order)):
        raise ValueError("Incompatible member roles")
    return order


def repair(rows, resources, cells, tables):
    """Match two whole supported rosters by exchanging nonworkers in one cell.

    Preserve each household's child age bands, adult and senior counts. Only
    accept exchanges if both resulting rosters admit exact real diary matches.
    """
    exact = tables[0]
    out = list(rows)
    groups = defaultdict(list)
    for i, cell in enumerate(cells):
        groups[cell].append(i)
    for group in groups.values():
        for i in group:
            a = out[i]
            if (resources[i], a) in exact or a[0] >= 20:
                continue
            done = False
            for j in group:
                if i == j:
                    continue
                b = out[j]
                for left in set(a):
                    if left >= 20:
                        continue
                    for right in set(b):
                        if (right >= 20 or left == right or
                                BANDS[2][left % 10] != BANDS[2][right % 10]):
                            continue
                        x = list(a)
                        x.remove(left)
                        aa = tuple(sorted(x+[right]))
                        if (resources[i], aa) not in exact:
                            continue
                        y = list(b)
                        y.remove(right)
                        bb = tuple(sorted(y+[left]))
                        if (resources[j], bb) in exact:
                            out[i], out[j] = aa, bb
                            done = True
                            break
                    if done:
                        break
                if done:
                    break
    return out


def matrix(rows):
    counts = np.fromiter(map(len, rows), dtype=int)
    values = np.fromiter((k for row in rows for k in row), dtype=int)
    if (values < 0).any() or (values >= 40).any():
        raise ValueError("Bad slot code")
    result = np.zeros((len(rows), 40), np.int16)
    np.add.at(result, (np.repeat(np.arange(len(rows)), counts), values), 1)
    return result


def family_type(row):
    adults = sum(code % 10 >= 3 for code in row)
    return int(1 == adults < len(row)), int(1 < adults < len(row))


def family_repair(rows, resources, cells, tables, target):
    """Exchange one nonworking child and adult only between supported rosters.

    The blinded arm accepts only additional exact matches. The calibrated
    arm requires a strict reduction of the two household-type discrepancies.
    """
    exact = tables[0]
    out = list(rows)
    groups = defaultdict(list)
    for i, cell in enumerate(cells):
        groups[cell].append(i)
    for cell, group in groups.items():
        labels = {i: family_type(rows[i]) for i in group}
        if target is not None:
            a = sum(x[0] for x in labels.values())-target[cell, 0]
            b = sum(x[1] for x in labels.values())-target[cell, 1]
            if abs(a) <= .5 and abs(b) <= .5:
                continue
        children, adults = [], []
        for i in group:
            for k in sorted(set(rows[i])):
                if k < 20 and k % 10 < 8:
                    (children if k % 10 < 3 else adults).append((i, k))
        used = set()
        for i, child in children:
            if i in used:
                continue
            best, pair = (0., 0), None
            left = rows[i]
            for j, adult in adults:
                if i == j or j in used:
                    continue
                right = rows[j]
                uplift = int((resources[i], left) not in exact)+int((resources[j], right) not in exact)
                if target is None and not uplift:
                    continue
                first = list(left)
                first.remove(child)
                first = tuple(sorted(first+[adult]))
                if (resources[i], first) not in exact:
                    continue
                second = list(right)
                second.remove(adult)
                second = tuple(sorted(second+[child]))
                if (resources[j], second) not in exact:
                    continue
                f, g = family_type(first), family_type(second)
                da, db = (f[k]+g[k]-labels[i][k]-labels[j][k] for k in (0, 1))
                gain = uplift if target is None else abs(a)+abs(b)-abs(a+da)-abs(b+db)
                if gain > 1e-8 and (gain, uplift) > best:
                    best, pair = (gain, uplift), (j, first, second, da, db)
            if pair is not None:
                j, out[i], out[j], da, db = pair
                used.update([i, j])
                if target is not None:
                    a, b = a+da, b+db
    return out


def verify(before, after, cells, family=False):
    original, updated = matrix(before), matrix(after)
    np.testing.assert_array_equal(original[:, 20:], updated[:, 20:])
    role = np.eye(9, dtype=int)[[0]*8+[8, 8] if family else BANDS[2]]
    np.testing.assert_array_equal(original.reshape(-1, 4, 10).sum(axis=1) @ role,
                                  updated.reshape(-1, 4, 10).sum(axis=1) @ role)
    diff = np.zeros((max(cells)+1, 40), np.int64)
    np.add.at(diff, cells, updated-original)
    np.testing.assert_array_equal(diff, 0)


def mid_codes(p):
    age = np.searchsorted(STARTS, p.HP_ALTER, side="right")-1
    worker = p.P_TAET.isin([1, 2, 3, 4, 6, 8]) & p.HP_ALTER.ge(16)
    if not p.HP_SEX.isin([1, 2]).all() or (age < 0).any():
        raise ValueError("Invalid MiD age or sex")
    return (p.HP_SEX-1)*10+age+20*worker.astype(int)


def peaks(t, mode):
    """Minimum simultaneous resources needed during recorded travel legs."""
    s = t.loc[t.hvm_imp.eq(mode), ["H_ID", "depart", "arrive"]]
    starts = pd.DataFrame(dict(hh=s.H_ID, minute=s.depart, delta=1))
    ends = pd.DataFrame(dict(hh=s.H_ID, minute=s.arrive, delta=-1))
    times = pd.concat([starts, ends]).sort_values(["hh", "minute", "delta"])
    return times.groupby("hh").delta.cumsum().groupby(times.hh).max()


def make_library(data, h, p, folder):
    """Use only the original reporting household, never the filled-in roster."""
    raw = data / "popsim/mid2023_raw"
    r = pd.read_csv(raw / "MiD2023_Personen.csv",
                    usecols=KEY+["HP_ALTER", "HP_SEX", "P_TAET", "P_FS_PKW", "ST_WOTAG", "feiertag", "anzwege1"])
    companions = [f"W_BEGL_{k}" for k in range(1, 7)]
    w = pd.read_csv(raw / "MiD2023_Wege.csv", usecols=KEY+[
        "W_ID", "W_SO1", "W_RBW", "W_ZWECK", "W_SZS", "W_SZM", "W_AZS", "W_AZM",
        "W_FOLGETAG", "hvm_imp", "W_BEGL_HH"]+companions)
    summary = w.loc[w.W_RBW.eq(1)].groupby(KEY).size()
    w = w[w.W_RBW.ne(1)].copy()
    if not w.hvm_imp.isin(range(1, 6)).all():
        raise ValueError("Unexpected mode")
    checks = diaries(w)
    direct = checks.join(summary.rename("summary"), how="outer").reset_index()
    r = r.merge(direct, on=KEY, how="left", validate="1:1")
    r["legs"] = r.legs.fillna(0).astype(int)
    r["ok"] = (reported(r.anzwege1, r.legs, r.summary.fillna(0))
               & (r.legs.eq(0) | (r.valid.eq(True) & r.closed.eq(True))))
    x = p[KEY+["HP_ALTER", "HP_SEX", "P_TAET"]].merge(
        r, how="left", on=KEY, suffixes=["", "_raw"], validate="1:1")
    same = x.HP_ALTER.eq(x.HP_ALTER_raw) & x.HP_SEX.eq(x.HP_SEX_raw) & x.P_TAET.eq(x.P_TAET_raw)
    ok = (same & x.ok.eq(True) & x.ST_WOTAG.isin([2, 3, 4]) & x.feiertag.eq(0))
    x["code"] = mid_codes(x)
    driver = w.hvm_imp.eq(4).groupby([w.H_ID, w.P_ID]).any()
    drives = driver.reindex(pd.MultiIndex.from_frame(x[KEY]), fill_value=False).to_numpy()
    ok &= ~drives | (x.HP_ALTER.ge(18) & x.P_FS_PKW.eq(1))
    hh = h.set_index("H_ID", verify_integrity=True)
    mask = ok.groupby(x.H_ID).all().reindex(hh.index)
    mask &= r.groupby("H_ID").size().reindex(hh.index).eq(hh.H_GR)
    mask &= x.HP_ALTER.ge(18).groupby(x.H_ID).any().reindex(hh.index)
    mask &= x.groupby("H_ID").ST_WOTAG.nunique().reindex(hh.index).eq(1)
    car, bike = [peaks(w, m).reindex(hh.index, fill_value=0) for m in (4, 2)]
    mask &= (car <= hh.number_of_cars) & (bike <= hh.number_of_bicycles)
    # A reported within-household companion must belong to this very roster.
    for k, column in enumerate(companions, 1):
        ids = w.loc[w[column].eq(1), "H_ID"]
        absent = ids[~ids.isin(x.loc[x.P_ID.eq(k), "H_ID"])]
        mask &= ~hh.index.isin(absent)
    clean = hh.index[mask]
    selected = x[x.H_ID.isin(clean)][KEY+["code", "HP_ALTER", "P_FS_PKW", "ST_WOTAG", "legs"]]
    selected = selected.sort_values(["H_ID", "code", "P_ID"]).reset_index(drop=True)
    legs = w[w.H_ID.isin(clean)][KEY+["W_ID", "depart", "arrive", "W_ZWECK", "hvm_imp", "W_BEGL_HH"]+companions]
    selected.to_parquet(folder / "people.parquet", index=False)
    legs.to_parquet(folder / "legs.parquet", index=False)
    hh.loc[clean, ["number_of_cars", "number_of_bicycles", "H_GR"]].to_parquet(folder / "households.parquet")
    return dict(complete=int(mask.sum()), direct_person_links=int(x.HP_ALTER_raw.notna().sum()),
                seed_people=len(x), seed_households=len(hh), days=len(selected), legs=len(legs))


def library(folder):
    people = pd.read_parquet(folder / "people.parquet")
    households = pd.read_parquet(folder / "households.parquet").sort_index()
    legs = pd.read_parquet(folder / "legs.parquet")
    actual = legs.groupby(KEY).size().reindex(pd.MultiIndex.from_frame(people[KEY]), fill_value=0)
    np.testing.assert_array_equal(actual.values, people.legs.values)
    np.testing.assert_array_equal(people.groupby("H_ID").size(), households.H_GR)
    if (people.duplicated(KEY).any() or legs.duplicated(KEY+["W_ID"]).any()
            or len(legs) != people.legs.sum() or people.empty):
        raise ValueError("Invalid travel diary library")
    slots = signatures(roster(households.index, people.H_ID, people.code))
    return households, people, legs, slots



def resources_catalog(rows, stock, peak, requested, seed):
    """Prefer identical inventories. Otherwise require sufficient simultaneous capacity."""
    result = catalog(rows, stock, seed)
    order = np.random.default_rng(seed).permutation(len(rows))
    by_peak = defaultdict(list)
    for i in order:
        by_peak[peak[i]].append(int(i))
    # Resource pairs with identical capacity sets can share their fallback lists.
    cache = {}
    for pair in sorted(set(requested)):
        limits = tuple(p for p in by_peak if all(a <= b for a, b in zip(p, pair)))
        if limits not in cache:
            fallback = [defaultdict(list) for _ in ROLE]
            for i in order:
                if peak[i] in limits:
                    for level, table in enumerate(fallback):
                        table[signature(rows[i], level)].append(int(i))
            cache[limits] = fallback
        for exact, more in zip(result, cache[limits]):
            for key, ids in more.items():
                exact.setdefault((pair, key), ids)
    return result


def balance(rows, resources, tables, grades, days, target, seed):
    """Tilt probabilities within equivalent groups toward an external trip mix.

    Each candidate is a whole reporting household. The regularized log sum
    exponential keeps draws close to uniform when a margin has little support.
    """
    from scipy.optimize import minimize
    groups = defaultdict(list)
    for i, g in enumerate(grades):
        if g >= 0:
            groups[g, resources[i], signature(rows[i], g)].append(i)
    choices = [tables[g][res, key] for g, res, key in groups]
    if not choices:
        raise ValueError("No matching diaries")
    sizes = np.array(list(map(len, choices)))
    counts = np.array(list(map(len, groups.values())))
    starts = np.r_[0, sizes.cumsum()[:-1]]
    ix = np.repeat(np.arange(len(groups)), sizes)
    donors = np.concatenate(choices)
    features = days[donors].astype(float)
    people = counts @ features[starts].sum(axis=1)
    target = np.asarray(target, float)
    if not np.isfinite(target).all() or (target < 0).any() or target.sum() <= 0:
        raise ValueError("Invalid training margins")
    target = target / target.sum()

    def model(theta):
        score = features @ theta
        hi = np.maximum.reduceat(score, starts)
        weight = np.exp(score-hi[ix])
        total = np.add.reduceat(weight, starts)
        prob = weight/total[ix]
        loss = counts @ (hi+np.log(total))/people - target @ theta + .003*(theta @ theta)
        grad = ((counts[ix]*prob) @ features)/people - target + .006*theta
        return loss, grad, prob

    fit = minimize(lambda v: model(v)[:2], np.zeros(4), jac=True, method="L-BFGS-B")
    if not fit.success:
        raise RuntimeError(fit.message)
    prob = model(fit.x)[2]
    rng = np.random.default_rng(seed)
    selected = np.full(len(rows), -1, dtype=int)
    for start, n, slots in zip(starts, sizes, groups.values()):
        p = prob[start:start+n].cumsum()
        p[-1] = 1.
        samples = (np.arange(len(slots))+rng.random()) / len(slots)
        selected[slots] = rng.permutation(donors[start+np.searchsorted(p, samples)])
    return selected



def survey(data):
    path = data / "srv/srv2023_trip_classes_by_kreis.csv"
    reference = pd.read_csv(path, comment="#", dtype={"code": str})
    districts = reference.loc[reference.level.eq("kreis")].set_index("code", verify_integrity=True)
    fields = ["trips_0", "trips_1_2", "trips_3_4", "trips_5plus"]
    region = districts.drop("03101")
    # extract_srv_trip_classes_kreis.py sums weights on valid responses only.
    train = np.average(region[fields], axis=0, weights=region.n_weighted)
    test = districts.loc["03101", fields].to_numpy(dtype=float)
    return train/train.sum(), test/test.sum()


def summarize(arm, where, tiers, rows, resources, pool, owners, day_counts, trip_counts, target):
    matched = where >= 0
    chosen = where[matched]
    size = np.fromiter(map(len, rows), dtype=int)
    people = int(size[matched].sum())
    trips = day_counts[chosen].sum(axis=0)
    if trips.sum() != people:
        raise ValueError("Incomplete household link")
    shares = trips/people
    result = dict(arm=arm, households=len(rows), persons=int(size.sum()), matched=int(matched.sum()),
                  people=people, exact=int((tiers == 0).sum()), near=int((tiers == 1).sum()),
                  broad=int((tiers == 2).sum()), distinct=len(np.unique(chosen)),
                  max_uses=int(np.bincount(chosen).max()), direct=int(trip_counts[chosen].sum()),
                  coverage=100*matched.mean(), person_coverage=100*people/size.sum(),
                  tv_pct=50*float(np.abs(shares-target).sum()))
    result.update({k: 100*float(v) for k, v in zip(["zero", "one_two", "three_four", "five_plus"], shares)})
    result["matched_inventory"] = sum(resources[i] == owners[where[i]] for i in np.flatnonzero(matched))
    for k in range(1, 7):
        subset = np.minimum(6, size) == k
        result[f"size{k}"] = int(subset.sum())
        result[f"linked{k}"] = int(matched[subset].sum())
    return result


def persist(folder, cells, rows, where, tiers, people, owners, peak, resources, index):
    """Keep row-level links only on the source host. An absent day is a null link."""
    folder.mkdir()
    ok = where >= 0
    slots = pd.DataFrame(dict(slot=np.arange(len(rows)), cell=cells, tier=tiers))
    slots["H_ID"] = pd.Series(pd.NA, index=slots.index, dtype="Int64")
    slots.loc[ok, "H_ID"] = index.to_numpy()[where[ok]]
    slots.to_parquet(folder / "households.parquet", index=False)
    members = [(i, n, k) for i, row in enumerate(rows) for n, k in enumerate(row)]
    original = people[KEY+["code", "legs"]].copy()
    # Older pandas cannot merge nullable integer keys with float-valued survey IDs.
    original["H_ID"] = original.H_ID.astype("Int64")
    original["rank"] = original.groupby("H_ID").cumcount()
    out = pd.DataFrame(members, columns=["slot", "rank", "target_code"])
    out = out.merge(slots[["slot", "H_ID"]], on="slot", validate="m:1")
    out = out.merge(original, on=["H_ID", "rank"], how="left", validate="m:1")
    out.to_parquet(folder / "members.parquet", index=False)
    saved = pd.read_parquet(folder / "households.parquet")
    records = pd.read_parquet(folder / "members.parquet")
    pd.testing.assert_frame_equal(saved, slots, check_exact=True)
    pd.testing.assert_frame_equal(records, out, check_exact=True)
    if not records.P_ID.notna().eq(records.H_ID.notna()).all():
        raise ValueError("Partial household")
    used = records[records.H_ID.notna()]
    if used.duplicated(["slot", "P_ID"]).any():
        raise ValueError("Duplicate diary")
    assigned = saved.tier.to_numpy()[used.slot]
    role = np.asarray(ROLE)
    np.testing.assert_array_equal(role[assigned, used.target_code], role[assigned, used.code.astype(int)])
    for i in np.flatnonzero(ok):
        if resources[i] and any(x > y for x, y in zip(peak[where[i]], resources[i])):
            raise ValueError("Insufficient resources")


def run_arm(rows, cells, source, arm, seed, resources, context, folder, family=None):
    hs, people, pool, owners, peak, tables, days, trip_counts, train, test = context
    start = time.perf_counter()
    if arm == "Link":
        before = rows
        rows = repair(rows, resources, cells, tables)
        verify(before, rows, cells)
    where, grades = assign(rows, resources, tables)
    score = summarize(arm, where, grades, rows, resources, pool, owners, days, trip_counts, test)
    score["seconds"] = time.perf_counter()-start
    batch = [score]
    if arm == "Link":
        score["edited"] = sum(a != b for a, b in zip(before, rows))
        choice = balance(rows, resources, tables, grades, days, train, seed)
        np.testing.assert_array_equal(choice >= 0, where >= 0)
        final = summarize("Balance", choice, grades, rows, resources, pool, owners, days, trip_counts, test)
        final.update(edited=score["edited"], seconds=time.perf_counter()-start)
        persist(folder, cells, rows, choice, grades, people, owners, peak, resources, hs.index)
        batch.append(final)
        for label, target in [("Natural", None), ("Family", family)]:
            extra = time.perf_counter()
            new = family_repair(rows, resources, cells, tables, target)
            verify(rows, new, cells, family=True)
            _, levels = assign(new, resources, tables)
            if np.any((levels != 0) & (levels != grades)):
                raise ValueError("A family edit lost diary support")
            updated = balance(new, resources, tables, levels, days, train, seed)
            res = summarize(label, updated, levels, new, resources, pool, owners, days, trip_counts, test)
            res.update(seconds=score["seconds"]+time.perf_counter()-extra,
                       edited=sum(a != b for a, b in zip(before, new)))
            persist(folder.parent / (folder.name+"_"+label), cells, new, updated, levels,
                    people, owners, peak, resources, hs.index)
            demo = aggregate(matrix(new), cells, len(family))
            res["family_projection"] = demo[:, 26:]
            batch.append(res)
    else:
        persist(folder.parent / (folder.name+"_"+arm), cells, rows, where, grades,
                people, owners, peak, resources, hs.index)
    for record in batch:
        record.update(source=source, seed=seed)
    return batch


def aggregate(q, cells, n):
    ages = q[:, :20]+q[:, 20:]
    sizes = np.minimum(ages.sum(axis=1), 6)
    minor = ages[:, [0, 1, 2, 10, 11, 12]].sum(axis=1)
    adults = ages.sum(axis=1)-minor
    entries = np.column_stack([ages, np.eye(6, dtype=int)[sizes-1],
                               (adults == 1) & (minor > 0), (adults > 1) & (minor > 0), adults == 0])
    result = np.zeros((n, entries.shape[1]), np.int64)
    np.add.at(result, cells, entries)
    return result


def host(payload, reuse):
    """Produce anonymous aggregate checks and keep every diary and identifier on the host."""
    import base64
    import io
    import json
    import re
    import tempfile
    import sys
    import zipfile
    base = Path.home() / "prod100_sumo_20261219"
    diag = base / "diagnostics-mid-lod2"
    data = base / "prod-sumo125/eqasim-bs/eqasim-data/data/braunschweig"
    source = diag / "cleancensus-d-7b3v88nj/batch_034/data"
    h = pd.read_csv(source / "seed_households.csv")
    p = pd.read_csv(source / "seed_persons.csv")
    work = Path(tempfile.mkdtemp(prefix="cleancensus-o-", dir=diag))
    if reuse:
        if not re.fullmatch("cleancensus-o-[a-zA-Z0-9_-]+", reuse):
            raise ValueError("Invalid library name")
        lib = diag / reuse
    else:
        lib = work
        meta = make_library(data, h, p, lib)
        (lib / "library.json").write_text(json.dumps(meta))
    hs, people, legs, pool = library(lib)
    train, test = survey(data)
    owners = list(zip(hs.number_of_cars, hs.number_of_bicycles))
    peak = list(zip(*(peaks(legs, k).reindex(hs.index, fill_value=0) for k in (4, 2))))
    trip_counts = people.groupby("H_ID").legs.sum().loc[hs.index].to_numpy()
    days = np.zeros((len(hs), 4), dtype=int)
    np.add.at(days, (hs.index.get_indexer(people.H_ID), np.searchsorted([0, 2, 4], people.legs)), 1)
    idx = pd.Index(h.H_ID)
    original = roster(idx, p.H_ID, mid_codes(p))
    stats = dict(folder=work.name, library=lib.name, quality=json.loads((lib/"library.json").read_text()),
                 region=train.tolist(), city=test.tolist(), runs=[])
    with zipfile.ZipFile(io.BytesIO(base64.b64decode(payload))) as archive:
        config = json.loads(archive.read("config.json"))
        labels = pd.Index(config["cells"])
        family = pd.read_parquet(io.BytesIO(archive.read("family.parquet"))).to_numpy(float)
        if family.shape != (len(labels), 2) or not np.isfinite(family).all() or (family < 0).any():
            raise ValueError("Invalid family targets")
        pd.Series(labels, name="GITTER_ID_100m").to_frame().to_parquet(work / "cells.parquet")
        with zipfile.ZipFile(sys.stdout.buffer, "w", compression=zipfile.ZIP_DEFLATED) as result:
            for seed in config["seeds"]:
                for source in ("mid", "synpop"):
                    tables = None
                    for arm in ("M", "Repeat"):
                        name = f"{seed}_{source}_{arm}"
                        if source == "mid":
                            directory = config[name]
                            if not re.fullmatch("cleancensus-[mn]-[a-zA-Z0-9_-]+", directory):
                                raise ValueError("Invalid archive")
                            src = diag / directory
                            a = pd.read_parquet(src / (arm+"_assignment.parquet"))
                            delta = None if arm == "M" else pd.read_parquet(src / "Repeat_delta.parquet")
                            if delta is not None and list(delta.columns) != config["ages"]:
                                raise ValueError("Bad delta order")
                            q = rebuild(original, idx, a, delta)
                            if arm == "Repeat":
                                pd.DataFrame({"instance": a.index}).to_parquet(
                                    work / f"{seed}_mid_instances.parquet", index=False)
                            cells = labels.get_indexer(a.cell)
                            selected = h.iloc[idx.get_indexer(a.donor_id)]
                            resources = list(zip(selected.number_of_cars, selected.number_of_bicycles))
                            if tables is None:
                                tables = resources_catalog(pool, owners, peak,
                                    set(zip(h.number_of_cars, h.number_of_bicycles)), seed)
                        else:
                            record = pd.read_parquet(io.BytesIO(archive.read(name+".parquet")))
                            q = record.iloc[:, :40].to_numpy(np.int16)
                            cells = record.cell.to_numpy(int)
                            resources = [()]*len(cells)
                            if tables is None:
                                tables = catalog(pool, [()]*len(pool), seed)
                        if (cells < 0).any() or (cells >= len(labels)).any() or (q < 0).any():
                            raise ValueError("Bad member count or cell")
                        rows = signatures(q)
                        summary = aggregate(q, cells, len(labels))
                        expected = pd.read_parquet(io.BytesIO(archive.read(name+"_check.parquet")))
                        np.testing.assert_array_equal(summary[:, :26], expected.to_numpy())
                        result.writestr(name+".parquet", pd.DataFrame(summary[:, 26:],
                                         columns=["single", "multiple", "no_adult"]).to_parquet(index=False))
                        context = hs, people, pool, owners, peak, tables, days, trip_counts, train, test
                        for method in (["M"] if arm == "M" else ["Repeat", "Link"]):
                            scores = run_arm(rows, cells, source, method, seed, resources, context,
                                             work / f"{seed}_{source}", family)
                            for record in scores:
                                if "family_projection" in record:
                                    frame = pd.DataFrame(record.pop("family_projection"),
                                                         columns=["single", "multiple", "no_adult"])
                                    key = f"{seed}_{source}_{record['arm']}.parquet"
                                    result.writestr(key, frame.to_parquet(index=False))
                            stats["runs"].extend(scores)
            result.writestr("run.json", json.dumps(stats))
    (work / "run.json").write_text(json.dumps(stats))
    return stats



def recount(people, cells, n, reference=None):
    """Independently rebuild the 100 m margins from persisted member records."""
    q = roster(pd.RangeIndex(len(cells)), people.slot, people.target_code)
    if not np.isin(q.sum(axis=1), range(1, 9)).all() or (cells < 0).any() or (cells >= n).any():
        raise ValueError("Invalid persisted households")
    summary = aggregate(q, cells, n)
    if reference is not None:
        before, totals = reference
        np.testing.assert_array_equal(q[:, 20:], before[:, 20:])
        np.testing.assert_array_equal(q.sum(axis=1), before.sum(axis=1))
        np.testing.assert_array_equal(q[:, [8, 9, 18, 19]].sum(axis=1), before[:, [8, 9, 18, 19]].sum(axis=1))
        np.testing.assert_array_equal(summary[:, :26], totals[:, :26])
    return q, summary


def audit_host(work_name, archives):
    """Reopen recorded outputs and compare weighting alone on unchanged Repeat slots."""
    import json
    import re
    import sys
    import io
    import zipfile
    import tempfile
    base = Path.home() / "prod100_sumo_20261219"
    diag = base / "diagnostics-mid-lod2"
    data = base / "prod-sumo125/eqasim-bs/eqasim-data/data/braunschweig"
    if not re.fullmatch("cleancensus-o-[a-zA-Z0-9_-]+", work_name):
        raise ValueError("Invalid run")
    work = diag / work_name
    info = json.loads((work / "run.json").read_text())
    if not re.fullmatch("cleancensus-o-[a-zA-Z0-9_-]+", info["library"]):
        raise ValueError("Invalid library")
    hs, people, legs, pool = library(diag / info["library"])
    h = pd.read_csv(diag / "cleancensus-d-7b3v88nj/batch_034/data/seed_households.csv").set_index("H_ID")
    owners = list(zip(hs.number_of_cars, hs.number_of_bicycles))
    peak = list(zip(*(peaks(legs, k).reindex(hs.index, fill_value=0) for k in (4, 2))))
    trip_counts = people.groupby("H_ID").legs.sum().loc[hs.index].to_numpy()
    days = np.zeros((len(hs), 4), dtype=int)
    np.add.at(days, (hs.index.get_indexer(people.H_ID), np.searchsorted([0, 2, 4], people.legs)), 1)
    train, test = survey(data)
    np.testing.assert_allclose(info["city"], test)
    np.testing.assert_allclose(info["region"], train)
    labels = pd.read_parquet(work / "cells.parquet")
    weighted = Path(tempfile.mkdtemp(prefix="cleancensus-o-weights-", dir=diag))
    modes = np.zeros((len(hs), 4), dtype=int)
    # MiD imputed main mode 3 and 4 are passengers and drivers, respectively.
    np.add.at(modes, (hs.index.get_indexer(legs.H_ID), np.array([0, 0, 1, 3, 3, 2])[legs.hvm_imp]), 1)
    by_mode = []

    def count_modes(selected, method, expected):
        counts = modes[selected[selected >= 0]].sum(axis=0)
        if counts.sum() != expected:
            raise ValueError("Missing or repeated trips in mode shares")
        by_mode.append(dict(seed=int(seed), source=source, arm=method,
                            **dict(zip(["walk", "bike", "transit", "motor"], counts.tolist()))))
    records = pd.DataFrame(info["runs"]).set_index(["seed", "source", "arm"], verify_integrity=True)
    stats = []
    with zipfile.ZipFile(sys.stdout.buffer, "w", compression=zipfile.ZIP_DEFLATED) as result:
        for seed, source in records.index.droplevel(2).unique():
            key = f"{seed}_{source}"
            original = None
            for arm, suffix in (("M", "_M"), ("Repeat", "_Repeat"), ("Balance", ""),
                                ("Natural", "_Natural"), ("Family", "_Family")):
                path = work / (key+suffix)
                slots = pd.read_parquet(path / "households.parquet")
                members = pd.read_parquet(path / "members.parquet")
                np.testing.assert_array_equal(slots.slot, np.arange(len(slots)))
                cells = slots.cell.to_numpy()
                q, summary = recount(members, cells, len(labels), original)
                if arm == "Repeat":
                    original, initial = (q, summary), cells
                elif arm != "M":
                    np.testing.assert_array_equal(cells, initial)
                flag = slots.tier.ge(0)
                linked = members[members.H_ID.notna()]
                np.testing.assert_array_equal(members.H_ID.notna(), flag.to_numpy()[members.slot])
                np.testing.assert_array_equal(linked.H_ID, slots.H_ID.to_numpy()[linked.slot])
                observed = linked.merge(people.astype({"H_ID": "Int64"})[KEY+["code", "legs"]],
                                        on=KEY, how="left", suffixes=["", "_src"], validate="m:1")
                if observed.duplicated(["slot", "P_ID"]).any() or observed.legs_src.isna().any():
                    raise ValueError("Nonunique or missing diary linkage")
                np.testing.assert_array_equal(observed.legs, observed.legs_src)
                np.testing.assert_array_equal(observed.code, observed.code_src)
                tier = slots.tier.to_numpy()[observed.slot]
                role = np.asarray(ROLE)
                np.testing.assert_array_equal(role[tier, observed.code.astype(int)],
                                              role[tier, observed.target_code])
                np.testing.assert_array_equal(linked.groupby("slot").size(),
                                              hs.loc[slots.loc[flag, "H_ID"].astype(int), "H_GR"])
                row = records.loc[seed, source, arm]
                if row.matched != flag.sum() or row.people != len(linked) or row.direct != linked.legs.sum():
                    raise ValueError("Unreproducible coverage")
                counts = np.bincount(np.searchsorted([0, 2, 4], linked.legs), minlength=4)
                np.testing.assert_allclose(50*np.abs(counts/counts.sum()-test).sum(), row.tv_pct)
                selected_hh = hs.index.get_indexer(slots.loc[flag, "H_ID"].astype(int))
                if (selected_hh < 0).any():
                    raise ValueError("Unknown diary household")
                count_modes(selected_hh, arm, row.direct)
                if arm == "Balance":
                    control, tiers = assign(signatures(q), resources, tables)
                    np.testing.assert_array_equal(tiers, slots.tier)
                    count_modes(control, "Link", records.loc[seed, source, "Link"].direct)
                frame = pd.DataFrame(summary)
                frame.insert(0, "cell", labels.GITTER_ID_100m)
                result.writestr(key+"_"+arm+".parquet", frame.rename(columns=str).to_parquet(index=False))
                if arm != "Repeat":
                    continue
                rows = signatures(q)
                if source == "mid":
                    archive = archives[key]
                    if not re.fullmatch("cleancensus-n-[a-zA-Z0-9_-]+", archive):
                        raise ValueError("Invalid Repeat archive")
                    a = pd.read_parquet(diag / archive / "Repeat_assignment.parquet")
                    np.testing.assert_array_equal(pd.read_parquet(work / (key+"_instances.parquet")).instance, a.index)
                    selected = h.loc[a.donor_id]
                    resources = list(zip(selected.number_of_cars, selected.number_of_bicycles))
                else:
                    resources = [()]*len(rows)
                tables = (resources_catalog(pool, owners, peak, resources, seed) if source == "mid"
                          else catalog(pool, [()]*len(pool), seed))
                start = time.perf_counter()
                baseline, grades = assign(rows, resources, tables)
                np.testing.assert_array_equal(grades, slots.tier)
                np.testing.assert_array_equal(hs.index.to_numpy()[baseline[flag]], slots.loc[flag, "H_ID"])
                choice = balance(rows, resources, tables, grades, days, train, seed)
                trial = summarize("Weights", choice, grades, rows, resources, pool, owners, days, trip_counts, test)
                trial.update(seed=int(seed), source=source, seconds=time.perf_counter()-start, edited=0)
                count_modes(choice, "Weights", trial["direct"])
                persist(weighted / key, cells, rows, choice, grades, people, owners, peak, resources, hs.index)
                stats.append(trial)
        result.writestr("weights.json", json.dumps(dict(weights=stats, modes=by_mode, archive=weighted.name)))
