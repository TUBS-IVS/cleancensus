"""Audit M and Repeat against linked household travel days and independent margins."""
from __future__ import annotations

import argparse
import base64
import inspect
import io
import json
from pathlib import Path
import re
import subprocess
import time
import zipfile

import numpy as np
import pandas as pd

from cleancensus.harmonization import (
    apply_adj_for_all_topics, downscale_topic, normalize_parent_categories_for_specs,
)
from cleancensus.topics import build_new_topic_specs
from tools import variant_m_pilot as m
from tools import variant_n_pilot as n
from tools import variant_o as o
from tools.bs_extract import CELL, PARENT, TARGET
from tools.joint_pilot import ROOT, TOP, raw_levels
from tools.synpop_pilot import AGE, SIZES, SOURCE
from tools.variant_e_pilot import fingerprint
from tools.variant_f_pilot import inputs

OUT = ROOT / "variant-o"


FAMILY = "Fam_TypNachKindern"


def check_harmonised(frame):
    """Raw topics store suppressed values as gaps or zeros, so their sums are too low."""
    spec, = build_new_topic_specs("100m", names=[FAMILY])
    total = spec.child_row_total_col+"_adj"
    if total not in frame:
        raise ValueError(f"{FAMILY} is not harmonised: no column {total}")
    gap = (frame[spec.child_cat_cols].sum(axis=1, skipna=False)-frame[total]).abs()
    if not gap.le(.01+.001*frame[total]).all():
        raise ValueError(f"{FAMILY} is not harmonised: categories miss {total}")


def harmonised_families():
    """Fit the family topic from 10 km over 1 km to 100 m, which fills suppressed categories.

    A cell without a published family total keeps the target 0; its families go to the other
    cells of the 1 km square.
    """
    top, middle, fine = (frame.fillna(0) for frame in raw_levels(
        pd.read_parquet(TARGET / "cells.parquet"), pd.read_parquet(TARGET / "parents.parquet")))
    for source, child, key, level in ((top, middle, TOP, "1km"), (middle, fine, PARENT, "100m")):
        specs = build_new_topic_specs(level, names=[FAMILY])
        if level == "1km":
            for spec in specs:
                source[spec.parent_cat_cols] = source[spec.parent_cat_cols].astype(float)
            normalize_parent_categories_for_specs(source, specs=specs, child_level=level, verbose=False)
        ids = dict(parent_id_col=key, child_parent_id_col=key)
        for spec in apply_adj_for_all_topics(source, child, specs=specs, verbose=False, **ids):
            fitted = downscale_topic(source, child, spec=spec, rake_max_iter=1000, **ids)
            child[spec.child_cat_cols] = fitted[spec.child_cat_cols]
    return fine


def family_targets(cells):
    """Separate indicators for core families with at least one minor."""
    suffix = "_mind_1Kind_unter18_Typ_der_Kernfamilie_nach_Kindern_100m-Gitter"
    fields = [["Vater", "Mutter"], ["Ehep", "EingetrLP", "NichtehelLG"]]
    data = harmonised_families()
    check_harmonised(data)
    data = data.set_index(CELL, verify_integrity=True).loc[cells, [k+suffix for group in fields for k in group]]
    if not np.isfinite(data).all().all() or (data < 0).any().any():
        raise ValueError("Missing or negative family totals")
    return pd.DataFrame({name: data[[k+suffix for k in group]].sum(axis=1)
                         for name, group in zip(["single", "multiple"], fields)})


