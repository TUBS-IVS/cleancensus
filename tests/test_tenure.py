"""Tests for cleancensus/tenure.py: the owner quote covers only households in dwellings.

Square A has a dormitory cell (400 households, no dwelling), a mixed cell (100 households,
40 dwellings), a normal cell and a cell just below the threshold. Square B has no such cells,
Z is an orphan dormitory. Square C lies outside of the subset and has a dormitory, too.
Every square has at least 30 households in dwellings or some rented ones: there the expected owners
([harmonize] expected_owners) are the quote times these households, as without the rule.
"""
import logging

import numpy as np
import pandas as pd
import pytest

from cleancensus.config import load_config
from cleancensus.tenure import (
    COUNT_COLS, DWG_100, DWG_ADJ_100, HH_1, HH_100, HH_ADJ_1, HH_ADJ_100, OWN_1, OWN_100, QUOTE_1,
    QUOTE_100, RENT_1, RENT_100, RENTED_1, RENTED_100, build_parent_tenure, check_tenure,
    households_beyond_dwellings, run_tenure,
)

SENIOR = "Insgesamt_Haushalte_Seniorenstatus_eines_privaten_Haushalts_100m-Gitter_adj"


def _cells():
    df = pd.DataFrame(
        [("dorm", "A", 400.0, 0.0, 0.0, False),
         ("mixed", "A", 100.0, 40.0, 50.0, False),
         ("normal", "A", 50.0, 55.0, 80.0, False),
         ("below", "A", 20.0, 11.0, 60.0, False),
         ("b1", "B", 30.0, 30.0, 0.0, False),
         ("b2", "B", 10.0, 12.0, 90.0, False),
         ("orphan", "Z", 60.0, 0.0, 0.0, True),
         ("c1", "C", 90.0, 0.0, 0.0, False),
         ("c2", "C", 10.0, 10.0, 0.0, False)],
        columns=["GITTER_ID_100m", "GITTER_ID_1km", HH_ADJ_100, DWG_ADJ_100, QUOTE_100,
                 "is_orphan"])
    df[HH_100], df[DWG_100] = df[HH_ADJ_100], df[DWG_ADJ_100]
    df[RENTED_100] = 5.0
    df[SENIOR] = df[HH_ADJ_100]
    return df


def _parents():
    return pd.DataFrame({
        "GITTER_ID_1km": ["A", "B", "C"], "GITTER_ID_10km": ["T", "T", "T"],
        QUOTE_1: [70.0, 60.0, 50.0], HH_ADJ_1: [570.0, 40.0, 100.0], HH_1: [570.0, 40.0, 100.0], RENTED_1: 5.0})


@pytest.fixture(autouse=True)
def _dashes_that_do_not_matter(monkeypatch):
    """The raw quote table lists only places without a dwelling with a dash; for others see test_owner_quote_dash."""
    monkeypatch.setattr("cleancensus.tenure.dash_cells",
                        lambda cfg, level, feature: pd.Index(["empty" if level == "1km" else "dorm"]))


@pytest.fixture(params=[(mode, rule) for mode in ("national", "subset") for rule in ("true", "false")],
                ids=lambda p: f"{p[0]}-expected_owners={p[1]}")
def result(request, tmp_path, monkeypatch):
    """Tenure columns of a full run_tenure, by cell and by square."""
    monkeypatch.setenv("CLEANCENSUS_MAX_WORKERS", "1")
    mode, rule = request.param
    scope = f'mode = "{mode}"' + ('\nars_prefixes = ["03101"]' if mode == "subset" else "")
    (tmp_path / "c.toml").write_text(
        f'[data]\ninputs_dir = "in"\noutputs_dir = "out"\n[harmonize]\nexpected_owners = {rule}\n'
        f'[scope]\n{scope}\n', encoding="utf-8")
    cfg = load_config(tmp_path / "c.toml")
    cfg.inputs_dir.mkdir()
    cfg.outputs_dir.mkdir()
    cells = _cells()
    empty = {"GITTER_ID_1km": "empty", "GITTER_ID_10km": "T", QUOTE_1: 0.0, HH_ADJ_1: 0.0}
    pd.concat([_parents(), pd.DataFrame([empty])]).to_parquet(cfg.out_1, index=False)
    path = cfg.out_100
    if mode == "subset":
        cells.to_parquet(cfg.path_100, index=False)
        path = path.with_name(path.stem + "_SUBSET.parquet")
        cells = cells[cells["GITTER_ID_1km"] != "C"].drop(columns=[QUOTE_100, RENTED_100, *COUNT_COLS])
    cells.to_parquet(path, index=False)
    run_tenure(cfg)
    return (pd.read_parquet(path).set_index("GITTER_ID_100m"),
            pd.read_parquet(cfg.out_1).set_index("GITTER_ID_1km"), cfg)


def test_selects_only_cells_with_clearly_more_households_than_dwellings():
    cells = pd.DataFrame({
        HH_ADJ_100: [400.0, 100.0, 50.0, 20.0, 30.0, 15.0],
        DWG_ADJ_100: [0.0, 40.0, 55.0, 11.0, np.nan, 5.0]})
    cells[HH_100], cells[DWG_100] = cells[HH_ADJ_100], cells[DWG_ADJ_100]
    np.testing.assert_array_equal(
        households_beyond_dwellings(cells), [400, 60, 0, 0, 30, 10])


