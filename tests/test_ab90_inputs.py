"""AB90 uses numeric entries of the original household size table."""

from zipfile import ZipFile

import numpy as np
import pandas as pd
import pytest

from cleancensus import ab90_inputs
from cleancensus.hidden_cells import residents_column
from cleancensus.household_feasibility import CELL
from cleancensus.plausibility import HH_RAW


def write_archive(destatis, *rows):
    header = ("GITTER_ID_100m;Insgesamt_Haushalte;1_Person;2_Personen;3_Personen;"
              "4_Personen;5_Personen;6_Personen_und_mehr")
    with ZipFile(destatis / ab90_inputs._ZIP, "w") as archive:
        archive.writestr(ab90_inputs._CSV, "\r\n".join([header, *rows]).encode("utf-8-sig"))


def cells(*rows):
    return pd.DataFrame(rows, columns=[CELL, residents_column("100m"), HH_RAW])


def test_numeric_zero_is_an_anchor_and_missing_entries_stay_unknown(tmp_path):
    write_archive(tmp_path, "A;3;0;–;2;;–;1", "outside;1;1;0;0;0;0;0", "B;3;3;0;0;0;0;0")
    frame = cells(("B", 3, 3), ("missing", 5, 0), ("A", 15, 3))
    frame.index = [4, 4, 1]
    result = ab90_inputs.load_anchors(frame, tmp_path)
    expected = np.array([
        [3, 0, 0, 0, 0, 0],
        [np.nan] * 6,
        [0, np.nan, 2, np.nan, np.nan, 1],
    ])
    np.testing.assert_array_equal(result, expected, strict=True)


def test_raw_totals_and_minimum_residents_gate_the_whole_row(tmp_path):
    write_archive(tmp_path, "short;4;3;–;–;–;–;–", "excess;3;4;0;0;0;0;0",
                  "six;3;0;0;0;0;0;3", "empty;0;0;0;0;0;0;0", "no_pop;3;3;0;0;0;0;0",
                  "boundary;3;0;0;0;0;0;3")
    frame = cells(("short", 4, 4), ("excess", 4, 3), ("six", 17, 3),
                  ("empty", 1, 0), ("no_pop", 0, 3), ("boundary", 18 - 0.00005, 3))
    result = ab90_inputs.load_anchors(frame, tmp_path)
    assert np.isnan(result[:-1]).all()
    np.testing.assert_array_equal(result[-1], [0, 0, 0, 0, 0, 3])


def test_missing_raw_values_do_not_qualify(tmp_path):
    write_archive(tmp_path, "A;3;3;0;0;0;0;0", "B;3;3;0;0;0;0;0")
    frame = cells(("A", None, 3), ("B", 3, None)).convert_dtypes()
    assert np.isnan(ab90_inputs.load_anchors(frame, tmp_path)).all()


@pytest.mark.parametrize("key", [None, "A"])
def test_missing_or_duplicate_input_id(tmp_path, key):
    with pytest.raises(ValueError, match=CELL):
        ab90_inputs.load_anchors(cells(("A", 3, 3), (key, 3, 3)), tmp_path)


@pytest.mark.parametrize("batch_size", [1, 2])
def test_duplicate_publication_within_or_across_batches(tmp_path, monkeypatch, batch_size):
    monkeypatch.setattr(ab90_inputs, "_BATCH_SIZE", batch_size)
    write_archive(tmp_path, "A;3;3;–;–;–;–;–", "A;3;–;3;–;–;–;–")
    with pytest.raises(ValueError, match=CELL):
        ab90_inputs.load_anchors(cells(("A", 7, 3)), tmp_path)


@pytest.mark.parametrize("row", ["A;4;3;–;–;–;–;–", "B;3;3;–;–;–;–;–"])
def test_archive_must_agree_with_raw_household_total(tmp_path, row):
    write_archive(tmp_path, row)
    with pytest.raises(ValueError, match="totals"):
        ab90_inputs.load_anchors(cells(("A", 3, 3)), tmp_path)


@pytest.mark.parametrize("invalid", ["-1", "inf", "unknown"])
def test_invalid_class_count_is_not_missing(tmp_path, invalid):
    write_archive(tmp_path, f"A;3;3;{invalid};–;–;–;–")
    with pytest.raises(ValueError):
        ab90_inputs.load_anchors(cells(("A", 5, 3)), tmp_path)


