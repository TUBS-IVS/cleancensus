"""Bitwise equivalence of the parallel ages downscale with main's original implementation.

Ground truth is a frozen verbatim copy of main's ``cleancensus/ages_stage.py``
(tests/reference/ages_stage_main.py, guarded by test_reference_copies.py). Every test
compares the new ``downscale_single_years`` against it with ``assert_bitwise_equal``
(floats as raw bits).

Structure:
  * fixtures that exercise every reachable path of the original per-parent loop,
    with a trace-based check that they really do (test_fixture_reaches_reference_paths);
  * positive controls: identical results for any worker count / chunk count;
  * error parity: same exception type and message, earliest failing parent first;
  * mutants: realistic bugs in the new code; each MUST be detected, otherwise the
    fixtures are too weak and these tests would pass falsely;
  * optional real-data slice (env CLEANCENSUS_GOLDEN_DATA=<golden data dir>).
"""
from __future__ import annotations

import os
import trace
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

import cleancensus.ages_stage as new
from tests._bitwise import BitwiseMismatch, assert_bitwise_equal
from tests.reference import ages_stage_main as ref

A = 101
AGE = [f"AGE_{a}" for a in range(A)]
PID = "PARENT_ID"
POP = "POP_TOTAL_adj"

PROD = dict(top_age=100, alpha_infr=0.80, alpha_10y=0.85, alpha_5c=0.90,
            trust_threshold=100.0, inner_passes=10, outer_iters=2,
            tol_rel_row=2e-4, rake_tol=1e-10, rake_max_iter=50)  # run_ages' settings


# ---------------------------------------------------------------------------- fixtures

def _bin_cols(level):
    specs = (new.make_infr_bins(level), new.make_tenyear_bins(level), new.make_fiveclass_bins(level))
    return [(c, lo, hi) for s in specs for c, (lo, hi) in s.cols_to_ranges.items()]


