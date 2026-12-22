"""Compare graph attention and H+ from the same frozen H at equal wall time."""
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
from tools.variant_e_pilot import D_RUN, WORK8, fingerprint, replay, worker_proxy
from tools.variant_f_pilot import LABELS, check_result, inputs
from tools import variant_gh_pilot as gh
from tools import variant_hplus as hp
from tools import variant_hplus_pilot as prior
from tools import variant_m
from tools.variant_gh import pair_features, size_exchange_room
from tools.variant_hplus import ensemble
from tools.variant_hplus_pilot import verify
from tools.variant_m import race, squares, warmup

OUT = ROOT / "variant-m"
ARMS = ("Random", "Ensemble", "HplusTime", "M")
BUDGET = 30.


def destination(seed):
    return OUT if seed == 1234 else OUT / f"seed-{seed}"


def matching_trials(a, b, km, logs):
    """Match the original H+ trainer, without reusing its fitted predictions."""
    trials = logs[logs.arm.eq("G")]
    ids = pd.Index(a*len(km)+b).get_indexer(trials.left*len(km)+trials.right)
    if (ids < 0).any():
        raise ValueError("Unmatched G trials")
    fold = trials.groupby("square").fold.first().loc[km[a]].to_numpy(int)
    np.testing.assert_array_equal(fold[ids], trials.fold)
    return ids, fold, trials.gain.to_numpy()


def old_prior(parts, km, goal, hist, previous, bound, logs, seed):
    a, b, x = pair_features(previous[FEATURES].to_numpy(int), goal[FEATURES].to_numpy(float),
                            bound.to_numpy(int), hist.to_numpy(int), km)
    ids, fold, gains = matching_trials(a, b, km, logs)
    scores = ensemble(x, fold, ids, gains, seed).mean(axis=1)
    result = []
    groups = km[a]
    for part in parts:
        ix = groups == part.k
        mat = np.zeros((len(part.cs), len(part.cs)))
        i, j = np.searchsorted(part.cs, a[ix]), np.searchsorted(part.cs, b[ix])
        mat[i, j] = mat[j, i] = scores[ix]
        result.append(mat)
    return result


