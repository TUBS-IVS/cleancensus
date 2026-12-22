"""Compare G and H to archived A–F on the same Braunschweig controls."""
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
from tools.synpop_pilot import AGE, FEATURES, SIZES, SOURCE, errors, evaluate, load_donors
from tools.variant_d_evaluate import BIKES, CARS, EMPLOYED, add_residual, mobility, mobility_metrics
from tools.variant_e import aggregate
from tools.variant_e_pilot import D_RUN, WORK8, fingerprint, read_slots, replay, verify_baseline, worker_proxy
from tools.variant_f_pilot import LABELS, cached_result, check_result, inputs, verify_previous
from tools import variant_gh
from tools.variant_gh import optimize, size_target

OUT = ROOT / "variant-gh"
SEEDS = (1234, 1235, 1236)
LIMIT = .015


def destination(seed):
    return OUT if seed == 1234 else OUT / f"seed-{seed}"


def baseline(seed, source):
    goal, e, f, ref, controls, extra = inputs(seed, False)
    start = pd.read_parquet(e / source / "after.parquet")
    previous = cached_result(f, source, seed, goal, start)
    hist = read_slots(e / "mid")
    np.testing.assert_array_equal(hist.sum(axis=1), previous.households)
    return goal, f, previous, hist


def bound_input(goal, previous, hist):
    return pd.concat([goal[SIZES], previous.persons, hist], axis=1)


