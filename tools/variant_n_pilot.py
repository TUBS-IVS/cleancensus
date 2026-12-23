"""Compare search policies, integer programs and new household profiles from the same frozen H at equal wall time."""
from __future__ import annotations

import argparse
import base64
import inspect
import io
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time
import zipfile

import numpy as np
import pandas as pd

from tools.bs_extract import AGE_STARTS, TARGET, aggregate_mid
from tools.joint_pilot import ROOT
from tools.synpop_pilot import AGE, BUILDING, FEATURES, SENIOR, SIZES, SOURCE, errors, load_donors
from tools.variant_d_evaluate import BIKES, CARS, EMPLOYED, mobility
from tools.variant_e import aggregate
from tools.variant_e_pilot import D_RUN, WORK8, fingerprint, worker_proxy
from tools.variant_f_pilot import LABELS, check_result, inputs
from tools import variant_gh_pilot as gh
from tools import variant_hplus as hp
from tools import variant_hplus_pilot as prior
from tools import variant_m_pilot as m
from tools import variant_n as n
from tools.variant_hplus_pilot import verify
from tools.variant_m import Square, squares, warmup
from tools.variant_n import FOLLOWUPS, SYNTHETIC, VARIANTS, enrich, experiment, profiles, verify_profiles

OUT = ROOT / "variant-n"
BUDGET = 30.


def destination(seed):
    return OUT if seed == 1234 else OUT / f"seed-{seed}"


def warm_kernels(single_thread=True):
    """Compile each kernel on artificial data before measuring any arm.

    HiGHS keeps the thread pool of the first solve in a process, so ``single_thread``
    must match the solves around this call.
    """
    warmup()
    x = np.zeros((4, 33), dtype=np.int64)
    x[:, 0] = x[:, 18] = [1, 3, 2, 2]
    x[np.arange(4), x[:, 0]] = 1
    x[:, [9, 10]] = 1
    jobs = np.zeros((4, 8), dtype=np.int64)
    hist = np.zeros((2, 7), dtype=np.int64)
    hist[:, 0] = 2
    goal = np.stack([x[2:].sum(axis=0), x[:2].sum(axis=0)]).astype(float)
    part, = squares(x, jobs, np.array([0, 0, 1, 1]), np.zeros(2, int), goal, hist)
    inactive = x[:, 13:].copy()
    freq, _ = profiles(x, inactive)
    for arm in ("Generate", "Fusion"):
        enrich(part, part.initial, inactive, jobs, freq, 8, arm, 42, .2, single_thread=single_thread)


def audit(rows, goal, arms, budget, workers):
    occupied = goal.loc[goal.quota > 0, "parent"].nunique()
    if len(rows) != len(arms) or {r["arm"] for r in rows} != set(arms):
        raise ValueError("Missing or repeated arm")
    for r in rows:
        arm = r["arm"]
        if (r["budget"] != budget or r["workers"] != workers or r["covered"] != occupied
                or not np.isfinite([r["prepared"], r["last"], r["elapsed"]]).all()
                or not 0 <= r["prepared"] < budget <= r["elapsed"] or not 0 <= r["last"] <= budget
                or (r["q_updates"] > 0) != (arm in ("RL", "Fusion", "Repeat"))
                or r["q_updates"] != np.sum(r["actions"])
                or (arm not in SYNTHETIC and (r["modified"] or r["transfers"] or r["recombined"]))):
            raise ValueError(f"Bad coverage, timing or model activity: {arm}")


def reconstruct(x, inactive, index, delta, area, cap):
    """Rebuild changed age profiles, deriving sizes independently of the search."""
    if (not delta.index.is_unique or not delta.index.isin(index).all()
            or list(delta.columns) != AGE or not np.isfinite(delta).all().all() or (delta % 1).any().any()):
        raise ValueError("Invalid changes to member profiles")
    pos = index.get_indexer(delta.index)
    after, free = x.copy(), inactive.copy()
    after[pos, 13:] += delta.to_numpy(np.int64)
    free[pos] += delta.to_numpy(np.int64)
    after[:, 0] = after[:, 13:].sum(axis=1)
    after[:, 1:7] = np.eye(6)[np.minimum(after[:, 0], 6)-1]
    verify_profiles(x, inactive, after, free, area, cap)
    return after, free


