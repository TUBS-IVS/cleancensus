"""The comparison of a cell file with the municipal census tables (tools/check_municipalities.py).

The tables and cell files are built here; every expected number is worked out by hand in the comment above the test.
"""
from __future__ import annotations

import sys
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import check_municipalities as cm  # noqa: E402

A, B, C, D = "010010000001", "010010000002", "010010000003", "010010000004"
# A has 300 residents, B 5,000; C is only in the cell file, D only in the tables.
SIZE_COLUMNS = list(cm.TOPICS[0].cell_columns)
SIZE_COLUMNS = [g[0] for g in SIZE_COLUMNS]
FAMILY_COLUMNS = [g[0] for g in cm.TOPICS[2].cell_columns]


def _write_workbook(folder: Path, name: str, sheet: str, frame: pd.DataFrame) -> None:
    with pd.ExcelWriter(folder / f"Regionaltabelle_{name}.xlsx", engine="openpyxl") as writer:
        frame.to_excel(writer, sheet_name=sheet, index=False)


def make_tables(folder: Path, households: dict[str, list[float]], residents: dict[str, float]) -> Path:
    """Residents and the household sizes and family types (the latter all 5 each); no other workbook."""
    folder.mkdir(exist_ok=True)
    rows = [{"Berichtszeitpunkt": "x", "_RS": "01001", "Name": "Kreis", "Regionalebene": "Kreis", "EWZ": 99999}]
    rows += [{"Berichtszeitpunkt": "x", "_RS": rs, "Name": rs, "Regionalebene": "Gemeinde", "EWZ": n}
             for rs, n in residents.items()]
    _write_workbook(folder, "Bevoelkerung", "CSV-Einwohnerzahl", pd.DataFrame(rows))
    rows = [{"Berichtszeitpunkt": "x", "_RS": "01001", "Name": "Kreis", "Reg_Ebene": "Kreis",
             **{f"HH_SIZE_NAT__{i}": 1 for i in range(1, 7)}}]
    for rs, values in households.items():
        rows.append({"Berichtszeitpunkt": "x", "_RS": rs, "Name": rs, "Reg_Ebene": "Gemeinde",
                     **{f"HH_SIZE_NAT__{i}": v if v else "/" for i, v in enumerate(values, 1)},
                     **{f"HHTYP_FAM__{i}": 5 for i in range(1, 6)}})
    _write_workbook(folder, "Haushalte", "CSV-Haushalte", pd.DataFrame(rows))
    return folder


def make_cells(path: Path, per_municipality: dict[str, list[list[float]]],
               outside: dict[str, list[float]] | None = None, families: bool = False) -> Path:
    """One row per cell: the household sizes of the cell and, if given, the persons outside households."""
    rows = []
    for rs, cells in per_municipality.items():
        for i, sizes in enumerate(cells):
            row = {cm.KEY: rs, **dict(zip(SIZE_COLUMNS, sizes)),
                   cm.HOUSEHOLDS: float(sum(sizes)), cm.POPULATION: 2.0 * sum(sizes)}
            if outside is not None:
                row[cm.OUTSIDE] = outside[rs][i]
            if families:
                row.update({c: 1.0 for c in FAMILY_COLUMNS})
            rows.append(row)
    pd.DataFrame(rows).to_parquet(path)
    return path


def make_persons(path: Path, private: dict[str, float]) -> Path:
    def row(code, second_label, value):
        return {"1_variable_attribute_code": code, "2_variable_attribute_label": "Insgesamt",
                "3_variable_attribute_label": second_label, "value": value}

    rows = []
    for rs, value in private.items():
        rows.append(row(rs, "Insgesamt", value))
        rows.append(row(rs, "Ehepaar", value / 2))
    rows.append(row("01001", "Insgesamt", 1))
    csv = pd.DataFrame(rows).to_csv(sep=";", index=False)
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("1000A-2081_de_flat.csv", csv.encode("utf-8-sig"))
    return path