def prepare(seeds):
    """Reuse identical cell MILPs between F random starts. Never use any G/H labels."""
    for source in LABELS:
        cap = 6 if source == "mid" else 8
        solved = {}
        for seed in seeds:
            t = time.perf_counter()
            goal, _, previous, hist = baseline(seed, source)
            spec = bound_input(goal, previous, hist)
            folder = destination(seed) / source
            folder.mkdir(parents=True, exist_ok=True)
            data = []
            initial = len(solved)
            for row in spec.itertuples(index=False, name=None):
                if row not in solved:
                    solved[row] = size_target(row[:6], row[6], row[7:], cap)
                data.append(solved[row])
            bound = pd.DataFrame(data, columns=SIZES, index=goal.index)
            if ((bound-goal[SIZES]).abs().sum(axis=1) > (previous[SIZES]-goal[SIZES]).abs().sum(axis=1)+1e-5).any():
                raise RuntimeError("MILP target worse than actual F")
            bound.to_parquet(folder / "targets.parquet")
            meta = dict(source=source, controls=fingerprint(spec), targets=fingerprint(bound),
                        new_cells=len(solved)-initial, seconds=time.perf_counter()-t,
                        wape=errors(bound, goal, SIZES)["wape_pct"])
            (folder / "targets.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
            print("MILP", source, seed, meta["new_cells"], meta["seconds"], meta["wape"], flush=True)


def targets(seed, source, goal, previous, hist):
    folder = destination(seed) / source
    data = pd.read_parquet(folder / "targets.parquet")
    meta = json.loads((folder / "targets.json").read_text(encoding="utf-8"))
    if (meta["source"] != source or meta["targets"] != fingerprint(data)
            or not data.index.equals(goal.index) or list(data) != SIZES
            or meta["controls"] != fingerprint(bound_input(goal, previous, hist))):
        raise ValueError("Invalid size targets")
    return data


def audit(log, km, limit=LIMIT):
    """Check trial accounting independently of the optimizer."""
    if limit != LIMIT:
        raise ValueError("Unexpected deterministic CP-SAT budget")
    if ("status" not in log or not log.status.isin(["FEASIBLE", "OPTIMAL", "UNKNOWN"]).all()
            or (log.status.eq("UNKNOWN") & log.gain.ne(0)).any()):
        raise ValueError("Missing or invalid CP-SAT status")
    if (set(log.arm) != {"G", "H"} or log.groupby("square").fold.nunique().ne(1).any()
            or log.fold.nunique() < 2 or not np.isfinite(log[["gain", "predicted"]]).all().all()
            or (log.gain < 0).any()):
        raise ValueError("Invalid trial or spatial holdout")
    sizes = log.groupby(["square", "arm"]).size().unstack(fill_value=0)
    if sizes.G.ne(sizes.H).any():
        raise ValueError("Different trial budgets")
    for _, part in log.groupby("arm"):
        ix = np.r_[part.left, part.right]
        if (len(np.unique(ix)) != len(ix) or ix.min() < 0 or ix.max() >= len(km)
                or not np.array_equal(km[ix], np.tile(part.square, 2))):
            raise ValueError("Repeated cell or cross-square trial")


def verify_arm(goal, before, result, source, trials):
    check_result(goal, before, result, source)
    np.testing.assert_array_equal(result.persons, before.persons)
    pd.testing.assert_frame_equal(before.groupby(goal.parent).sum(), result.groupby(goal.parent).sum(),
                                  check_dtype=False, check_exact=True)
    for cols in (SIZES, AGE):
        a, b = [(d[cols]-goal[cols]).abs().sum(axis=1).to_numpy() for d in (before, result)]
        gain = a-b
        improvement = gain[trials.left.to_numpy()] + gain[trials.right.to_numpy()]
        if (improvement < -1e-7).any():
            raise ValueError("Lost protected fit within a block")
        if cols == SIZES:
            np.testing.assert_allclose(improvement, trials.gain, atol=1e-7, rtol=0)
            np.testing.assert_allclose(gain.sum(), trials.gain.sum(), atol=1e-6, rtol=0)


def assign(mapping, pool, goal, bound, hist, seed, workers, limit, source, folder):
    if (not mapping.index.is_unique or not pool.index.is_unique or not mapping.cell.isin(goal.index).all()
            or not mapping.donor_id.isin(pool.index).all()):
        raise ValueError("Invalid F assignment")
    km = pd.factorize(goal.parent, sort=True)[0]
    cell = goal.index.get_indexer(mapping.cell)
    jobs = EMPLOYED if source == "mid" else WORK8
    fields = FEATURES + (CARS+BIKES if source == "mid" else []) + jobs
    rows = pool.loc[mapping.donor_id, fields]
    integer = rows.to_numpy(dtype=np.int64)
    start = aggregate(integer, cell, goal, fields)
    workforce = rows[jobs].to_numpy(dtype=np.int64)
    workers_per_hh = workforce.sum(axis=1)
    actual = np.zeros_like(hist.to_numpy(), dtype=int)
    np.add.at(actual, (cell, workers_per_hh), 1)
    np.testing.assert_array_equal(actual, hist)
    result, records, stats = optimize(rows[FEATURES].to_numpy(dtype=int), workforce, cell, km,
                                      goal[FEATURES].to_numpy(float), bound.to_numpy(int),
                                      actual, seed, workers, limit)
    log = pd.DataFrame(records)
    audit(log, km, limit)
    frames = {"F": start}
    for arm, updated in result.items():
        np.testing.assert_array_equal(km[updated], km[cell])
        counts = np.zeros_like(actual)
        np.add.at(counts, (updated, workers_per_hh), 1)
        np.testing.assert_array_equal(counts, actual)
        final = aggregate(integer, updated, goal, fields)
        verify_arm(goal, start, final, source, log[log.arm.eq(arm)])
        assigned = mapping[["donor_id", "cell"]].rename(columns={"cell": "before_cell"})
        assigned["cell"] = goal.index.take(updated)
        path = folder / (arm+"_assignment.parquet")
        assigned.to_parquet(path, index=True)
        saved = pd.read_parquet(path)
        pd.testing.assert_frame_equal(saved, assigned, check_exact=True)
        replay(pool, saved, start, final)
        stats[arm+"_changed"] = int((cell != updated).sum())
        frames[arm] = final
    stats["directory"] = str(folder)
    return frames, log, stats


def mid_on_host(spec, run, seed, workers, limit, sample):
    diag = Path.home() / "prod100_sumo_20261219/diagnostics-mid-lod2"
    source = diag / D_RUN / "batch_034/data"
    h = pd.read_csv(source / "seed_households.csv",
                    usecols=["H_ID", "H_GR", "haustyp", "number_of_cars", "number_of_bicycles"])
    p = pd.read_csv(source / "seed_persons.csv", usecols=["H_ID", "HP_SEX", "HP_ALTER", "P_TAET"])
    mapping = pd.read_parquet(diag / run / "assignment.parquet")
    goal, bound, hist = spec
    if sample:
        mapping = mapping[mapping.cell.isin(goal.index)]
    active = mapping.donor_id.unique()
    h, p = h[h.H_ID.isin(active)], p[p.H_ID.isin(active)]
    unique = pd.DataFrame({"H_ID": active, "ZENSUS100m": active})
    pool = aggregate_mid(unique, p, h)[FEATURES].join(mobility(h, p), validate="1:1")
    folder = Path(tempfile.mkdtemp(prefix="cleancensus-gh-", dir=diag))
    frames, log, stats = assign(mapping, pool, goal, bound, hist, seed, workers, limit, "mid", folder)
    with io.BytesIO() as data:
        with zipfile.ZipFile(data, "w") as archive:
            for label, frame in {**frames, "trials": log}.items():
                archive.writestr(label+".parquet", frame.to_parquet())
            archive.writestr("run.json", json.dumps(stats))
        sys.stdout.buffer.write(data.getvalue())


def mid(spec, host, run, seed, workers, limit, sample):
    """Run on the source host and retrieve aggregates only."""
    if not host or not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]*", host):
        raise ValueError("Supply the project SSH host alias")
    if not re.fullmatch(r"cleancensus-f-[a-zA-Z0-9_-]+", run):
        raise ValueError("Invalid F directory")
    code = """from pathlib import Path
import base64, io, json, sys, tempfile, time, zipfile
import numpy as np
import pandas as pd
"""
    for key in ("AGE_STARTS", "CARS", "BIKES", "EMPLOYED", "FEATURES", "SIZES", "AGE", "D_RUN", "WORK8", "LIMIT"):
        code += f"{key} = {globals()[key]!r}\n"
    for func in (aggregate_mid, mobility, aggregate, variant_gh.solve_block, variant_gh.select_pairs,
                 variant_gh.predict_gains, variant_gh.size_exchange_room, variant_gh.pair_features,
                 optimize, check_result, replay, audit, verify_arm, assign, mid_on_host):
        code += inspect.getsource(func) + "\n"
    payload = [base64.b64encode(frame.to_parquet(compression="zstd")) for frame in spec]
    code += (f"spec = [pd.read_parquet(io.BytesIO(base64.b64decode(v))) for v in {payload!r}]\n"
             f"mid_on_host(spec, {run!r}, {seed}, {workers}, {limit}, {sample})\n")
    proc = subprocess.run(["ssh", "-oBatchMode=yes", "-oStrictHostKeyChecking=yes", host,
                           "OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1 "
                           "PYTHONPATH=$HOME/prod100_sumo_20261219/diagnostics-mid-lod2/cleancensus-gh-deps "
                           "~/miniforge3/envs/eqasim/bin/python -Bu -"],
                          input=code.encode(), capture_output=True, timeout=900)
    if proc.returncode:
        raise RuntimeError(proc.stderr.decode(errors="replace")[-1400:])
    with zipfile.ZipFile(io.BytesIO(proc.stdout)) as archive:
        frames = {k: pd.read_parquet(io.BytesIO(archive.read(k+".parquet"))) for k in ("F", "G", "H", "trials")}
        stats = json.loads(archive.read("run.json"))
    log = frames.pop("trials")
    return frames, log, stats


