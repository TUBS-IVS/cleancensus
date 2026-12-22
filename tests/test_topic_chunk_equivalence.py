"""Bitwise equivalence of the chunked, process-parallel topic downscale with main.

Two frozen verbatim references of ``cleancensus/harmonization.py``, both pinned in
test_reference_copies.py:

  * main at bab5899 (tests/reference/harmonization_main.py): the original per-label
    topic loop. The ``test_base_*`` tests compare the new code with it directly;
  * the file as of PR commit 76789e8 (tests/reference/harmonization_76789e8.py), with
    the hoisted per-parent work. The remaining tests use it to isolate the chunked,
    process-parallel form:

  * fixtures exercise every reachable path of the original per-parent loop; a trace of
    the reference proves it (test_fixture_reaches_reference_paths);
  * results AND the per-topic DEBUG diagnostics must match for any worker/chunk count;
  * the former one-topic-at-a-time loops (stage_a, topics8_1km) must equal the new
    one-call-for-all-topics form, and the overlap guard that makes this valid must
    accept every topic list the pipeline builds and reject overlapping ones;
  * error parity: same exception, earliest failing topic/parent first;
  * mutants: realistic bugs in the new code; each MUST be detected;
  * optional real-data slice (env CLEANCENSUS_GOLDEN_DATA=<golden data dir>).
"""
from __future__ import annotations

import logging
import os
import trace
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

import cleancensus.harmonization as new
import cleancensus.parallel as par
from cleancensus.stages import DOWNSCALE_KW
from tests._bitwise import BitwiseMismatch, assert_bitwise_equal
from tests.reference import harmonization_76789e8 as ref
from tests.reference import harmonization_main as base

PID = "PARENT"
TOPICS = [("A", 6, 0.85, "std"), ("B", 3, 0.90, "weak"), ("C", 9, 0.85, "strong")]


# ---------------------------------------------------------------------------- fixtures

def make_specs(mod, topics=TOPICS, total_suffix="_total"):
    blends = {"std": mod.BLEND_STD, "weak": mod.BLEND_WEAK, "strong": mod.BLEND_STRONG}
    return [
        mod.TopicSpec(
            name=n,
            parent_cat_cols=[f"{n}_p{k}" for k in range(K)],
            child_cat_cols=[f"{n}_c{k}" for k in range(K)],
            child_row_total_col=f"{n}{total_suffix}",
            alpha=a, blend=blends[b],
        )
        for n, K, a, b in topics
    ]


