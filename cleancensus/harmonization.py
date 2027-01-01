# -*- coding: utf-8 -*-
"""
Based on the notebook other_binned_data.ipynb (docs/EARLIER_ATTEMPTS.md), cell 1 (machinery only).
Generic hierarchical downscaling for NON-AGE categorical vectors.

Core idea (per topic):
  - Child HARD rows  : child topic total column (e.g., "Insgesamt_*") [optionally *_adj]
  - Parent HARD cols : parent per-category totals (sum over categories at parent level)
  - Trust-blended local -> parent shares (configurable w_min / t_pc) + damping alpha
  - Robust raking/IPF to satisfy both margins

Configure topics in build_topic_specs_for_level(), run 10km→1km and/or 1km→100m.
"""

from __future__ import annotations
import numpy as np
import pandas as pd
from dataclasses import dataclass, field, replace
from typing import Dict, List, Optional
from tqdm import tqdm

# for memory-safe full-output writing at 100m
import pyarrow as pa
import pyarrow.dataset as ds
import pyarrow.parquet as pq

from cleancensus.logsetup import get_logger
from cleancensus.progress import progress_iter

log = get_logger("harmonize")

# The fit and the consistency report must agree on which margins need attention.
CONSISTENCY_ATOL = 1e-5
CONSISTENCY_RTOL = 1e-6

# ---------------------------------------------------------------------
# 0) Trust blending (central, easy-to-tune)
# ---------------------------------------------------------------------

@dataclass
class TrustBlend:
    """
    Compute local trust weight w_i in [w_min, 1] from child row totals T_i.
    - w_min : baseline trust even for tiny totals
    - t_pc  : "people per category" target; when T_i ≈ K * t_pc, w_i ~ 1
              (K = number of categories in the topic)
    - w_max : upper limit of w_i. Just below 1 keeps a category with a local value of 0
              possible in every child; at exactly 1 the raking cannot always meet the parent
    """
    w_min: float = 0.40
    t_pc: float  = 5.0
    w_max: float = 1.0

    def weights(self, totals: np.ndarray, n_categories: int) -> np.ndarray:
        cutoff = max(self.t_pc * max(n_categories, 1), 1e-9)
        base = np.minimum(1.0, totals / cutoff)
        w = self.w_min + (1.0 - self.w_min) * base
        return np.minimum(w, self.w_max) if self.w_max < 1.0 else w


# ---------------------------------------------------------------------
# 1) IPF / raking with hard margins
# ---------------------------------------------------------------------
def rake_to_margins(X: np.ndarray,
                    row_targets: np.ndarray,
                    col_targets: np.ndarray,
                    *,
                    max_iter: int = 1000,
                    denom_eps: float = 1e-12,
                    seed_eps: float = 1e-15) -> bool:
    """
    In-place IPF so rows -> row_targets and cols -> col_targets.
    Returns False if it stopped at max_iter before both margins were met (to 1e-12, relative or absolute).
    Adds tiny 'support seeding' so columns with positive targets aren't stuck at zero.
    """
    assert X.ndim == 2
    n, k = X.shape
    assert row_targets.shape == (n,)
    assert col_targets.shape == (k,)

    # ---- seed support: if both margins want positive mass but X==0, sprinkle tiny >0
    if seed_eps is not None and seed_eps > 0:
        want = (row_targets > 0)[:, None] & (col_targets > 0)[None, :]
        need = want & (X <= 0)
        if need.any():
            # proportional to outer product of margins (very tiny)
            R = row_targets / max(float(row_targets.sum()), 1.0)
            C = col_targets / max(float(col_targets.sum()), 1.0)
            X[need] = seed_eps * (R[:, None] * C[None, :])[need]

    # ---- IPF
    eps = denom_eps
    for _ in range(max_iter):
        # columns
        col_sums = X.sum(axis=0)
        cscale = np.divide(col_targets, np.maximum(col_sums, eps), where=np.isfinite(col_sums), out=np.ones_like(col_sums))
        X *= cscale  # broadcast over rows

        # rows
        row_sums = X.sum(axis=1, keepdims=True)
        rscale = np.divide(row_targets[:, None], np.maximum(row_sums, eps), where=np.isfinite(row_sums), out=np.ones_like(row_sums))
        X *= rscale  # broadcast over cols

        if (np.allclose(X.sum(axis=0), col_targets, rtol=1e-12, atol=1e-12) and
            np.allclose(X.sum(axis=1), row_targets, rtol=1e-12, atol=1e-12)):
            return True
    return False


def _balance_residuals(X: np.ndarray, targets: np.ndarray, topic: str, pid: str) -> bool:
    """Move excess within each row, preserving its total and all zero-target columns."""
    totals = X.sum(axis=0)
    if np.allclose(totals, targets, atol=CONSISTENCY_ATOL, rtol=CONSISTENCY_RTOL):
        return False

    surplus = totals > targets
    deficit = np.maximum(targets - totals, 0.0)
    if not surplus.any() or not deficit.any() or (targets < 0).any():
        raise ValueError(f"[{topic}] Incompatible category margins for parent {pid}")

    # Remove the same fraction from each entry of a surplus column. Each row
    # gives exactly that mass to the short columns in proportion to their gaps.
    fractions = (totals[surplus] - targets[surplus]) / totals[surplus]
    removed = X[:, surplus] * fractions
    X[:, surplus] -= removed
    X += np.outer(removed.sum(axis=1), deficit / deficit.sum())
    if (X < 0).any() or not np.allclose(X.sum(axis=0), targets, atol=CONSISTENCY_ATOL, rtol=CONSISTENCY_RTOL):
        raise ValueError(f"[{topic}] Could not balance category margins for parent {pid}")
    return True



# ---------------------------------------------------------------------
# 2) Child totals adjuster (scalar per parent group)
# ---------------------------------------------------------------------

