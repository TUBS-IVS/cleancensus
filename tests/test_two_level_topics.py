"""Country of birth and citizenship groups are fitted in two steps (domestic/foreign, then groups).

Small generated tables with 10 km, 1 km and 100 m cells. The two-level topics carry the cases
that matter: foreign persons without any group, a total without any category, an empty cell,
and 100 m cells without a 1 km square (with and without categories).
"""
from __future__ import annotations

import logging
import warnings
from dataclasses import replace

import numpy as np
import pandas as pd
import pytest

from cleancensus.config import load_config
from cleancensus.harmonization import apply_adj_for_all_topics, build_topic_specs_for_level
from cleancensus.hierarchy import HIERARCHICAL_TOPICS, downscale_topics, fitting_specs
from cleancensus.topics import build_new_topic_specs
from tests._bitwise import assert_bitwise_equal

# (total, domestic, foreign, EU27, other Europe, other world, other)
PUBLISHED_10KM = (1000, 800, 200, 100, 50, 40, 10)
SQUARES_1KM = [
    (300, 240, 60, 30, 15, 12, 3),    # complete
    (200, 150, 50, 0, 0, 0, 0),       # foreign persons, no group
    (100, 0, 0, 0, 0, 0, 0),          # only the total
    (0, 0, 0, 0, 0, 0, 0),            # nobody
    (250, 200, 50, 25, 10, 10, 5),
]
CELLS_100M = [
    (30, 24, 6, 3, 2, 1, 0),
    (20, 15, 5, 0, 0, 0, 0),
    (10, 0, 0, 0, 0, 0, 0),
    (0, 0, 0, 0, 0, 0, 0),
    (12, 10, 2, 1, 1, 0, 0),
]
ORPHANS_100M = [(5, 3, 2, 1, 1, 0, 0), (7, 0, 0, 0, 0, 0, 0)]   # no 1 km square


@pytest.fixture(autouse=True)
def _one_worker(monkeypatch):
    monkeypatch.setenv("CLEANCENSUS_MAX_WORKERS", "1")


def _specs(level, original, new):
    return ([s for s in build_topic_specs_for_level(level) if s.name in original]
            + build_new_topic_specs(level, names=list(new)))


def _plain(rng, k, scale):
    cats = rng.integers(0, 6, k) * scale + (scale > 1) * 5 * scale
    return float(cats.sum() + rng.integers(0, 3)), cats.astype(float)


def _fill(row, spec, columns, total_col, kind, rng, pattern):
    if spec.name in HIERARCHICAL_TOPICS:
        total, *cats = pattern
    else:
        total, cats = _plain(rng, len(columns), 400 if kind == "10km" else 1)
    row[total_col] = float(total)
    row.update(zip(columns, map(float, cats)))


def make_inputs(original, new):
    """The three frames of a small area: ``(df10, df1, df100)``."""
    rng = np.random.default_rng(7)
    s1, s100 = _specs("1km", original, new), _specs("100m", original, new)
    row10 = {"GITTER_ID_10km": "T1"}
    for spec in s1:
        _fill(row10, spec, spec.parent_cat_cols,
              spec.child_row_total_col.replace("_1km-Gitter", "_10km-Gitter"), "10km", rng, PUBLISHED_10KM)
    rows1, rows100 = [], []
    for i, pattern in enumerate(SQUARES_1KM, 1):
        row = {"GITTER_ID_10km": "T1", "GITTER_ID_1km": f"k{i}"}
        for spec in s1:
            _fill(row, spec, spec.child_cat_cols, spec.child_row_total_col, "1km", rng, pattern)
        rows1.append(row)
        for j, cell in enumerate(CELLS_100M, 1):
            rows100.append(_row100(s100, rng, f"c{i}.{j}", f"k{i}", cell))
    for j, cell in enumerate(ORPHANS_100M, 1):
        rows100.append(_row100(s100, rng, f"o{j}", f"ko{j}", cell))
    df100 = pd.DataFrame(rows100)
    df100["is_orphan"] = df100["GITTER_ID_1km"].str.startswith("ko")
    return pd.DataFrame([row10]), pd.DataFrame(rows1), df100


def _row100(specs, rng, cell, square, pattern):
    row = {"GITTER_ID_100m": cell, "GITTER_ID_1km": square, "untouched": float(len(cell))}
    for spec in specs:
        _fill(row, spec, spec.child_cat_cols, spec.child_row_total_col, "100m", rng, pattern)
    return row


