"""Equivalence of the parallel merge stage with main's implementation.

Two frozen verbatim references, both pinned in test_reference_copies.py:

  * main at bab5899 (tests/reference/z22_main.py, tests/reference/destatis_csv_main.py):
    the ground truth. The ``test_base_*`` tests compare the packed z22 builder with it
    directly, so a regression shared with the first PR commits cannot hide;
  * the z22 builder as of PR commit 5615909 (tests/reference/z22_5615909.py), the
    int64-code rewrite that fixed the 100 m OOM. The remaining z22 tests compare the
    later optimisations (prefetch, threads) with it, including errors and log lines.

Comparisons are bitwise (tests/_bitwise.py).

What makes these tests meaningful:
  * synthetic z22 directories and Destatis ZIPs that reach every path of the reference
    (missing feature files, string-valued values, duplicate cells, no files at all,
    missing / unreadable ZIPs, suppressed values, int-only tables, unsorted keys) and
    of the new code (threaded and serial prefetch, pooled and in-process ZIP reads,
    one-shot outer join and the merge-chain fallback), checked with ``trace``;
  * invariance over thread / process counts, with injected read delays so that files
    finish out of order;
  * realistic bug variants (mutants) that must be detected with their declared kind,
    while the unmutated code passes the very same checks.
"""
from __future__ import annotations

import hashlib
import io
import logging
import os
import sys
import threading
import time
import trace
import types
import zipfile
from contextlib import contextmanager
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
import pytest

import cleancensus.destatis_csv as dnew
import cleancensus.z22 as znew
from cleancensus import names
from cleancensus.ages_stage import make_infr_bins
from cleancensus.config import load_config
from cleancensus.ingest_totals import collapse_population_totals
from tests._bitwise import BitwiseMismatch, assert_bitwise_equal
from tests.reference import destatis_csv_main as dref
from tests.reference import z22_5615909 as zref
from tests.reference import z22_main as zbase
from tests.test_destatis_csv import FINE_AGES_ZIP, write_fine_ages

FEATURES = list(znew.FEATURE_MAP)
assert FEATURES == list(zref.FEATURE_MAP) == list(zbase.FEATURE_MAP)


# ============================================================== outcome comparison

class OutcomeMismatch(AssertionError):
    def __init__(self, msg: str, kind: str = "mismatch"):
        super().__init__(msg)
        self.kind = kind            # "crash": only the new side raised


@contextmanager
def captured_log(*names_):
    msgs: dict[str, list[str]] = {n: [] for n in names_}
    handlers = []
    for n in names_:
        lg = logging.getLogger(f"cleancensus.{n}")
        h = logging.Handler(level=logging.DEBUG)
        h.emit = (lambda r, n=n: msgs[n].append(r.getMessage()))
        handlers.append((lg, h, lg.level))
        lg.setLevel(logging.DEBUG)
        lg.addHandler(h)
    try:
        yield msgs
    finally:
        for lg, h, old in handlers:
            lg.removeHandler(h)
            lg.setLevel(old)


def _run(fn, loggers=("merge", "destatis")):
    with captured_log(*loggers) as msgs:
        try:
            return ("ok", fn(), msgs)
        except Exception as exc:  # noqa: BLE001 - error parity is part of the contract
            return ("raise", (type(exc), str(exc)), msgs)


def _compare(a, b, label):
    if a[0] != b[0]:
        raise OutcomeMismatch(f"{label}: new {a[0]} {a[1] if a[0] == 'raise' else ''} vs "
                              f"reference {b[0]} {b[1] if b[0] == 'raise' else ''}",
                              "crash" if a[0] == "raise" else "mismatch")
    if a[0] == "raise":
        if a[1] != b[1]:
            raise OutcomeMismatch(f"{label}: error {a[1]} != {b[1]}")
    elif not (a[1] is None and b[1] is None):
        assert_bitwise_equal(a[1], b[1], label)
    if a[2] != b[2]:
        raise OutcomeMismatch(f"{label}: log {a[2]} != {b[2]}")


def assert_same_outcome(new_fn, ref_fn, label):
    _compare(_run(new_fn), _run(ref_fn), label)


@contextmanager
def workers(n_proc: int, n_threads: int | None = None, mod=znew):
    old_env = os.environ.get("CLEANCENSUS_MAX_WORKERS")
    old_threads = mod._READ_THREADS
    os.environ["CLEANCENSUS_MAX_WORKERS"] = str(n_proc)
    mod._READ_THREADS = n_threads if n_threads is not None else n_proc
    try:
        yield
    finally:
        mod._READ_THREADS = old_threads
        if old_env is None:
            os.environ.pop("CLEANCENSUS_MAX_WORKERS", None)
        else:
            os.environ["CLEANCENSUS_MAX_WORKERS"] = old_env


@contextmanager
def read_delays():
    """Make every other parquet read slow, so threaded reads finish out of order."""
    orig = pq.read_table

    def slow(path, *a, **kw):
        stem = Path(str(path)).stem
        if FEATURES.index(_feature_of(stem)) % 2 == 0:
            time.sleep(0.03)
        return orig(path, *a, **kw)

    pq.read_table = slow
    try:
        yield
    finally:
        pq.read_table = orig


def _feature_of(stem: str):
    feat, cat = stem.rsplit("_", 1)
    return (feat, int(cat))


# ================================================================== _unique_codes

