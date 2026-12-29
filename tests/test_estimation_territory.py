"""Territorial continuity of the v9 cells before annual calibration."""

from datetime import date
import json

import pandas as pd
import pytest
from openpyxl import Workbook

from cleancensus.estimation.territory import reconcile_territory


A, B, C = "010595919101", "010595919141", "010595919126"
D, E = "010595920126", "010615920126"
X = "031010000000"


def change(day, old, new, kind, *, legal=None, level="Gemeinde", name="New"):
    def ags(key):
        return key[:5] + key[-3:] if len(str(key)) == 12 else None

    return ["01/2022/0001-R", level, old, ags(old), "Old", kind, 100, 1, new, ags(new),
            name, legal or day, day]


def annual(folder, year, *changes):
    book = Workbook()
    sheet = book.active
    sheet.title = "Gebietsaenderungen"
    sheet.append([f"Gebietsänderungen vom 01.01. - 31.12.{year}"])
    sheet.append(["Kennziffer", "Regionaleinheit"])
    sheet.append([None, None, "Amtlicher Regionalschlüssel (ARS)", "Amtlicher Gemeindeschlüssel (AGS)",
                  "Name", "Änderungsart 1)", "Fläche qm", "Einwohner",
                  "Amtlicher Regionalschlüssel (ARS)", "Amtlicher Gemeindeschlüssel (AGS)",
                  "Name", "juristisch", "statistisch"])
    sheet.append([])
    for row in changes:
        sheet.append(row)
    sheet.append(["1) Änderungsart:"])
    book.save(folder / f"{year}.xlsx")


def cells():
    return pd.DataFrame({"cell_id": ["a", "b", "x"], "ars": [A, B, X],
                         "ags": ["01059101", "01059141", "03101000"],
                         "municipality": ["A", "B", "City"], "residents": [2, 5, 6],
                         "GITTER_ID_1km": ["p", "q", "p"]}, index=[4, 1, 5])


def test_chain_uses_statistical_date_and_keeps_grid_and_people(tmp_path):
    annual(tmp_path, 2022, change("15.05.2022", X, B, 3),
           change("16.05.2022", A, C, 1), change("16.05.2022", B, C, "1"))
    annual(tmp_path, 2023, change("31.12.2023", E, E, 4, name="Renamed"),
           change("01.07.2023", D, E, 3), change("01.01.2023", C, D, 3, legal="18.12.2022"))
    original = cells()
    first = reconcile_territory(original, tmp_path, 2022).require_resolved()
    assert first.ars.tolist() == [C, C, X]
    result = reconcile_territory(original, tmp_path, 2023)
    updated = result.require_resolved()
    assert updated.ars.tolist() == [E, E, X]
    assert updated.ags.tolist() == ["01061126", "01061126", "03101000"]
    assert updated.municipality.tolist() == ["Renamed", "Renamed", "City"]
    assert updated.residents.groupby(updated.ars).sum().to_dict() == {E: 7, X: 6}
    assert result.events.effective.max() == date(2023, 12, 31)
    pd.testing.assert_series_equal(updated.GITTER_ID_1km, original.GITTER_ID_1km)
    pd.testing.assert_frame_equal(original, cells())


def test_same_day_is_one_transition_and_updates_v9_components(tmp_path):
    annual(tmp_path, 2022, change("01.06.2022", A, B, 3), change("01.06.2022", B, A, 3))
    raw = cells().rename(columns={"cell_id": "GITTER_ID_100m", "ars": "RegionalSchlüssel_ARS"})
    raw["Gemeinde"] = ["101", "141", "000"]
    updated = reconcile_territory(raw, tmp_path, 2022).require_resolved()
    assert updated.RegionalSchlüssel_ARS.tolist() == [B, A, X]
    assert updated.Gemeinde.tolist() == ["141", "101", "000"]
    assert updated.ags.tolist() == ["01059141", "01059101", "03101000"]


def test_association_change_preserves_ags_and_county_rekeys_members(tmp_path):
    annual(tmp_path, 2022, change("01.06.2022", A[:9], D[:9], "3, 4", level="Gemeindeverband"),
           change("01.08.2022", D[:5], E[:5], 3, level="Kreis"))
    updated = reconcile_territory(cells(), tmp_path, 2022).require_resolved()
    assert updated.ars.tolist() == ["010615920101", "010615920141", X]
    assert updated.ags.tolist() == ["01061101", "01061141", "03101000"]