def assign(mapping, pool, inactive, spec, seed, workers, budget, arms, source, folder):
    goal, hist = spec
    if (not mapping.index.is_unique or not pool.index.is_unique or not mapping.cell.isin(goal.index).all()
            or not mapping.donor_id.isin(pool.index).all()):
        raise ValueError("Invalid H assignment")
    km = pd.factorize(goal.parent, sort=True)[0]
    cell = goal.index.get_indexer(mapping.cell)
    jobs = EMPLOYED if source == "mid" else WORK8
    fields = FEATURES + (CARS+BIKES if source == "mid" else []) + jobs
    rows = pool.loc[mapping.donor_id, fields]
    if not np.isfinite(rows).all().all() or (rows % 1).any().any():
        raise ValueError("Non-integer template features")
    integer = rows.to_numpy(dtype=np.int64)
    start = aggregate(integer, cell, goal, fields)
    workforce = rows[jobs].to_numpy(dtype=np.int64)
    workers_per_hh = workforce.sum(axis=1)
    actual = np.zeros_like(hist.to_numpy(), dtype=int)
    np.add.at(actual, (cell, workers_per_hh), 1)
    np.testing.assert_array_equal(actual, hist)
    x = rows[FEATURES].to_numpy(dtype=np.int64)
    inc = inactive.loc[mapping.donor_id].to_numpy(dtype=np.int64)
    np.testing.assert_array_equal(x[:, 0]-inc.sum(axis=1), workers_per_hh)
    cap = int(x[:, 0].max())
    verify_profiles(x, inc, x, inc, km[cell], cap)
    t = time.perf_counter()
    parts = squares(x, workforce, cell, km, goal[FEATURES].to_numpy(float), actual)
    warm_kernels()
    stats = dict(warmup_seconds=time.perf_counter()-t, runs=[], directory=str(folder), cap=cap)
    frames = {"H": start}
    # Reserve time for refinement on the older SciPy solver on the MiD host.
    solver_limit = .05 if source == "mid" else .22
    for arm in np.roll(arms, (seed-1234)*2 + int(source == "mid")):
        arm = str(arm)
        updated, new, free, cost = experiment(parts, cell, x, inc, workforce, arm, seed, workers,
                                             budget, cap, solver_limit, single_thread=True)
        post = time.perf_counter()
        np.testing.assert_array_equal(km[updated], km[cell])
        counts = np.zeros_like(actual)
        np.add.at(counts, (updated, workers_per_hh), 1)
        np.testing.assert_array_equal(counts, actual)
        changed = np.any(new != x, axis=1)
        delta = pd.DataFrame(new[changed, 13:]-x[changed, 13:], columns=AGE, index=mapping.index[changed])
        delta_path = folder / (arm+"_delta.parquet")
        delta.to_parquet(delta_path, index=True)
        rebuilt, people = reconstruct(x, inc, mapping.index, pd.read_parquet(delta_path), km[cell], cap)
        np.testing.assert_array_equal(rebuilt, new)
        np.testing.assert_array_equal(people, free)
        assigned = mapping[["donor_id", "cell"]].rename(columns={"cell": "before_cell"})
        assigned["cell"] = goal.index.take(updated)
        path = folder / (arm+"_assignment.parquet")
        assigned.to_parquet(path, index=True)
        saved = pd.read_parquet(path)
        pd.testing.assert_frame_equal(saved, assigned, check_exact=True)
        data = integer.copy()
        data[:, :33] = rebuilt
        final = aggregate(data, goal.index.get_indexer(saved.cell), goal, fields)
        verify(goal, start, final, source)
        cost.update(changed=int((cell != updated).sum()), modified=int(changed.sum()),
                    resized=int((x[:, 0] != new[:, 0]).sum()), check_seconds=time.perf_counter()-post)
        stats["runs"].append(cost)
        frames[arm] = final
    audit(stats["runs"], goal, arms, budget, workers)
    return frames, stats


def nonworkers(ids, codes, index):
    if not codes.isin(range(20)).all():
        raise ValueError("Invalid age or gender class")
    return ids.groupby([ids, codes.rename("bin")]).size().unstack(fill_value=0).reindex(
        index=index, columns=range(20), fill_value=0)