def test_a_surplus_that_only_the_scaling_creates_does_not_count():
    cells = pd.DataFrame({HH_ADJ_100: [17.7], DWG_ADJ_100: [3.0], HH_100: [3.0], DWG_100: [3.0]})
    np.testing.assert_array_equal(households_beyond_dwellings(cells), [0])


def test_households_beyond_dwellings_never_own(result):
    cells, _, _ = result
    assert cells.loc["dorm", OWN_100] == 0
    assert cells.loc["orphan", OWN_100] == 0
    assert cells.loc["mixed", OWN_100] <= 40 + 1e-3


def test_owner_and_renter_still_sum_to_all_households(result):
    cells, squares, _ = result
    households = _cells().set_index("GITTER_ID_100m")[HH_ADJ_100].reindex(cells.index)
    np.testing.assert_allclose(cells[OWN_100] + cells[RENT_100], households, atol=1e-3)
    np.testing.assert_allclose(squares[OWN_1] + squares[RENT_1], squares[HH_ADJ_1], atol=1e-3)


def test_square_applies_the_quote_to_households_in_dwellings(result):
    cells, squares, _ = result
    assert squares.loc["A", OWN_1] == pytest.approx(0.7 * (40 + 50 + 20), abs=1e-3)
    assert squares.loc["B", OWN_1] == pytest.approx(0.6 * 40, abs=1e-3)
    # Also in subset mode, where the cells of square C are not part of the run.
    assert squares.loc["C", OWN_1] == pytest.approx(0.5 * 10, abs=1e-3)
    sums = cells.groupby("GITTER_ID_1km")[OWN_100].sum()
    np.testing.assert_allclose(sums[["A", "B"]], squares[OWN_1][["A", "B"]], atol=1e-2)


def test_sanity_checks_accept_the_result_and_catch_the_old_error(result, caplog, monkeypatch):
    cells, _, cfg = result
    national = cfg.mode == "national"
    # The national owner share of real data does not apply to this toy grid.
    assert check_tenure(cfg) == (1 if national else 0)
    path = cfg.out_100 if national else cfg.out_100.with_name(cfg.out_100.stem + "_SUBSET.parquet")
    cells.loc["dorm", [OWN_100, RENT_100]] = [280.0, 120.0]
    cells.reset_index().to_parquet(path, index=False)
    monkeypatch.setattr(logging.getLogger("cleancensus"), "propagate", True)
    with caplog.at_level("INFO", logger="cleancensus"):
        assert check_tenure(cfg) > (1 if national else 0)
    assert "--from extend --force" in caplog.text


def test_checks_run_without_the_topic_of_the_senior_comparison(result, caplog, monkeypatch):
    monkeypatch.setattr(logging.getLogger("cleancensus"), "propagate", True)
    cells, _, cfg = result
    national = cfg.mode == "national"
    path = cfg.out_100 if national else cfg.out_100.with_name(cfg.out_100.stem + "_SUBSET.parquet")
    cells.reset_index().drop(columns=SENIOR).to_parquet(path, index=False)
    with caplog.at_level("INFO", logger="cleancensus"):
        assert check_tenure(cfg) == (1 if national else 0)
    assert "Seniorenstatus comparison left out" in caplog.text


def test_outputs_of_an_older_version_fail_with_a_hint(result, caplog, monkeypatch):
    monkeypatch.setattr(logging.getLogger("cleancensus"), "propagate", True)
    cells, _, cfg = result
    path = cfg.out_100 if cfg.mode == "national" else cfg.out_100.with_name(
        cfg.out_100.stem + "_SUBSET.parquet")
    cells.reset_index().drop(columns=DWG_ADJ_100).to_parquet(path, index=False)
    with caplog.at_level("INFO", logger="cleancensus"):
        assert check_tenure(cfg) == 1
    assert "--from extend --force" in caplog.text


def test_parent_fill_uses_households_in_dwellings_as_weights():
    parents = pd.DataFrame({
        "GITTER_ID_1km": ["A", "B", "C"], "GITTER_ID_10km": ["T"] * 3,
        QUOTE_1: [100.0, 20.0, 0.0], HH_ADJ_1: [1000.0, 30.0, 50.0]})
    inside = pd.Series({"A": 10.0})
    out = build_parent_tenure(parents, inside)
    # Square C has no quote: (100 % x 10 + 20 % x 30) / 40 = 40 %.
    np.testing.assert_allclose(out[OWN_1], [10.0, 6.0, 20.0], atol=1e-4)
    np.testing.assert_allclose(out[RENT_1], [990.0, 24.0, 30.0], atol=1e-4)


@pytest.mark.parametrize("column", [HH_ADJ_100, DWG_ADJ_100, OWN_100, SENIOR])
def test_missing_value_fails_the_checks_by_name(result, caplog, monkeypatch, column):
    monkeypatch.setattr(logging.getLogger("cleancensus"), "propagate", True)
    cells, _, cfg = result
    national = cfg.mode == "national"
    path = cfg.out_100 if national else cfg.out_100.with_name(cfg.out_100.stem + "_SUBSET.parquet")
    cells.loc["normal", column] = np.nan
    cells.reset_index().to_parquet(path, index=False)
    with caplog.at_level("INFO", logger="cleancensus"):
        assert check_tenure(cfg) > (1 if national else 0)
    assert f"[FAIL] no NaN {column}: 1" in caplog.text
