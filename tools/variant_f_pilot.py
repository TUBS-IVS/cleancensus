"""Run and verify the Braunschweig F pilot against the archived A to E results."""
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
from tools.synpop_pilot import (AGE, BUILDING, FEATURES, SENIOR, SIZES, SOURCE, errors, evaluate,
                                load_donors)
from tools.variant_d_evaluate import (BIKES, CARS, EMPLOYED, add_residual, mobility, mobility_metrics)
from tools.variant_e import aggregate
from tools.variant_e_pilot import (ARCHIVE, D_RUN, OUT as E_OUT, WORK8, fingerprint, read_slots,
                                   old_metrics, reference, replay, verify_baseline, worker_proxy)
from tools.variant_f import candidates, complementary, exchange, gains, partners

OUT = ROOT / "variant-f"
LABELS = {"mid": "MiD", "synpop": "SynPop"}


def check_result(goal, before, after, source, per_cell=True):
    """Independently verify the hard margins and the six error bounds against E."""
    if not goal.index.is_unique or goal.parent.isna().any():
        raise ValueError("Invalid reference")
    for frame in (before, after):
        if (not frame.index.equals(goal.index) or not np.isfinite(frame).all().all()
                or (frame < 0).any().any() or (frame % 1 != 0).any().any()):
            raise ValueError("Invalid results or different cells")
        np.testing.assert_array_equal(frame.households, goal.quota)
        np.testing.assert_array_equal(frame[AGE].sum(axis=1), frame.persons)
        np.testing.assert_array_equal(frame[SIZES].sum(axis=1), frame.households)
    pd.testing.assert_series_equal(before.sum(), after.sum(), check_dtype=False, check_exact=True)
    if per_cell and ((after.persons-goal.persons).abs() > (before.persons-goal.persons).abs()+1e-8).any():
        raise AssertionError("Increased population error in a 100 m cell")
    protect = EMPLOYED if source == "mid" else WORK8
    pd.testing.assert_frame_equal(before[protect], after[protect], check_dtype=False, check_exact=True)
    if source == "mid":
        vehicles = CARS + BIKES
        pd.testing.assert_frame_equal(before[vehicles].groupby(goal.parent).sum(),
                                      after[vehicles].groupby(goal.parent).sum(), check_exact=True)
    for cols in (["persons"], SIZES, AGE):
        a, b = [v[cols].astype(float) - goal[cols].astype(float) for v in (before, after)]
        for level in ("100m", "1km"):
            if level == "1km":
                a, b = a.groupby(goal.parent).sum(), b.groupby(goal.parent).sum()
            if b.abs().to_numpy().sum() > a.abs().to_numpy().sum() + 1e-6:
                raise AssertionError(f"Regression against E at {level} for {cols[0]}")


def refine(mapping, pool, goal, source, seed, folder, per_cell=True):
    """Keep the original E occurrence order, changing only the destination."""
    if (not mapping.index.is_unique or not pool.index.is_unique
            or not mapping.cell.isin(goal.index).all() or not mapping.donor_id.isin(pool.index).all()):
        raise ValueError("Unknown cells, missing templates or duplicate instances")
    cell = goal.index.get_indexer(mapping.cell)
    km = pd.factorize(goal.parent, sort=True)[0]
    jobs = EMPLOYED if source == "mid" else WORK8
    vehicles = CARS + BIKES if source == "mid" else []
    fields = FEATURES + vehicles + jobs
    rows = pool.loc[mapping.donor_id, fields]
    integer = rows.to_numpy(dtype=np.int64)
    before = aggregate(integer, cell, goal, fields)
    start = time.perf_counter()
    take, stats = exchange(rows[FEATURES].to_numpy(dtype=float), cell, km,
                           goal[FEATURES].to_numpy(dtype=float), rows[jobs].to_numpy(),
                           rows[vehicles].to_numpy() if vehicles else None, seed, per_cell)
    stats["exchange_seconds"] = time.perf_counter()-start
    after = aggregate(integer[take], cell, goal, fields)
    check_result(goal, before, after, source, per_cell)
    destination = np.empty_like(cell)
    destination[take] = cell
    assigned = mapping[["donor_id", "cell"]].rename(columns={"cell": "before_cell"})
    assigned["cell"] = goal.index.take(destination)
    path = folder / "assignment.parquet"
    assigned.to_parquet(path, index=True)
    saved = pd.read_parquet(path)
    pd.testing.assert_frame_equal(saved, assigned, check_exact=True)
    replay(pool, saved, before, after)
    stats.update(changed=int((cell != destination).sum()), different_km=int((km[cell] != km[destination]).sum()),
                 households=len(mapping), cells=len(goal), directory=str(folder))
    return before, after, stats


