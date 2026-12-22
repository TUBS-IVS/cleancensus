"""Read the archived Braunschweig controls and share only per-cell aggregates."""
from __future__ import annotations

import argparse
import io
import subprocess
import sys
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq

CELL = "GITTER_ID_100m"
PARENT = "GITTER_ID_1km"
AGE_STARTS = [0, 6, 15, 18, 25, 30, 40, 50, 65, 75]
HISTORICAL = ("batch_001", "batch_021", "batch_043")
TARGET = Path("data/outputs/joint-pilot/input")


def aggregate_mid(expanded, persons, households):
    """Count members for each occurrence of a donor, never export donor identifiers."""
    people = persons[persons.H_ID.isin(expanded.H_ID)].copy()
    if not people.HP_SEX.isin([1, 2]).all() or not people.HP_ALTER.ge(0).all():
        raise ValueError("Invalid MiD age or sex")
    members = people.groupby("H_ID")
    hh = households.set_index("H_ID", verify_integrity=True).loc[expanded.H_ID.unique()]
    size = members.size().reindex(hh.index)
    if not size.eq(hh.H_GR).all():
        raise ValueError("Inconsistent donor roster")
    old = people.HP_ALTER.ge(65).groupby(people.H_ID).sum().reindex(hh.index)
    out = pd.DataFrame({"households": 1, "persons": size, "mixed": old.between(1, size-1),
                        "older": old.eq(size), "younger": old.eq(0)}, index=hh.index)
    for k in range(1, 7):
        out[f"size{k}"] = size.clip(upper=6).eq(k)
    for k, types in enumerate(([1], [2, 3], [4])):
        out[f"building{k}"] = hh.haustyp.isin(types)
    bins = np.searchsorted(AGE_STARTS, people.HP_ALTER, side="right") - 1
    for code, sex in enumerate("MF", 1):
        for i in range(len(AGE_STARTS)):
            out[f"{sex}{i}"] = (people.HP_SEX.eq(code) & (bins == i)).groupby(people.H_ID).sum()
    return out.astype(int).loc[expanded.H_ID].groupby(expanded.ZENSUS100m.to_numpy()).sum()


def select_rows(source, column, keys):
    parts = []
    values = pa.array(list(keys))
    for block in source.iter_batches(batch_size=16384):
        keep = pc.is_in(block.column(block.schema.get_field_index(column)), value_set=values)
        if pc.any(keep).as_py():
            parts.append(block.filter(keep))
    return pa.Table.from_batches(parts).to_pandas()


def export_archive(root: Path):
    run = root / "prod-sumo/eqasim-bs/eqasim-data"
    batches = run / "popsim_work_allfeat_opt"
    folder = run / "data/braunschweig/popsim/cells"
    source = pq.ParquetFile(folder / "zensus2022_grid_100m_de_prepared.parquet")
    ars = next(c for c in source.schema.names if c.endswith("_ARS"))
    ids = source.read(columns=[CELL, PARENT, ars]).to_pandas().set_index(CELL, verify_integrity=True)
    in_city = ids[ars].astype(str).str.startswith("03101")
    mapping = pd.concat([pd.read_csv(file, dtype=str).assign(batch=file.parts[-3])
                         for file in sorted(batches.glob("batch_*/data/geo_cross_walk.csv"))])
    mapping = mapping.set_index("ZENSUS100m", verify_integrity=True)
    if len(mapping) != 43598:
        raise ValueError("Unexpected archived crosswalk")
    selected = mapping.KREIS.eq("03101") | mapping.batch.isin(HISTORICAL) | mapping.index.isin(ids.index[in_city])
    mapping = mapping.loc[selected].copy()
    if not mapping.index.isin(ids.index).all():
        raise ValueError("Crosswalk missing from prepared grid")
    target = ids.index[in_city].union(mapping.index)
    parent_ids = ids.loc[target, PARENT].unique()
    expected = ids.groupby(PARENT).size()
    children = select_rows(source, PARENT, parent_ids)
    if not children.groupby(PARENT).size().eq(expected.loc[children[PARENT].unique()]).all():
        raise ValueError("Partial parent group")
    parents = select_rows(pq.ParquetFile(folder / "zensus2022_grid_1km_de_binned.parquet"),
                          PARENT, parent_ids)
    parents["expected_children"] = parents[PARENT].map(expected)
    results = []
    for batch, part in mapping.groupby("batch"):
        path = batches / batch
        census = pd.read_csv(path / "data/control_totals_ZENSUS100m.csv", index_col=0)
        quota = census.iloc[:, 0].loc[part.index]
        for label, src in [("base", path), ("fractional", root / "diagnostics-mid-lod2/joint-controls-20261221/fractional" / batch)]:
            if label == "fractional" and batch not in HISTORICAL:
                continue
            exp = pd.read_csv(src / "output/final_expanded_household_ids.csv")
            exp = exp[exp.ZENSUS100m.isin(part.index)]
            hh = pd.read_csv(path / "data/seed_households.csv", usecols=["H_ID","H_GR","haustyp"])
            pp = pd.read_csv(path / "data/seed_persons.csv", usecols=["H_ID","HP_ALTER","HP_SEX"])
            grouped = aggregate_mid(exp, pp, hh).reindex(part.index, fill_value=0)
            delta = grouped.households - quota
            if delta.ne(0).any():
                print(batch, label, "archived deviations:", delta[delta.ne(0)].to_dict(), file=sys.stderr)
            results.append(grouped.assign(batch=batch, district=part.KREIS, arm=label, quota=quota).rename_axis(CELL).reset_index())
    result = pd.concat(results, ignore_index=True)
    with zipfile.ZipFile(sys.stdout.buffer, "w") as archive:
        for name, df in [("cells", children), ("parents", parents), ("mid", result)]:
            archive.writestr(name + ".parquet", df.to_parquet(index=False, compression="zstd"))


def fetch(host: str, dest: Path):
    """Use a configured SSH alias, leave no files on the server."""
    if not host or host.startswith("-"):
        raise ValueError("Invalid SSH host")
    proc = subprocess.run(["ssh", "-oBatchMode=yes", "-oStrictHostKeyChecking=yes", host,
                           "~/miniforge3/envs/eqasim/bin/python - --export"],
                          input=Path(__file__).read_bytes(), stdout=subprocess.PIPE,
                          check=True, timeout=600)
    dest.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(io.BytesIO(proc.stdout)) as z:
        for name in ("cells.parquet", "parents.parquet", "mid.parquet"):
            data = z.read(name)
            print(name, pq.ParquetFile(io.BytesIO(data)).metadata.num_rows)
            (dest / name).write_bytes(data)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host")
    parser.add_argument("--export", action="store_true")
    args = parser.parse_args()
    if args.export:
        export_archive(Path.home() / "prod100_sumo_20261219")
    elif args.host:
        fetch(args.host, TARGET)
    else:
        parser.error("Provide a configured --host")
