"""Buildings by type: hidden numbers come from the dwellings of the same row (docs/METHOD.md, section 3).

The small area: square k1 with a published total and four cells, square k2 without one, and two cells
of a square that the 1 km table lacks.
"""
from __future__ import annotations

import logging
from dataclasses import replace

import numpy as np
import pandas as pd
import pytest

from cleancensus import stages
from cleancensus.building_types import DWELLINGS_PER_BUILDING, MAX_HIDDEN, fill_from_dwellings
from cleancensus.config import load_config
from cleancensus.harmonization import (
    BLEND_OWN, BLEND_STD, apply_adj_for_all_topics, normalize_parent_categories_for_specs)
from cleancensus.hierarchy import downscale_topics, fitting_specs
from cleancensus.plausibility import HH_ADJ, HH_RAW, POP, SIZE_COLS
from cleancensus.sanity import run_sanity
from cleancensus.topics import build_new_topic_specs

SWITCH = "building_types_from_dwellings"
TYPES = [*DWELLINGS_PER_BUILDING]
ONE, SMALL, MIDDLE, LARGE, OTHER = (
    "FreiEFH", "MFH_3bis6Wohnungen", "MFH_7bis12Wohnungen", "MFH_13undmehrWohnungen", "AndererGebaeudetyp")


def buildings(kind, level="100m"):
    return f"{kind}_Geb_Gebaeudetyp_Groesse_{level}-Gitter"


def dwellings(kind, level="100m"):
    return f"{kind}_Wohnung_Gebaeudetyp_Groesse_{level}-Gitter"


def total(level="100m"):
    return buildings("Insgesamt_Gebaeude", level)


def table(rows, level="100m", index=None):
    """One row per ``(published total, {type: buildings}, {type: dwellings})``, everything else 0."""
    return pd.DataFrame(
        [{total(level): float(n)} | {buildings(k, level): float(own.get(k, 0)) for k in TYPES}
         | {dwellings(k, level): float(homes.get(k, 0)) for k in TYPES} for n, own, homes in rows], index=index)


@pytest.fixture(autouse=True)
def _one_worker(monkeypatch):
    monkeypatch.setenv("CLEANCENSUS_MAX_WORKERS", "1")


# --- the rule ----------------------------------------------------------------------------------

@pytest.mark.parametrize("level", ["1km", "100m"])
@pytest.mark.parametrize("kind, homes, expected", [
    (ONE, 5, 5), ("EFH_DHH", 4, 4), ("EFH_Reihenhaus", 3, 3),
    ("Freist_ZFH", 6, 3), ("ZFH_DHH", 8, 4), ("ZFH_Reihenhaus", 10, 5),
    (SMALL, 10.1, 2.5), (MIDDLE, 18, 18 / 8.75), (LARGE, 44, 2), (OTHER, 3, 3 / 2.79),
    (SMALL, 3, 1), (MIDDLE, 3, 1), (LARGE, 3, 1), (OTHER, 2, 1), ("Freist_ZFH", 1, 0.5)])
def test_a_type_without_buildings_gets_them_from_its_dwellings(level, kind, homes, expected):
    filled = fill_from_dwellings(table([(9, {}, {kind: homes})], level), level).iloc[0]
    assert filled[buildings(kind, level)] == pytest.approx(expected)
    assert filled.drop([buildings(kind, level), total(level)]).eq(0).all()


def test_published_types_stay_and_types_without_dwellings_stay_0():
    filled = fill_from_dwellings(table([(9, {ONE: 5, MIDDLE: 4}, {ONE: 50, MIDDLE: 3, SMALL: 8.08})]), "100m").iloc[0]
    assert filled[[buildings(ONE), buildings(MIDDLE)]].tolist() == [5, 4]
    assert filled[buildings(SMALL)] == pytest.approx(2)
    assert filled.drop([buildings(k) for k in (ONE, MIDDLE, SMALL)] + [total()]).eq(0).all()


@pytest.mark.parametrize("published, homes, expected", [
    (0, {"Freist_ZFH": 1}, 1), (0, {ONE: 5}, MAX_HIDDEN), (0, {ONE: 1.4}, 1.4), (0, {MIDDLE: 3, "ZFH_DHH": 1}, 1.5),
    (7, {ONE: 50}, 7), (1, {ONE: 50}, 1), (0, {}, 0)])
