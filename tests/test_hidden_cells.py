"""Inhabited cells without published households: expected contents (docs/METHOD.md,
"Inhabited cells without published households").
"""
from __future__ import annotations

import logging

import numpy as np
import pandas as pd
import pytest

from cleancensus import hidden_cells as hc
from cleancensus.harmonization import build_topic_specs_for_level
from cleancensus.topics import RAW_TOPICS, build_new_topic_specs

LEVELS = ("1km", "100m")
CLASS_EDGES = [(3, 3), (4, 4), (5, 5), (6, 6), (7, 8), (9, 10), (11, 12), (13, 15), (16, 20)]
FAMILY_TYPE = ["EinpersHH_SingleHH", "Paare_ohneKind", "Paare_mitKind", "Alleinerziehende", "MehrpersHHohneKernfam"]


def all_specs(level):
    names = [name for topics in RAW_TOPICS.values() for name, _, _, _ in topics]
    return [*build_topic_specs_for_level(level), *build_new_topic_specs(level, names=names)]


def residents(level):
    return f"Einwohner_Bevoelkerungszahl_{level}-Gitter"


def households(level):
    return f"Insgesamt_Haushalte_Groesse_des_privaten_Haushalts_{level}-Gitter"


def is_person_table(name):
    return name in ("Familienstand", "Geburtsland") or name.startswith("Pers_")


def frame(level, rows, specs=None):
    """One row per (residents, households) pair; every other column of the specs is 0 (published empty)."""
    specs = all_specs(level) if specs is None else specs
    data = {col: 0.0 for spec in specs for col in (spec.child_row_total_col, *spec.child_cat_cols)}
    data.update({residents(level): [float(r) for r, _ in rows], households(level): [h for _, h in rows]})
    return pd.DataFrame(data, index=range(len(rows)))


def by_name(specs):
    return {spec.name: spec for spec in specs}


def cats(spec, filled, row=0):
    return filled[spec.child_cat_cols].iloc[row].to_numpy(float)


# ---------------------------------------------------------------- tables

def test_the_resident_classes_and_the_limit():
    assert hc.MAX_RESIDENTS == 20 and hc.OWN_WEIGHT == 0.999
    assert all(len(table) == 9 for table in hc.TOTALS.values())
    assert set(hc.TOTALS) == {"households", "families", "dwellings_a", "dwellings_b", "buildings"}
    assert len(hc.SIZES) == 9 and all(len(row) == 6 for row in hc.SIZES)


def test_sizes_add_up_to_the_households_of_their_class():
    sums = np.array(hc.SIZES).sum(axis=1)
    np.testing.assert_allclose(sums, hc.TOTALS["households"], atol=0.0025)


def test_the_published_constants_are_kept_digit_by_digit():
    assert hc.TOTALS["households"] == (1.160, 1.301, 1.452, 1.624, 1.914, 2.304, 2.677, 2.657, 1.594)
    assert hc.TOTALS["families"] == (0.892, 0.971, 1.051, 1.126, 1.243, 1.383, 1.497, 1.129, 0.221)
    assert hc.TOTALS["dwellings_a"] == (1.108, 1.208, 1.350, 1.495, 1.735, 2.078, 2.353, 2.259, 1.504)
    assert hc.TOTALS["dwellings_b"] == (1.211, 1.312, 1.456, 1.640, 1.876, 2.204, 2.557, 2.462, 1.836)
    assert hc.TOTALS["buildings"] == (1.160, 1.211, 1.277, 1.441, 1.606, 1.894, 2.194, 1.997, 1.424)
    assert hc.SIZES[0] == (0.165, 0.567, 0.289, 0.096, 0.034, 0.009)
    assert hc.SIZES[8] == (0.049, 0.065, 0.093, 0.197, 0.280, 0.909)
    assert hc.PROFILES["Lebensform"] == (61.2, 0.1, 7.8, 6.3, 2.2, 2.7)


@pytest.mark.parametrize("level", LEVELS)
def test_every_profile_adds_up_and_fits_its_table(level):
    classes = {spec.name: len(spec.child_cat_cols) for spec in all_specs(level)}
    for name, profile in hc.PROFILES.items():
        if name == "Lebensform":
            assert len(profile) == classes[name] - 1 == 6
            assert sum(profile) == pytest.approx(80.3, abs=0.3)
        else:
            assert len(profile) == classes[name], name
            assert sum(profile) == pytest.approx(100.0, abs=0.3), name


