"""Regional comparison of household controls without rebuilding national artifacts."""
from __future__ import annotations

import argparse
import io
import json
import time
import tomllib
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd

from cleancensus.destatis_csv import DESTATIS_TABLES, DESTATIS_TOTALS_ONLY, build_col_name
from cleancensus.harmonization import (
    apply_adj_for_all_topics, build_topic_specs_for_level, downscale_topic,
    normalize_parent_categories_for_specs,
)
from cleancensus.topics import build_new_topic_specs
from cleancensus.tenure import HH_ADJ_100
from tools.bs_extract import CELL, PARENT, TARGET

ROOT = TARGET.parent
TOP = "GITTER_ID_10km"
BUILDINGS = ["Geb_Gebaeudetyp", "Geb_AnzahlWohnungen"]


def validate_groups(cells, parents):
    if cells[CELL].duplicated().any() or parents[PARENT].duplicated().any():
        raise ValueError("duplicate grid IDs")
    counts = cells.groupby(PARENT).size()
    expected = parents.set_index(PARENT).expected_children
    if not counts.reindex(expected.index).eq(expected).all():
        raise ValueError("incomplete group")
    missing = ~cells[PARENT].isin(expected.index)
    if missing.any() and not cells.loc[missing, "is_orphan"].all():
        raise ValueError("Missing parent")


def load_group(cells: Path, parents: Path, parent_id: str):
    group = [(PARENT, "=", parent_id)]
    fine, middle = (pd.read_parquet(p, filters=group) for p in (cells, parents))
    if middle.empty:
        raise ValueError("Missing parent")
    validate_groups(fine, middle)
    return fine, middle


def parse_raw(data, keys):
    if not data.index.is_unique:
        raise ValueError("Duplicate raw grid ID")
    frame = data.reindex(keys)
    status = pd.DataFrame("observed", index=frame.index, columns=frame.columns)
    status[frame.eq("0")] = "zero"
    status[frame.eq("–")] = "suppressed"
    status[frame.eq("")] = "blank"
    status.loc[~frame.index.isin(data.index)] = "absent"
    numbers = frame.replace({"–": None, "": None}).apply(pd.to_numeric, errors="raise")
    if (numbers < 0).any().any():
        raise ValueError("Negative raw category")
    return numbers, status


def _slice(archive, member, keys):
    """Filter raw CSV bytes before decoding to keep the pilot independent of national RAM."""
    encoded = {str(key).encode() for key in keys}
    with archive.open(member) as f:
        header = f.readline()
        body = b"".join(row for row in f if row.partition(b";")[0] in encoded)
    try:
        text = (header + body).decode("utf-8-sig")
    except UnicodeDecodeError:
        text = (header + body).decode("cp1252")
    frame = pd.read_csv(io.StringIO(text), sep=";", dtype=str,
                        keep_default_na=False, index_col=0)
    frame = frame.iloc[:, 2:].rename(columns=lambda c: build_col_name(c, member))
    return parse_raw(frame, pd.Index(keys, name=frame.index.name))


def read_raw(directory: Path, cells, parents, *, parents_only=False):
    """Retain all 1 km siblings intersecting a selected 10 km parent."""
    registry = DESTATIS_TABLES | DESTATIS_TOTALS_ONLY
    keys = {"100m": cells[CELL].unique(), "10km": parents[TOP].unique()}
    ids = set(keys["10km"])
    # The two coordinate suffixes are lower left corners, in whole metres.
    keys["1km"] = [f"CRS3035RES1000mN{int(pid.split('N')[-1].split('E')[0])+dy}E{int(pid.split('E')[-1])+dx}"
                   for pid in sorted(ids) for dy in range(0, 10000, 1000) for dx in range(0, 10000, 1000)]
    if parents_only:
        del keys["100m"]
    index = {k: [] for k in keys}
    states = {k: [] for k in keys}
    for path, meta in registry.items():
        print(path, flush=True)
        with zipfile.ZipFile(directory / path) as archive:
            for level in keys:
                raw, status = _slice(archive, meta["csv_names"][level], keys[level])
                index[level].append(raw)
                states[level].append(status)
    for level, parts in index.items():
        result = pd.concat(parts, axis=1)
        status = pd.concat(states[level], axis=1)
        if level != "100m":
            result = result.loc[status.ne("absent").any(axis=1)]
        if level == "1km":
            result[TOP] = [f"CRS3035RES10000mN{int(k.split('N')[-1].split('E')[0])//10000*10000}E{int(k.split('E')[-1])//10000*10000}"
                           for k in result.index]
        result.reset_index().to_parquet(TARGET / f"raw_{level}.parquet", index=False)
        filename = "raw_status" if level == "100m" else f"raw_status_{level}"
        status.to_parquet(TARGET / f"{filename}.parquet")