def make_child_totals_adj(
    parent_df: pd.DataFrame,
    child_df: pd.DataFrame,
    *,
    parent_id_col: str,
    child_parent_id_col: str,
    parent_adj_col: str,   # parent-level HARD total to hit (e.g. "Insgesamt_*_adj" or raw "Insgesamt_*")
    child_total_col: str,  # child-level "Insgesamt_*" to be scaled (writes *_adj)
    out_col: Optional[str] = None
) -> pd.Series:
    """
    For each parent id, multiply child totals by a scalar so
    sum(children)_adj == parent_adj. Returns the new child series (also added as column).
    If a group's child sum is 0 but parent_adj > 0, split equally across its children.
    """
    out_col = out_col or f"{child_total_col}_adj"

    pids_parent = parent_df[parent_id_col].astype(str).str.strip()
    pids_child  = child_df[child_parent_id_col].astype(str).str.strip()

    parent_target = (parent_df
        .assign(_pid=pids_parent)
        .set_index("_pid")[parent_adj_col]
        .astype(float)
        .reindex(pids_child.unique())
        .fillna(0.0))

    child_tot = pd.to_numeric(child_df[child_total_col], errors="coerce").fillna(0.0)
    group_sum = pd.Series(child_tot.values, index=pids_child).groupby(level=0).sum().astype(float)

    scale = pd.Series(0.0, index=group_sum.index)
    mask_nz = group_sum > 0
    scale.loc[mask_nz] = parent_target.loc[mask_nz] / group_sum.loc[mask_nz]

    s = pids_child.map(scale).fillna(0.0)
    adj = child_tot * s

    # degenerate: group_sum==0 & parent_target>0  -> equal split (row-based, robust)
    group_sum_by_pid = group_sum  # (index = pid)
    parent_by_pid    = parent_target  # (index = pid)

    rows_deg = pids_child.map(group_sum_by_pid).le(0) & pids_child.map(parent_by_pid).gt(0)
    if rows_deg.any():
        counts_by_pid = pids_child.value_counts().reindex(parent_target.index).fillna(0).astype(int)
        per_cap_by_pid = (parent_target / counts_by_pid.replace(0, np.nan)).fillna(0.0)
        adj.loc[rows_deg] = pids_child.map(per_cap_by_pid).loc[rows_deg].to_numpy()


    child_df[out_col] = adj.values
    return child_df[out_col]


# ---------------------------------------------------------------------
# 3) Topic spec & downscaler
# ---------------------------------------------------------------------

@dataclass
class TopicSpec:
    """
    One categorical vector at a given level pair (parent→child).
    Provide:
      - parent category columns (order matters),
      - child  category columns (same order, same length),
      - child HARD row-total column (usually "Insgesamt_*", ideally *_adj).
    Optional:
      - alpha (damping),
      - blend (TrustBlend) for row weights w_i,
      - own_weight_col: a child column with a weight per row. Where it is > 0, it replaces
        w_i of that row (the own values of the row count that much). NaN counts as 0.
      - balance_residuals: correct category margins outside the report tolerance after the last rake.
    """
    name: str
    parent_cat_cols: List[str]
    child_cat_cols:  List[str]
    child_row_total_col: str
    alpha: float = 0.85
    blend: TrustBlend = field(default_factory=TrustBlend)
    own_weight_col: Optional[str] = None
    balance_residuals: bool = False


def _assert_topic_columns(parent_df, child_df, parent_id_col, child_parent_id_col, spec: TopicSpec) -> None:
    missing_parent = [c for c in spec.parent_cat_cols if c not in parent_df.columns]
    missing_child  = [c for c in spec.child_cat_cols  if c not in child_df.columns]
    if missing_parent:
        raise KeyError(f"[{spec.name}] Missing parent cols: {missing_parent[:5]}{'...' if len(missing_parent)>5 else ''}")
    if missing_child:
        raise KeyError(f"[{spec.name}] Missing child cols: {missing_child[:5]}{'...' if len(missing_child)>5 else ''}")
    if spec.child_row_total_col not in child_df.columns:
        raise KeyError(f"[{spec.name}] Missing child total col: {spec.child_row_total_col}")
    if spec.own_weight_col is not None and spec.own_weight_col not in child_df.columns:
        raise KeyError(f"[{spec.name}] Missing child weight col: {spec.own_weight_col}")
    if len(spec.parent_cat_cols) != len(spec.child_cat_cols):
        raise ValueError(f"[{spec.name}] Category length mismatch parent({len(spec.parent_cat_cols)}) "
                         f"vs child({len(spec.child_cat_cols)})")
    if parent_id_col not in parent_df.columns:
        raise KeyError(f"[{spec.name}] Missing parent_id_col: {parent_id_col}")
    if child_parent_id_col not in child_df.columns:
        raise KeyError(f"[{spec.name}] Missing child_parent_id_col: {child_parent_id_col}")


def _apply_topic_trust_blend(
    X: np.ndarray,
    target: np.ndarray,
    alpha: float,
    eps: float = 1e-9
) -> None:
    """
    Scale X towards the blend target, elementwise:
      target_ik = w_i * local_ik + (1 - w_i) * (parent_share_k * child_total_i)
    The target is loop-invariant (only X changes between blend passes), so
    downscale_topic computes it once per parent group and passes it in.
    Seeds zero entries whose target is positive, then scales by
    (target/X) ** alpha with the same protections as the per-column original.
    """
    need_seed = (X <= eps) & (target > 0)
    if need_seed.any():
        X[need_seed] = target[need_seed]

    good = (X > eps) & np.isfinite(X)
    f = np.ones_like(X)
    f[good] = (np.maximum(target[good], 0.0) / X[good]) ** alpha
    np.clip(f, 1e-6, 1e6, out=f)
    X *= f


def downscale_topic(
    parent_df: pd.DataFrame,
    child_df: pd.DataFrame,
    *,
    parent_id_col: str,
    child_parent_id_col: str,
    spec: TopicSpec,
    inner_passes: int = 10,
    outer_iters: int = 2,
    rake_max_iter: int = 50,
    validate_row_tol: float = 2e-4,
    verbose: bool = False
) -> pd.DataFrame:
    """Downscale one TopicSpec from parent -> child (in-process, sequential)."""
    kw = _kernel_kw(inner_passes=inner_passes, outer_iters=outer_iters, rake_max_iter=rake_max_iter,
                    validate_row_tol=validate_row_tol, verbose=verbose)
    return downscale_topics_parallel(
        parent_df, child_df, parent_id_col=parent_id_col,
        child_parent_id_col=child_parent_id_col, specs=[spec], max_workers=1, n_chunks=1,
        _log_progress=False, **kw,
    )[spec.name]


# ---------------------------------------------------------------------
# 3b) Parallel engine: (topic x parent-chunk) tasks
# ---------------------------------------------------------------------
# Parent groups are independent: each reads only its own child rows and its parent
# vector and writes only its own rows. A topic is therefore split into contiguous,
# cost-balanced chunks of parents, and all (topic, chunk) tasks share one process pool.
# Sequential and parallel runs share _downscale_groups, including the final
# residual correction for topics that request it.