def build_case(seed=0, topics=TOPICS, n_parents=40, max_children=15, *, edge=True,
               psum_tiny=(), infeasible=()):
    """Parent/child frames for several topics sharing one parent id column.

    Regular parents: every 4th has a child-total drift of 1e-6 (counted rescale), every
    7th 1e-10 (silent rescale), ~15% zero categories (zero_cols, seeding of local
    signal). edge=True adds: a parent missing from parent_df, a zero-sum parent, tiny
    (5e-10) parent entries, a zero-total child with local signal, a parent split over two
    and one over nine parent rows, a large parent, children with NaN parent id and with whitespace around
    their parent id, NaN cells and a category column stored as strings. psum_tiny /
    infeasible: regular-parent indices that must raise (parent sum 1e-12 / child totals
    1% above the parent sum).
    """
    rng = np.random.default_rng(seed)
    prows, crows = [], []

    def p_vec(K):
        v = np.floor(rng.gamma(2.0, 1.0, K) * rng.integers(1, 40, K)) + rng.random(K)
        v[rng.random(K) < 0.15] = 0.0
        if v.sum() == 0:
            v[0] = 5.0
        return v

    def add(pid, n_children, *, in_parent=True, zero=False, tiny=False, drift=0.0,
            zero_total_child=False, dup=1, tiny_sum=False, bad=False):
        prow_parts = [{PID: pid} for _ in range(dup)]
        rows = [{PID: pid} for _ in range(n_children + (1 if zero_total_child else 0))]
        for name, K, _, _ in topics:
            p = p_vec(K)
            if zero:
                p = np.zeros(K)
            if tiny:
                p[min(1, K - 1)] = 5e-10
            if tiny_sum:
                p = np.zeros(K)
                p[0] = 1e-12
            psum = p.sum()
            t = rng.dirichlet(np.full(n_children, 0.8)) * psum * (1.0 + drift)
            if bad:
                t = t * 1.01
            share = p / psum if psum > 0 else np.full(K, 1.0 / K)
            for i in range(n_children):
                rows[i][f"{name}_total"] = t[i]
                truth = t[i] * share * rng.lognormal(0.0, 0.6, K)
                for k in range(K):
                    v = max(truth[k] + rng.normal(0.0, 0.5), 0.0)
                    if rng.random() < 0.5:
                        v = float(np.round(v))
                    if rng.random() < 0.03:
                        v = np.nan
                    rows[i][f"{name}_c{k}"] = v
            if zero_total_child:
                rows[-1][f"{name}_total"] = 0.0
                for k in range(K):
                    rows[-1][f"{name}_c{k}"] = float(rng.integers(1, 4))
            if dup == 2:     # exact halves
                parts = [np.floor(p / 2), p - np.floor(p / 2)]
            elif dup > 2:    # inexact float parts: the row-sum order matters bitwise
                parts = list(rng.dirichlet(np.ones(dup), size=K).T * p)
            else:
                parts = [p]
            for prow, part in zip(prow_parts, parts):
                prow.update({f"{name}_p{k}": part[k] for k in range(K)})
        if in_parent:
            prows.extend(prow_parts)
        crows.extend(rows)

    for i in range(n_parents):
        drift = 1e-6 if i % 4 == 1 else 1e-10 if i % 7 == 3 else 0.0
        add(f"P{i:04d}", int(rng.integers(1, max_children + 1)), drift=drift,
            tiny_sum=i in psum_tiny, bad=i in infeasible)
    if edge:
        add("P_MISSING", 4, in_parent=False)
        add("P_ZEROSUM", 3, zero=True)
        add("P_TINY", 6, tiny=True)
        add("P_SEED", 5, zero_total_child=True)
        add("P_DUP", 7, dup=2)
        add("P_DUP9", 6, dup=9)          # >= 8 rows: numpy's pairwise-sum regime
        add("P_LARGE", 80)
        for _ in range(2):
            r = {PID: np.nan}
            for name, K, _, _ in topics:
                r[f"{name}_total"] = 5.0
                r.update({f"{name}_c{k}": 1.0 for k in range(K)})
            crows.append(r)

    parent_df = pd.DataFrame(prows)
    child_df = pd.DataFrame(crows)
    if edge:
        ids = child_df[PID].to_numpy(dtype=object).copy()
        hit = np.flatnonzero(ids == "P0003")[:2]
        ids[hit] = " P0003 "                      # strip() must reunite them
        child_df[PID] = ids
        col = f"{topics[0][0]}_c{min(2, topics[0][1] - 1)}"
        child_df[col] = child_df[col].map(lambda v: "" if pd.isna(v) else repr(v)).astype(object)
    perm = rng.permutation(len(child_df))
    child_df = child_df.iloc[perm].copy()
    child_df.index = pd.Index(rng.permutation(len(child_df)) * 3 + 7, dtype="int64")
    return parent_df, child_df


class _ListHandler(logging.Handler):
    def __init__(self):
        super().__init__(logging.DEBUG)
        self.messages = []

    def emit(self, record):
        self.messages.append(record.getMessage())


def _summaries(fn):
    """Run fn and return (result, per-topic DEBUG summary lines)."""
    lg = logging.getLogger("cleancensus.harmonize")
    h = _ListHandler()
    old = lg.level
    lg.addHandler(h)
    lg.setLevel(logging.DEBUG)
    try:
        res = fn()
    finally:
        lg.removeHandler(h)
        lg.setLevel(old)
    return res, [m for m in h.messages if " downscale: " in m]


def run_ref(parent_df, child_df, specs_ref, kw=DOWNSCALE_KW):
    out = {}
    for s in specs_ref:
        out[s.name] = ref.downscale_topic(parent_df, child_df, parent_id_col=PID,
                                          child_parent_id_col=PID, spec=s, **kw)
    return out