def build_case(seed=0, n_parents=30, max_children=20, *, level="100m", edge=True,
               drop_bins=(), infeasible=()):
    """Synthetic parent/child frames shaped like run_ages' inputs.

    edge=True adds: a parent missing from parent_df, a zero-sum parent, a child with
    total 0 but local bin signal (seeding with parent share > 0), a parent with zero
    ages 0-2 while children report Unter3 (seeding with parent share == 0), children with
    NaN parent id, a parent split over two parent_df rows, a parent whose child totals
    exceed the parent sum by 0.3 (column check falls back to the atol=1 tolerance and the
    final rake runs to its iteration cap), a large parent, NaN bin cells and a bin column
    stored as strings. ``infeasible`` lists parent indices whose children carry +60
    people too many (column validation must raise).
    """
    rng = np.random.default_rng(seed)
    bins = [b for b in _bin_cols(level) if b[0] not in set(drop_bins)]
    prows, crows = [], []

    def add_parent(pid, p, n_children, *, child_total_scale=1.0, extra=0.0, in_parent=True,
                   zero_total_signal=False, unter3_signal=False, split_rows=False):
        if in_parent:
            if split_rows:
                half = np.floor(p / 2)
                prows.append({PID: pid, **dict(zip(AGE, half))})
                prows.append({PID: pid, **dict(zip(AGE, p - half))})
            else:
                prows.append({PID: pid, **dict(zip(AGE, p))})
        psum = p.sum()
        shares = rng.dirichlet(np.full(n_children, 0.8))
        totals = shares * psum * child_total_scale
        if extra:
            totals = totals + extra / n_children
        share = p / psum if psum > 0 else np.full(A, 1.0 / A)
        for c in range(n_children):
            row = {PID: pid, POP: totals[c]}
            truth = totals[c] * share * rng.lognormal(0.0, 0.6, size=A)
            for col, lo, hi in bins:
                v = truth[lo:hi + 1].sum() + rng.normal(0.0, 0.8)
                v = max(v, 0.0)
                if rng.random() < 0.5:
                    v = float(np.round(v))
                if rng.random() < 0.03:
                    v = np.nan
                row[col] = v
            crows.append(row)
        if zero_total_signal:  # total 0 but local signal -> seeding with pw > 0
            row = {PID: pid, POP: 0.0}
            for col, _, _ in bins:
                row[col] = float(rng.integers(1, 4))
            crows.append(row)
        if unter3_signal:  # parent has no 0-2 year olds, children report some
            for row in crows[-n_children:]:
                for col, lo, hi in bins:
                    if lo == 0 and hi == 2:
                        row[col] = float(rng.integers(1, 5))

    def parent_vec():
        p = np.floor(rng.gamma(2.0, 1.0, size=A) * rng.integers(1, 30, size=A)) + rng.random(A)
        p[rng.random(A) < 0.08] = 0.0
        return p

    for i in range(n_parents):
        n = int(rng.integers(1, max_children + 1))
        add_parent(f"P{i:04d}", parent_vec(), n,
                   extra=60.0 if i in infeasible else 0.0)

    if edge:
        add_parent("P_MISSING", parent_vec(), 4, in_parent=False)
        add_parent("P_ZEROSUM", np.zeros(A), 3)
        add_parent("P_SEED_PW", parent_vec(), 5, zero_total_signal=True)
        p = parent_vec()
        p[0:3] = 0.0
        add_parent("P_SEED_UNTER3", p, 6, unter3_signal=True)
        add_parent("P_SPLITROWS", parent_vec(), 7, split_rows=True)
        add_parent("P_TOLFALLBACK", parent_vec(), 9, extra=0.3)
        add_parent("P_LARGE", parent_vec() * 5, 80)
        for _ in range(2):
            row = {PID: np.nan, POP: 5.0}
            row.update({col: 1.0 for col, _, _ in bins})
            crows.append(row)

    parent_df = pd.DataFrame(prows)
    child_df = pd.DataFrame(crows)
    # interleave children of different parents (as 100m rows are) and use a
    # non-RangeIndex with unique labels, to catch label/position mix-ups
    perm = rng.permutation(len(child_df))
    child_df = child_df.iloc[perm].copy()
    child_df.index = pd.Index(rng.permutation(len(child_df)) * 3 + 7, dtype="int64")
    if edge:
        col = next(c for c, lo, hi in bins if lo == 25)  # a 25-39 bin
        child_df[col] = child_df[col].map(lambda v: "" if pd.isna(v) else repr(v)).astype(object)
    return parent_df, child_df


def run_ref(parent_df, child_df, level="100m", **cfg):
    return ref.downscale_single_years(
        parent_df, child_df, parent_id_col=PID, child_parent_id_col=PID, child_pop_col=POP,
        parent_age_cols=AGE, child_level_for_bins=level,
        cfg=ref.DownscaleConfig(**{**PROD, **cfg}),
    )


def run_new(parent_df, child_df, level="100m", max_workers=1, n_chunks=None, **cfg):
    return new.downscale_single_years(
        parent_df, child_df, parent_id_col=PID, child_parent_id_col=PID, child_pop_col=POP,
        parent_age_cols=AGE, child_level_for_bins=level,
        cfg=new.DownscaleConfig(**{**PROD, **cfg}), max_workers=max_workers, n_chunks=n_chunks,
    )


@pytest.fixture(scope="module")
def edge_case():
    parent_df, child_df = build_case(seed=11)
    return parent_df, child_df, run_ref(parent_df, child_df)


# -------------------------------------------------------------- positive controls

def test_fixture_is_not_trivial(edge_case):
    _, child_df, expected = edge_case
    vals = expected.to_numpy()
    assert np.isnan(vals).any(axis=1).sum() == 2           # the NaN-parent rows
    assert (vals == 0).all(axis=1).sum() >= 7               # missing + zero-sum parents
    assert (np.nan_to_num(vals) > 0).sum() > 10_000         # real mass was distributed


@pytest.mark.parametrize("n_chunks", [None, 1, 2, 3, 7, 37, 1000])
def test_in_process_matches_reference(edge_case, n_chunks):
    parent_df, child_df, expected = edge_case
    assert_bitwise_equal(run_new(parent_df, child_df, n_chunks=n_chunks), expected)


