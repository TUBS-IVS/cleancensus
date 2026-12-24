"""Residents outside private households (docs/METHOD.md, "Residents outside private households")."""
import numpy as np
import pandas as pd
import pyarrow.parquet as pq
import pytest

from cleancensus import residents_outside as ro
from cleancensus.config import load_config
from cleancensus.plausibility import HH_RAW, POP
from cleancensus.stages import run_stage_b
from cleancensus.topics import build_new_topic_specs
from tests._bitwise import assert_bitwise_equal


def _cells(rows, dtype=np.float64):
    """rows: (residents, average size, households, adjusted residents or None for the residents)."""
    frame = pd.DataFrame(rows, columns=[ro.RESIDENTS, ro.AVERAGE_SIZE, HH_RAW, POP])
    frame[POP] = frame[POP].fillna(frame[ro.RESIDENTS])
    return frame.astype(dtype)


def _value(residents, average, households, adjusted=None, dtype=np.float64):
    return float(ro.residents_outside_households(_cells([(residents, average, households, adjusted)], dtype))[0])


@pytest.mark.parametrize("residents, average, households, expected", [
    (100, 2.0, 20, 60), (46, 2.0, 20, 6), (45, 2.0, 20, 0), (9, 1.0, 3, 0), (30, 0, 5, 0), (20, 3.0, 10, 0),
    (30, np.nan, 5, 0),
])
def test_cells_with_households(residents, average, households, expected):
    assert _value(residents, average, households) == expected


@pytest.mark.parametrize("residents, expected", [(15, 0), (16, 7.5), (20, 11.5), (21, 21), (0, 0)])
@pytest.mark.parametrize("households", [np.nan, 0])
def test_cells_without_households(residents, expected, households):
    assert _value(residents, 2.0, households) == expected


def test_missing_numbers_count_as_0():
    assert _value(np.nan, 2.0, 5) == 0


def test_at_most_the_adjusted_residents():
    assert _value(100, 2.0, 20, 25) == 25
    assert _value(30, 2.0, np.nan, 0) == 0


def test_the_average_is_rounded_to_its_published_two_decimals_in_32_bit():
    """1.85 x 10 is 18.5, which rounds to 18; as 32-bit 1.85 it would be 18.5000002 and round to 19."""
    assert _value(28, 1.85, 10, dtype=np.float32) == 10


def test_result_is_float32_with_one_value_per_row():
    out = ro.residents_outside_households(_cells([(100, 2.0, 20, None), (3, 1.0, 1, None)]))
    assert out.dtype == np.float32 and out.tolist() == [60, 0]


def test_the_log_counts_the_missing_average_sizes_and_the_limited_residents(caplog):
    """Missing average: 0 instead of a difference, among the cells with households and at least 10 residents."""
    rows = [(100, 2.0, 20, 25), (30, 2.0, np.nan, 28), (100, 2.0, 20, None),    # 60 -> 25, 30 -> 28, 60
            (30, 0, 5, None), (12, np.nan, 5, None),                             # no average size
            (9, 0, 3, None), (30, 0, 0, None)]                                   # it would not be used
    with caplog.at_level("INFO", logger="cleancensus"):
        ro.residents_outside_households(_cells(rows))
    assert "2 of 4 cells with households and at least 10 residents have no published average size" in caplog.text
    assert "2 of 4 cells are limited to their adjusted residents, which takes away 37 residents" in caplog.text


def test_missing_column_names_file_column_and_switch(tmp_path):
    with pytest.raises(ValueError, match=r"x\.parquet.*DurchschnHHGroesse.*residents_outside_households"):
        ro.check_columns([ro.RESIDENTS], "x.parquet")
    ro.check_columns(ro.NEEDED, "x.parquet")


# --- the stage ---------------------------------------------------------------------------------

ROWS = {"home": (100, 2.0, 20), "hidden home": (30, np.nan, np.nan), "small": (6, 2.0, 3),
        "hidden mid": (17, np.nan, np.nan), "gone": (50, np.nan, np.nan)}
EXPECTED = {"home": 60, "hidden home": 30, "small": 0, "hidden mid": 8.5, "gone": 50}
SUBSET = 'mode = "subset"\nars_prefixes = ["03101"]'