def run_new(parent_df, child_df, specs_new, max_workers=1, n_chunks=None, kw=DOWNSCALE_KW):
    return new.downscale_topics_parallel(parent_df, child_df, parent_id_col=PID,
                                         child_parent_id_col=PID, specs=specs_new,
                                         max_workers=max_workers, n_chunks=n_chunks, **kw)


@pytest.fixture(scope="module")
def edge_case():
    parent_df, child_df = build_case(seed=3)
    expected, diag = _summaries(lambda: run_ref(parent_df, child_df, make_specs(ref)))
    return parent_df, child_df, expected, diag


# -------------------------------------------------------------- positive controls

def test_fixture_is_not_trivial(edge_case):
    _, _, expected, diag = edge_case
    a = expected["A"].to_numpy()
    assert (a == 0).all(axis=1).sum() >= 2 + 3 + 4      # 'nan'-id, zero-sum, missing parent
    assert (a > 0).sum() > 1000
    # the counted-rescale path is hit in every topic, i.e. diagnostics are non-trivial
    assert all("rescaled 0 cells" not in d for d in diag), diag


@pytest.mark.parametrize("n_chunks", [None, 1, 2, 3, 7, 40, 1000])
def test_in_process_matches_reference(edge_case, n_chunks):
    parent_df, child_df, expected, diag = edge_case
    got, got_diag = _summaries(lambda: run_new(parent_df, child_df, make_specs(new),
                                               n_chunks=n_chunks))
    assert_bitwise_equal(got, expected)
    assert got_diag == diag


@pytest.mark.parametrize("workers,n_chunks", [(2, None), (3, 5), (5, 40)])
def test_process_pool_matches_reference(edge_case, workers, n_chunks):
    parent_df, child_df, expected, diag = edge_case
    got, got_diag = _summaries(lambda: run_new(parent_df, child_df, make_specs(new),
                                               max_workers=workers, n_chunks=n_chunks))
    assert_bitwise_equal(got, expected)
    assert got_diag == diag  # counters are merged in the parent process


def test_single_topic_and_serial_entry_point_match_reference(edge_case):
    parent_df, child_df, expected, diag = edge_case
    spec_new = make_specs(new)[2]
    one, d1 = _summaries(lambda: run_new(parent_df, child_df, [spec_new],
                                         max_workers=3, n_chunks=9))
    assert_bitwise_equal(one["C"], expected["C"])
    assert d1 == [diag[2]]
    serial, d2 = _summaries(lambda: new.downscale_topic(
        parent_df, child_df, parent_id_col=PID, child_parent_id_col=PID, spec=spec_new,
        **DOWNSCALE_KW))
    assert_bitwise_equal(serial, expected["C"])
    assert d2 == [diag[2]]


@pytest.mark.parametrize("seed", [1, 2])
def test_random_cases_match_reference(seed):
    topics = [("T1", 2, 0.9, "std"), ("T2", 17, 0.85, "std"), ("T3", 5, 0.85, "weak")]
    parent_df, child_df = build_case(seed=seed, topics=topics, n_parents=80,
                                     max_children=40, edge=seed == 2)
    expected = run_ref(parent_df, child_df, make_specs(ref, topics))
    assert_bitwise_equal(run_new(parent_df, child_df, make_specs(new, topics), n_chunks=13),
                         expected)


def test_default_kwargs_match_reference(edge_case):
    # downscale_topic's own defaults (rake_max_iter=50 etc.) differ from DOWNSCALE_KW
    parent_df, child_df, _, _ = edge_case
    expected = run_ref(parent_df, child_df, make_specs(ref), kw={})
    assert_bitwise_equal(run_new(parent_df, child_df, make_specs(new), n_chunks=4, kw={}),
                         expected)


# ----------------------------------------------- direct comparison with bab5899

def run_base(parent_df, child_df, specs_base, kw=DOWNSCALE_KW):
    return {s.name: base.downscale_topic(parent_df, child_df, parent_id_col=PID,
                                         child_parent_id_col=PID, spec=s, **kw)
            for s in specs_base}


