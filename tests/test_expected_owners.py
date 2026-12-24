"""Every row gets the owner households expected for its kind of row ([harmonize] expected_owners).

First the rule table, then the stage on a small census. Its cells and squares name the line of the table they
stand for. The subset leaves out square C, which lies in the middle of the file.
"""
from __future__ import annotations

from dataclasses import replace

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from cleancensus import z22
from cleancensus.config import load_config
from cleancensus.expected_owners import RENTED, owner_share
from cleancensus.stages import read_fit
from cleancensus.tenure import (
    COUNT_COLS, DWG_100, DWG_ADJ_100, HH_1, HH_100, HH_ADJ_1, HH_ADJ_100, OWN_1, OWN_100, QUOTE_1, QUOTE_100,
    RENT_1, RENT_100, check_tenure, run_tenure,
)
from tests._bitwise import assert_bitwise_equal
from tests.reference import tenure_9292b18 as before

RENTED_1, RENTED_100 = f"{RENTED}_1km-Gitter", f"{RENTED}_100m-Gitter"
NO = np.nan


# --- the rule table ----------------------------------------------------------------------------

@pytest.mark.parametrize("quote, dash, households, rented, owners", [
    (NO, True, 3, 0, 1), (NO, True, 4, 0, 1.6), (NO, True, 20, 0, 3.2), (NO, True, 30, 0, 0),
    (NO, True, 5, 3, 1.5), (NO, True, 5, 4, 0),
    (100, False, 3, 0, 2.8), (100, False, 6, 0, 5.6), (100, False, 7, 0, 6.2), (100, False, 30, 0, 30),
    (50, False, 10, 0, 6), (95, False, 10, 0, 10), (50, False, 10, 5, 5), (50, False, 30, 0, 15),
    (NO, False, 8, 0, 4),
    # The tables of the pipeline hold 0 for a missing quote, and a missing number of rented dwellings is none.
    (0, True, 20, 0, 3.2), (0, False, 8, 3, 4), (50, False, 10, NO, 6),
    # A rounded 100 % is one, with rented dwellings, too; just below it is a quote like any other.
    (99.995, False, 10, 4, 9.2), (99.99, False, 10, 4, 9.999),
    # Households within the rooms table are fractional: the classes are intervals.
    (100, False, 4.9, 0, 4.7), (100, False, 5, 0, 4.6), (100, False, 6.9, 0, 6.5), (100, False, 29.9, 0, 29.1),
    (50, False, 29.9, 0, 15.95), (NO, True, 3.9, 0, 1), (NO, True, 29.9, 0, 3.2), (NO, True, 5.5, 4, 1.5),
])
def test_the_rule_table(quote, dash, households, rented, owners):
    share = owner_share(np.array([quote]), np.array([dash]), np.array([households]), np.array([rented]))
    np.testing.assert_allclose(share * households, [owners], atol=1e-9)


@pytest.mark.parametrize("quote, dash, rented", [(NO, False, 0), (NO, True, 0), (NO, True, 5), (40, False, 0),
                                                 (100, False, 0)])
def test_a_row_without_a_published_number_of_households(quote, dash, rented):
    rows = [np.repeat(value, 2) for value in (quote, dash)]
    np.testing.assert_array_equal(owner_share(*rows, np.array([0, NO]), np.repeat(rented, 2)), [0.84, 0.84])


@pytest.mark.parametrize("quote, dash, rented", [(NO, False, 0), (NO, True, 0), (40, False, 0), (100, False, 0)])
def test_fewer_than_three_households_count_like_three(quote, dash, rented):
    """The census publishes no 1 and no 2, but the households of a square within the rooms table can be fewer."""
    rows = [np.repeat(value, 3) for value in (quote, dash)]
    share = owner_share(*rows, np.array([0.1, 2.0, 3.0]), np.repeat(rented, 3))
    np.testing.assert_array_equal(share, share[2])