@pytest.mark.parametrize("workers,n_chunks", [(2, None), (3, 5), (5, 37)])
def test_process_pool_matches_reference(edge_case, workers, n_chunks):
    parent_df, child_df, expected = edge_case
    got = run_new(parent_df, child_df, max_workers=workers, n_chunks=n_chunks)
    assert_bitwise_equal(got, expected)


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_random_cases_match_reference(seed):
    parent_df, child_df = build_case(seed=seed, n_parents=60, max_children=30, edge=seed == 2)
    expected = run_ref(parent_df, child_df)
    assert_bitwise_equal(run_new(parent_df, child_df, n_chunks=6), expected)


def test_1km_level_bins_and_missing_bins_match_reference():
    # 10km -> 1km uses the 1km bin names; also drop a few bins entirely
    drop = [c for c, _, _ in _bin_cols("1km")][::4]
    parent_df, child_df = build_case(seed=5, level="1km", drop_bins=drop)
    expected = run_ref(parent_df, child_df, level="1km")
    assert_bitwise_equal(run_new(parent_df, child_df, level="1km", n_chunks=4), expected)


def test_other_config_values_match_reference(edge_case):
    # DownscaleConfig defaults differ from run_ages' settings; both must be honoured
    parent_df, child_df, _ = edge_case
    cfg = dict(trust_threshold=200.0, inner_passes=20, outer_iters=3, rake_max_iter=30)
    expected = run_ref(parent_df, child_df, **cfg)
    assert_bitwise_equal(run_new(parent_df, child_df, n_chunks=3, **cfg), expected)


def test_iteration_order_matches_original_groupby_order(edge_case):
    _, child_df, _ = edge_case
    original = list(child_df.groupby(PID, sort=False).groups)
    gp = child_df.groupby(PID, sort=False).indices
    ours = [k for k in pd.unique(child_df[PID]) if k in gp]
    assert ours == original


# ----------------------------------------------------------------- error parity

def _raised(fn):
    with pytest.raises(AssertionError) as ei:
        fn()
    assert not isinstance(ei.value, BitwiseMismatch)
    return str(ei.value)


@pytest.mark.parametrize("workers,n_chunks", [(1, None), (1, 9), (3, 9)])
def test_validation_error_parity(workers, n_chunks):
    # two infeasible parents: the error must name the earliest one, as the serial loop does
    parent_df, child_df = build_case(seed=21, n_parents=20, edge=False, infeasible=(4, 15))
    msg_ref = _raised(lambda: run_ref(parent_df, child_df))
    msg_new = _raised(lambda: run_new(parent_df, child_df, max_workers=workers, n_chunks=n_chunks))
    assert msg_new == msg_ref
    assert "Col totals != parent per-age" in msg_ref


def test_column_and_index_errors_match_reference(edge_case):
    parent_df, child_df, _ = edge_case
    for fn in (run_ref, run_new):
        with pytest.raises(KeyError, match="Missing parent per-age column: AGE_7"):
            fn(parent_df.drop(columns=["AGE_7"]), child_df)
    dup = child_df.copy()
    dup.index = pd.Index([0] * len(dup))
    with pytest.raises(ValueError, match="index must be unique"):
        run_new(parent_df, dup)


# ---------------------------------------------------------- fixture adequacy (trace)

REF_MARKERS = {
    # line text in the reference                         : min. number of executed occurrences
    "out.loc[child_idx, :] = 0.0": 2,                        # missing parent AND Psum <= 0
    "X[np.ix_(need_seed, idx)] = target[need_seed, None] * within[None, :]": 1,  # seeding
    "if not np.allclose(child_totals_per_age, p, rtol=0.0, atol=1):": 1,          # tol fallback
    "parent_age_map[pid] = psub[Acols].astype(float).to_numpy().sum(axis=0)": 1,
}


def _executed_lines(fn):
    tracer = trace.Trace(count=1, trace=0)
    try:
        tracer.runfunc(fn)
    except AssertionError:
        pass
    ref_file = str(Path(ref.__file__).resolve())
    return {ln for (f, ln), c in tracer.results().counts.items()
            if c and str(Path(f).resolve()) == ref_file}