def test_unchanged_keys_in_partial_exchange_block_without_evidence(tmp_path):
    annual(tmp_path, 2022, *(change("01.06.2022", src, dst, 2)
                            for src, dst in [(A, B), (A, A), (B, A), (B, B)]))
    result = reconcile_territory(cells(), tmp_path, 2022)
    assert set(result.unresolved.cell_id) == {"a", "b"}
    assert result.cells.residents.sum() == 13
    with pytest.raises(ValueError, match="unresolved"):
        result.require_resolved()


def test_split_uses_only_unique_dated_cell_evidence_then_continues(tmp_path):
    annual(tmp_path, 2022, change("01.06.2022", A, B, 1), change("01.06.2022", A, C, 1),
           change("01.09.2022", C, D, 3))
    proof = pd.DataFrame({"cell_id": ["a", "a"], "ars": [C, B],
                          "effective": ["2022-06-01", "2022-05-01"], "source": ["map", "old map"]})
    updated = reconcile_territory(cells(), tmp_path, 2022, evidence=proof).require_resolved()
    assert updated.ars.tolist() == [D, B, X]
    assert updated.cell_id.tolist() == ["a", "b", "x"]
    assert updated.residents.sum() == 13
    proof.loc[1, "effective"] = "2022-06-01"
    result = reconcile_territory(cells(), tmp_path, 2022, evidence=proof)
    assert result.unresolved.cell_id.tolist() == ["a"]
    with pytest.raises(ValueError, match="unresolved"):
        result.require_resolved()


def test_missing_intermediate_year_stops_reconciliation(tmp_path):
    annual(tmp_path, 2022, change("01.06.2022", A, B, 1))
    annual(tmp_path, 2024, change("01.06.2024", B, C, 1))
    result = reconcile_territory(cells(), tmp_path, 2024)
    assert "2023" in result.unresolved.reason.iloc[0]
    with pytest.raises(ValueError, match="2023"):
        result.require_resolved()


@pytest.mark.parametrize("column,value", [("cell_id", "x"), ("ags", "01059141"), ("ars", "10595919101")])
def test_bad_keys_are_rejected(tmp_path, column, value):
    frame = cells()
    frame.loc[4, column] = value
    with pytest.raises(ValueError, match=column):
        reconcile_territory(frame, tmp_path, 2022)


def test_numeric_association_key_in_official_sheet(tmp_path):
    annual(tmp_path, 2022, change("01.07.2022", 150820340, 150820341, 3,
                                  level="Gemeindeverband"))
    frame = pd.DataFrame({"ars": ["150820340340"], "cell_id": ["a"]})
    result = reconcile_territory(frame, tmp_path, 2022)
    assert result.require_resolved().ars.tolist() == ["150820341340"]
    assert result.cells.ags.tolist() == ["15082340"]


def test_local_transfer_with_only_outgoing_piece_preserves_verified_remainder(tmp_path):
    annual(tmp_path, 2022, change("01.01.2022", X, B, 3))
    (tmp_path / "supplement.csv").write_text(
        "source,level,old,new,kind,name,legal,effective\n"
        f"Gazette p.12,Gemeinde,{A},{B},2,Destination,2022-08-09,2022-08-09\n")
    data = cells()
    data.loc[1, ["ars", "ags"]] = [A, "01059101"]
    assert len(reconcile_territory(data, tmp_path, 2022).unresolved) == 2
    (tmp_path / "evidence.csv").write_text(
        f"cell_id,effective,ars,source\na,2022-08-09,{B},Map\nb,2022-08-09,{A},Map\n")
    result = reconcile_territory(data, tmp_path, 2022)
    assert result.require_resolved().ars.tolist() == [B, A, X]
    assert result.cells.municipality.tolist() == ["Destination", "B", "City"]
    assert result.cells.residents.sum() == 13


def test_missing_declared_supplement_never_appears_unchanged(tmp_path):
    annual(tmp_path, 2022, change("01.01.2022", A, B, 1))
    (tmp_path / "sources.json").write_text(json.dumps({"sha256": {"supplement.csv": "abc"}}))
    result = reconcile_territory(cells(), tmp_path, 2022)
    with pytest.raises(ValueError, match="supplement.csv"):
        result.require_resolved()


def test_wrong_year_or_truncated_workbook_cannot_clear_cells(tmp_path):
    annual(tmp_path, 2023, change("01.01.2023", A, B, 1))
    (tmp_path / "2023.xlsx").rename(tmp_path / "2022.xlsx")
    with pytest.raises(ValueError, match="2022"):
        reconcile_territory(cells(), tmp_path, 2022).require_resolved()
    annual(tmp_path, 2022)
    with pytest.raises(ValueError, match="2022"):
        reconcile_territory(cells(), tmp_path, 2022).require_resolved()


