"""run_ages split into run_ages_1km + run_ages_100m (two pipeline stages) must write
byte-identical files to main's single run_ages, which kept everything in memory.

The second half re-reads 03_ages_1km from disk instead of using the in-memory frame,
and the first half reads only the parent-id column of the 100m totals; this test runs
both versions on the same synthetic totals files and compares the three outputs by
sha256 and bitwise. A sensitivity control shows the comparison is not vacuous: a 1-ulp
change in one 100m input value changes 03_ages_100m.
"""
from __future__ import annotations

import hashlib
import shutil
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

import cleancensus.ages_stage as new
from cleancensus import names
from tests._bitwise import assert_bitwise_equal
from tests.reference import ages_stage_main as ref

LEVELS = ("10km", "1km", "100m")


def _bins(level):
    specs = (new.make_infr_bins(level), new.make_tenyear_bins(level),
             new.make_fiveclass_bins(level))
    return [(c, lo, hi) for s in specs for c, (lo, hi) in s.cols_to_ranges.items()]


def _bin_values(rng, total, bins):
    share = rng.dirichlet(np.ones(101))
    return {c: float(np.round(total * share[lo:hi + 1].sum() + rng.normal(0, 0.5), 1))
            for c, lo, hi in bins}


def build_totals(work: Path, seed=0):
    """Synthetic 02_totals_{10km,1km,100m} + a national age vector."""
    rng = np.random.default_rng(seed)
    r10, r1, r100 = [], [], []
    for i in range(4):
        id10 = f"CRS3035RES10000mN{2680000 + 10000 * i}E4330000"
        t10 = float(rng.integers(5000, 20000))
        r10.append({"GITTER_ID_10km": id10, "POP_TOTAL_10km": t10, **_bin_values(rng, t10, _bins("10km"))})
        for j in range(8):
            id1 = f"CRS3035RES1000mN{2680000 + 10000 * i + 1000 * j}E4330000"
            t1 = t10 / 8 * rng.uniform(0.5, 1.5)
            r1.append({"GITTER_ID_1km": id1, "GITTER_ID_10km": id10, "POP_TOTAL_1km": t1,
                       **_bin_values(rng, t1, _bins("1km"))})
            if j == 7:
                continue                      # a 1km cell without 100m children
            for k in range(int(rng.integers(1, 12))):
                t100 = float(rng.integers(0, 80))
                # whitespace around the parent id: one child per cell, all children of j==6
                pid = f"  {id1} " if (k == 1 or j == 6) else id1
                r100.append({"GITTER_ID_100m": f"{id1}_{k}", "GITTER_ID_1km": pid,
                             "POP_TOTAL_100m": t100, **_bin_values(rng, t100, _bins("100m"))})
    for k in range(3):                          # orphans: 1km parent does not exist
        r100.append({"GITTER_ID_100m": f"ORPHAN_{k}", "GITTER_ID_1km": "CRS3035RES1000mN1E1",
                     "POP_TOTAL_100m": 7.0, **_bin_values(rng, 7.0, _bins("100m"))})
    df10, df1, df100 = pd.DataFrame(r10), pd.DataFrame(r1), pd.DataFrame(r100)
    # hygiene paths: inf and NaN in value columns, an object (string) column
    c = _bins("100m")[3][0]
    df100.loc[2, c] = np.inf
    df100.loc[5, c] = np.nan
    df1.loc[4, _bins("1km")[0][0]] = np.nan
    df100["note"] = np.where(np.arange(len(df100)) % 2 == 0, "a", "b")
    work.mkdir(parents=True, exist_ok=True)
    for lvl, df in zip(LEVELS, (df10, df1, df100)):
        df.to_parquet(work / names.work("totals", lvl), index=False)
    raw = work.parent / "raw"
    raw.mkdir(exist_ok=True)
    nat = rng.integers(500_000, 1_200_000, size=101)
    lines = ["Alter;Zahl"] + [f"{a} Jahre;{v}" for a, v in enumerate(nat)]
    (raw / "national_age_vector.csv").write_text("\n".join(lines) + "\n")


def _sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def _run_both(tmp_path, mutate=None):
    src = tmp_path / "src" / "work"
    build_totals(src)
    if mutate:
        mutate(src)
    out = {}
    for tag, fn in (("ref", lambda c: ref.run_ages(c)),
                    ("new", lambda c: (new.run_ages_1km(c), new.run_ages_100m(c)))):
        root = tmp_path / tag
        shutil.copytree(src.parent, root)
        cfg = SimpleNamespace(work_dir=root / "work", fine_age_groups=True)
        fn(cfg)
        out[tag] = {lvl: root / "work" / names.work("ages", lvl) for lvl in LEVELS}
    return out


@pytest.fixture(scope="module")
def outputs(tmp_path_factory):
    return _run_both(tmp_path_factory.mktemp("ages_split"))


@pytest.mark.parametrize("level", LEVELS)
def test_split_writes_identical_files(outputs, level):
    a, b = outputs["ref"][level], outputs["new"][level]
    assert_bitwise_equal(pd.read_parquet(b), pd.read_parquet(a), f"03_ages_{level}")
    assert _sha(b) == _sha(a)


def test_fixture_reaches_the_cases_the_split_must_preserve(outputs):
    d1 = pd.read_parquet(outputs["ref"]["1km"])
    d100 = pd.read_parquet(outputs["ref"]["100m"])
    assert d1["has_no_children"].sum() == 4          # computed from the 100m ids
    # cells j==6 have only whitespace-padded children; stripping must still find them
    j6 = d1["GITTER_ID_1km"].str.contains("N2686000E|N2696000E|N2706000E|N2716000E")
    assert not d1.loc[j6, "has_no_children"].any()
    assert d100["is_orphan"].sum() == 3
    assert d100.loc[~d100["is_orphan"], "AGE_30"].gt(0).any()
    assert d100.loc[d100["is_orphan"], "AGE_30"].isna().all()