# Table A: 10 in class 1, 10 in class 2 (total 20).   Cells of A: 5 and 15 (total 20).
# Table B: 30 / 30 / 40 (total 100).
# Cells of B: 20 / 10 / 10 (total 40, scaled to 100: 50 / 25 / 25 %).
# A: half of (|.5-.25| + |.5-.75|) = .25, weight 20.  B: half of (|.3-.5| + |.3-.25| + |.4-.25|) = .20, weight 100.
# Wrong class: all = (.25 * 20 + .20 * 100) / 120 = 20.8333 %; A is below 500 residents: 25 %;
# B is in 2,000 to 10,000: 20 %.
# Total difference: (|20 - 20| + |100 - 40|) / 120 = 50 %.
TABLE = {A: [10, 10, 0, 0, 0, 0], B: [30, 30, 40, 0, 0, 0], D: [7, 7, 7, 0, 0, 0]}
RESIDENTS = {A: 300, B: 5000, D: 400}
CELLS = {A: [[2, 10, 0, 0, 0, 0], [3, 5, 0, 0, 0, 0]],
         B: [[10, 5, 5, 0, 0, 0], [10, 5, 5, 0, 0, 0]],
         C: [[4, 0, 0, 0, 0, 0]]}


@pytest.fixture
def tables(tmp_path) -> Path:
    return make_tables(tmp_path / "tables", TABLE, RESIDENTS)


@pytest.fixture
def cells(tmp_path) -> Path:
    return make_cells(tmp_path / "cells.parquet", CELLS)


def household_row(result: cm.Result) -> dict:
    return next(r for r in result.rows if r["topic"] == "household size")


def test_wrong_class_by_hand_and_size_classes(tables, cells):
    (result,) = cm.run(cells, tables)
    row = household_row(result)
    assert row["municipalities"] == 2
    assert row["all"] == pytest.approx(100 * 25 / 120)
    assert row["below_500"] == pytest.approx(25.0)
    assert row["2000_10000"] == pytest.approx(20.0)
    assert np.isnan(row["500_2000"]) and np.isnan(row["above_10000"])
    assert row["total_diff_pct"] == pytest.approx(50.0)
    assert (row["sum_file"], row["sum_official"]) == (60.0, 120.0)


def test_municipalities_with_a_class_without_a_number_are_counted(tmp_path, cells):
    # A has "/" in three classes, B a number in every class: 1 of 2 municipalities with 20 of 120 households.
    # D has gaps, too, but is not in the cell file.
    tables = make_tables(tmp_path / "tables", {**TABLE, B: [30, 30, 10, 10, 10, 10]}, RESIDENTS)
    families = make_cells(tmp_path / "families.parquet", CELLS, families=True)
    for path in (cells, families):
        (result,) = cm.run(path, tables)
        found = [n for n in result.notes if "class without a number" in n]
        assert found[0] == ("household size: 1 of 2 municipalities have a class without a number in the table, which "
                            "counts as 0 (16.7 % of the table total)")
        assert household_row(result)["municipalities"] == 2      # still scored
    # The families have a number everywhere.
    assert len(found) == 2 and found[1].startswith("family type: 0 of 2 municipalities")


def test_the_four_size_classes_split_at_their_edges():
    # Municipality i has half the table in the wrong class: e_i = .1 ... .6 (official 10 / 0, cells 10 (1 - e) / 10 e).
    sizes = np.array([499, 500, 1999, 2000, 9999, 10000])
    errors = np.array([.1, .2, .3, .4, .5, .6])
    official = np.tile([10.0, 0.0], (6, 1))
    counted = np.c_[10 * (1 - errors), 10 * errors]
    row = cm.wrong_class(official, counted, sizes)
    assert row["below_500"] == pytest.approx(10)
    assert row["500_2000"] == pytest.approx(25)
    assert row["2000_10000"] == pytest.approx(45)
    assert row["above_10000"] == pytest.approx(60)
    assert row["all"] == pytest.approx(35)


def test_municipalities_in_only_one_source_are_counted_and_named_not_scored(tables, cells):
    (result,) = cm.run(cells, tables)
    assert result.only_in_file == [C] and result.only_in_tables == [D]
    text = cm.format_result(result)
    assert "only in the cell file: 1 (4 households" in text and "only in the tables: 1" in text
    assert C in text and D in text
    assert household_row(result)["municipalities"] == 2 and household_row(result)["sum_file"] == 60.0