def _int_arrays():
    rng = np.random.default_rng(0)
    big = rng.integers(0, 2 ** 62, 5000)
    yield "empty", np.array([], dtype=np.int64)
    yield "single", np.array([7], dtype=np.int64)
    yield "sorted_unique", np.arange(1000, dtype=np.int64) * 3
    yield "reversed", np.arange(1000, dtype=np.int64)[::-1].copy()
    yield "dups", rng.integers(0, 50, 2000)
    yield "random", big
    yield "negatives_extremes", np.array([0, -1, 2 ** 63 - 1, -(2 ** 63), 5, 5, -1], dtype=np.int64)
    yield "cell_codes", znew._cell_codes(rng.integers(4_000_000, 4_700_000, 3000),
                                         rng.integers(2_600_000, 3_600_000, 3000))
    yield "strided_view", big[::3]


@pytest.mark.parametrize("name,arr", list(_int_arrays()), ids=[n for n, _ in _int_arrays()])
def test_unique_codes_equals_np_unique(name, arr):
    before = arr.copy()
    assert_bitwise_equal(znew._unique_codes(arr), np.unique(arr), name)
    assert_bitwise_equal(arr, before, "input untouched")


# ================================================================== _ordered_prefetch

@pytest.mark.parametrize("max_workers,window", [(1, 1), (2, 2), (3, 6), (8, 16), (4, 1)])
def test_prefetch_preserves_order(max_workers, window):
    rng = np.random.default_rng(max_workers)
    delays = rng.random(40) * 0.004

    def fn(i):
        time.sleep(delays[i])
        return i * i

    assert list(znew._ordered_prefetch(fn, range(40), max_workers, window)) == [i * i for i in range(40)]


def test_prefetch_raises_first_failure_in_input_order():
    def fn(i):
        if i == 3:
            time.sleep(0.05)
            raise KeyError("three")
        if i == 5:
            raise ValueError("five")          # finishes first, but comes later in order
        return i

    got = []
    with pytest.raises(KeyError, match="three"):
        for r in znew._ordered_prefetch(fn, range(10), 4, 8):
            got.append(r)
    assert got == [0, 1, 2]


def test_prefetch_is_bounded_and_stops_on_early_exit():
    lock = threading.Lock()
    state = {"started": 0, "consumed": 0, "max_ahead": 0}

    def fn(i):
        with lock:
            state["started"] += 1
            state["max_ahead"] = max(state["max_ahead"], state["started"] - state["consumed"])
        time.sleep(0.002)
        return i

    gen = znew._ordered_prefetch(fn, range(200), 4, 6)
    for _ in range(10):
        next(gen)
        with lock:
            state["consumed"] += 1
    gen.close()
    assert state["max_ahead"] <= 6 + 1
    assert state["started"] <= 10 + 6 + 1          # nothing runs on after close


def test_prefetch_serial_path_runs_in_caller_thread():
    me = threading.current_thread()
    assert all(t is me for t in znew._ordered_prefetch(lambda i: threading.current_thread(),
                                                        range(5), 1, 4))


# ================================================================== build_merged_table

GRID = [(4005000 + 10000 * i, 2655000 + 10000 * j) for i in range(10) for j in range(8)]
PRESENT = [0, 1, 3, 4, 7, 9, 12, 20, 33, 50, 80, 120]          # indices into FEATURES


def _write_feature(path: Path, cells, values):
    xs = np.array([c[0] for c in cells], dtype=np.int64)
    ys = np.array([c[1] for c in cells], dtype=np.int64)
    pq.write_table(pa.table({"x": xs, "y": ys, "value": values}), path)


def make_z22_dir(root: Path, variant: str = "ok") -> Path:
    rng = np.random.default_rng(42)
    root.mkdir(parents=True, exist_ok=True)
    interior_extra = (4005000 + 10000 * 4 + 5000, 2655000 + 10000 * 3)   # only in the last file
    for n, fi in enumerate(PRESENT):
        feat, cat = FEATURES[fi]
        cells = [c for c in GRID if rng.random() < 0.75]
        rng.shuffle(cells)
        if n == len(PRESENT) - 1:
            cells = cells[:20] + [interior_extra]
        if n == 2:                                   # string values like the real 100m family_type_*
            vals = pa.array([str(int(v)) for v in rng.integers(0, 500, len(cells) - 2)] + ["x", None])
        elif n == 3:
            v = rng.random(len(cells)) * 100
            v[::5] = np.nan
            vals = pa.array(v)
        else:
            vals = pa.array(rng.integers(0, 1000, len(cells)), type=pa.int64())
        if variant == "dup" and n in (5, 8):
            cells = cells + [cells[0]]
            vals = pa.concat_arrays([vals, vals.slice(0, 1)])
        _write_feature(root / f"{feat}_{cat}.parquet", cells, vals)
    return root


def build_both(mod, src: Path):
    assert_same_outcome(lambda: mod.build_merged_table("10km", src),
                        lambda: zref.build_merged_table("10km", src), f"build {src.name}")


@pytest.mark.parametrize("n_proc,n_threads", [(1, 1), (2, 2), (3, 8), (8, 8)])
def test_build_matches_reference(tmp_path, n_proc, n_threads):
    src = make_z22_dir(tmp_path / "z22")
    with workers(n_proc, n_threads), read_delays():
        build_both(znew, src)


@pytest.mark.parametrize("n_proc", [1, 4])
def test_build_duplicate_and_empty_error_parity(tmp_path, n_proc):
    dup = make_z22_dir(tmp_path / "dup", "dup")
    empty = tmp_path / "empty"
    empty.mkdir()
    with workers(n_proc), read_delays():
        build_both(znew, dup)          # the *first* file with duplicates is named
        build_both(znew, empty)