def test_the_share_stays_between_zero_and_one():
    grid = np.meshgrid([NO, 0, 0.01, 50, 99.99, 100], [False, True], [0, 0.01, 1, 3, 4.5, 8, 29, 30, 1e4],
                       [0, 0.5, 3, 8, 40, 2e4])
    quote, dash, households, rented = (axis.ravel() for axis in grid)
    share = owner_share(quote, dash.astype(bool), households, rented)
    assert share.shape == quote.shape and share.min() >= 0 and share.max() <= 1


# --- the stage ---------------------------------------------------------------------------------

# name: square, households (published, adjusted), dwellings (published, adjusted), quote (None: dash, NO: not
# listed), rented dwellings, expected owners
CELLS = {
    "block": ("A", 100, 110.0, 100, 110.0, None, 100, 0.0),
    "quote": ("A", 6, 6.6, 6, 6.6, 50.0, 3, 3.3),
    "houses": ("A", 40, 44.0, 40, 44.0, 90.0, 4, 39.6),
    "full": ("A", 5, 6.0, 5, 6.0, 100.0, 0, 0.92 * 6.0),
    "dash": ("A", 4, 4.4, 4, 4.4, None, 0, 1.76),
    "dash rented": ("A", 8, 8.8, 8, 8.8, None, 4, 1.65),
    "not listed": ("A", 10, 11.0, 10, 11.0, NO, 3, 5.5),
    "hidden dash": ("H", 0, 1.2, 0, 1.2, None, 0, 0.84 * 1.2),
    "hidden quote": ("H", 0, 2.3, 0, 2.3, 100.0, 0, 0.84 * 2.3),
    "c": ("C", 50, 50.0, 12, 12.0, 40.0, 0, 5.8),
    "hidden": ("H", 0, 1.5, 0, 1.5, NO, 0, 0.84 * 1.5),
    "rest": ("H", 20, 21.0, 20, 21.0, 40.0, 12, 8.4),
    # Households beyond the dwellings are renters; the others follow the 20 published dwellings, not the 100 households.
    "dorm": ("D", 400, 410.0, 0, 0.0, None, 0, 0.0),
    "beside": ("D", 100, 104.0, 20, 20.8, 50.0, 0, 11.44),
    "near": ("D", 40, 40.0, 40, 40.0, 50.0, 20, 20.0),
    "n": ("N", 12, 12.0, 12, 12.0, None, 0, 3.2),
    "u": ("U", 10, 10.0, 10, 10.0, NO, 4, 5.0),
    "p1": ("P", 10, 10.0, 10, 10.0, 30.0, 0, None),
    "p2": ("P", 50, 50.0, 50, 50.0, None, 50, None),
    "z": ("Z", 0, 3.0, 0, 3.0, NO, 0, 2.52),
    "small": ("M", 6, 6.6, 6, 6.6, 50.0, 3, 3.3),
    "large": ("M", 100, 110.0, 100, 110.0, 85.0, 20, 93.5),
    "orphan": ("O", 10, 10.0, 10, 10.0, 60.0, 4, 6.0),
}
# name: published households, quote, rented dwellings, expected owners. The quotes of A, H, D and M fit their cells.
SQUARES = {
    "A": (173, 100 * 57.33 / 190.8, 114, 57.33), "H": (24, 100 * 12.6 / 26, 12, 12.6),
    # 12 of its 50 households are within the rooms table: 40 % of them own, and one more.
    "C": (50, 40.0, 0, 5.8),
    "D": (540, 100 * 31.44 / 60.8, 20, 31.44),
    "N": (12, None, 0, 3.2), "U": (10, NO, 4, 5.0),
    # Nobody owns in P by its own dash, but 30 % of 10 households do in p1: the published owners, without the one more.
    "P": (60, None, 50, 3.0),
    "Z": (0, 70.0, 0, 2.52),
    "M": (106, 100 * 96.8 / 116.6, 23, 96.8),
}
ID_1 = {s: z22.make_gitter_id(4337500 + 1000 * i, 2689500, "1km") for i, s in enumerate([*SQUARES, "O"])}
ID_100 = {c: z22.make_gitter_id(4337050 + 100 * i, 2689150, "100m") for i, c in enumerate(CELLS)}
MODES = pytest.mark.parametrize("mode", ["national", "subset"])