def mid_on_host(goal, seed, run, sample, per_cell):
    diag = Path.home() / "prod100_sumo_20261219/diagnostics-mid-lod2"
    source = diag / D_RUN / "batch_034/data"
    h = pd.read_csv(source / "seed_households.csv",
                    usecols=["H_ID", "H_GR", "haustyp", "number_of_cars", "number_of_bicycles"])
    p = pd.read_csv(source / "seed_persons.csv", usecols=["H_ID", "HP_SEX", "HP_ALTER", "P_TAET"])
    mapping = pd.read_parquet(diag / run / "assignment.parquet")
    if sample:
        mapping = mapping[mapping.cell.isin(goal.index)]
    active = mapping.donor_id.unique()
    h, p = h[h.H_ID.isin(active)], p[p.H_ID.isin(active)]
    unique = pd.DataFrame({"H_ID": active, "ZENSUS100m": active})
    pool = aggregate_mid(unique, p, h)[FEATURES].join(mobility(h, p), validate="1:1")
    folder = Path(tempfile.mkdtemp(prefix="cleancensus-f-", dir=diag))
    before, after, stats = refine(mapping, pool, goal, "mid", seed, folder, per_cell)
    with io.BytesIO() as data:
        with zipfile.ZipFile(data, "w") as archive:
            archive.writestr("before.parquet", before.to_parquet())
            archive.writestr("after.parquet", after.to_parquet())
            archive.writestr("run.json", json.dumps(stats))
        sys.stdout.buffer.write(data.getvalue())


def mid(goal, seed, host, run, sample, per_cell):
    """Run on the source host. Only per-cell summaries and diagnostics return."""
    if not host or not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]*", host):
        raise ValueError("Supply the project SSH host alias")
    if not re.fullmatch(r"cleancensus-e-[a-zA-Z0-9_-]+", run):
        raise ValueError("Invalid E directory")
    code = """from pathlib import Path
import base64, io, json, sys, tempfile, time, zipfile
import numpy as np
import pandas as pd
"""
    for key in ("AGE_STARTS", "CARS", "BIKES", "EMPLOYED", "FEATURES", "SIZES", "AGE", "SENIOR",
                "BUILDING", "D_RUN", "WORK8"):
        code += f"{key} = {globals()[key]!r}\n"
    for func in (aggregate_mid, mobility, aggregate, partners, candidates, complementary, gains, exchange,
                 check_result, replay, refine, mid_on_host):
        code += inspect.getsource(func) + "\n"
    payload = base64.b64encode(goal.to_parquet(compression="zstd"))
    code += (f"mid_on_host(pd.read_parquet(io.BytesIO(base64.b64decode({payload!r}))), "
             f"{seed}, {run!r}, {sample}, {per_cell})\n")
    proc = subprocess.run(["ssh", "-oBatchMode=yes", "-oStrictHostKeyChecking=yes", host,
                           "OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1 "
                           "~/miniforge3/envs/eqasim/bin/python -Bu -"],
                          input=code.encode(), capture_output=True, timeout=600)
    if proc.returncode:
        raise RuntimeError(proc.stderr.decode(errors="replace")[-1400:])
    with zipfile.ZipFile(io.BytesIO(proc.stdout)) as archive:
        tables = [pd.read_parquet(io.BytesIO(archive.read(k+".parquet"))) for k in ("before", "after")]
        stats = json.loads(archive.read("run.json"))
    return tables[0], tables[1], stats


