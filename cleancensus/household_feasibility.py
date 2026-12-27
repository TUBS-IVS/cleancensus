"""Audit household margins without modifying any population or household target.

Observed values come exclusively from the named z22 tables. A null means
unpublished, including when a harmonized value exists. The archived room
table total is a separate diagnostic. A zero may be filled, so the
comparison is unknown unless the dwelling total is positive.
Gaps are class sum minus households and minimum persons minus population.
With incomplete observations only a proven shortage is reported.
"""

import numpy as np
import pandas as pd

from cleancensus.plausibility import HH_ADJ, POP, SIZE_COLS
from cleancensus.vacancy import DWG_ADJ_1, DWG_ADJ_100

CELL = "GITTER_ID_100m"
PARENT = "GITTER_ID_1km"
SIZES = range(1, 7)
RAW = {
    "population_0": "observed_population",
    "households_0": "observed_households",
    "household_size_avg_0": "observed_mean_size",
    **{f"household_size_group_{i}": f"observed_size_{i}" for i in SIZES},
}
TARGETS = {
    POP: "target_population",
    HH_ADJ: "target_households",
    **dict(zip(SIZE_COLS, [f"target_size_{i}" for i in SIZES], strict=True)),
}
ROOMS = {CELL: DWG_ADJ_100.removesuffix("_adj"), PARENT: DWG_ADJ_1.removesuffix("_adj")}


def _check_keys(frame, key):
    if frame[key].isna().any() or frame[key].duplicated().any():
        raise ValueError(f"Missing or duplicate {key}")


def _class_totals(frame, prefix):
    # The last class is open. Six is its minimum, never a ceiling.
    # Counts may be unsigned in parquet, but gaps can be negative.
    for field in ("population", "households", *(f"size_{i}" for i in SIZES)):
        name = f"{prefix}_{field}"
        if pd.api.types.is_unsigned_integer_dtype(frame[name]):
            frame[name] = frame[name].astype("Int64")
    sizes = frame[[f"{prefix}_size_{i}" for i in SIZES]]
    if prefix == "target":
        sizes = sizes.astype("float64")
    frame[f"{prefix}_class_sum"] = sizes.sum(axis=1, min_count=1)
    frame[f"{prefix}_min_persons"] = sizes.mul(list(SIZES)).sum(axis=1, min_count=1)
    complete = sizes.notna().all(axis=1)
    for count, total, gap in [("class_sum", "households", "class_gap"),
                              ("min_persons", "population", "min_persons_gap")]:
        difference = frame[f"{prefix}_{count}"] - frame[f"{prefix}_{total}"]
        frame[f"{prefix}_{gap}"] = difference.where(complete | (difference > 0))
    if prefix == "observed":
        frame["observed_missing_sizes"] = sizes.isna().sum(axis=1)
        frame["observed_bound"] = _coverage(frame.observed_missing_sizes, len(SIZES))


def _coverage(missing, total):
    return np.select([missing == total, missing == 0], ["unknown", "complete"], "partial")


def _attach_observations(frame, observed, key):
    _check_keys(observed, key)
    raw = observed[[key, *RAW]].rename(columns=RAW)
    result = frame.merge(raw, on=key, how="left", validate="one_to_one")
    for col in RAW.values():
        dtype = "Float64" if col == "observed_mean_size" else "Int64"
        result[col] = result[col].astype(dtype)
        if (result[col] < 0).any() or np.isinf(result[col]).any():
            raise ValueError(f"Invalid {col}")
    _class_totals(result, "observed")
    dwellings = result.room_table_dwellings.astype("Float64")
    result["households_over_dwellings"] = result.observed_households.gt(dwellings.where(dwellings > 0))
    return result


def audit_household_targets(cells: pd.DataFrame, observed: pd.DataFrame) -> pd.DataFrame:
    """Join finished 100 m cells to sparse z22 values keyed by GITTER_ID_100m.

    Input observation columns use the z22 parquet stems in RAW. Decode
    size dashes to published zeros before aligning the rows. Missing source
    rows remain unknown. Use observed_* .notna() as the mask.
    """
    _check_keys(cells, CELL)
    if cells[PARENT].isna().any():
        raise ValueError(f"Missing {PARENT}")
    columns = {**TARGETS, ROOMS[CELL]: "room_table_dwellings"}
    out = cells[[CELL, PARENT, *columns]].rename(columns=columns)
    values = out[list(TARGETS.values())].to_numpy(dtype=float)
    if not np.isfinite(values).all() or (values < 0).any():
        raise ValueError("Expected finite nonnegative harmonized targets")
    _class_totals(out, "target")
    return _attach_observations(out, observed, CELL)


def add_rounded_targets(audit, controls):
    """Align the integer controls by key. Age and sex counts define the person total."""
    _check_keys(controls, CELL)
    result = audit.merge(controls, on=CELL, validate="one_to_one")
    if len(result) != len(controls) or len(result) != len(audit):
        raise ValueError("Control keys differ from audited cells")
    _class_totals(result, "rounded")
    return result


def summarize_squares(audit, parents, observed):
    """Sum selected cells and compare separately with independent 1 km publications.

    cell_observed_* sums include only published values. Count missing
    observations before grouping so a single gap survives aggregation.
    """
    _check_keys(parents, PARENT)
    precision = {col: "float64" for col in audit if col.startswith("target_")}
    groups = audit.astype(precision).groupby(PARENT, observed=True)
    totals = groups[audit.filter(regex="^(target|rounded)_").columns.tolist()].sum()
    totals["cells"] = groups.size()
    additive = ["observed_population", "observed_households", "observed_class_sum",
                "observed_min_persons", "observed_missing_sizes"]
    totals = totals.join(groups[additive].sum(min_count=1).add_prefix("cell_"))
    for field in ("population", "households", "mean_size"):
        totals[f"cell_missing_{field}"] = totals.cells - groups[f"observed_{field}"].count()
    totals["cell_observed_bound"] = _coverage(totals.cell_observed_missing_sizes, 6 * totals.cells)
    totals["room_table_dwellings"] = parents.set_index(PARENT)[ROOMS[PARENT]]
    return _attach_observations(totals.reset_index(), observed, PARENT)
