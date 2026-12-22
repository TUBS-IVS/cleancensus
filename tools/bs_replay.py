"""Re-evaluate the three archived PopulationSim batches with changed size inputs only."""
from __future__ import annotations

import argparse
import base64
import io
import os
import shutil
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path

import numpy as np
import pandas as pd

BATCHES = ("batch_001", "batch_021", "batch_043")
CELL = "ZENSUS100m"


def rescale(raw, quota):
    values = raw.loc[quota.index]
    sums = values.sum(axis=1)
    if ((sums == 0) & (quota > 0)).any() or not np.isfinite(values).all().all() or (values < 0).any().any():
        raise ValueError("Invalid size distribution")
    return values.mul(quota / sums.where(sums > 0, 1), axis=0)


def remote(payload):
    prod = Path.home() / "prod100_sumo_20261219"
    repo = prod / "prod-sumo/eqasim-bs"
    archive = prod / "diagnostics-mid-lod2/joint-controls-20261221"
    inputs = pd.read_parquet(io.BytesIO(base64.b64decode(payload)))
    ref = pd.read_parquet(archive / "prepared.parquet")
    assert len(inputs) == len(ref) == 2210 and set(inputs.index) == set(ref.index)
    solver = repo / "environments/populationsim/.venv/bin/populationsim"
    output = Path(tempfile.mkdtemp(prefix="cleancensus-pilot-", dir=prod/"diagnostics-mid-lod2"))
    print("directory", output, flush=True)
    for name in BATCHES:
        baseline = archive / "fractional" / name
        dest = output / name
        for part in ("data", "configs"):
            shutil.copytree(baseline / part, dest / part)
        (dest / "output").mkdir()
        cellfile = dest / "data/control_totals_ZENSUS100m.csv"
        kmfile = dest / "data/control_totals_ZENSUS1km.csv"
        cells = pd.read_csv(cellfile, index_col=0, float_precision="round_trip")
        km = pd.read_csv(kmfile, index_col=0, float_precision="round_trip")
        cols = cells.filter(regex="^[1-6]_Person").columns
        kmcols = km.filter(regex="^[1-6]_Person").columns
        if not (len(cols) == len(kmcols) == 6 and list(cols.str.removesuffix("_ZENSUS100m")) ==
                list(kmcols.str.removesuffix("_ZENSUS1km")) == list(inputs.columns)):
            raise ValueError("Unexpected household size column order")
        quota = cells.iloc[:, 0]
        np.testing.assert_allclose(rescale(ref[inputs.columns], quota), cells[cols], atol=1e-6, rtol=0)
        cells[cols] = rescale(inputs, quota).to_numpy()
        np.testing.assert_allclose(cells[cols].sum(axis=1), quota, atol=1e-6, rtol=0)
        km[kmcols] = cells[cols].groupby(ref.loc[cells.index, "ZENSUS1km"]).sum().loc[km.index].to_numpy()
        cells.to_csv(cellfile)
        km.to_csv(kmfile)
        print(name, "prepared", len(cells), flush=True)

    def launch(name):
        start = time.perf_counter()
        env = dict(os.environ, OPENBLAS_NUM_THREADS="1", MKL_NUM_THREADS="1", OMP_NUM_THREADS="1",
                   NUMEXPR_NUM_THREADS="1", VECLIB_MAXIMUM_THREADS="1", PYTHONDONTWRITEBYTECODE="1")
        env.pop("PYTHONPATH", None)
        with (output/name/"driver.log").open("x") as log:
            subprocess.run([str(solver), "-w", str(output/name)], cwd=solver.parents[2], env=env,
                           stdout=log, stderr=subprocess.STDOUT, timeout=1850, check=True)
        print(name, "seconds", round(time.perf_counter()-start, 1), flush=True)

    with ThreadPoolExecutor(max_workers=3) as pool:
        list(pool.map(launch, BATCHES))
    score(output.name)