def run(goal, archive, root, source, seed, host, sample, per_cell=True):
    start = time.perf_counter()
    folder = root / source
    folder.mkdir(exist_ok=True, parents=True)
    meta = json.loads((archive / source / "run.json").read_text(encoding="utf-8"))
    baseline = pd.read_parquet(archive / source / "after.parquet").loc[goal.index]
    if source == "mid":
        before, after, stats = mid(goal, seed, host, Path(meta["directory"]).name, sample, per_cell)
    else:
        pool = load_donors()
        people = pd.read_parquet(TARGET / SOURCE, columns=["household_id", "employment", "age_group", "gender"])
        pool = pool.join(worker_proxy(people), validate="1:1")
        mapping = pd.read_parquet(archive / source / "assignment.parquet")
        if sample:
            mapping = mapping[mapping.cell.isin(goal.index)]
        # Publish only after replaying both allocations and matching the E cache.
        with tempfile.TemporaryDirectory(dir=folder) as temp:
            stage = Path(temp)
            before, after, stats = refine(mapping, pool, goal, source, seed, stage, per_cell)
            pd.testing.assert_frame_equal(before, baseline, check_dtype=False, check_exact=True)
            stats["assignment"] = fingerprint(pd.read_parquet(stage / "assignment.parquet"))
            stats["directory"] = str(folder)
            (stage / "assignment.parquet").replace(folder / "assignment.parquet")
    pd.testing.assert_frame_equal(before, baseline, check_dtype=False, check_exact=True)
    check_result(goal, baseline, after, source, per_cell)
    path = folder / "after.parquet"
    after.to_parquet(path)
    pd.testing.assert_frame_equal(pd.read_parquet(path), after, check_exact=True)
    stats.update(source=source, seed=seed, per_cell=per_cell, controls=fingerprint(goal), baseline=fingerprint(baseline),
                 output=fingerprint(after), seconds=time.perf_counter()-start)
    (folder / "run.json").write_text(json.dumps(stats, indent=2), encoding="utf-8")
    print(source, seed, {k: v for k, v in stats.items()
                         if k not in ("controls", "baseline", "output", "assignment")}, flush=True)


def inputs(seed, sample, per_cell=True):
    archive = E_OUT if seed == 1234 else E_OUT / f"seed-{seed}"
    root = OUT if seed == 1234 else OUT / f"seed-{seed}"
    if not per_cell:
        root = root / "aggregate-only"
    ref, controls = reference()
    digest = fingerprint(read_slots(archive / "mid"))
    for source in LABELS:
        meta = json.loads((archive / source / "run.json").read_text(encoding="utf-8"))
        if (meta["controls"] != fingerprint(ref) or meta["seed"] != seed or meta["source"] != source
                or meta["slots_digest"] != digest):
            raise ValueError("Incompatible E cache")
    extra = pd.read_parquet(ARCHIVE / "residual_cells.parquet")
    if not extra.index.equals(ref.index) or extra.persons.sum() != 3126:
        raise ValueError("Invalid separate population")
    goal = ref[FEATURES+["quota", "parent"]].copy()
    # Applying these offsets is exactly equivalent to adding the fixed residents
    # to every arm, including inside the 1 km adjustment.
    goal[["persons"]+AGE] -= extra[["persons"]+AGE]
    if sample:
        occupied = goal[goal.quota.gt(0)].groupby("parent").size()
        largest = occupied[occupied == occupied.max()].index
        group = goal[goal.parent.isin(largest)].parent.value_counts().idxmax()
        goal = goal[goal.parent.eq(group)]
        root = root / "sample"
    return goal, archive, root, ref, controls, extra


def cached_result(root, source, seed, goal, baseline, per_cell=True):
    folder = root / source
    meta = json.loads((folder / "run.json").read_text(encoding="utf-8"))
    data = pd.read_parquet(folder / "after.parquet")
    if (meta["seed"] != seed or meta["source"] != source or meta["controls"] != fingerprint(goal)
            or meta["per_cell"] != per_cell
            or meta["baseline"] != fingerprint(baseline) or meta["output"] != fingerprint(data)):
        raise ValueError("Incompatible F cache")
    if source == "synpop" and fingerprint(pd.read_parquet(folder / "assignment.parquet")) != meta["assignment"]:
        raise ValueError("Inconsistent SynPop assignment")
    check_result(goal, baseline, data, source, per_cell)
    return data


