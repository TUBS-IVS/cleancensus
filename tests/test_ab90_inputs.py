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