_PARENT_OVERHEAD_ROWS = 16   # chunk balancing: fixed per-parent cost, in "rows"


def _kernel_kw(inner_passes: int = 10, outer_iters: int = 2, rake_max_iter: int = 50,
               validate_row_tol: float = 2e-4, verbose: bool = False) -> dict:
    """Resolve downscale keyword arguments (same names and defaults as downscale_topic)."""
    return dict(inner_passes=inner_passes, outer_iters=outer_iters, rake_max_iter=rake_max_iter,
                validate_row_tol=validate_row_tol, verbose=verbose)


def _downscale_groups(spec, pids, starts, L, t_all, P, has_p, kw, own=None):
    """Downscale a contiguous run of parent groups of one topic.

    Rows of group k are ``starts[k]:starts[k+1]`` of ``L`` (local category counts) and
    ``t_all`` (row totals); ``P[k]`` is its parent vector (``has_p[k]`` False: no parent
    row). ``own``: the weight per row of ``spec.own_weight_col``, where > 0 it replaces the blend
    weight of the row (None: no such column). Returns ``(X, counters)``. Module-level so worker
    processes can import it.
    """
    inner_passes, outer_iters = kw["inner_passes"], kw["outer_iters"]
    rake_max_iter, validate_row_tol = kw["rake_max_iter"], kw["validate_row_tol"]

    K = len(spec.child_cat_cols)
    X_out = np.empty((t_all.size, K))
    parent_sum_0_counter = 0
    diffcouter = 0
    rescaled_counter = 0
    max_rescale_rel = 0.0
    not_converged = 0
    rebalanced = 0
    max_margin_error = 0.0
    for k in tqdm(range(len(pids)), total=len(pids), disable=not kw["verbose"]):
        pid = pids[k]
        a, b = int(starts[k]), int(starts[k + 1])

        if not has_p[k]:
            X_out[a:b, :] = 0.0
            continue
        p = P[k].copy()

        t = t_all[a:b].copy()

        Psum = float(np.sum(p))
        if Psum == 0:
            parent_sum_0_counter += 1
            X_out[a:b, :] = 0.0
            continue
        if Psum < 1e-9:
            raise ValueError(f"[{spec.name}] Parent sum < 1e-9: {Psum}")

        # Mask tiny values to true 0
        mask_tiny = np.abs(p) < 1e-9
        if mask_tiny.any():
            p[mask_tiny] = 0.0
            if p.sum() > 0:
                p /= p.sum() / Psum  # rescale so total stays consistent

        Tsum = float(np.sum(t))
        if not np.isclose(Tsum, Psum, rtol=0, atol=1e-12):
            rel = abs(Psum - Tsum) / max(Psum, 1.0)
            if rel <= 1e-8:
                # tiny numeric drift -> silent rescale
                t *= Psum / max(Tsum, 1e-30)
            elif rel <= 1e-4:
                # negligible per-cell margin drift — count it and summarise once at the
                # end of the topic instead of emitting a line per cell (DEBUG only).
                rescaled_counter += 1
                max_rescale_rel = max(max_rescale_rel, rel)
                log.debug("adjust row mass by %.2e for %s", rel, pid)
                t *= Psum / max(Tsum, 1e-30)
            else:
                raise AssertionError(
                    f"[fatal] infeasible margins (Δ={Psum-Tsum:.6g}, rel={rel:.2e}) for {pid}"
                )

        parent_shares = p / Psum
        zero_cols = parent_shares <= 0
        nat_exp = np.outer(t, parent_shares)
        X = nat_exp.copy()

        # Loop-invariant blend target (only X changes between passes):
        #   target_ik = w_i * local_ik + (1 - w_i) * parent_share_k * t_i
        w = spec.blend.weights(t, K)
        if own is not None:
            o = own[a:b]
            w = np.where(o > 0, o, w)
        target = w[:, None] * L[a:b] + (1.0 - w)[:, None] * nat_exp

        for _ in range(outer_iters):
            for _inner in range(inner_passes):
                _apply_topic_trust_blend(X, target, alpha=spec.alpha)
                if zero_cols.any():
                    X[:, zero_cols] = 0.0  # ← keep pruned cols at 0

                # row re-projection
                rs = X.sum(axis=1, keepdims=True)
                np.divide(t[:, None], np.maximum(rs, 1e-12), out=rs)
                X *= rs

            # final rake (with support seeding, but only for positive cols)
            converged = rake_to_margins(
                X, row_targets=t, col_targets=p,
                max_iter=rake_max_iter, denom_eps=1e-12, seed_eps=1e-15
            )
            if zero_cols.any():
                X[:, zero_cols] = 0.0

        if not converged and spec.balance_residuals:
            rebalanced += _balance_residuals(X, p, spec.name, pid)
        X_out[a:b, :] = X

        calc_rows = X.sum(axis=1)
        if not converged:     # in the last outer iteration, whose result is kept
            not_converged += 1
            max_margin_error = max(max_margin_error, float(np.abs(calc_rows - t).max()),
                                   float(np.abs(X.sum(axis=0) - p).max()))
        rel = np.abs(calc_rows - t) / np.maximum(t, 1.0)
        if rel.max(initial=0.0) > validate_row_tol:
            raise AssertionError(
                f"[{spec.name}] Row totals dev > {validate_row_tol:.2e} for parent {pid}. "
                f"max rel.err={rel.max():.3e}"
            )
        if not np.allclose(X.sum(axis=0), p, rtol=0, atol=1e-2):
            log.debug("INFO: abs difference > 0.01")
            diffcouter += 1
            if not np.allclose(X.sum(axis=0), p, rtol=0, atol=1): # May get close for large or many child cells
                diff = X.sum(axis=0) - p
                rel = np.divide(diff, np.maximum(np.abs(p), 1e-12))
                log.debug("WARNING: abs difference > 1")
                log.debug(f"Parent ID: {pid}")
                log.debug("Parent totals (p):")
                log.debug(p)
                log.debug("Child sums (X.sum(axis=0)):")
                log.debug(X.sum(axis=0))
                log.debug("Difference (child - parent):")
                log.debug(diff)
                log.debug("Relative difference:")
                log.debug(rel)
                if not np.allclose(X.sum(axis=0), p, rtol=0.02, atol=0):
                    log.debug("WARNING: rel difference > 0.02")

    counters = dict(parent_sum_0=parent_sum_0_counter, rescaled=rescaled_counter,
                    max_rescale_rel=max_rescale_rel, diff=diffcouter,
                    not_converged=not_converged, rebalanced=rebalanced, max_margin_error=max_margin_error)
    return X_out, counters