def test_only_a_missing_total_is_estimated(published, homes, expected):
    assert fill_from_dwellings(table([(published, {}, homes)]), "100m")[total()].item() == pytest.approx(expected)


def test_missing_values_count_as_0_and_the_input_stays():
    rows = [(0, {}, {MIDDLE: 18}), (6, {ONE: 6}, {}), (0, {}, {})]
    with_zeros = table(rows, index=[7, 3, 5])
    with_gaps = with_zeros.replace(0.0, np.nan)
    before = with_gaps.copy()
    filled = fill_from_dwellings(with_gaps, "100m")
    pd.testing.assert_frame_equal(with_gaps, before)
    pd.testing.assert_frame_equal(filled, fill_from_dwellings(with_zeros, "100m"))
    assert not filled.isna().any(axis=None) and filled.index.tolist() == [7, 3, 5]
    (spec,) = build_new_topic_specs("100m", names=["Geb_Gebaeudetyp"])
    assert filled.columns.tolist() == [*spec.child_cat_cols, spec.child_row_total_col]


def test_only_buildings_by_type_change_their_weight():
    for level in ("1km", "100m"):
        former = build_new_topic_specs(level, tiers=(1, 2, 3))
        for spec, old in zip(build_new_topic_specs(level, tiers=(1, 2, 3), building_types_from_dwellings=True), former):
            if spec.name == "Geb_Gebaeudetyp":
                assert (spec.blend, old.blend) == (BLEND_OWN, BLEND_STD)
            else:
                assert spec == old


# --- the two extend stages ---------------------------------------------------------------------

TOPICS = ("Geb_Gebaeudetyp", "Geb_AnzahlWohnungen", "Whg_Gebaeudetyp")
REGION = (20, {ONE: 14, SMALL: 4, MIDDLE: 2}, {ONE: 14, SMALL: 13, MIDDLE: 35})
SQUARES = {"k1": (14, {ONE: 14}, {ONE: 14, SMALL: 9, MIDDLE: 18}), "k2": (0, {}, {SMALL: 4})}
CELLS = {
    ("k1", "houses"): (10, {ONE: 10}, {ONE: 10}),
    ("k1", "block"): (4, {ONE: 4}, {ONE: 4, MIDDLE: 18}),   # the block of flats is hidden
    ("k1", "hidden"): (0, {}, {SMALL: 9}),                   # not even a total
    ("k1", "empty"): (0, {}, {}),
    ("k2", "hidden"): (0, {}, {SMALL: 4}),
    ("k2", "empty"): (0, {}, {}),
    ("gone", "hidden"): (0, {}, {ONE: 8}),
    ("gone", "houses"): (5, {ONE: 5}, {ONE: 5, MIDDLE: 18}),
}
SUBSET = '[scope]\nmode = "subset"\nars_prefixes = ["03101"]\n'


def _input(rows, level, **ids):
    """The three tables of the topics for one level. Unpublished numbers are missing."""
    frame = table(rows, level)
    frame[dwellings("Insgesamt_Wohnungen", level)] = frame[[dwellings(k, level) for k in TYPES]].sum(axis=1)
    (size,) = build_new_topic_specs("1km", names=["Geb_AnzahlWohnungen"])
    cols = [c.replace("_1km-", f"_{level}-") for c in (size.child_row_total_col, *size.child_cat_cols)]
    frame[cols] = 0.0
    frame[cols[0]] = frame[cols[1]] = frame[total(level)]
    # Nobody lives here, so fill_hidden_cells has nothing to fill.
    frame[[f"Einwohner_Bevoelkerungszahl_{level}-Gitter", HH_RAW.replace("_100m-", f"_{level}-"),
           f"DurchschnHHGroesse_Durchschn_Haushaltsgroesse_{level}-Gitter"]] = 0.0
    return frame.replace(0.0, np.nan).assign(**ids)


