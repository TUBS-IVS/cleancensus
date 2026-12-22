"""Tests for cleancensus/plausibility.py: unpublished household counts, persons vs. sizes."""
import numpy as np
import pandas as pd

from cleancensus import plausibility as pl
from cleancensus.config import load_config


def _frame(rows):
    """rows: id -> (persons, published households, households by size 1..6+)."""
    out = []
    for cell, (persons, published, sizes) in rows.items():
        out.append({"GITTER_ID_100m": cell, "GITTER_ID_1km": "A", pl.POP: persons,
                    pl.HH_RAW: published, pl.HH_ADJ: float(sum(sizes)),
                    **dict(zip(pl.SIZE_COLS, map(float, sizes)))})
    return pd.DataFrame(out)


CELLS = {
    "fits": (10.0, 5.0, (2, 2, 0, 1, 0, 0)),
    "too few persons": (4.0, 5.0, (2, 2, 0, 1, 0, 0)),
    "too many persons": (15.0, 5.0, (2, 2, 0, 1, 0, 0)),
    "too many, trace of 6+": (15.0, 5.0, (2, 2, 0, 1, 0, 1e-3)),
    "open class": (15.0, 5.0, (2, 2, 0, 0, 0, 1)),
    "unpublished": (4.0, np.nan, (0, 0, 0, 0, 0, 0)),
    "unpublished as 0": (4.0, 0.0, (0, 0, 0, 0, 0, 0)),
    "empty": (0.0, np.nan, (0, 0, 0, 0, 0, 0)),
}


def test_unpublished_counts_differ_from_true_zeros():
    df = _frame(CELLS)
    flagged = df.loc[pl.household_count_unpublished(df), "GITTER_ID_100m"]
    assert list(flagged) == ["unpublished", "unpublished as 0"]


def test_conflicts_name_the_cells_and_the_size_of_the_contradiction():
    found = pl.person_household_conflicts(_frame(CELLS)).set_index("GITTER_ID_100m")
    assert list(found.index) == ["too few persons", "too many persons",
                                 "too many, trace of 6+"]
    assert found.loc["too few persons", "missing_persons"] == 6
    assert found.loc["too many persons", "surplus_persons"] == 5


def test_report_writes_the_cells_without_failing_the_run(tmp_path):
    (tmp_path / "c.toml").write_text(
        '[data]\ninputs_dir = "in"\noutputs_dir = "out"\nversion_tag = "t"\n', encoding="utf-8")
    cfg = load_config(tmp_path / "c.toml")
    cfg.inputs_dir.mkdir()
    cfg.outputs_dir.mkdir()
    _frame(CELLS).to_parquet(cfg.path_100, index=False)
    pl.report_person_household_conflicts(cfg)
    written = pd.read_parquet(cfg.outputs_dir / "person_household_conflicts_t.parquet")
    assert len(written) == 3


def test_extend_output_carries_the_flag(tmp_path, monkeypatch):
    """Both output modes of stage_b keep the flag as bool, next to unchanged raw totals."""
    from cleancensus.stages import run_stage_b
    from cleancensus.topics import build_new_topic_specs

    monkeypatch.setenv("CLEANCENSUS_MAX_WORKERS", "1")
    parent = build_new_topic_specs("1km", names=["HH_Seniorenstatus"])[0]
    child = build_new_topic_specs("100m", names=["HH_Seniorenstatus"])[0]
    cells = _frame(CELLS)
    cells["is_orphan"] = False
    cells["Land"], cells["Regierungsbezirk"], cells["Kreis"] = 3, 1, 1
    cells[child.child_row_total_col] = cells[pl.HH_ADJ]
    cells[child.child_cat_cols] = 0.0
    cells[child.child_cat_cols[0]] = cells[pl.HH_ADJ]
    total = cells[pl.HH_ADJ].sum()
    square = pd.DataFrame({"GITTER_ID_1km": ["A"]})
    square[child.parent_cat_cols] = [[total, 0.0, 0.0]]
    square[parent.child_row_total_col] = total
    square[parent.child_row_total_col + "_adj"] = total
    for mode in ('mode = "national"', 'mode = "subset"\nars_prefixes = ["03101"]'):
        (tmp_path / "c.toml").write_text(
            '[data]\ninputs_dir = "in"\noutputs_dir = "out"\n'
            f'[harmonize]\ntopics = ["HH_Seniorenstatus"]\n[scope]\n{mode}\n', encoding="utf-8")
        cfg = load_config(tmp_path / "c.toml")
        cfg.inputs_dir.mkdir(exist_ok=True)
        cfg.outputs_dir.mkdir(exist_ok=True)
        cells.to_parquet(cfg.path_100, index=False)
        square.to_parquet(cfg.out_1, index=False)
        run_stage_b(cfg)
        path = cfg.out_100
        if cfg.mode == "subset":
            path = path.with_name(path.stem + "_SUBSET.parquet")
        out = pd.read_parquet(path).set_index("GITTER_ID_100m" if cfg.mode == "national" else pl.POP)
        assert out[pl.UNPUBLISHED].dtype == bool
        assert out[pl.UNPUBLISHED].sum() == 2