def test_build_handles_real_like_scale(tmp_path):
    """Many files over a larger grid (more than one prefetch window)."""
    rng = np.random.default_rng(1)
    grid = [(1005000 + 10000 * i, 2005000 + 10000 * j) for i in range(60) for j in range(50)]
    src = tmp_path / "big"
    src.mkdir()
    for fi in range(0, 160, 4):
        feat, cat = FEATURES[fi]
        cells = [c for c in grid if rng.random() < 0.9]
        _write_feature(src / f"{feat}_{cat}.parquet", cells,
                       pa.array(rng.integers(0, 99, len(cells)), type=pa.int64()))
    with workers(6):
        build_both(znew, src)


# ======================================================= z22 builder vs bab5899

def _base_build(src: Path):
    return zbase.build_merged_table("10km", src)


@pytest.mark.parametrize("n_proc,n_threads", [(1, 1), (4, 8)])
def test_base_build_matches_bab5899(tmp_path, n_proc, n_threads):
    """The packed builder against main's original string-keyed builder, directly."""
    src = make_z22_dir(tmp_path / "z22")
    expected = _base_build(src)
    with workers(n_proc, n_threads), read_delays():
        got = znew.build_merged_table("10km", src)
    assert_bitwise_equal(got, expected, "build vs bab5899")


def test_base_build_matches_bab5899_at_scale(tmp_path):
    rng = np.random.default_rng(5)
    grid = [(1005000 + 10000 * i, 2005000 + 10000 * j) for i in range(30) for j in range(20)]
    src = tmp_path / "big"
    src.mkdir()
    for fi in range(0, 160, 8):
        feat, cat = FEATURES[fi]
        cells = [c for c in grid if rng.random() < 0.9]
        _write_feature(src / f"{feat}_{cat}.parquet", cells,
                       pa.array(rng.integers(0, 99, len(cells)), type=pa.int64()))
    expected = _base_build(src)
    with workers(6):
        assert_bitwise_equal(znew.build_merged_table("10km", src), expected, "scale")


CELLS2 = [(4005000, 2655000), (4015000, 2655000)]    # two 10 km cells


DTYPE_CASES = {
    # the review's example: dense int64 keeps int64, sparse int64 becomes float64
    "int64_dense_and_sparse": {
        ("population", 0): (CELLS2, pa.array([7, 11], type=pa.int64())),
        ("citizens", 0): (CELLS2[:1], pa.array([4], type=pa.int64())),
    },
    # float32 keeps float32 in both cases (NaN fits); float64 stays float64
    "float32_dense_and_sparse": {
        ("population", 0): (CELLS2, pa.array([7.5, 11.25], type=pa.float32())),
        ("citizens", 0): (CELLS2[:1], pa.array([4.5], type=pa.float32())),
        ("foreigners", 0): (CELLS2, pa.array([1.5, 2.5], type=pa.float64())),
    },
    # string values (as in the real 100m family_type_*): digits -> int64, a bad cell
    # coerces to NaN -> float64
    "strings_dense": {
        ("population", 0): (CELLS2, pa.array(["7", "11"])),
        ("citizens", 0): (CELLS2, pa.array(["4", "x"])),
    },
}


def _dtype_dir(root: Path, case: str) -> Path:
    root.mkdir(parents=True)
    for (feat, cat), (cells, vals) in DTYPE_CASES[case].items():
        _write_feature(root / f"{feat}_{cat}.parquet", cells, vals)
    return root


@pytest.mark.parametrize("case", list(DTYPE_CASES))
def test_base_dense_and_sparse_dtypes_match_bab5899(tmp_path, case):
    """Review R1-08: a column that covers every row keeps its numeric dtype; pandas'
    missing-value promotion applies only when rows are missing."""
    src = _dtype_dir(tmp_path / case, case)
    expected = _base_build(src)
    for n in (1, 4):
        with workers(n):
            assert_bitwise_equal(znew.build_merged_table("10km", src), expected, case)


def test_intermediate_reference_misses_the_dense_dtype(tmp_path):
    """Why the base comparison exists: the 5615909 copy agrees with the old bug."""
    src = _dtype_dir(tmp_path / "d", "int64_dense_and_sparse")
    expected = _base_build(src)
    assert list(expected.dtypes.iloc[3:]) == [np.dtype("int64"), np.dtype("float64")]
    with pytest.raises(BitwiseMismatch):
        assert_bitwise_equal(zref.build_merged_table("10km", src), expected, "5615909")


def test_base_no_files_error_matches_bab5899(tmp_path):
    empty = tmp_path / "empty"
    empty.mkdir()
    with pytest.raises(FileNotFoundError) as base:
        _base_build(empty)
    with pytest.raises(FileNotFoundError) as got:
        znew.build_merged_table("10km", empty)
    assert str(got.value) == str(base.value)


# ================================================================== Destatis

POOL = ([f"CRS3035RES10000mN{2650000 + 10000 * j}E{4000000 + 10000 * i}"
         for i in range(9) for j in range(7)]
        + ["Z_last", "a_lower", "10_digits", "9_digits", "B_upper"])


def _csv(level: str, cols: list[str], keys: list[str], rng, suppress: bool, annot=False):
    head = [f"GITTER_ID_{level}", f"x_mp_{level}", f"y_mp_{level}"] + cols
    if annot:
        head.append("werterlaeuternde_Zeichen")
    lines = [";".join(head)]
    for k in keys:
        vals = [str(int(v)) for v in rng.integers(0, 900, len(cols))]
        if suppress and rng.random() < 0.2:
            vals[int(rng.integers(0, len(cols)))] = dnew._SUPPRESSED
        row = [k, "1", "2"] + vals + (["x"] if annot else [])
        lines.append(";".join(row))
    return "\n".join(lines) + "\n"