def build(seeds):
    goal = inputs(1234, False)[0]
    people = pd.read_parquet(TARGET / SOURCE, columns=["household_id", "employment", "age_group", "gender"])
    ids = pd.Index(people.household_id.unique())
    codes = people.age_group+10*(people.gender-1)+20*people.employment.isin([3, 4, 5]).astype(int)
    original = o.roster(ids, people.household_id, codes)
    config = dict(seeds=seeds, cells=goal.index.tolist(), ages=AGE)
    digests = {}
    payload = io.BytesIO()
    with zipfile.ZipFile(payload, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for seed in seeds:
            for source in ("mid", "synpop"):
                for arm, root in (("M", m.destination(seed)), ("Repeat", n.destination(seed)/"repeat")):
                    name = f"{seed}_{source}_{arm}"
                    folder = root / source
                    meta = json.loads((folder/"run.json").read_text(encoding="utf-8"))
                    if meta["seed"] != seed or meta["source"] != source or meta["controls"] != fingerprint(goal):
                        raise ValueError("Wrong pilot inputs")
                    digests[name] = meta["digests"]
                    frame = m.checked_frame(folder, arm, digests[name])
                    if not frame.index.equals(goal.index):
                        raise ValueError("Mismatched cells")
                    archive.writestr(name+"_check.parquet", frame[AGE+SIZES].to_parquet(index=False))
                    if source == "mid":
                        config[name] = Path(meta["directory"]).name
                        continue
                    a = m.checked_frame(folder, arm+"_assignment", digests[name])
                    delta = None if arm == "M" else m.checked_frame(folder, "Repeat_delta", digests[name])
                    if delta is not None and list(delta.columns) != AGE:
                        raise ValueError("Misaligned ages")
                    q = o.rebuild(original, ids, a, delta)
                    slots = pd.DataFrame(q, columns=[str(i) for i in range(40)])
                    slots["cell"] = goal.index.get_indexer(a.cell).astype(np.int16)
                    archive.writestr(name+".parquet", slots.to_parquet(index=False, compression="zstd"))
                    directory = OUT / f"{seed}_{source}"
                    directory.mkdir(exist_ok=True, parents=True)
                    if arm == "Repeat":
                        pd.DataFrame({"instance": a.index, "cell": a.cell.to_numpy()}).to_parquet(
                            directory / "slots.parquet", index=False)
        archive.writestr("family.parquet", family_targets(goal.index).to_parquet(index=False))
        archive.writestr("config.json", json.dumps(config))
    return payload.getvalue(), goal, digests


def execute(host, seeds, reuse):
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]*", host):
        raise ValueError("Expected project SSH alias")
    start = time.perf_counter()
    payload, goal, digests = build(seeds)
    program = inspect.getsource(o)+f"\nhost({base64.b64encode(payload)!r}, {reuse!r})\n"
    command = ["ssh", "-oBatchMode=yes", "-oStrictHostKeyChecking=yes", "-oConnectTimeout=10", host,
               "OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1 ~/miniforge3/envs/eqasim/bin/python -Bu -"]
    result = subprocess.run(command, input=program.encode(), capture_output=True, timeout=600)
    if result.returncode:
        raise RuntimeError(result.stderr.decode(errors="replace")[-1400:])
    with zipfile.ZipFile(io.BytesIO(result.stdout)) as archive:
        meta = json.loads(archive.read("run.json"))
        names = list(digests)+[f"{seed}_{source}_{method}" for seed in seeds
                              for source in ("mid", "synpop") for method in ("Natural", "Family")]
        for name in names:
            counts = pd.read_parquet(io.BytesIO(archive.read(name+".parquet")))
            counts.index = goal.index
            if list(counts.columns) != ["single", "multiple", "no_adult"] or (counts < 0).any().any():
                raise ValueError("Invalid family aggregate")
            counts.to_parquet(OUT / (name+".parquet"))
        meta.update(seconds=time.perf_counter()-start, digests=digests, family_targets="harmonised")
        (OUT / ("run-"+"-".join(map(str, seeds))+".json")).write_text(json.dumps(meta, indent=2), encoding="utf-8")
    print(meta["folder"], meta["library"], round(meta["seconds"], 2), flush=True)
    print(pd.DataFrame(meta["runs"])[["seed", "source", "arm", "coverage", "person_coverage",
                                      "exact", "zero", "tv_pct", "max_uses"]].round(3).to_string(index=False))