HOUSEHOLDS = ["Haushaltsgroesse", "Lebensform", "HH_Familientyp", "HH_Seniorenstatus"]


def catalog():
    return build_topic_specs_for_level("100m") + build_new_topic_specs("100m", tiers=[1, 2, 3])


def write_variant(folder, before, after, parents):
    folder.mkdir(exist_ok=True, parents=True)
    if set(before[CELL]) != set(after[CELL]):
        raise ValueError("Variant changes the grid")
    after = after.set_index(CELL, verify_integrity=True).loc[before[CELL]].reset_index()[after.columns]
    check = [c for c in before if c.startswith(("AGE_", "M_AGE_", "F_AGE_", "POP_TOTAL_", "GITTER_ID_"))
             or c in (HH_ADJ_100, "M_TOTAL", "F_TOTAL")]
    frozen = before[check].reset_index(drop=True)
    pd.testing.assert_frame_equal(frozen, after[check], check_exact=True)
    validate_groups(after, parents)
    after.to_parquet(folder / "cells.parquet", index=False, compression="zstd")
    parents.to_parquet(folder / "parents.parquet", index=False, compression="zstd")
    reread = pd.read_parquet(folder / "cells.parquet")
    pd.testing.assert_frame_equal(frozen, reread[check], check_exact=True)
    return reread


def update_parents(cells, parents, names):
    updated = parents.copy()
    for spec in catalog():
        if spec.name in names:
            keys = spec.child_cat_cols + [spec.child_row_total_col + "_adj"]
            totals = cells.groupby(PARENT)[keys].sum()
            columns = spec.parent_cat_cols + [keys[-1].replace("_100m-", "_1km-")]
            updated[columns] = totals.loc[parents[PARENT]].to_numpy()
    return updated


def solve_groups(cells, parents, folder, *, relief=None, buildings=False):
    from cleancensus.households import fit_households
    from cleancensus.buildings import fit_buildings

    start = time.perf_counter()
    validate_groups(cells, parents)
    inputs = []
    deviations = []
    parent_map = parents.set_index(PARENT, drop=False)
    for k, group in cells.groupby(PARENT, sort=True):
        if k not in parent_map.index:
            inputs.append(group)
            continue
        row = parent_map.loc[k]
        if buildings:
            result, diff = fit_buildings(group, row)
        else:
            result, diff = fit_households(group, row, relief=relief)
        inputs.append(result)
        deviations.append(diff)
    result = pd.concat(inputs, ignore_index=True)
    topics = BUILDINGS + ["Whg_Gebaeudetyp"] if buildings else HOUSEHOLDS
    updated = update_parents(result, parents, topics)
    write_variant(folder, cells, result, updated)
    pd.concat(deviations, ignore_index=True).to_parquet(folder / "deviations.parquet")
    print(folder.name, len(inputs), "groups in", round(time.perf_counter()-start, 2), "s", flush=True)



def raw_levels(cells, parents):
    raw = pd.read_parquet(TARGET / "raw_100m.parquet")
    fine = cells[[CELL, PARENT]].merge(raw, on=CELL, validate="1:1", how="left")
    top = pd.read_parquet(TARGET / "raw_10km.parquet")
    middle = pd.read_parquet(TARGET / "raw_1km.parquet")
    return top[top[TOP].isin(parents[TOP])].copy(), middle[middle[TOP].isin(parents[TOP])].copy(), fine


