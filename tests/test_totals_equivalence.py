"""Equivalence of the vectorized totals stage with main's implementation.

Ground truth is the frozen verbatim copy of main's module
(tests/reference/ingest_totals_main.py, guarded by test_reference_copies.py). Every
comparison is bitwise (tests/_bitwise.py) and also covers log lines, the caller-side
state of mutated inputs, raised errors and, for the adjustment, the parquet bytes.

What makes these tests meaningful:
  * the fixtures reach every branch of the reference code and every path of the new
    code (fast path, per-row fallback, full fallback, bulk / per-element / apply parent
    IDs, narrow / full merge), checked with the stdlib ``trace`` module;
  * realistic bug variants of the new code (mutants) must be detected, each with its
    declared kind ("mismatch" or "crash"), and the unmutated code must pass the very
    same check (so the harness does not simply flag everything);
  * the fast-path classification is pinned row by row, so the speed-up is real and not
    a silent fallback to the old loop.
"""
from __future__ import annotations

import hashlib
import io
import logging
import os
import sys
import trace
import types
from contextlib import contextmanager
from decimal import Decimal
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

import cleancensus.ingest_totals as new
from cleancensus import names
from tests._bitwise import BitwiseMismatch, assert_bitwise_equal
from tests.reference import ingest_totals_main as ref

T = 1e-6          # default tolerance of collapse_population_totals
N = np.nan
INF = np.inf


def _pop_cols(level: str) -> list[str]:
    tail = ("Religion", "Zahl_der_Staatsangehoerigkeiten", "Familienstand",
            "Geburtsland_Gruppen", "Staatsangehoerigkeit", "Staatsangehoerigkeit_Gruppen")
    return ([f"Einwohner_Bevoelkerungszahl_{level}-Gitter"]
            + [f"Insgesamt_Bevoelkerung_{t}_{level}-Gitter" for t in tail])


# ============================================================== outcome comparison

class OutcomeMismatch(AssertionError):
    """New and reference code behaved differently (result, error or log)."""

    def __init__(self, msg: str, kind: str = "mismatch"):
        super().__init__(msg)
        self.kind = kind          # "crash": only the new side raised


@contextmanager
def captured_log():
    lg = logging.getLogger("cleancensus.totals")
    msgs: list[str] = []
    h = logging.Handler(level=logging.DEBUG)
    h.emit = lambda r: msgs.append(r.getMessage())
    old = lg.level
    lg.setLevel(logging.DEBUG)
    lg.addHandler(h)
    try:
        yield msgs
    finally:
        lg.removeHandler(h)
        lg.setLevel(old)


def _run(fn):
    with captured_log() as msgs:
        try:
            return ("ok", fn(), msgs)
        except Exception as exc:  # noqa: BLE001 - error parity is part of the contract
            return ("raise", (type(exc), str(exc)), msgs)


def assert_same_outcome(new_fn, ref_fn, label: str) -> None:
    a, b = _run(new_fn), _run(ref_fn)
    if a[0] != b[0]:
        kind = "crash" if a[0] == "raise" else "mismatch"
        raise OutcomeMismatch(f"{label}: new {a[0]} {a[1] if a[0] == 'raise' else ''} "
                              f"vs reference {b[0]} {b[1] if b[0] == 'raise' else ''}", kind)
    if a[0] == "raise":
        if a[1] != b[1]:
            raise OutcomeMismatch(f"{label}: error {a[1]} != {b[1]}")
    else:
        assert_bitwise_equal(a[1], b[1], label)
    if a[2] != b[2]:
        raise OutcomeMismatch(f"{label}: log {a[2]} != {b[2]}")


# ================================================================== consensus

def _r(*v):
    return list(v) + [N] * (7 - len(v))