def _config(root, switch, topics=TOPICS, scope=""):
    root.mkdir()
    (root / "c.toml").write_text(
        '[data]\ninputs_dir = "in"\noutputs_dir = "out"\nversion_tag = "t"\n'
        f"[harmonize]\ntopics = {[*topics]}\n{SWITCH} = {str(switch).lower()}\n"
        f"derived_tenure = false\nderived_vacancy = false\n{scope}".replace("'", '"'),
        encoding="utf-8")
    cfg = load_config(root / "c.toml")
    cfg.inputs_dir.mkdir()
    cfg.outputs_dir.mkdir()
    _input([REGION], "10km", GITTER_ID_10km="T").to_parquet(cfg.path_10, index=False)
    _input(SQUARES.values(), "1km", GITTER_ID_10km="T", GITTER_ID_1km=[*SQUARES]).to_parquet(cfg.path_1, index=False)
    cells = _input(CELLS.values(), "100m", GITTER_ID_100m=[".".join(c) for c in CELLS],
                   GITTER_ID_1km=[square for square, _ in CELLS], is_orphan=False,
                   Land=3, Regierungsbezirk=1, Kreis=1)
    cells[[POP, HH_RAW, HH_ADJ, *SIZE_COLS]] = 0.0
    cells.to_parquet(cfg.path_100, index=False)
    return cfg


def _outputs(cfg):
    path = cfg.out_100.with_name(cfg.out_100.stem + "_SUBSET.parquet") if cfg.mode == "subset" else cfg.out_100
    cells = pd.read_parquet(path)
    return pd.read_parquet(cfg.out_1).set_index("GITTER_ID_1km"), cells.set_index(pd.MultiIndex.from_tuples(CELLS))


def _run(root, switch, **kwargs):
    cfg = _config(root, switch, **kwargs)
    stages.run_stage_a(cfg)
    stages.run_stage_b(cfg)
    return cfg, *_outputs(cfg)


@pytest.mark.parametrize("scope", ["", SUBSET])
@pytest.mark.parametrize("topics", [TOPICS, TOPICS[:2]])
def test_hidden_buildings_come_back_and_all_sums_hold(tmp_path, topics, scope):
    """Also if the dwellings by type, which the rule reads, are not a topic of the run."""
    _, squares, cells = _run(tmp_path / "on", True, topics=topics, scope=scope)
    _, former_squares, former_cells = _run(tmp_path / "off", False, topics=topics, scope=scope)

    # k2 has no published total: 4 dwellings are 1 building. Then both are scaled to the 20 of the region.
    adj = squares[total("1km") + "_adj"]
    np.testing.assert_allclose(adj, [14 * 20 / 15, 1 * 20 / 15])
    assert former_squares.loc["k2", total("1km") + "_adj"] == 0
    # 9 dwellings in houses with 3 to 6 are 2.2 buildings, more than a hidden total can be
    expected = [10 * adj["k1"] / 16, 4 * adj["k1"] / 16, 2 * adj["k1"] / 16, 0, adj["k2"], 0, 0, 5]
    np.testing.assert_allclose(cells[total() + "_adj"], expected, rtol=1e-6)
    np.testing.assert_allclose(former_cells[total() + "_adj"], [10 * 20 / 14, 4 * 20 / 14, 0, 0, 0, 0, 0, 5], rtol=1e-6)

    for frame, level in ((squares, "1km"), (cells, "100m")):
        types = frame[[buildings(k, level) for k in TYPES]]
        np.testing.assert_allclose(types.sum(axis=1), frame[total(level) + "_adj"], atol=1e-3)
    np.testing.assert_allclose(squares[[buildings(k, "1km") for k in TYPES]].sum(),
                               [REGION[1].get(k, 0) for k in TYPES], atol=1e-3)
    inside = cells[cells.index.get_level_values(0) != "gone"][[buildings(k) for k in TYPES]].groupby(level=0).sum()
    np.testing.assert_allclose(inside, squares[[buildings(k, "1km") for k in TYPES]], atol=1e-3)

    assert cells.loc[("k1", "block"), buildings(MIDDLE)] > 1
    assert cells.loc[("k1", "hidden"), buildings(SMALL)] > 1
    assert cells.loc[("k2", "hidden"), buildings(SMALL)] > 1
    assert cells.loc[("k1", "houses"), buildings(ONE)] > 0.95 * expected[0]
    assert former_cells.loc[("k1", "houses"), buildings(ONE)] < 0.9 * 10 * 20 / 14
    # cells without a square keep what is published
    assert cells.loc[("gone", "houses"), buildings(ONE)] == 5 and cells.loc[("gone", "houses"), buildings(MIDDLE)] == 0

    for level, frame, former, rows in (("1km", squares, former_squares, SQUARES), ("100m", cells, former_cells, CELLS)):
        changed = [buildings(k, level) for k in TYPES] + [total(level) + "_adj"]
        assert frame.columns.tolist() == former.columns.tolist()
        pd.testing.assert_frame_equal(frame.drop(columns=changed), former.drop(columns=changed), check_exact=True)
        assert frame[total(level)].fillna(0).tolist() == [published for published, _, _ in rows.values()]


