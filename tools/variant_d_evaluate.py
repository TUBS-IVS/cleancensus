"""Evaluate the full variant D and matched alternatives without exporting MiD donors."""
from __future__ import annotations

import argparse
import base64
import hashlib
import inspect
import io
import json
import re
import subprocess
import time
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import sparse
from scipy.optimize import linprog

from tools.bs_extract import AGE_STARTS, CELL, aggregate_mid
from tools.joint_pilot import ROOT, peak_memory_mib
from tools.synpop_pilot import AGE, COST, FEATURES, SIZES, errors, evaluate, improve
from tools.variant_d import process_inputs, project_paths


def residual_people(ref):
    """Round supported age-sex counts jointly within cells and across the city."""
    eligible = ref.households.eq(0) & ref.persons.gt(0)
    if (not ref.index.is_unique or not np.isfinite(ref[AGE + ["persons", "households"]]).all().all()
            or (ref[AGE + ["persons", "households"]] < 0).any().any()
            or not np.allclose(ref[AGE].sum(axis=1), ref.persons, rtol=1e-6, atol=1e-4)):
        raise ValueError("Invalid population targets")
    selected = ref.loc[eligible].sort_index()
    raw = selected[AGE].to_numpy(dtype=float)
    counts = np.floor(raw).astype(int)
    i, j = np.nonzero(raw > counts)
    if len(i):
        # The incidence matrix represents cell -> age-sex flows with bounded margins.
        n, m = raw.shape
        k = np.arange(len(i))
        a = sparse.coo_matrix((np.ones(2*len(i)), (np.r_[i, n+j], np.r_[k, k])),
                              shape=(n+m, len(i))).tocsr()
        people = selected.persons.to_numpy(dtype=float)
        margins = np.r_[people, raw.sum(axis=0)]
        base = np.r_[counts.sum(axis=1), counts.sum(axis=0)]
        left = round(people.sum()) - counts.sum()
        cost = -(people[i] % 1) - (raw[i, j] % 1) / (len(i)+1)
        result = linprog(cost, A_ub=sparse.vstack([a, -a]),
                         b_ub=np.r_[np.ceil(margins)-base, base-np.floor(margins)],
                         A_eq=sparse.csr_matrix(np.ones((1, len(i)))), b_eq=[left],
                         bounds=(0, 1), method="highs-ds")
        if not result.success:
            raise RuntimeError(result.message)
        counts[i, j] += np.rint(result.x).astype(int)
    output = pd.DataFrame(0, index=ref.index, columns=AGE)
    output.loc[selected.index, AGE] = counts
    output["persons"] = output[AGE].sum(axis=1)
    if (output.persons.sum() != round(selected.persons.sum())
            or (np.abs(counts.sum(axis=1) - selected.persons.to_numpy()) >= 1).any()
            or (np.abs(counts.sum(axis=0) - raw.sum(axis=0)) >= 1).any()
            or (np.abs(counts - raw) >= 1).any()):
        raise RuntimeError("Rounded residual does not respect the margins")
    return output


def add_residual(households, extra):
    """Add the same separate layer to every arm, without creating private households."""
    if (not households.index.is_unique or not extra.index.is_unique
            or not households.index.sort_values().equals(extra.index.sort_values())
            or not np.array_equal(extra[AGE].sum(axis=1), extra.persons)
            or not np.isfinite(extra).all().all() or (extra < 0).any().any()):
        raise ValueError("Invalid separate population")
    active = extra.index[extra.persons.gt(0)]
    if households.loc[active, ["persons", "households", *AGE]].ne(0).any().any():
        raise ValueError("Residual overlaps a private household")
    out = households.copy()
    cols = ["persons", *AGE]
    out[cols] = out[cols] + extra.loc[out.index, cols]
    return out