def test_base_edge_case_matches_bab5899(edge_case):
    """Every edge path of the fixture, against main's original loop: results and the
    per-topic diagnostics."""
    parent_df, child_df, _, _ = edge_case
    expected, diag = _summaries(lambda: run_base(parent_df, child_df, make_specs(base)))
    for workers, n_chunks in ((1, None), (3, 7)):
        got, got_diag = _summaries(lambda: run_new(parent_df, child_df, make_specs(new),
                                                   max_workers=workers, n_chunks=n_chunks))
        assert_bitwise_equal(got, expected)
        assert got_diag == diag


@pytest.mark.parametrize("seed", [1, 2])
def test_base_random_cases_match_bab5899(seed):
    topics = [("T1", 2, 0.9, "std"), ("T2", 17, 0.85, "std"), ("T3", 5, 0.85, "weak")]
    parent_df, child_df = build_case(seed=seed, topics=topics, n_parents=80,
                                     max_children=40, edge=seed == 2)
    expected = run_base(parent_df, child_df, make_specs(base, topics))
    assert_bitwise_equal(run_new(parent_df, child_df, make_specs(new, topics), n_chunks=13),
                         expected)


def test_base_default_kwargs_match_bab5899(edge_case):
    parent_df, child_df, _, _ = edge_case
    expected = run_base(parent_df, child_df, make_specs(base), kw={})
    assert_bitwise_equal(run_new(parent_df, child_df, make_specs(new), n_chunks=4, kw={}),
                         expected)


@pytest.mark.parametrize("cast32", [True, False])
def test_base_serial_loop_equals_parallel_apply(edge_case, cast32):
    """main's one-topic-at-a-time loop (stage_a, topics8_1km) against the new form."""
    parent_df, child_df, _, _ = edge_case
    df = child_df.copy()
    for s in make_specs(base):
        res = base.downscale_topic(parent_df, df, parent_id_col=PID, child_parent_id_col=PID,
                                   spec=s, **DOWNSCALE_KW)
        for c in s.child_cat_cols:
            df[c] = res[c].values.astype(np.float32) if cast32 else res[c].values
    got = _new_parallel_apply(parent_df, child_df, make_specs(new), cast32, workers=3,
                              n_chunks=10)
    assert_bitwise_equal(got, df)


# ------------------------------------- serial-loop callers (stage_a, topics8_1km)

def _ref_serial_apply(parent_df, child_df, specs_ref, cast32):
    df = child_df.copy()
    for s in specs_ref:  # the former stage_a / topics8_1km loop, verbatim semantics
        res = ref.downscale_topic(parent_df, df, parent_id_col=PID, child_parent_id_col=PID,
                                  spec=s, **DOWNSCALE_KW)
        for c in s.child_cat_cols:
            df[c] = res[c].values.astype(np.float32) if cast32 else res[c].values
    return df


def _new_parallel_apply(parent_df, child_df, specs_new, cast32, workers=1, n_chunks=None):
    df = child_df.copy()
    results = new.downscale_topics_parallel(parent_df, df, parent_id_col=PID,
                                            child_parent_id_col=PID, specs=specs_new,
                                            max_workers=workers, n_chunks=n_chunks,
                                            **DOWNSCALE_KW)
    for s in specs_new:
        res = results[s.name]
        for c in s.child_cat_cols:
            df[c] = res[c].values.astype(np.float32) if cast32 else res[c].values
    return df


@pytest.mark.parametrize("cast32", [True, False])  # stage_a casts, topics8_1km does not
def test_parallel_apply_equals_former_serial_loop(edge_case, cast32):
    parent_df, child_df, _, _ = edge_case
    expected = _ref_serial_apply(parent_df, child_df, make_specs(ref), cast32)
    got = _new_parallel_apply(parent_df, child_df, make_specs(new), cast32, workers=3,
                              n_chunks=10)
    assert_bitwise_equal(got, expected)


