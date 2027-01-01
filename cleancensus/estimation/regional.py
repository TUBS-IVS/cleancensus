"""Optional regional calibration of a sealed, uncalibrated annual estimate."""

import argparse
from collections import Counter
import json
import logging
from pathlib import Path
import tempfile

import numpy as np
import pandas as pd

from . import calibration as cal, households as h, seniors, sites

logger = logging.getLogger(__name__)
METHOD = "district_calibration"


def read_csv(path):
    return pd.read_csv(
        path,
        dtype={"ars": str, "ags": str, "district": str, "cell_id": str},
        float_precision="round_trip",
    )


def load_inputs(folder, year, ars):
    prior = read_csv(folder / "prior.csv")
    ages = read_csv(folder / "ages.csv")
    if (
        prior.empty
        or prior.duplicated(["ars", "district"]).any()
        or prior.district.isna().any()
        or not set(prior.ars) <= ars
        or not prior.prior_date.isin([f"{year - 1}-12", f"{year - 1}-12-31"]).all()
    ):
        raise ValueError("Expected distinct districts from the previous December")
    if (
        set(ages.ars) != ars
        or not ages.year.eq(year).all()
        or ages.duplicated(["ars", "start"]).any()
        or not ages.start.isin(range(101)).all()
        or not np.isfinite(ages[["male", "female"]]).all().all()
        or (ages[["male", "female"]] < 0).any().any()
    ):
        raise ValueError("Expected complete target-year age controls")
    age = {
        key: g.sort_values("start").set_index("start")[["male", "female"]]
        for key, g in ages.groupby("ars")
    }
    return prior, age


def attach(cells, keys, children):
    if (
        not cells[h.CELL].is_unique
        or len(keys) != len(cells)
        or not keys.control_id.notna().all()
        or not children.index.is_unique
        or set(children.index) != set(keys.control_id)
    ):
        raise ValueError("Incomplete household keys")
    keys = (
        keys.set_index("cell_id", verify_integrity=True)
        .loc[cells[h.CELL]]
        .reset_index()
    )
    keys.rename(columns={keys.columns[0]: "cell_id"}, inplace=True)
    pooled = keys.resolution.eq("1km_within_ars")
    if (
        not keys.ars.equals(cells[h.ARS])
        or not keys.parent.equals(cells[h.PARENT])
        or not keys.resolution.isin(["100m", "1km_within_ars"]).all()
        or not keys.loc[~pooled, "control_id"].equals(keys.loc[~pooled, "cell_id"])
        or (keys.groupby("control_id")[["ars", "parent", "resolution"]].nunique() != 1)
        .any()
        .any()
    ):
        raise ValueError("Household controls cross a parent or municipality")
    cells["pooled"] = pooled
    cells["children_target"] = keys.control_id.map(children.with_minors_by_size).where(
        ~pooled, 0.0
    )
    return keys


def fit(cells, prior, ages, weights, zones):
    fields = [*cal.AGETOTAL, *cal.HH, "dwellings", "adult_shortfall", "spatial_model"]
    read = [
        h.CELL,
        h.ARS,
        "outside_estimate",
        "unresolved",
        h.OUTSIDE,
        "has_reference_2022",
        "pooled",
        "children_target",
        *fields,
    ]
    blocks = []
    diagnostics = []
    if "dwelling_site_limit" in cells:
        read.append("dwelling_site_limit")
    for ars, z in cells[read].groupby(h.ARS, sort=False):
        g = prior.loc[prior.ars == ars].set_index("district")
        if not g.empty:
            w = cal.weights_for(z, g, weights.loc[weights.ars == ars])
            z = cal.calibrate(z, w, g, diagnostics=diagnostics)
            if g.stock.notna().any():
                if g.stock.isna().any():
                    raise ValueError("Incomplete dwelling prior")
                ix = g.index.get_indexer(zones.loc[z[h.CELL], "district"])
                if min(ix) < 0:
                    raise ValueError("Unknown dwelling district")
                z["dwellings"] = cal.redistribute(
                    z.dwellings.to_numpy(), z[h.HH_ADJ_100].to_numpy(), ix, w, g.stock,
                    z.get("dwelling_site_limit"),
                )
        blocks.append(cal.refine(z, ages[ars])[fields])
    fitted = pd.concat(blocks).sort_index()
    cells[fields] = fitted
    cells["dwelling_shortfall"] = (cells[h.HH_ADJ_100] - cells.dwelling_prior).clip(
        lower=0.0
    )
    cells["uncovered_households"] = (cells[h.HH_ADJ_100] - cells.dwellings).clip(
        lower=0.0
    )
    cells["method"] = METHOD
    cells.drop(columns=["pooled", "children_target"], inplace=True)
    return diagnostics