@pytest.mark.parametrize("level", LEVELS)
def test_every_topic_of_the_catalog_has_a_profile_or_is_special(level):
    for spec in all_specs(level):
        special = spec.name in ("Haushaltsgroesse", "HH_Familientyp") or is_person_table(spec.name)
        assert (spec.name in hc.PROFILES) != special, spec.name
    assert {spec.name for spec in hc.fillable(all_specs(level))} == (
        {spec.name for spec in all_specs(level) if not is_person_table(spec.name)})


# ---------------------------------------------------------------- filling

@pytest.mark.parametrize("level", LEVELS)
def test_three_residents_get_the_expected_totals(level):
    specs = all_specs(level)
    df = frame(level, [(3, 0.0)])
    filled, _ = hc.fill_hidden_cells(df, level, specs, hc.hidden_rows(df, level))
    spec = by_name(specs)
    value = lambda name: filled[spec[name].child_row_total_col].iloc[0]
    assert value("Haushaltsgroesse") == pytest.approx(1.160)
    assert value("Raeume") == pytest.approx(1.108) and value("Wohnflaeche") == pytest.approx(1.108)
    assert value("Whg_Gebaeudetyp") == pytest.approx(1.211) and value("Energietraeger") == pytest.approx(1.211)
    assert value("Geb_Gebaeudetyp") == pytest.approx(1.160) and value("Heizungsart") == pytest.approx(1.160)
    assert value("Fam_Groesse") == pytest.approx(0.892) and value("Fam_TypNachKindern") == pytest.approx(0.892)


@pytest.mark.parametrize("level", LEVELS)
def test_the_class_limits(level):
    rows = [(r, 0.0) for r in (1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 15, 16, 20)]
    specs = all_specs(level)
    df = frame(level, rows)
    filled, _ = hc.fill_hidden_cells(df, level, specs, hc.hidden_rows(df, level))
    column = by_name(specs)["Haushaltsgroesse"].child_row_total_col
    expected = [hc.TOTALS["households"][[lo <= r <= hi for lo, hi in CLASS_EDGES].index(True) if r >= 3 else 0]
                for r, _ in rows]
    np.testing.assert_allclose(filled[column].to_numpy(), expected, atol=1e-12)
    assert expected[0] == expected[1] == expected[2] == 1.160


@pytest.mark.parametrize("level", LEVELS)
def test_more_than_twenty_residents_and_published_households_stay(level):
    specs = all_specs(level)
    df = frame(level, [(21, 0.0), (4, 2.0), (3, 0.0), (0, 0.0), (500, 0.0)])
    hidden = hc.hidden_rows(df, level)
    assert hidden.tolist() == [True, False, True, False, True]
    filled, _ = hc.fill_hidden_cells(df, level, specs, hidden)
    columns = [c for spec in hc.fillable(specs) for c in (spec.child_row_total_col, *spec.child_cat_cols)]
    total = by_name(specs)["Haushaltsgroesse"].child_row_total_col        # the published households of row 1
    assert (filled.loc[[0, 3, 4], columns] == 0.0).all().all()
    assert (filled.loc[1, [c for c in columns if c != total]] == 0.0).all()
    assert filled[total].tolist() == [0.0, 2.0, pytest.approx(1.160), 0.0, 0.0]