# (row, expected fast-path classification)
CRAFTED = [
    (_r(), False),                                   # all null (handled as null, not slow)
    (_r(42.0), True),                                # single value
    (_r(7.0, 7.0), True),
    (_r(3549.0, 3549.0, 3549.0), True),
    ([2.5] * 7, True),
    (_r(1e-310, 1e-310), True),                      # subnormal
    (_r(-0.0, -0.0, -0.0), True),                    # np.median gives +0.0 here
    (_r(-0.0), True),
    (_r(2.0 ** 1000, 2.0 ** 1000), True),            # magnitude bound, still fast
    (_r(1.5 * 2.0 ** 1000, 1.5 * 2.0 ** 1000), False),
    (_r(1e308, 1e308, 1e308), False),                # running median overflows -> 2 groups
    (_r(0.0, -0.0), False),
    (_r(-0.0, 0.0, 0.0), False),
    (_r(INF), False),
    (_r(INF, INF), False),                           # inf - inf is NaN -> tie of singletons
    (_r(-INF, -INF, 3.0), False),
    (_r(INF, 5.0, 5.0), False),
    (_r(-5.0, -5.0, -5.0), True),
    (_r(-5.0, -3.0, -5.0), False),
    ([7.0, N, 7.0, N, N, 7.0, N], True),             # unanimous with gaps
    ([N, N, N, N, N, N, 9.0], True),                 # first non-null in the last column
    (_r(100.0, 100 + 0.9 * T, 100 - 0.9 * T), False),  # within tol of the first, split
    (_r(100.0, 100 + 0.4 * T, 100 - 0.4 * T), False),  # one tol group, not bitwise
    (_r(10.0, 10.0, 20.0, 20.0, 16.0), False),       # tie decided by the row median
    (_r(10.0, 20.0), False),                         # tie, equal distance -> first
    (_r(5.0, 7.0, 9.0, 7.0, 5.0, 7.0), False),       # three groups
    (_r(1.0, 1 + 0.8 * T, 1 + 1.6 * T, 1 + 2.4 * T), False),  # representative drift
    ([1.0, 1.0, 2.0, 2.0, 2.0, 3.0, 3.0], False),
    ([4.0, 4.0, 4.0, 4.0, 4.0, 4.0, 5.0], False),
    (_r(100.0, 100.5, 99.5), False),                 # split at tol=0.5
    (_r(0.0, 0.25, -0.25, 0.5), False),
]
CRAFTED_ROWS = np.array([row for row, _ in CRAFTED], dtype=float)
CRAFTED_FAST = np.array([fast for _, fast in CRAFTED])


def frame(vals, level="10km", index=None) -> pd.DataFrame:
    vals = np.asarray(vals, dtype=float)
    n = len(vals)
    df = pd.DataFrame({f"GITTER_ID_{level}": [f"id{i}" for i in range(n)]})
    for j, c in enumerate(_pop_cols(level)):
        df[c] = vals[:, j]
        if j == 2:
            df["other_int"] = np.arange(n, dtype=np.int64)
    df["note"] = ["x" if i % 3 else None for i in range(n)]
    if index is not None:
        df.index = index
    return df


def fuzz_frame(seed: int, n: int = 2500, tol: float = T) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    base = rng.choice([0.0, 1.0, 2.0, 5.0, 100.0, 3549.0, -3.0], n)
    vals = np.repeat(base[:, None], 7, axis=1)
    noise = rng.choice([1.0, -1.0, 0.5 * tol, -0.5 * tol, 0.9 * tol, -0.9 * tol,
                        2 * tol, -2 * tol, 0.25, -0.25], (n, 7))
    perturb = (rng.random((n, 7)) < 0.25) & (rng.random(n) >= 0.6)[:, None]
    vals = np.where(perturb, vals + noise, vals)
    vals[rng.random((n, 7)) > 0.85] = np.nan
    vals[(vals == 0) & (rng.random((n, 7)) < 0.3)] = -0.0
    return frame(vals)