def _former_fit(parent, child, level, parent_id):
    """The columns of a stage from the published values and the former specs."""
    specs = build_new_topic_specs(level, names=TOPICS, full_weight_dwelling_types=True)
    if level == "1km":
        normalize_parent_categories_for_specs(parent, specs=fitting_specs(specs), child_level="1km", verbose=False)
    ids = dict(parent_df=parent, child_df=child, parent_id_col=parent_id, child_parent_id_col=parent_id)
    specs = apply_adj_for_all_topics(**ids, specs=specs, verbose=False)
    fitted = downscale_topics(**ids, specs=specs, **stages.DOWNSCALE_KW)
    return child.assign(**{c: fitted[s.name][c].astype(np.float32) for s in specs for c in s.child_cat_cols})


def test_without_the_switch_the_former_values_come_out(tmp_path):
    cfg, squares, cells = _run(tmp_path / "off", False)
    region, k = (pd.read_parquet(p).fillna(0) for p in (cfg.path_10, cfg.path_1))
    k = _former_fit(region, k, "1km", "GITTER_ID_10km")
    pd.testing.assert_frame_equal(squares, k.set_index("GITTER_ID_1km"), check_exact=True)

    inside = cells.index.get_level_values(0) != "gone"
    published = pd.read_parquet(cfg.path_100).fillna(0)[inside]
    numbers = published.select_dtypes("float").columns
    fitted = _former_fit(k, published.astype(dict.fromkeys(numbers, np.float32)), "100m", "GITTER_ID_1km")
    columns = [c for s in build_new_topic_specs("100m", names=TOPICS)
               for c in (*s.child_cat_cols, s.child_row_total_col + "_adj")]
    np.testing.assert_array_equal(cells.loc[inside, columns], fitted[columns].astype(np.float32))


# --- inputs that cannot be used ----------------------------------------------------------------

@pytest.mark.parametrize("level", ["1km", "100m"])
def test_missing_dwellings_are_named(tmp_path, level):
    def prepare(name, switch):
        cfg = _config(tmp_path / name, switch, topics=TOPICS[:2])
        path = cfg.path_1 if level == "1km" else cfg.path_100
        pd.read_parquet(path).drop(columns=[dwellings(MIDDLE, level), dwellings(OTHER, level)]).to_parquet(path, index=False)
        return cfg, path

    cfg, path = prepare("on", True)
    with pytest.raises(ValueError) as error:
        stages.run_stage_a(cfg)
        stages.run_stage_b(cfg)
    message = str(error.value)
    assert str(path) in message and dwellings(MIDDLE, level) in message and dwellings(OTHER, level) not in message
    assert f"{SWITCH} = false" in message
    cfg, _ = prepare("off", False)
    stages.run_stage_a(cfg)
    stages.run_stage_b(cfg)


@pytest.mark.parametrize("level", ["1km", "100m"])
def test_dwellings_that_are_already_fitted_are_refused(tmp_path, level):
    """In the output of an earlier run nearly every cell has a trace of every type, and each would become a building."""
    earlier, *_ = _run(tmp_path / "earlier", True, topics=["Whg_Gebaeudetyp"])
    cfg = _config(tmp_path / "next", True, topics=TOPICS[:2])
    old, path = (earlier.out_1, cfg.path_1) if level == "1km" else (earlier.out_100, cfg.path_100)
    old.replace(path)
    with pytest.raises(ValueError) as error:
        stages.run_stage_a(cfg)
        stages.run_stage_b(cfg)
    message = str(error.value)
    assert str(path) in message and dwellings("Insgesamt_Wohnungen", level) + "_adj" in message
    assert f"{SWITCH} = false" in message