def _overlapping_topics(mod):
    # topic "B" reads one of topic "A"'s output columns as its own first category (local
    # signal). Margins stay feasible, so only the read-after-write order matters: the
    # former serial loop feeds B with A's *result*, a parallel run with A's *input*.
    specs = make_specs(mod, TOPICS[:2])
    specs[1].child_cat_cols = ["A_c0"] + specs[1].child_cat_cols[1:]
    return specs


def test_overlapping_topics_are_rejected(edge_case):
    parent_df, child_df, _, _ = edge_case
    with pytest.raises(ValueError, match="reads columns written by 'A'"):
        _new_parallel_apply(parent_df, child_df, _overlapping_topics(new), cast32=True)
    dup = make_specs(new)
    dup[1].name = "A"
    with pytest.raises(ValueError, match="duplicate topic names"):
        run_new(parent_df, child_df, dup)


def _all_pipeline_topic_batches():
    from cleancensus import tenure, vacancy
    from cleancensus.topics import RAW_TOPICS, build_new_topic_specs

    all_names = [n for ts in RAW_TOPICS.values() for n, _, _, _ in ts]

    def adj(specs):
        return [new.TopicSpec(s.name, s.parent_cat_cols, s.child_cat_cols,
                              s.child_row_total_col + "_adj", s.alpha, s.blend) for s in specs]

    return {
        "topics8_1km": adj(new.build_topic_specs_for_level("1km")),
        "topics8_100m": adj(new.build_topic_specs_for_level("100m")),
        "stage_a": adj(build_new_topic_specs("1km", names=all_names)),
        "stage_b": adj(build_new_topic_specs("100m", names=all_names)),
        "tenure": [tenure.SPEC],
        "vacancy": [vacancy.SPEC],
    }


@pytest.mark.parametrize("batch", list(_all_pipeline_topic_batches()))
def test_every_pipeline_topic_batch_passes_the_guard(batch):
    specs = _all_pipeline_topic_batches()[batch]
    id_col = "GITTER_ID_10km" if batch in ("topics8_1km", "stage_a") else "GITTER_ID_1km"
    new._assert_parallel_safe(specs, id_col)


# ----------------------------------------------------------------- error parity

def _err(fn):
    with pytest.raises((AssertionError, ValueError)) as ei:
        fn()
    assert not isinstance(ei.value, BitwiseMismatch)
    return type(ei.value), str(ei.value)


@pytest.mark.parametrize("workers,n_chunks", [(1, None), (1, 9), (3, 9)])
def test_error_parity_earliest_parent(workers, n_chunks):
    # two infeasible parents of the same topic, far apart in iteration order
    parent_df, child_df = build_case(seed=8, n_parents=30, edge=False, infeasible=(5, 26))
    want = _err(lambda: run_ref(parent_df, child_df, make_specs(ref)))
    got = _err(lambda: run_new(parent_df, child_df, make_specs(new), max_workers=workers,
                               n_chunks=n_chunks))
    assert got == want
    assert "infeasible margins" in want[1]


@pytest.mark.parametrize("workers", [1, 3])
def test_error_parity_parent_sum_tiny(workers):
    parent_df, child_df = build_case(seed=9, n_parents=20, edge=False, psum_tiny=(12,))
    want = _err(lambda: run_ref(parent_df, child_df, make_specs(ref)))
    got = _err(lambda: run_new(parent_df, child_df, make_specs(new), max_workers=workers,
                               n_chunks=7))
    assert got == want
    assert want[0] is ValueError and "Parent sum < 1e-9" in want[1]


def test_missing_column_error_matches_reference(edge_case):
    parent_df, child_df, _, _ = edge_case
    for mod, fn in ((ref, run_ref), (new, run_new)):
        with pytest.raises(KeyError, match=r"\[B\] Missing parent cols"):
            fn(parent_df.drop(columns=["B_p1"]), child_df, make_specs(mod))


# ---------------------------------------------------------- fixture adequacy (trace)