def mid_on_host(spec, run, seed, workers, budget, arms, sample):
    diag = Path.home() / "prod100_sumo_20261219/diagnostics-mid-lod2"
    source = diag / D_RUN / "batch_034/data"
    h = pd.read_csv(source / "seed_households.csv",
                    usecols=["H_ID", "H_GR", "haustyp", "number_of_cars", "number_of_bicycles"])
    p = pd.read_csv(source / "seed_persons.csv", usecols=["H_ID", "HP_SEX", "HP_ALTER", "P_TAET"])
    mapping = pd.read_parquet(diag / run / "H_assignment.parquet")
    goal = spec[0]
    if sample:
        mapping = mapping[mapping.cell.isin(goal.index)]
    active = mapping.donor_id.unique()
    h, p = h[h.H_ID.isin(active)], p[p.H_ID.isin(active)]
    unique = pd.DataFrame({"H_ID": active, "ZENSUS100m": active})
    pool = aggregate_mid(unique, p, h)[FEATURES].join(mobility(h, p), validate="1:1")
    folder = Path(tempfile.mkdtemp(prefix="cleancensus-n-", dir=diag))
    v = p[~(p.P_TAET.isin([1, 2, 3, 4, 6, 8]) & p.HP_ALTER.ge(16))]
    bins = np.searchsorted(AGE_STARTS, v.HP_ALTER, side="right")-1
    inactive = nonworkers(v.H_ID, (v.HP_SEX-1)*10+bins, pool.index)
    frames, stats = assign(mapping, pool, inactive, spec, seed, workers, budget, arms, "mid", folder)
    with io.BytesIO() as data:
        with zipfile.ZipFile(data, "w") as archive:
            for label, frame in frames.items():
                archive.writestr(label+".parquet", frame.to_parquet())
            archive.writestr("run.json", json.dumps(stats))
        sys.stdout.buffer.write(data.getvalue())


def mid(spec, host, run, seed, workers, budget, arms, sample):
    """Run on the source host and retrieve aggregates only."""
    if not host or not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]*", host):
        raise ValueError("Supply the project SSH host alias")
    if not re.fullmatch(r"cleancensus-gh-[a-zA-Z0-9_-]+", run):
        raise ValueError("Invalid H directory")
    code = inspect.getsource(hp).replace("cache=True", "cache=False") + """\nfrom pathlib import Path
import base64, io, json, sys, tempfile, time, zipfile
import numpy as np
import pandas as pd
from scipy import sparse
from scipy.optimize import Bounds, LinearConstraint, milp
"""
    code += "from concurrent.futures import ThreadPoolExecutor\n"
    for func in (Square, squares, warmup):
        code += inspect.getsource(func)+"\n"
    body = inspect.getsource(n).split("from tools.variant_hplus import packet_keys, schedule, search")[1]
    code += body.replace("cache=True", "cache=False")+"\n"
    for key in ("AGE_STARTS", "CARS", "BIKES", "EMPLOYED", "FEATURES", "SIZES", "AGE", "D_RUN", "WORK8", "SENIOR", "BUILDING"):
        code += f"{key} = {globals()[key]!r}\n"
    for func in (aggregate_mid, mobility, aggregate, check_result, verify, warm_kernels,
                 nonworkers, audit, reconstruct, assign, mid_on_host):
        code += inspect.getsource(func) + "\n"
    payload = [base64.b64encode(frame.to_parquet(compression="zstd")) for frame in spec]
    code += (f"spec = [pd.read_parquet(io.BytesIO(base64.b64decode(v))) for v in {payload!r}]\n"
             f"mid_on_host(spec, {run!r}, {seed}, {workers}, {budget}, {arms!r}, {sample})\n")
    proc = subprocess.run(["ssh", "-oBatchMode=yes", "-oStrictHostKeyChecking=yes", host,
                           "OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1 "
                           "PYTHONPATH=$HOME/prod100_sumo_20261219/diagnostics-mid-lod2/cleancensus-hp-deps:"
                           "$HOME/prod100_sumo_20261219/diagnostics-mid-lod2/cleancensus-gh-deps "
                           "~/miniforge3/envs/eqasim/bin/python -Bu -"],
                          input=code.encode(), capture_output=True, timeout=900)
    if proc.returncode:
        raise RuntimeError(proc.stderr.decode(errors="replace")[-1400:])
    with zipfile.ZipFile(io.BytesIO(proc.stdout)) as archive:
        frames = {k: pd.read_parquet(io.BytesIO(archive.read(k+".parquet"))) for k in ("H", *arms)}
        stats = json.loads(archive.read("run.json"))
    return frames, stats