def test_fixture_reaches_reference_paths(edge_case):
    parent_df, child_df, _ = edge_case
    executed = _executed_lines(lambda: run_ref(parent_df, child_df))
    src = Path(ref.__file__).read_text().splitlines()
    for marker, need in REF_MARKERS.items():
        lines = [i + 1 for i, s in enumerate(src) if s.strip() == marker]
        assert lines, f"marker not found in reference: {marker}"
        hit = [ln for ln in lines if ln in executed]
        assert len(hit) >= min(need, len(lines)), f"fixture does not reach: {marker}"
    # the error fixture reaches the column-validation raise
    pe, ce = build_case(seed=21, n_parents=20, edge=False, infeasible=(4,))
    executed = _executed_lines(lambda: run_ref(pe, ce))
    raise_line = [i + 1 for i, s in enumerate(src)
                  if "Col totals != parent per-age for parent" in s][0]
    assert raise_line in executed


# --------------------------------------------------------------------- mutants

def _mutant_scatter_sorted(OUT, pos, X):
    OUT[np.sort(pos)] = X                       # "optimised" scatter, rows misaligned


def _mutant_scatter_rolled(OUT, pos, X):
    OUT[np.roll(pos, 1)] = X                    # off-by-one in the position mapping


def _mutant_group_starts(sizes):
    s = np.concatenate(([0], np.cumsum(sizes))).astype(np.int64)
    if len(s) > 2:
        s[1] += 1                               # a row moves to the neighbouring parent
    return s


def _mutant_local_float32(child_df, cols):
    return new.__dict__["_ORIG_local_bin_matrix"](child_df, cols).astype(np.float32).astype(np.float64)


def _mutant_trust_default_threshold(totals, trust_threshold):
    return new.__dict__["_ORIG_trust_weights"](totals, 200.0)   # ignores cfg value


def _mutant_targets_stale_pshare(groups, totals, local, parent_share, w):
    # loop-variable leak while hoisting: each bin's target uses the PREVIOUS bin's p_share
    prepared = []
    for alpha, bins in groups:
        items, prev = [], None
        for idx, j in bins:
            p_share = float(parent_share[idx].sum())
            use = p_share if prev is None else prev
            target = w * local[:, j] + (1.0 - w) * (use * totals)
            pbin = parent_share[idx]
            pw = pbin.sum()
            within = (pbin / pw) if pw > 0 else np.full(idx.size, 1.0 / max(idx.size, 1))
            items.append((idx, target, within))
            prev = p_share
        prepared.append((alpha, items))
    return prepared


def _mutant_no_seeding(pid, totals, local, p, groups, cfg, level):
    # the bin-scaling kernel with the zero-support seeding step left out
    n = totals.size
    Psum = float(p.sum())
    if Psum <= 0:
        return np.zeros((n, p.size))
    ps = p / Psum
    X = np.outer(totals, ps)
    prep = new._prepare_bin_targets(groups, totals, local, ps,
                                    new._trust_weights(totals, cfg.trust_threshold))
    for _ in range(cfg.outer_iters):
        for _inner in range(cfg.inner_passes):
            for alpha, items in prep:
                for idx, target, _within in items:
                    s = X[:, idx].sum(axis=1)
                    f = np.ones_like(s)
                    good = (s > 1e-9) & np.isfinite(s)
                    f[good] = (np.maximum(target[good], 0.0) / s[good]) ** alpha
                    np.clip(f, 1e-6, 1e6, out=f)
                    X[:, idx] *= f[:, None]
            rs = X.sum(axis=1, keepdims=True)
            np.divide(totals[:, None], np.maximum(rs, 1e-12), out=rs)
            X *= rs
        new._final_rake_to_margins(X, totals, p, tol=cfg.rake_tol, max_iter=cfg.rake_max_iter)
    new._final_rake_to_margins(X, totals, p, tol=cfg.rake_tol, max_iter=150)
    return X


def _mutant_drop_last_parent(weights, n_chunks):
    b = new.__dict__["_ORIG_partition_contiguous"](weights, n_chunks)
    k0, k1 = b[-1]
    return b[:-1] + ([(k0, k1 - 1)] if k1 - 1 > k0 else [])