def test_missing_topics_are_named_and_skipped(tables, tmp_path):
    cells = make_cells(tmp_path / "cells.parquet", CELLS)  # no family type columns
    (result,) = cm.run(cells, tables)
    assert [r["topic"] for r in result.rows] == ["household size"]
    notes = "\n".join(result.notes)
    assert ("skipped family type: cells.parquet lacks column(s) "
            "EinpersHH_SingleHH_Typ_priv_HH_Familie_100m-Gitter") in notes
    assert "skipped way of living: the table Regionaltabelle_Haushalte.xlsx lacks column(s) HHTYP_LEB__1" in notes
    assert "skipped owners: Regionaltabelle_Gebaeude_Wohnungen.xlsx is not in" in notes
    assert "skipped age (11 groups): Regionaltabelle_Demografie.xlsx is not in" in notes
    assert "skipped persons outside private households: no --persons table given" in notes


def test_a_second_file_stands_next_to_the_first_and_the_csv_has_both(tables, cells, tmp_path, capsys):
    exact = make_cells(tmp_path / "exact.parquet", {A: [[5, 5, 0, 0, 0, 0], [5, 5, 0, 0, 0, 0]],
                                                    B: [[15, 15, 20, 0, 0, 0], [15, 15, 20, 0, 0, 0]]})
    out = tmp_path / "out.csv"
    assert cm.main([str(cells), "--compare", str(exact), "--tables", str(tables), "--out", str(out)]) == 0
    printed = capsys.readouterr().out
    assert f"== difference: {exact} minus {cells}" in printed
    frame = pd.read_csv(out)
    assert list(frame["role"]) == ["cells", "compare"] and list(frame["topic"]) == ["household size"] * 2
    assert frame.loc[0, "all"] == pytest.approx(100 * 25 / 120) and frame.loc[1, "all"] == pytest.approx(0.0)
    assert frame.loc[1, "total_diff_pct"] == pytest.approx(0.0)
    # the difference line: 0 - 20.833 = -20.833 in the first column
    assert "-20.833%" in printed


def test_persons_outside_households_sum_and_absolute_deviation(tables, tmp_path):
    # Official: residents - persons in private households = 300 - 280 = 20 for A, 5000 - 4900 = 100 for B.
    # File: 10 + 15 = 25 for A, 30 + 30 = 60 for B.
    # Errors 5 and 40: all = 45 / 120 = 37.5 %, A (below 500) 25 %, B 40 %.
    cells = make_cells(tmp_path / "cells.parquet", CELLS, outside={A: [10, 15], B: [30, 30], C: [3]})
    persons = make_persons(tmp_path / "1000A-2081_de_flat.zip", {A: 280, B: 4900, C: 10, D: 390})
    (result,) = cm.run(cells, tables, persons)
    row = next(r for r in result.rows if r["topic"] == "persons outside private households")
    assert (row["sum_file"], row["sum_official"]) == (85.0, 120.0)
    assert row["all"] == pytest.approx(37.5) and row["below_500"] == pytest.approx(25.0)
    assert row["2000_10000"] == pytest.approx(40.0)
    assert row["municipalities"] == 2 and row["measure"] == "abs_deviation"
    assert row["total_diff_pct"] == pytest.approx(100 * 35 / 120)


def test_persons_outside_households_missing_column_is_named_and_skipped(tables, cells, tmp_path):
    persons = make_persons(tmp_path / "p.zip", {A: 280, B: 4900})
    (result,) = cm.run(cells, tables, persons)
    assert [r["topic"] for r in result.rows] == ["household size"]
    assert f"skipped persons outside private households: cells.parquet lacks column {cm.OUTSIDE}" in result.notes


def test_a_missing_residents_table_stops_the_run(tmp_path, cells):
    (tmp_path / "empty").mkdir()
    with pytest.raises(FileNotFoundError, match="Regionaltabelle_Bevoelkerung.xlsx"):
        cm.run(cells, tmp_path / "empty")


def test_nothing_to_compare_gives_exit_code_one(tables, tmp_path, capsys):
    pd.DataFrame({cm.KEY: [A, B]}).to_parquet(tmp_path / "bare.parquet")
    assert cm.main([str(tmp_path / "bare.parquet"), "--tables", str(tables)]) == 1
    assert "nothing could be compared" in capsys.readouterr().err
