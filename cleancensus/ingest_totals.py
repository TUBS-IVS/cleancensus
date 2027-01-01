"""Totals stage: collapse population total columns and proportionally adjust
to parent levels.

Ported faithfully from the notebook ages.ipynb (docs/EARLIER_ATTEMPTS.md), cells [2] and [4].

Cell [2]: add_parent_ids_for_level — derive GITTER_ID_1km / GITTER_ID_10km from
    finer resolution IDs (1km->10km, 100m->1km and 10km).

Cell [4]: collapse_population_totals / proportional_adjust_to_parent —
    consensus-based deduplication of population total columns followed by a
    proportional scaling step so child sums match parent totals.

Inputs (work_dir):
    merged_{level}_gitter.parquet for level in {10km, 1km, 100m}

Outputs (work_dir):
    totals_{level}.parquet for level in {10km, 1km, 100m}
    Adds POP_TOTAL_{level} (consensus) and, for 1km/100m, a "scale" column.

No randomness is used in this stage.  Results are deterministic.
"""
from __future__ import annotations

import re
from typing import TYPE_CHECKING

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.compute as pc

from cleancensus import names
from cleancensus.atomic import replacing
from cleancensus.logsetup import get_logger

if TYPE_CHECKING:
    from pathlib import Path

log = get_logger("totals")

# ---------------------------------------------------------------------------
# Cell [2]: parent ID derivation
# ---------------------------------------------------------------------------

_ID_RE = re.compile(r"^CRS3035RES(\d+)mN(\d+)E(\+?\-?\d+)$")