@pytest.fixture(autouse=True)
def _one_worker(monkeypatch):
    monkeypatch.setenv("CLEANCENSUS_MAX_WORKERS", "1")

    def no_network(url, dest, retries=3):
        raise AssertionError(f"tried to download {url}")
    monkeypatch.setattr(z22, "_download_file", no_network)


def _write_raw(folder, quotes, x0, y, step):
    """The raw quote table: a dash is a row without a value, a place that is not listed has no row."""
    listed = [(x0 + step * i, y, quote) for i, quote in enumerate(quotes) if quote is None or not np.isnan(quote)]
    x, y, value = zip(*listed)
    folder.mkdir(parents=True)
    pq.write_table(pa.table({"x": x, "y": y, "value": pa.array(value, pa.float64())}),
                   folder / "owner_occupier_0.parquet")


def _prepare(root, mode="national", harmonize="", without=()):
    """The files the stage finds, and the config. ``without``: columns that are missing in them."""
    root.mkdir()
    scope = f'mode = "{mode}"' + '\nars_prefixes = ["03101"]' * (mode == "subset")
    (root / "c.toml").write_text(
        f'[data]\ninputs_dir = "data/inputs"\noutputs_dir = "data/outputs"\nversion_tag = "t"\n'
        f'[harmonize]\n{harmonize}\n[scope]\n{scope}\n', encoding="utf-8")
    cfg = load_config(root / "c.toml")
    cfg.inputs_dir.mkdir(parents=True)
    cfg.outputs_dir.mkdir()
    _write_raw(z22.raw_dir(cfg, "100m"), [c[5] for c in CELLS.values()], 4337050, 2689150, 100)
    _write_raw(z22.raw_dir(cfg, "1km"), [s[1] for s in SQUARES.values()], 4337500, 2689500, 1000)
    # The tables of the pipeline hold 0 for a dash and for a place that is not listed.
    published = lambda quote: 0.0 if quote is None or np.isnan(quote) else quote
    cells = pd.DataFrame(
        [(ID_100[name], ID_1[square], square == "O", *counts, published(quote), rented)
         for name, (square, *counts, quote, rented, _) in CELLS.items()],
        columns=["GITTER_ID_100m", "GITTER_ID_1km", "is_orphan", HH_100, HH_ADJ_100, DWG_100, DWG_ADJ_100, QUOTE_100,
                 RENTED_100])
    adjusted = cells.groupby("GITTER_ID_1km")[HH_ADJ_100].sum()
    pd.DataFrame(
        [(ID_1[name], "T", n, adjusted[ID_1[name]], published(quote), rented)
         for name, (n, quote, rented, _) in SQUARES.items()],
        columns=["GITTER_ID_1km", "GITTER_ID_10km", HH_1, HH_ADJ_1, QUOTE_1, RENTED_1]
    ).drop(columns=[c for c in without if "_1km-" in c]).to_parquet(cfg.out_1, index=False)
    cells = cells.drop(columns=[c for c in without if "_100m-" in c])
    if mode == "subset":
        cells.to_parquet(cfg.path_100, index=False)
        cells = cells.loc[cells["GITTER_ID_1km"] != ID_1["C"], ["GITTER_ID_1km", "is_orphan"]]
    cells.to_parquet(_final(cfg), index=False)
    return cfg


def _final(cfg):
    return cfg.out_100 if cfg.mode == "national" else cfg.out_100.with_name(cfg.out_100.stem + "_SUBSET.parquet")


def _result(cfg):
    """The two finished files, rows by name."""
    cells = [name for name, (square, *_) in CELLS.items() if cfg.mode == "national" or square != "C"]
    return pd.read_parquet(_final(cfg)).set_axis(cells), pd.read_parquet(cfg.out_1).set_axis(list(SQUARES))


