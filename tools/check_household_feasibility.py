"""Run with python -m tools.check_household_feasibility CELLS PARENTS CONTROLS Z22 OUTPUT.

CELLS and PARENTS are finished 100 m and 1 km parquet files. CONTROLS
is the v8 integer control parquet indexed by ZENSUS100m. Z22 contains
the original 100m and 1km parquet directories. No pipeline stages run.

Use target_* for harmonized, unrounded values, rounded_* for integer
controls and observed_* for z22 at the file's own resolution. Each
observed value is available exactly where it is non-null. The 1 km
file also reports sums of the selected 100 m observations separately.
excluded_input_cells counts supplied cells omitted by the control selection
in each square. Source coverage refers only to the selected cells.
In the six size classes a dash is a published zero, possibly changed
for confidentiality. Only an absent source row stays unknown.
"""

import argparse
import shutil
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import pandas as pd

from cleancensus.household_feasibility import (
    CELL, PARENT, RAW, ROOMS, TARGETS, add_rounded_targets, audit_household_targets, summarize_squares,
)
from cleancensus.plausibility import POP

CONTROL_AGES = (0, 10, 15, 18, 20, 30, 40, 50, 60, 70, 80)


def read_observations(root, level, ids):
    """Match the lower-left INSPIRE coordinates to z22 cell midpoints."""
    key, resolution = (CELL, 100) if level == "100m" else (PARENT, 1000)
    xy = ids.str.extract(rf"^CRS3035RES{resolution}mN(\d+)E(\d+)$")
    if xy.isna().any().any() or ids.empty:
        raise ValueError(f"Expected {level} grid IDs")
    midpoints = xy.astype("int64") + resolution // 2
    x, y = midpoints[1], midpoints[0]
    index = pd.MultiIndex.from_arrays([x, y])
    filters = [("x", ">=", int(x.min())), ("x", "<=", int(x.max())),
               ("y", ">=", int(y.min())), ("y", "<=", int(y.max()))]
    result = pd.DataFrame({key: ids.to_numpy()})
    for name in RAW:
        path = root / level / f"{name}.parquet"
        table = pd.read_parquet(path, columns=["x", "y", "value"], filters=filters)
        values = table.set_index(["x", "y"])["value"]
        if not values.index.is_unique:
            raise ValueError(f"duplicate coordinates in {path}")
        if name.startswith("household_size_group_"):
            # The official household size workbook defines a dash as zero as
            # released. z22 stores it as null on an existing coordinate row.
            values = values.astype("float64").fillna(0)
        result[name] = values.reindex(index).to_numpy()
    return result


def read_controls(path):
    frame = pd.read_parquet(path).reset_index()
    names = {name.replace("-", "_") + "_ZENSUS100m": label.replace("target_", "rounded_")
             for name, label in TARGETS.items() if name != POP}
    bands = [f"{lo}_{hi - 1}" for lo, hi in zip(CONTROL_AGES, CONTROL_AGES[1:])]
    bands.append(f"{CONTROL_AGES[-1]}_plus")
    ages = [f"{sex}_AGE_{band}_agg_ZENSUS100m" for sex in ("M", "F") for band in bands]
    values = frame[[*names, *ages]].to_numpy(dtype=float)
    if (not np.isfinite(values).all() or (values < 0).any()
            or (values != np.floor(values)).any()):
        raise ValueError("Expected nonnegative integer controls")
    out = frame[["ZENSUS100m", *names]].rename(columns={"ZENSUS100m": CELL, **names})
    out["rounded_population"] = frame[ages].sum(axis=1, skipna=False)
    return out


def run(cells_path, parents_path, controls_path, raw, output):
    sources = {path.resolve() for path in (cells_path, parents_path, controls_path)}
    destinations = {level: output / f"household_targets_{level}.parquet"
                    for level in ("100m", "1km")}
    for path in destinations.values():
        if path.resolve() in sources:
            raise ValueError(f"Report would overwrite an input: {path}")
    controls = read_controls(controls_path)
    cells = pd.read_parquet(cells_path, columns=[CELL, PARENT, *TARGETS, ROOMS[CELL]])
    available = cells.groupby(PARENT, observed=True).size()
    cells = cells.loc[cells[CELL].isin(controls[CELL])]
    observed = read_observations(raw, "100m", cells[CELL])
    audit = add_rounded_targets(audit_household_targets(cells, observed), controls)
    parents = pd.read_parquet(parents_path, columns=[PARENT, ROOMS[PARENT]])
    published = read_observations(raw, "1km", audit[PARENT].drop_duplicates())
    squares = summarize_squares(audit, parents, published)
    squares["excluded_input_cells"] = squares[PARENT].map(available).astype("int64") - squares.cells

    output.mkdir(parents=True, exist_ok=True)
    reports = {"100m": audit.rename(columns={CELL: "ZENSUS100m"}), "1km": squares}
    # Finish both writes first. Restore the first report if the second rename fails.
    with TemporaryDirectory(dir=output) as staging:
        temp = Path(staging)
        first, second = destinations["100m"], destinations["1km"]
        for level, frame in reports.items():
            frame.to_parquet(temp / destinations[level].name, index=False)
        backup = temp / "previous.parquet"
        if first.is_file():
            shutil.copyfile(first, backup)
        (temp / first.name).replace(first)
        try:
            (temp / second.name).replace(second)
        except OSError:
            if backup.exists():
                backup.replace(first)
            else:
                first.unlink()
            raise
    for level, frame in reports.items():
        print(level, len(frame), "rows,", frame.observed_population.count(), "populations,",
              frame.filter(regex=r"^observed_size_\d$").count().sum(), "sizes,",
              frame.households_over_dwellings.sum(), "household counts above positive room table totals")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for argument in ("cells", "parents", "controls", "z22", "output"):
        parser.add_argument(argument, type=Path)
    args = parser.parse_args()
    run(args.cells, args.parents, args.controls, args.z22, args.output)