def run(seed, source, host, workers, sample, followup=None):
    t = time.perf_counter()
    goal, _, _, hist = gh.baseline(seed, source)
    start = gh.cached(seed, source)["H"]
    archive = gh.destination(seed) / source
    root = destination(seed)
    arms, budget = VARIANTS, BUDGET
    if sample:
        ix = goal.index[goal.parent.isin(goal.parent.value_counts().head(5).index)]
        goal, start, hist = [frame.loc[ix] for frame in (goal, start, hist)]
        root = root / "sample"
        arms, budget = ("Generate", "Fusion"), 6.
    if followup in FOLLOWUPS:
        root = root / followup.lower()
        arms = (followup,)
    spec = (goal, hist)
    folder = root / source
    folder.mkdir(exist_ok=True, parents=True)
    with tempfile.TemporaryDirectory(dir=folder) as temp:
        stage = Path(temp)
        if source == "mid":
            meta = json.loads((archive / "run.json").read_text(encoding="utf-8"))
            frames, stats = mid(spec, host, Path(meta["directory"]).name,
                                     seed, workers, budget, arms, sample)
        else:
            pool, inactive = synpop_pool()
            mapping = pd.read_parquet(archive / "H_assignment.parquet")
            if sample:
                mapping = mapping[mapping.cell.isin(goal.index)]
            frames, stats = assign(mapping, pool, inactive, spec, seed, workers, budget, arms, source, stage)
            stats["directory"] = str(folder)
        pd.testing.assert_frame_equal(frames.pop("H"), start, check_dtype=False, check_exact=True)
        audit(stats["runs"], goal, arms, budget, workers)
        for arm in arms:
            verify(goal, start, frames[arm], source)
        for label, data in frames.items():
            file = stage / (label+".parquet")
            data.to_parquet(file)
            pd.testing.assert_frame_equal(data, pd.read_parquet(file), check_exact=True)
        stats.update(source=source, seed=seed, controls=fingerprint(goal), baseline=fingerprint(start),
                     workers=workers, seconds=time.perf_counter()-t)
        stats["digests"] = {p.name: fingerprint(pd.read_parquet(p)) for p in stage.glob("*.parquet")}
        for path in stage.glob("*.parquet"):
            path.replace(folder / path.name)
        (folder / "run.json").write_text(json.dumps(stats, indent=2), encoding="utf-8")
    print(source, seed, stats["directory"], round(stats["seconds"], 2), flush=True)
    for row in stats["runs"]:
        frame = frames[row["arm"]]
        print(row["arm"], "prepared/elapsed", round(row["prepared"], 2), round(row["elapsed"], 2),
              "modified", row["modified"], "sizes", round(float(errors(frame, goal, SIZES)["wape_pct"]), 5),
              flush=True)


def synpop_pool():
    people = pd.read_parquet(TARGET / SOURCE, columns=["household_id", "employment", "age_group", "gender"])
    pool = load_donors().join(worker_proxy(people), validate="1:1")
    v = people[~people.employment.isin([3, 4, 5])]
    return pool, nonworkers(v.household_id, (v.gender-1)*10+v.age_group, pool.index)


def stock_error(target, supply, upper):
    """Minimum class L1 under one square total and cell capacities.

    The first floor(target) units cost -1 each, the next unit has one
    fractional marginal cost and the remaining units cost +1.
    """
    y = np.asarray(target, float)
    cap = np.asarray(upper)
    if (y.shape != cap.shape or not np.isfinite(y).all() or (y < 0).any()
            or (cap < 0).any() or (cap % 1).any() or supply % 1 or not 0 <= supply <= cap.sum()):
        raise ValueError("Invalid stock or capacity")
    whole = np.floor(y)
    full = min(int(supply), int(np.minimum(whole, cap).sum()))
    next_cost = np.sort((1-2*(y-whole))[whole < cap])[:int(supply)-full]
    return float(y.sum()-full+next_cost.sum()+(supply-full-len(next_cost)))