@pytest.mark.parametrize("level", LEVELS)
def test_a_published_total_stays_with_its_classes_while_the_rest_of_the_row_is_filled(level):
    specs = all_specs(level)
    spec = by_name(specs)
    df = frame(level, [(3, 0.0), (3, 0.0)])
    df.loc[0, spec["Raeume"].child_row_total_col] = 2.0
    df.loc[0, spec["Raeume"].child_cat_cols] = [0, 2.0, 0, 0, 0, 0, 0]
    df.loc[0, spec["Geb_Gebaeudetyp"].child_row_total_col] = 1.5          # given by the building type rule
    df.loc[0, spec["Geb_Gebaeudetyp"].child_cat_cols[0]] = 1.5
    filled, out = hc.fill_hidden_cells(df, level, specs, hc.hidden_rows(df, level))
    assert filled[spec["Raeume"].child_row_total_col].tolist() == [2.0, pytest.approx(1.108)]
    assert cats(spec["Raeume"], filled, 0).tolist() == [0, 2.0, 0, 0, 0, 0, 0]
    assert filled[spec["Geb_Gebaeudetyp"].child_row_total_col].iloc[0] == 1.5
    assert filled[spec["Geb_Gebaeudetyp"].child_cat_cols[0]].iloc[0] == 1.5
    assert filled[spec["Haushaltsgroesse"].child_row_total_col].iloc[0] == pytest.approx(1.160)
    assert filled[spec["Wohnflaeche"].child_row_total_col].iloc[0] == pytest.approx(1.108)
    weights = {s.name: filled[s.own_weight_col].tolist() for s in out if s.own_weight_col}
    assert weights["Raeume"] == [0.0, 0.999] and weights["Geb_Gebaeudetyp"] == [0.0, 0.999]
    assert weights["Wohnflaeche"] == [0.999, 0.999]


@pytest.mark.parametrize("level", LEVELS)
def test_classes_add_up_to_the_total_and_single_person_households_agree(level):
    specs = all_specs(level)
    spec = by_name(specs)
    df = frame(level, [(r, 0.0) for r in (3, 4, 5, 6, 8, 10, 12, 14, 20)])
    filled, _ = hc.fill_hidden_cells(df, level, specs, hc.hidden_rows(df, level))
    for s in hc.fillable(specs):
        np.testing.assert_allclose(filled[list(s.child_cat_cols)].sum(axis=1), filled[s.child_row_total_col],
                                   rtol=0, atol=1e-12, err_msg=s.name)
        assert (filled[list(s.child_cat_cols)].to_numpy() >= 0).all()
    tables = ("Haushaltsgroesse", "Lebensform", "HH_Familientyp")
    singles = [filled[spec[n].child_cat_cols[0]].to_numpy() for n in tables]
    np.testing.assert_allclose(singles[0], singles[1], atol=1e-12)
    np.testing.assert_allclose(singles[0], singles[2], atol=1e-12)
    expected = np.array(hc.SIZES)[:, 0] / np.array(hc.SIZES).sum(axis=1) * np.array(hc.TOTALS["households"])
    np.testing.assert_allclose(singles[0], expected[[0, 1, 2, 3, 4, 5, 6, 7, 8]], atol=1e-12)


@pytest.mark.parametrize("level", LEVELS)
def test_life_form_and_family_type_split_the_rest(level):
    specs = all_specs(level)
    spec = by_name(specs)
    df = frame(level, [(3, 0.0), (6, 0.0)])
    filled, _ = hc.fill_hidden_cells(df, level, specs, hc.hidden_rows(df, level))
    for row, childless in ((0, 0.66), (1, 0.30)):
        total = filled[spec["Haushaltsgroesse"].child_row_total_col].iloc[row]
        life = cats(spec["Lebensform"], filled, row)
        rest = total - life[0]
        np.testing.assert_allclose(life[1:], rest * np.array([61.2, 0.1, 7.8, 6.3, 2.2, 2.7]) / 80.3, atol=1e-12)
        family = cats(spec["HH_Familientyp"], filled, row)
        pairs = rest * 69.1 / 80.3
        np.testing.assert_allclose(family[1:], [pairs * childless, pairs * (1 - childless),
                                                rest * 8.5 / 80.3, rest * 2.7 / 80.3], atol=1e-12)
    senior = cats(spec["HH_Seniorenstatus"], filled, 0)
    np.testing.assert_allclose(senior / senior.sum(), np.array([19.8, 21.3, 58.9]) / 100, atol=1e-12)