def fitting_levels(cells, parents):
    """Keep the original joint inventory for the four recalculated source topics."""
    top, middle, fine = raw_levels(cells, parents)
    names = {"Geburtsland", "Pers_StaatsangGruppen", *BUILDINGS}
    fields = [c for s in catalog() if s.name in names
              for c in [s.child_row_total_col.replace("_100m-", "_1km-"), *s.parent_cat_cols]]
    return top, middle.dropna(how="all", subset=fields), fine


def replace_topics(base, revised, key, columns):
    updated = base.copy()
    updated[columns] = revised.set_index(key, verify_integrity=True).loc[base[key], columns].to_numpy()
    return updated


def topic_columns(names, level):
    specs = [s for s in catalog() if s.name in names]
    return [c.replace("_100m-", f"_{level}-") for s in specs
            for c in [*s.child_cat_cols, s.child_row_total_col + "_adj"]]


def prepare_hierarchy(cells, parents, dest):
    from cleancensus.hierarchy import harmonize_hierarchy

    top, middle, fine = fitting_levels(cells, parents)
    topics = ["Geburtsland"]
    top, middle, fine, events = harmonize_hierarchy(top, middle, fine, topics=topics)
    revised = replace_topics(cells, fine, CELL, topic_columns(topics, "100m"))
    km = replace_topics(parents, middle, PARENT, topic_columns(topics, "1km"))
    write_variant(dest, cells, revised, km)
    events.to_csv(dest / "events.csv", index=False)
    for spec in (s for s in catalog() if s.name in topics):
        for frame, fields in [(revised, spec.child_cat_cols), (km, spec.parent_cat_cols)]:
            v = frame[fields].to_numpy()
            np.testing.assert_allclose(v[:, 1], v[:, 2:].sum(axis=1), rtol=1e-6, atol=1e-5, equal_nan=False)
            total = spec.child_row_total_col.replace("_100m-", "_1km-") if frame is km else spec.child_row_total_col
            np.testing.assert_allclose(v[:, :2].sum(axis=1), frame[total+"_adj"], rtol=1e-6, atol=1e-5, equal_nan=False)
    top.to_parquet(dest / "top.parquet", index=False)
    middle.to_parquet(dest / "siblings.parquet", index=False)


def prepare_stock(cells, parents, dest):
    top, middle, fine = fitting_levels(cells, parents)
    # Match the existing IPF seed convention only after recording missingness.
    top, middle, fine = (df.fillna(0) for df in (top, middle, fine))
    for src, child, key, level in [(top, middle, TOP, "1km"), (middle, fine, PARENT, "100m")]:
        specs = build_new_topic_specs(level, names=BUILDINGS)
        if level == "1km":
            for spec in specs:
                src[spec.parent_cat_cols] = src[spec.parent_cat_cols].astype(float)
            normalize_parent_categories_for_specs(src, specs=specs, child_level=level, verbose=False)
        opts = dict(parent_id_col=key, child_parent_id_col=key)
        adjusted = apply_adj_for_all_topics(src, child, specs=specs, verbose=False, **opts)
        for spec in adjusted:
            result = downscale_topic(src, child, spec=spec, rake_max_iter=1000, **opts)
            child[spec.child_cat_cols] = result[spec.child_cat_cols]
    revised = replace_topics(cells, fine, CELL, topic_columns(BUILDINGS, "100m"))
    km = replace_topics(parents, middle, PARENT, topic_columns(BUILDINGS, "1km"))
    write_variant(dest, cells, revised, km)
    return revised, km



def first_conflict(cells):
    singles = {s.name: s.child_cat_cols[0] for s in catalog() if s.name in HOUSEHOLDS[:3]}
    x = cells[singles["Haushaltsgroesse"]]
    mismatch = sum((x - cells[singles[t]]).abs() for t in HOUSEHOLDS[1:3])
    counts = cells.POP_TOTAL_100m_adj.gt(0).groupby(cells[PARENT]).sum()
    options = cells.loc[mismatch.gt(1e-5) & cells[PARENT].isin(counts[counts >= 2].index), PARENT]
    if options.empty:
        raise ValueError("No complete group with a single-household conflict")
    return options.min()