def run(seed, source, host, workers, sample):
    t = time.perf_counter()
    goal, f, previous, hist = baseline(seed, source)
    bound = targets(seed, source, goal, previous, hist)
    root = destination(seed)
    if sample:
        ix = goal.index[goal.parent.isin(goal.parent.value_counts().head(5).index)]
        goal, previous, bound, hist = [frame.loc[ix] for frame in (goal, previous, bound, hist)]
        root = root / "sample"
    folder = root / source
    folder.mkdir(exist_ok=True, parents=True)
    limit = LIMIT
    with tempfile.TemporaryDirectory(dir=folder) as temp:
        stage = Path(temp)
        if source == "mid":
            meta = json.loads((f / source / "run.json").read_text(encoding="utf-8"))
            frames, log, stats = mid((goal, bound, hist), host, Path(meta["directory"]).name,
                                     seed, workers, limit, sample)
        else:
            pool = load_donors()
            people = pd.read_parquet(TARGET / SOURCE, columns=["household_id", "employment", "age_group", "gender"])
            pool = pool.join(worker_proxy(people), validate="1:1")
            mapping = pd.read_parquet(f / source / "assignment.parquet")
            if sample:
                mapping = mapping[mapping.cell.isin(goal.index)]
            frames, log, stats = assign(mapping, pool, goal, bound, hist, seed, workers, limit, source, stage)
            stats["directory"] = str(folder)
        pd.testing.assert_frame_equal(frames["F"], previous, check_dtype=False, check_exact=True)
        audit(log, pd.factorize(goal.parent, sort=True)[0], stats["deterministic_limit"])
        for arm in ("G", "H"):
            verify_arm(goal, previous, frames[arm], source, log[log.arm.eq(arm)])
        for label, data in {"G": frames["G"], "H": frames["H"], "trials": log}.items():
            file = stage / (label+".parquet")
            data.to_parquet(file)
            pd.testing.assert_frame_equal(data, pd.read_parquet(file), check_exact=True)
        stats.update(source=source, seed=seed, controls=fingerprint(goal), baseline=fingerprint(previous),
                     targets=fingerprint(bound), seconds=time.perf_counter()-t)
        stats["digests"] = {p.name: fingerprint(pd.read_parquet(p)) for p in stage.glob("*.parquet")}
        for path in stage.glob("*.parquet"):
            path.replace(folder / path.name)
        (folder / "run.json").write_text(json.dumps(stats, indent=2), encoding="utf-8")
    print(source, seed, {k: v for k, v in stats.items()
                         if k not in ("controls", "targets", "baseline", "digests")}, flush=True)
    print(log.groupby(["arm", "status"]).gain.agg(["count", "sum"]), flush=True)