def _six(level, topic="Geburtsland"):
    spec = next(s for s in _specs(level, {"Geburtsland"}, ["Pers_StaatsangGruppen"]) if s.name == topic)
    return spec.child_cat_cols, spec.child_row_total_col + "_adj"


def run_topics8(root, two_level):
    from cleancensus.topics8 import run_topics8_100m, run_topics8_1km

    root.mkdir(parents=True, exist_ok=True)
    df10, df1, df100 = make_inputs({s.name for s in build_topic_specs_for_level("1km")}, [])
    df10.to_parquet(root / "p10.parquet", index=False)
    df1.to_parquet(root / "p1.parquet", index=False)
    df100.to_parquet(root / "p100.parquet", index=False)
    run_topics8_1km(root / "p10.parquet", root / "p1.parquet", root / "o1.parquet", two_level=two_level)
    run_topics8_100m(root / "o1.parquet", root / "p100.parquet", root / "o100.parquet", two_level=two_level)
    return pd.read_parquet(root / "o1.parquet"), pd.read_parquet(root / "o100.parquet")


def test_fitting_order_puts_foreign_groups_last():
    specs = build_topic_specs_for_level("100m")
    order = fitting_specs(specs)
    assert [s.name for s in order] == [s.name for s in specs] + ["Geburtsland"]
    assert all(a is b for a, b in zip(order, specs) if a.name != "Geburtsland")
    upper, lower = order[len(specs) - 1], order[-1]
    assert upper.child_cat_cols == specs[-1].child_cat_cols[:2]
    assert lower.child_cat_cols == specs[-1].child_cat_cols[2:]
    assert lower.child_row_total_col == upper.child_cat_cols[1]
    assert fitting_specs(specs, two_level=False) == list(specs)


def test_topics8_counts_nobody_twice(tmp_path):
    km, fine = run_topics8(tmp_path, True)
    for level, cells in (("1km", km), ("100m", fine)):
        columns, total = _six(level)
        de, au, *groups = columns
        np.testing.assert_allclose(cells[de] + cells[au], cells[total], atol=1e-3)
        np.testing.assert_allclose(cells[groups].sum(axis=1), cells[au], atol=1e-3)
    # the 100 m cells reproduce the square, category by category
    columns, _ = _six("1km")
    columns100, _ = _six("100m")
    inside = fine.loc[~fine["GITTER_ID_1km"].str.startswith("ko")]
    sums = inside.groupby("GITTER_ID_1km")[columns100].sum()
    expected = km.set_index("GITTER_ID_1km").loc[sums.index, columns]
    np.testing.assert_allclose(sums.to_numpy(), expected.to_numpy(), atol=1e-2)
    # foreign persons without a group got groups; the square of the total alone has both levels
    two = fine.set_index("GITTER_ID_100m").loc["c2.2", columns100]
    assert two.iloc[1] > 0 and two.iloc[2:].sum() == pytest.approx(two.iloc[1], abs=1e-3)
    # the orphan cell without categories was filled from the total
    orphan = fine.set_index("GITTER_ID_100m").loc["o2", columns100]
    assert orphan.iloc[:2].sum() == pytest.approx(7, abs=1e-3)


def test_other_topics_do_not_change(tmp_path):
    km_on, fine_on = run_topics8(tmp_path / "on", True)
    km_off, fine_off = run_topics8(tmp_path / "off", False)
    for level, a, b in (("1km", km_on, km_off), ("100m", fine_on, fine_off)):
        columns, _ = _six(level)
        assert list(a.columns) == list(b.columns)
        assert_bitwise_equal(a.drop(columns=columns), b.drop(columns=columns), level)
        assert not np.array_equal(a[columns].to_numpy(), b[columns].to_numpy())


def test_switch_off_keeps_the_former_fit(tmp_path):
    km, fine = run_topics8(tmp_path, False)
    for level, cells in (("1km", km), ("100m", fine)):
        columns, total = _six(level)
        np.testing.assert_allclose(cells[columns].sum(axis=1), cells[total], atol=1e-3)


