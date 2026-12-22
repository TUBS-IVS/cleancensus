import numpy as np
import pandas as pd
import pytest

from cleancensus.harmonization import build_topic_specs_for_level
from cleancensus.topics import build_new_topic_specs


# Published 10 km rows transcribed in the joint harmonization design.
ARCHIVE_ROWS = {
    "Geburtsland": ("CRS3035RES10000mN2740000E4300000", 11063, (9745, 1318, 607, 341, 333, 37)),
    "Pers_StaatsangGruppen": (
        "CRS3035RES10000mN2730000E4130000", 8923, (7530, 1393, 616, 483, 277, 17)
    ),
}


def _spec(topic, level):
    specs = build_topic_specs_for_level(level) + build_new_topic_specs(level, tiers=(1, 2, 3))
    return next(spec for spec in specs if spec.name == topic)


def _row(topic, level, cell_id, total, categories, parent_id=None):
    spec = _spec(topic, "1km" if level == "10km" else level)
    columns = spec.parent_cat_cols if level == "10km" else spec.child_cat_cols
    total_col = spec.child_row_total_col
    if level == "10km":
        total_col = total_col.replace("_1km-Gitter", "_10km-Gitter")
    row = {f"GITTER_ID_{level}": cell_id, total_col: total, **dict(zip(columns, categories))}
    if level != "10km":
        parent_level = {"1km": "10km", "100m": "1km"}[level]
        row[f"GITTER_ID_{parent_level}"] = parent_id
    return row


@pytest.mark.parametrize("topic", ARCHIVE_ROWS)
def test_two_level_totals(topic, tmp_path):
    from cleancensus.hierarchy import harmonize_hierarchy, split_hierarchy

    top_id, total, values = ARCHIVE_ROWS[topic]
    top = pd.DataFrame([_row(topic, "10km", top_id, total, values)])
    mid = pd.DataFrame([
        _row(topic, "1km", "b", 7, (7, 0, 0, 0, 0, 0), top_id),
        _row(topic, "1km", "a", 9, (5, 4, 4, 0, 0, 0), top_id),
    ], index=[4, 2])
    fine = pd.DataFrame([
        _row(topic, "100m", "c3", 99, (70, 29, 0, 29, 0, 0), "a"),
        _row(topic, "100m", "c2", 30, (30, 0, 0, 0, 0, 0), "b"),
        _row(topic, "100m", "c1", 50, (48, 2, 2, 0, 0, 0), "b"),
    ], index=[1, 1, 0])
    fine["POP_TOTAL_100m_adj"] = [101, 55, 321]
    fine["Deutschland_Staatsangehoerigkeit_100m-Gitter"] = [20, 10, 5]
    top_out, mid_out, fine_out, events = harmonize_hierarchy(top, mid, fine, topics=(topic,))
    spec_1 = _spec(topic, "1km")
    spec_100 = _spec(topic, "100m")
    first, second = split_hierarchy(spec_100)
    assert first.child_cat_cols == spec_100.child_cat_cols[:2]
    assert second.child_cat_cols == spec_100.child_cat_cols[2:]
    assert second.child_row_total_col == first.child_cat_cols[1]
    assert tuple(top_out[spec_1.parent_cat_cols].iloc[0]) == values
    assert (values[0], values[1], sum(values[2:])) == (
        (9745, 1318, 1318) if topic == "Geburtsland" else (7530, 1393, 1393)
    )
    pd.testing.assert_frame_equal(
        fine_out.loc[:, ["POP_TOTAL_100m_adj", "Deutschland_Staatsangehoerigkeit_100m-Gitter"]],
        fine.loc[:, ["POP_TOTAL_100m_adj", "Deutschland_Staatsangehoerigkeit_100m-Gitter"]],
    )
    assert fine_out["GITTER_ID_100m"].tolist() == ["c3", "c2", "c1"]
    assert fine_out.index.tolist() == [1, 1, 0]
    path = tmp_path / "fine.parquet"
    fine_out.to_parquet(path)
    fine_out = pd.read_parquet(path)
    for frame, spec in [(mid_out, spec_1), (fine_out, spec_100)]:
        columns = spec.child_cat_cols
        np.testing.assert_allclose(frame[columns[:2]].sum(axis=1), frame[spec.child_row_total_col + "_adj"])
        np.testing.assert_allclose(frame[columns[2:]].sum(axis=1), frame[columns[1]])
    np.testing.assert_allclose(mid_out[spec_1.child_cat_cols].sum(), values)
    np.testing.assert_allclose(
        fine_out.groupby("GITTER_ID_1km")[spec_100.child_cat_cols].sum(),
        mid_out.set_index("GITTER_ID_1km").sort_index()[spec_1.child_cat_cols],
        atol=1e-7,
    )
    assert "unresolved" not in set(events["event"])


def test_missing_hierarchy_signals_use_explicit_priors_or_remain_unresolved():
    from cleancensus.hierarchy import harmonize_hierarchy

    topic = "Geburtsland"
    top = pd.DataFrame([_row(topic, "10km", "top", 10, (8, 2, None, None, None, None))])
    mid = pd.DataFrame([_row(topic, "1km", "mid", 10, (None,) * 6, "top")])
    fine = pd.DataFrame([
        _row(topic, "100m", "fine", 10, (None,) * 6, "mid"),
        _row(topic, "100m", "orphan", 8, (5, None, 2, 1, None, None)),
        _row(topic, "100m", "zero", 0, (None,) * 6),
        _row(topic, "100m", "no_signal", 10, (None,) * 6),
    ])
    _, _, result, events = harmonize_hierarchy(top, mid, fine)
    categories = _spec(topic, "100m").child_cat_cols
    assert result.loc[0, categories[:2]].tolist() == [8, 2]
    assert result.loc[0, categories[2:]].isna().all()
    assert result.loc[1, categories].tolist() == [5, 3, 2, 1, 0, 0]
    assert result.loc[2, categories].tolist() == [0] * 6
    assert result.loc[3, categories].isna().all()
    assert ("orphan", "estimated_foreign", 3.0) in list(
        events[["gitter_id", "event", "mass"]].itertuples(index=False, name=None)
    )
    assert "no_signal" in set(events.loc[events["event"] == "unresolved", "gitter_id"])
    _, _, result, events = harmonize_hierarchy(
        top, mid, fine, priors={topic: ((0.8, 0.2), (1, 1, 0, 0))},
    )
    assert result.loc[0, categories].tolist() == [8, 2, 1, 1, 0, 0]
    assert ("fine", "parent_prior", 2.0) in list(
        events[["gitter_id", "event", "mass"]].itertuples(index=False, name=None)
    )


def test_linked_groups_require_complete_child_ids_when_evidence_is_supplied():
    from cleancensus.hierarchy import harmonize_hierarchy

    top = pd.DataFrame([_row("Geburtsland", "10km", "top", 10, (8, 2, 2, 0, 0, 0))])
    mid = pd.DataFrame([_row("Geburtsland", "1km", "mid", 10, (8, 2, 2, 0, 0, 0), "top")])
    fine = pd.DataFrame([_row("Geburtsland", "100m", "c", 1, (1, 0, 0, 0, 0, 0), "mid")])
    fine.attrs["complete_parent_ids"] = set()
    with pytest.raises(ValueError, match="mid"):
        harmonize_hierarchy(top, mid, fine)