INDEXES = {
    "range": None,
    "shuffled": pd.Index(np.random.default_rng(1).permutation(len(CRAFTED)) * 7 + 3),
    "strings": pd.Index([f"r{i}" for i in range(len(CRAFTED))]),
    "duplicates": pd.Index([i // 2 for i in range(len(CRAFTED))]),
}
TOLS = [T, 0.0, 0.5, 2.0, INF]


def check_collapse(mod, df: pd.DataFrame, level: str = "10km", **kw) -> None:
    assert_same_outcome(lambda: mod.collapse_population_totals(df.copy(), level, **kw),
                        lambda: ref.collapse_population_totals(df.copy(), level, **kw),
                        f"collapse {level} {kw}")


def odd_dtype_frames() -> dict[str, pd.DataFrame]:
    """Frames whose population columns are not all float64 (full per-row fallback)."""
    p = _pop_cols("10km")
    return {
        "int64": pd.DataFrame({p[0]: [100, 300, 7], p[1]: [100, 500, 7]}),
        "Int64": pd.DataFrame({p[0]: pd.array([1, None, 3, 3], dtype="Int64"),
                               p[1]: pd.array([1, 2, None, 3], dtype="Int64")}),
        "mixed_int_float": pd.DataFrame({p[0]: [5, 6, 7], p[1]: [5.0, 6.5, N]}),
        "bool": pd.DataFrame({p[0]: [True, False], p[1]: [True, True]}),
        # strings are coerced to float64 by to_numeric, so this one takes the fast path
        "strings": pd.DataFrame({p[0]: ["12", "12", "x", None], p[1]: ["12", "13", "4", "4"]}),
    }


def run_collapse_suite(mod) -> None:
    """Everything the collapse mutants are checked against (also run unmutated)."""
    for tol in TOLS:
        check_collapse(mod, frame(CRAFTED_ROWS), tol=tol)
    check_collapse(mod, frame(CRAFTED_ROWS), tol=-1.0)
    check_collapse(mod, frame(CRAFTED_ROWS), tol=N)
    for odd in odd_dtype_frames().values():
        check_collapse(mod, odd)


@pytest.mark.parametrize("index", list(INDEXES), ids=list(INDEXES))
@pytest.mark.parametrize("tol", TOLS)
def test_collapse_crafted_rows(index, tol):
    check_collapse(new, frame(CRAFTED_ROWS, index=INDEXES[index]), tol=tol)


@pytest.mark.parametrize("seed", range(6))
@pytest.mark.parametrize("tol", [T, 0.5])
def test_collapse_fuzz(seed, tol):
    check_collapse(new, fuzz_frame(seed, tol=tol), tol=tol)


@pytest.mark.parametrize("tol", [-1.0, N, None, "0.5"])
def test_collapse_unusual_tol_falls_back(tol):
    # negative / NaN tol: every value is its own group; None / str: TypeError parity
    check_collapse(new, frame(CRAFTED_ROWS), tol=tol)


@pytest.mark.parametrize("name", list(odd_dtype_frames()))
def test_collapse_non_float64_columns(name):
    check_collapse(new, odd_dtype_frames()[name])


@pytest.mark.parametrize("level", ["10km", "1km", "100m"])
def test_collapse_levels_and_verbose_flag(level):
    df = frame(CRAFTED_ROWS, level=level)
    check_collapse(new, df, level=level)
    check_collapse(new, df, level=level, verbose=False)


def test_collapse_empty_and_error_parity():
    check_collapse(new, frame(np.empty((0, 7))))
    check_collapse(new, pd.DataFrame({"OTHER": [1.0, 2.0]}))          # no pop column
    one = pd.DataFrame({_pop_cols("10km")[0]: [N, 3.0]})
    check_collapse(new, one)


def test_fast_path_classification_is_pinned():
    n_non_null, fast, consensus = new._fast_consensus(CRAFTED_ROWS)
    assert n_non_null.tolist() == [int((~np.isnan(r)).sum()) for r in CRAFTED_ROWS]
    bad = [i for i in range(len(CRAFTED)) if fast[i] != CRAFTED_FAST[i]]
    assert not bad, f"fast-path classification changed for crafted rows {bad}"
    assert np.isnan(consensus[~fast]).all()
    # a realistic block (unanimous rows, some all-null) is entirely fast or null
    real_like = np.repeat(np.array([[3.0] * 7, [N] * 7, [12.0] * 7]), 1000, axis=0)
    nn, f, _ = new._fast_consensus(real_like)
    assert (f | (nn == 0)).all()


def test_fast_path_handles_real_like_rows_without_per_row_loop(monkeypatch):
    """Unanimous rows must not reach the per-row loop (values.iloc) at all."""
    calls = []
    orig = pd.DataFrame.iloc

    class Spy:
        def __get__(self, obj, objtype=None):
            if obj is not None and list(obj.columns) == _pop_cols("10km"):
                calls.append(1)
            return orig.__get__(obj, objtype)

    vals = np.repeat(np.array([[3.0] * 7, [N] * 7, [12.0, N, 12.0, 12.0, N, N, N]]), 50, axis=0)
    monkeypatch.setattr(pd.DataFrame, "iloc", Spy())
    new.collapse_population_totals(frame(vals), "10km", verbose=False)
    assert calls == []
    ref.collapse_population_totals(frame(vals), "10km", verbose=False)
    assert len(calls) == len(vals)        # the spy does see the reference loop


# ================================================================== parent IDs

def _valid_ids(rng, n: int) -> list[str]:
    out = []
    for _ in range(n):
        res = int(rng.choice([100, 1000, 10000]))
        nn_ = int(rng.integers(0, 3_600_000))
        ee = int(rng.integers(0, 4_700_000))
        if rng.random() < 0.7:
            nn_, ee = (nn_ // res) * res, (ee // res) * res
        n_s = str(nn_).zfill(int(rng.integers(1, 10))) if rng.random() < 0.1 else str(nn_)
        out.append(f"CRS3035RES{res}mN{n_s}E{ee}")
    return out


EDGE_IDS = [
    " CRS3035RES100mN2689400E4337600",
    "CRS3035RES100mN2689400E4337600 \n",
    "\tCRS3035RES100mN2689400E4337600",
    "CRS3035RES100mN1E2\n",
    "CRS3035RES100mN2689400E+4337600",
    "CRS3035RES100mN2689400E-4337600",
    "CRS3035RES100mN2689400E-5",
    "CRS3035RES100mN2689400E-+5",                 # no match -> None
    "CRS3035RES100mN٢٦٨E٤٣٣",   # Arabic-Indic digits parse
    "CRS3035RES100mN２６８９E１２",   # fullwidth digits parse
    "CRS3035RES100mN" + "9" * 25 + "E1",          # beyond int64
    "CRS3035RES100mN1E" + "9" * 19,
    "CRS3035RES100mN999999999999999999E999999999999999999",   # 18 digits: bulk
    "",
    "CRS3035RES100mN1E2x",
    "crs3035res100mN1E2",
    "CRS3035RES100mN-1E2",
    "CRS3035RES0mN0E0",
    "CRS3035RES100mN0000000E0000000",
    np.str_("CRS3035RES100mN2689400E4337600"),
]
NON_STR = [None, N, 42, 3.5, b"CRS3035RES100mN1E2", pd.NA, Decimal("1")]
TARGETS = [1_000, 10_000]


def id_columns() -> dict[str, tuple[pd.Series, bool]]:
    """name -> (column, whether the bulk path must be used)."""
    rng = np.random.default_rng(7)
    valid = _valid_ids(rng, 3000)
    mixed = valid[:200] + EDGE_IDS
    rng.shuffle(mixed)
    idx = pd.Index(rng.permutation(len(mixed)) * 3 + 1)
    return {
        "canonical": (pd.Series(valid, name="GITTER_ID_100m"), True),
        "edge_strings": (pd.Series(mixed, index=idx, name="GITTER_ID_100m"), True),
        "dup_index": (pd.Series(valid[:50], index=[0] * 50, name="g"), True),
        "non_str": (pd.Series(valid[:100] + NON_STR, dtype=object), False),
        "all_none": (pd.Series([None] * 5, dtype=object), False),
        "empty": (pd.Series([], dtype=object), False),
        "categorical": (pd.Series(valid[:20], dtype="category"), False),
        "string_dtype": (pd.Series(valid[:20], dtype="string"), False),
        "float_nan": (pd.Series([N, N]), False),
    }


def _apply_ref(col, t):
    return col.apply(lambda x: ref.parent_gitter_id(x, t))


@pytest.mark.parametrize("name", list(id_columns()))
@pytest.mark.parametrize("t", TARGETS + [1, 7, 100, 100_000, 1000.0, np.int64(1000), True])
def test_parent_ids_match_reference(name, t):
    col, bulk = id_columns()[name]
    ids = new._ParentIds(col)
    assert (ids.bulk is not None) == bulk, "bulk path not taken as expected"
    assert_same_outcome(lambda: ids.parent(t), lambda: _apply_ref(col, t), f"{name} t={t!r}")


@pytest.mark.parametrize("t", [0, -1000])
def test_parent_ids_degenerate_targets(t):
    col, _ = id_columns()["edge_strings"]
    assert_same_outcome(lambda: new._ParentIds(col).parent(t), lambda: _apply_ref(col, t), f"t={t}")


def test_parent_gitter_id_itself_is_unchanged():
    import inspect
    assert inspect.getsource(new.parent_gitter_id) == inspect.getsource(ref.parent_gitter_id)
    assert new._ID_RE.pattern == ref._ID_RE.pattern


def _level_frames():
    rng = np.random.default_rng(3)
    out = {}
    ids100 = _valid_ids(rng, 400) + EDGE_IDS
    out["100m"] = pd.DataFrame({"GITTER_ID_100m": ids100, "v": np.arange(len(ids100), dtype=float)})
    ids1 = [f"CRS3035RES1000mN{int(n) * 1000}E{int(e) * 1000}"
            for n, e in rng.integers(2600, 3600, (300, 2))] + EDGE_IDS
    out["1km"] = pd.DataFrame({"GITTER_ID_1km": ids1, "v": np.arange(len(ids1), dtype=float)})
    pre = out["100m"].copy()
    pre["GITTER_ID_1km"] = "given"
    out["100m_has_1km"] = pre
    return out


@pytest.mark.parametrize("name", ["100m", "1km", "100m_has_1km"])
def test_add_parent_ids_for_level_matches_reference(name):
    df = _level_frames()[name]
    level = name.split("_")[0]
    a, b = df.copy(), df.copy()
    assert_same_outcome(lambda: new.add_parent_ids_for_level(a, level),
                        lambda: ref.add_parent_ids_for_level(b, level), name)


def test_parent_id_error_parity_leaves_frame_untouched():
    bad = "CRS3035RES100mN2689400E+-5"                    # int("+-5") raises in the original
    df = pd.DataFrame({"GITTER_ID_100m": _valid_ids(np.random.default_rng(0), 30) + [bad, bad]})
    a, b = df.copy(), df.copy()
    assert_same_outcome(lambda: new.add_parent_ids_for_level(a, "100m"),
                        lambda: ref.add_parent_ids_for_level(b, "100m"), "error parity")
    assert_bitwise_equal(a, b, "frame after the error")
    assert list(a.columns) == ["GITTER_ID_100m"]


def test_parent_ids_real_shape_is_bulk_only():
    col = pd.Series(_valid_ids(np.random.default_rng(11), 500))
    ids = new._ParentIds(col)
    assert ids.bulk is not None and ids.bulk[1].all()   # every value parsed in bulk


# ================================================================== adjustment

def adjust_case(index_kind: str = "shuffled"):
    rng = np.random.default_rng(5)
    keys = [f"P{i}" for i in range(12)]
    parent = pd.DataFrame({
        "GITTER_ID_1km": keys + ["P3", None, "P_only_parent"],
        "POP_TOTAL_1km": [100.0, 50.0, 0.0, 30.0, N, 7.0, 12.0, 0.0, 5.0, 80.0, 1.0, 2.0,
                          10.0, 99.0, 3.0],
        "extra": np.arange(15),
    })
    n = 300
    child_keys = rng.choice(keys + ["P_missing", None], n).tolist()
    pop = rng.integers(0, 20, n).astype(float)
    pop[rng.random(n) < 0.1] = N
    pop[[i for i, k in enumerate(child_keys) if k == "P7"]] = 0.0      # 0/0 -> NaN -> 1
    pop[[i for i, k in enumerate(child_keys) if k == "P2"]] = 0.0      # x/0 -> inf stays
    child = pd.DataFrame({
        "GITTER_ID_100m": [f"c{i}" for i in range(n)],
        "GITTER_ID_1km": child_keys,
        "POP_TOTAL_100m": pop,
        "i64": np.arange(n, dtype=np.int64),
        "f32": np.linspace(0, 1, n, dtype=np.float32),
        "flag": rng.random(n) < 0.5,
        "obj": [None if i % 4 else "s" for i in range(n)],
    })
    if index_kind == "shuffled":
        child.index = pd.Index(rng.permutation(n) * 2 + 5)
    elif index_kind == "strings":
        child.index = pd.Index([f"k{i}" for i in range(n)])
    elif index_kind == "duplicates":
        child.index = pd.Index([i // 3 for i in range(n)])
    return child, parent


def _parquet_bytes(df: pd.DataFrame) -> bytes:
    buf = io.BytesIO()
    df.to_parquet(buf, index=False)
    return buf.getvalue()


def check_adjust(mod, child, parent, copy_flag: bool, child_has_id_col=True) -> None:
    c_new, c_ref = child.copy(), child.copy()
    p_new, p_ref = parent.copy(), parent.copy()
    args = ("100m", "1km", "POP_TOTAL_100m", "POP_TOTAL_1km")
    a = _run(lambda: mod.proportional_adjust_to_parent(c_new, p_new, *args, _copy=copy_flag))
    b = _run(lambda: ref.proportional_adjust_to_parent(c_ref, p_ref, *args))
    if a[0] != b[0]:
        raise OutcomeMismatch(f"adjust: new {a[0]} {a[1]} vs reference {b[0]} {b[1]}",
                              "crash" if a[0] == "raise" else "mismatch")
    if a[0] == "raise":
        if a[1] != b[1]:
            raise OutcomeMismatch(f"adjust: error {a[1]} != {b[1]}")
    else:
        assert_bitwise_equal(a[1], b[1], "adjust result")
        if a[1].attrs != b[1].attrs:
            raise OutcomeMismatch(f"adjust: attrs {a[1].attrs} != {b[1].attrs}")
        if _parquet_bytes(a[1]) != _parquet_bytes(b[1]):
            raise OutcomeMismatch("adjust: parquet bytes differ")
    if a[2] != b[2]:
        raise OutcomeMismatch(f"adjust: log {a[2]} != {b[2]}")
    assert_bitwise_equal(c_new, c_ref, "caller's child_df after the call")
    assert_bitwise_equal(p_new, p_ref, "caller's parent_df after the call")


def adjust_variants() -> dict[str, tuple[pd.DataFrame, pd.DataFrame]]:
    child, parent = adjust_case()
    out = {k: adjust_case(k) for k in ("range", "shuffled", "strings", "duplicates")}
    with_scale = child.copy()
    with_scale["scale"] = 2.0                            # merge would add suffixes
    out["has_scale_col"] = (with_scale, parent)
    with_attrs = child.copy()
    with_attrs.attrs = {"source": "test"}                # merge drops attrs, copy keeps
    out["has_attrs"] = (with_attrs, parent)
    named = child.copy()
    named.columns.name = "cols"
    out["columns_name"] = (named, parent)
    no_parent_col = child.drop(columns=["GITTER_ID_1km"])  # derived via _ParentIds
    no_parent_col["GITTER_ID_100m"] = [f"CRS3035RES100mN{i * 100}E{i * 300}"
                                       for i in range(len(child))]
    p2 = parent.copy()
    p2["GITTER_ID_1km"] = [f"CRS3035RES1000mN{i * 1000}E{i * 3000}" for i in range(len(p2))]
    out["derive_parent_col"] = (no_parent_col, p2)
    return out


@pytest.mark.parametrize("copy_flag", [False, True], ids=["narrow", "full"])
@pytest.mark.parametrize("name", list(adjust_variants()))
def test_adjust_matches_reference(name, copy_flag):
    child, parent = adjust_variants()[name]
    check_adjust(new, child, parent, copy_flag)


@pytest.mark.parametrize("copy_flag", [False, True], ids=["narrow", "full"])
def test_adjust_path_taken(copy_flag):
    """_copy=False really avoids the full copy; the default really is the old merge."""
    child, parent = adjust_case()
    c = child.copy()
    out = new.proportional_adjust_to_parent(c, parent, "100m", "1km", "POP_TOTAL_100m",
                                            "POP_TOTAL_1km", _copy=copy_flag)
    shared = np.shares_memory(out["i64"].to_numpy(), c["i64"].to_numpy())
    assert shared is (not copy_flag)
    assert new._narrow_merge_ok(c, "GITTER_ID_1km")
    for name in ("has_scale_col", "has_attrs", "columns_name"):
        assert not new._narrow_merge_ok(adjust_variants()[name][0], "GITTER_ID_1km")


# ================================================================== run_totals

def _write_merge_inputs(work: Path) -> None:
    rng = np.random.default_rng(21)
    k10 = [(n, e) for n in range(268, 271) for e in range(433, 436)]           # 9 x 10km
    rows10 = [f"CRS3035RES10000mN{n * 10000}E{e * 10000}" for n, e in k10] + [None]
    k1 = [(n * 10 + a, e * 10 + b) for n, e in k10 for a in range(0, 10, 3) for b in (1, 6)]
    rows1 = [f"CRS3035RES1000mN{n * 1000}E{e * 1000}" for n, e in k1]
    k100 = [(n * 10 + a, e * 10 + b) for n, e in k1 for a in (0, 4, 9) for b in (2, 7)]
    rows100 = [f"CRS3035RES100mN{n * 100}E{e * 100}" for n, e in k100]

    def pops(n, level, conflict_rate):
        base = rng.integers(0, 400, n).astype(float)
        vals = np.repeat(base[:, None], 7, axis=1)
        c = rng.random((n, 7)) < conflict_rate
        vals = np.where(c, vals + rng.choice([-2.0, -1.0, 1.0, 3.0], (n, 7)), vals)
        vals[rng.random(n) < 0.03] = np.nan
        return dict(zip(_pop_cols(level), vals.T))

    for level, ids in (("10km", rows10), ("1km", rows1), ("100m", rows100)):
        n = len(ids)
        df = pd.DataFrame({f"GITTER_ID_{level}": ids, **pops(n, level, 0.05),
                           "Topic_A": rng.integers(0, 9, n).astype(float),
                           "label": ["a" if i % 2 else None for i in range(n)]})
        df.to_parquet(work / names.work("merge", level), index=False)


class _Cfg:
    def __init__(self, work: Path):
        self.work_dir = work


def _sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def run_totals_both(mod, tmp_path: Path) -> None:
    roots = {}
    logs = {}
    for side, m in (("new", mod), ("ref", ref)):
        work = tmp_path / side / "work"
        work.mkdir(parents=True)
        _write_merge_inputs(work)
        with captured_log() as msgs:
            m.run_totals(_Cfg(work))
        roots[side] = work
        logs[side] = [s.replace(str(work), "<work>") for s in msgs]
    for level in ("10km", "1km", "100m"):
        name = names.work("totals", level)
        if _sha(roots["new"] / name) != _sha(roots["ref"] / name):
            raise OutcomeMismatch(f"run_totals: {name} differs")
    if logs["new"] != logs["ref"]:
        raise OutcomeMismatch(f"run_totals log differs: {logs['new']} != {logs['ref']}")


def test_run_totals_files_byte_identical(tmp_path):
    run_totals_both(new, tmp_path)


# ================================================================== path coverage

def _executed(module, fn) -> set[int]:
    tracer = trace.Trace(count=1, trace=0)
    try:
        tracer.runfunc(fn)
    except Exception:  # noqa: BLE001
        pass
    target = str(Path(module.__file__).resolve())
    return {ln for (f, ln), c in tracer.results().counts.items()
            if c and str(Path(f).resolve()) == target}


def _assert_markers(module, fn, markers: dict[str, int]) -> None:
    src = Path(module.__file__).read_text().splitlines()
    executed = _executed(module, fn)
    for marker, need in markers.items():
        lines = [i + 1 for i, s in enumerate(src) if s.strip() == marker]
        assert lines, f"marker not found: {marker}"
        assert sum(ln in executed for ln in lines) >= need, f"not reached: {marker}"


def _all_fixtures(mod):
    def go():
        run_collapse_suite(mod) if mod is new else [
            mod.collapse_population_totals(frame(CRAFTED_ROWS), "10km", tol=t) for t in TOLS]
        for col, _ in id_columns().values():
            for t in TARGETS:
                try:
                    if mod is new:
                        new._ParentIds(col).parent(t)
                    else:
                        col.apply(lambda x: ref.parent_gitter_id(x, t))
                except Exception:  # noqa: BLE001
                    pass
        for child, parent in adjust_variants().values():
            kw = {"_copy": False} if mod is new else {}
            try:
                mod.proportional_adjust_to_parent(child.copy(), parent.copy(), "100m", "1km",
                                                  "POP_TOTAL_100m", "POP_TOTAL_1km", **kw)
            except Exception:  # noqa: BLE001
                pass
    return go


def test_fixtures_reach_every_reference_path():
    _assert_markers(ref, _all_fixtures(ref), {
        "return np.nan, 0, 0, False, {}": 1,
        "placed = True": 1,
        'groups.append({"idxs": [col_name], "vals": [val], "rep": float(val)})': 1,
        'winners.sort(key=lambda g: abs(g["rep"] - row_median))': 1,
        "return None": 2,                          # non-str AND no regex match
        "e = int(e_str)": 1,
        'df[parent_id] = df[child_id].apply(lambda x: parent_gitter_id(x, tgt))': 1,
    })


def test_fixtures_reach_every_new_path():
    _assert_markers(new, _all_fixtures(new), {
        "consensus[sel] = np.median(packed, axis=1)": 1,     # fast path
        "cons_vals[i] = v": 1,                               # per-row loop
        "slow_rows = np.arange(n)": 1,                       # full fallback
        "out[ok] = joined.to_numpy(zero_copy_only=False)": 1,
        "out[i] = parent_gitter_id(values[i], t)": 1,
        "return self.col.apply(lambda x: parent_gitter_id(x, target_res))": 1,
        'child_df["scale"] = keyed["scale"]': 1,             # narrow merge
        "child_df = child_df.merge(": 1,                     # full merge fallback
    })


# ================================================================== mutants

def mutant(replacements: list[tuple[str, str]]) -> types.ModuleType:
    src = Path(new.__file__).read_text()
    for old, rep in replacements:
        assert src.count(old) == 1, f"mutation anchor not unique/found: {old!r}"
        src = src.replace(old, rep)
    name = "ingest_totals_mutant"
    mod = types.ModuleType(name)
    mod.__file__ = new.__file__
    sys.modules[name] = mod
    try:
        exec(compile(src, name, "exec"), mod.__dict__)
    finally:
        sys.modules.pop(name, None)
    return mod


def _collapse_check(mod):
    run_collapse_suite(mod)


def _parent_check(mod):
    for name, (col, _) in id_columns().items():
        for t in TARGETS:
            assert_same_outcome(lambda: mod._ParentIds(col).parent(t),
                                lambda: _apply_ref(col, t), f"{name} {t}")


def _adjust_check(mod):
    for child, parent in adjust_variants().values():
        check_adjust(mod, child, parent, copy_flag=False)


MUTANTS = {
    # --- consensus fast path
    "C1_tol_equality_instead_of_bits": ([(
        "same_bits = np.all(nan | (bits == bits[rows, first][:, None]), axis=1)",
        "same_bits = np.all(nan | (np.abs(arr - arr[rows, first][:, None]) <= 1e-6), axis=1)",
    )], _collapse_check, "mismatch"),
    "C2_no_magnitude_guard": ([(
        "fast = (n_non_null > 0) & same_bits & (np.abs(arr[rows, first]) <= _FAST_ABS_MAX)",
        "fast = (n_non_null > 0) & same_bits",
    )], _collapse_check, "mismatch"),
    "C3_first_value_instead_of_median": ([(
        "consensus[sel] = np.median(packed, axis=1)",
        "consensus[sel] = packed[:, 0]",
    )], _collapse_check, "mismatch"),
    "C4_results_scattered_reversed": ([(
        "consensus[sel] = np.median(packed, axis=1)",
        "consensus[sel] = np.median(packed, axis=1)[::-1]",
    )], _collapse_check, "mismatch"),
    "C5_total_is_column_count": ([(
        "cons_total_non_na[fast] = n_non_null[fast]",
        "cons_total_non_na[fast] = values.shape[1]",
    )], _collapse_check, "mismatch"),
    "C6_single_value_rows_skip_slow_path": ([(
        "slow_rows = np.flatnonzero((n_non_null > 0) & ~fast)",
        "slow_rows = np.flatnonzero((n_non_null > 1) & ~fast)",
    )], _collapse_check, "mismatch"),
    "C7_dtype_guard_dropped": ([(
        "    if tol_ok and all_float64:",
        "    if tol_ok:",
    )], _collapse_check, "crash"),
    # --- parent IDs
    "P1_signed_E_truncated": ([
        ("E(?P<e>[0-9]{1,18})$", "E(?P<e>-?[0-9]{1,18})$"),
        ("pc.cast(pa.array((e // t) * t), pa.string()),",
         "pc.cast(pa.array(np.sign(e) * (np.abs(e) // t) * t), pa.string()),"),
    ], _parent_check, "mismatch"),
    "P2_unparseable_become_nan": ([
        ("out = np.empty(len(values), dtype=object)",
         "out = np.full(len(values), np.nan, dtype=object)"),
        ("for i in np.flatnonzero(~ok):", "for i in np.flatnonzero(~ok)[:0]:"),
    ], _parent_check, "mismatch"),
    "P3_unbounded_digits": ([(
        "mN(?P<n>[0-9]{1,18})E(?P<e>[0-9]{1,18})$", "mN(?P<n>[0-9]+)E(?P<e>[0-9]+)$",
    )], _parent_check, "crash"),
    "P4_target_ignored": ([("        t = target_res\n", "        t = 1_000\n")],
                          _parent_check, "mismatch"),
    "P5_bulk_results_reversed": ([(
        "out[ok] = joined.to_numpy(zero_copy_only=False)",
        "out[ok] = joined.to_numpy(zero_copy_only=False)[::-1]",
    )], _parent_check, "mismatch"),
    # --- adjustment
    "A1_scale_column_guard_dropped": ([('        "scale" not in cols\n        and ', "        ")],
                                      _adjust_check, "mismatch"),
    "A2_attrs_guard_dropped": ([("        and not child_df.attrs\n", "")],
                               _adjust_check, "mismatch"),
    "A5_columns_name_guard_dropped": ([("        and cols.name is None\n", "")],
                                      _adjust_check, "mismatch"),
    "A3_mutates_caller_frame": ([("        child_df = child_df.copy(deep=False)\n", "")],
                                _adjust_check, "mismatch"),
    "A4_scale_assigned_by_position_after_sort": ([(
        'child_df["scale"] = keyed["scale"]',
        'child_df["scale"] = keyed.sort_values(parent_col)["scale"].to_numpy()',
    )], _adjust_check, "mismatch"),
}


def test_unmutated_code_passes_every_mutant_check():
    for check in {id(c): c for _, c, _ in MUTANTS.values()}.values():
        check(new)


@pytest.mark.parametrize("name", list(MUTANTS))
def test_mutant_is_detected(name):
    replacements, check, kind = MUTANTS[name]
    mod = mutant(replacements)
    with pytest.raises((BitwiseMismatch, OutcomeMismatch)) as exc:
        check(mod)
    got = getattr(exc.value, "kind", "mismatch")
    assert got == kind, f"{name}: detected as {got}, declared {kind}: {exc.value}"


def test_run_totals_mutant_is_detected(tmp_path):
    """End-to-end: a narrow-merge bug must show up in the written files."""
    replacements, _, _ = MUTANTS["A4_scale_assigned_by_position_after_sort"]
    with pytest.raises(OutcomeMismatch, match="differs"):
        run_totals_both(mutant(replacements), tmp_path)


# ================================================================== real data (opt-in)

GOLDEN = os.environ.get("CLEANCENSUS_GOLDEN_DATA")


@pytest.mark.skipif(not GOLDEN, reason="set CLEANCENSUS_GOLDEN_DATA=<data dir> to run")
def test_real_data_slice_run_totals_identical(tmp_path):
    """Golden 10km + 1km merge files in full and the first 150k 100m rows."""
    src = Path(GOLDEN) / "work"
    shas = {}
    for side, m in (("new", new), ("ref", ref)):
        work = tmp_path / side
        work.mkdir()
        for level in ("10km", "1km"):
            (work / names.work("merge", level)).symlink_to(src / names.work("merge", level))
        pd.read_parquet(src / names.work("merge", "100m")).iloc[:150_000].to_parquet(
            work / names.work("merge", "100m"), index=False)
        m.run_totals(_Cfg(work))
        shas[side] = [_sha(work / names.work("totals", lv)) for lv in ("10km", "1km", "100m")]
    assert shas["new"] == shas["ref"]