def placement(ref, assigned, seed, *, protect=False):
    """Return one permutation of whole donor occurrences, constrained to each square."""
    if not ref.index.is_unique or not assigned.index.isin(ref.index).all():
        raise ValueError("Missing or repeated reference cells")
    rng = np.random.default_rng(seed)
    take = np.arange(len(assigned))
    groups = assigned.groupby(assigned.index.map(ref.parent), sort=True).indices
    for parent, positions in groups.items():
        local = ref[ref.parent.eq(parent)]
        where = local.index.get_indexer(assigned.index[positions])
        rows = assigned.iloc[positions][FEATURES].to_numpy(dtype=float)
        strata = assigned.iloc[positions][EMPLOYED].to_numpy() if protect else None
        selected = improve(rows, where, local[FEATURES].to_numpy(), COST, rng, strata=strata)
        take[positions] = positions[selected]
    if (not np.array_equal(np.sort(take), np.arange(len(assigned)))
            or not assigned.index.map(ref.parent).equals(assigned.index[take].map(ref.parent))):
        raise RuntimeError("Invalid household permutation")
    return take


CARS = [f"OWN_CARS_{k}_agg" for k in ("0", "1", "2", "3plus")]
BIKES = [f"OWN_BIKES_{k}_agg" for k in ("0", "1", "2", "3", "4plus")]
EMPLOYED = [f"EMPLOYED_{s}_{k}_agg" for s in "MF" for k in ("16_29", "30_39", "40_49", "50_59", "60plus")]