def _merge_counters(parts: List[dict]) -> dict:
    """Combine per-chunk diagnostic counters (sums; max for the largest values)."""
    return dict(
        parent_sum_0=sum(c["parent_sum_0"] for c in parts),
        rescaled=sum(c["rescaled"] for c in parts),
        max_rescale_rel=max([0.0] + [c["max_rescale_rel"] for c in parts]),
        diff=sum(c["diff"] for c in parts),
        not_converged=sum(c["not_converged"] for c in parts),
        rebalanced=sum(c["rebalanced"] for c in parts),
        max_margin_error=max([0.0] + [c["max_margin_error"] for c in parts]),
    )


def _local_matrix(child_df: pd.DataFrame, cols: List[str]) -> np.ndarray:
    return np.column_stack([
        pd.to_numeric(child_df[c], errors="coerce").fillna(0.0).to_numpy(float)
        for c in cols
    ])


def _parent_sums(parent_df: pd.DataFrame, cols: List[str], pids_parent: pd.Series) -> Dict[object, np.ndarray]:
    """Per-parent category totals, identical to the original
    ``{pid: psub.astype(float).to_numpy().sum(axis=0)
       for pid, psub in parent_df[cols].groupby(pids_parent)}``.

    Parent ids are normally unique, and the sum over a single row is that row, so
    single-row parents are read straight from the float matrix; only repeated ids take
    the original per-group path (same operations on the same sub-frame). This avoids a
    Python-level loop over every parent group (~2.7 s per topic at 1km -> 100m).
    """
    sub = parent_df[cols]
    keys = pids_parent.to_numpy()
    dup = pids_parent.duplicated(keep=False).to_numpy()
    out: Dict[object, np.ndarray] = {}
    if (~dup).any():
        vals = sub.loc[~dup].astype(float).to_numpy()
        for key, row in zip(keys[~dup], vals):
            out[key] = row.copy()
    if dup.any():
        for pid, psub in sub.loc[dup].groupby(pids_parent[dup]):
            out[pid] = psub.astype(float).to_numpy().sum(axis=0)
    return out


def _parent_matrix(pids, parent_map: Dict[object, np.ndarray], K: int):
    P = np.zeros((len(pids), K))
    has_p = np.zeros(len(pids), dtype=bool)
    for i, pid in enumerate(pids):
        p = parent_map.get(pid)
        if p is not None:
            P[i] = p
            has_p[i] = True
    return P, has_p


def _scatter(OUT: np.ndarray, pos: np.ndarray, X: np.ndarray) -> None:
    OUT[pos, :] = X


def _assert_parallel_safe(specs: List[TopicSpec], child_parent_id_col: str) -> None:
    """Running topics concurrently on the same input frame is equivalent to running
    them one after another (writing each topic's results into the frame before the next
    topic reads it, as the 10km->1km stages used to) only if no topic reads a column an
    earlier topic writes. Raise if that does not hold, or if topic names repeat."""
    names = [s.name for s in specs]
    dups = sorted({n for n in names if names.count(n) > 1})
    if dups:
        raise ValueError(f"duplicate topic names in one downscale batch: {dups}")
    for i, si in enumerate(specs):
        writes = set(si.child_cat_cols)
        for sj in specs[i + 1:]:
            reads = set(sj.child_cat_cols) | {sj.child_row_total_col, child_parent_id_col}
            if sj.own_weight_col is not None:
                reads.add(sj.own_weight_col)
            overlap = writes & reads
            if overlap:
                raise ValueError(
                    f"topics '{si.name}' and '{sj.name}' cannot run in one parallel batch: "
                    f"'{sj.name}' reads columns written by '{si.name}': {sorted(overlap)[:3]}"
                )


def _run_tasks(payloads, costs, workers: int, label: str, show_progress: bool):
    """Yield ``(i, result)`` for every task, strictly in task order.

    In-process for a single worker or task. Otherwise one process pool; tasks are
    submitted largest-first (better load balance) but consumed in task order, so the
    error raised is the one the sequential loop would have raised first.
    """
    def _progress(it, n):
        return progress_iter(it, label, total=n) if show_progress else it

    n = len(payloads)
    if workers <= 1 or n <= 1:
        for i in _progress(range(n), n):
            yield i, _downscale_groups(*payloads[i])
        return

    from concurrent.futures import ProcessPoolExecutor

    from cleancensus.parallel import init_worker_logging, mp_context, worker_logging_initargs

    ex = ProcessPoolExecutor(
        max_workers=min(workers, n), mp_context=mp_context(),
        initializer=init_worker_logging, initargs=worker_logging_initargs(),
    )
    try:
        futures = [None] * n
        for i in sorted(range(n), key=lambda j: -costs[j]):
            futures[i] = ex.submit(_downscale_groups, *payloads[i])
        for i in _progress(range(n), n):
            yield i, futures[i].result()
    except BaseException:
        ex.shutdown(wait=False, cancel_futures=True)
        raise
    ex.shutdown(wait=True)