def aggregate(cells, keys):
    """Count pooled controls exactly once, with private ages separate from all residents."""
    names = ["hh_1", "hh_2", "hh_3", "hh_4", "hh_5", "hh_6plus"]
    fields = [
        h.POP,
        "private_estimate",
        "outside_estimate",
        "unresolved",
        "dwellings",
        h.HH_ADJ_100,
        *h.SIZE,
        "size_6plus_members",
        *h.SENIOR,
        *h.FAMILY,
        *h.LIVING,
        h.OWN_100,
        h.RENT_100,
    ]
    codes = keys.control_id
    desc = (
        keys[["ars", "parent", "control_id", "resolution"]]
        .drop_duplicates()
        .set_index("control_id")
    )
    a = desc.join(cells[[*fields, *h.AGES, *cal.PRIV]].groupby(codes, sort=False).sum())
    a["source_cells"] = codes.value_counts()
    age = a[cal.PRIV].to_numpy().reshape(len(a), 2, 101)
    a["adults"] = age[:, :, 18:].sum((1, 2))
    a["adult_shortfall"] = (a[h.HH_ADJ_100] - a.adults).clip(lower=0.0)
    if (
        a.adult_shortfall.max() > 1.0e-7
        or (a[h.HH_ADJ_100] - a.dwellings).max() > 1.0e-7
    ):
        raise ValueError("Insufficient adults or dwellings in a household control")
    bands = [0, 3, 6, 10, 15, 18, 20, 25, 30, 35, 40, 45, 50, 55, 60, 65, 70, 75, 80]
    labels = [
        f"private_{s}_{lo}_{hi - 1}"
        for s in ("male", "female")
        for lo, hi in zip(bands, bands[1:] + [101])
    ]
    grouped = pd.DataFrame(
        np.add.reduceat(age, bands, axis=2).reshape(len(a), -1),
        index=a.index,
        columns=labels,
    )
    mapping = {
        h.POP: "population",
        h.HH_ADJ_100: "households",
        **dict(zip(h.SIZE, names)),
    }
    controls = a[
        [
            "ars",
            "parent",
            "resolution",
            "source_cells",
            *fields[:5],
            "adults",
            "adult_shortfall",
            *fields[5:],
        ]
    ].rename(columns=mapping)
    return controls.join(grouped), a[a.resolution != "100m"].copy()


def senior_need(cells):
    """Persons of 65 and over that the senior households of a cell need at least (rule minimum_65plus)."""
    only, mixed, _ = (cells[c].to_numpy(dtype=float) for c in h.SENIOR)
    left, need = only.copy(), mixed.copy()
    for size, column in enumerate(h.SIZE, start=1):
        placed = np.minimum(cells[column].to_numpy(dtype=float), left)
        need += size * placed
        left -= placed
    return pd.Series(need, cells.index)


def settle_pool(cells, idx):
    """Swap senior households between the cells of a pool until no cell needs more seniors than it has.

    The pool as a whole is feasible, but its proportional split does not know the seniors of a cell.
    What cannot be swapped stays as it is, and the audit of the export decides.
    """
    only, mixed, without = h.SENIOR
    seniors = cells.loc[idx, [k for k in cal.PRIV if int(k.rsplit("_", 1)[1]) >= 65]].sum(axis=1)
    for i in idx:
        excess = senior_need(cells.loc[[i]]).iat[0] - seniors[i]
        if excess <= 1e-9:
            continue
        # A household of seniors holds at least one and here at most six of them.
        room = ((seniors - senior_need(cells.loc[idx])).clip(lower=0) / 6).drop(i)
        for j in room.sort_values(ascending=False).index:
            for kind in (only, mixed):
                moved = min(excess, cells.at[i, kind], room[j], cells.at[j, without])
                if moved > 0:
                    cells.loc[i, [kind, without]] += [-moved, moved]
                    cells.loc[j, [kind, without]] += [moved, -moved]
                    room[j] -= moved
                    excess -= moved
            if excess <= 1e-9:
                break
        if excess > 1e-9:
            logger.warning("No other cell of the pool can take %.6f senior households of %s", excess, cells.at[i, h.CELL])