def _run(tmp_path, monkeypatch, *, switch=True, fill=False, scope='mode = "national"', drop=()):
    monkeypatch.setenv("CLEANCENSUS_MAX_WORKERS", "1")
    topic = "HH_Seniorenstatus"
    parent = build_new_topic_specs("1km", names=[topic])[0]
    child = build_new_topic_specs("100m", names=[topic])[0]
    cells = _cells([(*row, None) for row in ROWS.values()])
    cells.insert(0, "GITTER_ID_100m", list(ROWS))
    cells["GITTER_ID_1km"] = ["A", "A", "A", "A", "B"]
    cells = cells.assign(is_orphan=[False, False, False, False, True], Land=3, Regierungsbezirk=1,
                         Kreis=[1, 1, 1, 1, 2])
    cells[child.child_row_total_col] = cells[HH_RAW].fillna(0)
    cells[child.child_cat_cols] = 0.0
    cells[child.child_cat_cols[0]] = cells[HH_RAW].fillna(0)
    total = cells.groupby("GITTER_ID_1km")[HH_RAW].sum()
    squares = pd.DataFrame({"GITTER_ID_1km": ["A"]})
    squares[child.parent_cat_cols] = 0.0
    for column in (child.parent_cat_cols[0], parent.child_row_total_col, parent.child_row_total_col + "_adj"):
        squares[column] = total["A"]
    (tmp_path / "c.toml").write_text(
        '[data]\ninputs_dir = "in"\noutputs_dir = "out"\nversion_tag = "t"\n'
        f'[harmonize]\ntopics = ["{topic}"]\nfill_hidden_cells = {str(fill).lower()}\n'
        f'residents_outside_households = {str(switch).lower()}\n'
        f'[scope]\n{scope}\n', encoding="utf-8")
    cfg = load_config(tmp_path / "c.toml")
    cfg.inputs_dir.mkdir()
    cfg.outputs_dir.mkdir()
    cells.drop(columns=list(drop)).to_parquet(cfg.path_100, index=False)
    squares.to_parquet(cfg.out_1, index=False)
    run_stage_b(cfg)
    path = cfg.out_100 if cfg.mode == "national" else cfg.out_100.with_name(cfg.out_100.stem + "_SUBSET.parquet")
    return pd.read_parquet(path), path


def test_national_run_appends_the_column_at_the_end(tmp_path, monkeypatch):
    out, path = _run(tmp_path, monkeypatch)
    assert out.columns[-1] == ro.COLUMN
    assert pq.read_schema(path).field(ro.COLUMN).type == "float"
    assert not out[ro.COLUMN].isna().any()
    assert dict(zip(out["GITTER_ID_100m"], out[ro.COLUMN])) == EXPECTED     # also the cell without a square


def test_subset_run_has_the_column_and_none_of_its_inputs(tmp_path, monkeypatch):
    out, path = _run(tmp_path, monkeypatch, scope=SUBSET)
    assert out[ro.COLUMN].dtype == np.float32 and not out[ro.COLUMN].isna().any()
    assert out[ro.COLUMN].iloc[0] == 60
    assert not set(ro.NEEDED) & set(out.columns)


@pytest.mark.parametrize("scope", ['mode = "national"', SUBSET])
def test_switch_off_leaves_the_former_file(tmp_path, monkeypatch, scope):
    (tmp_path / "off").mkdir()
    (tmp_path / "bare").mkdir()
    off, _ = _run(tmp_path / "off", monkeypatch, switch=False, scope=scope)
    bare, _ = _run(tmp_path / "bare", monkeypatch, switch=False, scope=scope, drop=ro.NEEDED)
    assert ro.COLUMN not in off.columns
    assert_bitwise_equal(off.drop(columns=[c for c in ro.NEEDED if c in off]), bare)


@pytest.mark.parametrize("scope", ['mode = "national"', SUBSET])
def test_missing_input_column_stops_the_run(tmp_path, monkeypatch, scope):
    with pytest.raises(ValueError, match=r"parquet.*DurchschnHHGroesse.*residents_outside_households"):
        _run(tmp_path, monkeypatch, scope=scope, drop=[ro.AVERAGE_SIZE])


def test_residents_read_for_the_other_rule_too_are_not_in_the_subset_file(tmp_path, monkeypatch):
    out, _ = _run(tmp_path, monkeypatch, fill=True, scope=SUBSET)
    assert out[ro.COLUMN].iloc[0] == 60
    assert not set(ro.NEEDED) & set(out.columns)


@pytest.mark.parametrize("scope, cells", [('mode = "national"', 4), (SUBSET, 3)])
def test_the_log_counts_the_cells_of_the_file(tmp_path, monkeypatch, caplog, scope, cells):
    """The square of "gone" lies in another district: only the national file holds it."""
    with caplog.at_level("INFO", logger="cleancensus"):
        _run(tmp_path, monkeypatch, scope=scope)
    assert any(m.startswith(f"{cells} cells with ") and m.endswith("residents outside private households")
               for m in caplog.messages), caplog.messages