def make_destatis_dir(root: Path, levels=("10km",), variant: str = "ok") -> Path:
    """Fake ZIPs for part of the registry; others are missing on purpose."""
    rng = np.random.default_rng(7)
    root.mkdir(parents=True, exist_ok=True)
    tables = list(dnew.DESTATIS_TABLES)
    totals = list(dnew.DESTATIS_TOTALS_ONLY)
    chosen = tables[:5] + totals[1:8]
    for n, zip_name in enumerate(chosen):
        info = dnew.DESTATIS_TABLES.get(zip_name) or dnew.DESTATIS_TOTALS_ONLY[zip_name]
        with zipfile.ZipFile(root / zip_name, "w") as z:
            for level in levels:
                if n == 0:
                    keys = list(POOL)                    # covers the union -> int64 survives
                else:
                    keys = [k for k in POOL if rng.random() < 0.7]
                rng.shuffle(keys)
                if variant == "dupkey" and n == 3:
                    keys = keys + keys[:2]
                if variant == "nullkey" and n == 4:
                    keys = keys + [""]                   # empty id -> NaN key
                if "data_cols" in info:
                    cols = list(info["data_cols"])
                else:
                    cols = [info["insgesamt_col"], "Kategorie_A", "Kategorie_B"]
                    if n == 9:
                        cols = ["Kategorie_A"]           # insgesamt column missing -> read fails
                csv = _csv(level, cols, keys, rng, suppress=(n not in (0, 6)), annot=(n == 2))
                member = info["csv_names"][level] if n != 10 else f"wrong_member_{level}.csv"
                z.writestr(member, csv.encode("utf-8"))
    return root


def destatis_both(mod, src: Path, level="10km", **kw):
    assert_same_outcome(lambda: mod.merge_destatis_tables(level, src, **kw),
                        lambda: dref.merge_destatis_tables(level, src), f"destatis {src.name} {kw}")


@pytest.mark.parametrize("max_workers", [None, 1, 2, 5])
@pytest.mark.parametrize("variant", ["ok", "dupkey", "nullkey"])
def test_destatis_matches_reference(tmp_path, variant, max_workers):
    src = make_destatis_dir(tmp_path / variant, variant=variant)
    destatis_both(dnew, src, max_workers=max_workers)


def test_destatis_single_and_no_zip(tmp_path):
    one = tmp_path / "one"
    one.mkdir()
    zn = list(dnew.DESTATIS_TABLES)[1]
    info = dnew.DESTATIS_TABLES[zn]
    with zipfile.ZipFile(one / zn, "w") as z:
        z.writestr(info["csv_names"]["10km"],
                   _csv("10km", list(info["data_cols"]), POOL[::-1], np.random.default_rng(0), True))
    destatis_both(dnew, one, max_workers=3)          # one frame: returned as read (unsorted)
    none = tmp_path / "none"
    none.mkdir()
    destatis_both(dnew, none)                         # nothing found -> None


# ---------------------------------------------------------------- one-shot outer join

KEYS = POOL + ["ä_umlaut", "Ä", "z", "~tilde", " space", "CRS3035RES10000mN0E0"]


def random_frames(seed: int):
    rng = np.random.default_rng(seed)
    frames = []
    for f in range(int(rng.integers(2, 7))):
        full = rng.random() < 0.3
        keys = list(KEYS) if full else [k for k in KEYS if rng.random() < 0.6] or [KEYS[0]]
        rng.shuffle(keys)
        data = {"K": np.array(keys, dtype=object)}
        for c in range(int(rng.integers(1, 4))):
            if rng.random() < 0.5:
                data[f"f{f}_i{c}"] = rng.integers(-5, 10 ** 12, len(keys))
            else:
                v = rng.random(len(keys)) * 1e3
                v[rng.random(len(keys)) < 0.2] = np.nan
                data[f"f{f}_d{c}"] = v
        frames.append(pd.DataFrame(data))
    return frames


def chain(frames, key="K"):
    m = frames[0]
    for f in frames[1:]:
        m = m.merge(f, on=key, how="outer")
    return m


@pytest.mark.parametrize("seed", range(25))
def test_outer_join_matches_merge_chain(seed):
    frames = random_frames(seed)
    got = dnew._outer_join_on_key(frames, "K")
    assert got is not None, "guards rejected frames the readers can produce"
    assert_bitwise_equal(got, chain(frames), f"seed {seed}")


def test_outer_join_keeps_int64_only_when_covering_union():
    a = pd.DataFrame({"K": ["b", "a", "c"], "i": np.array([1, 2, 3])})
    b = pd.DataFrame({"K": ["c", "a"], "j": np.array([7, 8])})
    got = dnew._outer_join_on_key([a, b], "K")
    assert got.dtypes.to_dict() == {"K": object, "i": np.int64, "j": np.float64}
    assert_bitwise_equal(got, chain([a, b]))