# name: (module attribute to replace, replacement, how it must be detected)
#   "mismatch": runs to completion with silently wrong values -> bitwise comparison fails
#   "crash":    the pipeline's own validation raises (as it would in production)
MUTANTS = {
    "scatter_sorted_positions": ("_scatter", _mutant_scatter_sorted, "mismatch"),
    "scatter_rolled_positions": ("_scatter", _mutant_scatter_rolled, "mismatch"),
    "local_bins_float32": ("_local_bin_matrix", _mutant_local_float32, "mismatch"),
    "trust_threshold_ignored": ("_trust_weights", _mutant_trust_default_threshold, "mismatch"),
    "bin_targets_stale_pshare": ("_prepare_bin_targets", _mutant_targets_stale_pshare, "mismatch"),
    "seeding_skipped": ("_downscale_parent", _mutant_no_seeding, "mismatch"),
    "chunking_drops_last_parent": ("_partition_contiguous", _mutant_drop_last_parent, "mismatch"),
    # differs by ~1e-14 in a few hundred cells: only a bitwise check sees it
    "final_rake_149_iterations": ("_FINAL_RAKE_MAX_ITER", 149, "mismatch"),
    "group_boundary_shift": ("_group_starts", _mutant_group_starts, "crash"),
}


@pytest.mark.parametrize("name", list(MUTANTS))
def test_mutant_is_detected(edge_case, monkeypatch, name):
    parent_df, child_df, expected = edge_case
    attr, replacement, how = MUTANTS[name]
    monkeypatch.setitem(new.__dict__, "_ORIG" + attr, getattr(new, attr))
    monkeypatch.setattr(new, attr, replacement)
    if how == "crash":
        with pytest.raises(AssertionError) as ei:
            run_new(parent_df, child_df, max_workers=1, n_chunks=5)
        assert not isinstance(ei.value, BitwiseMismatch)
        return
    got = run_new(parent_df, child_df, max_workers=1, n_chunks=5)
    with pytest.raises(BitwiseMismatch):
        assert_bitwise_equal(got, expected)


# --------------------------------------------------------------- worker count rule

def test_default_workers(monkeypatch):
    import cleancensus.parallel as par

    monkeypatch.delenv("CLEANCENSUS_MAX_WORKERS", raising=False)
    monkeypatch.setattr(par, "_cgroup_cpu_limit", lambda: None)
    monkeypatch.setattr(os, "process_cpu_count", lambda: 32)
    assert new._default_workers() == 30
    monkeypatch.setattr(os, "process_cpu_count", lambda: 2)
    assert new._default_workers() == 1
    monkeypatch.setenv("CLEANCENSUS_MAX_WORKERS", "7")
    assert new._default_workers() == 7
    monkeypatch.setenv("CLEANCENSUS_MAX_WORKERS", "0")
    with pytest.raises(ValueError):
        new._default_workers()


def test_partition_is_contiguous_complete_and_bounded():
    rng = np.random.default_rng(0)
    for n in (1, 2, 5, 100):
        w = rng.integers(1, 50, size=n)
        for k in (1, 2, 3, 7, 1000):
            b = new._partition_contiguous(w, k)
            assert b[0][0] == 0 and b[-1][1] == n
            assert all(x1 == y0 for (_, x1), (y0, _) in zip(b, b[1:]))
            assert all(k1 > k0 for k0, k1 in b)
            assert len(b) <= min(k, n)


# ------------------------------------------------------------ real-data slice (optional)

GOLDEN = os.environ.get("CLEANCENSUS_GOLDEN_DATA")