def score(directory):
    """Rebuild the common historical metrics from the three archived expansions."""
    from braunschweig.analysis.popsim_batch_diagnostics import batch_folder

    if not directory.startswith("cleancensus-pilot-") or Path(directory).name != directory:
        raise ValueError("Invalid run directory")
    prod = Path.home() / "prod100_sumo_20261219"
    repo = prod / "prod-sumo/eqasim-bs"
    archive = prod / "diagnostics-mid-lod2/joint-controls-20261221"
    ref = pd.read_parquet(archive / "prepared.parquet")
    output = archive.parent / directory
    results = []
    roots = {"base": repo / "eqasim-data/popsim_work_allfeat_opt",
             "fractional": archive / "fractional", "joint": output}
    for name in BATCHES:
        original = batch_folder.load_batch_folder(roots["base"] / name)
        spec = original.control_spec
        chosen = spec[spec.control_field.str.match(r"^(?:[MF]_AGE_|EMPLOYED_|[1-6]_Person).*_ZENSUS100m$")]
        if len(chosen) != 38:
            raise ValueError("Unexpected controls")
        incidence = batch_folder.household_incidence(replace(original, control_spec=chosen))
        data = pd.read_csv(output / name / "data/control_totals_ZENSUS100m.csv", index_col=0)
        columns = chosen.control_field.str.removesuffix("_ZENSUS100m")
        for arm, folder in roots.items():
            expanded = pd.read_csv(folder / name / "output/final_expanded_household_ids.csv")
            actual = incidence.loc[expanded[original.household_id_col]].set_axis(expanded[CELL])
            measured = actual.groupby(level=0).sum().reindex(data.index, fill_value=0)[chosen.target]
            np.testing.assert_array_equal(expanded[CELL].value_counts().reindex(data.index, fill_value=0),
                                          data.iloc[:, 0])
            reference = ref.loc[data.index]
            for level in ("100m", "1km"):
                expected = reference[columns]
                observed = measured.set_axis(columns, axis=1)
                people = reference["POP_TOTAL_100m_adj"]
                if level == "1km":
                    links = reference.ZENSUS1km
                    expected, observed, people = [x.groupby(links).sum() for x in (expected, observed, people)]
                for key, pattern in [("sizes_raw", "^[1-6]_Person"), ("age_raw", "^[MF]_AGE_"),
                                     ("employed_raw", "^EMPLOYED_"), ("all38_raw", ".*"),
                                     ("persons_raw", "^[MF]_AGE_")]:
                    mask = columns.str.match(pattern)
                    target = expected.to_numpy()[:, mask]
                    obs = observed.to_numpy()[:, mask]
                    if key == "persons_raw":
                        target = people.to_numpy()
                        obs = obs.sum(axis=1)
                    results.append([name, arm, level, key, np.abs(target-obs).sum(), target.sum(), obs.sum()])
    result = pd.DataFrame(results, columns=["batch", "arm", "level", "metric", "abs_error",
                                           "target_sum", "synthetic_sum"])
    result["wape_pct"] = 100 * result.abs_error / result.target_sum
    print("RESULTS")
    print(result.to_csv(index=False))


if __name__ == "__main__":
    from tools.joint_pilot import ROOT, TARGET, catalog

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", required=True)
    parser.add_argument("--score", help="Score an existing run directory without launching the solver")
    args = parser.parse_args()
    if args.host.startswith("-"):
        raise ValueError("Invalid host")
    frame = pd.read_parquet(ROOT / "households/cells.parquet").set_index("GITTER_ID_100m")
    rows = pd.read_parquet(TARGET / "mid.parquet")
    ids = rows.loc[rows.arm.eq("fractional"), "GITTER_ID_100m"]
    spec = next(s for s in catalog() if s.name == "Haushaltsgroesse")
    payload = frame.loc[ids, spec.child_cat_cols].rename(columns=lambda c: c.replace("-", "_"))
    encoded = base64.b64encode(payload.to_parquet())
    action = f"score({args.score!r})" if args.score else f"remote({encoded!r})"
    script = Path(__file__).read_text().split('if __name__ == "__main__":')[0] + action
    command = "cd ~/prod100_sumo_20261219/prod-sumo/eqasim-bs && ~/miniforge3/envs/eqasim/bin/python -Bu -"
    proc = subprocess.Popen(["ssh", "-oBatchMode=yes", "-oStrictHostKeyChecking=yes", args.host, command],
                            stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    proc.stdin.write(script.encode())
    proc.stdin.close()
    logfile = ROOT / ("rescore.log" if args.score else "replay.log")
    with logfile.open("w", encoding="utf-8") as log:
        for line in proc.stdout:
            print(line.decode().strip(), flush=True)
            log.write(line.decode())
            log.flush()
    if code := proc.wait():
        sys.exit(code)
    report = pd.read_csv(io.StringIO(logfile.read_text().split("RESULTS\n", 1)[1]))
    if len(report) != 90 or not np.isfinite(report.wape_pct).all():
        raise ValueError("Incomplete PopulationSim comparison")
    report.to_csv(ROOT / "replay_metrics.csv", index=False)