def age_floor(target, persons, supply):
    """Solve a transport relaxation with integral cell and age-by-sex margins."""
    from scipy import sparse
    from scipy.optimize import linprog

    count = np.asarray(persons)
    stock = np.asarray(supply)
    n, k = target.shape
    if (not np.isfinite(target).all() or count.shape != (n,) or stock.shape != (k,)
            or count.sum() != stock.sum() or (np.r_[count, stock] < 0).any()
            or (np.r_[count, stock] % 1).any()):
        raise ValueError("Inconsistent age margins")
    if n == 1 or not count.sum():
        return float(np.abs(target-stock).sum())
    y = np.maximum(0., target.ravel())
    whole = np.floor(y)
    cost = np.r_[-np.ones(n*k), 1-2*(y-whole), np.ones(n*k)]
    capacities = np.r_[whole, np.ones(n*k), np.full(n*k, np.inf)]
    margins = sparse.vstack([sparse.kron(sparse.eye(n), np.ones((1, k))),
                             sparse.kron(np.ones((1, n)), sparse.eye(k))])
    model = linprog(cost, A_eq=sparse.hstack([margins]*3), b_eq=np.r_[count, stock],
                    bounds=np.column_stack([np.zeros(len(cost)), capacities]), method="highs")
    if not model.success:
        raise ValueError(model.message)
    actual = model.x.reshape(3, n, k).sum(axis=0).round()
    np.testing.assert_array_equal(actual.sum(axis=0), stock)
    np.testing.assert_array_equal(actual.sum(axis=1), count)
    loss = np.abs(actual-target).sum()
    np.testing.assert_allclose(loss, np.abs(target).sum()+model.fun, atol=1.e-6)
    return float(loss)