def parent_gitter_id(gid: str, target_res: int) -> str | None:
    """Convert any CRS3035RESXmN..E.. ID to the parent grid at target_res (m).

    Floors N/E to the nearest target_res and replaces the RES prefix.

    Examples:
        CRS3035RES1000mN2689000E4337000, 10000
            -> CRS3035RES10000mN2680000E4330000
        CRS3035RES100mN2689400E4337600, 1000
            -> CRS3035RES1000mN2689000E4337000
    """
    if not isinstance(gid, str):
        return None
    m = _ID_RE.match(gid.strip())
    if not m:
        return None
    _, n_str, e_str = m.groups()
    n = int(n_str)
    e = int(e_str)
    n_parent = (n // target_res) * target_res
    e_parent = (e // target_res) * target_res
    return f"CRS3035RES{target_res}mN{n_parent}E{e_parent}"


# Canonical IDs (no surrounding whitespace, no sign, ASCII digits, N/E at most 18 digits
# so they fit int64) are parsed in bulk with pyarrow. For such a string the original
# regex (after .strip(), a no-op here) matches with the same groups, and int64 floor
# division equals Python's for non-negative values. Every other value (whitespace,
# signs, non-ASCII digits, long numbers, malformed IDs) goes through parent_gitter_id
# itself, element by element and in order, so results and errors are unchanged.
_CANONICAL_ID_RE = r"^CRS3035RES[0-9]+mN(?P<n>[0-9]{1,18})E(?P<e>[0-9]{1,18})$"


class _ParentIds:
    """``col.apply(lambda x: parent_gitter_id(x, t))``, computed in bulk.

    The ID strings are parsed once and can be formatted for several target
    resolutions. Anything unusual (a non-object column, a value that is not a str,
    an empty column, a non-int target, a string pyarrow rejects) falls back to the
    original ``Series.apply``.
    """

    def __init__(self, col: pd.Series):
        self.col = col
        self.bulk = None
        if not isinstance(col, pd.Series) or col.dtype != object or len(col) == 0:
            return
        values = col.to_numpy()
        if pd.api.types.infer_dtype(values, skipna=False) != "string":
            return
        try:
            parts = pc.extract_regex(pa.array(values, type=pa.string()), _CANONICAL_ID_RE)
        except (pa.ArrowException, UnicodeError, TypeError, ValueError):
            return
        ok = parts.is_valid()
        hits = parts.filter(ok)
        self.bulk = (
            values,
            ok.to_numpy(zero_copy_only=False),
            pc.cast(hits.field("n"), pa.int64()).to_numpy(),
            pc.cast(hits.field("e"), pa.int64()).to_numpy(),
        )

    def parent(self, target_res: int) -> pd.Series:
        if self.bulk is None or type(target_res) is not int or target_res <= 0:
            return self.col.apply(lambda x: parent_gitter_id(x, target_res))
        values, ok, n, e = self.bulk
        t = target_res
        joined = pc.binary_join_element_wise(
            f"CRS3035RES{t}mN",
            pc.cast(pa.array((n // t) * t), pa.string()),
            "E",
            pc.cast(pa.array((e // t) * t), pa.string()),
            "",
        )
        out = np.empty(len(values), dtype=object)
        out[ok] = joined.to_numpy(zero_copy_only=False)
        for i in np.flatnonzero(~ok):
            out[i] = parent_gitter_id(values[i], t)
        return pd.Series(out, index=self.col.index, name=self.col.name, dtype=object)


def add_parent_ids_for_level(df: pd.DataFrame, level: str) -> pd.DataFrame:
    """Add GITTER_ID parent columns if missing.

    level in {"100m", "1km"}:
        "1km"  -> adds GITTER_ID_10km from GITTER_ID_1km.
        "100m" -> adds GITTER_ID_1km and GITTER_ID_10km from GITTER_ID_100m.

    Returns df (mutated in place) for convenience.
    """
    assert level in {"100m", "1km"}, "level must be '100m' or '1km'"
    if level == "1km":
        id_col = "GITTER_ID_1km"
        if "GITTER_ID_10km" not in df.columns:
            df["GITTER_ID_10km"] = _ParentIds(df[id_col]).parent(10_000)
    else:  # "100m"
        id_col = "GITTER_ID_100m"
        ids = None
        if "GITTER_ID_1km" not in df.columns:
            ids = _ParentIds(df[id_col])
            df["GITTER_ID_1km"] = ids.parent(1_000)
        if "GITTER_ID_10km" not in df.columns:
            ids = ids if ids is not None else _ParentIds(df[id_col])
            df["GITTER_ID_10km"] = ids.parent(10_000)
    return df


# ---------------------------------------------------------------------------
# Cell [4]: population total collapse
# ---------------------------------------------------------------------------

# Exact fast path for the consensus loop. A row whose non-null values are all
# *bitwise* identical, finite and at most _FAST_ABS_MAX in magnitude always forms a
# single tolerance group in _row_consensus (for any tol >= 0): the running
# representative stays numerically equal to that value (the median of equal values
# is the value itself, only a zero may lose its sign, and doubling cannot overflow).
# Such a row has consensus = the numpy median of its values (np.median itself, so
# e.g. -0.0 rows give +0.0 exactly as before), support = count and no tie, so it is
# computed for all of those rows at once. Every other row (conflicts, inf, huge
# values, 0.0 mixed with -0.0, non-float64 columns, unusual tol) still goes through
# the unchanged per-row loop. Real data: every non-null row except 4 (10km) and
# 55 (1km) takes the fast path; at 100m all of them do.
_FAST_ABS_MAX = 2.0 ** 1000


def _fast_consensus(
    arr: np.ndarray,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Classify rows of a 2-D float64 array (rows x population columns).

    Returns ``(n_non_null, fast, consensus)``: per row the number of non-null values,
    whether the row qualifies for the fast path (see above), and the consensus value
    for qualifying rows (NaN elsewhere).
    """
    arr = np.ascontiguousarray(arr, dtype=np.float64)
    n_rows = arr.shape[0]
    nan = np.isnan(arr)
    n_non_null = arr.shape[1] - nan.sum(axis=1)
    consensus = np.full(n_rows, np.nan)
    if n_rows == 0:
        return n_non_null, np.zeros(0, dtype=bool), consensus
    rows = np.arange(n_rows)
    first = np.argmax(~nan, axis=1)
    bits = arr.view(np.int64)
    same_bits = np.all(nan | (bits == bits[rows, first][:, None]), axis=1)
    fast = (n_non_null > 0) & same_bits & (np.abs(arr[rows, first]) <= _FAST_ABS_MAX)
    for k in np.unique(n_non_null[fast]):
        sel = fast & (n_non_null == k)
        packed = arr[sel][~nan[sel]].reshape(-1, int(k))
        consensus[sel] = np.median(packed, axis=1)
    return n_non_null, fast, consensus


def collapse_population_totals(
    df: pd.DataFrame,
    level: str,
    tol: float = 1e-6,
    verbose: bool = True,
    sample_n: int = 20,
) -> tuple[pd.DataFrame, str]:
    """Collapse multiple population total columns into a single consensus column.

    Strategy (faithfully ported from cell [4]):
    - For each row, place non-null values into tolerance-aware groups.
    - Choose the group with the most members; break ties by proximity to the
      row median; if still tied, pick the first encountered.
    - Consensus = median of the winning group values.
    - Output column name: ``POP_TOTAL_{level}``.

    Returns: (df, pop_col_name)
    """
    pop_cols = [
        c
        for c in df.columns
        if re.match(r"^(Einwohner_Bevoelkerungszahl|Insgesamt_Bevoelkerung_)", c)
    ]
    if not pop_cols:
        raise ValueError(
            f"No population total columns found for level='{level}'. "
            "Expected columns matching ^(Einwohner_Bevoelkerungszahl|Insgesamt_Bevoelkerung_)"
        )

    for c in pop_cols:
        df[c] = pd.to_numeric(df[c], errors="coerce")

    id_col = f"GITTER_ID_{level}" if f"GITTER_ID_{level}" in df.columns else None
    values = df[pop_cols].copy()

    def _row_consensus(row_vals: pd.Series):
        non_null = row_vals.dropna()
        total_non_na = len(non_null)
        if total_non_na == 0:
            return np.nan, 0, 0, False, {}

        groups: list[dict] = []
        for col_name, val in non_null.items():
            placed = False
            for g in groups:
                if abs(val - g["rep"]) <= tol:
                    g["idxs"].append(col_name)
                    g["vals"].append(val)
                    g["rep"] = float(np.median(g["vals"]))
                    placed = True
                    break
            if not placed:
                groups.append({"idxs": [col_name], "vals": [val], "rep": float(val)})

        sizes = [len(g["idxs"]) for g in groups]
        max_size = max(sizes)
        winners = [g for g in groups if len(g["idxs"]) == max_size]
        tie = len(winners) > 1

        if tie:
            row_median = float(np.median(non_null.values))
            winners.sort(key=lambda g: abs(g["rep"] - row_median))
        winner = winners[0]
        consensus_value = float(np.median(winner["vals"]))

        support_map = {g["rep"]: g["idxs"] for g in groups}
        return consensus_value, len(winner["idxs"]), total_non_na, tie, support_map

    n = len(values)
    cons_vals = np.full(n, np.nan)
    cons_support = np.zeros(n, dtype=np.int64)
    cons_total_non_na = np.zeros(n, dtype=np.int64)
    cons_tie = np.zeros(n, dtype=bool)

    try:
        tol_ok = bool(tol >= 0)
    except (TypeError, ValueError):
        tol_ok = False
    all_float64 = all(
        isinstance(dt, np.dtype) and dt == np.float64 for dt in values.dtypes
    )
    if tol_ok and all_float64:
        n_non_null, fast, fast_vals = _fast_consensus(values.to_numpy())
        cons_vals[fast] = fast_vals[fast]
        cons_support[fast] = n_non_null[fast]
        cons_total_non_na[fast] = n_non_null[fast]
        # all-null rows: (nan, 0, 0, False), exactly what _row_consensus returns
        slow_rows = np.flatnonzero((n_non_null > 0) & ~fast)
    else:
        slow_rows = np.arange(n)

    for i in slow_rows:
        row = values.iloc[i]
        v, sup, tot, tie, _ = _row_consensus(row)
        cons_vals[i] = v
        cons_support[i] = sup
        cons_total_non_na[i] = tot
        cons_tie[i] = tie

    pop_col = f"POP_TOTAL_{level}"
    df[pop_col] = cons_vals

    if verbose:
        cs = pd.Series(cons_support, index=df.index)
        ctna = pd.Series(cons_total_non_na, index=df.index)
        ct = pd.Series(cons_tie, index=df.index)
        unanimity = (cs == ctna) & (ctna > 0)
        log.info(
            "%s: rows=%d unanimous=%d conflicts=%d ties=%d",
            level,
            len(df),
            int(unanimity.sum()),
            int((~unanimity & (ctna > 0)).sum()),
            int(ct.sum()),
        )

    return df, pop_col


# ---------------------------------------------------------------------------
# Cell [4]: proportional adjustment to parent level
# ---------------------------------------------------------------------------


def _ensure_parent_column(
    df: pd.DataFrame, level: str
) -> tuple[pd.DataFrame, str]:
    """Add/return the parent ID column for a child level."""
    if level == "100m":
        child_id, parent_id, tgt = "GITTER_ID_100m", "GITTER_ID_1km", 1_000
    elif level == "1km":
        child_id, parent_id, tgt = "GITTER_ID_1km", "GITTER_ID_10km", 10_000
    else:
        raise ValueError("Only 100m and 1km have parents for proportional adjustment.")
    if parent_id not in df.columns:
        df[parent_id] = _ParentIds(df[child_id]).parent(tgt)
    return df, parent_id


def _narrow_merge_ok(child_df: pd.DataFrame, parent_col: str) -> bool:
    """Whether merging only the key column reproduces the full merge exactly.

    Excluded: an existing "scale" column (the merge would add suffixes), non-unique or
    non-flat column labels, and frames whose column-index name, ``attrs`` or flags the
    merge would reset but a copy keeps.
    """
    cols = child_df.columns
    return (
        "scale" not in cols
        and type(cols) is pd.Index
        and cols.is_unique
        and cols.name is None
        and parent_col in cols
        and not child_df.attrs
        and child_df.flags.allows_duplicate_labels
    )


def proportional_adjust_to_parent(
    child_df: pd.DataFrame,
    parent_df: pd.DataFrame,
    child_level: str,
    parent_level: str,
    child_pop_col: str,
    parent_pop_col: str,
    _copy: bool = True,
) -> pd.DataFrame:
    """Scale child POP_TOTAL so that group sums match the parent POP_TOTAL.

    Factor per parent = parent_total / sum(child_total_in_group).
    Where group sum is 0, uses factor 1 (no change).

    Note: leaves a "scale" column on child_df (faithful port of cell [4]).

    ``_copy=False`` (used by run_totals, which drops ``child_df`` right after the call)
    returns the same frame without copying every column: it merges only the parent ID
    column and attaches "scale" to a shallow copy, so the result shares the unchanged
    column buffers with ``child_df``. Values, column order, dtypes and index are
    identical to the full merge; the caller's ``child_df`` is left in the same state.
    """
    child_df, parent_col = _ensure_parent_column(child_df, child_level)

    parent_id_col = f"GITTER_ID_{parent_level}"
    if parent_id_col not in parent_df.columns:
        raise ValueError(f"{parent_id_col} missing in parent_df.")

    p_tot = (
        parent_df[[parent_id_col, parent_pop_col]]
        .dropna(subset=[parent_id_col])
        .copy()
    )
    p_tot[parent_pop_col] = pd.to_numeric(p_tot[parent_pop_col], errors="coerce")
    p_tot = p_tot.groupby(parent_id_col)[parent_pop_col].sum(min_count=1)

    child_df[child_pop_col] = pd.to_numeric(child_df[child_pop_col], errors="coerce")
    c_sum = child_df.groupby(parent_col)[child_pop_col].sum(min_count=1)

    factors = (p_tot / c_sum).rename("scale")
    factors = factors.replace([pd.NA, pd.NaT], 1.0).fillna(1.0)

    keyed = None
    if not _copy and _narrow_merge_ok(child_df, parent_col):
        keyed = child_df[[parent_col]].merge(
            factors.to_frame(), left_on=parent_col, right_index=True, how="left"
        )
        # factors has a unique index, so this cannot fail; checked to be safe
        if len(keyed) != len(child_df) or not keyed.index.equals(child_df.index):
            keyed = None
    if keyed is None:
        child_df = child_df.merge(
            factors.to_frame(), left_on=parent_col, right_index=True, how="left"
        )
    else:
        child_df = child_df.copy(deep=False)
        child_df["scale"] = keyed["scale"]
    child_df["scale"] = child_df["scale"].replace([pd.NA, pd.NaT], 1.0).fillna(1.0)
    child_df[child_pop_col] = (
        child_df[child_pop_col].astype(float) * child_df["scale"].astype(float)
    )

    log.info(
        "proportional adjust %s -> %s: max_scale=%.3f mean_scale=%.3f",
        child_level,
        parent_level,
        float(factors.max()),
        float(factors.mean()),
    )
    return child_df


# ---------------------------------------------------------------------------
# Pipeline entry point
# ---------------------------------------------------------------------------


def run_totals(cfg) -> None:  # cfg: Config
    """Run the totals stage: collapse + adjust all three levels, write parquets."""
    work = cfg.work_dir
    work.mkdir(parents=True, exist_ok=True)

    # ------------------------------------------------------------------
    # 10km: collapse only (no parent)
    # ------------------------------------------------------------------
    inp10 = names.resolve(work, names.work("merge", "10km"))
    out10 = work / names.work("totals", "10km")
    log.info("loading %s", inp10)
    df10 = pd.read_parquet(inp10)
    df10, pop10 = collapse_population_totals(df10, "10km")
    with replacing(out10) as tmp:
        df10.to_parquet(tmp, index=False)
    log.info("wrote %s  (rows=%d, col=%s)", out10.name, len(df10), pop10)

    # ------------------------------------------------------------------
    # 1km: collapse + adjust to 10km
    # ------------------------------------------------------------------
    inp1 = names.resolve(work, names.work("merge", "1km"))
    out1 = work / names.work("totals", "1km")
    log.info("loading %s", inp1)
    df1 = pd.read_parquet(inp1)
    add_parent_ids_for_level(df1, "1km")  # ensure GITTER_ID_10km present
    df1, pop1 = collapse_population_totals(df1, "1km")
    # adjust to 10km (df1 is replaced by the result, so no full copy is needed)
    df1 = proportional_adjust_to_parent(
        df1, df10, "1km", "10km", pop1, pop10, _copy=False
    )
    with replacing(out1) as tmp:
        df1.to_parquet(tmp, index=False)
    log.info("wrote %s  (rows=%d, col=%s)", out1.name, len(df1), pop1)

    # ------------------------------------------------------------------
    # 100m: collapse + adjust to 1km
    # ------------------------------------------------------------------
    inp100 = names.resolve(work, names.work("merge", "100m"))
    out100 = work / names.work("totals", "100m")
    log.info("loading %s", inp100)
    df100 = pd.read_parquet(inp100)
    add_parent_ids_for_level(df100, "100m")  # ensure GITTER_ID_1km and _10km
    df100, pop100 = collapse_population_totals(df100, "100m")
    # adjust to 1km (use updated df1 from above)
    df100 = proportional_adjust_to_parent(
        df100, df1, "100m", "1km", pop100, pop1, _copy=False
    )
    with replacing(out100) as tmp:
        df100.to_parquet(tmp, index=False)
    log.info("wrote %s  (rows=%d, col=%s)", out100.name, len(df100), pop100)


def totals_complete(cfg) -> bool:
    work = cfg.work_dir
    return all(
        names.resolve(work, names.work("totals", lvl)).exists()
        for lvl in ("10km", "1km", "100m")
    )