def downscale_topics_parallel(
    parent_df: pd.DataFrame,
    child_df: pd.DataFrame,
    *,
    parent_id_col: str,
    child_parent_id_col: str,
    specs: List[TopicSpec],
    max_workers: Optional[int] = None,
    n_chunks: Optional[int] = None,
    label: str = "harmonize/downscale",
    _log_progress: bool = True,
    **downscale_kw,
) -> Dict[str, pd.DataFrame]:
    """Downscale every spec, splitting each topic into chunks of parent groups that run
    in parallel worker processes.

    Equivalent to calling :func:`downscale_topic` for each spec on the same input frames
    (bitwise identical results). Workers default to usable CPUs minus 2
    (:func:`cleancensus.parallel.default_workers`, env ``CLEANCENSUS_MAX_WORKERS``);
    ``n_chunks`` is the total number of tasks to aim for (default 4 per worker), spread
    over the topics by cost. Returns ``{spec.name: result frame}``; callers apply the
    results in their own spec order.
    """
    from cleancensus.parallel import (
        default_workers, describe_workers, group_starts, partition_contiguous,
    )

    specs = list(specs)
    _assert_parallel_safe(specs, child_parent_id_col)
    kw = _kernel_kw(**downscale_kw)
    workers = default_workers() if max_workers is None else max(1, int(max_workers))
    if n_chunks is None:
        n_chunks = 1 if workers == 1 else 4 * workers

    for spec in specs:
        _assert_topic_columns(parent_df, child_df, parent_id_col, child_parent_id_col, spec)

    # Shared by all topics: parent ids and the child row positions of each parent group,
    # in the order the sequential loop visited them.
    pids_parent = parent_df[parent_id_col].astype(str).str.strip()
    pids_child = child_df[child_parent_id_col].astype(str).str.strip()
    group_pos = child_df.groupby(pids_child.to_numpy(), sort=False).indices
    order = list(group_pos.keys())
    pos_list = [group_pos[k] for k in order]
    sizes = np.fromiter((len(p) for p in pos_list), dtype=np.int64, count=len(pos_list))
    n = len(child_df)
    weights = sizes + _PARENT_OVERHEAD_ROWS

    topic_cost = [n * len(s.child_cat_cols) for s in specs]
    total_cost = max(sum(topic_cost), 1)

    payloads, costs, owners, positions = [], [], [], []
    outs, n_parents, parts = {}, {}, {}
    for ti, spec in enumerate(specs):
        K = len(spec.child_cat_cols)
        L_full = _local_matrix(child_df, spec.child_cat_cols)
        t_full = pd.to_numeric(child_df[spec.child_row_total_col], errors="coerce").fillna(0.0).to_numpy(float)
        own_full = (None if spec.own_weight_col is None else
                    pd.to_numeric(child_df[spec.own_weight_col], errors="coerce").fillna(0.0).to_numpy(float))
        parent_map = _parent_sums(parent_df, spec.parent_cat_cols, pids_parent)

        k_topic = max(1, round(n_chunks * topic_cost[ti] / total_cost))
        for k0, k1 in partition_contiguous(weights, k_topic):
            pids = order[k0:k1]
            pos = np.concatenate(pos_list[k0:k1])
            P, has_p = _parent_matrix(pids, parent_map, K)
            payload = (spec, pids, group_starts(sizes[k0:k1]), L_full[pos], t_full[pos], P, has_p, kw)
            payloads.append(payload if own_full is None else (*payload, own_full[pos]))
            costs.append(float(weights[k0:k1].sum()) * K)
            owners.append(ti)
            positions.append(pos)
        outs[ti] = np.full((n, K), np.nan)
        n_parents[ti] = len(parent_map)
        parts[ti] = []
        del L_full, t_full, own_full

    remaining = {ti: owners.count(ti) for ti in range(len(specs))}
    if _log_progress:
        log.info(f"{label}: {len(specs)} topic(s), {len(payloads)} task(s), "
                 f"{len(order):,} parents, {describe_workers(min(workers, max(len(payloads), 1)))}")

    results: Dict[str, pd.DataFrame] = {}

    def _finish(ti):
        spec = specs[ti]
        c = _merge_counters(parts[ti])
        # one compact diagnostic summary per topic (DEBUG) instead of per-cell spam
        log.debug(
            "%s downscale: %d parents · rescaled %d cells (max Δ %.1e) · "
            "%d empty-parent · %d cells with >0.01 child-sum drift",
            getattr(spec, "name", "?"), n_parents[ti], c["rescaled"],
            c["max_rescale_rel"], c["parent_sum_0"], c["diff"],
        )
        if c["not_converged"]:
            log.warning(
                "%s (%s): IPF stopped at its limit of %d iterations in %d of %d parents, "
                "rebalanced %d, largest remaining margin error %.3g",
                spec.name, spec.child_row_total_col, kw["rake_max_iter"], c["not_converged"],
                n_parents[ti], c["rebalanced"], c["max_margin_error"])
        results[spec.name] = pd.DataFrame(outs.pop(ti), index=child_df.index,
                                          columns=spec.child_cat_cols)
        if _log_progress and len(specs) > 1:
            log.info("downscaled topic %s (%d/%d)", spec.name, len(results), len(specs))

    for ti in range(len(specs)):  # topics without any parent group (empty child frame)
        if remaining[ti] == 0:
            _finish(ti)
    for i, (X, counters) in _run_tasks(payloads, costs, workers, label, _log_progress):
        ti = owners[i]
        _scatter(outs[ti], positions[i], X)
        parts[ti].append(counters)
        remaining[ti] -= 1
        if remaining[ti] == 0:
            _finish(ti)
    return {spec.name: results[spec.name] for spec in specs}


# ---------------------------------------------------------------------
# 4) Helpers for level-specific column names (simple suffix swap)
# ---------------------------------------------------------------------

def levelize(cols_10km: List[str], level: str) -> List[str]:
    """
    Replace the trailing suffix *_10km-Gitter with *_{level}-Gitter
    level ∈ {"10km","1km","100m"}
    """
    from_str = "_10km-Gitter"
    to_str   = f"_{level}-Gitter"
    return [c.replace(from_str, to_str) for c in cols_10km]


def number_matrix(df: pd.DataFrame, columns: List[str]) -> np.ndarray:
    """
    A new float64 array with one column per name; missing values and text without a number count as 0.
    Column by column, so that 3 million rows are copied once. The array is column-major, as from pandas:
    the memory layout decides the last digit of row sums.
    """
    values = np.empty((len(df), len(columns)), order="F")
    for position, column in enumerate(columns):
        values[:, position] = pd.to_numeric(df[column], errors="coerce").fillna(0.0).to_numpy(float)
    return values

# ---------------------------------------------------------------------
# 4.5) Normalize parent category vectors to their parent totals
# ---------------------------------------------------------------------

def _make_topic_prior_shares(df, cols):
    cols = [c for c in cols if c in df.columns]   # guard, though you already do this upstream
    if not cols:
        return np.full(1, 1.0)  # or return a uniform over K when you know K; see note below

    vals = df.loc[:, cols].apply(pd.to_numeric, errors="coerce").fillna(0.0)
    w = vals.sum(axis=0).to_numpy(dtype=float)
    s = float(w.sum())
    if s > 0:
        return w / s
    return np.full(len(cols), 1.0 / len(cols), dtype=float)


