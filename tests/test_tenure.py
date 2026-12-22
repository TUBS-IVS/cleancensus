"""Tests for cleancensus/tenure.py: the owner quote covers only households in dwellings.

One 1 km square with a dormitory cell (400 households, no dwelling), a mixed cell (100
households, 40 dwellings), a normal cell and a cell just below the threshold, one square
without such cells, and one orphan dormitory.
"""
import numpy as np
import pandas as pd
import pytest

from cleancensus.config import load_config
from cleancensus.tenure import (
    DWG_ADJ_100, HH_ADJ_1, HH_ADJ_100, OWN_1, OWN_100, QUOTE_1, QUOTE_100, RENT_1, RENT_100,
    build_parent_tenure, check_tenure, households_outside_dwellings, run_tenure,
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
         ("orphan", "Z", 60.0, 0.0, 0.0, True)],
        columns=["GITTER_ID_100m", "GITTER_ID_1km", HH_ADJ_100, DWG_ADJ_100, QUOTE_100,
                 "is_orphan"])
    df[SENIOR] = df[HH_ADJ_100]
    return df


def _parents():
    return pd.DataFrame({
        "GITTER_ID_1km": ["A", "B"], "GITTER_ID_10km": ["T", "T"],
        QUOTE_1: [70.0, 60.0], HH_ADJ_1: [570.0, 40.0]})


@pytest.fixture(params=["national", "subset"])
def result(request, tmp_path, monkeypatch):
    """Tenure columns of a full run_tenure, by cell and by square."""
    monkeypatch.setenv("CLEANCENSUS_MAX_WORKERS", "1")
    scope = f'mode = "{request.param}"' + (
        '\nars_prefixes = ["03101"]' if request.param == "subset" else "")
    (tmp_path / "c.toml").write_text(
        f'[data]\ninputs_dir = "in"\noutputs_dir = "out"\n[scope]\n{scope}\n', encoding="utf-8")
    cfg = load_config(tmp_path / "c.toml")
    cfg.inputs_dir.mkdir()
    cfg.outputs_dir.mkdir()
    cells = _cells()
    _parents().to_parquet(cfg.out_1, index=False)
    path = cfg.out_100
    if request.param == "subset":
        cells.to_parquet(cfg.path_100, index=False)
        path = path.with_name(path.stem + "_SUBSET.parquet")
        cells = cells.drop(columns=[QUOTE_100, HH_ADJ_100, DWG_ADJ_100])
    cells.to_parquet(path, index=False)
    run_tenure(cfg)
    return (pd.read_parquet(path).set_index("GITTER_ID_100m"),
            pd.read_parquet(cfg.out_1).set_index("GITTER_ID_1km"), cfg)


def test_selects_only_cells_with_clearly_more_households_than_dwellings():
    households = pd.Series([400.0, 100.0, 50.0, 20.0, 30.0, 15.0])
    dwellings = pd.Series([0.0, 40.0, 55.0, 11.0, np.nan, 5.0])
    np.testing.assert_array_equal(
        households_outside_dwellings(households, dwellings), [400, 60, 0, 0, 30, 10])


def test_households_outside_dwellings_never_own(result):
    cells, _, _ = result
    assert cells.loc["dorm", OWN_100] == 0
    assert cells.loc["orphan", OWN_100] == 0
    assert cells.loc["mixed", OWN_100] <= 40 + 1e-3


def test_owner_and_renter_still_sum_to_all_households(result):
    cells, squares, _ = result
    households = _cells().set_index("GITTER_ID_100m")[HH_ADJ_100]
    np.testing.assert_allclose(cells[OWN_100] + cells[RENT_100], households, atol=1e-3)
    np.testing.assert_allclose(squares[OWN_1] + squares[RENT_1], squares[HH_ADJ_1], atol=1e-3)


def test_square_applies_the_quote_to_households_in_dwellings(result):
    cells, squares, _ = result
    assert squares.loc["A", OWN_1] == pytest.approx(0.7 * (40 + 50 + 20), abs=1e-3)
    assert squares.loc["B", OWN_1] == pytest.approx(0.6 * 40, abs=1e-3)
    sums = cells.groupby("GITTER_ID_1km")[OWN_100].sum()
    np.testing.assert_allclose(sums[["A", "B"]], squares[OWN_1][["A", "B"]], atol=1e-2)


def test_sanity_checks_accept_the_result_and_catch_the_old_error(result):
    cells, _, cfg = result
    national = cfg.mode == "national"
    # The national owner share of real data does not apply to this toy grid.
    assert check_tenure(cfg) == (1 if national else 0)
    path = cfg.out_100 if national else cfg.out_100.with_name(cfg.out_100.stem + "_SUBSET.parquet")
    cells.loc["dorm", [OWN_100, RENT_100]] = [280.0, 120.0]
    cells.reset_index().to_parquet(path, index=False)
    assert check_tenure(cfg) > (1 if national else 0)


def test_parent_fill_uses_households_in_dwellings_as_weights():
    parents = pd.DataFrame({
        "GITTER_ID_1km": ["A", "B", "C"], "GITTER_ID_10km": ["T"] * 3,
        QUOTE_1: [100.0, 20.0, 0.0], HH_ADJ_1: [1000.0, 30.0, 50.0]})
    inside = pd.Series({"A": 10.0})
    out = build_parent_tenure(parents, inside)
    # Square C has no quote: (100 % x 10 + 20 % x 30) / 40 = 40 %.
    np.testing.assert_allclose(out[OWN_1], [10.0, 6.0, 20.0], atol=1e-4)
    np.testing.assert_allclose(out[RENT_1], [990.0, 24.0, 30.0], atol=1e-4)