@pytest.mark.parametrize("level", LEVELS)
def test_weight_columns_person_tables_missing_values_index_and_input(level):
    specs = all_specs(level)
    spec = by_name(specs)
    df = frame(level, [(3, 0.0), (3, 5.0), (30, 0.0)])
    df.index = [10, 20, 30]
    df.loc[10, spec["Fam_Groesse"].child_row_total_col] = np.nan
    df.loc[10, spec["Pers_Religion"].child_cat_cols[0]] = 7.0
    before = df.copy()
    filled, out = hc.fill_hidden_cells(df, level, specs, hc.hidden_rows(df, level))
    pd.testing.assert_frame_equal(df, before)
    assert filled.index.tolist() == [10, 20, 30]
    assert filled.dtypes.eq(np.float64).all()
    assert [s.name for s in out] == [s.name for s in specs]
    assert filled[spec["Fam_Groesse"].child_row_total_col].iloc[0] == pytest.approx(0.892)
    for old, new in zip(specs, out):
        if is_person_table(old.name):
            assert new == old and new.own_weight_col is None
        else:
            assert new.own_weight_col == f"_own_weight_{old.name}"
            assert filled[new.own_weight_col].tolist() == [0.999, 0.0, 0.0]
            assert new.child_cat_cols == old.child_cat_cols and new.child_row_total_col == old.child_row_total_col
    person_columns = {c for s in specs if is_person_table(s.name) for c in (s.child_row_total_col, *s.child_cat_cols)}
    assert not person_columns & set(filled.columns)
    assert set(filled.columns) >= {s.own_weight_col for s in out if s.own_weight_col}


def test_fill_log_counts_rows_and_published_totals(caplog):
    level = "1km"
    specs = all_specs(level)
    spec = by_name(specs)
    df = frame(level, [(3, 0.0), (3, 0.0), (4, 3.0)])
    df.loc[0, spec["Raeume"].child_row_total_col] = 2.0
    with caplog.at_level(logging.INFO, logger="cleancensus"):
        hc.fill_hidden_cells(df, level, specs, hc.hidden_rows(df, level))
    text = "\n".join(caplog.messages)
    assert "1km" in text and "2 rows" in text
    assert "Raeume" in text and "keep" in text


def test_a_missing_column_stops_the_run_with_file_column_and_switch(tmp_path):
    level = "100m"
    path = tmp_path / "x.parquet"
    columns = [residents(level), households(level)]
    hc.check_columns(columns, level, path)
    for missing in columns:
        with pytest.raises(ValueError) as error:
            hc.check_columns([c for c in columns if c != missing], level, path)
        message = str(error.value)
        assert str(path) in message and missing in message and "fill_hidden_cells" in message
    specs = all_specs(level)
    df = frame(level, [(3, 0.0)]).drop(columns=[by_name(specs)["Raeume"].child_cat_cols[2]])
    with pytest.raises(ValueError, match="fill_hidden_cells"):
        hc.fill_hidden_cells(df, level, specs, np.array([True]))


@pytest.mark.parametrize("level", LEVELS)
def test_hidden_rows_use_published_numbers(level):
    df = pd.DataFrame({residents(level): [5, 0, np.nan, 3, 3, 40],
                       households(level): [0, 0, 0, np.nan, 1, -1]})
    assert hc.hidden_rows(df, level).tolist() == [True, False, False, True, False, True]


# ---------------------------------------------------------------- is_filled

def write(tmp_path, level, residents_, published, adjusted, name="t.parquet", adj=True):
    df = pd.DataFrame({residents(level): residents_, households(level): published})
    if adj:
        df[households(level) + "_adj"] = adjusted
    path = tmp_path / name
    df.to_parquet(path)
    return path


def test_is_filled_follows_the_adjusted_households_of_the_small_cells(tmp_path):
    level = "100m"
    # rows 0-3 qualify (<= 20 residents, no published households); rows 4-5 do not
    filled = write(tmp_path, level, [3, 5, 9, 20, 4, 50], [0, np.nan, 0, 0, 2, 0], [1.2, 1.4, 2.3, 1.6, 2.0, 0.0],
                   "a.parquet")
    empty = write(tmp_path, level, [3, 5, 9, 20, 4, 50], [0, np.nan, 0, 0, 2, 0], [0.0, 0.0, 0.0, 1.6, 2.0, 0.0],
                  "b.parquet")
    no_rows = write(tmp_path, level, [30, 4], [0, 2], [0.0, 2.0], "c.parquet")
    no_column = write(tmp_path, level, [3], [0], [0.0], "d.parquet", adj=False)
    assert hc.is_filled(filled, level) is True
    assert hc.is_filled(empty, level) is False
    assert hc.is_filled(no_rows, level) is None
    assert hc.is_filled(no_column, level) is None
