"""run_sanity: a missing value in a harmonized column is a failure and is named."""
import logging

import numpy as np
import pandas as pd
import pytest

from cleancensus import sanity
from cleancensus.config import load_config
from cleancensus.topics import build_new_topic_specs

TOPIC = "Pers_Staatsangehoerigkeit"
(SPEC,) = build_new_topic_specs("100m", names=[TOPIC])
RAW = SPEC.child_row_total_col
ADJ, CATEGORY = f"{RAW}_adj", SPEC.child_cat_cols[0]


SQUARE_ADJ = ADJ.replace("_100m-", "_1km-")


def _failures(tmp_path, monkeypatch, missing=None, squares=None, square_total=SQUARE_ADJ, **columns):
    """run_sanity on three cells; ``squares``: the adjusted totals of the 1 km file, by id."""
    (tmp_path / "c.toml").write_text(
        f'[data]\noutputs_dir = "out"\n[harmonize]\ntopics = ["{TOPIC}"]\n'
        'derived_tenure = false\nderived_vacancy = false\n'
        '[scope]\nmode = "subset"\nars_prefixes = ["03101"]\n', encoding="utf-8")
    cfg = load_config(tmp_path / "c.toml")
    cfg.outputs_dir.mkdir()
    n = len(SPEC.child_cat_cols)
    cells = pd.DataFrame({c: [1.0, 2.0, 0.0] for c in SPEC.child_cat_cols}
                         | {c: [n, 2.0 * n, 0.0] for c in (RAW, ADJ, sanity.ANCHOR_POP)} | columns)
    if missing:
        cells.loc[1, missing] = np.nan
    cells.to_parquet(cfg.out_100.with_name(cfg.out_100.stem + "_SUBSET.parquet"), index=False)
    if squares:
        pd.DataFrame({"GITTER_ID_1km": [*squares], square_total: [*squares.values()]}).to_parquet(cfg.out_1, index=False)
    monkeypatch.setattr(sanity, "report_person_household_conflicts", lambda cfg: None)
    monkeypatch.setattr(sanity, "report_consistency", lambda cfg: None)
    return sanity.run_sanity(cfg)


@pytest.mark.parametrize("missing", [None, RAW])
def test_complete_columns_pass(tmp_path, monkeypatch, missing):
    """The published totals may have gaps, the harmonized ones may not."""
    assert _failures(tmp_path, monkeypatch, missing) == 0


@pytest.mark.parametrize("column", [ADJ, sanity.ANCHOR_POP, CATEGORY])
def test_missing_value_fails_by_name(tmp_path, monkeypatch, caplog, column):
    monkeypatch.setattr(logging.getLogger("cleancensus"), "propagate", True)
    with caplog.at_level("INFO", logger="cleancensus"):
        assert _failures(tmp_path, monkeypatch, column) > 0
    assert f"[FAIL] no NaN in *_adj totals and categories {column}: 1" in caplog.text


N = float(len(SPEC.child_cat_cols))


@pytest.mark.parametrize("squares, orphan, gaps", [
    ({"a": N, "b": 2 * N}, False, []),
    ({"a": N + 0.09, "b": 2 * N}, False, []),
    ({"a": N, "b": 2 * N, "without cells": 50.0}, False, []),
    ({"a": N + 1, "b": 2 * N}, False, ["max|d|=1.0000 squares>0.1=1"]),       # one cell, a wrong total of its own
    ({"a": np.nan, "b": 2 * N - 3}, False, ["max|d|=3.0000 squares>0.1=2"]),
    ({"b": 2 * N}, False, []),                                                 # the 1 km table lacks the square ...
    ({"a": N + 1, "b": 2 * N}, True, []),                                      # ... or the cell is marked
])
def test_the_cells_of_every_square_add_up(tmp_path, monkeypatch, caplog, squares, orphan, gaps):
    monkeypatch.setattr(logging.getLogger("cleancensus"), "propagate", True)
    with caplog.at_level("INFO", logger="cleancensus"):
        failures = _failures(tmp_path, monkeypatch, squares=squares, GITTER_ID_1km=["a", "b ", "b"],
                             is_orphan=[orphan, False, False])
    assert failures == len(gaps)
    failed = [m.split("cells==square ")[1] for m in caplog.messages if m.startswith("[FAIL]")]
    assert failed == gaps
    assert "cells==square" in caplog.text


@pytest.mark.parametrize("without", ["the file", "the column"])
def test_squares_are_skipped_without_their_totals(tmp_path, monkeypatch, caplog, without):
    monkeypatch.setattr(logging.getLogger("cleancensus"), "propagate", True)
    squares = None if without == "the file" else {"a": 1.0}
    with caplog.at_level("INFO", logger="cleancensus"):
        assert _failures(tmp_path, monkeypatch, squares=squares, square_total="other",
                         GITTER_ID_1km=["a", "b", "b"]) == 0
    assert "[SKIP] cells==square" in caplog.text