def test_run_ages_wrapper_equals_reference(tmp_path):
    out = _run_both(tmp_path / "wrapper")
    root = tmp_path / "wrapper_new"
    shutil.copytree(tmp_path / "wrapper" / "src", root)
    new.run_ages(SimpleNamespace(work_dir=root / "work", fine_age_groups=True))
    for lvl in LEVELS:
        assert _sha(root / "work" / names.work("ages", lvl)) == _sha(out["ref"][lvl])


def test_sensitivity_control(tmp_path, outputs):
    """A 1-ulp change of one 100m input must change 03_ages_100m: the comparison above
    would therefore notice if the second half read different data."""
    def nudge(work):
        p = work / names.work("totals", "100m")
        df = pd.read_parquet(p)
        df.loc[10, "POP_TOTAL_100m"] = np.nextafter(df.loc[10, "POP_TOTAL_100m"], 1e9)
        df.to_parquet(p, index=False)

    nudged = _run_both(tmp_path, mutate=nudge)
    assert _sha(nudged["new"]["100m"]) != _sha(outputs["new"]["100m"])
    assert _sha(nudged["new"]["100m"]) == _sha(nudged["ref"]["100m"])


def _mutated_module(old: str, replacement: str):
    """The new ages module with one source-level mutation (real mutation testing)."""
    import types

    src = Path(new.__file__).read_text()
    assert src.count(old) == 1, old
    import sys

    mod = types.ModuleType("ages_stage_mutant")
    mod.__file__ = new.__file__
    sys.modules["ages_stage_mutant"] = mod      # dataclasses resolve annotations through it
    try:
        exec(compile(src.replace(old, replacement), "ages_stage_mutant", "exec"), mod.__dict__)
    finally:
        sys.modules.pop("ages_stage_mutant", None)
    return mod


SPLIT_MUTANTS = {
    # second half forgets the inf/NaN hygiene of the re-read 100m totals
    "ages_100m_no_hygiene": (
        "    df100 = df100_raw.replace([np.inf, -np.inf], np.nan).fillna(0)\n\n    # The id sets",
        "    df100 = df100_raw\n\n    # The id sets"),
    # first half compares unstripped 100m parent ids (has_no_children goes wrong)
    "ages_1km_ids_not_stripped": (
        'c_100_set = set(ids100["GITTER_ID_1km"].astype(str).str.strip().unique())',
        'c_100_set = set(ids100["GITTER_ID_1km"].astype(str).unique())'),
}

# The levels each mutant must change. Detection is by these differences only: a crash
# never counts, so a mutant cannot pass for a reason unrelated to its mutation.
SPLIT_MUTANT_DIFFS = {
    "ages_100m_no_hygiene": {"100m"},
    "ages_1km_ids_not_stripped": {"1km", "100m"},
}


@pytest.fixture
def in_process(monkeypatch):
    """Exec'd module copies run the downscale in-process.

    Their functions live in an unimportable module, so a worker pool cannot pickle them:
    every copy, mutated or not, would crash with a PicklingError (and that crash, arriving
    right after the pool's cancel pass, leaves CPython 3.13's pool manager thread waiting
    forever, which hangs interpreter exit). One worker takes the in-process path, which
    gives the same results as the pool (tests/test_ages_parallel_equivalence.py).
    """
    monkeypatch.setenv("CLEANCENSUS_MAX_WORKERS", "1")


def _run_copy(tmp_path, outputs, old, replacement):
    mod = _mutated_module(old, replacement)
    root = tmp_path / "mut"
    shutil.copytree(outputs["ref"]["1km"].parent.parent.parent / "src", root)
    cfg = SimpleNamespace(work_dir=root / "work", fine_age_groups=True)
    mod.run_ages_1km(cfg)
    mod.run_ages_100m(cfg)
    return {lvl: _sha(root / "work" / names.work("ages", lvl)) for lvl in LEVELS}


def test_unmutated_copy_reproduces_reference(tmp_path, outputs, in_process):
    """Positive control for the mutants: the exec'd copy WITHOUT a change runs and writes
    the reference files, so the harness itself neither crashes nor changes results."""
    old = SPLIT_MUTANTS["ages_100m_no_hygiene"][0]
    got = _run_copy(tmp_path, outputs, old, old)
    want = {lvl: _sha(outputs["ref"][lvl]) for lvl in LEVELS}
    assert got == want


@pytest.mark.parametrize("name", list(SPLIT_MUTANTS))
def test_split_mutant_is_detected(tmp_path, outputs, name, in_process):
    got = _run_copy(tmp_path, outputs, *SPLIT_MUTANTS[name])
    want = {lvl: _sha(outputs["ref"][lvl]) for lvl in LEVELS}
    differs = {lvl for lvl in LEVELS if got[lvl] != want[lvl]}
    assert differs == SPLIT_MUTANT_DIFFS[name], f"mutant {name}: differing levels {differs}"


def test_completion_checks(tmp_path):
    work = tmp_path / "work"
    work.mkdir()
    cfg = SimpleNamespace(work_dir=work)
    assert not new.ages_1km_complete(cfg) and not new.ages_100m_complete(cfg)
    for lvl in ("10km", "1km"):
        (work / names.work("ages", lvl)).touch()
    assert new.ages_1km_complete(cfg) and not new.ages_100m_complete(cfg)
    (work / names.work("ages", "100m")).touch()
    assert new.ages_100m_complete(cfg) and new.ages_complete(cfg)
