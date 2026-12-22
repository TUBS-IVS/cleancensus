"""Calibrate public SynPop-DE household types and compare whole households on fixed cells."""
from __future__ import annotations

import argparse
import hashlib
import json
import time
import urllib.request

import numpy as np
import pandas as pd
from scipy import sparse
from scipy.optimize import linprog

from cleancensus.tenure import HH_ADJ_100
from tools.bs_extract import AGE_STARTS, CELL, PARENT, TARGET
from tools.joint_pilot import ROOT, catalog, peak_memory_mib

SOURCE = "synthetic_population_03101.parquet"
DIGEST = "fe517d9eb511e15547647fd40bc1c449066aa46f371f62e98e9b01d34f07a488"
AGE = [f"{s}{i}" for s in "MF" for i in range(10)]
SIZES = [f"size{k}" for k in range(1, 7)]
SENIOR = ["older", "mixed", "younger"]
BUILDING = ["building0", "building1", "building2"]
FEATURES = ["persons", *SIZES, *SENIOR, *BUILDING, *AGE]
METRICS = {"persons": ["persons"], "households": ["households"], "sizes": SIZES,
           "senior": SENIOR, "mixed": ["mixed"], "building_proxy": BUILDING,
           "age_sex": AGE, "age_and_size": AGE + SIZES}


def donors(persons):
    """Keep the original members together, including 7- and 8-person households."""
    if (persons.empty or persons.household_id.isna().any() or not persons.ags.eq("03101").all()
            or not persons.gender.isin([1, 2]).all() or not persons.age_group.isin(range(10)).all()
            or not persons.building_type.isin(range(1, 5)).all()):
        raise ValueError("Invalid SynPop-DE records")
    ids = persons.household_id
    size = persons.groupby("household_id").size()
    if not ids.map(size).eq(persons.household_size).all():
        raise ValueError("Inconsistent donor roster")
    old = persons.age_group.ge(8).groupby(ids).sum()
    b = persons.groupby("household_id").building_type
    if b.nunique().gt(1).any():
        raise ValueError("Inconsistent building type")
    out = pd.DataFrame({"persons": size, "older": old.eq(size), "mixed": old.between(1, size-1),
                        "younger": old.eq(0), "old_count": old, "building": b.first()})
    for k in range(1, 7):
        out[f"size{k}"] = size.clip(upper=6).eq(k)
    for k, types in enumerate(([1, 2], [3], [4])):
        out[f"building{k}"] = out.building.isin(types)
    for code, sex in enumerate("MF", 1):
        for i in range(10):
            out[f"{sex}{i}"] = (persons.gender.eq(code) & persons.age_group.eq(i)).groupby(ids).sum()
    return out.astype(int)


def load_donors():
    file = TARGET / SOURCE
    if not file.exists():
        with urllib.request.urlopen(f"https://data.synpop.de/03101/{SOURCE}", timeout=60) as response:
            data = response.read(30212999)
        if hashlib.sha256(data).hexdigest() != DIGEST:
            raise ValueError("Unexpected SynPop version")
        file.write_bytes(data)
    if hashlib.sha256(file.read_bytes()).hexdigest() != DIGEST:
        raise ValueError("Unexpected SynPop file checksum")
    people = pd.read_parquet(file, columns=["ags", "household_id", "person_id", "gender", "age_group",
                                            "building_type", "household_size"])
    if not people.person_id.is_unique:
        raise ValueError("Duplicate person")
    return donors(people)


def transport(prior, rows, columns):
    """Fit a nonnegative transport table with prescribed row and column masses."""
    if (not np.isclose(rows.sum(), columns.sum(), rtol=0, atol=1e-6)
            or not all(np.isfinite(v).all() and (v >= 0).all() for v in [prior, rows, columns])):
        raise ValueError("Invalid transport margins")
    if not rows.sum():
        return np.zeros_like(prior, dtype=float)
    x = np.maximum(prior.astype(float), 1e-10)
    for _ in range(2000):
        x *= columns / np.maximum(1e-15, x.sum(axis=0))
        x *= (rows / np.maximum(1e-15, x.sum(axis=1)))[:, None]
        if np.max(np.abs(x.sum(axis=0) - columns)) < 1e-7:
            return x
    raise RuntimeError("Transport did not converge")