REF_MARKERS = {
    "OUT[pos, :] = 0.0": 2,                       # missing parent AND parent sum 0
    "p /= p.sum() / Psum  # rescale so total stays consistent": 1,   # tiny parent values
    "t *= Psum / max(Tsum, 1e-30)": 2,            # silent AND counted drift rescale
    "rescaled_counter += 1": 1,
    "X[:, zero_cols] = 0.0  # ← keep pruned cols at 0": 1,
    "X[need_seed] = target[need_seed]": 1,        # trust-blend seeding
    "parent_map[pid] = psub.astype(float).to_numpy().sum(axis=0)": 1,
}


def test_parent_sums_identical_to_original_groupby(edge_case):
    parent_df, _, _, _ = edge_case
    pids = parent_df[PID].astype(str).str.strip()
    assert pids.duplicated().sum() >= 1 + 8   # P_DUP and P_DUP9 really are repeated
    for spec in make_specs(new):
        want = {pid: psub.astype(float).to_numpy().sum(axis=0)
                for pid, psub in parent_df[spec.parent_cat_cols].groupby(pids)}
        got = new._parent_sums(parent_df, spec.parent_cat_cols, pids)
        assert sorted(got) == sorted(want)
        assert_bitwise_equal({k: got[k] for k in sorted(got)}, {k: want[k] for k in sorted(want)})


def _executed_lines(fn):
    tracer = trace.Trace(count=1, trace=0)
    try:
        tracer.runfunc(fn)
    except (AssertionError, ValueError):
        pass
    ref_file = str(Path(ref.__file__).resolve())
    return {ln for (f, ln), c in tracer.results().counts.items()
            if c and str(Path(f).resolve()) == ref_file}


def test_fixture_reaches_reference_paths(edge_case):
    parent_df, child_df, _, _ = edge_case
    src = Path(ref.__file__).read_text(encoding="utf-8").splitlines()
    executed = _executed_lines(lambda: run_ref(parent_df, child_df, make_specs(ref)))
    for marker, need in REF_MARKERS.items():
        lines = [i + 1 for i, s in enumerate(src) if s.strip() == marker]
        assert lines, f"marker not found in reference: {marker}"
        assert sum(ln in executed for ln in lines) >= min(need, len(lines)), marker
    for kwargs, text in (({"psum_tiny": (3,)}, "Parent sum < 1e-9"),
                         ({"infeasible": (3,)}, "[fatal] infeasible margins")):
        pe, ce = build_case(seed=9, n_parents=8, edge=False, **kwargs)
        executed = _executed_lines(lambda: run_ref(pe, ce, make_specs(ref)))
        line = [i + 1 for i, s in enumerate(src) if text in s][0]
        assert line in executed, text


# --------------------------------------------------------------------- mutants

def _orig(name):
    return MUT_ORIG[name]


MUT_ORIG = {}


def _m_scatter_sorted(OUT, pos, X):
    OUT[np.sort(pos), :] = X


def _m_local_float32(child_df, cols):
    return _orig("_local_matrix")(child_df, cols).astype(np.float32).astype(np.float64)


def _m_parent_rows_rolled(pids, parent_map, K):
    P, has_p = _orig("_parent_matrix")(pids, parent_map, K)
    return np.roll(P, 1, axis=0), np.roll(has_p, 1)


def _m_group_starts(sizes):
    s = _orig("group_starts")(sizes)
    if len(s) > 2:
        s[1] += 1
    return s


def _m_counters_first_chunk(parts):
    return _orig("_merge_counters")(parts[:1])


def _m_drop_last_parent(weights, n_chunks):
    b = _orig("partition_contiguous")(weights, n_chunks)
    k0, k1 = b[-1]
    return b[:-1] + ([(k0, k1 - 1)] if k1 - 1 > k0 else [])


def _m_kw_not_forwarded(**_ignored):
    return _orig("_kernel_kw")()


def _m_blend_std(self, totals, n_categories):
    cutoff = max(5.0 * max(n_categories, 1), 1e-9)
    return 0.40 + (1.0 - 0.40) * np.minimum(1.0, totals / cutoff)


def _m_parent_sums_pandas(parent_df, cols, pids_parent):
    # the obvious "vectorisation": pandas groupby-sum (compensated summation)
    g = parent_df[cols].astype(float).groupby(pids_parent).sum()
    return {k: g.loc[k].to_numpy() for k in g.index}


