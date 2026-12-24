"""Dwellings by building type: the published values of a cell count in full (docs/METHOD.md, section 3).

One small square: a cell with one-family houses only, one with multi-family houses only, one with
dwellings but no published type, and an empty one.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from cleancensus import stages
from cleancensus.config import load_config
from cleancensus.harmonization import BLEND_OWN, BLEND_STD, TopicSpec, TrustBlend, downscale_topic
from cleancensus.plausibility import HH_ADJ, HH_RAW, POP, SIZE_COLS
from cleancensus.topics import build_new_topic_specs

TOPICS = ["Whg_Gebaeudetyp", "Whg_Heizungsart"]
ONE, MANY = "FreiEFH_Wohnung", "MFH_7bis12Wohnungen_Wohnung"
CELLS = {"houses": (10, 10, 0), "flats": (10, 0, 10), "unknown": (4, 0, 0), "empty": (0, 0, 0)}   # total, one, many


@pytest.fixture(autouse=True)
def _one_worker(monkeypatch):
    monkeypatch.setenv("CLEANCENSUS_MAX_WORKERS", "1")


def _row(specs, cols_of, total_of, values, **ids):
    """``values`` = (total, one-family, multi-family); in the second topic they fill the first two categories."""
    total, one, many = values
    # Nobody lives here, so fill_hidden_cells has nothing to fill.
    level = total_of(specs[0]).rsplit("_", 1)[1]
    row = ids | {f"Einwohner_Bevoelkerungszahl_{level}": 0.0, HH_RAW.replace("100m-Gitter", level): 0.0,
                 f"DurchschnHHGroesse_Durchschn_Haushaltsgroesse_{level}": 0.0}
    for spec in specs:
        cols = cols_of(spec)
        row[total_of(spec)] = float(total)
        row.update(dict.fromkeys(cols, 0.0))
        dwelling_types = spec.name == "Whg_Gebaeudetyp"
        row[next(c for c in cols if c.startswith(ONE)) if dwelling_types else cols[0]] = float(one)
        row[next(c for c in cols if c.startswith(MANY)) if dwelling_types else cols[1]] = float(many)
    return row


def run_extend(root, switch, more=""):
    root.mkdir()
    (root / "c.toml").write_text(
        '[data]\ninputs_dir = "in"\noutputs_dir = "out"\nversion_tag = "t"\n'
        f'[harmonize]\ntopics = ["{TOPICS[0]}", "{TOPICS[1]}"]\nfull_weight_dwelling_types = {switch}\n{more}',
        encoding="utf-8")
    cfg = load_config(root / "c.toml")
    cfg.inputs_dir.mkdir()
    cfg.outputs_dir.mkdir()
    s1, s100 = (build_new_topic_specs(level, names=TOPICS) for level in ("1km", "100m"))
    child, total = lambda s: s.child_cat_cols, lambda s: s.child_row_total_col
    pd.DataFrame([_row(s1, lambda s: s.parent_cat_cols, lambda s: total(s).replace("_1km-", "_10km-"),
                       (48, 24, 24), GITTER_ID_10km="T")]).to_parquet(cfg.path_10, index=False)
    pd.DataFrame([_row(s1, child, total, (24, 12, 12), GITTER_ID_10km="T", GITTER_ID_1km=k)
                  for k in ("k1", "k2")]).to_parquet(cfg.path_1, index=False)
    cells = pd.DataFrame([_row(s100, child, total, v, GITTER_ID_100m=f"{k}.{c}", GITTER_ID_1km=k)
                          for k in ("k1", "k2") for c, v in CELLS.items()])
    cells["is_orphan"] = False
    cells[[POP, HH_RAW, HH_ADJ, *SIZE_COLS]] = 0.0
    cells.to_parquet(cfg.path_100, index=False)
    stages.run_stage_a(cfg)
    stages.run_stage_b(cfg)
    return pd.read_parquet(cfg.out_1), pd.read_parquet(cfg.out_100)


def test_only_dwellings_by_building_type_get_the_full_weight():
    for level in ("1km", "100m"):
        former = build_new_topic_specs(level, tiers=(1, 2, 3))
        assert all(s.blend == BLEND_STD for s in former)
        for spec, old in zip(build_new_topic_specs(level, tiers=(1, 2, 3), full_weight_dwelling_types=True), former):
            if spec.name == "Whg_Gebaeudetyp":
                assert spec.blend == BLEND_OWN
                np.testing.assert_array_equal(spec.blend.weights(np.array([0.0, 3.0, 5e6]), 10), 0.999)
            else:
                assert spec == old


def test_the_sums_of_the_square_hold_although_every_cell_shows_one_type_only():
    """With a weight of exactly 1 the raking has nothing to start from and stops short of the sums."""
    parent = pd.DataFrame({"sq": ["k"], "A": [494.0], "B": [506.0]})
    cells = pd.DataFrame({"sq": ["k", "k"], "n": [500.0, 500.0], "a": [500.0, 0.0], "b": [0.0, 500.0]})

    def miss(blend):
        spec = TopicSpec("t", ["A", "B"], ["a", "b"], "n", alpha=0.85, blend=blend)
        fitted = downscale_topic(parent, cells, parent_id_col="sq", child_parent_id_col="sq", spec=spec,
                                 **stages.DOWNSCALE_KW)
        return abs(fitted["a"].sum() - 494)

    assert miss(BLEND_OWN) < 1e-6
    assert miss(TrustBlend(w_min=1.0)) > 1


def test_a_cell_keeps_its_own_types(tmp_path):
    squares, cells = run_extend(tmp_path / "on", "true")
    former_squares, former_cells = run_extend(tmp_path / "off", "false")
    many = next(c for c in cells if c.startswith(MANY))
    one = next(c for c in cells if c.startswith(ONE))
    by_cell = cells.assign(cell=[*CELLS] * 2).set_index("cell")

    assert by_cell.loc["houses", many].max() < 0.02 and by_cell.loc["flats", one].max() < 0.02
    assert former_cells[many].iloc[0] > 1   # the former fit puts flats into the cell with one-family houses only
    np.testing.assert_allclose(by_cell.loc["unknown", [one, many]], 2.0, atol=0.02)   # the mix of the square
    assert by_cell.loc["empty", [one, many]].to_numpy().max() == 0

    types = [c for c in cells if "_Wohnung_Gebaeudetyp_Groesse_100m" in c and not c.startswith("Insgesamt")]
    assert len(types) == 10
    np.testing.assert_allclose(cells[types].sum(axis=1), [10, 10, 4, 0] * 2, atol=1e-3)
    np.testing.assert_allclose(cells.groupby("GITTER_ID_1km")[[one, many]].sum(), 12.0, atol=1e-3)

    pd.testing.assert_frame_equal(cells.drop(columns=types), former_cells.drop(columns=types), check_exact=True)
    types_1km = [c.replace("_100m-", "_1km-") for c in types]
    pd.testing.assert_frame_equal(
        squares.drop(columns=types_1km), former_squares.drop(columns=types_1km), check_exact=True)