def mobility(hh, people):
    """Match the archived car, bicycle and worker incidence definitions."""
    counts = hh.set_index("H_ID", verify_integrity=True)
    stats = pd.DataFrame(index=counts.index)
    for name, classes in (("number_of_cars", CARS), ("number_of_bicycles", BIKES)):
        v = counts[name]
        if (v.isna() | (v < 0) | (v % 1 != 0)).any():
            raise ValueError(f"Bad {name} counts")
        for i, key in enumerate(classes):
            stats[key] = v.clip(upper=len(classes)-1).eq(i)
    active = people.P_TAET.isin([1, 2, 3, 4, 6, 8]) & people.HP_ALTER.ge(16)
    band = np.searchsorted([30, 40, 50, 60], people.HP_ALTER, side="right")
    for i, name in enumerate(EMPLOYED):
        matches = active & people.HP_SEX.eq(1+i//5) & (band == i % 5)
        stats[name] = matches.groupby(people.H_ID).sum().reindex(stats.index, fill_value=0)
    return stats.astype(int)


def validate_expansion(part, expanded):
    ids = expanded.ZENSUS100m
    if not ids.isin(part.index).all() or not ids.map(part.parent).eq(expanded.ZENSUS1km).all():
        raise ValueError("Unexpected parent or cell")
    if not expanded.household_id.is_unique:
        raise ValueError("Duplicate household instance")
    diff = ids.value_counts().reindex(part.index, fill_value=0) - part.quota
    if diff.ne(0).any():
        raise ValueError(f"Unexpected quota errors: {diff[diff.ne(0)].head().to_dict()}")


def verify_donors(source, trial):
    for name in ("seed_persons.csv", "seed_households.csv"):
        if hashlib.sha256((source / name).read_bytes()).digest() != hashlib.sha256((trial / name).read_bytes()).digest():
            raise ValueError(f"Different donor file: {name}")


def load_households(base, folder, batch, part):
    """Read the actual selected household occurrences, keeping member keys on the host."""
    data = folder / batch / "data"
    if folder != base:
        verify_donors(base / batch / "data", data)
    path = folder / batch / "output"
    expanded = pd.read_csv(path / "synthetic_households.csv")
    ids = pd.read_csv(path / "final_expanded_household_ids.csv")
    pd.testing.assert_frame_equal(ids, expanded[ids.columns])
    expanded = expanded.loc[expanded.ZENSUS100m.isin(part.index)].copy()
    expanded["batch"] = batch
    active = expanded.H_ID.unique()
    h = pd.read_csv(data / "seed_households.csv",
                    usecols=["H_ID", "H_GR", "haustyp", "number_of_cars", "number_of_bicycles"])
    p = pd.read_csv(data / "seed_persons.csv", usecols=["H_ID", "HP_ALTER", "HP_SEX", "P_TAET"])
    p, h = p[p.H_ID.isin(active)], h[h.H_ID.isin(active)]
    unique = pd.DataFrame({"H_ID": active, "ZENSUS100m": active})
    values = aggregate_mid(unique, p, h)[FEATURES].join(mobility(h, p), validate="1:1")
    rows = values.loc[expanded.H_ID].set_axis(expanded.ZENSUS100m)
    return expanded, rows


def totals(ref, assigned):
    result = assigned.assign(households=1).groupby(level=0).sum().reindex(ref.index, fill_value=0)
    if not result[AGE].sum(axis=1).eq(result.persons).all():
        raise ValueError("Age counts differ from roster")
    for columns in (SIZES, CARS, BIKES):
        if not result[columns].sum(axis=1).eq(result.households).all():
            raise ValueError("Household count mismatch")
    return result


def exchange_on_host(base, folder, inputs, objective, seed, label, save, protect=False):
    assignments, records = [], []
    for batch, part in inputs.groupby("batch"):
        expanded, rows = load_households(base, folder, batch, part)
        if save:
            validate_expansion(part, expanded)
        assignments.append(expanded)
        records.append(rows)
    original = pd.concat(assignments, ignore_index=True)
    assigned = pd.concat(records)
    selected = placement(objective, assigned, seed, protect=protect)
    moved = assigned.iloc[selected].set_axis(assigned.index)
    before, after = totals(inputs, assigned), totals(inputs, moved)
    np.testing.assert_array_equal(before.households, after.households)
    pd.testing.assert_frame_equal(before.groupby(inputs.parent).sum(), after.groupby(inputs.parent).sum())
    if protect:
        pd.testing.assert_frame_equal(before[EMPLOYED], after[EMPLOYED])
    if save:
        allocation = original.iloc[selected].reset_index(drop=True).copy()
        for col in ("batch", "KREIS", "ZENSUS1km"):
            if not allocation[col].equals(original[col]):
                raise ValueError(f"Exchange crossed a {col} boundary")
        allocation["previous_cell"] = allocation.ZENSUS100m
        allocation["ZENSUS100m"] = original.ZENSUS100m
        if allocation.duplicated(["batch", "household_id"]).any():
            raise ValueError("Reused household instance")
        suffix = "-protected" if protect else ""
        allocation.to_parquet(folder / f"allocation-{seed}{suffix}.parquet", index=False)
    return before.assign(arm=label[0]), after.assign(arm=label[1])


def server_score(encoded, original, name, seed, protect):
    import sys

    if not re.fullmatch(r"cleancensus-d-[a-zA-Z0-9_-]+", name):
        raise ValueError("Unexpected run name")
    base, root, _ = project_paths()
    dest = root / name
    raw = base64.b64decode(encoded)
    if (dest / "inputs.sha256").read_text() != hashlib.sha256(raw).hexdigest():
        raise ValueError("Changed inputs")
    inputs = pd.read_parquet(io.BytesIO(raw))
    mobility_targets = []
    summaries = []
    for batch, part in inputs.groupby("batch"):
        status = json.loads((dest / batch / "completed.json").read_text())
        data = base / batch / "data"
        ctl = pd.read_csv(data / "control_totals_ZENSUS100m.csv", index_col=0)
        ctl.columns = ctl.columns.str.removesuffix("_ZENSUS100m")
        mobility_targets.append(ctl.loc[part.index, CARS + BIKES + EMPLOYED])
        summaries.append(dict(batch=batch, **status))
    baseline = pd.read_parquet(io.BytesIO(base64.b64decode(original)))
    pd.testing.assert_series_equal(baseline.parent, inputs.parent)
    a, b = exchange_on_host(base, base, inputs, baseline, seed, ("A", "B"), False, protect)
    d0, d = exchange_on_host(base, dest, inputs, inputs, seed, ("D_pre", "D"), True, protect)
    target = pd.concat(mobility_targets).assign(arm="reference")
    table = pd.concat([a, b, d0, d, target]).rename_axis(CELL).reset_index()
    (dest / "batch_metrics.json").write_text(json.dumps(summaries))
    sys.stdout.buffer.write(table.to_parquet(index=False))



def people_table(counts):
    """Emit simulated non-household residents, retaining only modeled age bands."""
    values = counts[AGE].to_numpy(dtype=int)
    i, j = np.nonzero(values)
    times = values[i, j]
    names = np.repeat(np.array(AGE)[j], times)
    result = pd.DataFrame({
        "person_id": [f"residual_{k:06d}" for k in range(len(names))],
        CELL: counts.index.to_numpy()[np.repeat(i, times)],
        "sex": [name[0] for name in names],
        "age_group": [int(name[1:]) for name in names],
        "source": "modeled_zero_households",
    })
    np.testing.assert_array_equal(result[CELL].value_counts().reindex(counts.index, fill_value=0), counts.persons)
    return result


def scoring_script(raw, baseline, name, seed, protect=False):
    code = "import base64, hashlib, io, json, re, numpy as np, pandas as pd\nfrom pathlib import Path\n"
    for key in ["AGE_STARTS", "CELL", "CARS", "BIKES", "EMPLOYED", "FEATURES", "SIZES", "AGE"]:
        code += f"{key}={globals()[key]!r}\n"
    code += f"COST=np.array({COST.tolist()!r})\n"
    for func in (project_paths, aggregate_mid, improve, placement, mobility, validate_expansion, verify_donors,
                 load_households, totals, exchange_on_host, server_score):
        code += inspect.getsource(func) + "\n"
    return code + f"\nserver_score({base64.b64encode(raw)!r}, {base64.b64encode(baseline)!r}, {name!r}, {seed}, {protect})"


def fingerprint(raw, baseline):
    return hashlib.sha256(hashlib.sha256(raw).digest() + hashlib.sha256(baseline).digest()).hexdigest()


def fetch_scores(host, run, seed, raw, original, protect):
    if not host or host.startswith("-"):
        raise ValueError("Invalid host")
    code = scoring_script(raw, original, run, seed, protect)
    command = ["ssh", "-oBatchMode=yes", "-oStrictHostKeyChecking=yes", host,
               "OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 ~/miniforge3/envs/eqasim/bin/python -Bu -"]
    result = subprocess.run(command, input=code.encode(), stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE, timeout=600)
    if result.returncode:
        raise RuntimeError(result.stderr.decode(errors="replace")[-1200:])
    return pd.read_parquet(io.BytesIO(result.stdout))


def mobility_metrics(arms, targets, ref):
    rows = []
    for arm, values in arms.items():
        for level in ("100m", "1km", "city"):
            x, y = values, targets
            if level != "100m":
                groups = ref.parent if level == "1km" else np.zeros(len(ref))
                x, y = [frame.groupby(groups).sum() for frame in (values, targets)]
            for metric, columns in (("cars", CARS), ("bikes", BIKES), ("employed", EMPLOYED)):
                rows.append(dict(arm=arm, level=level, metric=metric, n=len(x),
                                 reference="archived_integer_controls", **errors(x, y, columns)))
    return pd.DataFrame(rows)


def check_quota(arm, quota):
    if (not arm.index.is_unique or not arm.index.sort_values().equals(quota.index.sort_values())
            or not arm.households.eq(quota.loc[arm.index]).all()):
        raise ValueError("Unexpected household quota")


def compare(data, folder, archive, ref, inputs, protect=False):
    """Evaluate every variant with and without the common residual population."""
    def read_arm(name, columns):
        frame = data[data.arm.eq(name)].set_index(CELL, verify_integrity=True)
        if not frame.index.sort_values().equals(ref.index.sort_values()):
            raise ValueError(f"{name}: different coverage")
        scores = frame.loc[ref.index, columns]
        if (not np.isfinite(scores).all().all() or (scores < 0).any().any()
                or (scores % 1 != 0).any().any()):
            raise ValueError(f"{name}: invalid counts")
        return scores.astype(int)

    cols = FEATURES + ["households"]
    mobility_cols = CARS + BIKES + EMPLOYED
    models = {k: read_arm(k, cols + mobility_cols) for k in ("A", "B", "D_pre", "D")}
    targets = read_arm("reference", mobility_cols)
    for name, old in ([("A", "mid")] if protect else [("A", "mid"), ("B", "mid_exchange")]):
        pd.testing.assert_frame_equal(models[name][cols], pd.read_parquet(archive / f"{old}.parquet")[cols],
                                      check_dtype=False, check_exact=True)
    for start, end in (("A", "B"), ("D_pre", "D")):
        pd.testing.assert_frame_equal(models[start].groupby(ref.parent).sum(),
                                      models[end].groupby(ref.parent).sum())
        if protect:
            pd.testing.assert_frame_equal(models[start][EMPLOYED], models[end][EMPLOYED])
    mobility_metrics(models, targets, ref).to_csv(folder / "mobility.csv", index=False)
    arms = {k: v[cols] for k, v in models.items()}
    for label, saved in (("C", "C"), ("C_plus", "C_age")):
        arms[label] = pd.read_parquet(archive / f"{saved}.parquet")[cols]
    for name in ("C", "C_plus", "D_pre", "D"):
        check_quota(arms[name], inputs.quota)
    extra = residual_people(ref)
    extra.to_parquet(folder / "residual_cells.parquet")
    people_table(extra).to_parquet(folder / "residual_people.parquet", index=False)
    all_people = {k: add_residual(values, extra) for k, values in arms.items()}
    result = pd.concat([evaluate(group, ref, None).assign(population=kind)
                        for kind, group in (("private", arms), ("including_residual", all_people))],
                       ignore_index=True)
    result.to_csv(folder / "metrics.csv", index=False)
    for label, group in (("private", arms), ("including_residual", all_people)):
        path = folder / f"D_{label}.parquet"
        group["D"].to_parquet(path)
        pd.testing.assert_frame_equal(pd.read_parquet(path), group["D"], check_exact=True)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host")
    parser.add_argument("--run", required=True)
    parser.add_argument("--cached", action="store_true")
    parser.add_argument("--protect-employment", action="store_true",
                        help="Also constrain swaps to preserve each cell's ten employment categories")
    args = parser.parse_args()
    if not re.fullmatch(r"cleancensus-d-[a-zA-Z0-9_-]+", args.run):
        raise ValueError("Invalid run name")
    start = time.perf_counter()
    folder = ROOT / "variant-d" / args.run
    if args.protect_employment:
        folder = folder / "protected"
    folder.mkdir(exist_ok=True, parents=True)
    archive = ROOT / "synpop-1234"
    ref = pd.read_parquet(archive / "reference.parquet")
    cache = folder / "mid_aggregates.parquet"
    inputs = process_inputs()
    raw = inputs.to_parquet(compression="zstd")
    original = ref.to_parquet(compression="zstd")
    checksum = folder / "cache.sha256"
    if not args.cached:
        fetch_scores(args.host, args.run, 1234, raw, original, args.protect_employment).to_parquet(cache, index=False)
        checksum.write_text(fingerprint(raw, original) + hashlib.sha256(cache.read_bytes()).hexdigest())
    if checksum.read_text() != fingerprint(raw, original) + hashlib.sha256(cache.read_bytes()).hexdigest():
        raise ValueError("Input or aggregate checksum changed")
    report = compare(pd.read_parquet(cache), folder, archive, ref, inputs, args.protect_employment)
    summary = report.loc[report.level.eq("100m")].pivot(index=["population", "arm"],
                                                       columns="metric", values="wape_pct")
    print(summary.round(3).to_string())
    stats = {"run": args.run, "seed": 1234, "cached": args.cached, "cells": len(ref),
             "protect_employment": args.protect_employment,
             "elapsed_seconds": time.perf_counter()-start, "peak_mib": peak_memory_mib()}
    (folder / ("rescore.json" if args.cached else "run.json")).write_text(json.dumps(stats, indent=2))
    print(stats)


if __name__ == "__main__":
    main()