def normalize_parent_categories_for_specs(
    parent_df: pd.DataFrame,
    *,
    specs: List[TopicSpec],
    child_level: str,            # '1km'
    cap_factor: float = 10.0,    # optional: flag overly large corrections
    verbose: bool = True,
) -> None:
    """
    For each TopicSpec:
      - compute a global prior over its parent category columns,
      - per parent row, scale cats so sum(cats) == parent total,
      - if sum(cats)==0 < and total>0, inject prior * total,
      - if total==0, set cats to 0.
    Operates IN-PLACE on parent_df.
    """
    for spec in specs:
        cat_cols = [c for c in spec.parent_cat_cols if c in parent_df.columns]
        if not cat_cols:
            if verbose:
                log.info(f"skip '{spec.name}': no parent category cols present")
            continue

        if child_level == "1km":
            tot_col = spec.child_row_total_col.replace("_1km-Gitter", "_10km-Gitter")
        # elif child_level == "100m":
        #     tot_col = spec.child_row_total_col.replace("_100m-Gitter", "_1km-Gitter") # NOT to be used at that level. Just for 10km init.
        else:
            raise ValueError(f"Unknown child_level: {child_level}")

        if tot_col not in parent_df.columns:
            if verbose:
                log.info(f"skip '{spec.name}': parent total '{tot_col}' not found")
            continue

        # Global prior shares for this topic
        prior = _make_topic_prior_shares(parent_df, cat_cols)  # (K,)

        # Numeric frames
        C = parent_df[cat_cols].apply(pd.to_numeric, errors="coerce").fillna(0.0).to_numpy(dtype=float)  # (N,K)
        T = pd.to_numeric(parent_df[tot_col], errors="coerce").fillna(0.0).to_numpy(dtype=float)         # (N,)

        S = C.sum(axis=1)  # (N,)
        N, K = C.shape

        # Cases
        # 1) total == 0 -> set row to 0
        zero_tot = T <= 0
        if np.any(zero_tot):
            C[zero_tot, :] = 0.0

        # 2) sum(cats) == 0 & total > 0 -> inject prior * total
        need_inject = (S <= 0) & (T > 0)
        if np.any(need_inject):
            C[need_inject, :] = T[need_inject, None] * prior[None, :]

        # 3) baseline scaling for all rows with S > 0
        S = C.sum(axis=1)  # recompute after injection
        good = S > 0
        f = np.ones_like(S)
        f[good] = T[good] / S[good]

        # Optional: flag extreme factors
        if verbose:
            big = np.abs(f[good]) > cap_factor
            if np.any(big):
                n_big = int(np.sum(big))
                log.warning(f"'{spec.name}' warning: {n_big} rows have |scale| > {cap_factor} (max={float(np.max(np.abs(f[good]))):.2f})")

        C *= f[:, None]

        # Write back
        parent_df.loc[:, cat_cols] = C
        if verbose:
            # cheap audit: check new sums vs totals
            new_s = C.sum(axis=1)
            err = np.abs(new_s - T) / np.maximum(T, 1.0)
            log.info(f"'{spec.name}' rows={len(err):,} | max rel.err={float(err.max()):.2e} | mean={float(err.mean()):.2e}")


# ---------------------------------------------------------------------
# 5) Configuration for PRIORITY topics
# ---------------------------------------------------------------------
# For 10-1 we did t_pc = 10
BLEND_STRONG = TrustBlend(w_min=0.50, t_pc=5.0)
BLEND_STD    = TrustBlend(w_min=0.40, t_pc=5.0)
BLEND_WEAK   = TrustBlend(w_min=0.30, t_pc=30.0)
# The cell's own values, whatever its size. The trace of the parent mix keeps every category possible
# in every cell; with a weight of exactly 1 the raking cannot always meet the parent's sums.
BLEND_OWN    = TrustBlend(w_min=0.999, t_pc=float("inf"))