def _run(root, mode="national", harmonize=""):
    cfg = _prepare(root, mode, harmonize)
    run_tenure(cfg)
    return *_result(cfg), cfg


@MODES
def test_squares_and_cells_get_the_owners_of_the_same_rule(tmp_path, mode, caplog):
    cells, squares, cfg = _run(tmp_path / "on", mode)
    np.testing.assert_allclose(squares[OWN_1], [own for *_, own in SQUARES.values()], atol=1e-3)
    for name in cells.index:
        if CELLS[name][-1] is not None:
            assert cells.loc[name, OWN_100] == pytest.approx(CELLS[name][-1], abs=0.05), name
    np.testing.assert_allclose(cells.loc[["p1", "p2"], OWN_100], [3.0, 0.0], atol=0.05)
    with caplog.at_level("INFO", logger="cleancensus"):
        failures = check_tenure(cfg)
    failed = [message for message in caplog.messages if message.startswith("[FAIL]")]
    # Only the owner share of Germany, which does not apply to this toy grid. It is checked in a national run.
    wanted = ["[FAIL] national owner share in [0.40, 0.50]"] * (mode == "national")
    assert failures == len(failed) and [message.split(" rate=")[0] for message in failed] == wanted


@MODES
def test_everything_still_adds_up(tmp_path, mode):
    cells, squares, _ = _run(tmp_path / "on", mode)
    households = [CELLS[name][2] for name in cells.index]
    np.testing.assert_allclose(cells[OWN_100] + cells[RENT_100], households, atol=1e-3)
    np.testing.assert_allclose(squares[OWN_1] + squares[RENT_1], squares[HH_ADJ_1], atol=1e-3)
    owners = cells.groupby([CELLS[name][0] for name in cells.index])[OWN_100].sum().drop("O")
    np.testing.assert_allclose(owners, squares.loc[owners.index, OWN_1], atol=1e-3)
    assert (cells[[OWN_100, RENT_100]] >= 0).all(axis=None)


@MODES
def test_a_small_cell_with_a_quote_keeps_its_owners(tmp_path, mode):
    """83 % of the square own and 50 % of the cell. Before, the square pulled the cell towards itself."""
    now, _, _ = _run(tmp_path / "on", mode)
    former, _, _ = _run(tmp_path / "off", mode, "expected_owners = false")
    assert now.loc["small", OWN_100] == pytest.approx(3.3, abs=0.01)
    assert former.loc["small", OWN_100] > 3.5


@MODES
def test_households_beyond_the_dwellings_are_renters(tmp_path, mode):
    cells, squares, _ = _run(tmp_path / "on", mode)
    assert cells.loc["dorm", OWN_100] == 0
    assert cells.loc["beside", OWN_100] <= 20.8
    # The other 83.2 households of the cell and all of the dormitory.
    assert cells.loc["beside", RENT_100] == pytest.approx(104 - 11.44, abs=0.05)
    assert squares.loc["D", RENT_1] == pytest.approx(554 - 31.44, abs=1e-3)


def test_a_subset_has_the_values_of_the_national_run(tmp_path):
    national, squares, _ = _run(tmp_path / "national")
    subset, squares_too, _ = _run(tmp_path / "subset", "subset")
    assert len(subset) == len(national) - 1
    pd.testing.assert_frame_equal(subset[[OWN_100, RENT_100]], national.loc[subset.index, [OWN_100, RENT_100]])
    pd.testing.assert_frame_equal(squares_too, squares)