def test_partial_evidence_cannot_use_unrelated_target_or_unsigned_source(tmp_path):
    annual(tmp_path, 2022, change("01.06.2022", A, B, 2))
    proof = pd.DataFrame({"cell_id": ["a"], "ars": [X], "effective": ["2022-06-01"],
                          "source": ["unrelated"]})
    result = reconcile_territory(cells(), tmp_path, 2022, evidence=proof)
    assert result.unresolved.cell_id.tolist() == ["a"]
    proof.loc[0, "source"] = ""
    with pytest.raises(ValueError, match="source"):
        reconcile_territory(cells(), tmp_path, 2022, evidence=proof)


def test_spatial_snapshot_is_cell_specific_and_precedes_later_changes(tmp_path):
    annual(tmp_path, 2022, change("01.01.2022", C, D, 3))
    annual(tmp_path, 2023, change("01.08.2023", C, D, 3))
    (tmp_path / "supplement.csv").write_text(
        "source,level,old,new,kind,name,legal,effective,cell_id\n"
        f"Map,Gemeinde,{A},{C},snapshot,Target,,2022-12-31,a\n"
        f"Disputed boundary,Gemeinde,{X},,snapshot,,,2023-12-31,x\n")
    frame = cells()
    frame.loc[1, ["ars", "ags"]] = [A, "01059101"]
    first = reconcile_territory(frame, tmp_path, 2022)
    assert first.require_resolved().ars.tolist() == [C, A, X]
    result = reconcile_territory(frame, tmp_path, 2023)
    assert result.cells.ars.tolist() == [D, A, X]
    assert result.unresolved.cell_id.tolist() == ["x"]
    with pytest.raises(ValueError, match="unresolved"):
        result.require_resolved()


def test_wrong_origin_or_competing_snapshots_cannot_reassign_a_cell(tmp_path):
    annual(tmp_path, 2022, change("01.01.2022", A, B, 3))
    (tmp_path / "supplement.csv").write_text(
        "source,level,old,new,kind,name,legal,effective,cell_id\n"
        f"Map,Gemeinde,{C},{D},snapshot,Town,,2022-12-31,a\n"
        f"Map,Gemeinde,{B},{C},snapshot,Town,,2022-12-31,b\n"
        f"Other map,Gemeinde,{B},{D},snapshot,Other,,2022-12-31,b\n")
    result = reconcile_territory(cells(), tmp_path, 2022)
    assert result.cells.ars.tolist() == [A, B, X]
    assert set(result.unresolved.cell_id) == {"a", "b"}


def test_association_dissolution_needs_member_records(tmp_path):
    annual(tmp_path, 2022, change("01.06.2022", A[:9], D[:9], 1, level="Gemeindeverband"),
           change("01.06.2022", A, D, 1))
    result = reconcile_territory(cells(), tmp_path, 2022)
    assert result.cells.ars.tolist() == [D, B, X]
    assert result.unresolved.cell_id.tolist() == ["b"]


def test_text_ags_and_ars_need_not_share_pandas_storage_type(tmp_path):
    data = cells()
    data["ags"] = data.ags.astype("string")
    data["ars"] = data.ars.astype("category")
    annual(tmp_path, 2022, change("01.06.2022", A, C, 1))
    result = reconcile_territory(data, tmp_path, 2022)
    assert result.require_resolved().ars.tolist() == [C, B, X]
    assert result.cells.ags.tolist() == ["01059126", "01059141", "03101000"]


def test_source_checksums_prevent_silent_replacement(tmp_path):
    annual(tmp_path, 2022, change("01.06.2022", A, B, 1))
    (tmp_path / "sources.json").write_text(json.dumps({"sha256": {"2022.xlsx": "abc"}}))
    with pytest.raises(ValueError, match="2022.xlsx"):
        reconcile_territory(cells(), tmp_path, 2022).require_resolved()


def test_ambiguous_grid_id_aliases_rejected(tmp_path):
    data = cells()
    data["GITTER_ID_100m"] = ["b", "a", "x"]
    with pytest.raises(ValueError, match="cell_id"):
        reconcile_territory(data, tmp_path, 2022)


def test_earlier_replay_does_not_require_a_later_workbook(tmp_path):
    annual(tmp_path, 2022, change("01.06.2022", A, B, 1))
    (tmp_path / "sources.json").write_text(json.dumps({"sha256": {"2023.xlsx": "abc"}}))
    result = reconcile_territory(cells(), tmp_path, 2022)
    assert result.require_resolved().ars.tolist() == [B, B, X]
