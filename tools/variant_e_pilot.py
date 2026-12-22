"""Braunschweig pilot E with two separate donor pools, using the archived D workforce."""
from __future__ import annotations

import argparse
import base64
import hashlib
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

from tools import variant_e
from tools.variant_e import hierarchy
from tools.bs_extract import AGE_STARTS, CELL, TARGET, aggregate_mid
from tools.joint_pilot import ROOT
from tools.synpop_pilot import (AGE, BUILDING, FEATURES, SENIOR, SIZES, SOURCE, errors, evaluate,
                                improve, load_donors)
from tools.variant_d_evaluate import (BIKES, CARS, EMPLOYED, add_residual, check_quota, mobility,
                                      mobility_metrics, verify_donors)

D_RUN = "cleancensus-d-7b3v88nj"
ARCHIVE = ROOT / "variant-d" / D_RUN
OUT = ROOT / "variant-e"
WORK8 = [f"active_{s}_{age}" for s in "MF" for age in ("under30", "30_39", "40_49", "50plus")]


def worker_proxy(people):
    """Count employed SynPop members without fabricating exact ages or MiD codes."""
    if (not people.employment.isin(range(1, 6)).all() or people.household_id.isna().any()
            or not people.gender.isin([1, 2]).all() or not people.age_group.isin(range(10)).all()):
        raise ValueError("Invalid SynPop worker records")
    active = people.employment.isin([3, 4, 5])
    band = np.searchsorted([5, 6, 7], people.age_group, side="right") + 4*(people.gender-1)
    return pd.DataFrame({name: (active & (band == i)).groupby(people.household_id).sum()
                         for i, name in enumerate(WORK8)}).astype(int)


def replay(pool, mapping, before, after):
    """Rebuild both outputs from the persisted household occurrences."""
    if not mapping.index.is_unique:
        raise ValueError("Duplicate household instance")
    for col, expected in (("before_cell", before), ("cell", after)):
        if not mapping[col].isin(expected.index).all():
            raise ValueError("Unknown cell")
        rows = pool.loc[mapping.donor_id, expected.columns.drop("households")].set_axis(mapping[col])
        actual = rows.assign(households=1).groupby(level=0).sum().reindex(expected.index, fill_value=0)
        pd.testing.assert_frame_equal(actual, expected, check_dtype=False, check_exact=True)


def reference():
    ref = pd.read_parquet(ROOT / "synpop-1234/reference.parquet")
    frames = pd.read_parquet(ARCHIVE / "protected/mid_aggregates.parquet")
    d = frames[frames.arm.eq("D")].set_index(CELL, verify_integrity=True).loc[ref.index]
    raw = frames[frames.arm.eq("reference")].set_index(CELL, verify_integrity=True)
    controls = raw.loc[ref.index, CARS + BIKES + EMPLOYED].astype(int)
    mid = pd.read_parquet(TARGET / "mid.parquet")
    ref["quota"] = mid[mid.arm.eq("base")].set_index(CELL, verify_integrity=True).loc[ref.index, "quota"]
    check_quota(d, ref.quota)
    ref[CARS + BIKES] = controls[CARS + BIKES]
    ref[EMPLOYED] = d[EMPLOYED].astype(int)
    jobs = ref[EMPLOYED].to_numpy(copy=True).reshape(-1, 2, 5)
    jobs[:, :, 3] += jobs[:, :, 4]
    ref[WORK8] = jobs[:, :, :4].reshape(-1, 8)
    if len(ref) != 5132 or ref.quota.sum() != 136610 or ref[EMPLOYED].to_numpy().sum() != 121332:
        raise ValueError("Unexpected city totals")
    return ref, controls


def fit(pool, prior, groups, slots, ref, auxiliary, protect, seed, folder):
    start = time.perf_counter()
    before, after, assignment, stats = hierarchy(pool, prior, groups, slots, ref, auxiliary, protect, seed)
    assignment.index.name = "instance"
    path = folder / "assignment.parquet"
    assignment.to_parquet(path, index=True)
    replay(pool, pd.read_parquet(path), before, after)
    stats.update(seed=seed, directory=str(folder), fit_replay_seconds=time.perf_counter()-start,
                 templates=len(pool), cells=len(ref))
    return before, after, stats


