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


def _failures(tmp_path, monkeypatch, missing=None):
    (tmp_path / "c.toml").write_text(
        f'[data]\noutputs_dir = "out"\n[harmonize]\ntopics = ["{TOPIC}"]\n'
        '[scope]\nmode = "subset"\nars_prefixes = ["03101"]\n', encoding="utf-8")
    cfg = load_config(tmp_path / "c.toml")
    cfg.outputs_dir.mkdir()
    n = len(SPEC.child_cat_cols)
    cells = pd.DataFrame({c: [1.0, 2.0, 0.0] for c in SPEC.child_cat_cols}
                         | {c: [n, 2.0 * n, 0.0] for c in (RAW, ADJ, sanity.ANCHOR_POP)})
    if missing:
        cells.loc[1, missing] = np.nan
    cells.to_parquet(cfg.out_100.with_name(cfg.out_100.stem + "_SUBSET.parquet"), index=False)
    monkeypatch.setattr(sanity, "report_person_household_conflicts", lambda cfg: None)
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