def bounds(seed, source, goal, start, ref, frames):
    """Isolate constraints. The six separate class bounds need not be jointly attainable."""
    archived = pd.read_csv(prior.destination(seed) / source / "bounds.csv", index_col="parent")
    raw = []
    cap = 6 if source == "mid" else 8
    for parent, local in goal.groupby("parent"):
        roster = start.loc[local.index]
        supply = roster[SIZES].sum()
        persons = roster.persons.to_numpy()
        quota = local.quota.to_numpy()
        age = age_floor(local[AGE].to_numpy(float), persons, roster[AGE].sum().to_numpy())
        row = dict(parent=parent, age_floor=age)
        for k, size in enumerate(SIZES, 1):
            # Leave at least one person and at most cap seats per other household.
            seats = quota.copy()
            if k > 1:
                seats = np.minimum(seats, (persons-quota)//(k-1))
            if k < 6:
                seats = np.minimum(seats, (quota*cap-persons)//(cap-k))
            y = local[size].to_numpy(float)
            row[size+"_stock"] = stock_error(y, supply[size], quota)
            row[size+"_seats"] = stock_error(y, supply[size], seats)
        raw.append(row)
    data = pd.DataFrame(raw).set_index("parent").join(archived[["cell_floor", "stock_floor", "H_sizes"]])
    for arm, frame in frames.items():
        delta = (frame[AGE+SIZES]-goal[AGE+SIZES]).abs().groupby(goal.parent).sum()
        if arm == "H":
            np.testing.assert_allclose(data.H_sizes, delta[SIZES].sum(axis=1), atol=1.e-6)
        if ((delta[AGE].sum(axis=1) < data.age_floor-1.e-5).any()
                or (delta[SIZES].sum(axis=1) < data.stock_floor-1.e-5).any()
                or any((delta[size] < data[size+"_seats"]-1.e-5).any() for size in SIZES)):
            raise ValueError(f"{arm} beats an optimistic lower bound")
    if not np.isfinite(data).all().all():
        raise ValueError("Missing square bounds")
    data.to_csv(destination(seed) / source / "bounds.csv")
    totals = data.sum()
    return dict(seed=seed, source=LABELS[source],
                cell_floor=100*totals.cell_floor/ref[SIZES].sum().sum(),
                size_floor=100*totals.stock_floor/ref[SIZES].sum().sum(),
                age_floor=100*totals.age_floor/ref[AGE].sum().sum(),
                joint_floor=100*(totals.age_floor+totals.stock_floor)/ref[SIZES+AGE].sum().sum())


def match(metrics, times, name):
    """Use a single resident-layer scoring table for all time-limited methods."""
    arms = m.ARMS + VARIANTS + FOLLOWUPS
    if (len(times) != len(arms) or set(times.arm) != set(arms) or times.budget.ne(BUDGET).any()
            or times.workers.isna().any() or times.workers.nunique() != 1):
        raise ValueError("Unmatched time budgets or workers")
    subset = metrics.loc[metrics.level.eq("100m") & metrics.population.eq("including_residual")
                         & metrics.arm.isin([arm+"_"+name for arm in arms])]
    wide = subset.pivot(index="arm", columns="metric", values="wape_pct")
    wide.index = wide.index.str.removesuffix("_"+name)
    out = times.join(wide, on="arm", validate="1:1")
    for col in ("sizes", "age_sex", "age_and_size"):
        if col not in out or not np.isfinite(out[col]).all():
            raise ValueError(f"Incomplete 100 m comparison for {col}")
        for label in ("HplusTime", "M", "Fixed"):
            out[col+"_vs_"+label+"_pp"] = out[col]-out.loc[out.arm.eq(label), col].item()
    return out.assign(source=name)



def cached(seed, source, goal):
    root = destination(seed)
    start = gh.cached(seed, source)["H"]
    frames = {"H": start}
    if source == "synpop":
        original = pd.read_parquet(gh.destination(seed) / source / "H_assignment.parquet")
        pool, inactive = synpop_pool()
        rows = pool.loc[original.donor_id]
        x = rows[FEATURES].to_numpy(np.int64)
        inc = inactive.loc[original.donor_id].to_numpy(np.int64)
        km = pd.factorize(goal.parent, sort=True)[0]
        area = km[goal.index.get_indexer(original.cell)]
        jobs = rows[WORK8].to_numpy(np.int64)
        workers = jobs.sum(axis=1)
        _, _, _, hist = gh.baseline(seed, source)
    timings = []
    for followup in (None, *FOLLOWUPS):
        folder = (root / followup.lower() if followup else root) / source
        meta = json.loads((folder / "run.json").read_text(encoding="utf-8"))
        if (meta["source"] != source or meta["seed"] != seed or meta["controls"] != fingerprint(goal)
                or meta["cap"] != (6 if source == "mid" else 8) or meta["baseline"] != fingerprint(start)):
            raise ValueError("Incompatible H inputs")
        audit(meta["runs"], goal, (followup,) if followup else VARIANTS, BUDGET, meta["workers"])
        timings.extend(meta["runs"])

        def read(name):
            return m.checked_frame(folder, name, meta["digests"])

        for record in meta["runs"]:
            arm = record["arm"]
            frame = read(arm)
            verify(goal, start, frame, source)
            if source == "synpop":
                assigned = read(arm+"_assignment")
                pd.testing.assert_series_equal(assigned.donor_id, original.donor_id)
                pd.testing.assert_series_equal(assigned.before_cell, original.cell, check_names=False)
                cell = goal.index.get_indexer(assigned.cell)
                if (cell < 0).any():
                    raise ValueError("Unknown cell")
                np.testing.assert_array_equal(km[cell], area)
                actual = np.zeros_like(hist.to_numpy(), dtype=int)
                np.add.at(actual, (cell, workers), 1)
                np.testing.assert_array_equal(actual, hist)
                new, _ = reconstruct(x, inc, assigned.index, read(arm+"_delta"), area, meta["cap"])
                if (int(np.any(new != x, axis=1).sum()) != record["modified"]
                        or int((new[:, 0] != x[:, 0]).sum()) != record["resized"]
                        or int(assigned.cell.ne(original.cell).sum()) != record["changed"]):
                    raise ValueError("Stale change counts")
                restored = aggregate(np.column_stack([new, jobs]), cell, goal, FEATURES+WORK8)
                pd.testing.assert_frame_equal(restored, frame, check_exact=True)
            frames[arm] = frame
    return frames, pd.DataFrame(timings)


def comparison(seed):
    goal, _, _, ref, controls, extra = inputs(seed, False)
    root = destination(seed)
    arms, timings, floors = {}, {}, []
    for source, label in LABELS.items():
        frames, current = cached(seed, source, goal)
        old, previous, _ = m.cached(seed, source, goal)
        pd.testing.assert_frame_equal(old["H"], frames["H"], check_exact=True)
        timings[label] = pd.concat([previous, current], ignore_index=True)
        for arm, frame in frames.items():
            arms[arm+"_"+label] = frame
        # Re-evaluate the archived resident tables too, independently of their CSV.
        residents = {}
        for arm in m.ARMS:
            key = arm+"_"+label
            archived = pd.read_parquet(m.destination(seed) / (key+"_including_residual.parquet"))
            restored = prior.add_residual(old[arm][FEATURES+["households"]], extra)
            pd.testing.assert_frame_equal(archived, restored, check_exact=True)
            residents[key] = restored
        saved = pd.read_csv(m.destination(seed) / "metrics.csv")
        subset = saved.loc[saved.arm.isin(residents) & saved.population.eq("including_residual")]
        prior.verify_baseline(prior.evaluate(residents, ref, None).assign(population="including_residual"), subset)
        frames.update(old)
        local = pd.DataFrame({"parent": goal.parent, "households": goal.quota})
        for arm, frame in frames.items():
            for field, cols in (("sizes", SIZES), ("age", AGE), ("senior", SENIOR), ("building", BUILDING)):
                local[arm+"_"+field] = (frame[cols]-goal[cols]).abs().sum(axis=1)
        changes = []
        for arm in frames:
            if arm == "M":
                continue
            for metric in ("sizes", "age", "joint"):
                fields = ["sizes", "age"] if metric == "joint" else [metric]
                delta = sum(local[arm+"_"+key]-local["M_"+key] for key in fields)
                changes.append(dict(arm=arm, metric=metric, better=int((delta < -1.e-7).sum()),
                                    worse=int((delta > 1.e-7).sum()), tied=int((delta.abs() <= 1.e-7).sum()),
                                    total_change=delta.sum(), worst_change=delta.max()))
        pd.DataFrame(changes).to_csv(root / source / "vs_m.csv", index=False)
        local.to_parquet(root / source / "errors.parquet")
        prior.size_breakdown(goal, frames).to_csv(root / source / "size_classes.csv", index=False)
        floors.append(bounds(seed, source, goal, frames["H"], ref, frames))
    prior.write_comparison(root, m.destination(seed), arms, ref, controls, extra)
    metrics = pd.read_csv(root / "metrics.csv")
    timed = pd.concat([match(metrics, table, name) for name, table in timings.items()], ignore_index=True)
    timed["seed"] = seed
    for source, name in LABELS.items():
        group = timed[timed.source.eq(name)].set_index("arm")
        sizes = pd.read_csv(root / source / "size_classes.csv")
        np.testing.assert_allclose(sizes.groupby("arm").contribution_pp.sum().loc[group.index], group.sizes)
        if group.persons.nunique() != 1:
            raise ValueError("Population error changed")
    timed.to_csv(root / "timed.csv", index=False)
    return timed, pd.DataFrame(floors)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", choices=["mid", "synpop", "both", "cached"], default="cached")
    parser.add_argument("--seed", type=int, choices=gh.SEEDS, nargs="+", default=[1234])
    parser.add_argument("--host")
    parser.add_argument("--followup", choices=FOLLOWUPS, help="Run a repeated sampling arm separately")
    parser.add_argument("--workers", type=int, choices=range(1, 17), default=8)
    parser.add_argument("--sample", action="store_true",
                        help="Run six seconds each for Generate and Fusion in the five largest squares")
    args = parser.parse_args()
    if (args.sample or args.followup) and args.source == "cached":
        parser.error("Use --sample and --followup with mid, synpop or both")
    tables = []
    for seed in args.seed:
        for source in LABELS:
            if args.source in (source, "both"):
                run(seed, source, args.host, args.workers, args.sample, args.followup)
        if args.source == "cached" and not args.sample:
            tables.append(comparison(seed))
    if tables and sorted(args.seed) == list(gh.SEEDS):
        summarize(tables)


def summarize(tables):
    matched = pd.concat([r[0] for r in tables], ignore_index=True)
    pd.concat([r[1] for r in tables], ignore_index=True).to_csv(OUT / "floors.csv", index=False)
    if matched.groupby("source").workers.nunique().ne(1).any():
        raise ValueError("Different worker counts across starts")
    matched.to_csv(OUT / "paired_runs.csv", index=False)
    fields = ["sizes", "age_sex", "age_and_size", "senior", "building_proxy", "persons",
              "sizes_vs_M_pp", "age_and_size_vs_M_pp", "elapsed"]
    result = matched.groupby(["source", "arm"])[fields].mean()
    result.to_csv(OUT / "mean.csv")
    print(result.round(5).to_string())
    spatial_map()


def spatial_map():
    """Compare mean deviations by 100 m cell, with the same scale for both sources."""
    import matplotlib as mpl
    from matplotlib.figure import Figure
    from matplotlib.patches import Patch

    ink = "#163955"
    colors = ["#005955", "#13968A", "#7ACDC3", "#D7DEE4", "#FDBF85", "#ED733B", "#AB3623"]
    labels = ["über 3 besser", "1 bis 3", "0,1 bis 1", "±0,1", "0,1 bis 1", "1 bis 3", "über 3 schlechter"]
    cmap = mpl.colors.ListedColormap(colors)
    norm = mpl.colors.BoundaryNorm([-1e6, -3, -1, -.1, .1, 1, 3, 1e6], cmap.N)
    fig = Figure(figsize=(11, 12.6), dpi=155, facecolor="white")
    axes = fig.subplots(2, 2)
    fig.subplots_adjust(left=.04, right=.96, bottom=.08, top=.848, wspace=.04, hspace=.135)
    fig.text(.045, .957, "Braunschweig   /   100 m", color="#097A71", weight="bold", fontsize=13)
    fig.text(.045, .919, "Wo verbessert sich Repeat gegenüber M?", color=ink, weight="bold", fontsize=22)
    fig.text(.045, .894, "Änderung der Summe absoluter Fehler je Zelle, gemittelt über die drei Starts",
             color=ink, fontsize=11)
    for col, (source, name) in enumerate(LABELS.items()):
        runs = [pd.read_parquet(destination(seed) / source / "errors.parquet") for seed in gh.SEEDS]
        data = pd.concat(runs).groupby(level=0).mean(numeric_only=True)
        xy = data.index.to_series().str.extract(r"N([0-9]+)E([0-9]+)$").astype(int)
        x, y = xy[1] / 100, xy[0] / 100
        for row, (metric, title) in enumerate([("sizes", "Haushaltsgrößen"), ("age", "Alter × Geschlecht")]):
            ax = axes[row, col]
            delta = data["Repeat_"+metric]-data["M_"+metric]
            ix = delta.abs().sort_values().index
            ax.scatter(x.loc[ix], y.loc[ix], c=delta.loc[ix], marker="s", s=5.1, linewidths=0,
                       cmap=cmap, norm=norm)
            ax.set_aspect("equal")
            ax.set_axis_off()
            ax.set_title(f"{name}   ·   {title}", color=ink, fontsize=14, fontweight="bold")
            ax.plot([x.min(), x.min()+20], [y.min()]*2, color=ink, lw=2)
            ax.text(x.min(), y.min()+3, "2 km", color=ink, fontsize=8)
    symbols = [Patch(color=color, label=label) for color, label in zip(colors, labels)]
    fig.legend(handles=symbols, loc="lower center", ncol=7, fontsize=9, frameon=False,
               bbox_to_anchor=(.5, .033), columnspacing=1.2, handlelength=1, handletextpad=.45)
    fig.text(.5, .018, "5.132 Rasterzellen   ·   Grün bedeutet weniger Fehler, Orange mehr Fehler",
             color=ink, ha="center", fontsize=10)
    fig.savefig(OUT / "karte.png")


if __name__ == "__main__":
    main()