def change_metrics(before, after, fields):
    source, result = [f.set_index(CELL, verify_integrity=True) for f in (before, after)]
    if not source.index.sort_values().equals(result.index.sort_values()):
        raise ValueError("Different cells")
    x = source[fields].to_numpy(float)
    y = result.loc[source.index, fields].to_numpy(float)
    if not np.isfinite(x).all() or not np.isfinite(y).all() or (y < 0).any():
        raise ValueError("Invalid categories")
    diff = np.abs(y-x).sum(axis=1)
    return dict(cells=len(x), absolute=diff.sum(), p95=np.percentile(diff, 95),
                maximum=diff.max(), opened=int(((x == 0) & (y > 1e-5)).sum()))


def inventory(frame, level):
    return [s.name for s in catalog()
            if s.child_row_total_col.replace("_100m-", f"_{level}-") + "_adj" in frame]


def validate_membership(before, after):
    a, b = [df.set_index(CELL, verify_integrity=True)[PARENT].sort_index() for df in (before, after)]
    if not a.equals(b):
        raise ValueError("Changed cell membership")


def combined_output(cells, dest):
    """Compose independent corrections without feeding them back into the comparison."""
    fine, middle = [pd.read_parquet(dest / "buildings" / f"{key}.parquet") for key in ("cells", "parents")]
    validate_membership(cells, fine)
    for arm, topics in (("hierarchy", ["Geburtsland"]), ("age", HOUSEHOLDS)):
        other = pd.read_parquet(dest / arm / "cells.parquet")
        validate_membership(cells, other)
        fields = [col for col in topic_columns(topics, "100m") if col != HH_ADJ_100]
        fine = replace_topics(fine, other, CELL, fields)
        km = pd.read_parquet(dest / arm / "parents.parquet")
        middle = replace_topics(middle, km, PARENT, topic_columns(topics, "1km"))
    result = write_variant(dest / "combined", cells, fine, middle)
    return audit_pair(result, pd.read_parquet(dest / "combined/parents.parquet"), "combined", "candidate")


def audit_pair(fine, coarse, name, stage, *, upper=False):
    from cleancensus.consistency import audit

    key = TOP if upper else PARENT
    fine.attrs["complete_parent_ids"] = tuple(coarse[key])
    if stage != "raw":
        if upper:
            fine.attrs["active_topics"] = coarse.attrs["active_topics"] = ("Geburtsland",)
        else:
            fine.attrs["active_topics"] = inventory(fine, "100m")
            coarse.attrs["active_topics"] = inventory(coarse, "1km")
    result = audit(fine, coarse, stage=stage)
    result.insert(0, "variant", name)
    bad = result.loc[result.status.eq("error"), ["level", "topic", "rule"]]
    if not bad.empty:
        raise ValueError(f"{name}: invalid active inputs {bad.head().to_dict('records')}")
    return result