def verify_previous(filename, old):
    if filename in ("metrics.csv", "mobility.csv"):
        verify_baseline(old[~old.arm.str.startswith("E_")], old_metrics(filename))


def comparison(goal, archive, root, ref, controls, extra, seed, per_cell=True):
    """Rescore each E/F pair and carry forward the matching archived benchmarks."""
    arms = {}
    for source, label in LABELS.items():
        before = pd.read_parquet(archive / source / "after.parquet")
        arms["E_"+label] = before
        arms["F_"+label] = cached_result(root, source, seed, goal, before, per_cell)
    fields = FEATURES+["households"]
    private = {name: data[fields] for name, data in arms.items()}
    combined = {name: add_residual(data, extra) for name, data in private.items()}
    metrics = pd.concat([evaluate(group, ref, None).assign(population=kind)
                         for kind, group in (("private", private), ("including_residual", combined))],
                        ignore_index=True)
    jobs = mobility_metrics({k: v for k, v in arms.items() if k.endswith("_MiD")}, controls, ref)
    rows = []
    for arm in ("E_SynPop", "F_SynPop"):
        for level, groups in (("100m", ref.index), ("1km", ref.parent), ("city", np.zeros(len(ref)))):
            actual, target = [x[WORK8].groupby(groups).sum() for x in (arms[arm], ref)]
            rows.append(dict(arm=arm, level=level, metric="worker_proxy8", n=len(actual),
                             reference="D_protected_coarsened", **errors(actual, target, WORK8)))
    for filename, result in (("metrics.csv", metrics), ("mobility.csv", jobs), ("proxy.csv", pd.DataFrame(rows))):
        old = pd.read_csv(archive / filename)
        verify_previous(filename, old)
        prior = result[result.arm.str.startswith("E_")]
        verify_baseline(prior, old[old.arm.isin(prior.arm.unique())])
        output = pd.concat([old, result[result.arm.str.startswith("F_")]], ignore_index=True)
        output.to_csv(root / filename, index=False)
    city = pd.read_csv(archive / "city.csv", index_col=0)
    for label in ("F_MiD", "F_SynPop"):
        data = combined[label]
        city[label] = data[fields].astype(float).sum()
        np.testing.assert_array_equal(city[label], city["E"+label[1:]])
        path = root / (label+"_including_residual.parquet")
        data.to_parquet(path)
        pd.testing.assert_frame_equal(data, pd.read_parquet(path), check_exact=True)
    city.to_csv(root / "city.csv")
    print(metrics[metrics.level.eq("100m") & metrics.population.eq("including_residual")].pivot(
        index="arm", columns="metric", values="wape_pct")[["persons", "age_sex", "sizes", "age_and_size"]].round(4))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", choices=["mid", "synpop", "both", "cached"], default="cached")
    parser.add_argument("--host")
    parser.add_argument("--seed", type=int, choices=[1234, 1235, 1236], default=1234)
    parser.add_argument("--first-group", action="store_true", help="Use the largest complete 1 km group from E")
    parser.add_argument("--aggregate-only", action="store_true", help="Sensitivity run without cellwise bounds")
    args = parser.parse_args()
    per_cell = not args.aggregate_only
    goal, archive, root, ref, controls, extra = inputs(args.seed, args.first_group, per_cell)
    for source in LABELS:
        if args.source in (source, "both"):
            run(goal, archive, root, source, args.seed, args.host, args.first_group, per_cell)
    if args.first_group and args.source == "cached":
        for source in LABELS:
            before = pd.read_parquet(archive / source / "after.parquet").loc[goal.index]
            cached_result(root, source, args.seed, goal, before, per_cell)
    if not args.first_group and args.source in ("both", "cached"):
        comparison(goal, archive, root, ref, controls, extra, args.seed, per_cell)


if __name__ == "__main__":
    main()
