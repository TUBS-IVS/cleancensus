"""Compare joint H+ search to archived A–H on the same Braunschweig controls."""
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
from tools.synpop_pilot import AGE, BUILDING, FEATURES, SENIOR, SIZES, SOURCE, errors, evaluate, load_donors
from tools.variant_d_evaluate import BIKES, CARS, EMPLOYED, add_residual, mobility, mobility_metrics
from tools.variant_e import aggregate
from tools.variant_e_pilot import D_RUN, WORK8, fingerprint, replay, verify_baseline, worker_proxy
from tools.variant_f_pilot import LABELS, check_result, inputs
from tools import variant_gh_pilot as gh
from tools import variant_hplus as hp
from tools.variant_gh import pair_features
from tools.variant_hplus import optimize

OUT = ROOT / "variant-hplus"
ARMS = ("Control", "ML", "Hplus")
EPOCHS = 96


def destination(seed):
    return OUT if seed == 1234 else OUT / f"seed-{seed}"


def learn(seed, source, goal, previous, hist):
    """Estimate pair affinity using held-out G trials, exclusively from F features."""
    bound = gh.targets(seed, source, goal, previous, hist)
    km = pd.factorize(goal.parent, sort=True)[0]
    a, b, features = pair_features(previous[FEATURES].to_numpy(int), goal[FEATURES].to_numpy(float),
                                   bound.to_numpy(int), hist.to_numpy(int), km)
    log = pd.read_parquet(gh.destination(seed) / source / "trials.parquet")
    gh.audit(log, km)
    trials = log.loc[log.arm.eq("G"), ["left", "right", "square", "fold", "gain"]].copy()
    tried = pd.Index(a*len(goal)+b).get_indexer(trials.left*len(goal)+trials.right)
    if (tried < 0).any():
        raise ValueError("Unmatched G trials")
    fold = trials.groupby("square").fold.first().loc[km[a]].to_numpy(int)
    np.testing.assert_array_equal(fold[tried], trials.fold)
    pred = hp.ensemble(features, fold, tried, trials.gain.to_numpy(), seed)
    trials[["trees", "boost", "neural"]] = pred[tried]
    trials["mean"] = pred[tried].mean(axis=1)
    pairs = pd.DataFrame(dict(left=a, right=b, score=pred.mean(axis=1)))
    return pairs, trials.reset_index(drop=True)


def verify(goal, before, after, source):
    check_result(goal, before, after, source)
    np.testing.assert_array_equal(after.persons, before.persons)
    pd.testing.assert_frame_equal(before.groupby(goal.parent).sum(), after.groupby(goal.parent).sum(),
                                  check_dtype=False, check_exact=True)
    for cols in (SIZES, AGE, SENIOR, BUILDING):
        old, new = [(d[cols]-goal[cols]).abs().sum(axis=1).groupby(goal.parent).sum()
                    for d in (before, after)]
        if (new > old+1e-6).any():
            raise ValueError(f"Worse 100 m fit in a square for {cols[0]}")


def assign(mapping, pool, goal, pairs, hist, seed, workers, epochs, source, folder):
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
    result, records = optimize(rows[FEATURES].to_numpy(dtype=np.int64), workforce, cell, km,
                               goal[FEATURES].to_numpy(float), pairs.left.to_numpy(),
                               pairs.right.to_numpy(), pairs.score.to_numpy(), seed, workers, epochs)
    stats = dict(search_seconds=time.perf_counter()-t, workers=workers, epochs=epochs)
    log = pd.DataFrame(records)
    frames = {"H": start}
    for arm, updated in result.items():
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
        stats[arm+"_changed"] = int((cell != updated).sum())
        frames[arm] = final
    stats["directory"] = str(folder)
    return frames, log, stats