LIVING = "Typ_des_privaren_Haushalts_Lebensform.zip"
FAMILY = "Typ_des_privaten_Haushalts_Familien.zip"
SENIOR = "Seniorenstatus_eines_privaten_Haushalts.zip"
HEADERS = {
    LIVING: "GITTER_ID_100m;x_mp_100m;y_mp_100m;Insgesamt_Haushalte;EinpersHH_SingleHH;Ehepaare;EingetrLebensp;"
            "NichtehelLebensg;AlleinerzMuetter;AlleinerzVaeter;MehrpersHHohneKernfam",
    FAMILY: "GITTER_ID_100m;x_mp_100m;y_mp_100m;Insgesamt_Haushalte;EinpersHH_SingleHH;Paare_ohneKind;Paare_mitKind;"
            "Alleinerziehende;MehrpersHHohneKernfam",
    SENIOR: "GITTER_ID_100m;x_mp_100m;y_mp_100m;Insgesamt_Haushalte;HH_nurSenioren;HH_mitSenioren;HH_ohneSenioren",
}


def write_table(destatis, archive, *rows):
    """Rows start with the cell ID. Coordinates are added, the member sits in its registered folder."""
    from cleancensus import destatis_csv
    member = destatis_csv.DESTATIS_TABLES[archive]["csv_names"]["100m"]
    lines = [HEADERS[archive], *(row.replace(";", ";0;0;", 1) for row in rows)]
    with ZipFile(destatis / archive, "w") as archive_file:
        archive_file.writestr(member, "\r\n".join(lines).encode("utf-8-sig"))


def test_sizes_return_every_numeric_entry_without_the_plausibility_gate(tmp_path):
    write_archive(tmp_path, "A;3;0;–;2;;–;1", "short;4;3;–;–;–;–;–")
    frame = pd.DataFrame({CELL: ["short", "none", "A"]})
    expected = np.array([[3, np.nan, np.nan, np.nan, np.nan, np.nan], [np.nan] * 6, [0, np.nan, 2, np.nan, np.nan, 1]])
    np.testing.assert_array_equal(ab90_inputs.load_sizes(frame, tmp_path), expected, strict=True)


def test_published_marks_positive_entries_of_all_four_tables(tmp_path):
    write_archive(tmp_path, "A;5;3;–;–;–;–;–", "B;4;0;4;–;;–;–")
    write_table(tmp_path, LIVING, "A;5;3;3;–;–;–;–;–")
    write_table(tmp_path, FAMILY, "A;5;3;–;3;–;–", "C;3;–;–;–;3;–")
    write_table(tmp_path, SENIOR, "B;4;–;0;4")
    frame = pd.DataFrame({CELL: ["C", "A", "B", "missing"]})
    expected = np.zeros((4, 21), dtype=bool)
    expected[1, [0, 6, 7, 13, 15]] = True   # A: one person, singles and married couples, singles and couples with children
    expected[2, [1, 20]] = True             # B: two persons, households without seniors. Its explicit zeros give nothing.
    expected[0, 16] = True                  # C: single parents, listed in the family table only
    np.testing.assert_array_equal(ab90_inputs.load_published(frame, tmp_path), expected, strict=True)


def test_published_rejects_duplicates_and_invalid_entries_in_any_table(tmp_path):
    write_archive(tmp_path)
    write_table(tmp_path, LIVING)
    write_table(tmp_path, SENIOR)
    frame = pd.DataFrame({CELL: ["A"]})
    write_table(tmp_path, FAMILY, "A;3;3;–;–;–;–", "A;3;–;3;–;–;–")
    with pytest.raises(ValueError, match=CELL):
        ab90_inputs.load_published(frame, tmp_path)
    write_table(tmp_path, FAMILY, "A;3;unknown;–;–;–;–")
    with pytest.raises(ValueError):
        ab90_inputs.load_published(frame, tmp_path)


AGE_HEADER = ("GITTER_ID_100M;x_mp_100m;y_mp_100m;Insgesamt_Bevoelkerung;Unter3;a3bis5;a6bis9;a10bis15;a16bis18;"
              "a19bis24;a25bis39;a40bis59;a60bis66;a67bis74;a75undaelter")


def write_ages(destatis, *rows):
    with ZipFile(destatis / ab90_inputs._AGE_ARCHIVE, "w") as archive:
        lines = [AGE_HEADER, *(row.replace(";", ";0;0;", 1) for row in rows)]
        archive.writestr(ab90_inputs._AGE_CSV, "\r\n".join(lines).encode("utf-8-sig"))


def test_fine_ages_follow_the_cells_and_must_name_the_same_residents(tmp_path):
    write_ages(tmp_path, "A;8;–;3;–;–;–;–;–;4;–;–;–", "B;5;–;–;–;–;–;–;5;–;–;–;–")
    frame = cells(("B", 5, 3), ("no residents", np.nan, np.nan), ("A", 8, 3))
    expected = np.full((3, 11), np.nan)
    expected[0, 6], expected[2, [1, 7]] = 5, (3, 4)
    np.testing.assert_array_equal(ab90_inputs.load_fine_ages(frame, tmp_path), expected, strict=True)
    with pytest.raises(ValueError, match="Residents differ in 1 cells .* first in A"):
        ab90_inputs.load_fine_ages(cells(("B", 5, 3), ("A", 7, 3)), tmp_path)
