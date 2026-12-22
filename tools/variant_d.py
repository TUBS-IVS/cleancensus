"""Braunschweig variant D. Run isolated PopulationSim batches and evaluate on fixed cells."""
from __future__ import annotations

import argparse
import base64
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

FINE = "ZENSUS100m"
COARSE = "ZENSUS1km"
BATCHES = tuple(f"batch_{i:03d}" for i in range(20, 39))
BANDS = [0, 10, 15, 18, 20, 30, 40, 50, 60, 70, 80, 101]
AGE_COLS = [f"{sex}_AGE_{a}_{b-1 if b < 101 else 'plus'}_agg"
            for sex in "MF" for a, b in zip(BANDS, BANDS[1:])]


def process_inputs():
    from tools.joint_pilot import CELL, ROOT, TARGET, catalog
    from tools.synpop_pilot import AGE, BUILDING, SIZES, controls

    cells = pd.read_parquet(ROOT / "combined/cells.parquet")
    ref = pd.read_parquet(ROOT / "synpop-1234/reference.parquet")
    out = controls(cells)
    fixed = ["parent", "persons", "households", *AGE]
    pd.testing.assert_frame_equal(out[fixed], ref[fixed], check_exact=True)
    mid = pd.read_parquet(TARGET / "mid.parquet")
    archived = mid[mid.arm.eq("base")].set_index(CELL, verify_integrity=True).loc[out.index]
    out[["batch", "quota"]] = archived[["batch", "quota"]]
    if (len(out) != 5132 or set(out.batch) != set(BATCHES) or out.quota.sum() != 136610
            or not out.quota.eq(0).equals(out.households.eq(0))):
        raise ValueError("Unexpected city coverage or quotas")
    indexed = cells.set_index(CELL).loc[out.index]
    for sex in "MF":
        for start, end in zip(BANDS, BANDS[1:]):
            key = f"{sex}_AGE_{start}_{end-1 if end < 101 else 'plus'}_agg"
            out[key] = indexed[[f"{sex}_AGE_{i}" for i in range(start, end)]].astype(float).sum(axis=1, skipna=False)
    np.testing.assert_allclose(out[AGE_COLS].sum(axis=1), out.persons, rtol=1e-6, atol=1e-4)
    sizes = next(s.child_cat_cols for s in catalog() if s.name == "Haushaltsgroesse")
    buildings = ["building_type_ein_zweifamilienhaus", "building_type_mehrfamilienhaus", "building_type_sonstiges"]
    out[[k.replace("-", "_") for k in sizes]] = out[SIZES]
    out[buildings] = out[BUILDING]
    return out


def adjust_controls(cells, parents, geo, targets, ages, sizes, buildings):
    """Split off cells without households and update the overlapping private controls."""
    ids = targets.index
    if (not all(x.is_unique for x in (ids, cells.index, parents.index, geo.index))
            or not ids.isin(cells.index).all() or not geo.loc[ids].eq(targets.parent).all()
            or not geo.loc[cells.index].isin(parents.index).all()
            or not cells.loc[ids].iloc[:, 0].eq(targets.quota).all()):
        raise ValueError("Archive membership or quotas changed")
    quota = targets.quota.to_numpy(dtype=float)
    values = targets[ages + sizes + buildings + ["quota"]].to_numpy(dtype=float)
    if not np.isfinite(values).all() or (values < 0).any() or (quota != np.rint(quota)).any():
        raise ValueError("Invalid working controls")
    employed = list(cells.filter(regex="^EMPLOYED_"))
    fields = ages + sizes + buildings + employed
    x, y = cells.copy(), parents.copy()
    for frame in (x, y):
        frame[fields] = frame[fields].astype(float)
    x.loc[ids, ages] = targets[ages].to_numpy()
    x.loc[ids[quota == 0], ages + employed] = 0.
    for columns in (sizes, buildings):
        raw = targets[columns].to_numpy(float)
        mass = raw.sum(axis=1)
        if columns == sizes and np.any((mass == 0) & (quota > 0)):
            raise ValueError("Positive household quota without size support")
        valid = mass > 0
        x.loc[ids[valid], columns] = raw[valid] * (quota[valid] / mass[valid])[:, None]
    np.testing.assert_allclose(x.loc[ids, sizes].sum(axis=1), quota, rtol=0, atol=1e-6)
    touched = targets.parent.unique()
    sums = x[fields].groupby(geo).sum()
    y.loc[touched, fields] = sums.loc[touched].to_numpy()
    return x, y