def mid_on_host(spec, run, seed, workers, epochs, sample):
    diag = Path.home() / "prod100_sumo_20261219/diagnostics-mid-lod2"
    source = diag / D_RUN / "batch_034/data"
    h = pd.read_csv(source / "seed_households.csv",
                    usecols=["H_ID", "H_GR", "haustyp", "number_of_cars", "number_of_bicycles"])
    p = pd.read_csv(source / "seed_persons.csv", usecols=["H_ID", "HP_SEX", "HP_ALTER", "P_TAET"])
    mapping = pd.read_parquet(diag / run / "H_assignment.parquet")
    goal, pairs, hist = spec
    if sample:
        mapping = mapping[mapping.cell.isin(goal.index)]
    active = mapping.donor_id.unique()
    h, p = h[h.H_ID.isin(active)], p[p.H_ID.isin(active)]
    unique = pd.DataFrame({"H_ID": active, "ZENSUS100m": active})
    pool = aggregate_mid(unique, p, h)[FEATURES].join(mobility(h, p), validate="1:1")
    folder = Path(tempfile.mkdtemp(prefix="cleancensus-hp-", dir=diag))
    frames, log, stats = assign(mapping, pool, goal, pairs, hist, seed, workers, epochs, "mid", folder)
    with io.BytesIO() as data:
        with zipfile.ZipFile(data, "w") as archive:
            for label, frame in {**frames, "squares": log}.items():
                archive.writestr(label+".parquet", frame.to_parquet())
            archive.writestr("run.json", json.dumps(stats))
        sys.stdout.buffer.write(data.getvalue())


def mid(spec, host, run, seed, workers, epochs, sample):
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
    for key in ("AGE_STARTS", "CARS", "BIKES", "EMPLOYED", "FEATURES", "SIZES", "AGE", "D_RUN", "WORK8", "SENIOR", "BUILDING"):
        code += f"{key} = {globals()[key]!r}\n"
    for func in (aggregate_mid, mobility, aggregate, check_result, replay, verify, assign, mid_on_host):
        code += inspect.getsource(func) + "\n"
    payload = [base64.b64encode(frame.to_parquet(compression="zstd")) for frame in spec]
    code += (f"spec = [pd.read_parquet(io.BytesIO(base64.b64decode(v))) for v in {payload!r}]\n"
             f"mid_on_host(spec, {run!r}, {seed}, {workers}, {epochs}, {sample})\n")
    proc = subprocess.run(["ssh", "-oBatchMode=yes", "-oStrictHostKeyChecking=yes", host,
                           "OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1 "
                           "PYTHONPATH=$HOME/prod100_sumo_20261219/diagnostics-mid-lod2/cleancensus-hp-deps:"
                           "$HOME/prod100_sumo_20261219/diagnostics-mid-lod2/cleancensus-gh-deps "
                           "~/miniforge3/envs/eqasim/bin/python -Bu -"],
                          input=code.encode(), capture_output=True, timeout=900)
    if proc.returncode:
        raise RuntimeError(proc.stderr.decode(errors="replace")[-1400:])
    with zipfile.ZipFile(io.BytesIO(proc.stdout)) as archive:
        frames = {k: pd.read_parquet(io.BytesIO(archive.read(k+".parquet"))) for k in ("H", *ARMS, "squares")}
        stats = json.loads(archive.read("run.json"))
    log = frames.pop("squares")
    return frames, log, stats