def _guarded_cases():
    a = pd.DataFrame({"K": ["x", "y"], "v": [1.0, 2.0]})
    b = pd.DataFrame({"K": ["y", "z"], "w": [3.0, 4.0]})
    yield "one_frame", [a]
    yield "key_not_first", [a[["v", "K"]], b]
    yield "name_collision", [a, b.rename(columns={"w": "v"})]
    yield "bool_column", [a, b.assign(w=[True, False])]
    yield "object_column", [a, b.assign(w=["p", "q"])]
    yield "null_key", [a, pd.DataFrame({"K": ["y", None], "w": [3.0, 4.0]})]
    yield "non_str_key", [a, pd.DataFrame({"K": ["y", 5], "w": [3.0, 4.0]})]
    yield "duplicate_key", [a, pd.DataFrame({"K": ["y", "y"], "w": [3.0, 4.0]})]
    yield "empty_frame", [a, b.iloc[:0]]
    yield "int32_column", [a, b.assign(w=np.array([1, 2], dtype=np.int32))]


@pytest.mark.parametrize("name,frames", list(_guarded_cases()), ids=[n for n, _ in _guarded_cases()])
def test_outer_join_guards_fall_back(name, frames):
    assert dnew._outer_join_on_key(frames, "K") is None


# ================================================================== run_merge_z22

class _Cfg:
    def __init__(self, root: Path):
        self.inputs_dir = root / "data" / "inputs"
        self.work_dir = root / "data" / "work"
        self.destatis_raw_dir = root / "data" / "raw" / "destatis"
        self.destatis_dir = None    # [data] destatis_raw_dir is not set
        self.fine_age_groups = False


LEVEL_GRID = {
    "10km": [(4005000 + 10000 * i, 2655000 + 10000 * j) for i in range(4) for j in range(3)],
    "1km": [(4000500 + 1000 * i, 2650500 + 1000 * j) for i in range(9) for j in range(7)],
    "100m": [(4000050 + 100 * i, 2650050 + 100 * j) for i in range(12) for j in range(9)],
}


def make_pipeline_root(root: Path, with_destatis=True) -> _Cfg:
    rng = np.random.default_rng(3)
    cfg = _Cfg(root)
    cfg.inputs_dir.mkdir(parents=True)
    for level, grid in LEVEL_GRID.items():
        d = root / "data" / "raw" / "z22" / level
        d.mkdir(parents=True)
        for fi in PRESENT:
            feat, cat = FEATURES[fi]
            cells = [c for c in grid if rng.random() < 0.8]
            _write_feature(d / f"{feat}_{cat}.parquet", cells,
                           pa.array(rng.integers(0, 99, len(cells)), type=pa.int64()))
    if with_destatis:
        # real ids for the toy grid, so the left join has matches
        make_destatis_dir(cfg.destatis_raw_dir, levels=("10km", "1km", "100m"))
        _rewrite_destatis_keys(cfg.destatis_raw_dir)
    return cfg


def _rewrite_destatis_keys(d: Path):
    """Replace the generic pool keys with ids of the toy grid of each level."""
    ids = {lv: list(znew.make_gitter_ids(np.array([c[0] for c in g]), np.array([c[1] for c in g]), lv))
           for lv, g in LEVEL_GRID.items()}
    for zp in d.glob("*.zip"):
        with zipfile.ZipFile(zp) as z:
            members = {m: z.read(m).decode("utf-8") for m in z.namelist()}
        out = {}
        for m, text in members.items():
            lv = next((lv for lv in LEVEL_GRID if f"_{lv}-Gitter" in m), "10km")
            rows = text.splitlines()
            fixed = [rows[0]]
            for i, r in enumerate(rows[1:len(ids[lv]) + 1]):   # a prefix of the grid ids
                parts = r.split(";")
                parts[0] = ids[lv][i]
                fixed.append(";".join(parts))
            out[m] = "\n".join(fixed) + "\n"
        with zipfile.ZipFile(zp, "w") as z:
            for m, text in out.items():
                z.writestr(m, text.encode("utf-8"))


def _sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def run_merge_both(mod_z, mod_d, tmp_path: Path, with_destatis=True):
    """Run new vs bab5899 run_merge_z22; compare files and per-logger log sequences.

    The fixture has a feature that covers every 10 km cell, so the written schema
    depends on the dense-column dtype rule (review R1-08)."""
    results = {}
    for side in ("new", "ref"):
        cfg = make_pipeline_root(tmp_path / side, with_destatis)
        m = mod_z if side == "new" else zbase
        noop = lambda level, features, dest, **kw: []   # never touch the network
        old_dl = m.download_z22
        m.download_z22 = noop
        old_merge = dnew.merge_destatis_tables
        # the reference run_merge_z22 imports merge_destatis_tables from
        # cleancensus.destatis_csv at call time; it must run against main's version of it
        dnew_mod = sys.modules["cleancensus.destatis_csv"]
        dnew_mod.merge_destatis_tables = (mod_d.merge_destatis_tables if side == "new"
                                          else dref.merge_destatis_tables)
        try:
            with captured_log("merge", "destatis") as msgs:
                try:
                    m.run_merge_z22(cfg)
                    outcome = ("ok", None)
                except Exception as exc:  # noqa: BLE001
                    outcome = ("raise", (type(exc), str(exc)))
        finally:
            m.download_z22 = old_dl
            dnew_mod.merge_destatis_tables = old_merge
        root = str(tmp_path / side)
        logs = {k: [s.replace(root, "<root>") for s in v] for k, v in msgs.items()}
        files = {lv: _sha(cfg.work_dir / names.work("merge", lv))
                 for lv in LEVEL_GRID if (cfg.work_dir / names.work("merge", lv)).exists()}
        results[side] = (outcome, logs, files)
    (o_new, l_new, f_new), (o_ref, l_ref, f_ref) = results["new"], results["ref"]
    if o_new != o_ref:
        raise OutcomeMismatch(f"run_merge: {o_new} vs {o_ref}",
                              "crash" if o_new[0] == "raise" else "mismatch")
    if f_new != f_ref:
        raise OutcomeMismatch(f"run_merge: written files differ {f_new} vs {f_ref}")
    if l_new["destatis"] != l_ref["destatis"]:
        raise OutcomeMismatch("run_merge: destatis log differs")
    if l_new["merge"] != _expected_merge_log(l_ref["merge"]):
        raise OutcomeMismatch(f"run_merge: merge log {l_new['merge']} != expected")
    return o_ref, f_ref, l_ref