def test_downscale_topics_leaves_the_child_frame_alone():
    df10, df1, _ = make_inputs({"Geburtsland"}, [])
    specs = [s for s in build_topic_specs_for_level("1km") if s.name == "Geburtsland"]
    specs = apply_adj_for_all_topics(df10, df1, parent_id_col="GITTER_ID_10km",
                                     child_parent_id_col="GITTER_ID_10km", specs=specs, verbose=False)
    before = df1.copy()
    result = downscale_topics(df10, df1, parent_id_col="GITTER_ID_10km", child_parent_id_col="GITTER_ID_10km",
                              specs=specs)["Geburtsland"]
    assert_bitwise_equal(df1, before)
    assert list(result.columns) == specs[0].child_cat_cols
    np.testing.assert_allclose(result.iloc[:, 2:].sum(axis=1), result.iloc[:, 1], atol=1e-6)
    np.testing.assert_allclose(result.iloc[:, :2].sum(axis=1), df1[specs[0].child_row_total_col], atol=1e-6)


def test_group_margins_the_kernel_would_reject_are_aligned():
    """Square B: the first step leaves a foreign count below 1e-9. Square A: its group margins
    exceed the foreign count of its cells by 5e-4 (relative), more than the kernel tolerates."""
    spec = next(s for s in build_topic_specs_for_level("100m") if s.name == "Geburtsland")
    spec = replace(spec, child_row_total_col=spec.child_row_total_col + "_adj")
    parent = pd.DataFrame([("A", 80, 20, 10, 5, 3, 2.01), ("B", 5, 4e-12, 1e-12, 1e-12, 1e-12, 1e-12)],
                          columns=["GITTER_ID_1km", *spec.parent_cat_cols])
    child = pd.DataFrame({"GITTER_ID_1km": ["A", "A", "B", "B"]})
    child[spec.child_cat_cols] = [[30, 8, 2, 2, 2, 2], [30, 12, 8, 2, 2, 0], [3, 0, 0, 0, 0, 0], [2, 0, 0, 0, 0, 0]]
    child[spec.child_row_total_col] = [40.0, 60.0, 3.0, 2.0]
    result = downscale_topics(parent, child, parent_id_col="GITTER_ID_1km", child_parent_id_col="GITTER_ID_1km",
                              specs=[spec], max_workers=1)["Geburtsland"]
    np.testing.assert_allclose(result.iloc[:, 2:].sum(axis=1), result.iloc[:, 1], atol=1e-9)
    np.testing.assert_allclose(result.iloc[:, :2].sum(axis=1), child[spec.child_row_total_col], atol=1e-6)
    np.testing.assert_allclose(result.iloc[:2, 2:].sum(), [10, 5, 3, 2], atol=0.02)


def _birth_frames(parent_rows, child_rows, dtype=float):
    """Parents and cells with Geburtsland values: (id, six categories) and (id, total, six categories)."""
    spec = next(s for s in build_topic_specs_for_level("100m") if s.name == "Geburtsland")
    spec = replace(spec, child_row_total_col=spec.child_row_total_col + "_adj")
    parent = pd.DataFrame(parent_rows, columns=["GITTER_ID_1km", *spec.parent_cat_cols])
    parent[spec.parent_cat_cols] = parent[spec.parent_cat_cols].astype(dtype)
    child = pd.DataFrame(child_rows, columns=["GITTER_ID_1km", spec.child_row_total_col, *spec.child_cat_cols],
                         ).astype({c: float for c in (spec.child_row_total_col, *spec.child_cat_cols)})
    return spec, parent, child


def _fit_births(spec, parent, child):
    return downscale_topics(parent, child, parent_id_col="GITTER_ID_1km", child_parent_id_col="GITTER_ID_1km",
                            specs=[spec], max_workers=1)["Geburtsland"]


def test_foreign_persons_without_group_margins_are_reported(monkeypatch, caplog):
    """Square A has foreign persons but no group at all: its cells get groups of 0, and the log says so."""
    monkeypatch.setattr(logging.getLogger("cleancensus"), "propagate", True)
    complete = ("B", 40, 10, 4, 3, 2, 1)
    cells = [("A", 60, 45, 15, 0, 0, 0, 0), ("A", 40, 35, 5, 0, 0, 0, 0), ("B", 50, 40, 10, 4, 3, 2, 1)]
    with caplog.at_level("WARNING", logger="cleancensus"):
        result = _fit_births(*_birth_frames([("A", 80, 20, 0, 0, 0, 0), complete], cells))
    (message,) = [r.getMessage() for r in caplog.records if r.levelno == logging.WARNING]
    assert "Geburtsland" in message and "1 of 2 parents" in message and "20.0 foreign persons" in message
    assert (result.iloc[:2, 2:] == 0).all(axis=None) and result.iloc[:2, 1].sum() == pytest.approx(20)

    caplog.clear()
    with caplog.at_level("WARNING", logger="cleancensus"):
        _fit_births(*_birth_frames([("A", 100, 0, 0, 0, 0, 0), complete],
                                   [("A", 100, 100, 0, 0, 0, 0, 0), cells[2]]))
    assert not caplog.records