@pytest.mark.skipif(not GOLDEN, reason="set CLEANCENSUS_GOLDEN_DATA to the golden data dir")
def test_real_data_slice_matches_reference():
    """1km -> 100m on 400 real parents, prepared exactly as run_ages prepares them."""
    work = Path(GOLDEN) / "work"
    df1 = pd.read_parquet(work / "03_ages_1km.parquet")
    df100 = pd.read_parquet(work / "02_totals_100m.parquet")
    df100 = df100.replace([np.inf, -np.inf], np.nan).fillna(0)
    df100["GITTER_ID_1km"] = df100["GITTER_ID_1km"].astype(str).str.strip()
    p_1km = set(df1["GITTER_ID_1km"].unique())
    c_100 = set(df100["GITTER_ID_1km"].unique())
    df100["is_orphan"] = df100["GITTER_ID_1km"].isin(c_100 - p_1km)

    rng = np.random.default_rng(7)
    ok_parents = df1.loc[~df1["has_no_children"], "GITTER_ID_1km"].to_numpy()
    pick = set(rng.choice(ok_parents, size=400, replace=False))
    par = df1.loc[df1["GITTER_ID_1km"].isin(pick)].copy()
    chi = df100.loc[~df100["is_orphan"] & df100["GITTER_ID_1km"].isin(pick)].copy()
    ref.make_child_totals_adj(par, chi, parent_id_col="GITTER_ID_1km",
                              child_parent_id_col="GITTER_ID_1km",
                              parent_adj_col="POP_TOTAL_1km_adj", child_pop_col="POP_TOTAL_100m")
    kw = dict(parent_id_col="GITTER_ID_1km", child_parent_id_col="GITTER_ID_1km",
              child_pop_col="POP_TOTAL_100m_adj", parent_age_cols=AGE,
              child_level_for_bins="100m")
    expected = ref.downscale_single_years(par, chi, cfg=ref.DownscaleConfig(**PROD), **kw)
    got = new.downscale_single_years(par, chi, cfg=new.DownscaleConfig(**PROD),
                                     max_workers=3, n_chunks=11, **kw)
    assert_bitwise_equal(got, expected)


# --------------------------------------------------- categorical parent ids (R1-13)
#
# Child parent ids may be categorical with unused categories. pandas then includes empty
# groups in groupby(...).indices unless observed=True, and the ordering check raised.
# Note (pandas 2.3.3): groupby(categorical, sort=False, observed=False).groups also
# mislabels the groups, so bab5899 itself pairs children with the wrong parent once there
# is more than one parent. The new code must treat categorical ids exactly like their
# string values; where bab5899 is correct (one parent) it must match it bitwise.

def _kw(mod):
    return dict(parent_id_col=PID, child_parent_id_col=PID, child_pop_col=POP,
                child_level_for_bins="1km", cfg=mod.DownscaleConfig(**PROD))


def test_review_example_matches_reference():
    """One child 'a', categories ['a', 'b'], parent 0.5 per age: bab5899 gives 50.5."""
    parent = pd.DataFrame({PID: ["a"], **{c: [0.5] for c in AGE}})
    child = pd.DataFrame({PID: pd.Categorical(["a"], categories=["a", "b"]), POP: [50.5]})
    expected = ref.downscale_single_years(parent, child, **_kw(ref))
    got = new.downscale_single_years(parent, child, max_workers=1, **_kw(new))
    assert_bitwise_equal(got, expected)
    assert float(got.iloc[0].sum()) == pytest.approx(50.5)


@pytest.mark.parametrize("parent_categorical", [False, True])
@pytest.mark.parametrize("workers", [1, 2])
def test_categorical_ids_equal_string_ids(parent_categorical, workers):
    """Children of 'c' and 'a'; categories also hold 'b' (parent without children) and
    'z' (unused). Same result as plain string ids, which bab5899 handles correctly."""
    cats = ["a", "b", "c", "z"]
    parent = pd.DataFrame({PID: ["a", "b", "c"], **{c: [0.5, 1.0, 2.0] for c in AGE}})
    child = pd.DataFrame({PID: ["c", "a", "c"], POP: [101.0, 50.5, 101.0]})
    expected = ref.downscale_single_years(parent, child, **_kw(ref))

    parent_c, child_c = parent.copy(), child.copy()
    child_c[PID] = pd.Categorical(child[PID], categories=cats)
    if parent_categorical:
        parent_c[PID] = pd.Categorical(parent[PID], categories=cats)
    got = new.downscale_single_years(parent_c, child_c, max_workers=workers, **_kw(new))
    assert_bitwise_equal(got, expected)
    assert got.sum(axis=1).tolist() == pytest.approx([101.0, 50.5, 101.0])
