import pandas as pd
import pytest


def test_bad_group(tmp_path):
    from tools.joint_pilot import load_group

    cells = tmp_path / "cells.parquet"
    parents = tmp_path / "parents.parquet"
    pd.DataFrame({"GITTER_ID_1km": ["p"], "expected_children": [2]}).to_parquet(parents)
    for ids, error in [(["a"], "incomplete"), (["a", "a"], "duplicate")]:
        pd.DataFrame({"GITTER_ID_1km": ["p"]*len(ids), "GITTER_ID_100m": ids}).to_parquet(cells)
        with pytest.raises(ValueError, match=error):
            load_group(cells, parents, "p")


def test_missing_is_not_zero():
    from tools.joint_pilot import parse_raw

    data = pd.DataFrame({"x": ["0", "–", "", "7"]}, index=["a", "b", "c", "d"])
    values, status = parse_raw(data, pd.Index(list("abcde")))
    assert values.x.iloc[0] == 0 and values.x.isna().sum() == 3
    assert status.x.tolist() == ["zero", "suppressed", "blank", "observed", "absent"]
    with pytest.raises(ValueError):
        parse_raw(pd.DataFrame({"x": ["invalid"]}), pd.Index([0]))


def test_destatis_windows_suppression(tmp_path):
    import zipfile
    from tools.joint_pilot import _slice

    with zipfile.ZipFile(tmp_path / "source.zip", "w") as archive:
        archive.writestr("source.csv", b"id;x;y;count\na;0;0;\x96\n")
        _, state = _slice(archive, "source.csv", ["a"])
    assert state.iloc[0, 0] == "suppressed"


def test_roundtrip(tmp_path):
    from tools.joint_pilot import write_variant

    before = pd.DataFrame({"GITTER_ID_100m": ["a", "b", "c"], "GITTER_ID_1km": ["p", "q", "r"],
                           "is_orphan": [False, False, True], "AGE_20": [1., 2., 0.]})
    parents = pd.DataFrame({"GITTER_ID_1km": ["p", "q"], "expected_children": [1, 1]})
    result = write_variant(tmp_path, before, before.iloc[::-1], parents)
    pd.testing.assert_frame_equal(result, before)
    changed = before.copy()
    changed.loc[0, "AGE_20"] = 0
    with pytest.raises(AssertionError):
        write_variant(tmp_path, before, changed, parents)


def test_first_conflict_selects_all_children():
    from tools.joint_pilot import first_conflict, CELL, PARENT, catalog

    spec = {s.name: s.child_cat_cols[0] for s in catalog()}
    data = pd.DataFrame({CELL: list("abcdef"), PARENT: list("bbbaac"),
                         "POP_TOTAL_100m_adj": [2, 0, 3, 5, 6, 8],
                         spec["Haushaltsgroesse"]: [0] * 6,
                         spec["Lebensform"]: [1, 0, 0, 0, 0, 1],
                         spec["HH_Familientyp"]: [0] * 6})
    assert first_conflict(data.iloc[::-1]) == "b"
    with pytest.raises(ValueError, match="conflict"):
        first_conflict(data.iloc[2:])


def test_changes_align_by_cell():
    from tools.joint_pilot import change_metrics, CELL
    x = pd.DataFrame({CELL: ["a", "b"], "count": [0., 2.]})
    assert change_metrics(x, x.iloc[::-1], ["count"])["absolute"] == 0
    assert change_metrics(x, x.assign(count=[1., 1.]), ["count"])["opened"] == 1
    with pytest.raises(ValueError):
        change_metrics(x, x.iloc[:1], ["count"])



def test_joined_outputs_reject_changed_parent():
    from tools.joint_pilot import validate_membership, CELL, PARENT
    grid = pd.DataFrame({CELL: ["a", "b"], PARENT: ["A", "B"]})
    validate_membership(grid, grid.iloc[::-1])
    with pytest.raises(ValueError, match="membership"):
        validate_membership(grid, grid.assign(**{PARENT: ["B", "A"]}))