def apply_seniors(cells, keys, controls, pooled, senior):
    """For a pool, spread losses proportionally, then fill gains in the same rows."""
    codes = keys.control_id
    single = keys.resolution.eq("100m")
    cells.loc[single, h.SENIOR] = senior.loc[codes[single]].values
    for code, idx in keys[~single].groupby("control_id").groups.items():
        cells.loc[idx, h.SENIOR] = cal.revise(
            cells.loc[idx, h.SENIOR].to_numpy(), senior.loc[code].to_numpy()
        )
        settle_pool(cells, idx)
    controls[h.SENIOR] = senior
    pooled[h.SENIOR] = senior.loc[pooled.index]
    actual = cells[h.SENIOR].groupby(codes).sum().loc[senior.index]
    if not np.allclose(actual, senior, atol=1.0e-7, rtol=0.0):
        raise ValueError("Senior totals differ from the calibrated grid")


def add_support(cells):
    """Derive optional diagnostics absent from the ordinary fit_private export."""
    if "has_reference_2022" not in cells:
        if (cells.method.isin(["capacity", "estip"]) & cells[h.REF + h.POP].eq(0)).any():
            raise ValueError("Re-export capacity sites with explicit has_reference_2022")
        cells["has_reference_2022"] = cells[h.REF + h.POP].notna()
    if "adult_shortfall" not in cells:
        ages = cells[cal.PRIV].to_numpy().reshape(len(cells), 2, 101)
        adults = ages[:, :, 18:].sum((1, 2))
        cells["adult_shortfall"] = (cells[h.HH_ADJ_100] - adults).clip(lower=0.0)
    if "spatial_model" not in cells:
        cells["spatial_model"] = cells.method


def prepare_cells(annual, year):
    cells = pd.read_parquet(annual / "cells_100m.parquet")
    if not cells.year.eq(year).all() or cells.method.eq(METHOD).any() or cells.empty:
        raise ValueError("Expected an uncalibrated annual grid for the specified year")
    add_support(cells)
    seed = [*h.AGES, h.HH_ADJ_100, "private_estimate", h.OWN_100]
    derived = h._grid(cells[seed].head(1), "100m").columns.difference(seed).tolist()
    cells.drop(
        columns=[*derived, "households_rounded", "private_rounded"], inplace=True
    )
    balance = read_csv(annual / "balance.csv").set_index("ars", verify_integrity=True)
    fields = [
        k for k in balance if k.startswith("open_size_") and k != "open_size_mean"
    ]
    cells = pd.concat(
        [cells, balance.loc[cells[h.ARS], fields].reset_index(drop=True)], axis=1
    )
    return cells, balance


def bounds(controls):
    # As in seniors.equations, split 6+ between consecutive integer sizes.
    # The largest households can accommodate the most minors per household.
    count = controls.hh_6plus.to_numpy(dtype=float)
    members = controls.size_6plus_members.to_numpy(dtype=float)
    mean = np.divide(members, count, out=np.zeros_like(count), where=count > 1e-10)
    mean = np.maximum(6., mean)
    small = np.floor(mean)
    large_count = count * (mean - small)
    fixed = controls[["hh_5", "hh_4", "hh_3", "hh_2"]].to_numpy(dtype=float)
    size = np.column_stack([large_count, count - large_count, fixed])
    children = (controls.private_estimate - controls.adults).clip(lower=0.0).to_numpy()
    capacity = np.column_stack([large_count * small, (count - large_count) * (small - 1),
                                fixed * [4., 3., 2., 1.]])
    if np.max(children - capacity.sum(1)) >= 1.0e-7:
        raise ValueError("Insufficient household capacity for minors")
    prior = np.cumsum(capacity, axis=1) - capacity
    take = (children[:, None] - prior).clip(min=0)
    fraction = np.divide(
        take, capacity, out=np.zeros_like(size), where=capacity > 1.0e-12
    ).clip(0, 1)
    lower = (fraction * size).sum(1)
    upper = np.minimum(children, size.sum(1))
    return pd.Series(np.minimum(lower, upper), index=controls.index), pd.Series(
        upper, index=controls.index
    )


