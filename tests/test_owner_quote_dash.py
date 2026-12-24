"""A dash in the owner quote means that nobody owns, a cell that is not listed has no value.

Square A: a block (dash), houses with a quote, a cell that is not listed, a small cell (dash).
Square B holds only blocks with a dash, although 5 % of its households own. Square N is itself
listed with a dash, square U is not listed. Square P is listed with a dash, although one of its cells
publishes owners. All squares lie in one 10 km group. The subset leaves out square B.

The numbers hold for the quote alone, [harmonize] expected_owners = false; the rule on top of the dash has its
own file, test_expected_owners.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from cleancensus import z22
from cleancensus.config import load_config
from cleancensus.harmonization import BLEND_STD, downscale_topics_parallel
from cleancensus.stages import read_fit
from cleancensus.tenure import (
    COUNT_COLS, HH_1, HH_ADJ_1, HH_ADJ_100, OWN_1, OWN_100, QUOTE_1, QUOTE_100, RENT_1, RENT_100, RENTED_1,
    RENTED_100, check_tenure, run_tenure,
)

# name: square, households, published owner quote (None: dash, NaN: not listed)
CELLS = {
    "block": ("A", 60.0, None), "houses": ("A", 30.0, 90.0), "unlisted": ("A", 20.0, np.nan),
    "small": ("A", 4.0, None),
    "b1": ("B", 40.0, None), "b2": ("B", 60.0, None),
    "n1": ("N", 12.0, None), "u1": ("U", 10.0, np.nan),
    "p1": ("P", 10.0, 30.0), "p2": ("P", 50.0, None),
}
SQUARES = {"A": 30.0, "B": 5.0, "N": None, "U": np.nan, "P": None}
ID_1 = {s: z22.make_gitter_id(4337500 + 1000 * i, 2689500, "1km") for i, s in enumerate(SQUARES)}
ID_100 = {c: z22.make_gitter_id(4337050 + 100 * i, 2689150, "100m") for i, c in enumerate(CELLS)}


def _write_raw(folder, level, quotes, x0, y, step):
    """A raw file as in the mirror: a dash is a row without value, a cell without value has no row."""
    rows = [(x0 + step * i, y, quote) for i, quote in enumerate(quotes)
            if quote is None or not np.isnan(quote)]
    x, y, value = zip(*rows)
    folder.mkdir(parents=True)
    pq.write_table(pa.table({"x": x, "y": y, "value": pa.array(value, pa.float64())}),
                   folder / "owner_occupier_0.parquet")


def _run(root, mode="national", switch="true", raw=True, expected="false"):
    root.mkdir()
    scope = f'mode = "{mode}"' + ('\nars_prefixes = ["03101"]' if mode == "subset" else "")
    (root / "c.toml").write_text(
        f'[data]\ninputs_dir = "data/inputs"\noutputs_dir = "data/outputs"\nversion_tag = "t"\n'
        f'[harmonize]\nowner_quote_dash_as_zero = {switch}\nexpected_owners = {expected}\n[scope]\n{scope}\n',
        encoding="utf-8")
    cfg = load_config(root / "c.toml")
    cfg.inputs_dir.mkdir(parents=True)
    cfg.outputs_dir.mkdir()
    if raw:
        _write_raw(z22.raw_dir(cfg, "100m"), "100m", [q for _, _, q in CELLS.values()], 4337050, 2689150, 100)
        _write_raw(z22.raw_dir(cfg, "1km"), "1km", SQUARES.values(), 4337500, 2689500, 1000)
    # The tables of the pipeline hold 0 for a dash and for a cell that is not listed.
    published = lambda quote: 0.0 if quote is None or np.isnan(quote) else quote
    cells = pd.DataFrame({
        "GITTER_ID_100m": ID_100.values(), "GITTER_ID_1km": [ID_1[s] for s, _, _ in CELLS.values()],
        HH_ADJ_100: [hh for _, hh, _ in CELLS.values()], QUOTE_100: [published(q) for _, _, q in CELLS.values()]})
    for c in COUNT_COLS:
        cells[c] = cells[HH_ADJ_100]
    cells["is_orphan"], cells[RENTED_100] = False, 3.0
    households = cells.groupby("GITTER_ID_1km")[HH_ADJ_100].sum()
    pd.DataFrame({
        "GITTER_ID_1km": ID_1.values(), "GITTER_ID_10km": "T", QUOTE_1: [published(q) for q in SQUARES.values()],
        HH_ADJ_1: [households[i] for i in ID_1.values()], HH_1: [households[i] for i in ID_1.values()],
        RENTED_1: 3.0}).to_parquet(cfg.out_1, index=False)
    path = cfg.out_100
    if mode == "subset":
        cells.to_parquet(cfg.path_100, index=False)
        path = path.with_name(path.stem + "_SUBSET.parquet")
        cells = cells[cells["GITTER_ID_1km"] != ID_1["B"]].drop(
            columns=["GITTER_ID_100m", QUOTE_100, RENTED_100, *COUNT_COLS])
    cells.to_parquet(path, index=False)
    run_tenure(cfg)
    assert read_fit(cfg.out_1) == read_fit(path) == {"owner_quote_dash_as_zero": switch == "true",
                                                        "expected_owners": expected == "true"}
    out = pd.read_parquet(path)
    out.index = [name for name, (square, _, _) in CELLS.items() if mode == "national" or square != "B"]
    return out, pd.read_parquet(cfg.out_1).set_axis(list(SQUARES)), cfg


@pytest.fixture(autouse=True)
def _one_worker(monkeypatch):
    monkeypatch.setenv("CLEANCENSUS_MAX_WORKERS", "1")

    def no_network(url, dest, retries=3):
        raise AssertionError(f"tried to download {url}")
    monkeypatch.setattr(z22, "_download_file", no_network)


@pytest.mark.parametrize("mode", ["national", "subset"])
def test_a_dash_is_no_owner_and_an_unlisted_cell_has_no_value(tmp_path, mode):
    now, _, _ = _run(tmp_path / "on", mode)
    former, _, _ = _run(tmp_path / "off", mode, "false")
    # Before, the block got owners at the rate of its square, and the houses lost them.
    assert former.loc["block", OWN_100] > 5
    assert now.loc["block", OWN_100] < 0.1
    published = 0.9 * 30
    assert abs(now.loc["houses", OWN_100] - published) < abs(former.loc["houses", OWN_100] - published)
    # 34.2 owners in the square, 27 in the houses: the rest is where the quote does not say "nobody".
    assert now.loc["unlisted", OWN_100] > 4
    # A small cell is pulled towards the 30 % of its square, with a weight of 1 - (0.80 + 0.20 * 4 / 20) = 0.16.
    # The square has 1 owner more than these targets add up to, and most of it goes to the unlisted cell.
    target = 0.16 * 4 * 0.3
    assert target < now.loc["small", OWN_100] < 1.5 * target < former.loc["small", OWN_100]


@pytest.mark.parametrize("mode", ["national", "subset"])
def test_the_quote_of_a_small_cell_counts_more_than_before(tmp_path, monkeypatch, mode):
    monkeypatch.setitem(CELLS, "small", ("A", 6.0, 50.0))
    monkeypatch.setitem(SQUARES, "A", 31.25)  # 36.25 owners: 27 + 3 published, 6.25 in the unlisted cell
    now, squares, _ = _run(tmp_path / "on", mode)
    former, _, _ = _run(tmp_path / "off", mode, "false")
    weight = 0.80 + 0.20 * 6 / 20
    target = weight * 3.0 + (1 - weight) * 6 * 0.3125
    # The square still needs what the small cell gives up. Raking spreads it over the mixed cells by n * p * (1 - p).
    targets = {"houses": (30, 27.0), "unlisted": (20, 6.25), "small": (6, target)}
    room = {cell: own * (1 - own / n) for cell, (n, own) in targets.items()}
    for cell, (_, own) in targets.items():
        expected = own + (3.0 - target) * room[cell] / sum(room.values())
        assert now.loc[cell, OWN_100] == pytest.approx(expected, abs=0.02)
    assert former.loc["small", OWN_100] < target - 0.1
    assert now.loc[["block", "houses", "unlisted", "small"], OWN_100].sum() == pytest.approx(
        squares.loc["A", OWN_1], abs=1e-2)


def test_switched_off_the_former_spec_is_used(tmp_path, monkeypatch):
    specs = []

    def record(**kwargs):
        specs.extend(kwargs["specs"])
        return downscale_topics_parallel(**kwargs)
    monkeypatch.setattr("cleancensus.tenure.downscale_topics_parallel", record)
    former, _, _ = _run(tmp_path / "off", switch="false")
    _run(tmp_path / "on")
    assert specs[0].blend == BLEND_STD
    np.testing.assert_allclose(specs[1].blend.weights(np.array([0.0, 5.0, 20.0, 1e6]), 2), [0.80, 0.85, 0.999, 0.999])
    np.testing.assert_allclose(former[OWN_100], [
        5.6642, 25.7518, 1.8881, 0.8960, 2.0, 3.0, 2.1981, 1.8318, 2.9393, 8.0513], atol=1e-3)


def test_cells_and_squares_still_add_up(tmp_path):
    cells, squares, _ = _run(tmp_path / "on")
    households = np.array([hh for _, hh, _ in CELLS.values()])
    np.testing.assert_allclose(cells[OWN_100] + cells[RENT_100], households, atol=1e-3)
    np.testing.assert_allclose(squares[OWN_1] + squares[RENT_1], squares[HH_ADJ_1], atol=1e-3)
    owners = cells.groupby([s for s, _, _ in CELLS.values()])[OWN_100].sum()
    np.testing.assert_allclose(owners[list(SQUARES)], squares[OWN_1], atol=1e-2)
    assert "GITTER_ID_100m" in cells
    # Blocks only: they take the owners of the square, each at the same rate.
    np.testing.assert_allclose(cells.loc[["b1", "b2"], OWN_100], [2.0, 3.0], atol=1e-2)


@pytest.mark.parametrize("switch, expected", [("true", "true"), ("true", "false"), ("false", "false")])
def test_a_subset_has_the_values_of_the_national_run(tmp_path, switch, expected):
    national, squares, _ = _run(tmp_path / "national", switch=switch, expected=expected)
    subset, squares_too, _ = _run(tmp_path / "subset", "subset", switch, expected=expected)
    assert len(subset) == len(national) - 2
    pd.testing.assert_frame_equal(subset[[OWN_100, RENT_100]], national.loc[subset.index, [OWN_100, RENT_100]])
    pd.testing.assert_frame_equal(squares_too, squares)


def test_squares_a_dash_is_zero_and_only_a_missing_value_is_filled(tmp_path):
    cells, squares, _ = _run(tmp_path / "on")
    assert squares.loc["N", OWN_1] == 0
    # The mean of the 10 km group counts squares N and P with 0: (30 % x 114 + 5 % x 100) / (114 + 100 + 12 + 60).
    assert squares.loc["U", OWN_1] == pytest.approx(10 * (34.2 + 5) / 286, abs=1e-3)
    # A square holds at least the owners that its cells publish, also if it is listed with a dash itself.
    assert squares.loc["P", OWN_1] == pytest.approx(3.0)
    np.testing.assert_allclose(cells.loc[["p1", "p2"], OWN_100], [3.0, 0.0], atol=0.05)


def test_switched_off_the_raw_table_is_not_needed(tmp_path):
    with_raw, _, _ = _run(tmp_path / "a", switch="false")
    without, _, _ = _run(tmp_path / "b", switch="false", raw=False)
    pd.testing.assert_frame_equal(with_raw, without)
    with pytest.raises(AssertionError, match="z22_data_1km/owner_occupier_0.parquet"):
        _run(tmp_path / "c", raw=False)


def test_a_raw_table_of_another_version_is_refused(tmp_path, monkeypatch):
    monkeypatch.setitem(CELLS, "houses", ("A", 30.0, None))
    _, _, cfg = _run(tmp_path / "on")
    cells = pd.read_parquet(cfg.out_100).drop(columns=[OWN_100, RENT_100])
    cells.loc[1, QUOTE_100] = 90.0
    cells.to_parquet(cfg.out_100, index=False)
    with pytest.raises(ValueError, match=r"1 cells at 100m.*different versions.*owner_quote_dash_as_zero"):
        run_tenure(cfg)


@pytest.mark.parametrize("level", ["1km", "100m"])
def test_names_that_do_not_fit_together_are_refused(tmp_path, monkeypatch, level):
    """Otherwise every dash would count as a missing value, as before, without a word."""
    _, _, cfg = _run(tmp_path / "on")
    monkeypatch.setattr("cleancensus.tenure.dash_cells", lambda cfg, at, feature: pd.Index(
        ["CRS3035RES1kmN2689E4337"] if at == level else z22.dash_cells(cfg, at, feature)))
    with pytest.raises(ValueError, match=f"none of the 1 cells .* lists with a dash is in the table at {level}"):
        run_tenure(cfg)


@pytest.mark.parametrize("level", ["1km", "100m"])
def test_a_raw_table_without_any_dash_is_refused(tmp_path, level):
    """Otherwise the run would be the one with the switch off, without a word."""
    _, _, cfg = _run(tmp_path / "on")
    path = z22.raw_dir(cfg, level) / "owner_occupier_0.parquet"
    table = pq.read_table(path)
    pq.write_table(table.filter(table["value"].is_valid()), path)
    with pytest.raises(ValueError, match=r"no cell with a dash.*owner_quote_dash_as_zero = false") as error:
        run_tenure(cfg)
    assert str(path) in str(error.value) and "delete it" in str(error.value)


def test_dash_cells_reads_numbers_and_text(tmp_path):
    (tmp_path / "c.toml").write_text('[data]\ninputs_dir = "in"\n', encoding="utf-8")
    cfg = load_config(tmp_path / "c.toml")
    folder = z22.raw_dir(cfg, "100m")
    folder.mkdir(parents=True)
    pq.write_table(pa.table({"x": [4337050, 4337150, 4337250, 4337350], "y": [2689150] * 4,
                             "value": ["12.5", "–", None, "0"]}), folder / "f_0.parquet")
    assert list(z22.dash_cells(cfg, "100m", ("f", 0))) == [
        "CRS3035RES100mN2689100E4337100", "CRS3035RES100mN2689100E4337200", "CRS3035RES100mN2689100E4337300"]


@pytest.mark.parametrize("expected", ["true", "false"])
def test_sanity_accepts_the_result(tmp_path, expected):
    _, _, cfg = _run(tmp_path / "on", "subset", expected=expected)
    assert check_tenure(cfg) == 0