def test_rescaling_group_margins_in_32_bit_columns():
    """Margins read as 32-bit numbers are rescaled without a lossy assignment (an error in pandas 3)."""
    parents = [("A", 80, 20, 10, 5, 3, 2.01), ("B", 40, 10, 4, 3, 2, 1)]
    cells = [("A", 40, 30, 8, 2, 2, 2, 2), ("A", 60, 30, 12, 8, 2, 2, 0), ("B", 50, 40, 10, 4, 3, 2, 1)]
    spec, parent, child = _birth_frames(parents, cells, "float32")
    with warnings.catch_warnings():
        warnings.simplefilter("error", FutureWarning)
        result = _fit_births(spec, parent, child)
    assert (parent.dtypes[spec.parent_cat_cols] == "float32").all()  # the input is not touched
    as_64_bit = parent.astype({c: float for c in spec.parent_cat_cols})
    assert_bitwise_equal(result, _fit_births(spec, as_64_bit, child))


EXTEND_TOPICS = ["Whg_Gebaeudetyp", "Pers_StaatsangGruppen"]


def run_extend(root, two_level):
    from cleancensus import stages
    from cleancensus.plausibility import HH_ADJ, HH_RAW, POP, SIZE_COLS

    root.mkdir(parents=True, exist_ok=True)
    (root / "c.toml").write_text(
        '[data]\ninputs_dir = "in"\noutputs_dir = "out"\nversion_tag = "t"\n'
        f'[harmonize]\ntopics = {EXTEND_TOPICS!r}\ntwo_level_topics = {str(two_level).lower()}\n'
        'derived_tenure = false\nderived_vacancy = false\n'.replace("'", '"'),
        encoding="utf-8")
    cfg = load_config(root / "c.toml")
    cfg.inputs_dir.mkdir()
    cfg.outputs_dir.mkdir()
    df10, df1, df100 = make_inputs(set(), EXTEND_TOPICS)
    residents = "Einwohner_Bevoelkerungszahl_100m-Gitter"       # nobody: fill_hidden_cells has nothing to fill
    for col in (residents, "DurchschnHHGroesse_Durchschn_Haushaltsgroesse_100m-Gitter", POP, HH_RAW, HH_ADJ,
                *SIZE_COLS):
        df100[col] = 0.0
    df1[[c.replace("_100m-", "_1km-") for c in (residents, HH_RAW)]] = 0.0
    df10.to_parquet(cfg.path_10, index=False)
    df1.to_parquet(cfg.path_1, index=False)
    df100.to_parquet(cfg.path_100, index=False)
    stages.run_stage_a(cfg)
    stages.run_stage_b(cfg)
    return cfg


def test_extend_and_sanity_cover_both_levels(tmp_path):
    from cleancensus.sanity import run_sanity

    cfg = run_extend(tmp_path / "on", True)
    topic = "Pers_StaatsangGruppen"
    for level, path in (("1km", cfg.out_1), ("100m", cfg.out_100)):
        cells = pd.read_parquet(path)
        columns, total = _six(level, topic)
        de, au, *groups = columns
        np.testing.assert_allclose(cells[de] + cells[au], cells[total], atol=1e-3)
        np.testing.assert_allclose(cells[groups].sum(axis=1), cells[au], atol=1e-3)
    assert run_sanity(cfg) == 0

    columns, _ = _six("100m", topic)
    fine = pd.read_parquet(cfg.out_100)
    fine.loc[0, columns[2]] += 5
    fine.to_parquet(cfg.out_100, index=False)
    assert run_sanity(cfg) >= 1

    off = run_extend(tmp_path / "off", False)
    cells = pd.read_parquet(off.out_100)
    np.testing.assert_allclose(cells[columns].sum(axis=1), cells[_six("100m", topic)[1]], atol=1e-3)
    assert run_sanity(off) == 0