def minor_controls(v, base, original):
    """Scale the auxiliary proposal without changing net municipal corrections."""
    soft = base.loc[v.index].copy()
    fac = v.households.div(original.replace(0.0, np.nan)).fillna(1.0)
    soft["lower"], soft["upper"] = bounds(v)
    soft["with_minors_by_size"] = base.with_minors_by_size * fac
    gap = (base.with_minors_soft - base.with_minors_by_size) * fac
    plus = gap.clip(lower=0.0)
    minus = (-gap).clip(lower=0.0)
    a = plus.groupby(v.ars).transform("sum")
    b = minus.groupby(v.ars).transform("sum")
    soft["with_minors_soft"] = (
        soft.with_minors_by_size
        + plus * (b / a).clip(upper=1.0).fillna(0.0)
        - minus * (a / b).clip(upper=1.0).fillna(0.0)
    )
    target = soft.with_minors_by_size
    if (
        not np.isfinite(soft[["with_minors_soft", "with_minors_by_size"]]).all().all()
        or (target - soft.upper).max() > 1.0e-7
        or (soft.lower - target).max() > 1.0e-7
        or (target - base.with_minors_by_size).groupby(v.ars).sum().abs().max() > 1.0e-6
    ):
        raise ValueError("Incompatible targets for households with minors")
    soft["core_conflict"] = target - v[h.FAMILY[2:4]].sum(axis=1) > 1.0e-7
    return soft


def load_children(path, year, grid_sha256):
    """Reject stale household targets even when the cells and bounds still match."""
    data = pd.read_parquet(path)
    if (
        data.empty
        or not {"year", "grid_sha256"}.issubset(data)
        or not data.year.eq(year).fillna(False).all()
        or not data.grid_sha256.eq(grid_sha256).fillna(False).all()
    ):
        raise ValueError("Expected child targets for this year and annual grid")
    return data.drop(columns=["year", "grid_sha256"])


def correct_sites(cells, keys, soft, baseline, weights, zones, evidence, year, grid_sha256):
    """Keep local profiles together when moving inherited non-residential weight."""
    district = sites.areas(cells, weights, zones)
    moves = sites.transfers(cells, evidence, district, keys.resolution.ne("100m"),
                            baseline, year, grid_sha256)
    plan = sites.apply(cells, soft, moves)
    controls, pooled = aggregate(cells, keys)
    soft = minor_controls(controls, soft, controls.households)
    for column in ["source", "receiver"]:
        plan[column] = plan[column].map(cells[h.CELL])
    return controls, pooled, soft, plan