def run(seed, source, host, workers, sample):
    t = time.perf_counter()
    goal, _, previous, hist = gh.baseline(seed, source)
    start = gh.cached(seed, source)["H"]
    archive = gh.destination(seed) / source
    root = destination(seed)
    train = time.perf_counter()
    pairs, trials = learn(seed, source, goal, previous, hist)
    training = time.perf_counter()-train
    epochs = EPOCHS
    if sample:
        ix = goal.index[goal.parent.isin(goal.parent.value_counts().head(5).index)]
        renumber = ix.get_indexer(goal.index)
        for col in ("left", "right"):
            pairs[col] = renumber[pairs[col]]
        pairs = pairs.loc[pairs.left.ge(0) & pairs.right.ge(0)]
        goal, start, hist = [frame.loc[ix] for frame in (goal, start, hist)]
        root = root / "sample"
        epochs = 4
    folder = root / source
    folder.mkdir(exist_ok=True, parents=True)
    with tempfile.TemporaryDirectory(dir=folder) as temp:
        stage = Path(temp)
        if source == "mid":
            meta = json.loads((archive / "run.json").read_text(encoding="utf-8"))
            frames, log, stats = mid((goal, pairs, hist), host, Path(meta["directory"]).name,
                                     seed, workers, epochs, sample)
        else:
            pool = load_donors()
            people = pd.read_parquet(TARGET / SOURCE, columns=["household_id", "employment", "age_group", "gender"])
            pool = pool.join(worker_proxy(people), validate="1:1")
            mapping = pd.read_parquet(archive / "H_assignment.parquet")
            if sample:
                mapping = mapping[mapping.cell.isin(goal.index)]
            frames, log, stats = assign(mapping, pool, goal, pairs, hist, seed, workers, epochs, source, stage)
            stats["directory"] = str(folder)
        pd.testing.assert_frame_equal(frames.pop("H"), start, check_dtype=False, check_exact=True)
        audit(log, goal)
        for arm in ARMS:
            verify(goal, start, frames[arm], source)
        for label, data in {**frames, "squares": log, "validation": trials}.items():
            file = stage / (label+".parquet")
            data.to_parquet(file)
            pd.testing.assert_frame_equal(data, pd.read_parquet(file), check_exact=True)
        stats.update(source=source, seed=seed, controls=fingerprint(goal), baseline=fingerprint(start),
                     training_seconds=training, seconds=time.perf_counter()-t,
                     trials=fingerprint(pd.read_parquet(archive / "trials.parquet")))
        stats["digests"] = {p.name: fingerprint(pd.read_parquet(p)) for p in stage.glob("*.parquet")}
        for path in stage.glob("*.parquet"):
            path.replace(folder / path.name)
        (folder / "run.json").write_text(json.dumps(stats, indent=2), encoding="utf-8")
    print(source, seed, {k: v for k, v in stats.items()
                         if k not in ("controls", "trials", "baseline", "digests")}, flush=True)
    for name, frame in {"H": start, **frames}.items():
        print(name, [round(errors(frame, goal, cols)["wape_pct"], 5)
                     for cols in (SIZES, AGE, SENIOR, BUILDING)], flush=True)


def audit(log, goal):
    """Check all occupied squares and the selection against the two single runs."""
    active = goal.quota.gt(0)
    km = pd.factorize(goal.parent, sort=True)[0]
    groups = goal.quota[active].groupby(km[active])
    log = log.sort_values("square")
    values = log[["H_loss", "Control_loss", "ML_loss", "Hplus_loss"]].to_numpy()
    if (not np.array_equal(log.square, groups.size().index)
            or not np.array_equal(log.cells, groups.size())
            or not np.array_equal(log.households, groups.sum())
            or not np.isfinite(values).all() or (values < 0).any()
            or (values[:, 1:] > values[:, :1]+1e-6).any()
            or (values[:, 3] > values[:, :3].min(axis=1)+1e-6).any()):
        raise ValueError("Invalid group coverage or checkpoint")
    chosen = np.where(values[:, 1] < values[:, 0]-1e-7, 1, 0)
    chosen = np.where(values[:, 2] < values[np.arange(len(log)), chosen]-1e-7, 2, chosen)
    np.testing.assert_array_equal(log.start, np.array(["H", "Control", "ML"])[chosen])


def cached(seed, source, goal):
    folder = destination(seed) / source
    archive = gh.destination(seed) / source
    start = gh.cached(seed, source)["H"]
    meta = json.loads((folder / "run.json").read_text(encoding="utf-8"))
    trials = pd.read_parquet(archive / "trials.parquet")
    if (meta["source"] != source or meta["seed"] != seed or meta["controls"] != fingerprint(goal)
            or meta["baseline"] != fingerprint(start) or meta["epochs"] != EPOCHS
            or meta["trials"] != fingerprint(trials)):
        raise ValueError("Incompatible H inputs")

    def read(name):
        file = folder / (name+".parquet")
        data = pd.read_parquet(file)
        if fingerprint(data) != meta["digests"].get(file.name):
            raise ValueError(f"Cache mismatch in {file.name}")
        return data

    log = read("squares")
    audit(log, goal)
    validation = read("validation")
    fields = ["left", "right", "square", "fold", "gain"]
    pd.testing.assert_frame_equal(validation[fields], trials.loc[trials.arm.eq("G"), fields].reset_index(drop=True))
    np.testing.assert_allclose(validation["mean"], validation[["trees", "boost", "neural"]].mean(axis=1))
    if source == "synpop":
        original = pd.read_parquet(archive / "H_assignment.parquet")
        pool = load_donors()
        people = pd.read_parquet(TARGET / SOURCE, columns=["household_id", "employment", "age_group", "gender"])
        pool = pool.join(worker_proxy(people), validate="1:1")
    frames = {"H": start}
    km = pd.factorize(goal.parent, sort=True)[0]
    weights = np.repeat([0., 6., .1, 1.], [1, 6, 6, 20])
    for arm in ("H", *ARMS):
        frame = start if arm == "H" else read(arm)
        # The optimizer excludes cells that cannot receive a household.
        loss = (frame[FEATURES]-goal[FEATURES]).abs().dot(weights).where(goal.quota.gt(0), 0.)
        loss = loss.groupby(km).sum()
        np.testing.assert_allclose(log[arm+"_loss"], loss.loc[log.square], atol=1e-6, rtol=0.)
        if arm == "H":
            continue
        verify(goal, start, frame, source)
        if source == "synpop":
            assigned = read(arm+"_assignment")
            pd.testing.assert_series_equal(assigned.donor_id, original.donor_id)
            pd.testing.assert_series_equal(assigned.before_cell, original.cell, check_names=False)
            np.testing.assert_array_equal(assigned.cell.map(goal.parent), original.cell.map(goal.parent))
            replay(pool, assigned, start, frame)
        frames[arm] = frame
    return frames