def mid_on_host(ref, seed):
    diag = Path.home() / "prod100_sumo_20261219/diagnostics-mid-lod2"
    source = diag / D_RUN / "batch_034/data"
    for i in range(20, 39):
        verify_donors(source, diag / D_RUN / f"batch_{i:03d}/data")
    h = pd.read_csv(source / "seed_households.csv",
                    usecols=["H_ID", "H_GR", "H_GEW", "haustyp", "number_of_cars", "number_of_bicycles"])
    p = pd.read_csv(source / "seed_persons.csv", usecols=["H_ID", "HP_SEX", "HP_ALTER", "P_TAET"])
    unique = pd.DataFrame({"H_ID": h.H_ID, "ZENSUS100m": h.H_ID})
    pool = aggregate_mid(unique, p, h)[FEATURES].join(mobility(h, p), validate="1:1")
    prior = h.set_index("H_ID").loc[pool.index, "H_GEW"].to_numpy(dtype=float)
    profiles, groups = np.unique(pool[EMPLOYED].to_numpy(dtype=int), axis=0, return_inverse=True)
    groups = groups.ravel()
    original = pd.read_parquet(diag / D_RUN / "allocation-1234-protected.parquet")
    a = original[original.ZENSUS100m.isin(ref.index)]
    pos = pool.index.get_indexer(a.H_ID)
    if (pos < 0).any() or not np.isfinite(prior).all() or (prior <= 0).any():
        raise ValueError("Invalid MiD donors")
    zones = ref.index.get_indexer(a.ZENSUS100m)
    slots = np.zeros((len(ref), len(profiles)), dtype=int)
    np.add.at(slots, (zones, groups[pos]), 1)
    np.testing.assert_array_equal(slots @ profiles, ref[EMPLOYED])
    # Export only counts of households with k workers by cell.
    hist = np.zeros((len(ref), 7), dtype=int)
    np.add.at(hist, (zones, profiles[groups[pos]].sum(axis=1)), 1)
    folder = Path(tempfile.mkdtemp(prefix="cleancensus-e-", dir=diag))
    before, after, stats = fit(pool, prior, groups, slots, ref, CARS+BIKES, EMPLOYED, seed, folder)
    np.testing.assert_array_equal(after[EMPLOYED], ref[EMPLOYED])
    with io.BytesIO() as data:
        with zipfile.ZipFile(data, "w") as archive:
            for name, frame in (("before", before), ("after", after),
                                ("slots", pd.DataFrame(hist, index=ref.index, columns=list("0123456")))):
                archive.writestr(name + ".parquet", frame.to_parquet())
            archive.writestr("run.json", json.dumps(stats))
        sys.stdout.buffer.write(data.getvalue())


def mid(ref, seed, host, folder):
    if not host or not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]*", host):
        raise ValueError("Supply the project SSH host alias")
    # Execute the same code in the archive environment. No MiD keys leave that host.
    code = """from pathlib import Path
import base64, hashlib, io, json, sys, tempfile, time, zipfile
import numpy as np
import pandas as pd
"""
    for key in ("AGE_STARTS", "CARS", "BIKES", "EMPLOYED", "FEATURES", "SIZES", "AGE", "SENIOR",
                "BUILDING", "D_RUN"):
        code += f"{key} = {globals()[key]!r}\n"
    for func in (aggregate_mid, mobility, verify_donors, improve, variant_e.fit_ipu, variant_e.systematic,
                 variant_e.city_draw, variant_e.allocate_children, variant_e.aggregate,
                 variant_e.hierarchy, replay, fit, mid_on_host):
        code += inspect.getsource(func) + "\n"
    payload = base64.b64encode(ref.to_parquet(compression="zstd"))
    code += f"mid_on_host(pd.read_parquet(io.BytesIO(base64.b64decode({payload!r}))), {seed})\n"
    proc = subprocess.run(["ssh", "-oBatchMode=yes", "-oStrictHostKeyChecking=yes", host,
                           "OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1 "
                           "~/miniforge3/envs/eqasim/bin/python -Bu -"],
                          input=code.encode(), capture_output=True, timeout=600)
    if proc.returncode:
        raise RuntimeError(proc.stderr.decode(errors="replace")[-1400:])
    with zipfile.ZipFile(io.BytesIO(proc.stdout)) as archive:
        tables = [pd.read_parquet(io.BytesIO(archive.read(k+".parquet")))
                  for k in ("before", "after", "slots")]
        stats = json.loads(archive.read("run.json"))
    before, after, hist = tables
    np.testing.assert_array_equal(hist.sum(axis=1), ref.quota)
    np.testing.assert_array_equal(hist.to_numpy() @ np.arange(7), ref[EMPLOYED].sum(axis=1))
    hist.to_parquet(folder / "slots.parquet")
    return before, after, stats