def run(annual, inputs, output):
    """Publish only a complete export. Never apply the adjustment twice."""
    if output.exists():
        raise FileExistsError(output)
    manifest = json.loads((annual / "manifest.json").read_text(encoding="utf-8"))
    year = manifest["year"]
    if manifest["reference_date"] != f"{year}-12-31" or manifest["method"] == METHOD:
        raise ValueError("Expected an uncalibrated year-end export")
    coverage = manifest["coverage"]
    conflicts = manifest["conflicts"]
    if (
        manifest.get("release_status") != "checked"
        or manifest.get("release_blockers") != []
        or manifest.get("coverage_status") != "complete"
        or manifest.get("territory_status") != "checked"
        or ("conflict_status" in manifest and manifest["conflict_status"] != "clear")
        or conflicts["unassigned_ars"]
        or conflicts["unresolved_cells"]
        or coverage.get("unassigned_ars")
        or coverage.get("unresolved_territory_cells")
        or coverage.get("unassigned_cells_2022")
    ):
        raise ValueError(
            "Resolve annual coverage and release blockers before calibration"
        )
    for name in ["cells_100m.parquet", "controls.csv", "balance.csv"]:
        if h.sha256(annual / name) != manifest["outputs_sha256"][name]:
            raise ValueError(f"Annual checksum mismatch for {name}")
    cells, baseline = prepare_cells(annual, year)
    prior, ages = load_inputs(inputs, year, set(cells[h.ARS]))
    files = [
        "ages.csv",
        "prior.csv",
        "control_keys.parquet",
        "with_minors_soft.parquet",
        "district_weights.parquet",
    ]
    zones = None
    if prior.stock.notna().any():
        files.append("stock_zones.csv")
        zones = read_csv(inputs / "stock_zones.csv").set_index(
            "cell_id", verify_integrity=True
        )
    metadata = {
        "coverage": coverage,
        "release_status": manifest["release_status"],
        "release_blockers": manifest["release_blockers"],
        "coverage_status": manifest["coverage_status"],
        "territory_status": manifest["territory_status"],
        "annual_sha256": h.sha256(annual / "manifest.json"),
        "inputs_sha256": {name: h.sha256(inputs / name) for name in files},
        "district_municipalities": int(prior.ars.nunique()),
        "districts": len(prior),
        "cell_change_limit": cal.CAP,
        "base_method": manifest["method"],
    }
    for key in ("conflict_status", "baseline_version", "product"):
        if key in manifest:
            metadata[key] = manifest[key]
    children = load_children(
        inputs / "with_minors_soft.parquet",
        year,
        manifest["outputs_sha256"]["cells_100m.parquet"],
    )
    keys = attach(cells, pd.read_parquet(inputs / "control_keys.parquet"), children)
    original = cells[h.HH_ADJ_100].groupby(keys.control_id).sum()
    weights = pd.read_parquet(inputs / "district_weights.parquet")
    evidence = inputs / "site_evidence.parquet"
    use_sites = evidence.exists()
    if use_sites:
        initial = cells[[h.POP, h.HH_ADJ_100, "dwellings"]].copy()
        metadata["inputs_sha256"][evidence.name] = h.sha256(evidence)
    diagnostics = fit(cells, prior, ages, weights, zones)
    paths = dict(Counter(item["path"] for item in diagnostics))
    metadata["solver"] = {"municipalities": diagnostics, "paths": paths}
    print("District solver paths", paths, flush=True)
    print("Calibrated", len(cells), "cells", flush=True)
    controls, pooled = aggregate(cells, keys)
    soft = minor_controls(controls, children, original)
    if use_sites:
        controls, pooled, soft, plan = correct_sites(
            cells, keys, soft, initial, weights, zones, pd.read_parquet(evidence), year,
            manifest["outputs_sha256"]["cells_100m.parquet"],
        )
        metadata["site_corrections"] = int(plan.source.nunique())
    senior, issues = seniors.balance(controls, soft.with_minors_by_size)
    metadata.update(
        senior_conflicts_resolved=issues,
        family_warnings=int(soft.core_conflict.sum()),
        household_controls=len(controls),
        pooled_controls=len(pooled),
    )
    apply_seniors(cells, keys, controls, pooled, senior)
    targets = read_csv(annual / "controls.csv")
    output.parent.mkdir(exist_ok=True, parents=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as temp:
        dest = Path(temp) / "region"
        h.export_year(cells, dest, year, controls=targets, metadata=metadata)
        totals = read_csv(dest / "balance.csv").set_index("ars")
        cols = [
            "residents",
            "private_estimate",
            "outside_estimate",
            "households",
            "dwellings",
        ]
        if not np.allclose(
            totals[cols], baseline.loc[totals.index, cols], rtol=0.0, atol=1.0e-6
        ):
            raise ValueError("Annual municipal margins changed")
        receipt = json.loads((dest / "manifest.json").read_text(encoding="utf-8"))
        if use_sites:
            path = dest / "site_transfers.csv"
            plan.to_csv(path, index=False)
            receipt["outputs_sha256"][path.name] = h.sha256(path)
        for name, frame in [
            ("control_keys", keys),
            ("pooled_controls", pooled),
            ("household_controls", controls),
            ("with_minors_soft", soft),
        ]:
            path = dest / (name + ".parquet")
            frame.to_parquet(path, compression="zstd", index=name != "control_keys")
            receipt["outputs_sha256"][path.name] = h.sha256(path)
        (dest / "manifest.json").write_text(
            json.dumps(receipt, indent=2, allow_nan=False), encoding="utf-8"
        )
        dest.rename(output)
    print("Published", len(controls), "household controls in", output)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--annual", type=Path, required=True, help="Sealed annual directory"
    )
    parser.add_argument(
        "--inputs", type=Path, required=True, help="Regional prior and control tables"
    )
    parser.add_argument(
        "--output",
        type=Path,
        required=True,
        help="New directory for the regional estimate",
    )
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    run(args.annual, args.inputs, args.output)


if __name__ == "__main__":
    main()