def integerize(fitted, rows, columns):
    """Round cell-by-type flows with integral margins via a bipartite flow LP."""
    m, n = fitted.shape
    out = np.floor(fitted).astype(int)
    a, b = rows - out.sum(axis=1), columns - out.sum(axis=0)
    if a.sum() != b.sum() or (a < 0).any() or (b < 0).any():
        raise ValueError("Incompatible integer totals")
    if a.sum():
        i, j = np.nonzero((a[:, None] > 0) & (b[None, :] > 0))
        k = np.arange(len(i))
        matrix = sparse.coo_matrix((np.ones(len(k)*2), (np.r_[i, m+j], np.r_[k, k])),
                                   shape=(m+n, len(k))).tocsr()
        sol = linprog(out[i, j] - fitted[i, j], A_eq=matrix, b_eq=np.r_[a,b],
                      bounds=(0, 1), method="highs-ds")
        if not sol.success:
            raise RuntimeError(sol.message)
        out[i, j] += np.rint(sol.x).astype(int)
    if not np.array_equal(out.sum(axis=0), columns) or not np.array_equal(out.sum(axis=1), rows):
        raise RuntimeError("Rounded household quotas disagree")
    return out


def assign(locations, slot_types, donor_types, rows, target, weights, rng):
    """Match sampled members to slots of the same type by residual feature needs."""
    if not np.array_equal(np.sort(slot_types), np.sort(donor_types)):
        raise ValueError("Slot type mismatch")
    residual = target.astype(float).copy()
    selected = np.full(len(locations), -1, dtype=int)
    if len(locations) != len(slot_types):
        raise ValueError("Slot count mismatch")
    for kind in rng.permutation(np.unique(slot_types)):
        available = np.flatnonzero(donor_types == kind)
        placed = np.flatnonzero(slot_types == kind)
        pending = np.bincount(locations[placed], minlength=len(target))
        order = np.argsort(locations[placed], kind="stable")
        start = np.cumsum(pending) - pending
        for donor in rng.permutation(available):
            options = np.flatnonzero(pending)
            delta = rows[donor]
            cost = (np.abs(residual[options] - delta) - np.abs(residual[options])) @ weights
            cell = options[cost.argmin()]
            residual[cell] -= delta
            pending[cell] -= 1
            selected[placed[order[start[cell] + pending[cell]]]] = donor
    if (selected < 0).any():
        raise RuntimeError("Unassigned household")
    return selected


def errors(observed, target, columns):
    if (not target.index.is_unique or not observed.index.is_unique
            or not target.index.sort_values().equals(observed.index.sort_values())):
        raise ValueError("Different cells")
    x = observed.loc[target.index, columns].to_numpy(dtype=float)
    y = target[columns].to_numpy(dtype=float)
    if not np.isfinite(x).all() or not np.isfinite(y).all():
        raise ValueError("Missing or infinite counts")
    diff = np.abs(x - y)
    return {"target": y.sum(), "actual": x.sum(), "abs_error": diff.sum(),
            "wape_pct": 100 * diff.sum()/y.sum() if y.sum() else np.nan,
            "p95": np.percentile(diff.sum(axis=1), 95), "max": diff.sum(axis=1).max()}


# Weights are fixed before evaluating the held-out MiD outcomes. Dwelling stock
# only proxies the building mix of occupied homes.
COST = np.array([2., *([1.]*6), *([1.]*3), *([.25]*3), *([.5]*20)])


def controls(cells):
    """Match the published SynPop age groups by summing single-year controls."""
    ars = next(c for c in cells if c.endswith("_ARS"))
    frame = cells.loc[cells[ars].str.startswith("03101", na=False)].set_index(CELL, verify_integrity=True).sort_index()
    spec = {s.name: s.child_cat_cols for s in catalog()}
    out = pd.DataFrame({"households": frame[HH_ADJ_100], "persons": frame.POP_TOTAL_100m_adj,
                        "parent": frame[PARENT]}, index=frame.index)
    out[SIZES] = frame[spec["Haushaltsgroesse"]].astype(float)
    out[SENIOR] = frame[spec["HH_Seniorenstatus"]].astype(float)
    stock = frame[spec["Whg_Gebaeudetyp"]].astype(float)
    counts = np.column_stack([stock.iloc[:, :6].sum(axis=1), stock.iloc[:, 6:9].sum(axis=1), stock.iloc[:, 9]])
    shares = counts / np.maximum(counts.sum(axis=1, keepdims=True), 1e-12)
    out[BUILDING] = shares * out.households.to_numpy()[:, None]
    for sex in "MF":
        for i, (start, end) in enumerate(zip(AGE_STARTS, AGE_STARTS[1:] + [101])):
            out[f"{sex}{i}"] = frame[[f"{sex}_AGE_{k}" for k in range(start, end)]].astype(float).sum(axis=1, skipna=False)
    if not np.isfinite(out[FEATURES + ["households"]]).all().all() or out.parent.isna().any():
        raise ValueError("Missing control")
    np.testing.assert_allclose(out[AGE].sum(axis=1), out.persons, atol=1e-4, rtol=1e-6)
    return out