def synpop(ref, seed, folder, hist):
    pool = load_donors()
    people = pd.read_parquet(TARGET / SOURCE, columns=["household_id", "employment", "age_group", "gender"])
    pool = pool.join(worker_proxy(people), validate="1:1")
    groups = pool[WORK8].sum(axis=1).to_numpy(dtype=int)
    if not ref.index.equals(hist.index) or list(hist) != list("0123456"):
        raise ValueError("Invalid MiD employment counts")
    slots = hist.to_numpy(dtype=int)
    np.testing.assert_array_equal(slots @ np.arange(7), ref[EMPLOYED].sum(axis=1))
    slots = np.pad(slots, ((0, 0), (0, max(0, groups.max()+1-slots.shape[1]))))
    before, after, stats = fit(pool, np.ones(len(pool)), groups, slots, ref, WORK8, WORK8, seed, folder)
    stats["source_employed"] = int(groups.sum())
    return before, after, stats


def validate(ref, source, before, after):
    columns = EMPLOYED if source == "mid" else WORK8
    for frame in (before, after):
        if not ref.index.equals(frame.index) or not np.isfinite(frame).all().all() or (frame < 0).any().any():
            raise ValueError("Invalid output cells")
        check_quota(frame, ref.quota)
        np.testing.assert_array_equal(frame[AGE].sum(axis=1), frame.persons)
        np.testing.assert_array_equal(frame[SIZES].sum(axis=1), frame.households)
        np.testing.assert_array_equal(frame[columns].sum(axis=1), ref[EMPLOYED].sum(axis=1))
        if source == "mid":
            np.testing.assert_array_equal(frame[EMPLOYED], ref[EMPLOYED])
        if frame.persons.sum() != round(ref.loc[ref.quota.gt(0), "persons"].astype(float).sum()):
            raise ValueError("Private population drift")
    pd.testing.assert_frame_equal(before[columns], after[columns])
    pd.testing.assert_frame_equal(before.groupby(ref.parent).sum(), after.groupby(ref.parent).sum())


def fingerprint(ref):
    return hashlib.sha256(pd.util.hash_pandas_object(ref).values.tobytes()).hexdigest()


def read_slots(folder):
    hist = pd.read_parquet(folder / "slots.parquet")
    meta = json.loads((folder / "run.json").read_text(encoding="utf-8"))
    if meta["slots_digest"] != fingerprint(hist):
        raise ValueError("Inconsistent D employment slots")
    return hist


def run(ref, root, source, seed, host):
    start = time.perf_counter()
    folder = root / source
    folder.mkdir(exist_ok=True, parents=True)
    if source == "mid":
        before, after, stats = mid(ref, seed, host, folder)
        hist = pd.read_parquet(folder / "slots.parquet")
    else:
        hist = read_slots(root / "mid")
        before, after, stats = synpop(ref, seed, folder, hist)
    validate(ref, source, before, after)
    for label, frame in (("before", before), ("after", after)):
        frame.to_parquet(folder / (label+".parquet"))
        pd.testing.assert_frame_equal(pd.read_parquet(folder / (label+".parquet")), frame, check_exact=True)
    stats.update(source=source, controls=fingerprint(ref), slots_digest=fingerprint(hist),
                 seconds=time.perf_counter()-start)
    (folder / "run.json").write_text(json.dumps(stats, indent=2), encoding="utf-8")
    print({k: v for k, v in stats.items() if k not in ("city_weighted", "ipu")})


def verify_baseline(rebuilt, previous):
    """Match every old metric, including both layers and the small-cell slices."""
    keys = [k for k in ("arm", "population", "level", "metric") if k in previous]
    pd.testing.assert_frame_equal(rebuilt.set_index(keys, verify_integrity=True).sort_index(),
                                  previous.set_index(keys, verify_integrity=True).sort_index(),
                                  check_dtype=False, atol=1e-7, rtol=1e-10)


