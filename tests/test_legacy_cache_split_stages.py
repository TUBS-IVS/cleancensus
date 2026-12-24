"""Split stages must read the legacy caches that their is_complete() check accepts.

``names.resolve`` lets a notebook-era file satisfy a stage's completeness check. When
the 1 km half of a split stage is skipped for that reason, the 100 m half must read the
same file. On bab5899 the combined stages rebuilt both halves instead (review R1-06).
Each test runs the real 100 m entry point through its first read, then stops.
"""
from __future__ import annotations

from types import SimpleNamespace

import pandas as pd
import pytest

import cleancensus.pipeline as pl
from cleancensus import ages_stage, names, topics8


class _Reached(Exception):
    """Raised by the step after the first read: the read itself succeeded."""


def _stop(*_a, **_k):
    raise _Reached


def _cfg(tmp_path):
    work = tmp_path / "data" / "work"
    work.mkdir(parents=True)
    return SimpleNamespace(work_dir=work, mode="national", two_level_topics=True, fill_hidden_cells=True,
                           shared_household_groups=True)


def _ages_1km_frame():
    return pd.DataFrame({
        "GITTER_ID_10km": ["A", "A"],
        "GITTER_ID_1km": ["k1", "k2"],
        "POP_TOTAL_1km": [10.0, 20.0],
        "POP_TOTAL_1km_adj": [10.0, 20.0],
        "has_no_children": [False, True],
        **{f"AGE_{a}": [0.1, 0.1] for a in range(101)},
    })


def _write(df, path):
    if path.suffix == ".pickle":
        df.to_pickle(path)
    else:
        df.to_parquet(path)


@pytest.mark.parametrize("legacy", ["parquet", "pickle"])
def test_ages_100m_reads_legacy_1km_cache(tmp_path, monkeypatch, legacy):
    cfg = _cfg(tmp_path)
    w = cfg.work_dir
    _write(_ages_1km_frame().iloc[:, :2], w / f"df10_with_single_years.{legacy}")
    _write(_ages_1km_frame(), w / f"df1_with_single_years.{legacy}")
    pd.DataFrame({"GITTER_ID_1km": ["k1", "k1"], "GITTER_ID_100m": ["m1", "m2"],
                  "POP_TOTAL_100m": [4.0, 6.0]}).to_parquet(w / names.work("totals", "100m"))

    assert ages_stage.ages_1km_complete(cfg)          # the 1 km half is skipped ...
    assert not ages_stage.ages_100m_complete(cfg)
    monkeypatch.setattr(ages_stage, "make_child_totals_adj", _stop)
    with pytest.raises(_Reached):                     # ... and the 100 m half reads it
        ages_stage.run_ages_100m(cfg)


def test_ages_100m_normalises_legacy_parent_ids(tmp_path, monkeypatch):
    """Notebook-era pickles kept the raw 1 km ids; the 100 m ids are stripped strings."""
    cfg = _cfg(tmp_path)
    w = cfg.work_dir
    df1 = _ages_1km_frame()
    df1["GITTER_ID_1km"] = [" k1 ", "k2 "]
    df1.to_pickle(w / "df1_with_single_years.pickle")
    pd.DataFrame({"GITTER_ID_1km": ["k1"], "GITTER_ID_100m": ["m1"],
                  "POP_TOTAL_100m": [4.0]}).to_parquet(w / names.work("totals", "100m"))
    seen = {}

    def capture(*, parent_df, child_df, **_k):
        seen["parents"] = set(parent_df["GITTER_ID_1km"])
        seen["children"] = len(child_df)
        raise _Reached

    monkeypatch.setattr(ages_stage, "make_child_totals_adj", capture)
    with pytest.raises(_Reached):
        ages_stage.run_ages_100m(cfg)
    assert seen["parents"] == {"k1"}      # " k1 " matched; "k2 " has no children
    assert seen["children"] == 1          # the 100 m cell is not an orphan


def test_topics8_100m_reads_legacy_1km_cache(tmp_path, monkeypatch):
    cfg = _cfg(tmp_path)
    w = cfg.work_dir
    pd.DataFrame({"GITTER_ID_1km": ["k1"], "x": [1.0]}).to_parquet(
        w / "cells_1km_with_binneds.parquet")
    pd.DataFrame({"GITTER_ID_1km": ["k1"], "GITTER_ID_100m": ["m1"]}).to_parquet(
        w / names.work("gender", "100m"))

    assert pl._topics8_1km_complete(cfg)              # the 1 km pass is skipped ...
    assert not pl._topics8_100m_complete(cfg)
    read = {}
    real_read = pd.read_parquet

    def spy(path, *a, **k):
        read.setdefault("first", str(path))
        return real_read(path, *a, **k)

    monkeypatch.setattr(topics8.pd, "read_parquet", spy)
    monkeypatch.setattr(topics8, "build_topic_specs_for_level", _stop)
    with pytest.raises(_Reached):                     # ... and the 100 m pass reads it
        topics8.run_topics8_100m_stage(cfg)
    assert read["first"].endswith("cells_1km_with_binneds.parquet")


def test_canonical_caches_still_win(tmp_path):
    """A canonical file is preferred over a legacy alias (unchanged behaviour)."""
    cfg = _cfg(tmp_path)
    w = cfg.work_dir
    for name in ("cells_1km_with_binneds.parquet", names.work("topics8", "1km")):
        pd.DataFrame({"GITTER_ID_1km": ["k1"]}).to_parquet(w / name)
    assert names.resolve(w, names.work("topics8", "1km")).name == names.work("topics8", "1km")