def prepare(source, dest, part):
    """Keep archived input and controls outside the study area unchanged."""
    for name in ("data", "configs"):
        shutil.copytree(source / name, dest / name)
    (dest / "output").mkdir()
    directory = dest / "data"
    geo = pd.read_csv(directory / "geo_cross_walk.csv", index_col=FINE)[COARSE]
    frames = []
    for key in (FINE, COARSE):
        frame = pd.read_csv(directory / f"control_totals_{key}.csv", index_col=key, float_precision="round_trip")
        if not frame.columns.str.endswith("_"+key).all():
            raise ValueError("Unexpected control suffix")
        frames.append(frame.rename(columns=lambda c: c.removesuffix("_"+key)))
    fine, middle = frames
    sizes = list(fine.filter(regex="^[1-6]_Person"))
    buildings = list(fine.filter(regex="^building_type_"))
    if len(sizes) != 6 or len(buildings) != 3 or fine.filter(regex="^EMPLOYED_").shape[1] != 10:
        raise ValueError("Unexpected archived controls")
    changed = adjust_controls(fine, middle, geo, part, AGE_COLS, sizes, buildings)
    for key, frame in zip((FINE, COARSE), changed):
        frame.add_suffix("_"+key).to_csv(directory / f"control_totals_{key}.csv")
    return len(fine), len(part), int(part.quota.sum())


def project_paths():
    prod = Path.home() / "prod100_sumo_20261219"
    repo = prod / "prod-sumo/eqasim-bs"
    return (repo / "eqasim-data/popsim_work_allfeat_opt", prod / "diagnostics-mid-lod2",
            repo / "environments/populationsim/.venv/bin/populationsim")


def run_server(blob, name, jobs, check_only):
    source, root, solver = project_paths()
    raw = base64.b64decode(blob)
    digest = hashlib.sha256(raw).hexdigest()
    data = pd.read_parquet(io.BytesIO(raw))
    if name:
        if not re.fullmatch(r"cleancensus-d-[a-zA-Z0-9_-]+", name):
            raise ValueError("Invalid run name")
        output = root / name
        if (output / "inputs.sha256").read_text() != digest:
            raise ValueError("Inputs differ from original run")
    else:
        output = Path(tempfile.mkdtemp(prefix="cleancensus-d-", dir=root))
        (output / "inputs.sha256").write_text(digest)
    print("directory", output.name, flush=True)
    order = ("batch_034",) if check_only else BATCHES
    for batch in order:
        dest = output / batch
        if not dest.exists():
            counts = prepare(source / batch, dest, data[data.batch.eq(batch)])
            (dest / "prepared").write_text(digest)
            print("prepared", batch, *counts, flush=True)
        if (dest / "prepared").read_text() != digest:
            raise RuntimeError(f"Incomplete setup for {batch}")
    if check_only:
        return

    def launch(batch):
        folder = output / batch
        marker = folder / "completed.json"
        if marker.exists():
            return
        start = time.perf_counter()
        env = dict(os.environ, OPENBLAS_NUM_THREADS="1", MKL_NUM_THREADS="1", OMP_NUM_THREADS="1",
                   NUMEXPR_NUM_THREADS="1", VECLIB_MAXIMUM_THREADS="1", PYTHONDONTWRITEBYTECODE="1")
        env.pop("PYTHONPATH", None)
        with (folder / "driver.log").open("a") as log:
            subprocess.run([str(solver), "-w", str(folder)], cwd=solver.parents[2], env=env,
                           stdout=log, stderr=subprocess.STDOUT, timeout=3600, check=True)
        expanded = pd.read_csv(folder / "output/final_expanded_household_ids.csv", usecols=[FINE])
        part = data[data.batch.eq(batch)]
        actual = expanded[FINE].value_counts().reindex(part.index, fill_value=0)
        stats = {"seconds": round(time.perf_counter()-start, 2), "rows": len(expanded),
                 "quota_errors": int(actual.ne(part.quota).sum())}
        marker.write_text(json.dumps(stats))
        print("completed", batch, stats, flush=True)

    with ThreadPoolExecutor(max_workers=jobs) as pool:
        list(pool.map(launch, order))


def remote_code(raw, name, jobs, check_only):
    source = Path(__file__).read_text(encoding="utf-8").split("\ndef remote_code(", 1)[0]
    return source + f"\nrun_server({base64.b64encode(raw)!r}, {name!r}, {jobs}, {check_only})"


def main():
    from tools.joint_pilot import ROOT

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", required=True)
    parser.add_argument("--run")
    parser.add_argument("--prepare-example", action="store_true")
    parser.add_argument("--jobs", type=int, choices=range(1, 20), default=12)
    args = parser.parse_args()
    if not args.host or args.host.startswith("-"):
        raise ValueError("Invalid host")
    dest = ROOT / "variant-d"
    dest.mkdir(exist_ok=True)
    data = process_inputs()
    raw = data.to_parquet(compression="zstd")
    code = remote_code(raw, args.run, args.jobs, args.prepare_example)
    command = ["ssh", "-oBatchMode=yes", "-oStrictHostKeyChecking=yes", args.host,
               "OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 ~/miniforge3/envs/eqasim/bin/python -Bu -"]
    start = time.perf_counter()
    with (dest / "driver.log").open("a", encoding="utf-8") as log:
        proc = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        proc.stdin.write(code.encode())
        proc.stdin.close()
        for line in proc.stdout:
            print(line.decode().strip(), flush=True)
            log.write(line.decode())
            log.flush()
        if proc.wait():
            raise RuntimeError("PopulationSim pilot failed. Inspect driver logs before resuming.")
        log.write(f"elapsed {time.perf_counter()-start:.3f}\n")


if __name__ == "__main__":
    main()