def _normalize(flow, totals):
    return flow * (totals / np.maximum(flow.sum(axis=1), 1e-15))[:, None]


def _prior(target, totals, means, frequencies):
    """Multiplicative updates for soft features, followed by exact quota projection."""
    flow = np.outer(totals, frequencies / frequencies.sum())
    contribution = (means * COST) / (means @ COST)[:, None]
    for _ in range(32):
        ratios = np.log((target + .05) / (flow @ means + .05))
        flow = _normalize(flow * np.exp(.75 * ratios @ contribution.T), totals)
    return flow


def _apportion(x, total):
    quota = x / x.sum() * total
    result = np.floor(quota).astype(int)
    extra = total - result.sum()
    result[np.argsort(result-quota, kind="stable")[:extra]] += 1
    return result


def _draw(counts, type_ids, rng):
    """Sample every template at most once until its type's pool is exhausted."""
    picks = []
    for kind, n in enumerate(counts):
        if not n:
            continue
        pool = np.flatnonzero(type_ids == kind)
        cycles, rest = divmod(n, len(pool))
        picks.extend([np.tile(pool, cycles), rng.choice(pool, rest, replace=False)])
    return np.concatenate(picks)


def improve(rows, where, target, weights, rng, *, strata=None):
    """Exchange whole households inside one parent if both cells together improve."""
    take = np.arange(len(where))
    residual = -target.astype(float)
    np.add.at(residual, where, rows)
    if len(target) < 2:
        return take
    if strata is not None:
        # Match only within equal employment profiles. Rotate unpaired donors randomly.
        _, labels, sizes = np.unique(strata, axis=0, return_inverse=True, return_counts=True)
        labels = labels.ravel()
        offsets = np.arange(len(where)) - np.repeat(np.cumsum(sizes)-sizes, sizes)
        first = np.flatnonzero((offsets % 2 == 0) & (offsets + 1 < np.repeat(sizes, sizes)))
    for _ in range(80):
        order = rng.permutation(len(where))
        if strata is None:
            a, b = order[:len(order)//2], order[len(order)//2:2*(len(order)//2)]
        else:
            order = order[np.argsort(labels[order], kind="stable")]
            a, b = order[first], order[first+1]
        i, j = where[a], where[b]
        move = rows[take[b]] - rows[take[a]]
        gain = (np.abs(residual[i]) + np.abs(residual[j]) -
                np.abs(residual[i] + move) - np.abs(residual[j] - move)) @ weights
        candidates = np.flatnonzero((gain > 1e-8) & (i != j))
        if not len(candidates):
            continue
        ranked = candidates[np.argsort(-gain[candidates], kind="stable")]
        free = np.ones(len(target), dtype=bool)
        accepted = []
        for pair in ranked:
            if free[i[pair]] and free[j[pair]]:
                free[i[pair]] = free[j[pair]] = False
                accepted.append(pair)
        residual[i[accepted]] += move[accepted]
        residual[j[accepted]] -= move[accepted]
        take[a[accepted]], take[b[accepted]] = take[b[accepted]], take[a[accepted]]
    return take


def allocate(hh, ref, quotas, mode, seed):
    """Fit types on the city subset of each parent and allocate intact households."""
    if mode not in {"weighted", "original"}:
        raise ValueError(mode)
    if not np.isfinite(quotas).all() or (quotas < 0).any() or not (quotas == np.rint(quotas)).all():
        raise ValueError("Invalid household quota")
    quotas = quotas.astype(int)
    rng = np.random.default_rng(seed)
    types = hh.groupby(["persons", "old_count", "building"], sort=True)
    codes = types.ngroup().to_numpy()
    frequencies = np.bincount(codes)
    means = hh.groupby(codes)[FEATURES].mean().to_numpy()
    n = ref.households.to_numpy(float)
    target = ref[FEATURES].to_numpy(float)
    groups = list(ref.groupby("parent", sort=True).indices.values())
    km_targets = np.stack([target[ix].sum(axis=0) for ix in groups])
    km_n = np.array([n[ix].sum() for ix in groups])
    km_int = np.array([quotas[ix].sum() for ix in groups])
    km = _prior(km_targets, km_n, means, frequencies)
    if mode == "original":
        km = transport(km, km_n, n.sum() * frequencies / frequencies.sum())
    city_int = _apportion(km.sum(axis=0), int(quotas.sum()))
    km_integer = integerize(transport(km, km_int, city_int), km_int, city_int)
    draw = _draw(city_int, codes, rng)
    by_type = [iter(rng.permutation(draw[codes[draw] == kind])) for kind in range(len(frequencies))]
    observed = np.zeros_like(target)
    expected = np.zeros_like(target)
    roster = hh[FEATURES].to_numpy()
    selected, locations = [], []
    for k, ix in enumerate(groups):
        if km_n[k] == 0 and not km_int[k]:
            continue
        local = _prior(target[ix], n[ix], means, frequencies)
        flow = transport(local, n[ix], km[k])
        expected[ix] = flow @ means
        if not km_int[k]:
            continue
        continuous = transport(flow, quotas[ix], km_integer[k])
        slots = integerize(continuous, quotas[ix], km_integer[k])
        row, kind = np.nonzero(slots)
        where = np.repeat(row, slots[row, kind])
        what = np.repeat(kind, slots[row, kind])
        donor = np.array([next(by_type[t]) for t in what])
        order = assign(where, what, what, roster[donor], target[ix], COST, rng)
        chosen = donor[order]
        chosen = chosen[improve(roster[chosen], where, target[ix], COST, rng)]
        np.add.at(observed, ix[where], roster[chosen])
        locations.extend(ix[where])
        selected.extend(chosen)
    if not np.array_equal(np.bincount(locations, minlength=len(ref)), quotas):
        raise RuntimeError("Assignment changed quotas")
    assignment = pd.DataFrame({CELL: ref.index.take(locations), "synpop_id": hh.index.take(selected)})
    return (pd.DataFrame(expected, index=ref.index, columns=FEATURES).assign(households=n),
            pd.DataFrame(observed, index=ref.index, columns=FEATURES).assign(households=quotas), assignment)



def shuffle_within_size(mapping, ref, templates, seed, *, keep_sizes=True):
    """Randomize households within each square, optionally preserving cell sizes."""
    where = mapping[CELL]
    assigned = templates.loc[mapping.synpop_id, FEATURES].reset_index(drop=True)
    shuffled = assigned.copy()
    rng = np.random.default_rng(seed)
    keys = [where.map(ref.parent)]
    if keep_sizes:
        keys.append(assigned.persons.clip(upper=6))
    for indices in assigned.groupby(keys).indices.values():
        shuffled.iloc[indices] = assigned.iloc[rng.permutation(indices)].to_numpy()
    shuffled["households"] = 1
    return shuffled.groupby(where).sum().reindex(ref.index, fill_value=0)


def common_ages(frame):
    """Collapse the ten SynPop groups into six bands shared with archived targets."""
    starts = [0, 2, 3, 5, 6, 7, 10]
    return pd.DataFrame({
        f"{sex}_{a}": frame[[f"{sex}{i}" for i in range(a, b)]].sum(axis=1, skipna=False)
        for sex in "MF" for a, b in zip(starts, starts[1:])
    })


def evaluate(outputs, ref, folder):
    records = []
    for arm, obs in outputs.items():
        for level in ("100m", "1km", "city"):
            if level == "100m":
                a, b = obs, ref
            else:
                key = ref.parent if level == "1km" else np.zeros(len(ref))
                a = obs.groupby(key).sum(numeric_only=True)
                b = ref.groupby(key).sum(numeric_only=True)
            for metric, columns in METRICS.items():
                records.append(dict(arm=arm, level=level, metric=metric, n=len(a),
                                    **errors(a, b, columns)))
            x, y = common_ages(a), common_ages(b)
            records.append(dict(arm=arm, level=level, metric="common_age_sex", n=len(a),
                                **errors(x, y, list(y))))
        for flag, mask in {"1-5": (ref.households>0) & (ref.households<=5),
                           ">5": ref.households>5}.items():
            if mask.any():
                records.append(dict(arm=arm, level=flag, metric="persons", n=mask.sum(),
                                    **errors(obs.loc[mask], ref.loc[mask], ["persons"])))
    report = pd.DataFrame(records)
    if folder is not None:
        report.to_csv(folder / "metrics.csv", index=False)
    return report


def sensitivity(seed):
    """Reuse the first allocation and check two further seeds against the original targets."""
    start = time.perf_counter()
    folder = ROOT / f"synpop-{seed}"
    ref = controls(pd.read_parquet(TARGET / "cells.parquet"))
    pd.testing.assert_frame_equal(ref, pd.read_parquet(folder / "reference.parquet"), check_exact=True)
    templates = load_donors()
    source = pd.read_parquet(TARGET / "mid.parquet")
    quotas = source[source.arm.eq("base")].set_index(CELL).quota.loc[ref.index].to_numpy()
    fixed = ["parent", "households", "persons", *AGE]
    arms = {"C": ref}
    for name in ("households", "half", "age"):
        fitted = controls(pd.read_parquet(ROOT / name / "cells.parquet"))
        pd.testing.assert_frame_equal(ref[fixed], fitted[fixed], check_exact=True)
        arms["C_" + name] = fitted
    results = []
    for s in range(seed, seed+3):
        outputs = {}
        for label, inputs in arms.items():
            if s == seed and label in ("C", "C_age"):
                actual = pd.read_parquet(folder / f"{label}.parquet")
                mapping = pd.read_parquet(folder / f"{label}_assignment.parquet")
            else:
                _, actual, mapping = allocate(templates, inputs, quotas, "weighted", s)
            np.testing.assert_array_equal(actual.households, quotas)
            outputs[label] = actual
            if label == "C":
                outputs["random_km"] = shuffle_within_size(mapping, ref, templates, s, keep_sizes=False)
            print(s, label, flush=True)
        results.append(evaluate(outputs, ref, None).assign(seed=s))
    pd.concat(results).to_csv(folder / "sensitivity.csv", index=False)
    print("seconds", time.perf_counter()-start, "peak MiB", peak_memory_mib())


def run(seed, first=False):
    start = time.perf_counter()
    ref = controls(pd.read_parquet(TARGET / "cells.parquet"))
    improved = controls(pd.read_parquet(ROOT / "age/cells.parquet"))
    if first:
        group = ref.parent.value_counts().idxmax()
        ref = ref[ref.parent.eq(group)]
        improved = improved.loc[ref.index]
    pd.testing.assert_frame_equal(ref[["parent", "households", "persons", *AGE]],
                                  improved[["parent", "households", "persons", *AGE]], check_exact=True)
    baseline = pd.read_parquet(TARGET / "mid.parquet")
    base = baseline[baseline.arm == "base"].set_index(CELL, verify_integrity=True).loc[ref.index]
    if not base[AGE].sum(axis=1).eq(base.persons).all() or not base[SIZES].sum(axis=1).eq(base.households).all():
        raise ValueError("Inconsistent MiD reference")
    templates = load_donors()
    folder = ROOT / ("synpop-example" if first else f"synpop-{seed}")
    folder.mkdir(exist_ok=True, parents=True)
    outputs = {"mid": base[FEATURES+["households"]]}
    info = {"seed": seed, "source_sha256": DIGEST, "city_cells": len(ref),
            "templates": len(templates), "persons": int(templates.persons.sum()),
            "quota_mismatches": int(base.quota.ne(base.households).sum())}
    ref.to_parquet(folder / "reference.parquet")
    for label, inputs, mode in [("C", ref, "weighted"), ("C_age", improved, "weighted"),
                                ("original", ref, "original")]:
        t = time.perf_counter()
        fractional, observed, mapping = allocate(templates, inputs, base.quota.to_numpy(), mode, seed)
        mapping.to_parquet(folder / f"{label}_assignment.parquet", index=False)
        independent = templates.loc[mapping.synpop_id, FEATURES].groupby(mapping[CELL].to_numpy()).sum()
        pd.testing.assert_frame_equal(independent.reindex(ref.index, fill_value=0).astype(float),
                                      observed[FEATURES], check_names=False)
        outputs[label] = observed
        outputs[label+"_fractional"] = fractional
        if label == "C":
            outputs["random_size"] = shuffle_within_size(mapping, ref, templates, seed)
        counts = mapping.synpop_id.value_counts()
        info[label] = {"unique": len(counts), "max_reuse": int(counts.max()),
                       "seconds": time.perf_counter()-t}
        print(label, info[label], flush=True)
        for key in outputs:
            outputs[key].to_parquet(folder / f"{key}.parquet")
        report = evaluate(outputs, ref, folder)
        info["elapsed_seconds"] = time.perf_counter()-start
        info["peak_mib"] = peak_memory_mib()
        (folder / "run.json").write_text(json.dumps(info, indent=2), encoding="utf-8")
    print(report[report.level.eq("100m")].pivot(index="arm",columns="metric",values="wape_pct").round(3).to_string())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=1234)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--first-group", action="store_true")
    modes.add_argument("--sensitivity", action="store_true")
    args = parser.parse_args()
    if args.sensitivity:
        sensitivity(args.seed)
    else:
        run(args.seed, args.first_group)