def _m_parent_sums_wrong_row(parent_df, cols, pids_parent):
    out = _orig("_parent_sums")(parent_df, cols, pids_parent)
    keys = list(out)
    return {k: out[keys[(i + 1) % len(keys)]] for i, k in enumerate(keys)}


def _m_alpha_fixed(X, target, alpha, eps=1e-9):
    return _orig("_apply_topic_trust_blend")(X, target, 0.85, eps)


# name: (module, attribute, replacement, detection)
#   mismatch: silently wrong values -> bitwise comparison fails
#   crash:    the pipeline's own validation raises
#   diag:     values identical but the per-topic diagnostics differ
#   overlap:  only visible with overlapping topics (guard disabled)
MUTANTS = {
    "scatter_sorted_positions": (new, "_scatter", _m_scatter_sorted, "mismatch"),
    "local_matrix_float32": (new, "_local_matrix", _m_local_float32, "mismatch"),
    "chunking_drops_last_parent": (par, "partition_contiguous", _m_drop_last_parent, "mismatch"),
    "downscale_kwargs_not_forwarded": (new, "_kernel_kw", _m_kw_not_forwarded, "mismatch"),
    "trust_blend_settings_lost": (new.TrustBlend, "weights", _m_blend_std, "mismatch"),
    "alpha_not_forwarded": (new, "_apply_topic_trust_blend", _m_alpha_fixed, "mismatch"),
    "parent_sums_pandas_groupby": (new, "_parent_sums", _m_parent_sums_pandas, "mismatch"),
    "parent_vectors_misassigned": (new, "_parent_matrix", _m_parent_rows_rolled, "crash"),
    "parent_sums_shifted_keys": (new, "_parent_sums", _m_parent_sums_wrong_row, "crash"),
    "group_boundary_shift": (par, "group_starts", _m_group_starts, "crash"),
    "counters_first_chunk_only": (new, "_merge_counters", _m_counters_first_chunk, "diag"),
    "overlap_guard_disabled": (new, "_assert_parallel_safe", lambda *a, **k: None, "overlap"),
}


@pytest.mark.parametrize("name", list(MUTANTS))
def test_mutant_is_detected(edge_case, monkeypatch, name):
    parent_df, child_df, expected, diag = edge_case
    target, attr, replacement, how = MUTANTS[name]
    monkeypatch.setitem(MUT_ORIG, attr, getattr(target, attr))
    monkeypatch.setattr(target, attr, replacement)

    if how == "overlap":
        want = _ref_serial_apply(parent_df, child_df, _overlapping_topics(ref), cast32=True)
        got = _new_parallel_apply(parent_df, child_df, _overlapping_topics(new), cast32=True)
        with pytest.raises(BitwiseMismatch):
            assert_bitwise_equal(got, want)
        return
    if how == "crash":
        with pytest.raises(AssertionError) as ei:
            run_new(parent_df, child_df, make_specs(new), n_chunks=7)
        assert not isinstance(ei.value, BitwiseMismatch)
        return
    got, got_diag = _summaries(lambda: run_new(parent_df, child_df, make_specs(new),
                                               n_chunks=7))
    if how == "diag":
        assert_bitwise_equal(got, expected)
        assert got_diag != diag
        return
    with pytest.raises(BitwiseMismatch):
        assert_bitwise_equal(got, expected)


# ------------------------------------------------------------------ worker count rule

def test_default_workers(monkeypatch):
    monkeypatch.delenv(par.ENV_MAX_WORKERS, raising=False)
    monkeypatch.setattr(par, "_cgroup_cpu_limit", lambda: None)
    monkeypatch.setattr(os, "process_cpu_count", lambda: 32)
    assert par.default_workers() == 30
    monkeypatch.setattr(os, "process_cpu_count", lambda: 2)
    assert par.default_workers() == 1
    monkeypatch.setattr(os, "process_cpu_count", lambda: 32)
    monkeypatch.setattr(par, "_cgroup_cpu_limit", lambda: 7.5)   # container quota 7.5 CPUs
    assert par.default_workers() == 6
    monkeypatch.setenv(par.ENV_MAX_WORKERS, "11")
    assert par.default_workers() == 11
    monkeypatch.setenv(par.ENV_MAX_WORKERS, "0")
    with pytest.raises(ValueError):
        par.default_workers()