def build_topic_specs_for_level(level: str) -> List[TopicSpec]:
    """
    Returns TopicSpec list for a given child level, assuming parent is the next coarser level:
      - for level="1km": parent is 10km
      - for level="100m": parent is 1km
    """
    # --- Familienstand (population by marital status) ---
    fam_tot_10 = "Insgesamt_Bevoelkerung_Familienstand_10km-Gitter"
    fam_cats_10 = [
        "Ledig_Familienstand_10km-Gitter",
        "Verheiratet_Familienstand_10km-Gitter",
        "Verwitwet_Familienstand_10km-Gitter",
        "Geschieden_Familienstand_10km-Gitter",
        "EingetrLebenspartnerschaft_Familienstand_10km-Gitter",
        "EingetrLebenspartVerstorben_Familienstand_10km-Gitter",
        "EingetrLebenspartAufgehoben_Familienstand_10km-Gitter",
        "OhneAngabe_Familienstand_10km-Gitter",
    ]

    # --- Energieträger (population; NOT buildings-by-energy) ---
    et_tot_10 = "Insgesamt_Energietraeger_Energietraeger_10km-Gitter"
    et_cats_10 = [
        "Gas_Energietraeger_10km-Gitter",
        "Heizoel_Energietraeger_10km-Gitter",
        "Holz_Holzpellets_Energietraeger_10km-Gitter",
        "Biomasse_Biogas_Energietraeger_10km-Gitter",
        "Solar_Geothermie_Waermepumpen_Energietraeger_10km-Gitter",
        "Strom_Energietraeger_10km-Gitter",
        "Kohle_Energietraeger_10km-Gitter",
        "Fernwaerme_Energietraeger_10km-Gitter",
        "kein_Energietraeger_Energietraeger_10km-Gitter",
    ]

    # --- Heizungsart (Gebäude nach überwiegender Heizungsart) ---
    hz_tot_10 = "Insgesamt_Heizungsart_Gebaeude_nach_ueberwiegender_Heizungsart_10km-Gitter"
    hz_cats_10 = [
        "Fernheizung_Gebaeude_nach_ueberwiegender_Heizungsart_10km-Gitter",
        "Etagenheizung_Gebaeude_nach_ueberwiegender_Heizungsart_10km-Gitter",
        "Blockheizung_Gebaeude_nach_ueberwiegender_Heizungsart_10km-Gitter",
        "Zentralheizung_Gebaeude_nach_ueberwiegender_Heizungsart_10km-Gitter",
        "Einzel_Mehrraumoefen_Gebaeude_nach_ueberwiegender_Heizungsart_10km-Gitter",
        "keine_Heizung_Gebaeude_nach_ueberwiegender_Heizungsart_10km-Gitter",
    ]

    # --- Haushaltsgröße (size of private household) ---
    hh_tot_10 = "Insgesamt_Haushalte_Groesse_des_privaten_Haushalts_10km-Gitter"
    hh_cats_10 = [
        "1_Person_Groesse_des_privaten_Haushalts_10km-Gitter",
        "2_Personen_Groesse_des_privaten_Haushalts_10km-Gitter",
        "3_Personen_Groesse_des_privaten_Haushalts_10km-Gitter",
        "4_Personen_Groesse_des_privaten_Haushalts_10km-Gitter",
        "5_Personen_Groesse_des_privaten_Haushalts_10km-Gitter",
        "6_Personen_und_mehr_Groesse_des_privaten_Haushalts_10km-Gitter",
    ]

    # --- Lebensform (private HH life form) ---
    lf_tot_10 = "Insgesamt_Haushalte_Typ_priv_HH_Lebensform_10km-Gitter"
    lf_cats_10 = [
        "EinpersHH_SingleHH_Typ_priv_HH_Lebensform_10km-Gitter",
        "Ehepaare_Typ_priv_HH_Lebensform_10km-Gitter",
        "EingetrLebensp_Typ_priv_HH_Lebensform_10km-Gitter",
        "NichtehelLebensg_Typ_priv_HH_Lebensform_10km-Gitter",
        "AlleinerzMuetter_Typ_priv_HH_Lebensform_10km-Gitter",
        "AlleinerzVaeter_Typ_priv_HH_Lebensform_10km-Gitter",
        "MehrpersHHohneKernfam_Typ_priv_HH_Lebensform_10km-Gitter",
    ]

    # --- Räume (Wohnungen nach Zahl der Räume) ---
    rm_tot_10 = "Insgesamt_Wohnungen_Wohnungen_nach_Zahl_der_Raeume_10km-Gitter"
    rm_cats_10 = [
        "1Raum_Wohnungen_nach_Zahl_der_Raeume_10km-Gitter",
        "2Raeume_Wohnungen_nach_Zahl_der_Raeume_10km-Gitter",
        "3Raeume_Wohnungen_nach_Zahl_der_Raeume_10km-Gitter",
        "4Raeume_Wohnungen_nach_Zahl_der_Raeume_10km-Gitter",
        "5Raeume_Wohnungen_nach_Zahl_der_Raeume_10km-Gitter",
        "6Raeume_Wohnungen_nach_Zahl_der_Raeume_10km-Gitter",
        "7undmehrRaeume_Wohnungen_nach_Zahl_der_Raeume_10km-Gitter",
    ]

    # --- Wohnungsfläche (10 m² intervals) ---
    fl_tot_10 = "Insgesamt_Wohnungen_Flaeche_der_Wohnung_10m2_Intervalle_10km-Gitter"
    fl_cats_10 = [
        "unter30_Flaeche_der_Wohnung_10m2_Intervalle_10km-Gitter",
        "30bis39_Flaeche_der_Wohnung_10m2_Intervalle_10km-Gitter",
        "40bis49_Flaeche_der_Wohnung_10m2_Intervalle_10km-Gitter",
        "50bis59_Flaeche_der_Wohnung_10m2_Intervalle_10km-Gitter",
        "60bis69_Flaeche_der_Wohnung_10m2_Intervalle_10km-Gitter",
        "70bis79_Flaeche_der_Wohnung_10m2_Intervalle_10km-Gitter",
        "80bis89_Flaeche_der_Wohnung_10m2_Intervalle_10km-Gitter",
        "90bis99_Flaeche_der_Wohnung_10m2_Intervalle_10km-Gitter",
        "100bis109_Flaeche_der_Wohnung_10m2_Intervalle_10km-Gitter",
        "110bis119_Flaeche_der_Wohnung_10m2_Intervalle_10km-Gitter",
        "120bis129_Flaeche_der_Wohnung_10m2_Intervalle_10km-Gitter",
        "130bis139_Flaeche_der_Wohnung_10m2_Intervalle_10km-Gitter",
        "140bis149_Flaeche_der_Wohnung_10m2_Intervalle_10km-Gitter",
        "150bis159_Flaeche_der_Wohnung_10m2_Intervalle_10km-Gitter",
        "160bis169_Flaeche_der_Wohnung_10m2_Intervalle_10km-Gitter",
        "170bis179_Flaeche_der_Wohnung_10m2_Intervalle_10km-Gitter",
        "180undmehr_Flaeche_der_Wohnung_10m2_Intervalle_10km-Gitter",
    ]

    # --- Geburtsland (groups) ---
    gl_tot_10 = "Insgesamt_Bevoelkerung_Geburtsland_Gruppen_10km-Gitter"
    gl_cats_10 = [
        "Deutschland_Geburtsland_Gruppen_10km-Gitter",
        "Ausland_Sonstige_Geburtsland_Gruppen_10km-Gitter",
        "EU27_Land_Geburtsland_Gruppen_10km-Gitter",
        "Sonstiges_Europa_Geburtsland_Gruppen_10km-Gitter",
        "Sonstige_Welt_Geburtsland_Gruppen_10km-Gitter",
        "Sonstige_Geburtsland_Gruppen_10km-Gitter",
    ]

    def topic(name, tot_10, cats_10, alpha, blend):
        if level == "1km":
            parent_cols = cats_10
            child_cols  = levelize(cats_10, "1km")
            child_total = tot_10.replace("_10km-Gitter", "_1km-Gitter")
        elif level == "100m":
            parent_cols = levelize(cats_10, "1km")
            child_cols  = levelize(cats_10, "100m")
            child_total = tot_10.replace("_10km-Gitter", "_100m-Gitter")
        else:
            raise ValueError(f"Unknown level: {level}")

        return TopicSpec(
            name=name,
            parent_cat_cols=parent_cols,
            child_cat_cols=child_cols,
            child_row_total_col=child_total,
            alpha=alpha,
            blend=blend,
            # Size and living arrangement share household counts. Country of
            # birth has a second fit within the foreign-born group.
            balance_residuals=level == "100m" and name in (
                "Familienstand", "Energietraeger", "Heizungsart", "Raeume", "Wohnflaeche",
            ),
        )

    specs = [
        topic("Familienstand",    fam_tot_10, fam_cats_10, alpha=0.90, blend=BLEND_STD),
        topic("Energietraeger",   et_tot_10,  et_cats_10,  alpha=0.85, blend=BLEND_STD),
        topic("Heizungsart",      hz_tot_10,  hz_cats_10,  alpha=0.85, blend=BLEND_STD),
        topic("Haushaltsgroesse", hh_tot_10,  hh_cats_10,  alpha=0.90, blend=BLEND_STD),
        topic("Lebensform",       lf_tot_10,  lf_cats_10,  alpha=0.85, blend=BLEND_STD),
        topic("Raeume",           rm_tot_10,  rm_cats_10,  alpha=0.85, blend=BLEND_STD),
        topic("Wohnflaeche",      fl_tot_10,  fl_cats_10,  alpha=0.85, blend=BLEND_STD),
        topic("Geburtsland",      gl_tot_10,  gl_cats_10,  alpha=0.85, blend=BLEND_STD),
    ]
    return specs