def summarize(cells, parents, dest):
    """Check stored results, including the original rather than relocated margins."""
    from cleancensus.households import household_shortages

    top, middle, raw = raw_levels(cells, parents)
    selected = middle[middle[PARENT].isin(parents[PARENT])].copy()
    reports = [audit_pair(raw, selected, "raw", "raw"),
               audit_pair(middle, top, "raw_upper", "raw", upper=True),
               audit_pair(cells, parents, "input", "baseline")]
    siblings, high = [pd.read_parquet(dest / "hierarchy" / f"{key}.parquet")
                      for key in ("siblings", "top")]
    if set(siblings[PARENT]) != set(fitting_levels(cells, parents)[1][PARENT]):
        raise ValueError("Missing hierarchy siblings")
    reports.append(audit_pair(siblings, high, "hierarchy_upper", "candidate", upper=True))
    status = pd.read_parquet(TARGET / "raw_status.parquet").loc[cells[CELL]]
    field_groups = {"hierarchy": ["Geburtsland"], "singles": HOUSEHOLDS,
                    "households": HOUSEHOLDS, "half": HOUSEHOLDS, "age": HOUSEHOLDS,
                    "stock": BUILDINGS + ["Whg_Gebaeudetyp"], "buildings": BUILDINGS + ["Whg_Gebaeudetyp"]}
    changes, margins, shortages, signals = [], [], [], []
    city = cells[next(k for k in cells if k.endswith("_ARS"))].str.startswith("03101", na=False)
    small = cells[HH_ADJ_100].between(0, 5, inclusive="right")
    for name, topics in field_groups.items():
        path = dest / name
        fitted, km = [pd.read_parquet(path / f"{k}.parquet") for k in ("cells", "parents")]
        validate_groups(fitted, km)
        if not cells[CELL].equals(fitted[CELL]) or not parents[PARENT].equals(km[PARENT]):
            raise ValueError(f"{name}: changed grid")
        ref, parent_ref = (stock, stock_parent) if name == "buildings" else (cells, parents)
        if name == "stock":
            stock, stock_parent = fitted, km
        fields = topic_columns(topics, "100m")
        fixed = [col for col in ref if col not in fields or col == HH_ADJ_100]
        pd.testing.assert_frame_equal(ref[fixed], fitted[fixed], check_exact=True, check_like=True)
        checks = audit_pair(fitted, km, name, "baseline" if name == "stock" else "candidate")
        reports.append(checks)
        if name in ("households", "half", "age"):
            hard = checks.loc[checks.level.eq("100m") & checks.topic.isin(HOUSEHOLDS)
                              & ~checks.rule.str.startswith(("minimum_", "households_vs_"))]
            if not hard.status.eq("pass").all():
                raise ValueError(f"{name}: failed household identities")
            need = pd.concat([household_shortages(g) for _, g in fitted.groupby(PARENT)])
            need["variant"] = name
            need["city"] = need[CELL].isin(cells.loc[city, CELL])
            shortages.append(need)
        if name == "hierarchy":
            for check in (checks, reports[3]):
                required = check.topic.eq("Geburtsland") & check.rule.isin(["row_total", "foreign_subgroups"])
                if not check.loc[required, "status"].eq("pass").all():
                    raise ValueError("Hierarchy does not balance")
        for spec in (s for s in catalog() if s.name in topics):
            cols = spec.child_cat_cols
            for state in ("observed", "zero", "suppressed", "blank", "absent"):
                flags = status[cols].eq(state).to_numpy()
                delta = fitted[cols].to_numpy(float)[flags]
                signals.append(dict(variant=name, topic=spec.name, state=state, entries=flags.sum(),
                                    mass=delta.sum(), positive=(delta > 1e-5).sum(),
                                    observed_error=np.abs(delta - raw[cols].to_numpy()[flags]).sum()
                                    if state in ("observed", "zero") else np.nan))
            if spec.name not in inventory(ref, "100m"):
                continue
            for scope, mask in {"all": cells[CELL].notna(), "city": city, "small": city & small}.items():
                if mask.any():
                    changes.append(dict(variant=name, scope=scope, topic=spec.name,
                                        **change_metrics(ref.loc[mask], fitted.loc[mask], cols)))
            for col in spec.parent_cat_cols + [spec.child_row_total_col.replace("_100m-", "_1km-")+"_adj"]:
                margins.append(pd.DataFrame({PARENT: km[PARENT], "variant": name, "topic": spec.name,
                                             "category": col, "old": parent_ref[col], "new": km[col],
                                             "delta": km[col].astype(float) - parent_ref[col].astype(float)}))
    by_rule = ["level", "topic", "rule"]
    base = reports[2].set_index(by_rule)
    stock_audit = reports[-2].set_index(by_rule)
    reports.append(combined_output(cells, dest))
    table = pd.concat(reports, ignore_index=True)
    for i, row in table.iterrows():
        if row.stage != "candidate" or row.variant == "hierarchy_upper":
            continue
        comparison = stock_audit if row.variant in ("buildings", "combined") else base
        prior = comparison.loc[tuple(row[c] for c in by_rule)]
        if row.checked and prior.checked:
            actual, old = set(row.affected_ids), set(prior.affected_ids)
            table.loc[i, "resolved"] = len(old - actual - set(row.missing_ids))
            table.loc[i, "new"] = len(actual - old - set(prior.missing_ids))
    details = ["affected_ids", "differences", "missing_ids", "invalid_ids", "missing_columns"]
    table.drop(columns=details[:-1]).to_csv(dest / "audit.csv", index=False)
    table[["variant", *by_rule, *details]].to_parquet(dest / "conflicts.parquet", index=False)
    pd.DataFrame(changes).to_csv(dest / "changes.csv", index=False)
    pd.DataFrame(signals).to_csv(dest / "signals.csv", index=False)
    pd.concat(margins).to_parquet(dest / "margins.parquet", index=False)
    pd.concat(shortages).to_parquet(dest / "shortages.parquet", index=False)