def checked_tables(folder, source, digests):
    names = ["G", "H", "trials"]
    if source == "synpop":
        names.extend(["G_assignment", "H_assignment"])
    tables = {}
    for name in names:
        file = folder / (name+".parquet")
        data = pd.read_parquet(file)
        if fingerprint(data) != digests.get(file.name):
            raise ValueError(f"Cache mismatch in {file.name}")
        if name.endswith("_assignment") and (list(data) != ["donor_id", "before_cell", "cell"]
                                              or not data.index.is_unique or data.isna().any().any()):
            raise ValueError(f"Invalid assignment schema in {name}")
        tables[name] = data
    return tables


def cached(seed, source):
    goal, f, previous, hist = baseline(seed, source)
    folder = destination(seed) / source
    bound = targets(seed, source, goal, previous, hist)
    meta = json.loads((folder / "run.json").read_text(encoding="utf-8"))
    if (meta["source"] != source or meta["seed"] != seed or meta["controls"] != fingerprint(goal)
            or meta["targets"] != fingerprint(bound) or meta["baseline"] != fingerprint(previous)):
        raise ValueError("Incompatible F inputs")
    tables = checked_tables(folder, source, meta["digests"])
    log = tables["trials"]
    audit(log, pd.factorize(goal.parent, sort=True)[0], meta.get("deterministic_limit"))
    for arm in ("G", "H"):
        trials = log[log.arm.eq(arm)]
        if (len(trials) != meta["attempts_each"] or trials.gain.gt(0).sum() != meta[arm+"_improved"]):
            raise ValueError("Inconsistent trial counts")
        verify_arm(goal, previous, tables[arm], source, trials)
        if source == "synpop":
            original = pd.read_parquet(f / source / "assignment.parquet")
            assignment = tables[arm+"_assignment"]
            pd.testing.assert_series_equal(assignment.donor_id, original.donor_id)
            pd.testing.assert_series_equal(assignment.before_cell, original.cell, check_names=False)
            if not assignment.cell.isin(goal.index).all():
                raise ValueError("Unknown destination in assignment")
            np.testing.assert_array_equal(assignment.cell.map(goal.parent), original.cell.map(goal.parent))
            np.testing.assert_array_equal(assignment.cell.value_counts().reindex(goal.index, fill_value=0), goal.quota)
    return {"F": previous, "G": tables["G"], "H": tables["H"]}