def test_cgroup_limit_parsing(tmp_path, monkeypatch):
    f = tmp_path / "cpu.max"
    real_path = par.Path

    def fake_path(p):
        return f if str(p) == "/sys/fs/cgroup/cpu.max" else real_path(p)

    monkeypatch.setattr(par, "Path", fake_path)
    f.write_text("max 100000\n")
    assert par._cgroup_cpu_limit() is None
    f.write_text("250000 100000\n")
    assert par._cgroup_cpu_limit() == 2.5


def test_partition_is_contiguous_complete_and_bounded():
    rng = np.random.default_rng(0)
    for n in (1, 2, 5, 100):
        w = rng.integers(1, 50, size=n)
        for k in (1, 2, 3, 7, 1000):
            b = par.partition_contiguous(w, k)
            assert b[0][0] == 0 and b[-1][1] == n
            assert all(x1 == y0 for (_, x1), (y0, _) in zip(b, b[1:]))
            assert all(k1 > k0 for k0, k1 in b) and len(b) <= min(k, n)
    assert par.partition_contiguous([], 4) == []


# ------------------------------------------------------------ real-data slice (optional)

GOLDEN = os.environ.get("CLEANCENSUS_GOLDEN_DATA")


@pytest.mark.skipif(not GOLDEN, reason="set CLEANCENSUS_GOLDEN_DATA to the golden data dir")
def test_real_data_slice_topics8_100m_matches_reference():
    """topics8 1km -> 100m on 300 real parents, prepared as run_topics8_100m does."""
    work = Path(GOLDEN) / "work"
    df1 = pd.read_parquet(work / "06_topics8_1km.parquet")
    df1["GITTER_ID_1km"] = df1["GITTER_ID_1km"].astype(str).str.strip()
    specs = new.build_topic_specs_for_level("100m")
    need = {"GITTER_ID_1km"}
    for s in specs:
        need.add(s.child_row_total_col)
        need.update(s.child_cat_cols)
    df100 = pd.read_parquet(work / "05_gender_100m.parquet", columns=sorted(need))
    df100 = df100.replace([np.inf, -np.inf], np.nan).fillna(0)
    for c in df100.columns:
        if pd.api.types.is_float_dtype(df100[c]):
            df100[c] = df100[c].astype(np.float32)
    df100["GITTER_ID_1km"] = df100["GITTER_ID_1km"].astype(str).str.strip()
    rng = np.random.default_rng(5)
    have = sorted(set(df100["GITTER_ID_1km"]) & set(df1["GITTER_ID_1km"]))
    pick = set(rng.choice(have, size=300, replace=False))
    par_df = df1[df1["GITTER_ID_1km"].isin(pick)].copy()
    chi = df100[df100["GITTER_ID_1km"].isin(pick)].copy()
    ref_specs = ref.apply_adj_for_all_topics(par_df, chi, parent_id_col="GITTER_ID_1km",
                                             child_parent_id_col="GITTER_ID_1km",
                                             specs=ref.build_topic_specs_for_level("100m"),
                                             verbose=False)
    new_specs = [new.TopicSpec(s.name, s.parent_cat_cols, s.child_cat_cols,
                               s.child_row_total_col, s.alpha, new.BLEND_STD) for s in ref_specs]
    kw = dict(parent_id_col="GITTER_ID_1km", child_parent_id_col="GITTER_ID_1km")
    expected = {s.name: ref.downscale_topic(par_df, chi, spec=s, **kw, **DOWNSCALE_KW)
                for s in ref_specs}
    got = new.downscale_topics_parallel(par_df, chi, specs=new_specs, max_workers=3,
                                        n_chunks=11, **kw, **DOWNSCALE_KW)
    assert_bitwise_equal(got, expected)