def stock_floor(target, persons, hist, supply, cap, cell_minimum):
    """Bound the error in one square with a linear relaxation of size counts.

    Keep the integer lower bounds for each cell and the chords between adjacent
    integer deviations. Fractional counts, unconstrained ages and an open 6+
    class make this optimistic even with the true square inventory.
    """
    from scipy import sparse
    from scipy.optimize import linprog

    n = len(target)
    count = n*6
    eye = sparse.eye(count)
    cells = sparse.kron(sparse.eye(n), np.ones((1, 6)))
    stock = sparse.kron(np.ones((1, n)), sparse.eye(6))
    low = np.arange(1, 7)
    high = low.copy()
    high[-1] = cap
    required = hist[:, ::-1].cumsum(axis=1)[:, 4::-1]
    margins = np.vstack([low, -high, -np.triu(np.ones((6, 6)))[1:]])
    limits = np.column_stack([persons, -persons, -required])
    target = target.ravel()
    whole = np.floor(target)
    part = target-whole
    slope = 1.-2.*part
    # The first block contains counts, the second absolute deviations.
    inequalities = sparse.bmat([
        [sparse.kron(sparse.eye(n), margins), None],
        [eye, -eye], [-eye, -eye], [sparse.diags(slope), -eye],
        [None, -cells],
    ], format="csr")
    equalities = sparse.vstack([cells, stock])
    equalities = sparse.hstack([equalities, sparse.csr_matrix(equalities.shape)])
    res = linprog(np.repeat([0., 1.], count), A_ub=inequalities,
                  b_ub=np.r_[limits.ravel(), target, -target, slope*whole-part, -cell_minimum],
                  A_eq=equalities, b_eq=np.r_[hist.sum(axis=1), supply], method="highs")
    if not res.success:
        raise ValueError(f"Infeasible square stock or solver failure: {res.message}")
    return res.fun


def size_breakdown(goal, frames):
    """Keep class contributions separate from relative errors on sparse classes."""
    totals = goal[SIZES].sum()
    rows = []
    for arm, frame in frames.items():
        error = (frame[SIZES]-goal[SIZES]).abs().sum()
        rows.append(pd.DataFrame(dict(arm=arm, category=SIZES, target=totals, actual=frame[SIZES].sum(),
                                      absolute_error=error, wape_pct=100*error/totals.replace(0, np.nan),
                                      contribution_pp=100*error/totals.sum())))
    return pd.concat(rows, ignore_index=True)