SEEDS = (1234, 1235, 1236)
SOURCES = ("mid", "synpop")
ARMS = ("M", "Repeat", "Weights", "Link", "Balance", "Natural", "Family")


def audit(host):
    meta = json.loads((OUT / "run-1234-1235-1236.json").read_text(encoding="utf-8"))
    archives = {}
    for seed in SEEDS:
        path = n.destination(seed) / "repeat/mid/run.json"
        archives[f"{seed}_mid"] = Path(json.loads(path.read_text(encoding="utf-8"))["directory"]).name
    program = inspect.getsource(o)+f"\naudit_host({meta['folder']!r}, {archives!r})\n"
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]*", host):
        raise ValueError("Expected project SSH alias")
    command = ["ssh", "-oBatchMode=yes", "-oStrictHostKeyChecking=yes", "-oConnectTimeout=10", host,
               "OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1 ~/miniforge3/envs/eqasim/bin/python -Bu -"]
    result = subprocess.run(command, input=program.encode(), capture_output=True, timeout=600)
    if result.returncode:
        raise RuntimeError(result.stderr.decode(errors="replace")[-1400:])
    folder = OUT / "audit"
    folder.mkdir(exist_ok=True)
    with zipfile.ZipFile(io.BytesIO(result.stdout)) as archive:
        for seed in SEEDS:
            for source in SOURCES:
                for arm in ("M", "Repeat", "Balance", "Natural", "Family"):
                    key = f"{seed}_{source}_{arm}.parquet"
                    counts = pd.read_parquet(io.BytesIO(archive.read(key))).set_index("cell")
                    counts.columns = AGE+SIZES+["single", "multiple", "no_adult"]
                    counts.index.name = "GITTER_ID_100m"
                    counts.to_parquet(folder / key)
        weights = json.loads(archive.read("weights.json"))
    (folder / "summary.json").write_text(json.dumps(dict(folder=meta["folder"], **weights), indent=2),
                                         encoding="utf-8")
    print("Verified 30 stored household and member tables and evaluated weighting alone", flush=True)


def check_grid(actual, expected):
    pd.testing.assert_frame_equal(actual[AGE+SIZES], expected[AGE+SIZES], check_exact=True, check_dtype=False)


def distance(shares, goal):
    """Total variation in percentage points."""
    observed = np.asarray(shares, float)
    target = np.asarray(goal, float)
    if (observed.shape != target.shape or not np.isfinite([observed, target]).all()
            or np.min([observed, target]) < 0 or not np.allclose([observed.sum(), target.sum()], 100)):
        raise ValueError("Invalid shares")
    return float(np.abs(observed-target).sum()/2)


