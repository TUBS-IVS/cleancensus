"""Ages stage: single-year age decomposition AGE_0..AGE_100.

Ported faithfully from the notebook ages.ipynb (docs/EARLIER_ATTEMPTS.md), cells [6] and [7].

Cell [6]: fit_single_years_10km — multiplicative trust-mixed bin fitting with
    IPF raking to produce per-cell single-year age distributions for the 10km
    grid, constrained to match national per-age totals and per-cell totals.

Cell [7]: downscale_single_years — hierarchical downscaling 10km->1km->100m
    using trust-mixed local bin scaling and hard IPF margins (child row totals
    HARD; parent per-age column totals HARD).

No random numbers are used anywhere in this stage.  Results are deterministic.

Inputs (work_dir):
    totals_{level}.parquet for level in {10km, 1km, 100m}
    (plus the national age vector: data/raw/national_age_vector.csv if present,
    otherwise the "Deutschland" column of the GENESIS 1000A-2027 CSV)

Outputs (work_dir):
    df10_with_single_years.parquet
    df1_with_single_years.parquet
    df100_with_single_years.parquet
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

from cleancensus import names
from cleancensus.atomic import replacing
from cleancensus.config import DenoiseConfig
from cleancensus.denoise_stage import apply_denoised
from cleancensus.logsetup import get_logger
from cleancensus.progress import progress_iter

log = get_logger("ages")

# ---------------------------------------------------------------------------
# Bin specifications (ported from cells [6] and [7])
# ---------------------------------------------------------------------------

# ---- 10km bin definitions (cell [6]) ----------------------------------------

POP_COL_10KM = "POP_TOTAL_10km"

INFR_BINS_10KM: Dict[str, Tuple[int, int]] = {
    "Unter3_Alter_INFR_10km-Gitter":       (0, 2),
    "a3bis5_Alter_INFR_10km-Gitter":       (3, 5),
    "a6bis9_Alter_INFR_10km-Gitter":       (6, 9),
    "a10bis15_Alter_INFR_10km-Gitter":     (10, 15),
    "a16bis18_Alter_INFR_10km-Gitter":     (16, 18),
    "a19bis24_Alter_INFR_10km-Gitter":     (19, 24),
    "a25bis39_Alter_INFR_10km-Gitter":     (25, 39),
    "a40bis59_Alter_INFR_10km-Gitter":     (40, 59),
    "a60bis66_Alter_INFR_10km-Gitter":     (60, 66),
    "a67bis74_Alter_INFR_10km-Gitter":     (67, 74),
    "a75undaelter_Alter_INFR_10km-Gitter": (75, 100),
}

TENYEAR_BINS_10KM: Dict[str, Tuple[int, int]] = {
    "Unter10_Alter_in_10er-Jahresgruppen_10km-Gitter":    (0, 9),
    "a10bis19_Alter_in_10er-Jahresgruppen_10km-Gitter":   (10, 19),
    "a20bis29_Alter_in_10er-Jahresgruppen_10km-Gitter":   (20, 29),
    "a30bis39_Alter_in_10er-Jahresgruppen_10km-Gitter":   (30, 39),
    "a40bis49_Alter_in_10er-Jahresgruppen_10km-Gitter":   (40, 49),
    "a50bis59_Alter_in_10er-Jahresgruppen_10km-Gitter":   (50, 59),
    "a60bis69_Alter_in_10er-Jahresgruppen_10km-Gitter":   (60, 69),
    "a70bis79_Alter_in_10er-Jahresgruppen_10km-Gitter":   (70, 79),
    "a80undaelter_Alter_in_10er-Jahresgruppen_10km-Gitter": (80, 100),
}

FIVECLASS_BINS_10KM: Dict[str, Tuple[int, int]] = {
    "Unter18_Alter_in_5_Altersklassen_10km-Gitter":    (0, 17),
    "a18bis29_Alter_in_5_Altersklassen_10km-Gitter":   (18, 29),
    "a30bis49_Alter_in_5_Altersklassen_10km-Gitter":   (30, 49),
    "a50bis64_Alter_in_5_Altersklassen_10km-Gitter":   (50, 64),
    "a65undaelter_Alter_in_5_Altersklassen_10km-Gitter": (65, 100),
}

# ---- Hierarchical bin specs (cell [7]) --------------------------------------


@dataclass(frozen=True)
class BinSpec:
    """Maps column name -> inclusive age range [lo, hi]."""
    cols_to_ranges: Dict[str, Tuple[int, int]]


def make_infr_bins(level: str, top_age: int = 100) -> BinSpec:
    suf = {"10km": "10km-Gitter", "1km": "1km-Gitter", "100m": "100m-Gitter"}[level]
    return BinSpec({
        f"Unter3_Alter_INFR_{suf}":       (0, 2),
        f"a3bis5_Alter_INFR_{suf}":       (3, 5),
        f"a6bis9_Alter_INFR_{suf}":       (6, 9),
        f"a10bis15_Alter_INFR_{suf}":     (10, 15),
        f"a16bis18_Alter_INFR_{suf}":     (16, 18),
        f"a19bis24_Alter_INFR_{suf}":     (19, 24),
        f"a25bis39_Alter_INFR_{suf}":     (25, 39),
        f"a40bis59_Alter_INFR_{suf}":     (40, 59),
        f"a60bis66_Alter_INFR_{suf}":     (60, 66),
        f"a67bis74_Alter_INFR_{suf}":     (67, 74),
        f"a75undaelter_Alter_INFR_{suf}": (75, top_age),
    })


def make_tenyear_bins(level: str, top_age: int = 100) -> BinSpec:
    suf = {"10km": "_10km-Gitter", "1km": "_1km-Gitter", "100m": "_100m-Gitter"}[level]
    return BinSpec({
        f"Unter10_Alter_in_10er-Jahresgruppen{suf}":    (0, 9),
        f"a10bis19_Alter_in_10er-Jahresgruppen{suf}":   (10, 19),
        f"a20bis29_Alter_in_10er-Jahresgruppen{suf}":   (20, 29),
        f"a30bis39_Alter_in_10er-Jahresgruppen{suf}":   (30, 39),
        f"a40bis49_Alter_in_10er-Jahresgruppen{suf}":   (40, 49),
        f"a50bis59_Alter_in_10er-Jahresgruppen{suf}":   (50, 59),
        f"a60bis69_Alter_in_10er-Jahresgruppen{suf}":   (60, 69),
        f"a70bis79_Alter_in_10er-Jahresgruppen{suf}":   (70, 79),
        f"a80undaelter_Alter_in_10er-Jahresgruppen{suf}": (80, top_age),
    })


def make_fiveclass_bins(level: str, top_age: int = 100) -> BinSpec:
    suf = {"10km": "_10km-Gitter", "1km": "_1km-Gitter", "100m": "_100m-Gitter"}[level]
    return BinSpec({
        f"Unter18_Alter_in_5_Altersklassen{suf}":    (0, 17),
        f"a18bis29_Alter_in_5_Altersklassen{suf}":   (18, 29),
        f"a30bis49_Alter_in_5_Altersklassen{suf}":   (30, 49),
        f"a50bis64_Alter_in_5_Altersklassen{suf}":   (50, 64),
        f"a65undaelter_Alter_in_5_Altersklassen{suf}": (65, top_age),
    })


def fine_age_mismatch(columns, level: str, wanted: bool) -> Optional[Tuple[str, bool]]:
    """Why a 10 km or 1 km table does not belong to the age fit with (``wanted``) or without the
    fine age groups, and whether it belongs to the other one. None if it does belong to it.

    The columns are in these tables if and only if the ages are fitted with them. A table with
    only some of them belongs to neither fit.
    """
    fine = make_infr_bins(level).cols_to_ranges
    found = len(fine.keys() & set(columns))
    if found == (len(fine) if wanted else 0):
        return None
    return f"holds {found} of the {len(fine)} columns of the fine age groups", found in (0, len(fine))


# ---------------------------------------------------------------------------
# Utilities shared by both cells [6] and [7]
# ---------------------------------------------------------------------------


def age_cols(top_age: int = 100) -> List[str]:
    return [f"AGE_{a}" for a in range(0, top_age + 1)]


def _age_idx(lo: int, hi: int, top_age: int) -> np.ndarray:
    return np.arange(lo, min(hi, top_age) + 1, dtype=np.intp)


def _collect_existing_bins(
    df: pd.DataFrame, spec: BinSpec, top_age: int
) -> List[Tuple[str, np.ndarray]]:
    return [
        (col, _age_idx(lo, hi, top_age))
        for col, (lo, hi) in spec.cols_to_ranges.items()
        if col in df.columns
    ]


def _collect_bins_raw(
    df: pd.DataFrame, bin_map: Dict[str, Tuple[int, int]], top_age: int
) -> List[Tuple[str, np.ndarray]]:
    return [
        (col, _age_idx(lo, hi, top_age))
        for col, (lo, hi) in bin_map.items()
        if col in df.columns
    ]


def _final_rake_to_margins(
    X: np.ndarray,
    row_targets: np.ndarray,
    col_targets: np.ndarray,
    *,
    tol: float = 1e-10,
    max_iter: int = 10,
) -> None:
    """In-place IPF to meet row and column hard margins (cells [6] and [7])."""
    for _ in range(max_iter):
        col_sums = X.sum(axis=0)
        with np.errstate(divide="ignore", invalid="ignore"):
            cscale = np.divide(col_targets, np.maximum(col_sums, tol))
        X *= cscale

        row_sums = X.sum(axis=1, keepdims=True)
        with np.errstate(divide="ignore", invalid="ignore"):
            rscale = np.divide(row_targets[:, None], np.maximum(row_sums, tol))
        X *= rscale

        if np.allclose(X.sum(axis=0), col_targets, rtol=1e-9, atol=tol) and \
                np.allclose(X.sum(axis=1), row_targets, rtol=1e-9, atol=tol):
            break


# ---------------------------------------------------------------------------
# National age vector loader
# ---------------------------------------------------------------------------


def load_national_single_years(
    csv_path,
    label_col: str = "Alter",
    value_col: str = "Zahl",
    top_age: int = 100,
) -> pd.Series:
    """Parse national single-year age CSV (ported from cell [6]).

    Expected format: ';'-delimited, label column like "0 Jahre", "1 Jahre", …
    Returns a Series indexed 0..top_age (100 = 100+ bucket).
    """
    df = pd.read_csv(csv_path, sep=";")
    tmp = df[[label_col, value_col]].copy()
    tmp.columns = ["label", "value"]
    tmp = tmp.dropna(subset=["label", "value"])

    ages = (
        tmp["label"]
        .astype(str)
        .str.extract(r"^\s*(\d+)\s+jahr(?:e)?\s*$", flags=re.IGNORECASE)[0]
        .astype(float)
    )
    tmp["age"] = ages.clip(lower=0, upper=top_age).astype("Int64")
    tmp = tmp.dropna(subset=["age"])
    tmp["age"] = tmp["age"].astype(int)
    tmp["value"] = pd.to_numeric(tmp["value"], errors="coerce").fillna(0).astype(float)

    nat = tmp.groupby("age")["value"].sum().reindex(range(0, top_age + 1), fill_value=0.0)
    if nat.sum() <= 0:
        raise ValueError("National total is zero — check CSV.")
    return nat


# ---------------------------------------------------------------------------
# Cell [6]: 10km single-year fitting
# ---------------------------------------------------------------------------


def _apply_bin_scalings_mixed(
    df: pd.DataFrame,
    X: np.ndarray,
    bins: List[Tuple[str, np.ndarray]],
    totals: np.ndarray,
    nat_share: np.ndarray,
    bin_nat_cache: dict,
    *,
    alpha: float,
    trust_local: float,
    eps: float,
) -> None:
    """Trust-mixed multiplicative bin scaling for the 10km level (cell [6])."""
    if not bins:
        return
    for col, idx in bins:
        y = pd.to_numeric(df[col], errors="coerce").fillna(0.0).to_numpy(float)

        key = tuple(idx)
        if key in bin_nat_cache:
            bin_share, within = bin_nat_cache[key]
        else:
            w = nat_share[idx].sum()
            bin_share = w
            within = np.full(idx.size, 1.0 / max(idx.size, 1))

        nat_expected = bin_share * totals
        target = trust_local * y + (1.0 - trust_local) * nat_expected

        s = X[:, idx].sum(axis=1)
        f = np.ones_like(s)
        good = (s > eps) & np.isfinite(s)
        f[good] = (np.maximum(target[good], 0.0) / s[good]) ** alpha
        np.clip(f, 1e-6, 1e6, out=f)

        seed = (s <= eps) & (target > 0)
        if seed.any():
            X[np.ix_(seed, idx)] = target[seed, None] * within[None, :]

        X[:, idx] *= f[:, None]


def fit_single_years_10km(
    df10: pd.DataFrame,
    national_by_age: pd.Series,
    *,
    top_age: int = 100,
    alpha_5c: float = 0.9,
    alpha_10y: float = 0.85,
    alpha_infr: float = 0.8,
    trust_5c: float = 0.99,
    trust_10y: float = 0.99,
    trust_infr: float = 0.99,
    inner_passes: int = 30,
    outer_iters: int = 10,
    tol_rel: float = 1e-6,
    verbose: bool = True,
) -> Tuple[pd.DataFrame, np.ndarray]:
    """Fit single-year ages for 10km cells (cell [6]).

    Returns:
        ages_per_cell: DataFrame (n_cells x top_age+1), columns 0..top_age
        adjusted_totals: np.ndarray (n_cells,) — cell totals rescaled to national
    """
    df = df10.copy()

    nat = national_by_age.copy()
    if not (
        isinstance(nat.index, pd.RangeIndex)
        and nat.index.equals(pd.RangeIndex(0, top_age + 1))
    ):
        raise AssertionError("national_by_age must have index 0..top_age.")
    nat = nat.astype(float).values
    A = top_age + 1

    nat_sum = float(nat.sum())
    if not np.isfinite(nat_sum) or nat_sum <= 0:
        raise ValueError("National vector invalid (sum<=0).")
    nat_share = nat / nat_sum

    totals_raw = pd.to_numeric(df[POP_COL_10KM], errors="coerce").fillna(0.0).to_numpy(float)
    total_cells = float(totals_raw.sum())
    if total_cells <= 0:
        raise ValueError("Sum of cell totals <= 0 after NaNs->0.")
    scale_all = nat_sum / total_cells
    totals = totals_raw * scale_all

    five_bins = _collect_bins_raw(df, FIVECLASS_BINS_10KM, top_age)
    ten_bins  = _collect_bins_raw(df, TENYEAR_BINS_10KM,  top_age)
    infr_bins = _collect_bins_raw(df, INFR_BINS_10KM,     top_age)

    X = np.outer(totals, nat_share)

    def _bin_nat_shares(idx):
        w = nat[idx].sum()
        bin_share = w / nat_sum if w > 0 else 0.0
        within = nat[idx] / w if w > 0 else np.full(idx.size, 1.0 / max(idx.size, 1))
        return bin_share, within

    bin_nat = {
        tuple(idx): _bin_nat_shares(idx)
        for _, idx in (five_bins + ten_bins + infr_bins)
    }

    for it in range(outer_iters):
        for _ in range(inner_passes):
            _apply_bin_scalings_mixed(
                df, X, five_bins, totals, nat_share, bin_nat,
                alpha=alpha_5c, trust_local=trust_5c, eps=tol_rel,
            )
            _apply_bin_scalings_mixed(
                df, X, ten_bins, totals, nat_share, bin_nat,
                alpha=alpha_10y, trust_local=trust_10y, eps=tol_rel,
            )
            _apply_bin_scalings_mixed(
                df, X, infr_bins, totals, nat_share, bin_nat,
                alpha=alpha_infr, trust_local=trust_infr, eps=tol_rel,
            )
            row_sums = X.sum(axis=1, keepdims=True)
            np.divide(totals[:, None], np.maximum(row_sums, tol_rel), out=row_sums)
            X *= row_sums

        _final_rake_to_margins(X, totals, nat)

        if verbose:
            S = X.sum(axis=0)
            err = np.mean(np.abs(S - nat) / np.maximum(nat, 1.0))
            log.info("iter %d/%d national rel.err ~ %.3e", it + 1, outer_iters, err)

    age_index = list(range(0, top_age + 1))
    out = pd.DataFrame(X, index=df.index, columns=age_index)
    return out, totals


# ---------------------------------------------------------------------------
# Cell [7]: child total adjustment
# ---------------------------------------------------------------------------


def make_child_totals_adj(
    parent_df: pd.DataFrame,
    child_df: pd.DataFrame,
    *,
    parent_id_col: str,
    child_parent_id_col: str,
    parent_adj_col: str,
    child_pop_col: str,
    out_col: str | None = None,
) -> pd.DataFrame:
    """Proportionally adjust child totals so group sums match parent_adj (cell [7])."""
    out_col = out_col or f"{child_pop_col}_adj"

    pids_parent = parent_df[parent_id_col].astype(str)
    pids_child = child_df[child_parent_id_col].astype(str)

    pmap = (
        parent_df.assign(_pid=pids_parent)
        .set_index("_pid")[parent_adj_col]
        .astype(float)
    )

    child_tot = pd.to_numeric(child_df[child_pop_col], errors="coerce").fillna(0.0)

    gsum = pd.Series(child_tot.values, index=pids_child).groupby(level=0).sum().astype(float)

    tgt = pmap.reindex(gsum.index).fillna(0.0)

    scale = pd.Series(0.0, index=gsum.index)
    nonzero = gsum > 0
    scale.loc[nonzero] = tgt.loc[nonzero] / gsum.loc[nonzero]

    s = pids_child.map(scale).fillna(0.0)
    adj = child_tot * s

    deg_groups = tgt.index[(~nonzero) & (tgt > 0)]
    if len(deg_groups) > 0:
        deg_counts = pids_child.value_counts().reindex(deg_groups).fillna(0).astype(int)
        per_cap_group = (tgt.loc[deg_groups] / deg_counts.replace(0, np.nan)).fillna(0.0)
        per_cap_row = pids_child.map(per_cap_group).fillna(0.0)
        use_deg = pids_child.isin(deg_groups)
        adj.loc[use_deg] = per_cap_row.loc[use_deg].values

    child_df[out_col] = adj.values
    return child_df


# ---------------------------------------------------------------------------
# Cell [7]: trust-mixed child bin scaling (downscale)
# ---------------------------------------------------------------------------
#
# The per-parent arithmetic is the notebook's cell [7] algorithm, unchanged. It is
# organised so that (a) loop-invariant work (trust weights, bin targets, seeding shares)
# is computed once per parent instead of once per bin pass, (b) per-parent work touches
# only numpy arrays (no per-parent pandas indexing), and (c) parents, which are fully
# independent, can run in parallel worker processes. Results are bitwise identical to
# the original per-label loop; see tests/test_ages_parallel_equivalence.py, which
# compares against a frozen verbatim copy of the original (tests/reference/).

_W_MIN = 0.4                 # baseline local trust (cell [7])
_BIN_EPS = 1e-9              # eps of the original _apply_child_bin_scalings_mixed
_FINAL_RAKE_MAX_ITER = 150   # closing rake after the outer iterations
_PARENT_OVERHEAD_ROWS = 16   # chunk balancing: fixed per-parent cost, in "rows"


def _default_workers() -> int:
    """Worker processes for the downscale: usable CPUs minus 2 (min 1).

    Usable CPUs honour affinity and a cgroup CPU quota; ``CLEANCENSUS_MAX_WORKERS``
    overrides the default (a per-pool limit). Same rule as the topic downscale helpers:
    :func:`cleancensus.parallel.default_workers`.
    """
    from cleancensus.parallel import default_workers

    return default_workers()


def _mp_context():
    """forkserver where available (safe even if the caller has threads), else spawn."""
    import multiprocessing as mp

    return mp.get_context("forkserver" if "forkserver" in mp.get_all_start_methods() else "spawn")


def _trust_weights(totals: np.ndarray, trust_threshold: float) -> np.ndarray:
    """Per-row local trust w in [w_min, 1] (cell [7])."""
    w_base = np.minimum(1.0, totals / max(trust_threshold, _BIN_EPS))
    return _W_MIN + (1.0 - _W_MIN) * w_base


def _prepare_bin_targets(groups, totals, local, parent_share, w):
    """Loop-invariant inputs of the bin scaling for one parent.

    Uses exactly the expressions the original evaluated on every pass, so the values are
    identical. Returns one ``(alpha, [(idx, target, within), ...])`` per non-empty bin group.
    """
    prepared = []
    for alpha, bins in groups:
        items = []
        for idx, j in bins:
            p_share = float(parent_share[idx].sum())
            local_bin = local[:, j]
            nat_expected = p_share * totals
            target = w * local_bin + (1.0 - w) * nat_expected
            pbin = parent_share[idx]
            pw = pbin.sum()
            within = (pbin / pw) if pw > 0 else np.full(idx.size, 1.0 / max(idx.size, 1))
            items.append((idx, target, within))
        prepared.append((alpha, items))
    return prepared


def _downscale_parent(pid, totals, local, p, groups, cfg, level) -> np.ndarray:
    """Downscale one parent's per-age vector onto its children (cell [7]).

    totals : (n,) child row totals (HARD)
    local  : (n, B) local bin counts, columns referenced by ``groups``
    p      : (A,) parent per-age totals (HARD column margins)
    """
    n = totals.size
    Psum = float(p.sum())
    if Psum <= 0:
        return np.zeros((n, p.size))

    parent_share = p / Psum
    X = np.outer(totals, parent_share)
    w = _trust_weights(totals, cfg.trust_threshold)
    prepared = _prepare_bin_targets(groups, totals, local, parent_share, w)

    for _ in range(cfg.outer_iters):
        for _inner in range(cfg.inner_passes):
            for alpha, items in prepared:
                for idx, target, within in items:
                    s = X[:, idx].sum(axis=1)
                    f = np.ones_like(s)
                    good = (s > _BIN_EPS) & np.isfinite(s)
                    f[good] = (np.maximum(target[good], 0.0) / s[good]) ** alpha
                    np.clip(f, 1e-6, 1e6, out=f)

                    need_seed = (s <= _BIN_EPS) & (target > 0)
                    if need_seed.any():
                        X[np.ix_(need_seed, idx)] = target[need_seed, None] * within[None, :]

                    X[:, idx] *= f[:, None]
            rs = X.sum(axis=1, keepdims=True)
            np.divide(totals[:, None], np.maximum(rs, 1e-12), out=rs)
            X *= rs

        _final_rake_to_margins(
            X, row_targets=totals, col_targets=p,
            tol=cfg.rake_tol, max_iter=cfg.rake_max_iter,
        )

    _final_rake_to_margins(X, row_targets=totals, col_targets=p,
                           tol=cfg.rake_tol, max_iter=_FINAL_RAKE_MAX_ITER)

    # validation: rows within 0.02%
    calc_totals = X.sum(axis=1)
    rel_err = np.abs(calc_totals - totals) / np.maximum(totals, 1.0)
    max_rel = float(rel_err.max(initial=0.0))
    if max_rel > cfg.tol_rel_row:
        raise AssertionError(
            f"[{level}] Row totals dev > 0.02% for parent {pid}. "
            f"Max rel.err={max_rel:.3e}."
        )

    # validation: columns equal parent per-age (tight tol)
    child_totals_per_age = X.sum(axis=0)
    if not np.allclose(child_totals_per_age, p, rtol=0.0, atol=1e-5):
        if not np.allclose(child_totals_per_age, p, rtol=0.0, atol=1):
            raise AssertionError(
                f"[{level}] Col totals != parent per-age for parent {pid}."
            )
    return X


def _downscale_chunk(level, pids, starts, totals, local, P, has_p, groups, cfg) -> np.ndarray:
    """Process a contiguous run of parents; rows of parent k are ``starts[k]:starts[k+1]``.

    Module-level so worker processes can import it. Parents without a parent row
    (``has_p`` False) get zeros, as in the original.
    """
    X_out = np.empty((totals.size, P.shape[1]))
    for k, pid in enumerate(pids):
        a, b = int(starts[k]), int(starts[k + 1])
        if not has_p[k]:
            X_out[a:b] = 0.0
            continue
        X_out[a:b] = _downscale_parent(pid, totals[a:b], local[a:b], P[k], groups, cfg, level)
    return X_out


def _partition_contiguous(weights: np.ndarray, n_chunks: int) -> list[tuple[int, int]]:
    """Split ``range(len(weights))`` into <= n_chunks contiguous, non-empty, cost-balanced
    ranges. Never splits an item (an item = one parent group)."""
    n = len(weights)
    if n == 0:
        return []
    n_chunks = max(1, min(int(n_chunks), n))
    cum = np.cumsum(weights, dtype=np.float64)
    targets = cum[-1] * np.arange(1, n_chunks) / n_chunks
    cuts = np.searchsorted(cum, targets, side="left") + 1
    cuts = np.unique(np.clip(cuts, 1, n - 1)) if n > 1 else np.empty(0, dtype=np.int64)
    bounds = [0, *cuts.tolist(), n]
    return list(zip(bounds[:-1], bounds[1:]))


def _group_starts(sizes: np.ndarray) -> np.ndarray:
    """Row offsets of consecutive groups: [0, s0, s0+s1, ...]."""
    return np.concatenate(([0], np.cumsum(sizes))).astype(np.int64)


def _local_bin_matrix(child_df: pd.DataFrame, cols: List[str]) -> np.ndarray:
    """(n, B) float64 local bin counts, converted exactly as the original did per parent."""
    if not cols:
        return np.empty((len(child_df), 0))
    return np.column_stack([
        pd.to_numeric(child_df[c], errors="coerce").fillna(0.0).to_numpy(float) for c in cols
    ])


def _scatter(OUT: np.ndarray, pos: np.ndarray, X: np.ndarray) -> None:
    OUT[pos] = X


def _run_chunks(payloads, workers: int, label: str):
    """Yield ``(i, X_i)`` for every payload, strictly in payload order.

    In-process when there is a single worker or chunk; otherwise a process pool. Results
    are consumed in submission order, so if several parents fail validation, the error
    raised is the one of the earliest parent, exactly as in a sequential loop.
    """
    if workers <= 1 or len(payloads) <= 1:
        for i in progress_iter(range(len(payloads)), label, total=len(payloads)):
            yield i, _downscale_chunk(*payloads[i])
        return

    from concurrent.futures import ProcessPoolExecutor

    ex = ProcessPoolExecutor(max_workers=min(workers, len(payloads)), mp_context=_mp_context())
    try:
        futures = [ex.submit(_downscale_chunk, *pl) for pl in payloads]
        for i in progress_iter(range(len(futures)), label, total=len(futures)):
            yield i, futures[i].result()
    except BaseException:
        ex.shutdown(wait=False, cancel_futures=True)
        raise
    ex.shutdown(wait=True)


# ---------------------------------------------------------------------------
# Cell [7]: core downscaler config & function
# ---------------------------------------------------------------------------


@dataclass
class DownscaleConfig:
    top_age: int = 100
    alpha_infr: float = 0.80
    alpha_10y: float = 0.85
    alpha_5c: float = 0.90
    trust_threshold: float = 200.0
    inner_passes: int = 20
    outer_iters: int = 5
    tol_rel_row: float = 2e-4
    rake_tol: float = 1e-10
    rake_max_iter: int = 50


def downscale_single_years(
    parent_df: pd.DataFrame,
    child_df: pd.DataFrame,
    *,
    parent_id_col: str,
    child_parent_id_col: str,
    child_pop_col: str,
    parent_age_cols: Optional[List[str]] = None,
    child_level_for_bins: str,
    cfg: DownscaleConfig = DownscaleConfig(),
    max_workers: Optional[int] = None,
    n_chunks: Optional[int] = None,
) -> pd.DataFrame:
    """Downscale single-year ages from parent to child level (cell [7]).

    For each parent group:
        - initialise X = child_totals x parent_per-age_shares
        - trust-mixed bin scaling (INFR, 10y, 5c) inner passes
        - rake to (rows=child totals HARD, cols=parent per-age totals HARD)

    Parent groups are independent; they are processed in contiguous, cost-balanced
    chunks, in parallel worker processes when ``max_workers`` (default: usable cores
    minus 2, env ``CLEANCENSUS_MAX_WORKERS``) is > 1. ``n_chunks`` overrides the number
    of chunks (default 4 per worker). The result does not depend on either setting.

    Returns DataFrame aligned to child_df.index with AGE_0..AGE_{top_age}.
    """
    top_age = cfg.top_age
    Acols = parent_age_cols or age_cols(top_age)
    A = len(Acols)
    assert A == (top_age + 1), "parent_age_cols must cover 0..top_age"

    infr_bins  = _collect_existing_bins(child_df, make_infr_bins(child_level_for_bins, top_age), top_age)
    teny_bins  = _collect_existing_bins(child_df, make_tenyear_bins(child_level_for_bins, top_age), top_age)
    fivec_bins = _collect_existing_bins(child_df, make_fiveclass_bins(child_level_for_bins, top_age), top_age)

    for c in [parent_id_col]:
        if c not in parent_df.columns:
            raise KeyError(f"Missing column in parent_df: {c}")
    for c in [child_parent_id_col, child_pop_col]:
        if c not in child_df.columns:
            raise KeyError(f"Missing column in child_df: {c}")
    for c in Acols:
        if c not in parent_df.columns:
            raise KeyError(f"Missing parent per-age column: {c}")
    if not child_df.index.is_unique:
        raise ValueError("downscale_single_years: child_df.index must be unique")

    # observed=True: categorical ids with unused categories must not create empty
    # groups (for plain ids it changes nothing).
    parent_age_map: Dict[object, np.ndarray] = {}
    for pid, psub in parent_df[[parent_id_col] + Acols].groupby(parent_id_col, observed=True):
        parent_age_map[pid] = psub[Acols].astype(float).to_numpy().sum(axis=0)

    # Parent groups in the original iteration order (first appearance, NaN ids dropped,
    # as groupby(sort=False).groups) with their row positions.
    group_pos = child_df.groupby(child_parent_id_col, sort=False, observed=True).indices
    order = [k for k in pd.unique(child_df[child_parent_id_col]) if k in group_pos]
    if len(order) != len(group_pos):
        raise RuntimeError("downscale_single_years: could not order parent groups")
    pos_list = [group_pos[k] for k in order]
    sizes = np.fromiter((len(p) for p in pos_list), dtype=np.int64, count=len(pos_list))

    tot_full = pd.to_numeric(child_df[child_pop_col], errors="coerce").fillna(0.0).to_numpy(float)
    bin_cols: List[str] = []
    groups = []
    for alpha, bins in ((cfg.alpha_infr, infr_bins), (cfg.alpha_10y, teny_bins),
                        (cfg.alpha_5c, fivec_bins)):
        if not bins:
            continue
        refs = []
        for col, idx in bins:
            refs.append((idx, len(bin_cols)))
            bin_cols.append(col)
        groups.append((alpha, refs))
    local_full = _local_bin_matrix(child_df, bin_cols)

    OUT = np.full((len(child_df), A), np.nan)

    workers = _default_workers() if max_workers is None else max(1, int(max_workers))
    if n_chunks is None:
        n_chunks = 1 if workers == 1 else 4 * workers
    bounds = _partition_contiguous(sizes + _PARENT_OVERHEAD_ROWS, n_chunks)

    payloads, positions = [], []
    for k0, k1 in bounds:
        pids = order[k0:k1]
        pos = np.concatenate(pos_list[k0:k1])
        P = np.zeros((k1 - k0, A))
        has_p = np.zeros(k1 - k0, dtype=bool)
        for i, pid in enumerate(pids):
            p = parent_age_map.get(pid)
            if p is not None:
                P[i] = p
                has_p[i] = True
        payloads.append((child_level_for_bins, pids, _group_starts(sizes[k0:k1]),
                         tot_full[pos], local_full[pos], P, has_p, groups, cfg))
        positions.append(pos)

    log.info(
        "downscale-%s: %d parents, %d rows, %d chunk(s), %d worker(s)",
        child_level_for_bins, len(order), int(sizes.sum()), len(payloads),
        min(workers, max(len(payloads), 1)),
    )
    for i, X in _run_chunks(payloads, workers, f"ages/downscale-{child_level_for_bins}"):
        _scatter(OUT, positions[i], X)

    return pd.DataFrame(OUT, index=child_df.index, columns=Acols)


# ---------------------------------------------------------------------------
# Pipeline entry point
# ---------------------------------------------------------------------------


def _load_nat(cfg) -> pd.Series:
    """Locate and load the national age vector CSV."""
    # The notebook used:  raw/national_age_vector.csv relative to the raw CSVs dir.
    # We look in the raw folder next to work_dir and also in a cfg attribute if provided.
    candidates = []
    if hasattr(cfg, "national_age_csv"):
        candidates.append(cfg.national_age_csv)
    candidates.append(cfg.work_dir.parent / "raw" / "national_age_vector.csv")
    for p in candidates:
        from pathlib import Path
        pp = Path(p)
        if pp.exists():
            log.info("loading national age vector from %s", pp)
            return load_national_single_years(pp)

    # Fallback: derive the vector from the GENESIS 1000A-2027 table that the
    # gender stage already requires. Its "Deutschland" column IS the national
    # single-year distribution, so no separate national_age_vector.csv is needed.
    # read_national_age_vector() finds that column by its header and refuses a
    # missing or duplicate column and any age without one valid count.
    from cleancensus.gender_stage import _resolve_1000a_csv
    from cleancensus.national_age import read_national_age_vector

    csv_1000a = _resolve_1000a_csv(cfg)
    log.warning(
        "national_age_vector.csv not found (searched: %s) — falling back to the "
        "'Deutschland' column of %s. Ctrl-C and rerun with '--from ages' if "
        "you would rather supply the CSV.",
        [str(c) for c in candidates], csv_1000a,
    )
    top_age = 100
    counts = read_national_age_vector(csv_1000a)
    # fit_single_years_10km asserts this RangeIndex
    nat = pd.Series(counts, index=pd.RangeIndex(0, top_age + 1), dtype=float, name="DE")
    if nat.sum() <= 0:
        raise ValueError(f"National total is zero — check {csv_1000a}")
    log.warning("derived national age vector: ages 0-%d, total=%.0f", top_age, nat.sum())
    return nat


def run_ages(cfg) -> None:  # cfg: Config
    """Run the ages stage: 10km fitting + 1km/100m downscaling.

    Equivalent to running the two pipeline sub-stages back to back; the pipeline runs
    them separately so that stages that only need the 10km/1km output (topics8_1km,
    extend_1km) can start while the 1km -> 100m downscale is still running.
    """
    run_ages_1km(cfg)
    run_ages_100m(cfg)


def run_ages_1km(cfg) -> None:  # cfg: Config
    """Ages, first half: 10km single-year fit and 10km -> 1km downscale.

    Writes 03_ages_10km and 03_ages_1km. Of the 100m totals only the parent-id column is
    read (to flag 1km cells without 100m children), cleaned exactly as the full frame was.

    The bins are taken from the columns that are there, so the fine age groups must be
    complete with ``cfg.fine_age_groups`` and absent without it.
    """
    work = cfg.work_dir

    # ------------------------------------------------------------------
    # Load totals outputs
    # ------------------------------------------------------------------
    log.info("loading totals parquets")
    df10_raw = pd.read_parquet(names.resolve(work, names.work("totals", "10km")))
    df1_raw  = pd.read_parquet(names.resolve(work, names.work("totals", "1km")))
    for level, table in (("10km", df10_raw), ("1km", df1_raw)):
        mismatch = fine_age_mismatch(table.columns, level, cfg.fine_age_groups)
        if mismatch:
            reason, other_fit = mismatch
            on, off = str(cfg.fine_age_groups).lower(), str(not cfg.fine_age_groups).lower()
            raise ValueError(
                f"{names.resolve(work, names.work('totals', level))} {reason}, but [harmonize] fine_age_groups "
                f"is {on}. Build the tables again with --from merge --force"
                + (f", or keep them with fine_age_groups = {off}" if other_fit else ""))
    ids100_raw = pd.read_parquet(names.resolve(work, names.work("totals", "100m")),
                                 columns=["GITTER_ID_1km"])

    # Global hygiene: NaN/±inf -> 0 (exactly as notebook cell [6])
    df10 = df10_raw.replace([np.inf, -np.inf], np.nan).fillna(0)
    df1  = df1_raw.replace([np.inf, -np.inf], np.nan).fillna(0)
    ids100 = ids100_raw.replace([np.inf, -np.inf], np.nan).fillna(0)

    # ------------------------------------------------------------------
    # Step 1: 10km single-year fitting (cell [6])
    # ------------------------------------------------------------------
    log.info("fitting 10km single years")
    if "GITTER_ID_10km" in df10.columns:
        df10 = df10.set_index("GITTER_ID_10km")

    nat = _load_nat(cfg)

    ages_per_cell, adjusted_cell_totals = fit_single_years_10km(df10, nat)

    df10_with_ages = df10.join(ages_per_cell)
    df10_with_ages = df10_with_ages.rename(columns={i: f"AGE_{i}" for i in ages_per_cell.columns})
    df10_with_ages[f"{POP_COL_10KM}_adj"] = adjusted_cell_totals

    out10 = work / names.work("ages", "10km")
    with replacing(out10) as tmp:
        df10_with_ages.to_parquet(tmp)
    log.info("wrote %s  (rows=%d)", out10.name, len(df10_with_ages))

    # ------------------------------------------------------------------
    # Step 2: 10km -> 1km downscaling (cell [7])
    # ------------------------------------------------------------------
    log.info("downscaling 10km -> 1km")

    df10_reset = df10_with_ages.reset_index()  # restore GITTER_ID_10km as column

    # Normalize IDs to str
    df10_reset["GITTER_ID_10km"] = df10_reset["GITTER_ID_10km"].astype(str).str.strip()
    df1["GITTER_ID_10km"] = df1["GITTER_ID_10km"].astype(str).str.strip()
    df1["GITTER_ID_1km"] = df1["GITTER_ID_1km"].astype(str).str.strip()

    # Tag 1km rows that have no 100m children (for later)
    p_1km = set(df1["GITTER_ID_1km"].unique())
    c_100_set = set(ids100["GITTER_ID_1km"].astype(str).str.strip().unique())
    missing_in_child = p_1km - c_100_set
    df1["has_no_children"] = df1["GITTER_ID_1km"].isin(missing_in_child)

    # Adjust 1km totals to 10km_adj
    make_child_totals_adj(
        parent_df=df10_reset,
        child_df=df1,
        parent_id_col="GITTER_ID_10km",
        child_parent_id_col="GITTER_ID_10km",
        parent_adj_col=f"{POP_COL_10KM}_adj",
        child_pop_col="POP_TOTAL_1km",
    )

    ages_1km = downscale_single_years(
        parent_df=df10_reset,
        child_df=df1,
        parent_id_col="GITTER_ID_10km",
        child_parent_id_col="GITTER_ID_10km",
        child_pop_col="POP_TOTAL_1km_adj",
        parent_age_cols=age_cols(100),
        child_level_for_bins="1km",
        cfg=DownscaleConfig(
            top_age=100, alpha_infr=0.80, alpha_10y=0.85, alpha_5c=0.90,
            trust_threshold=100.0, inner_passes=10, outer_iters=2,
            tol_rel_row=2e-4, rake_tol=1e-10, rake_max_iter=50,
        ),
    )

    df1_with_ages = df1.join(ages_1km)
    out1 = work / names.work("ages", "1km")
    with replacing(out1) as tmp:
        df1_with_ages.to_parquet(tmp)
    log.info("wrote %s  (rows=%d)", out1.name, len(df1_with_ages))


def log_level_gaps(df1: pd.DataFrame, children: pd.DataFrame) -> None:
    """Report the people that get lost between the 1 km and the 100 m level.

    The census perturbs each level on its own. A 1 km square with 0 residents can have inhabited
    cells, and an inhabited square can have none. The totals of the square stay in both cases.
    """
    lost = (children["POP_TOTAL_100m"] > 0) & ~(children["POP_TOTAL_100m_adj"] > 0)
    if lost.any():
        log.warning("%d inhabited 100 m cells (%s persons) are in a 1 km square without residents: "
                    "they get 0 residents", int(lost.sum()),
                    f"{children.loc[lost, 'POP_TOTAL_100m'].sum():,.0f}")
    empty = df1["has_no_children"].astype(bool) & (df1["POP_TOTAL_1km_adj"] > 0)
    if empty.any():
        log.warning("%d inhabited 1 km squares (%s persons) have no 100 m cell: "
                    "their residents are missing at 100 m", int(empty.sum()),
                    f"{df1.loc[empty, 'POP_TOTAL_1km_adj'].sum():,.0f}")


def run_ages_100m(cfg) -> None:  # cfg: Config
    """Ages, second half: 1km -> 100m downscale. Reads 03_ages_1km and the 100m totals;
    writes 03_ages_100m.

    03_ages_1km may be a notebook-era alias (``df1_with_single_years.pickle`` or
    ``.parquet``): ages_1km_complete() accepts it, so it is read by suffix here.

    With [denoise] enabled the fit uses the denoised age classes. The published age
    columns of the output stay raw.
    """
    from cleancensus.stages import load_frame

    work = cfg.work_dir

    log.info("loading 1km ages + 100m totals parquets")
    df1_with_ages = load_frame(names.resolve(work, names.work("ages", "1km")))
    df100_raw = pd.read_parquet(names.resolve(work, names.work("totals", "100m")))
    # run_ages_1km writes stripped string ids; notebook-era caches kept the raw ones.
    df1_with_ages["GITTER_ID_1km"] = df1_with_ages["GITTER_ID_1km"].astype(str).str.strip()

    # Global hygiene: NaN/±inf -> 0 (exactly as notebook cell [6])
    df100 = df100_raw.replace([np.inf, -np.inf], np.nan).fillna(0)

    # The id sets the first half computed
    p_1km = set(df1_with_ages["GITTER_ID_1km"].unique())
    c_100_set = set(df100["GITTER_ID_1km"].astype(str).str.strip().unique())

    # ------------------------------------------------------------------
    # Step 3: 1km -> 100m downscaling (cell [7])
    # ------------------------------------------------------------------
    log.info("downscaling 1km -> 100m")

    df100["GITTER_ID_1km"] = df100["GITTER_ID_1km"].astype(str).str.strip()
    orphans_in_child = c_100_set - p_1km
    df100["is_orphan"] = df100["GITTER_ID_1km"].isin(orphans_in_child)

    df1_par_ok     = df1_with_ages.loc[~df1_with_ages["has_no_children"]].copy()
    df100_child_ok = df100.loc[~df100["is_orphan"]].copy()

    make_child_totals_adj(
        parent_df=df1_par_ok,
        child_df=df100_child_ok,
        parent_id_col="GITTER_ID_1km",
        child_parent_id_col="GITTER_ID_1km",
        parent_adj_col="POP_TOTAL_1km_adj",
        child_pop_col="POP_TOTAL_100m",
    )

    # Back-fill POP_TOTAL_100m_adj for orphans (use raw value)
    df100["POP_TOTAL_100m_adj"] = df100["POP_TOTAL_100m"]
    df100.loc[df100_child_ok.index, "POP_TOTAL_100m_adj"] = df100_child_ok["POP_TOTAL_100m_adj"].values
    log_level_gaps(df1_with_ages, df100_child_ok)

    trust_threshold = 100.0
    if getattr(cfg, "denoise", DenoiseConfig()).enabled:
        raw_only = [c for c in make_infr_bins("100m").cols_to_ranges if c in df100_child_ok.columns]
        if raw_only:
            raise ValueError(
                f"[denoise] no denoised values for {raw_only}: the full weight of the "
                "denoised cells would also go to these published values")
        classes = [*make_tenyear_bins("100m").cols_to_ranges,
                   *make_fiveclass_bins("100m").cols_to_ranges]
        # A narrow frame with all columns the downscale reads. The output is built from
        # df100, which keeps the raw values.
        df100_child_ok = apply_denoised(
            df100_child_ok[["GITTER_ID_100m", "GITTER_ID_1km", "POP_TOTAL_100m_adj", *classes]],
            cfg, classes)
        trust_threshold = 0.0  # weight 1 for the cell values

    ages_100m_ok = downscale_single_years(
        parent_df=df1_par_ok,
        child_df=df100_child_ok,
        parent_id_col="GITTER_ID_1km",
        child_parent_id_col="GITTER_ID_1km",
        child_pop_col="POP_TOTAL_100m_adj",
        parent_age_cols=age_cols(100),
        child_level_for_bins="100m",
        cfg=DownscaleConfig(
            top_age=100, alpha_infr=0.80, alpha_10y=0.85, alpha_5c=0.90,
            trust_threshold=trust_threshold, inner_passes=10, outer_iters=2,
            tol_rel_row=2e-4, rake_tol=1e-10, rake_max_iter=50,
        ),
    )

    df100_with_ages = df100.join(ages_100m_ok)
    out100 = work / names.work("ages", "100m")
    with replacing(out100) as tmp:
        df100_with_ages.to_parquet(tmp)
    log.info("wrote %s  (rows=%d)", out100.name, len(df100_with_ages))


def ages_complete(cfg) -> bool:
    work = cfg.work_dir
    return all(
        names.resolve(work, names.work("ages", lvl)).exists()
        for lvl in ("10km", "1km", "100m")
    )


def ages_1km_complete(cfg) -> bool:
    work = cfg.work_dir
    return all(names.resolve(work, names.work("ages", lvl)).exists() for lvl in ("10km", "1km"))


def ages_100m_complete(cfg) -> bool:
    return names.resolve(cfg.work_dir, names.work("ages", "100m")).exists()