# --- the checks at the end of a run ------------------------------------------------------------

@pytest.mark.parametrize("switch", [True, False])
def test_sanity_accepts_the_estimated_totals_and_still_finds_wrong_ones(tmp_path, monkeypatch, caplog, switch):
    """The other building tables have no estimated totals, so theirs differ from those of the types."""
    monkeypatch.setattr(logging.getLogger("cleancensus"), "propagate", True)
    cfg = _config(tmp_path / "x", switch)
    cells = pd.read_parquet(cfg.path_100)
    cells[cells["GITTER_ID_1km"] != "gone"].to_parquet(cfg.path_100, index=False)  # the region counts without them
    stages.run_stage_a(cfg)
    stages.run_stage_b(cfg)
    cells = pd.read_parquet(cfg.out_100)
    (size,) = build_new_topic_specs("100m", names=["Geb_AnzahlWohnungen"])
    other = size.child_row_total_col + "_adj"
    assert (cells[other] - cells[total() + "_adj"]).abs().max() > 1 or not switch
    with caplog.at_level("INFO", logger="cleancensus"):
        assert run_sanity(cfg) == 0, [m for m in caplog.messages if m.startswith("[FAIL]")]
        cells.loc[0, [other, size.child_cat_cols[0]]] += 3
        cells.to_parquet(cfg.out_100, index=False)
        assert run_sanity(cfg) > 0
    assert "[FAIL] Gebaeude adj: Typ==AnzWhg" in caplog.text


@pytest.mark.parametrize("switch", [True, False])
def test_sanity_adds_up_the_cells_of_every_square(tmp_path, monkeypatch, caplog, switch):
    """The other building tables say nothing about a cell without a published total. Its square does."""
    monkeypatch.setattr(logging.getLogger("cleancensus"), "propagate", True)
    cfg, _, _ = _run(tmp_path / "x", switch, scope=SUBSET)   # with the cells whose square the 1 km table lacks
    with caplog.at_level("INFO", logger="cleancensus"):
        assert run_sanity(cfg) == 0
        assert len([m for m in caplog.messages if m.startswith("[OK ]") and "cells==square" in m]) == len(TOPICS)
        path = cfg.out_100.with_name(cfg.out_100.stem + "_SUBSET.parquet")
        cells = pd.read_parquet(path)
        cells.loc[[*CELLS].index(("k1", "hidden")), [total() + "_adj", buildings(SMALL)]] += 0.4
        cells.to_parquet(path, index=False)
        caplog.clear()
        assert run_sanity(cfg) == 1
    (message,) = [m for m in caplog.messages if m.startswith("[FAIL]")]
    assert "Insgesamt_Gebaeude_Geb_Gebaeudetyp_Groesse: cells==square" in message
    assert "max|d|=0.4000 squares>0.1=1" in message


def test_sanity_goes_on_to_tenure_and_vacancy_after_the_buildings(tmp_path, monkeypatch, caplog):
    """The output has no tenure and vacancy columns yet: failed checks, and none of the others is left out."""
    monkeypatch.setattr(logging.getLogger("cleancensus"), "propagate", True)
    cfg, _, _ = _run(tmp_path / "x", True, scope=SUBSET)
    with caplog.at_level("INFO", logger="cleancensus"):
        assert run_sanity(replace(cfg, derived_tenure=True, derived_vacancy=True)) == 4
    failed = [m for m in caplog.messages if m.startswith("[FAIL]")]
    assert [m.split(" columns present")[0] for m in failed] == ["[FAIL] tenure"] * 2 + ["[FAIL] vacancy"] * 2
    passed = [m for m in caplog.messages if m.startswith("[OK ]")]
    assert any("Gebaeude adj: Typ==AnzWhg" in m for m in passed)
    assert sum("cells==square" in m for m in passed) == len(TOPICS)