@MODES
def test_the_files_keep_their_columns_and_know_the_setting(tmp_path, mode):
    """Also when the stage runs again on its own files."""
    cells, squares, cfg = _run(tmp_path / "on", mode)
    former_cells, former_squares, former = _run(tmp_path / "off", mode, "expected_owners = false")
    assert list(cells) == list(former_cells) and list(squares) == list(former_squares)
    assert (RENTED_100 in cells) == (mode == "national")
    for config, value in ((cfg, True), (former, False)):
        for path in (config.out_1, _final(config)):
            assert read_fit(path) == {"owner_quote_dash_as_zero": True, "expected_owners": value}
    run_tenure(cfg)
    for again, first in zip(_result(cfg), (cells, squares), strict=True):
        assert_bitwise_equal(again, first)


@MODES
@pytest.mark.parametrize("dash_as_zero", ["true", "false"])
def test_switched_off_nothing_changes(tmp_path, mode, dash_as_zero):
    """Bit by bit the result of the stage before the rule, from files without the columns of the rule."""
    harmonize = f"expected_owners = false\nowner_quote_dash_as_zero = {dash_as_zero}"
    results = []
    for name, stage in (("now", run_tenure), ("before", before.run_tenure)):
        cfg = _prepare(tmp_path / name, mode, harmonize, without=(RENTED_1, HH_1, RENTED_100))
        stage(cfg)
        results.append((*_result(cfg), pq.read_schema(cfg.out_1), pq.read_schema(_final(cfg))))
    now, then = results
    for ours, theirs in zip(now[:2], then[:2], strict=True):
        assert_bitwise_equal(ours, theirs)
    for ours, theirs in zip(now[2:], then[2:], strict=True):
        assert ours.equals(theirs, check_metadata=True)
    assert now[0][OWN_100].sum() > 50


@MODES
@pytest.mark.parametrize("column", [HH_1, RENTED_1, RENTED_100])
def test_a_missing_column_is_named(tmp_path, mode, column):
    cfg = _prepare(tmp_path / "on", mode, without=[column])
    files = [cfg.out_1, _final(cfg)]
    unchanged = [path.read_bytes() for path in files]
    with pytest.raises(ValueError) as error:
        run_tenure(cfg)
    file = cfg.out_1 if "_1km-" in column else cfg.out_100 if mode == "national" else cfg.path_100
    for part in (str(file), column, "[harmonize] expected_owners = false"):
        assert part in str(error.value)
    assert [path.read_bytes() for path in files] == unchanged


def test_a_config_built_in_code_needs_the_dash_as_zero_too(tmp_path):
    """load_config refuses the pair. Without the mask of the dashes, every dash would count as not listed."""
    with pytest.raises(ValueError) as loaded:
        _prepare(tmp_path / "file", harmonize="expected_owners = true\nowner_quote_dash_as_zero = false")
    nothing_there = replace(_prepare(tmp_path / "code"), owner_quote_dash_as_zero=False, outputs_dir=tmp_path / "none")
    with pytest.raises(ValueError) as built:
        run_tenure(nothing_there)
    assert str(built.value) == str(loaded.value) and "owner_quote_dash_as_zero = true" in str(built.value)


def test_the_log_counts_every_line_of_the_rule_table(tmp_path, caplog):
    with caplog.at_level("INFO", logger="cleancensus"):
        _run(tmp_path / "on")
    text = caplog.text
    # The dormitory has no household within the rooms table, so it is not counted.
    for line in ("100m, no published number of households: rows=4 households=8",
                 "100m, dash, few households, none rented: rows=2 households=16",
                 "100m, dash, few households, some rented: rows=1 households=9",
                 "100m, any other dash: rows=2 households=160",
                 "100m, 100 %: rows=1 households=6",
                 "100m, quote below 100 %, few households, none rented: rows=3 households=43",
                 "100m, any other quote: rows=7 households=238",
                 "100m, not listed: rows=2 households=21",
                 "1km, no published number of households: rows=1 households=3",
                 "1km, dash, few households, none rented: rows=1 households=12",
                 "1km, any other dash: rows=1 households=60",
                 "1km, quote below 100 %, few households, none rented: rows=1 households=12",
                 "1km, any other quote: rows=4 households=394",
                 "1km, not listed: rows=1 households=10"):
        assert line in text, line