def evaluate():
    meta = json.loads((OUT / "run-1234-1235-1236.json").read_text(encoding="utf-8"))
    replay = json.loads((OUT / "audit/summary.json").read_text(encoding="utf-8"))
    if meta["folder"] != replay["folder"]:
        raise ValueError("Audit and pilot are from different runs")
    data = pd.DataFrame(meta["runs"]+replay["weights"])
    keys = ["seed", "source", "arm"]
    data = data.merge(pd.DataFrame(replay["modes"]), on=keys, validate="1:1").set_index(keys).sort_index()
    expected = pd.MultiIndex.from_product([SEEDS, SOURCES, ARMS], names=keys)
    if not data.index.sort_values().equals(expected.sort_values()):
        raise ValueError("Incomplete paired comparison")
    goal, _, _, ref, _, extra = inputs(1234, False)
    families = family_targets(goal.index)
    current = meta.get("family_targets") == "harmonised"
    if not current:
        print("Family was optimised towards the old unharmonised targets and has to be rerun; "
              "the scores below use the harmonised targets", flush=True)
    modes = ["walk", "bike", "transit", "motor"]
    # TU Dresden SrV 2023, city comparison v3, Table 14(a), Braunschweig, all trips.
    official = [28.9, 26.4, 8.8, 35.9]
    np.testing.assert_array_equal(data[modes].sum(axis=1), data.direct)
    data[modes] = 100*data[modes].div(data.direct, axis=0)
    data["mode_tv"] = [distance(s, official) for s in data[modes].to_numpy()]
    data["trips_per_day"] = data.direct/data.people
    data["exact_pct"] = 100*data.exact/data.households
    data["unlinked_people"] = data.persons-data.people
    data["unlinked_hh"] = data.households-data.matched
    np.testing.assert_array_equal(data.exact+data.near+data.broad, data.matched)
    for k in range(1, 7):
        data[f"coverage_{k}"] = data[f"linked{k}"]*100/data[f"size{k}"]
    for key, record in data.iterrows():
        seed, source, arm = key
        actual = dict(Link="Balance", Weights="Repeat").get(arm, arm)
        baseline = "M" if arm == "M" else "Repeat"
        folder = m.destination(seed) if baseline == "M" else n.destination(seed)/"repeat"
        digests = meta["digests"][f"{seed}_{source}_{baseline}"]
        original = m.checked_frame(folder / source, baseline, digests)
        rebuilt = pd.read_parquet(OUT / "audit" / f"{seed}_{source}_{actual}.parquet")
        check_grid(rebuilt, original)
        np.testing.assert_array_equal(rebuilt[SIZES].sum(axis=1), goal.quota)
        np.testing.assert_array_equal(rebuilt[AGE].sum(axis=1), original.persons)
        linked = pd.read_parquet(OUT / f"{seed}_{source}_{actual if actual != 'Balance' else 'Repeat'}.parquet")
        pd.testing.assert_frame_equal(rebuilt[linked.columns], linked, check_exact=True, check_dtype=False)
        after = rebuilt[AGE+SIZES].copy()
        after[AGE] += extra[AGE]
        for field, cols in (("sizes", SIZES), ("age_sex", AGE), ("joint", AGE+SIZES)):
            data.loc[key, field] = 100*(after[cols]-ref[cols]).abs().values.sum()/ref[cols].values.sum()
        trip_mix = record[["zero", "one_two", "three_four", "five_plus"]].to_numpy()
        np.testing.assert_allclose(record.tv_pct, distance(trip_mix, 100*np.array(meta["city"])))
        err = (rebuilt[families.columns]-families).abs()
        data.loc[key, "family_wape"] = 100*err.values.sum()/families.values.sum()
        data.loc[key, "single"] = rebuilt.single.sum()
        data.loc[key, "multiple"] = rebuilt.multiple.sum()
        data.loc[key, "no_adult"] = rebuilt.no_adult.sum()
        if arm == "Family":
            before = pd.read_parquet(OUT / f"{seed}_{source}_Repeat.parquet")
            delta = err.sum(axis=1)-(before[families.columns]-families).abs().sum(axis=1)
            if current and delta.max() > 1.e-7:
                raise ValueError("Local family regression")
            data.loc[key, "improved_cells"] = int((delta < -1.e-7).sum())
            data.loc[key, "worse_cells"] = int((delta > 1.e-7).sum())
    data.to_csv(OUT / "paired.csv")
    report = data.groupby(["source", "arm"]).mean(numeric_only=True)
    report.to_csv(OUT / "mean.csv")
    print(report[["coverage", "person_coverage", "exact_pct", "tv_pct", "mode_tv",
                  "family_wape", "joint"]].round(3).to_string())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", help="Project SSH alias for execution or verification")
    parser.add_argument("--run", action="store_true", help="Build and evaluate all three starts")
    parser.add_argument("--audit", action="store_true", help="Recheck the stored server-side links")
    parser.add_argument("--library", help="Reuse a previously built diary library on the host")
    args = parser.parse_args()
    if (args.run or args.audit) and not args.host:
        parser.error("Remote work requires --host")
    if args.run:
        execute(args.host, SEEDS, args.library)
    if args.audit or args.run:
        audit(args.host)
    evaluate()


if __name__ == "__main__":
    main()
