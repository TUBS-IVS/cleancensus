"""All four rules for small cells together, from ``topics8`` to ``sanity`` (docs/METHOD.md, "Rules for small cells
and homes").

A small census runs through the real stages. Square k1 holds a town, homes, hidden cells and one cell per kind of
owner quote, k2 only a home and an empty cell, k3 is hidden itself, and one hidden cell has no square. The shares of
the owners and of the vacant dwellings are close to those of Germany, so that every check of ``sanity`` applies.
"""
from __future__ import annotations

from dataclasses import replace

import numpy as np
import pandas as pd
import pytest

from cleancensus import names, tenure, vacancy, z22
from cleancensus.hidden_cells import TOTALS
from cleancensus.plausibility import HH_ADJ, HH_RAW, POP, SIZE_COLS
from cleancensus.residents_outside import AVERAGE_SIZE, COLUMN
from cleancensus.sanity import run_sanity
from cleancensus.shared_groups import family_columns, living_columns
from tests.test_owner_quote_dash import _write_raw
from tests.test_small_cells_stages import _run_extend, _run_topics8, config, residents, table

NO = np.nan
RULES = ("fill_hidden_cells", "residents_outside_households", "shared_household_groups", "expected_owners")

# residents, households (one person, couples, single parents, others), families, dwellings, buildings
REGION = {("T",): (1482, (253, 322, 64, 26), 386, 691, 209)}
SQUARES = {("T", "k1"): (1437, (242, 315, 61, 25), 376, 670, 200), ("T", "k2"): (40, (10, 6, 3, 1), 9, 20, 8),
           ("T", "k3"): (5, (0, 0, 0, 0), 0, 0, 0)}
CELLS = {("k1", "town"): (1100, (200, 250, 50, 20), 300, 540, 150), ("k1", "large"): (130, (20, 30, 6, 4), 36, 62, 25),
         ("k1", "three"): (8, (0, 3, 0, 0), 3, 3, 3), ("k1", "houses"): (12, (1, 3, 0, 0), 3, 4, 4),
         ("k1", "block"): (60, (14, 14, 3, 1), 17, 33, 4), ("k1", "unlisted"): (10, (1, 3, 0, 0), 3, 4, 4),
         ("k1", "mixed"): (70, (5, 10, 2, 0), 12, 18, 6),       # a home next to 17 households of 2 persons
         ("k1", "small"): (3, (0, 0, 0, 0), 0, 0, 0), ("k1", "flats"): (4, (0, 0, 0, 0), 0, 3, 0),
         ("k1", "home"): (40, (0, 0, 0, 0), 0, 0, 0),
         ("k2", "home"): (40, (0, 0, 0, 0), 0, 0, 0), ("k2", "empty"): (0, (0, 0, 0, 0), 0, 0, 0),
         ("k3", "small"): (5, (0, 0, 0, 0), 0, 0, 0), ("gone", "small"): (3, (0, 0, 0, 0), 0, 0, 0)}
# owner quote (None: dash, NO: not listed), rented dwellings, vacancy rate, average household size
QUOTES = {"town": (45.0, 290, 4.0, 2.11), "large": (40.0, 36, 4.0, 2.2), "three": (100.0, 0, NO, 2.67),
          "houses": (None, 0, NO, 3.0), "block": (None, 32, 3.0, 1.9), "unlisted": (NO, 2, NO, 2.5),
          "mixed": (50.0, 8, 5.0, 2.0)}
SQUARE_QUOTES = {"k1": (44.0, 370, 4.0), "k2": (None, 10, NO), "k3": (NO, 0, NO)}

ID_10 = z22.make_gitter_id(4335000, 2685000, "10km")
ID_1 = {k: z22.make_gitter_id(4337500 + 1000 * i, 2689500, "1km") for i, k in enumerate(("k1", "k2", "k3", "gone"))}
ID_100 = {c: z22.make_gitter_id(4337050 + 100 * i, 2689150, "100m") for i, c in enumerate(CELLS)}


def _with_quotes(frame, level, rows):
    """The published rates of a table; it has no number for a dash and for a place that is not listed."""
    owners, rented, vacant = zip(*(row[:3] for row in rows))
    quote, column = (tenure.QUOTE_1, vacancy.QUOTE_1) if level == "1km" else (tenure.QUOTE_100, vacancy.QUOTE_100)
    return frame.assign(**{quote: [NO if q is None else q for q in owners], column: vacant,
                           f"{tenure.RENTED}_{level}-Gitter": np.array(rented, dtype=float)})


def _write_inputs(cfg):
    squares = _with_quotes(table(SQUARES, "1km"), "1km", [SQUARE_QUOTES[k] for _, k in SQUARES]).assign(
        GITTER_ID_10km=ID_10, GITTER_ID_1km=[ID_1[k] for _, k in SQUARES])
    rates = [QUOTES.get(name, (NO, 0, NO, NO)) for _, name in CELLS]
    cells = _with_quotes(table(CELLS, "100m"), "100m", rates).assign(
        GITTER_ID_100m=[ID_100[c] for c in CELLS], GITTER_ID_1km=[ID_1[k] for k, _ in CELLS],
        is_orphan=[k == "gone" for k, _ in CELLS], **{AVERAGE_SIZE: [row[3] for row in rates]})
    cells[POP] = cells[residents("100m")].fillna(0)
    cfg.work_dir.mkdir(parents=True)
    table(REGION, "10km").assign(GITTER_ID_10km=ID_10).to_parquet(cfg.work_dir / names.work("ages", "10km"))
    squares.to_parquet(cfg.work_dir / names.work("ages", "1km"), index=False)
    for stage in ("gender", "regiostar"):
        cells.to_parquet(cfg.work_dir / names.work(stage, "100m"), index=False)
    _write_raw(z22.raw_dir(cfg, "1km"), "1km", [SQUARE_QUOTES[k][0] for _, k in SQUARES], 4337500, 2689500, 1000)
    _write_raw(z22.raw_dir(cfg, "100m"), "100m", [row[0] for row in rates], 4337050, 2689150, 100)


