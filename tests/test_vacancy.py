"""Unit tests for cleancensus/vacancy.py.

Tests cover:
- Derivation arithmetic at 1km (clip, signal rule, occupied+vacant == anchor)
- Signal rule: quote==0 & dwellings>0 yields zeros (parent-share fill handled downstream)
- Cells without a rate: dwellings against households ([harmonize] vacancy_gaps_from_households)
- Config: derived_vacancy defaults to False
- Stage order: vacancy appears after tenure, before sanity in STAGE_NAMES
"""
import logging
import textwrap

import numpy as np
import pandas as pd
import pytest

from cleancensus.config import load_config
from cleancensus.stages import read_fit, write_frame
from cleancensus.tenure import COUNT_COLS, QUOTE_100 as OWNER_QUOTE_100, run_tenure
from cleancensus.vacancy import (
    build_parent_vacancy,
    check_vacancy,
    run_vacancy,
    QUOTE_1,
    QUOTE_100,
    DWG_1,
    DWG_100,
    DWG_ADJ_1,
    DWG_ADJ_100,
    HH_1,
    HH_100,
    OCC_1,
    OCC_100,
    VAC_1,
    VAC_100,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_df1(quotes, dwg_adj, g10=None):
    """Build a minimal 1km DataFrame for build_parent_vacancy."""
    n = len(quotes)
    return pd.DataFrame({
        "GITTER_ID_1km": [f"1kmN{i}E{i}" for i in range(n)],
        "GITTER_ID_10km": g10 if g10 is not None else ["10kmA"] * n,
        QUOTE_1: quotes,
        DWG_ADJ_1: dwg_adj,
    })


# ---------------------------------------------------------------------------
# Arithmetic tests
# ---------------------------------------------------------------------------

def test_basic_derivation():
    """quote=10 & dwg=100 -> vacant=10, occupied=90."""
    df = _make_df1(quotes=[10.0], dwg_adj=[100.0])
    result = build_parent_vacancy(df)
    assert float(result[VAC_1].iloc[0]) == pytest.approx(10.0, abs=0.01)
    assert float(result[OCC_1].iloc[0]) == pytest.approx(90.0, abs=0.01)


def test_sum_equals_anchor():
    """occupied + vacant == DWG_adj for all rows."""
    quotes = [0.0, 5.0, 10.0, 50.0, 0.0]
    dwg = [0.0, 200.0, 100.0, 50.0, 300.0]
    df = _make_df1(quotes=quotes, dwg_adj=dwg)
    result = build_parent_vacancy(df)
    total = result[OCC_1] + result[VAC_1]
    adj = pd.to_numeric(result[DWG_ADJ_1], errors="coerce").fillna(0.0)
    np.testing.assert_allclose(total.values, adj.values, atol=0.1)


def test_quote_clipped_above_100():
    """quote > 100 is clipped to 100; vacant <= dwg always."""
    df = _make_df1(quotes=[150.0], dwg_adj=[100.0])
    result = build_parent_vacancy(df)
    assert float(result[VAC_1].iloc[0]) <= float(result[DWG_ADJ_1].iloc[0]) + 0.01
    assert float(result[OCC_1].iloc[0]) >= -0.01


def test_zero_dwellings_yields_zero():
    """quote=5 & dwg=0 -> both occupied and vacant are 0."""
    df = _make_df1(quotes=[5.0], dwg_adj=[0.0])
    result = build_parent_vacancy(df)
    assert float(result[VAC_1].iloc[0]) == pytest.approx(0.0, abs=0.01)
    assert float(result[OCC_1].iloc[0]) == pytest.approx(0.0, abs=0.01)


def test_signal_rule_zero_quote_with_dwellings():
    """quote==0 & dwg>0 -> no local signal; group-mean fill is applied.
    With a single 10km group, the fill uses the group mean of the signal cells."""
    # Cell 0: has signal (quote=10, dwg=100)
    # Cell 1: no signal (quote=0, dwg=50) -> gets group mean fill
    df = _make_df1(
        quotes=[10.0, 0.0],
        dwg_adj=[100.0, 50.0],
        g10=["10kmA", "10kmA"],
    )
    result = build_parent_vacancy(df)
    # Group mean = 10.0 (only cell 0 has signal)
    # Cell 1: vacant = 10.0/100 * 50 = 5.0
    assert float(result[VAC_1].iloc[1]) == pytest.approx(5.0, abs=0.1)
    assert float(result[OCC_1].iloc[1]) == pytest.approx(45.0, abs=0.1)


def test_no_negatives():
    """Occupied (dwg - vacant) is always clipped to >= 0."""
    # Even if due to float error the subtraction would go negative, clip guards it.
    quotes = [100.0, 99.9, 0.1, 50.0]
    dwg = [100.0, 100.0, 100.0, 0.0]
    df = _make_df1(quotes=quotes, dwg_adj=dwg)
    result = build_parent_vacancy(df)
    assert float(result[OCC_1].min()) >= -0.01


def test_output_dtype_float32():
    """Output columns are float32."""
    df = _make_df1(quotes=[4.3], dwg_adj=[1000.0])
    result = build_parent_vacancy(df)
    assert result[VAC_1].dtype == np.float32
    assert result[OCC_1].dtype == np.float32


# ---------------------------------------------------------------------------
# Squares and cells without a rate
# ---------------------------------------------------------------------------

def test_square_without_a_rate_follows_dwellings_and_households():
    squares = pd.DataFrame({
        "GITTER_ID_10km": "T", QUOTE_1: [10.0, 0.0, 0.0, 0.0, 0.0, 0.0],
        DWG_ADJ_1: [100.0, 50.4, 50.4, 50.4, 0.3, 0.0],
        DWG_1: [100.0, 50.0, 50.0, 50.0, 0.0, 0.0], HH_1: [80.0, 50.0, 48.0, 52.0, 5.0, 3.0],
        "GITTER_ID_1km": ["rate", "equal", "more", "fewer", "few", "empty"]})
    out = build_parent_vacancy(squares.copy(), pd.Series(dtype=float))
    # Its rate; as many dwellings as households; two more; two fewer; never more than there are; no dwelling at all.
    np.testing.assert_allclose(out[VAC_1], [10.0, 0.0, 0.6, 0.35, 0.3, 0.0], atol=1e-6)
    # What the cells publish is the least a square without a rate holds. Its own rate comes first.
    out = build_parent_vacancy(squares, pd.Series(
        {"rate": 12.0, "equal": 3.0, "more": 0.2, "fewer": 0.5, "few": 4.0}))
    np.testing.assert_allclose(out[VAC_1], [10.0, 3.0, 0.6, 0.5, 0.3, 0.0], atol=1e-6)
    np.testing.assert_allclose(out[OCC_1] + out[VAC_1], out[DWG_ADJ_1], atol=1e-5)
    assert out[VAC_1].dtype == out[OCC_1].dtype == np.float32


# cell: square, dwellings, households, published rate (0: none)
CELLS = {"rate": ("A", 20, 16, 20.0), "block": ("A", 100, 100, 0.0), "differs": ("A", 100, 97, 0.0),
         "small": ("A", 4, 4, 0.0), "e1": ("E", 30, 30, 0.0), "e2": ("E", 10, 10, 0.0), "n1": ("N", 12, 12, 0.0),
         "p1": ("P", 10, 10, 30.0), "p2": ("P", 24, 24, 0.0)}


def _run_cells(root, mode, switch):
    """run_vacancy on nine cells. Square A has a rate of 2.2 %, E 5 % but in no cell, N none, P only in a cell.

    The subset leaves out square E."""
    root.mkdir()
    (root / "c.toml").write_text(
        f'[data]\ninputs_dir = "in"\noutputs_dir = "out"\n[harmonize]\nderived_vacancy = true\n'
        f'vacancy_gaps_from_households = {switch}\n[scope]\nmode = "{mode}"\n'
        + 'ars_prefixes = ["03101"]\n' * (mode == "subset"), encoding="utf-8")
    cfg = load_config(root / "c.toml")
    cfg.inputs_dir.mkdir()
    cfg.outputs_dir.mkdir()
    cells = pd.DataFrame(CELLS.values(), columns=["GITTER_ID_1km", DWG_100, HH_100, QUOTE_100])
    cells[[DWG_100, HH_100]] = cells[[DWG_100, HH_100]].astype(float)
    cells[DWG_ADJ_100], cells["is_orphan"] = cells[DWG_100], False
    squares = cells.groupby("GITTER_ID_1km")[[DWG_100, HH_100, DWG_ADJ_100]].sum().reset_index()
    squares.columns = ["GITTER_ID_1km", DWG_1, HH_1, DWG_ADJ_1]
    squares.assign(GITTER_ID_10km="T", **{QUOTE_1: [2.2, 5.0, 0.0, 0.0]}).to_parquet(cfg.out_1, index=False)
    path, listed = cfg.out_100, list(CELLS)
    if mode == "subset":
        cells.to_parquet(cfg.path_100, index=False)
        path = path.with_name(path.stem + "_SUBSET.parquet")
        inside = cells["GITTER_ID_1km"] != "E"
        listed = [name for name, used in zip(CELLS, inside) if used]
        cells = cells.loc[inside, ["GITTER_ID_1km", "is_orphan"]]
    cells.to_parquet(path, index=False)
    run_vacancy(cfg)
    assert read_fit(cfg.out_1) == read_fit(path) == {"vacancy_gaps_from_households": switch == "true"}
    out = pd.read_parquet(path)
    assert set(out) - set(cells) == {VAC_100, OCC_100} | ({QUOTE_100, DWG_ADJ_100} if mode == "subset" else set())
    return out.set_axis(listed), pd.read_parquet(cfg.out_1).set_index("GITTER_ID_1km"), cfg


def test_vacant_dwellings_go_where_the_counts_show_them(tmp_path, monkeypatch):
    monkeypatch.setenv("CLEANCENSUS_MAX_WORKERS", "1")
    now, squares, _ = _run_cells(tmp_path / "on", "national", "true")
    former, _, _ = _run_cells(tmp_path / "off", "national", "false")
    # Before, the full block got vacant dwellings at the rate of its square, and the cell with a rate lost them.
    assert former.loc["block", VAC_100] > 0.8 and former.loc["rate", VAC_100] < 3.2
    assert now.loc["block", VAC_100] < 0.05
    assert now.loc["rate", VAC_100] == pytest.approx(4.0, abs=0.2)
    assert now.loc["differs", VAC_100] == pytest.approx(0.9, abs=0.05)
    # No cell of E shows a vacant dwelling, but the square has two: they are shared out by size.
    np.testing.assert_allclose(now.loc[["e1", "e2"], VAC_100], [1.5, 0.5], atol=1e-2)
    assert now.loc["n1", VAC_100] == squares.loc["N", VAC_1] == 0
    # P has no rate and as many households as dwellings, but one of its cells publishes three vacant dwellings.
    assert squares.loc["P", VAC_1] == pytest.approx(3.0)
    np.testing.assert_allclose(now.loc[["p1", "p2"], VAC_100], [3.0, 0.0], atol=0.02)
    np.testing.assert_allclose(now[VAC_100] + now[OCC_100], [n for _, n, _, _ in CELLS.values()], atol=1e-3)
    np.testing.assert_allclose(now[VAC_100].groupby([s for s, *_ in CELLS.values()]).sum(), squares[VAC_1], atol=1e-2)


def test_fewer_dwellings_than_households_hide_fewer_vacant_ones(tmp_path, monkeypatch):
    monkeypatch.setenv("CLEANCENSUS_MAX_WORKERS", "1")
    monkeypatch.setitem(CELLS, "small", ("A", 40, 42, 0.0))   # 5.72 vacant in the square, 4 + 0.9 + 0.4 in its cells
    monkeypatch.setitem(CELLS, "n1", ("N", 12, 15, 0.0))
    now, squares, _ = _run_cells(tmp_path / "on", "national", "true")
    assert now.loc["small", VAC_100] / now.loc["differs", VAC_100] == pytest.approx(0.4 / 0.9, rel=0.02)
    assert now.loc["n1", VAC_100] == pytest.approx(0.35, abs=1e-3)
    assert squares.loc["N", VAC_1] == pytest.approx(0.35)
    np.testing.assert_allclose(now[VAC_100].groupby([s for s, *_ in CELLS.values()]).sum(), squares[VAC_1], atol=1e-2)


@pytest.mark.parametrize("switch", ["true", "false"])
def test_a_subset_has_the_values_of_the_national_run(tmp_path, monkeypatch, switch):
    monkeypatch.setenv("CLEANCENSUS_MAX_WORKERS", "1")
    national, squares, _ = _run_cells(tmp_path / "national", "national", switch)
    subset, squares_too, cfg = _run_cells(tmp_path / "subset", "subset", switch)
    assert len(subset) == len(national) - 2
    pd.testing.assert_frame_equal(subset[[VAC_100, OCC_100]], national.loc[subset.index, [VAC_100, OCC_100]])
    pd.testing.assert_frame_equal(squares_too, squares)
    assert check_vacancy(cfg) == 0


# ---------------------------------------------------------------------------
# Config wiring
# ---------------------------------------------------------------------------

def test_derived_vacancy_default_true(tmp_path):
    """derived_vacancy defaults to True when not set in config."""
    p = tmp_path / "config.toml"
    p.write_text("", encoding="utf-8")
    from cleancensus.config import load_config
    cfg = load_config(p)
    assert cfg.derived_vacancy is True


def test_derived_vacancy_can_be_switched_off(tmp_path):
    """derived_vacancy=false in [harmonize] is parsed correctly."""
    p = tmp_path / "config.toml"
    p.write_text(textwrap.dedent("""
        [harmonize]
        derived_vacancy = false
    """), encoding="utf-8")
    from cleancensus.config import load_config
    cfg = load_config(p)
    assert cfg.derived_vacancy is False


# ---------------------------------------------------------------------------
# Stage order
# ---------------------------------------------------------------------------

def test_stage_order_vacancy_after_tenure_before_sanity():
    from cleancensus.pipeline import STAGE_NAMES
    names = list(STAGE_NAMES)
    assert "vacancy" in names
    assert names.index("vacancy") > names.index("tenure")
    assert names.index("vacancy") < names.index("sanity")


def test_registry_includes_vacancy():
    from cleancensus.pipeline import STAGE_NAMES
    assert STAGE_NAMES == (
        "merge", "denoise", "totals", "ages_1km", "ages_100m", "gemeinde", "gender", "topics8_1km",
        "topics8_100m", "aggs", "regiostar", "extend_1km", "extend_100m", "tenure", "vacancy",
        "sanity",
    )


# ---------------------------------------------------------------------------
# Settings of the fit in the files
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("mode", ["national", "subset"])
def test_tenure_and_vacancy_keep_the_settings_of_the_fit(tmp_path, monkeypatch, mode):
    """Both rewrite the 1 km and the 100 m file; everything but the settings is as without them."""
    from tests import test_tenure

    monkeypatch.setenv("CLEANCENSUS_MAX_WORKERS", "1")
    settings = {"1km": {"two_level_topics": True, "of": "1km"}, "100m": {"two_level_topics": False, "of": "100m"}}
    results = {}
    for name in ("stored", "former"):
        root = tmp_path / name
        root.mkdir()
        (root / "c.toml").write_text(
            '[data]\ninputs_dir = "in"\noutputs_dir = "out"\n'
            '[harmonize]\nowner_quote_dash_as_zero = false\n[scope]\n'
            f'mode = "{mode}"\n' + 'ars_prefixes = ["03101"]\n' * (mode == "subset"), encoding="utf-8")
        cfg = load_config(root / "c.toml")
        cfg.inputs_dir.mkdir()
        cfg.outputs_dir.mkdir()
        squares = test_tenure._parents().assign(**{
            QUOTE_1: 5.0, DWG_ADJ_1: [106.0, 42.0, 10.0], DWG_1: [106.0, 42.0, 10.0], HH_1: [570.0, 40.0, 100.0]})
        cells = test_tenure._cells().assign(**{QUOTE_100: 4.0})
        path = cfg.out_100
        if mode == "subset":
            cells.to_parquet(cfg.path_100, index=False)
            path = path.with_name(path.stem + "_SUBSET.parquet")
            cells = cells[cells["GITTER_ID_1km"] != "C"].drop(columns=[OWNER_QUOTE_100, QUOTE_100, *COUNT_COLS])
        files = {"1km": cfg.out_1, "100m": path}
        for level, frame in (("1km", squares), ("100m", cells)):
            if name == "stored":
                write_frame(frame, files[level], settings[level])
            else:
                frame.to_parquet(files[level], index=False)
        own = {}
        for run, setting in ((run_tenure, {"owner_quote_dash_as_zero": False, "expected_owners": False}),
                             (run_vacancy, {"vacancy_gaps_from_households": True})):
            run(cfg)
            own.update(setting)
            for level, file in files.items():
                assert read_fit(file) == {**(settings[level] if name == "stored" else {}), **own}
        results[name] = [pd.read_parquet(f) for f in files.values()]
        for run in (run_tenure, run_vacancy):  # again on the finished files: same columns, same values
            run(cfg)
        for file, first in zip(files.values(), results[name], strict=True):
            pd.testing.assert_frame_equal(pd.read_parquet(file), first, check_exact=True)
    for stored, former in zip(*results.values(), strict=True):
        assert VAC_1 in stored or "LeerstehendWhg_Leerstand_100m-Gitter" in stored
        pd.testing.assert_frame_equal(stored, former, check_exact=True)


# ---------------------------------------------------------------------------
# The stage on a small national file
# ---------------------------------------------------------------------------

@pytest.fixture
def finished(tmp_path, monkeypatch):
    """Config of a national run whose vacancy stage is finished."""
    monkeypatch.setenv("CLEANCENSUS_MAX_WORKERS", "1")
    (tmp_path / "c.toml").write_text('[data]\noutputs_dir = "out"\n', encoding="utf-8")
    cfg = load_config(tmp_path / "c.toml")
    cfg.outputs_dir.mkdir()
    _make_df1([4.0, 5.0], [100.0, 60.0]).assign(**{
        "GITTER_ID_1km": ["A", "B"], DWG_1: [100.0, 60.0], HH_1: [96.0, 57.0]}).to_parquet(cfg.out_1, index=False)
    pd.DataFrame({
        "GITTER_ID_100m": ["a1", "a2", "b1", "b2"], "GITTER_ID_1km": ["A", "A", "B", "B"],
        "is_orphan": False, QUOTE_100: [5.0, 0.0, 0.0, 10.0],
        DWG_ADJ_100: [70.0, 30.0, 40.0, 20.0], DWG_100: [70.0, 30.0, 40.0, 20.0],
        HH_100: [66.0, 30.0, 40.0, 18.0]}).to_parquet(cfg.out_100, index=False)
    run_vacancy(cfg)
    return cfg


@pytest.mark.parametrize("column", [DWG_ADJ_100, OCC_100, VAC_100])
def test_missing_value_fails_the_checks_by_name(finished, caplog, monkeypatch, column):
    assert check_vacancy(finished) == 0
    cells = pd.read_parquet(finished.out_100)
    cells.loc[1, column] = np.nan
    cells.to_parquet(finished.out_100, index=False)
    monkeypatch.setattr(logging.getLogger("cleancensus"), "propagate", True)
    with caplog.at_level("INFO", logger="cleancensus"):
        assert check_vacancy(finished) > 0
    assert f"[FAIL] no NaN {column}: 1" in caplog.text