def diagnostics(seed, source, goal, frames):
    """Expose the gap to the stock bound and local regressions separately."""
    _, _, previous, hist = gh.baseline(seed, source)
    best = gh.targets(seed, source, goal, previous, hist)
    raw = pd.DataFrame({"parent": goal.parent, "households": goal.quota})
    for name, cols in (("sizes", SIZES), ("age", AGE), ("senior", SENIOR), ("building", BUILDING)):
        for arm, frame in frames.items():
            raw[arm+"_"+name] = (frame[cols]-goal[cols]).abs().sum(axis=1)
    raw["cell_floor"] = (best-goal[SIZES]).abs().sum(axis=1)
    final = frames["Hplus"]
    rows = []
    for label, local in goal.groupby("parent"):
        ix = local.index
        floor = stock_floor(local[SIZES].to_numpy(float), final.loc[ix, "persons"].to_numpy(),
                            hist.loc[ix].to_numpy(), final.loc[ix, SIZES].sum().to_numpy(),
                            6 if source == "mid" else 8, raw.loc[ix, "cell_floor"].to_numpy())
        sums = raw.loc[ix, ["cell_floor"]+[arm+"_sizes" for arm in frames]].sum()
        if floor > sums.iloc[1:].min()+1e-5 or floor < sums.cell_floor-1e-5:
            raise AssertionError("Inconsistent bounds")
        rows.append(dict(parent=label, stock_floor=floor, **sums))
    folder = destination(seed) / source
    bounds = pd.DataFrame(rows).set_index("parent")
    bounds.to_csv(folder / "bounds.csv")
    size_breakdown(goal, frames).to_csv(folder / "size_classes.csv", index=False)
    raw.to_parquet(folder / "errors.parquet")
    print(source, "size WAPE with bounds", (bounds.sum()/goal[SIZES].sum().sum()*100).round(4).to_dict())


def comparison(seed):
    goal, _, _, ref, controls, extra = inputs(seed, False)
    root = destination(seed)
    arms = {}
    for source, label in LABELS.items():
        frames = cached(seed, source, goal)
        diagnostics(seed, source, goal, frames)
        for variant, data in frames.items():
            arms[variant+"_"+label] = data
    write_comparison(root, gh.destination(seed), arms, ref, controls, extra)


def write_comparison(root, archive, arms, ref, controls, extra):
    """Append new H-based arms after validating the common H reference."""
    fields = FEATURES+["households"]
    private = {name: data[fields] for name, data in arms.items()}
    combined = {name: add_residual(data, extra) for name, data in private.items()}
    metrics = pd.concat([evaluate(group, ref, None).assign(population=kind)
                         for kind, group in (("private", private), ("including_residual", combined))],
                        ignore_index=True)
    jobs = mobility_metrics({k: v for k, v in arms.items() if k.endswith("_MiD")}, controls, ref)
    rows = []
    for arm in (name for name in arms if name.endswith("_SynPop")):
        for level, groups in (("100m", ref.index), ("1km", ref.parent), ("city", np.zeros(len(ref)))):
            actual, target = [x[WORK8].groupby(groups).sum() for x in (arms[arm], ref)]
            rows.append(dict(arm=arm, level=level, metric="worker_proxy8", n=len(actual),
                             reference="D_protected_coarsened", **errors(actual, target, WORK8)))
    for filename, result in (("metrics.csv", metrics), ("mobility.csv", jobs), ("proxy.csv", pd.DataFrame(rows))):
        old = pd.read_csv(archive / filename)
        prior = result.arm.str.startswith("H_")
        verify_baseline(result[prior], old[old.arm.str.startswith("H_")])
        output = pd.concat([old, result[~prior]], ignore_index=True)
        output.to_csv(root / filename, index=False)
    city = pd.read_csv(archive / "city.csv", index_col=0)
    for arm, data in combined.items():
        if arm.startswith("H_"):
            continue
        city[arm] = data.astype(float).sum()
        np.testing.assert_array_equal(city[arm], city["H_"+arm.split("_", 1)[1]])
        file = root / (arm+"_including_residual.parquet")
        data.to_parquet(file)
        pd.testing.assert_frame_equal(data, pd.read_parquet(file), check_exact=True)
    city.to_csv(root / "city.csv")
    print(metrics[metrics.level.eq("100m") & metrics.population.eq("including_residual")].pivot(
        index="arm", columns="metric", values="wape_pct")[["persons", "age_sex", "sizes", "age_and_size"]].round(5))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", choices=["mid", "synpop", "both", "cached"], default="cached")
    parser.add_argument("--seed", type=int, choices=gh.SEEDS, nargs="+", default=[1234])
    parser.add_argument("--host")
    parser.add_argument("--workers", type=int, choices=range(1, 17), default=8)
    parser.add_argument("--sample", action="store_true", help="Run four epochs in the five largest squares")
    args = parser.parse_args()
    if args.sample and args.source == "cached":
        parser.error("Use --sample with mid, synpop or both")
    for seed in args.seed:
        for source in LABELS:
            if args.source in (source, "both"):
                run(seed, source, args.host, args.workers, args.sample)
        if args.source in ("both", "cached") and not args.sample:
            comparison(seed)


if __name__ == "__main__":
    main()