def audit(rows, trials, km, quota, arms, budget, workers):
    count = np.bincount(km[quota > 0], minlength=int(km.max())+1)
    if (len(rows) != len(arms) or {r["arm"] for r in rows} != set(arms)
            or not np.isfinite(budget) or budget <= 0):
        raise ValueError("Missing or repeated method")
    for r in rows:
        if (r["budget"] != budget or r["workers"] != workers or r["elapsed"] < budget
                or not np.isfinite([r["setup"], r["elapsed"], r["last_accepted"]]).all()
                or not 0 <= r["setup"] < budget or not 0 <= r["last_accepted"] <= budget
                or r["covered"] != np.count_nonzero(count) or r["completed"] < r["covered"]
                or (r["arm"] != "Random" and r["guided"] == 0 and count.max() > 16)
                or (r["arm"] == "Random" and r["guided"])):
            raise ValueError(f"Invalid budget, coverage or guidance: {r}")
    members = trials[[f"cell{i}" for i in range(8)]].to_numpy()
    if (members.min() < 0 or members.max() >= len(km) or (quota[members] <= 0).any()
            or (np.diff(np.sort(members, axis=1), axis=1) == 0).any()
            or (km[members] != trials.square.to_numpy()[:, None]).any()
            or trials.groupby("square").fold.nunique().ne(1).any() or set(trials.fold) != {0, 1, 2}
            or not np.array_equal(np.bincount(trials.square, minlength=len(count)), 3*(count//8))
            or not np.isfinite(trials[["gain", "predicted"]]).all().all() or trials.gain.min() < 0):
        raise ValueError("Invalid groups or holdouts")


def assign(mapping, pool, spec, seed, workers, budget, arms, source, folder):
    goal, hist, previous, bound, logs = spec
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
    t = time.perf_counter()
    parts = squares(rows[FEATURES].to_numpy(np.int64), workforce, cell, km,
                    goal[FEATURES].to_numpy(float), actual)
    warmup()
    stats = dict(warmup_seconds=time.perf_counter()-t, runs=[], directory=str(folder))
    frames = {"H": start}

    def learned(blocks):
        return old_prior(blocks, km, goal, hist, previous, bound, logs, seed)

    # Rotate execution order across starts. Each arm refits its own model.
    order = np.roll(arms, (seed-1234) % len(arms))
    for arm in order:
        updated, cost, trials = race(parts, cell, str(arm), learned, seed, workers, budget)
        if arm == "M":
            log = pd.DataFrame(trials)
        post = time.perf_counter()
        np.testing.assert_array_equal(km[updated], km[cell])
        counts = np.zeros_like(actual)
        np.add.at(counts, (updated, workers_per_hh), 1)
        np.testing.assert_array_equal(counts, actual)
        final = aggregate(integer, updated, goal, fields)
        verify(goal, start, final, source)
        assigned = mapping[["donor_id", "cell"]].rename(columns={"cell": "before_cell"})
        assigned["cell"] = goal.index.take(updated)
        path = folder / (arm+"_assignment.parquet")
        assigned.to_parquet(path, index=True)
        saved = pd.read_parquet(path)
        pd.testing.assert_frame_equal(saved, assigned, check_exact=True)
        replay(pool, saved, start, final)
        cost.update(changed=int((cell != updated).sum()), check_seconds=time.perf_counter()-post)
        stats["runs"].append(cost)
        frames[arm] = final
    audit(stats["runs"], log, km, goal.quota.to_numpy(), arms, budget, workers)
    return frames, log, stats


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
    folder = Path(tempfile.mkdtemp(prefix="cleancensus-m-", dir=diag))
    frames, log, stats = assign(mapping, pool, spec, seed, workers, budget, arms, "mid", folder)
    with io.BytesIO() as data:
        with zipfile.ZipFile(data, "w") as archive:
            for label, frame in {**frames, "groups": log}.items():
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
"""
    code += "from concurrent.futures import ThreadPoolExecutor\n"
    code += inspect.getsource(variant_m).split("from tools.variant_hplus import packet_keys, schedule, search")[1]
    for key in ("AGE_STARTS", "CARS", "BIKES", "EMPLOYED", "FEATURES", "SIZES", "AGE", "D_RUN", "WORK8", "SENIOR", "BUILDING"):
        code += f"{key} = {globals()[key]!r}\n"
    for func in (aggregate_mid, mobility, aggregate, check_result, replay, verify, size_exchange_room, pair_features,
                 matching_trials, old_prior, audit, assign, mid_on_host):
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
        frames = {k: pd.read_parquet(io.BytesIO(archive.read(k+".parquet"))) for k in ("H", *arms, "groups")}
        stats = json.loads(archive.read("run.json"))
    log = frames.pop("groups")
    return frames, log, stats


def run(seed, source, host, workers, sample):
    t = time.perf_counter()
    goal, _, previous, hist = gh.baseline(seed, source)
    start = gh.cached(seed, source)["H"]
    archive = gh.destination(seed) / source
    bound = gh.targets(seed, source, goal, previous, hist)
    trials = pd.read_parquet(archive / "trials.parquet")
    root = destination(seed)
    arms, budget = ARMS, BUDGET
    if sample:
        ix = goal.index[goal.parent.isin(goal.parent.value_counts().head(5).index)]
        goal, start, hist = [frame.loc[ix] for frame in (goal, start, hist)]
        root = root / "sample"
        arms, budget = ("Random", "M"), 6.
    spec = (goal, hist, previous, bound, trials)
    folder = root / source
    folder.mkdir(exist_ok=True, parents=True)
    with tempfile.TemporaryDirectory(dir=folder) as temp:
        stage = Path(temp)
        if source == "mid":
            meta = json.loads((archive / "run.json").read_text(encoding="utf-8"))
            frames, log, stats = mid(spec, host, Path(meta["directory"]).name,
                                     seed, workers, budget, arms, sample)
        else:
            pool = synpop_pool()
            mapping = pd.read_parquet(archive / "H_assignment.parquet")
            if sample:
                mapping = mapping[mapping.cell.isin(goal.index)]
            frames, log, stats = assign(mapping, pool, spec, seed, workers, budget, arms, source, stage)
            stats["directory"] = str(folder)
        pd.testing.assert_frame_equal(frames.pop("H"), start, check_dtype=False, check_exact=True)
        audit(stats["runs"], log, pd.factorize(goal.parent, sort=True)[0], goal.quota.to_numpy(),
              arms, budget, workers)
        check_coverage(stats["runs"], pd.factorize(goal.parent, sort=True)[0], goal.quota.to_numpy())
        for arm in arms:
            verify(goal, start, frames[arm], source)
        for label, data in {**frames, "groups": log}.items():
            file = stage / (label+".parquet")
            data.to_parquet(file)
            pd.testing.assert_frame_equal(data, pd.read_parquet(file), check_exact=True)
        stats.update(source=source, seed=seed, controls=fingerprint(goal), baseline=fingerprint(start),
                     workers=workers, seconds=time.perf_counter()-t,
                     trials=fingerprint(trials))
        stats["digests"] = {p.name: fingerprint(pd.read_parquet(p)) for p in stage.glob("*.parquet")}
        for path in stage.glob("*.parquet"):
            path.replace(folder / path.name)
        (folder / "run.json").write_text(json.dumps(stats, indent=2), encoding="utf-8")
    print(source, seed, stats["directory"], round(stats["seconds"], 2), flush=True)
    for row in stats["runs"]:
        frame = frames[row["arm"]]
        print(row["arm"], "setup/elapsed", round(row["setup"], 2), round(row["elapsed"], 2),
              "guided", row["guided"], "sizes", round(float(errors(frame, goal, SIZES)["wape_pct"]), 5),
              flush=True)


def synpop_pool():
    people = pd.read_parquet(TARGET / SOURCE, columns=["household_id", "employment", "age_group", "gender"])
    return load_donors().join(worker_proxy(people), validate="1:1")


def checked_frame(folder, name, digests):
    path = folder / (name+".parquet")
    table = pd.read_parquet(path)
    if fingerprint(table) != digests.get(path.name):
        raise ValueError(f"Stale or changed table: {name}")
    return table


def check_coverage(rows, km, quota):
    """Squares with at most 16 cells have no distinct partitions to guide."""
    eligible = np.count_nonzero(np.bincount(km[quota > 0]) > 16)
    for row in rows:
        wanted = 0 if row["arm"] == "Random" else eligible
        if row["guided_covered"] != wanted:
            raise ValueError(f"Partial guidance in {row['arm']}: {row['guided_covered']} of {wanted}")


def cached(seed, source, goal):
    folder = destination(seed) / source
    archive = gh.destination(seed) / source
    start = gh.cached(seed, source)["H"]
    meta = json.loads((folder / "run.json").read_text(encoding="utf-8"))
    trials = pd.read_parquet(archive / "trials.parquet")
    if (meta["source"] != source or meta["seed"] != seed or meta["controls"] != fingerprint(goal)
            or meta["baseline"] != fingerprint(start) or meta["trials"] != fingerprint(trials)):
        raise ValueError("Incompatible H inputs")

    def read(name):
        return checked_frame(folder, name, meta["digests"])

    groups = read("groups")
    km = pd.factorize(goal.parent, sort=True)[0]
    quota = goal.quota.to_numpy()
    audit(meta["runs"], groups, km, quota, ARMS, BUDGET, meta["workers"])
    check_coverage(meta["runs"], km, quota)
    times = pd.DataFrame(meta["runs"])
    if source == "synpop":
        original = pd.read_parquet(archive / "H_assignment.parquet")
        pool = synpop_pool()
    frames = {"H": start}
    for arm in ARMS:
        frame = read(arm)
        verify(goal, start, frame, source)
        if source == "synpop":
            assigned = read(arm+"_assignment")
            pd.testing.assert_series_equal(assigned.donor_id, original.donor_id)
            pd.testing.assert_series_equal(assigned.before_cell, original.cell, check_names=False)
            np.testing.assert_array_equal(assigned.cell.map(goal.parent), original.cell.map(goal.parent))
            moved = int(assigned.cell.ne(original.cell).sum())
            if moved != times.loc[times.arm.eq(arm), "changed"].item():
                raise ValueError("Stale occurrence count")
            replay(pool, assigned, start, frame)
        frames[arm] = frame
    return frames, times, groups


def paired(metrics, times, name):
    """Return scores for just the matched, timed arms on the resident layer."""
    if (len(times) != len(ARMS) or set(times.arm) != set(ARMS) or times.budget.ne(BUDGET).any()):
        raise ValueError("Unmatched time budgets")
    subset = metrics.loc[metrics.level.eq("100m") & metrics.population.eq("including_residual")
                         & metrics.arm.isin([arm+"_"+name for arm in ARMS])]
    wide = subset.pivot(index="arm", columns="metric", values="wape_pct")
    wide.index = wide.index.str.removesuffix("_"+name)
    out = times.join(wide, on="arm", validate="1:1")
    for col in ("sizes", "age_sex", "age_and_size"):
        if col not in out or not np.isfinite(out[col]).all():
            raise ValueError(f"Incomplete 100 m comparison for {col}")
        out[col+"_vs_Hplus_pp"] = out[col]-out.loc[out.arm.eq("HplusTime"), col].item()
    return out.assign(source=name)


def comparison(seed):
    goal, _, _, ref, controls, extra = inputs(seed, False)
    root = destination(seed)
    arms = {}
    timings = {}
    for source, label in LABELS.items():
        frames, timings[label], groups = cached(seed, source, goal)
        prior.size_breakdown(goal, frames).to_csv(root / source / "size_classes.csv", index=False)
        local = pd.DataFrame({"parent": goal.parent, "households": goal.quota})
        for arm, frame in frames.items():
            arms[arm+"_"+label] = frame
            for field, cols in (("sizes", SIZES), ("age", AGE), ("senior", SENIOR), ("building", BUILDING)):
                local[arm+"_"+field] = (frame[cols]-goal[cols]).abs().sum(axis=1)
        local.to_parquet(root / source / "errors.parquet")
        # Score the predictions on held-out groups, including trials with zero improvement.
        print(label, "groups", len(groups), "mean gain", round(groups.gain.mean(), 4),
              "top fifth", round(groups.nlargest(len(groups)//5, "predicted").gain.mean(), 4))
    prior.write_comparison(root, prior.destination(seed), arms, ref, controls, extra)
    metrics = pd.read_csv(root / "metrics.csv")
    timed = pd.concat([paired(metrics, table, name) for name, table in timings.items()], ignore_index=True)
    timed["seed"] = seed
    timed.to_csv(root / "timed.csv", index=False)
    return timed


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", choices=["mid", "synpop", "both", "cached"], default="cached")
    parser.add_argument("--seed", type=int, choices=gh.SEEDS, nargs="+", default=[1234])
    parser.add_argument("--host")
    parser.add_argument("--workers", type=int, choices=range(1, 17), default=8)
    parser.add_argument("--sample", action="store_true",
                        help="Run six seconds each for M and Random in the five largest squares")
    args = parser.parse_args()
    if args.sample and args.source == "cached":
        parser.error("Use --sample with mid, synpop or both")
    tables = []
    for seed in args.seed:
        for source in LABELS:
            if args.source in (source, "both"):
                run(seed, source, args.host, args.workers, args.sample)
        if args.source in ("both", "cached") and not args.sample:
            tables.append(comparison(seed))
    if tables and sorted(args.seed) == list(gh.SEEDS):
        matched = pd.concat(tables, ignore_index=True)
        if matched.groupby("source").workers.nunique().ne(1).any():
            raise ValueError("Different worker counts across starts")
        matched.to_csv(OUT / "paired_runs.csv", index=False)
        fields = ["sizes", "age_sex", "age_and_size", "senior", "building_proxy", "persons",
                  "sizes_vs_Hplus_pp", "age_and_size_vs_Hplus_pp", "setup", "elapsed"]
        result = matched.groupby(["source", "arm"])[fields].mean()
        result.to_csv(OUT / "mean.csv")
        print(result.round(5).to_string())


if __name__ == "__main__":
    main()