def _run(root, on):
    """The finished cells with all four rules on or off, rows by name, and with the rules what ``sanity`` says."""
    root.mkdir()
    cfg = replace(config(root, fill=on, shared=on), derived_tenure=True, derived_vacancy=True,
                  **dict.fromkeys(RULES, on))
    _write_inputs(cfg)
    _run_topics8(cfg)
    _run_extend(cfg)
    tenure.run_tenure(cfg)
    vacancy.run_vacancy(cfg)
    cells = pd.read_parquet(cfg.out_100)
    assert cells["GITTER_ID_100m"].tolist() == list(ID_100.values())
    cells = cells.set_axis(pd.MultiIndex.from_tuples(CELLS))
    if not on:
        return cells, None, None
    return cells, run_sanity(cfg), pd.read_csv(cfg.outputs_dir / names.consistency(cfg.version_tag, subset=False))


@pytest.fixture(scope="module")
def runs(tmp_path_factory):
    def no_network(url, dest, retries=3):
        raise AssertionError(f"tried to download {url}")
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("CLEANCENSUS_MAX_WORKERS", "1")
        patch.setattr(z22, "_download_file", no_network)
        root = tmp_path_factory.mktemp("end_to_end")
        yield {on: _run(root / str(on), on) for on in (True, False)}


@pytest.fixture
def cells(runs):
    return runs[True][0]


def _groups(cells):
    """One-person households, couples, single parents and others: by size, living arrangement and family type."""
    living, family = (cells[c].to_numpy(float) for c in (living_columns("100m")[:7], family_columns("100m")))
    return (cells[SIZE_COLS[0]].to_numpy(float),
            np.column_stack([living[:, 0], living[:, 1:4].sum(axis=1), living[:, 4:6].sum(axis=1), living[:, 6]]),
            np.column_stack([family[:, 0], family[:, 1:3].sum(axis=1), family[:, 3], family[:, 4]]))


def test_the_checks_of_the_pipeline_find_nothing(runs):
    _, failures, report = runs[True]
    assert failures == 0
    guaranteed = report[report["guaranteed"]]
    assert {"singles", "couples", "single_parents", "multi_person_without_nuclear_family", "row_total"} <= set(
        guaranteed["rule"])
    assert set(guaranteed["status"]) <= {"pass", "fail"}
    assert (guaranteed["at_least_one"] == 0).all(), guaranteed[guaranteed["at_least_one"] != 0]


def test_owners_and_vacant_dwellings_add_up_in_every_cell(cells):
    np.testing.assert_allclose(cells[tenure.OWN_100] + cells[tenure.RENT_100], cells[HH_ADJ], atol=1e-3)
    np.testing.assert_allclose(cells[vacancy.OCC_100] + cells[vacancy.VAC_100], cells[vacancy.DWG_ADJ_100], atol=1e-3)
    assert cells[tenure.OWN_100].sum() > 200 and cells[vacancy.VAC_100].sum() > 10


def test_the_household_tables_agree_in_every_cell(cells):
    by_size, living, family = _groups(cells)
    np.testing.assert_allclose(living[:, 0], by_size, atol=1e-3)
    np.testing.assert_allclose(family, living, atol=1e-3)
    assert (living.sum(axis=0) > 20).all()


def test_hidden_cells_have_households_and_owners(cells):
    for cell in (("k1", "small"), ("k1", "flats"), ("k3", "small")):
        households, owners = cells.loc[cell, [HH_ADJ, tenure.OWN_100]]
        assert np.isnan(cells.loc[cell, HH_RAW]) and households > 0.9, cell
        assert owners / households == pytest.approx(0.84, abs=0.1), cell
    assert cells.loc[("k1", "small"), HH_ADJ] == pytest.approx(TOTALS["households"][0], rel=0.1)


def test_cells_with_a_dash_have_the_owners_of_their_kind(cells):
    """1.6 of the 4 households without a rented dwelling. Nobody in the block with 32 rented ones."""
    owners = cells[tenure.OWN_100]
    assert owners[("k1", "houses")] == pytest.approx(1.6, abs=0.3)
    assert owners[("k1", "block")] < 0.5


def test_residents_outside_private_households(cells):
    outside = cells[COLUMN]
    assert ((outside >= 0) & (outside <= cells[POP])).all()
    # All residents of the homes, and those of the mixed cell beyond 17 households of 2 persons.
    assert outside[outside > 0].to_dict() == {("k1", "mixed"): 36, ("k1", "home"): 40, ("k2", "home"): 40}


def test_without_the_rules_the_numbers_are_others(runs):
    """So that none of the tests above holds by accident."""
    cells = runs[False][0]
    assert COLUMN not in cells
    assert (cells.loc[[("k1", "small"), ("k1", "home")], HH_ADJ] == 0).all()
    by_size, living, family = _groups(cells)
    assert np.abs(living[:, 0] - by_size).max() > 0.1 and np.abs(family - living).max() > 0.1
    assert cells.loc[("k1", "houses"), tenure.OWN_100] < 1
    changed = [HH_ADJ, *SIZE_COLS, tenure.OWN_100, vacancy.VAC_100]
    assert (np.abs(cells[changed] - runs[True][0][changed]).max() > 0.01).all()