def old_metrics(filename):
    free, protected = [pd.read_csv(folder / filename) for folder in (ARCHIVE, ARCHIVE / "protected")]
    extra = protected[protected.arm.isin(["B", "D"])].copy()
    extra["arm"] += "_protected"
    return pd.concat([free, extra], ignore_index=True)


def comparison(ref, controls, root, seed):
    digest = fingerprint(read_slots(root / "mid"))
    extra = pd.read_parquet(ARCHIVE / "residual_cells.parquet")
    if extra.persons.sum() != 3126 or not extra.index.equals(ref.index):
        raise ValueError("Invalid separate population")
    fields = FEATURES + ["households"]
    mobility_cols = CARS + BIKES + EMPLOYED
    models, proxy = {}, {}
    for folder, suffix in ((ARCHIVE, ""), (ARCHIVE / "protected", "_protected")):
        data = pd.read_parquet(folder / "mid_aggregates.parquet")
        for arm in (("B", "D") if suffix else ("A", "B", "D_pre", "D")):
            models[arm+suffix] = data[data.arm.eq(arm)].set_index(
                CELL, verify_integrity=True).loc[ref.index, fields+mobility_cols].astype(int)
    private = {k: v[fields] for k, v in models.items()}
    for label, saved in (("C", "C"), ("C_plus", "C_age")):
        private[label] = pd.read_parquet(ROOT / f"synpop-1234/{saved}.parquet")[fields]
    for source, label in (("mid", "E_MiD"), ("synpop", "E_SynPop")):
        folder = root / source
        stats = json.loads((folder / "run.json").read_text(encoding="utf-8"))
        if (stats["controls"] != fingerprint(ref) or stats["seed"] != seed or stats["source"] != source
                or stats["slots_digest"] != digest):
            raise ValueError("Cached reference, seed or source mismatch")
        before, after = [pd.read_parquet(folder / f"{name}.parquet") for name in ("before", "after")]
        validate(ref, source, before, after)
        for name, result in ((label+"_pre", before), (label, after)):
            private[name] = result[fields]
            if source == "mid":
                models[name] = result
            else:
                proxy[name] = result[WORK8]
    combined = {k: add_residual(v, extra) for k, v in private.items()}
    metrics = pd.concat([evaluate(group, ref, None).assign(population=kind)
                         for kind, group in (("private", private), ("including_residual", combined))],
                        ignore_index=True)
    jobs = mobility_metrics(models, controls, ref)
    for name, results in (("metrics.csv", metrics), ("mobility.csv", jobs)):
        verify_baseline(results[~results.arm.str.startswith("E_")], old_metrics(name))
        results.to_csv(root / name, index=False)
    rows = []
    for arm, frame in proxy.items():
        for level, groups in (("100m", ref.index), ("1km", ref.parent), ("city", np.zeros(len(ref)))):
            actual, target = [x.groupby(groups).sum() for x in (frame, ref[WORK8])]
            rows.append(dict(arm=arm, level=level, metric="worker_proxy8", n=len(actual),
                             reference="D_protected_coarsened", **errors(actual, target, WORK8)))
    pd.DataFrame(rows).to_csv(root / "proxy.csv", index=False)
    city = pd.DataFrame({k: v[fields].astype(float).sum() for k, v in {"reference": ref, **combined}.items()})
    city.to_csv(root / "city.csv")
    for label in ("E_MiD", "E_SynPop"):
        combined[label].to_parquet(root / (label+"_including_residual.parquet"))
    print(metrics[metrics.level.eq("100m") & metrics.population.eq("including_residual")].pivot(
        index="arm", columns="metric", values="wape_pct")[["persons", "age_sex", "sizes", "age_and_size"]].round(3))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", choices=["mid", "synpop", "both", "cached"], default="cached")
    parser.add_argument("--host")
    parser.add_argument("--seed", type=int, default=1234)
    parser.add_argument("--first-group", action="store_true", help="Smoke test the largest 1 km group")
    args = parser.parse_args()
    ref, controls = reference()
    root = OUT if args.seed == 1234 else OUT / f"seed-{args.seed}"
    if args.first_group:
        ref = ref[ref.parent.eq(ref.parent.value_counts().idxmax())]
        root = root / "sample"
    for source in ("mid", "synpop"):
        if args.source in (source, "both"):
            run(ref, root, source, args.seed, args.host)
    if not args.first_group and args.source in ("both", "cached"):
        comparison(ref, controls, root, args.seed)


if __name__ == "__main__":
    main()