def _expected_merge_log(ref_msgs: list[str]) -> list[str]:
    """The two intended differences: 'ingesting ...' now comes before 'building ...', and the
    warning about the missing folder names the number of all ZIPs."""
    zips = len(dnew.DESTATIS_TABLES) + len(dnew.DESTATIS_TOTALS_ONLY)
    out = [m.replace("Copy the 6 ZIPs there to include the 6 missing topics.",
                     f"Copy the {zips} ZIPs there to include their topics.") for m in ref_msgs]
    i = 0
    while i < len(out):
        if "building z22 merged table" in out[i]:
            j = next((k for k in range(i + 1, len(out))
                      if "ingesting Destatis-CSV" in out[k] or "downloading to" in out[k]), None)
            if j is not None and "ingesting Destatis-CSV" in out[j]:   # same level only
                out.insert(i, out.pop(j))
                i += 1
        i += 1
    return out


@pytest.mark.parametrize("with_destatis", [True, False], ids=["destatis", "z22_only"])
def test_run_merge_files_identical(tmp_path, with_destatis):
    with workers(4):
        outcome, files, logs = run_merge_both(znew, dnew, tmp_path, with_destatis)
    assert outcome == ("ok", None) and sorted(files) == sorted(LEVEL_GRID)   # really compared
    added = [m for m in logs["merge"] if "Destatis-CSV columns" in m]
    assert len(added) == (3 if with_destatis else 0)                          # supplement joined


def test_fine_age_groups_only_add_their_columns(tmp_path, monkeypatch):
    """At 10 km and 1 km, behind all other columns; so the population totals are the same."""
    monkeypatch.setattr(znew, "download_z22", lambda *a, **k: [])
    tables = {}
    with workers(1):
        for on in (False, True):
            cfg = make_pipeline_root(tmp_path / str(on))
            cfg.fine_age_groups = on
            write_fine_ages(cfg.destatis_raw_dir, rows=_fine_age_rows(cfg))
            znew.run_merge_z22(cfg)
            tables[on] = {lv: pd.read_parquet(cfg.work_dir / names.work("merge", lv)) for lv in LEVEL_GRID}
    for lv in LEVEL_GRID:
        off, on = tables[False][lv], tables[True][lv]
        fine = [] if lv == "100m" else list(make_infr_bins(lv).cols_to_ranges)
        assert list(on.columns) == [*off.columns, *fine]
        assert_bitwise_equal(on[off.columns], off)
        if fine:
            assert on[fine].notna().any().all()
            totals = [collapse_population_totals(t.copy(), lv, verbose=False)[0][f"POP_TOTAL_{lv}"] for t in (off, on)]
            assert_bitwise_equal(*totals)


def test_fine_age_groups_come_from_the_folder_in_the_config(tmp_path, monkeypatch):
    """[data] destatis_raw_dir holds for all archives; the default folder does not even exist."""
    monkeypatch.setattr(znew, "download_z22", lambda *a, **k: [])
    fake = make_pipeline_root(tmp_path)
    write_fine_ages(fake.destatis_raw_dir, rows=_fine_age_rows(fake))
    fake.destatis_raw_dir.rename(tmp_path / "zips")
    (tmp_path / "c.toml").write_text('[data]\ndestatis_raw_dir = "zips"\n', encoding="utf-8")
    cfg = load_config(tmp_path / "c.toml")
    assert cfg.inputs_dir == fake.inputs_dir.resolve() and cfg.fine_age_groups
    with workers(1):
        znew.run_merge_z22(cfg)
    for level in ("10km", "1km"):
        merged = pd.read_parquet(cfg.work_dir / names.work("merge", level))
        assert merged[list(make_infr_bins(level).cols_to_ranges)].notna().any().all()
    (tmp_path / "zips" / FINE_AGES_ZIP).unlink()
    with pytest.raises(FileNotFoundError) as error:
        znew.run_merge_z22(cfg)
    assert str(cfg.destatis_raw_dir / FINE_AGES_ZIP) in str(error.value)


def _population_file(cfg, level) -> Path:
    return cfg.inputs_dir.parent / "raw" / "z22" / level / "population_0.parquet"