def peak_memory_mib():
    import sys
    if sys.platform == "win32":
        import ctypes
        from ctypes import wintypes

        class Counters(ctypes.Structure):
            _fields_ = [("cb", wintypes.DWORD), ("faults", wintypes.DWORD),
                        ("peak", ctypes.c_size_t), ("other", ctypes.c_size_t * 7)]
        counters = Counters()
        size = ctypes.sizeof(counters)
        if not ctypes.windll.psapi.GetProcessMemoryInfo(
                wintypes.HANDLE(-1), ctypes.byref(counters), size):
            raise ctypes.WinError()
        return counters.peak / 2**20
    import resource
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / (2**20 if sys.platform == "darwin" else 1024)


def main():
    from cleancensus.households import share_singles

    start = time.perf_counter()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=Path("config_tier1_2.toml"))
    parser.add_argument("--ars", choices=["03101"], default="03101")
    parser.add_argument("--first-group", action="store_true")
    parser.add_argument("--raw-dir", type=Path, help="Extract the 22 raw tables from local ZIP archives")
    parser.add_argument("--summarize", action="store_true", help="Audit stored results without refitting")
    args = parser.parse_args()
    config = tomllib.loads(args.config.resolve().read_text(encoding="utf-8"))
    tiers = config["harmonize"]["tiers"]
    expected = build_topic_specs_for_level("100m") + build_new_topic_specs("100m", tiers=tiers)
    cells, parents = [pd.read_parquet((TARGET / f"{key}.parquet").resolve()) for key in ("cells", "parents")]
    validate_groups(cells, parents)
    if args.raw_dir:
        read_raw(args.raw_dir.resolve(), cells, parents)
    dest = ROOT
    if args.first_group:
        dest = ROOT / "example"
        group = first_conflict(cells)
        cells, parents = [f.loc[f[PARENT].eq(group)].reset_index(drop=True) for f in (cells, parents)]
    active = inventory(cells, "100m")
    if not set(HOUSEHOLDS + ["Geburtsland", "Whg_Gebaeudetyp"]).issubset(active):
        raise ValueError(f"Missing pilot inputs in {TARGET.resolve()}")
    info = {"groups": len(parents), "cells": len(cells), "active": active,
            "missing_from_profile": [s.name for s in expected if s.name not in active],
            "audit_only": args.summarize}
    if not args.summarize:
        prepare_hierarchy(cells, parents, dest / "hierarchy")
        singles = share_singles(cells)
        write_variant(dest / "singles", cells, singles, update_parents(singles, parents, HOUSEHOLDS))
        for name, relief in [("households", None), ("half", .5), ("age", 1.)]:
            solve_groups(cells, parents, dest / name, relief=relief)
        stock, km = prepare_stock(cells, parents, dest / "stock")
        solve_groups(stock, km, dest / "buildings", buildings=True)
    summarize(cells, parents, dest)
    info.update(seconds=time.perf_counter()-start, peak_mib=peak_memory_mib())
    (dest / ("audit_run.json" if args.summarize else "run.json")).write_text(json.dumps(info, indent=2))
    print(info)


if __name__ == "__main__":
    main()