# ---------------------------------------------------------------------
# 5.5) Shim: create *_adj child totals for ALL topics and flip specs
# ---------------------------------------------------------------------


def _require_parent_adj_for_child_total(parent_df: pd.DataFrame, child_total_col: str) -> str:
    if child_total_col.endswith("_100m-Gitter"):
        base = child_total_col.replace("_100m-Gitter", "_1km-Gitter")
        adj = f"{base}_adj"
        if adj not in parent_df.columns:
            raise KeyError(f"Missing required parent total: {adj} for {child_total_col}")
        return adj
    if child_total_col.endswith("_1km-Gitter"):
        return child_total_col.replace("_1km-Gitter", "_10km-Gitter")
    return child_total_col


def apply_adj_for_all_topics(
    parent_df: pd.DataFrame,
    child_df: pd.DataFrame,
    *,
    parent_id_col: str,
    child_parent_id_col: str,
    specs: List[TopicSpec],
    verbose: bool = True,
) -> List[TopicSpec]:
    """For each TopicSpec, create a *_adj child row-total and switch the spec to use it."""
    specs_out: List[TopicSpec] = []
    for spec in specs:
        total_col = spec.child_row_total_col
        adj_col = f"{total_col}_adj"
        if adj_col not in child_df.columns:
            parent_total = _require_parent_adj_for_child_total(parent_df, total_col)
            make_child_totals_adj(
                parent_df=parent_df,
                child_df=child_df,
                parent_id_col=parent_id_col,
                child_parent_id_col=child_parent_id_col,
                parent_adj_col=parent_total,
                child_total_col=total_col,
                out_col=adj_col,
            )
            if verbose:
                log.info(f"Created {adj_col} for topic '{spec.name}'")
        specs_out.append(replace(spec, child_row_total_col=adj_col))
    return specs_out


def impute_orphan_rows_100m(
    df: pd.DataFrame,
    *,
    specs: List[TopicSpec],
    orphan_flag_col: str = "is_orphan",
    dtype_out = np.float32,
    eps: float = 1e-12,
    verbose: bool = True,
) -> None:
    """
    For 100m rows marked as orphans:
      - If the row has category signal, scale to its *_adj* total.
      - Else allocate the total using a prior from non-orphan 100m category sums.

    Operates IN-PLACE on `df`.
    """
    if orphan_flag_col not in df.columns:
        if verbose:
            log.info(f"'{orphan_flag_col}' not found; nothing to do.")
        return

    mask_orphan = df[orphan_flag_col].to_numpy(bool)
    mask_non    = ~mask_orphan
    n_orph = int(mask_orphan.sum())
    if n_orph == 0:
        if verbose:
            log.info("no orphan rows.")
        return

    for spec in specs:
        # Ensure columns exist
        cats = [c for c in spec.child_cat_cols if c in df.columns]
        totc = spec.child_row_total_col
        if not cats or totc not in df.columns:
            if verbose:
                log.info(f"[{spec.name}] skip (missing cols).")
            continue

        # Build prior from non-orphans (sum over computed 100m results)
        prior_counts = (
            df.loc[mask_non, cats]
              .apply(pd.to_numeric, errors="coerce")
              .fillna(0.0)
              .sum(axis=0)
              .to_numpy(dtype=float)
        )
        prior = prior_counts + eps
        psum  = float(prior.sum())
        if psum <= 0:
            # fallback uniform if absolutely no mass
            prior = np.full(len(cats), 1.0 / max(len(cats), 1), dtype=float)
        else:
            prior = prior / psum  # normalized prior

        # Orphan rows: read totals + current cat signals
        T = pd.to_numeric(df.loc[mask_orphan, totc], errors="coerce").fillna(0.0).to_numpy(dtype=float)
        Y = df.loc[mask_orphan, cats].apply(pd.to_numeric, errors="coerce").fillna(0.0).to_numpy(dtype=float)

        # Classify
        S = Y.sum(axis=1)
        caseA = (S > eps) & (T > 0)   # has signal -> scale to total
        caseB = (S <= eps) & (T > 0)  # no signal -> use prior
        caseZ = (T <= 0)              # zero total -> all zeros

        Xo = np.zeros_like(Y, dtype=float)

        # Case A: preserve shape, scale to T
        if np.any(caseA):
            scale = T[caseA] / np.maximum(S[caseA], eps)
            Xo[caseA, :] = Y[caseA, :] * scale[:, None]

        # Case B: use prior
        if np.any(caseB):
            Xo[caseB, :] = T[caseB, None] * prior[None, :]

        # Case Z already zeros

        # Hygiene: clip tiny negatives, cast, and write back
        np.maximum(Xo, 0.0, out=Xo)
        df.loc[mask_orphan, cats] = Xo.astype(dtype_out)

        if verbose:
            # quick audits
            rows = int(np.sum(mask_orphan))
            used_A = int(np.sum(caseA))
            used_B = int(np.sum(caseB))
            used_Z = int(np.sum(caseZ))
            # row-sum check (aggregate)
            rs = Xo.sum(axis=1)
            rel = np.abs(rs - T) / np.maximum(T, 1.0)
            log.info(f"[{spec.name}] rows={rows} | A={used_A} B={used_B} Z={used_Z} "
                     f"| max row rel.err={float(rel.max()):.3e} | mean={float(rel.mean()):.3e}")

# ---------------------------------------------------------------------
# 6) Run
# ---------------------------------------------------------------------