def _fine_age_rows(cfg, share=1.0) -> dict:
    """Rows of the fine age archive by level: ``share`` of the persons of z22, spread over the groups."""
    rows = {}
    for level in ("10km", "1km"):
        z22 = pd.read_parquet(_population_file(cfg, level))
        # rounded so that the sum is exactly the share
        persons = np.diff(np.round(z22["value"].cumsum() * share), prepend=0).astype(int)
        ids = znew.make_gitter_ids(z22["x"].to_numpy(), z22["y"].to_numpy(), level)
        rows[level] = [";".join([gid, "1", "2", "0"] + [str(v) if v else "–" for v in [n - n // 11 * 10] + [n // 11] * 10])
                       for gid, n in zip(ids, persons)]
    return rows


@pytest.mark.parametrize("case", ["right", "4 % short", "6 % short", "6 % above", "header only", "other ids", "only at 10 km",
                                  "one square"])
def test_fine_age_groups_must_hold_the_population(tmp_path, monkeypatch, case):
    """A table that does not join would leave empty columns, and these stand for "fitted with the groups"."""
    monkeypatch.setattr(znew, "download_z22", lambda *a, **k: [])
    cfg = make_pipeline_root(tmp_path)
    cfg.fine_age_groups = True
    rows = _fine_age_rows(cfg, {"4 % short": 0.96, "6 % short": 0.94, "6 % above": 1.06}.get(case, 1.0))
    if case == "header only":
        rows = {}
    elif case == "other ids":
        rows = {level: [r.replace("CRS3035RES", "") for r in lines] for level, lines in rows.items()}
    elif case == "only at 10 km":
        rows["1km"] = []
    elif case == "one square":
        rows = {level: lines[:1] for level, lines in rows.items()}
    write_fine_ages(cfg.destatis_raw_dir, rows=rows)
    with workers(1):
        if case in ("right", "4 % short"):
            znew.run_merge_z22(cfg)
            return
        with pytest.raises(ValueError) as error:
            znew.run_merge_z22(cfg)
    level = "1km" if case == "only at 10 km" else "10km"
    message, persons = str(error.value), pd.read_parquet(_population_file(cfg, level))["value"].sum()
    assert level in message and f"{persons:,}" in message and FINE_AGES_ZIP in message
    assert "ids" in message and "empty or cut" in message
    assert not (cfg.work_dir / names.work("merge", level)).exists()


@pytest.mark.parametrize("folder", ["missing", "without the archive"])
def test_missing_fine_age_groups_stop_the_merge_before_any_download(tmp_path, monkeypatch, folder):
    def download(*args, **kwargs):
        raise AssertionError("download started")

    monkeypatch.setattr(znew, "download_z22", download)
    cfg = make_pipeline_root(tmp_path, with_destatis=folder != "missing")
    assert cfg.destatis_raw_dir.exists() == (folder != "missing")
    cfg.fine_age_groups = True
    with pytest.raises(FileNotFoundError) as error:
        znew.run_merge_z22(cfg)
    message = str(error.value)
    assert str(cfg.destatis_raw_dir / "Alter_in_infrastrukturellen_Altersgruppen.zip") in message
    assert "tools/download_raw_data.sh" in message and "fine_age_groups = false" in message
    assert not cfg.work_dir.exists()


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


def test_fixtures_reach_every_reference_path(tmp_path):
    z_ok = make_z22_dir(tmp_path / "z")
    z_dup = make_z22_dir(tmp_path / "zd", "dup")
    (tmp_path / "ze").mkdir()
    d_ok = make_destatis_dir(tmp_path / "d")

    def run_z():
        for src in (z_ok, z_dup, tmp_path / "ze"):
            try:
                zref.build_merged_table("10km", src)
            except (ValueError, FileNotFoundError):
                pass

    _assert_markers(zref, run_z, {
        "continue": 1,                                   # feature file missing
        "raise ValueError(": 1,                          # duplicate cells
        "raise FileNotFoundError(": 1,                   # no file at all
        "codes_union = cells if codes_union is None else np.union1d(codes_union, cells)": 1,
    })

    def run_d():
        dref.merge_destatis_tables("10km", d_ok)
        dref.merge_destatis_tables("10km", tmp_path / "ze")

    _assert_markers(dref, run_d, {
        'log.warning(f"ZIP not found, skipping: {zip_path}")': 1,
        'log.warning(f"Failed to read {zip_name} for level={level!r}: {exc}")': 1,
        'merged = merged.merge(df, on=gid_col, how="outer")': 1,
        'drop_cols += [c for c in df.columns if c.startswith("werterlaeuternde_Zeichen")]': 1,
    })


def test_fixtures_reach_every_new_path(tmp_path):
    z_ok = make_z22_dir(tmp_path / "z")
    d_ok = make_destatis_dir(tmp_path / "d")
    d_dup = make_destatis_dir(tmp_path / "dd", variant="dupkey")

    def run():
        for n in (1, 4):
            with workers(n):
                znew.build_merged_table("10km", z_ok)
        dnew.merge_destatis_tables("10km", d_ok, max_workers=1)
        dnew.merge_destatis_tables("10km", d_ok, max_workers=3)
        dnew.merge_destatis_tables("10km", d_dup, max_workers=1)

    _assert_markers(znew, run, {
        "yield fn(item)": 1,                                         # serial prefetch
        "pending.append(pool.submit(fn, item))": 1,                  # threaded prefetch
        "out[rows, col] = values": 1,
    })
    _assert_markers(dnew, run, {
        "df, err = futures.pop(zip_name).result()": 1,               # pooled reads
        "df, err = _read_any_zip(zip_path, level)": 1,               # in-process reads
        'return None, f"{exc}"': 1,                                  # unreadable ZIP
        "data[c] = col": 1,                                          # one-shot join
        "col = np.empty(n, dtype=np.int64)": 1,                      # int64 kept
        'merged = merged.merge(df, on=gid_col, how="outer")': 1,     # chain fallback
    })


# ================================================================== mutants

def mutant(module, replacements: list[tuple[str, str]]) -> types.ModuleType:
    src = Path(module.__file__).read_text()
    for old, rep in replacements:
        assert src.count(old) == 1, f"mutation anchor not unique/found: {old!r}"
        src = src.replace(old, rep)
    name = f"{module.__name__.rsplit('.', 1)[-1]}_mutant"
    mod = types.ModuleType(name)
    mod.__file__ = module.__file__
    sys.modules[name] = mod
    try:
        exec(compile(src, name, "exec"), mod.__dict__)
    finally:
        sys.modules.pop(name, None)
    return mod


def _build_check(tmp):
    def check(mod_z, mod_d):
        with workers(4, 4, mod_z), read_delays():
            build_both(mod_z, make_z22_dir(tmp / "z", "ok"))
            build_both(mod_z, make_z22_dir(tmp / "zd", "dup"))
    return check


def _destatis_check(tmp):
    def check(mod_z, mod_d):
        # a mutated module cannot be pickled into worker processes: in-process only
        pools = (1, 3) if mod_d is dnew else (1,)
        for variant in ("ok", "dupkey"):
            src = make_destatis_dir(tmp / f"d_{variant}", variant=variant)
            for w in pools:
                destatis_both(mod_d, src, max_workers=w)
        for seed in range(6):
            frames = random_frames(seed)
            got = mod_d._outer_join_on_key(frames, "K")
            assert_bitwise_equal(got if got is not None else chain(frames), chain(frames), f"join {seed}")
    return check


def _run_check(tmp):
    def check(mod_z, mod_d):
        with workers(4, 4, mod_z):
            run_merge_both(mod_z, mod_d, tmp)
    return check


MUTANTS = {
    # --- z22 builder
    "m1_prefetch_completion_order": ("z", [(
        "            result = pending.popleft().result()\n",
        "            from concurrent.futures import FIRST_COMPLETED, wait\n"
        "            done, _ = wait(pending, return_when=FIRST_COMPLETED)\n"
        "            first = next(f for f in pending if f in done)\n"
        "            pending.remove(first)\n"
        "            result = first.result()\n",
    )], _build_check, "mismatch"),
    "m2_union_drops_last_file": ("z", [(
        "_ordered_prefetch(lambda pc: _unique_codes(read_codes(pc[0])), present,",
        "_ordered_prefetch(lambda pc: _unique_codes(read_codes(pc[0])), present[:-1],",
    )], _build_check, "mismatch"),
    "m3_duplicate_check_skipped": ("z", [(
        "        if has_duplicates:\n            raise ValueError(",
        "        if False:\n            raise ValueError(",
    )], _build_check, "mismatch"),
    "m4_values_astype_float": ("z", [(
        '''        values = pd.to_numeric(
            pd.Series(tbl["value"].to_pandas()), errors="coerce"
        ).to_numpy()
        has_duplicates''',
        '''        values = tbl["value"].to_pandas().astype(float).to_numpy()
        has_duplicates''',
    )], _build_check, "crash"),
    # Round 1 behaviour (review R1-08): every column forced to float64
    "m4b_dense_dtype_dropped": ("z", [(
        "        if dtype == np.float64:\n",
        "        if True:\n",
    )], _run_check, "mismatch"),
    # (also makes every file look like it has duplicates, so the builder raises)
    "m5_unique_drops_smallest": ("z", [("    mask[0] = True\n", "    mask[0] = False\n")],
                                 _build_check, "crash"),
    # --- Destatis
    "m6_error_message_repr": ("d", [('        return None, f"{exc}"', "        return None, repr(exc)")],
                              _destatis_check, "mismatch"),
    "m7_int64_never_kept": ("d", [("            if covers_union and v.dtype == np.int64:",
                                   "            if False:")], _destatis_check, "mismatch"),
    "m8_join_not_sorted": ("d", [("    order = pc.sort_indices(union).to_numpy()",
                                  "    order = np.arange(n)")], _destatis_check, "mismatch"),
    "m9_join_duplicate_guard_dropped": ("d", [(
        "        if np.bincount(pos, minlength=n).max(initial=0) > 1:\n            return None",
        "        if False:\n            return None",
    )], _destatis_check, "mismatch"),
    # --- stage wiring
    "m10_supplement_not_awaited": ("z", [(
        "            destatis_df = destatis_future.result() if destatis_future is not None else None",
        "            destatis_df = None",
    )], _run_check, "mismatch"),
}


def test_unmutated_code_passes_every_mutant_check(tmp_path):
    for i, make in enumerate((_build_check, _destatis_check, _run_check)):
        make(tmp_path / f"c{i}")(znew, dnew)


@pytest.mark.parametrize("name", list(MUTANTS))
def test_mutant_is_detected(name, tmp_path):
    which, replacements, make_check, kind = MUTANTS[name]
    mod_z = mutant(znew, replacements) if which == "z" else znew
    mod_d = mutant(dnew, replacements) if which == "d" else dnew
    with pytest.raises((BitwiseMismatch, OutcomeMismatch)) as exc:
        make_check(tmp_path)(mod_z, mod_d)
    got = getattr(exc.value, "kind", "mismatch")
    assert got == kind, f"{name}: detected as {got}, declared {kind}: {exc.value}"


# ================================================================== real data (opt-in)

GOLDEN = os.environ.get("CLEANCENSUS_GOLDEN_DATA")


@pytest.mark.skipif(not GOLDEN, reason="set CLEANCENSUS_GOLDEN_DATA=<data dir> to run")
def test_real_data_1km_build_and_destatis_identical():
    raw = Path(GOLDEN) / "raw"
    assert_bitwise_equal(znew.build_merged_table("1km", raw / "z22" / "1km"),
                         zbase.build_merged_table("1km", raw / "z22" / "1km"), "z22 1km")
    assert_bitwise_equal(dnew.merge_destatis_tables("1km", raw / "destatis"),
                         dref.merge_destatis_tables("1km", raw / "destatis"), "destatis 1km")