def comparison(seed):
    _, e, f, ref, controls, extra = inputs(seed, False)
    root = destination(seed)
    arms = {}
    for source, label in LABELS.items():
        for variant, data in cached(seed, source).items():
            arms[variant+"_"+label] = data
    fields = FEATURES+["households"]
    private = {name: data[fields] for name, data in arms.items()}
    combined = {name: add_residual(data, extra) for name, data in private.items()}
    metrics = pd.concat([evaluate(group, ref, None).assign(population=kind)
                         for kind, group in (("private", private), ("including_residual", combined))],
                        ignore_index=True)
    jobs = mobility_metrics({k: v for k, v in arms.items() if k.endswith("_MiD")}, controls, ref)
    rows = []
    for arm in ("F_SynPop", "G_SynPop", "H_SynPop"):
        for level, groups in (("100m", ref.index), ("1km", ref.parent), ("city", np.zeros(len(ref)))):
            actual, target = [x[WORK8].groupby(groups).sum() for x in (arms[arm], ref)]
            rows.append(dict(arm=arm, level=level, metric="worker_proxy8", n=len(actual),
                             reference="D_protected_coarsened", **errors(actual, target, WORK8)))
    for filename, result in (("metrics.csv", metrics), ("mobility.csv", jobs), ("proxy.csv", pd.DataFrame(rows))):
        old = pd.read_csv(f / filename)
        archived = old[~old.arm.str.startswith("F_")]
        verify_previous(filename, archived)
        verify_baseline(archived, pd.read_csv(e / filename))
        prior = result[result.arm.str.startswith("F_")]
        verify_baseline(prior, old[old.arm.str.startswith("F_")])
        output = pd.concat([old, result[~result.arm.str.startswith("F_")]], ignore_index=True)
        output.to_csv(root / filename, index=False)
    city = pd.read_csv(f / "city.csv", index_col=0)
    for arm, data in combined.items():
        if arm.startswith("F_"):
            continue
        city[arm] = data.astype(float).sum()
        np.testing.assert_array_equal(city[arm], city["F"+arm[1:]])
        file = root / (arm+"_including_residual.parquet")
        data.to_parquet(file)
        pd.testing.assert_frame_equal(data, pd.read_parquet(file), check_exact=True)
    city.to_csv(root / "city.csv")
    print(metrics[metrics.level.eq("100m") & metrics.population.eq("including_residual")].pivot(
        index="arm", columns="metric", values="wape_pct")[["persons", "age_sex", "sizes", "age_and_size"]].round(5))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", choices=["prepare", "mid", "synpop", "both", "cached"], default="cached")
    parser.add_argument("--seed", type=int, choices=SEEDS, nargs="+", default=[1234])
    parser.add_argument("--host")
    parser.add_argument("--workers", type=int, choices=range(1, 17), default=8)
    parser.add_argument("--sample", action="store_true", help="Use the five largest squares for a smoke test")
    args = parser.parse_args()
    if args.sample and args.source in ("prepare", "cached"):
        parser.error("Use --sample with mid, synpop or both after preparing the city targets")
    if args.source == "prepare":
        prepare(args.seed)
        return
    for seed in args.seed:
        for source in LABELS:
            if args.source in (source, "both"):
                run(seed, source, args.host, args.workers, args.sample)
        if args.source in ("both", "cached") and not args.sample:
            comparison(seed)


if __name__ == "__main__":
    main()
