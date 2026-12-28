"""One-person households, couples, single parents and other households are the same in every household table.

Small generated tables. Square A holds the usual cells, B only one-person households, C none of the
classes its cells have, D almost no household. Square X of the last cell has no row of its own.
"""
from __future__ import annotations

from dataclasses import replace

import numpy as np
import pandas as pd
import pytest

from cleancensus import hierarchy
from cleancensus.consistency import audit
from cleancensus.harmonization import build_topic_specs_for_level, impute_orphan_rows_100m
from cleancensus.shared_groups import (
    check_family_columns,
    check_living_columns,
    complete,
    downscale_topics,
    family_columns,
    impute_orphans,
    is_shared,
    living_columns,
)
from cleancensus.stages import DOWNSCALE_KW
from cleancensus.topics import build_new_topic_specs
from tests._bitwise import assert_bitwise_equal

GERMANY_LIVING = np.array([69.27, 0.11, 12.71, 10.53, 2.51, 4.87]) / 100
GERMANY_COUPLES = np.array([54.2, 45.8]) / 100
IDS = dict(parent_id_col="GITTER_ID_1km", child_parent_id_col="GITTER_ID_1km")
KW = dict(DOWNSCALE_KW, max_workers=1)


def _spec(topic, level="100m"):
    catalog = build_topic_specs_for_level(level) + build_new_topic_specs(level, tiers=(1, 2, 3))
    spec = next(s for s in catalog if s.name == topic)
    return replace(spec, child_row_total_col=spec.child_row_total_col + "_adj")


SIZE, LIVING, FAMILY = (_spec(t) for t in ("Haushaltsgroesse", "Lebensform", "HH_Familientyp"))
ROOMS, BIRTH = _spec("Raeume"), _spec("Geburtsland")

# square, households, size, living arrangement, family type
CELLS = [
    ("A", 10, (4, 3, 2, 1, 0, 0), (4, 3, 0, 1, 1, 0, 1), (4, 2, 2, 1, 1)),
    ("A", 40, (12, 13, 7, 6, 2, 0), (12, 16, 0, 5, 4, 0, 3), (12, 12, 9, 4, 3)),
    ("A", 6, (0, 0, 0, 0, 0, 0), (0, 0, 0, 0, 0, 0, 0), (0, 0, 0, 0, 0)),
    ("A", 0, (0, 0, 0, 0, 0, 0), (0, 0, 0, 0, 0, 0, 0), (0, 0, 0, 0, 0)),
    ("B", 7, (7, 0, 0, 0, 0, 0), (7, 0, 0, 0, 0, 0, 0), (7, 0, 0, 0, 0)),
    ("B", 3, (3, 0, 0, 0, 0, 0), (3, 0, 0, 0, 0, 0, 0), (3, 0, 0, 0, 0)),
    ("C", 9, (3, 3, 3, 0, 0, 0), (3, 0, 0, 0, 0, 0, 0), (3, 0, 0, 0, 0)),
    ("C", 5, (0, 5, 0, 0, 0, 0), (0, 0, 0, 0, 0, 0, 0), (0, 0, 0, 0, 0)),
    ("D", 4e-10, (0, 0, 0, 0, 0, 0), (0, 0, 0, 0, 0, 0, 0), (0, 0, 0, 0, 0)),
    ("D", 1e-10, (0, 0, 0, 0, 0, 0), (0, 0, 0, 0, 0, 0, 0), (0, 0, 0, 0, 0)),
    ("X", 0, (3, 2, 0, 0, 0, 0), (3, 2, 0, 0, 0, 0, 0), (3, 2, 0, 0, 0)),
]
# Only the shares of living arrangement and family type count, so their sums differ from the households.
SQUARES = [
    ("A", (20, 16, 9, 7, 3, 1), (18, 20, 1, 4, 4, 1, 3), (18, 14, 11, 5, 3)),
    ("B", (10, 0, 0, 0, 0, 0), (10, 0, 0, 0, 0, 0, 0), (10, 0, 0, 0, 0)),
    ("C", (4, 7, 3, 0, 0, 0), (14, 0, 0, 0, 0, 0, 0), (14, 0, 0, 0, 0)),
    ("D", (0, 0, 0, 0, 0, 0), (1, 1, 1, 1, 1, 1, 1), (1, 3, 1, 1, 1)),
]


def _parents():
    rows = pd.DataFrame({"GITTER_ID_1km": [s[0] for s in SQUARES]})
    for position, spec in enumerate((SIZE, LIVING, FAMILY), 1):
        rows[spec.parent_cat_cols] = np.array([s[position] for s in SQUARES], dtype=float)
    for spec in (ROOMS, BIRTH):
        rows[spec.parent_cat_cols] = 0.0
        rows.loc[0, spec.parent_cat_cols] = [20, 30, 10, 10, 5, 5] + [0] * (len(spec.parent_cat_cols) - 6)
    return rows


def _cells():
    rows = pd.DataFrame({"GITTER_ID_100m": [f"c{i}" for i in range(len(CELLS))],
                         "GITTER_ID_1km": [c[0] for c in CELLS]})
    for position, spec in enumerate((SIZE, LIVING, FAMILY), 2):
        rows[spec.child_row_total_col] = [float(c[1]) for c in CELLS]
        rows[spec.child_cat_cols] = np.array([c[position] for c in CELLS], dtype=float)
    for spec, total in ((ROOMS, 80), (BIRTH, 50)):
        rows[spec.child_cat_cols] = 1.0
        rows[spec.child_row_total_col] = 0.0
        rows.loc[:3, spec.child_row_total_col] = np.array([0.5, 0.25, 0.25, 0]) * total
    return rows


def _fit(parents, cells, specs, **kw):
    return downscale_topics(parents, cells, specs=specs, **IDS, **{**KW, **kw})


def _with_living(parents, cells, dtype=float):
    """The cells as the stage of the family type reads them: with fitted sizes and living arrangements."""
    out = cells.copy()
    for topic, result in _fit(parents, cells, [SIZE, LIVING]).items():
        out[result.columns] = result.astype(dtype)
    return out


# --- columns -----------------------------------------------------------------------------

def test_columns_and_their_checks():
    assert family_columns("100m") == FAMILY.child_cat_cols
    assert family_columns("10km") == _spec("HH_Familientyp", "1km").parent_cat_cols
    assert living_columns("100m") == [*LIVING.child_cat_cols, LIVING.child_row_total_col]
    read = {level: [*complete(_raw(level, (NO_SIZE, NO_LIVING, NO_FAMILY)), level).columns, *family_columns(level)]
            for level in ("10km", "1km", "100m")}
    assert all(len(columns) == 18 for columns in read.values())
    for check, columns, level in (*((check_family_columns, columns, level) for level, columns in read.items()),
                                  (check_living_columns, living_columns("1km"), "1km")):
        check([*columns, "other"], level, "cells.parquet")
        for gone in columns:
            with pytest.raises(ValueError) as error:
                check([c for c in columns if c != gone], level, "cells.parquet")
            assert all(text in str(error.value) for text in
                       ("cells.parquet", repr(gone), "[harmonize] shared_household_groups = false"))


# --- complete ----------------------------------------------------------------------------

def _raw(level, *rows):
    """A table with the own values of size, living arrangement and family type."""
    columns = []
    for topic in ("Haushaltsgroesse", "Lebensform", "HH_Familientyp"):
        spec = _spec(topic, "1km")
        columns += [c.replace("_10km-", f"_{level}-") for c in spec.parent_cat_cols]
    return pd.DataFrame([[*size, *living, *family] for size, living, family in rows], columns=columns, dtype=float)


NO_SIZE, NO_LIVING, NO_FAMILY = (0,) * 6, (0,) * 7, (0,) * 5


@pytest.mark.parametrize("level", ["10km", "1km", "100m"])
def test_complete_takes_published_numbers_from_any_table(level):
    df = _raw(level,
              ((5, 1, 0, 0, 0, 0), NO_LIVING, NO_FAMILY),
              (NO_SIZE, (4, 0, 0, 0, 0, 0, 3), NO_FAMILY),
              (NO_SIZE, NO_LIVING, (6, 0, 0, 0, 7)),
              (NO_SIZE, NO_LIVING, NO_FAMILY))
    before = df.copy()
    result = complete(df, level)
    assert_bitwise_equal(df, before)
    living = df.columns[6:13].tolist()
    assert list(result.columns) == [*df.columns[:6], *living] and result.index.equals(df.index)
    np.testing.assert_array_equal(result.iloc[:, :6], [[5, 1, 0, 0, 0, 0], [4] + [0] * 5, [6] + [0] * 5, [0] * 6])
    np.testing.assert_array_equal(result[living[0]], [5, 4, 6, 0])
    np.testing.assert_array_equal(result[living[6]], [0, 3, 7, 0])
    assert (result[living[1:6]] == 0).all(axis=None)


def test_complete_couples_and_single_parents():
    df = _raw("100m",
              (NO_SIZE, (0, 6, 0, 4, 3, 1, 0), (0, 9, 5, 6, 0)),     # both: mean, own classes scaled
              (NO_SIZE, (0, 6, 0, 4, 3, 1, 0), NO_FAMILY),           # living arrangement only: unchanged
              (NO_SIZE, NO_LIVING, (0, 10, 0, 5, 0)))                # family type only: shares for Germany
    df.index = [7, 7, 3]                                             # labels do not matter
    result = complete(df, "100m").iloc[:, 6:].to_numpy()
    np.testing.assert_allclose(result[0], [0, 7.2, 0, 4.8, 3.75, 1.25, 0])
    np.testing.assert_array_equal(result[1], [0, 6, 0, 4, 3, 1, 0])
    np.testing.assert_allclose(result[2], [0, 8.44, 0.01, 1.55, 4.04, 0.96, 0])


def test_complete_counts_missing_values_as_zero():
    df = _raw("1km", ((np.nan,) * 6, (np.nan, 3, np.nan, np.nan, np.nan, 3, np.nan), (4, np.nan, 5, np.nan, 3)))
    np.testing.assert_allclose(complete(df, "1km").iloc[0], [4, 0, 0, 0, 0, 0, 4, 4, 0, 0, 0, 3, 3])


@pytest.mark.parametrize("level", ["10km", "1km", "100m"])
def test_complete_gives_the_sizes_the_mean_share_of_one_person_households(level):
    df = _raw(level,
              ((8, 6, 2, 0, 0, 0), (8, 12, 0, 0, 0, 3, 1), NO_FAMILY),        # 8 of 16 and 8 of 24: 5/12
              ((0, 6, 2, 0, 0, 0), (8, 0, 0, 0, 0, 0, 0), (0, 0, 16, 0, 0)),  # the same from the other tables
              ((8, 0, 0, 0, 0, 0), (8, 12, 0, 0, 0, 3, 1), NO_FAMILY),        # no larger household
              ((8, 6, 2, 0, 0, 0), (8, 0, 0, 0, 0, 0, 0), NO_FAMILY),         # nothing else in the living arrangement
              ((0, 6, 2, 0, 0, 0), (0, 12, 0, 0, 0, 3, 1), NO_FAMILY))        # no one-person household
    result = complete(df, level)
    np.testing.assert_allclose(result.iloc[:2, :6], [[20 / 3, 7, 7 / 3, 0, 0, 0]] * 2)
    np.testing.assert_array_equal(result.iloc[2:, :6], df.iloc[2:, :6])
    np.testing.assert_array_equal(result.iloc[[0, 2, 3, 4], 6:], df.iloc[[0, 2, 3, 4], 6:13])


# --- living arrangement ------------------------------------------------------------------

def test_living_arrangement_inside_the_household_sizes():
    parents, cells = _parents(), _cells()
    before = cells.copy(), parents.copy()
    specs = [ROOMS, LIVING, BIRTH, SIZE]
    result = _fit(parents, cells, specs)
    assert_bitwise_equal((cells, parents), before)
    assert list(result) == [s.name for s in specs]
    former = hierarchy.downscale_topics(parents, cells, specs=[ROOMS, BIRTH, SIZE], **IDS, **KW)
    for topic, frame in former.items():
        assert_bitwise_equal(result[topic], frame, topic)
    living = result["Lebensform"]
    assert list(living.columns) == LIVING.child_cat_cols and living.index.equals(cells.index)
    np.testing.assert_array_equal(living.iloc[:, 0], result["Haushaltsgroesse"].iloc[:, 0])
    np.testing.assert_allclose(living.sum(axis=1), cells[LIVING.child_row_total_col], rtol=0, atol=1e-9)
    assert (living >= 0).all(axis=None)


def test_balancing_rooms_preserves_household_groups_and_both_person_hierarchies():
    # Force residuals in one mixed batch. Reallocating the senior counts on
    # their own would put mixed households in a cell with only singles.
    parents = pd.DataFrame({"GITTER_ID_1km": ["A"]})
    cells = pd.DataFrame({"GITTER_ID_1km": ["A", "A"]})
    senior = _spec("HH_Seniorenstatus")
    citizenship = _spec("Pers_StaatsangGruppen")
    linked = [SIZE, LIVING, FAMILY, senior, BIRTH, citizenship]
    for spec in [ROOMS, *linked]:
        parents[spec.parent_cat_cols] = 0.
        cells[spec.child_cat_cols] = 0.
        cells[spec.child_row_total_col] = 300.
        parents.loc[0, spec.parent_cat_cols[:2]] = [297., 303.]
        cells.loc[0, spec.child_cat_cols[0]] = 300.
        cells.loc[1, spec.child_cat_cols[1]] = 300.
    for spec in (BIRTH, citizenship):
        parents.loc[0, spec.parent_cat_cols[2:4]] = [152., 151.]
        cells.loc[1, spec.child_cat_cols[2:4]] = [150., 150.]

    before = _fit(parents, cells, [replace(s, balance_residuals=False) for s in linked],
                  rake_max_iter=1)
    after = _fit(parents, cells, [ROOMS, *linked], rake_max_iter=1)
    np.testing.assert_allclose(after[ROOMS.name].sum().iloc[:2], [297., 303.], rtol=0, atol=1e-8)
    for spec in linked:
        assert_bitwise_equal(after[spec.name], before[spec.name], spec.name)
    assert after[senior.name].iloc[0, 1] < 1e-6
    for spec in (LIVING, FAMILY):
        np.testing.assert_array_equal(after[spec.name].iloc[:, 0], after[SIZE.name].iloc[:, 0])
    for spec in (BIRTH, citizenship):
        counts = after[spec.name].to_numpy()
        np.testing.assert_allclose(counts[:, :2].sum(axis=1), 300., atol=1e-8)
        np.testing.assert_allclose(counts[:, 2:].sum(axis=1), counts[:, 1], atol=1e-8)


def test_square_gives_the_shares_and_the_cells_the_sum():
    parents, cells = _parents(), _cells()
    result = _fit(parents, cells, [SIZE, LIVING])
    a = result["Lebensform"].iloc[:4, 1:].sum()
    classes = parents.loc[0, LIVING.parent_cat_cols[1:]].to_numpy(float)
    remaining = result["Haushaltsgroesse"].iloc[:4, 1:].sum().sum()
    assert abs(remaining - classes.sum()) > 1     # so the margins had to be scaled
    np.testing.assert_allclose(a, classes * (remaining / classes.sum()), rtol=0, atol=1e-6)


def test_square_without_the_classes_gets_the_shares_for_germany(caplog):
    parents, cells = _parents(), _cells()
    with caplog.at_level("INFO", logger="cleancensus"):
        result = _fit(parents, cells, [SIZE, LIVING])["Lebensform"]
    np.testing.assert_allclose(result.iloc[6:8, 1:].sum(), 10 * GERMANY_LIVING, rtol=0, atol=1e-6)
    (line,) = [r.getMessage() for r in caplog.records if "Germany" in r.getMessage()]
    assert "Lebensform" in line and "1 of 5 squares" in line and "10.0 households" in line


def test_degenerate_squares():
    parents, cells = _parents(), _cells()
    cells.loc[10, LIVING.child_row_total_col] = 5.0     # households in a square without a row
    result = _fit(parents, cells, [SIZE, LIVING])["Lebensform"].to_numpy()
    np.testing.assert_allclose(result[3], 0, atol=0)                        # empty cell
    np.testing.assert_allclose(result[4:6], [[7] + [0] * 6, [3] + [0] * 6], atol=1e-9)
    np.testing.assert_allclose(result[8, 1:], [4e-10 / 6] * 6, rtol=1e-9)   # row sum times shares
    np.testing.assert_allclose(result[10], [0, *5 * GERMANY_LIVING], atol=1e-9)
    assert np.isfinite(result).all()


def _more_singles_than_households():
    """The tables disagree: 7 one-person households by size in cell 4, 5 households in the two others."""
    parents, cells = _parents(), _cells()
    cells.loc[4, [LIVING.child_row_total_col, FAMILY.child_row_total_col]] = 5.0
    return parents, cells


@pytest.mark.parametrize("dtype", ["float64", "float32"])
def test_more_singles_than_households_are_limited_in_both_tables(caplog, dtype):
    parents, cells = _more_singles_than_households()
    usual = _with_living(_parents(), _cells(), dtype)
    with caplog.at_level("WARNING", logger="cleancensus"):
        cells = _with_living(parents, cells, dtype)
    np.testing.assert_allclose(cells.loc[4, LIVING.child_cat_cols].astype(float), [5, 0, 0, 0, 0, 0, 0], atol=1e-9)
    (line,) = [r.getMessage() for r in caplog.records if "one-person" in r.getMessage()]
    assert "1 of 11 rows" in line and "2.0 too many" in line and "limited to the households of the row" in line
    others = cells.index != 4
    assert_bitwise_equal(cells.loc[others, LIVING.child_cat_cols], usual.loc[others, LIVING.child_cat_cols])
    family = _fit(parents, cells, [FAMILY])["HH_Familientyp"]
    np.testing.assert_allclose(family.iloc[4], [5, 0, 0, 0, 0], atol=1e-9)


def test_singles_within_the_tolerance_keep_their_value():
    parents, cells = _parents(), _cells()
    cells.loc[4, LIVING.child_row_total_col] -= 0.0009
    result = _fit(parents, cells, [SIZE, LIVING])
    assert result["Lebensform"].iloc[4, 0] == result["Haushaltsgroesse"].iloc[4, 0]
    assert result["Lebensform"].iloc[4, 0] > cells.loc[4, LIVING.child_row_total_col]


def test_living_arrangement_needs_the_household_sizes():
    with pytest.raises(ValueError, match="Lebensform.*Haushaltsgroesse"):
        _fit(_parents(), _cells(), [LIVING, ROOMS])


@pytest.mark.parametrize("topic", ["Lebensform", "HH_Familientyp"])
def test_own_weight_acts_in_the_second_step(topic):
    parents, cells = _parents(), _cells()
    specs = [SIZE, LIVING] if topic == "Lebensform" else [FAMILY]
    column = specs[-1].child_cat_cols[1]
    cells.loc[0, specs[-1].child_cat_cols] = 0.0
    cells.loc[0, column] = 6.0                          # everything in one class
    if topic == "HH_Familientyp":
        cells = _with_living(parents, cells)
    cells["weight"] = [0.999] + [np.nan] * (len(cells) - 1)
    usual = _fit(parents, cells, specs)[topic]
    weighted = _fit(parents, cells, [*specs[:-1], replace(specs[-1], own_weight_col="weight")])[topic]
    open_classes = weighted.iloc[0, 1:3 if topic == "HH_Familientyp" else 7]
    assert weighted.loc[0, column] > usual.loc[0, column] + 0.3
    assert weighted.loc[0, column] > 0.95 * open_classes.sum()


# --- family type -------------------------------------------------------------------------

@pytest.mark.parametrize("dtype", ["float64", "float32"])
def test_family_type_inside_the_living_arrangement(dtype):
    parents = _parents()
    cells = _with_living(parents, _cells(), dtype)
    before = cells.copy()
    result = _fit(parents, cells, [ROOMS, FAMILY])
    assert_bitwise_equal(cells, before)
    assert list(result) == ["Raeume", "HH_Familientyp"]
    family = result["HH_Familientyp"].to_numpy()
    living = cells[LIVING.child_cat_cols].to_numpy(float)
    np.testing.assert_array_equal(family[:, 0], living[:, 0])
    np.testing.assert_array_equal(family[:, 3], living[:, 4:6].sum(axis=1))
    np.testing.assert_array_equal(family[:, 4], living[:, 6])
    np.testing.assert_allclose(family[:, 1:3].sum(axis=1), living[:, 1:4].sum(axis=1), rtol=0, atol=1e-9)
    couples = living[:4, 1:4].sum()
    np.testing.assert_allclose(family[:4, 1:3].sum(axis=0), couples * np.array([14, 11]) / 25, rtol=0, atol=1e-6)


def test_couples_of_a_square_without_couples(caplog):
    parents = _parents()
    cells = _with_living(parents, _cells())
    couples = cells.loc[6:7, LIVING.child_cat_cols[1:4]].to_numpy().sum()
    caplog.clear()
    with caplog.at_level("INFO", logger="cleancensus"):
        family = _fit(parents, cells, [FAMILY])["HH_Familientyp"]
    np.testing.assert_allclose(family.iloc[6:8, 1:3].sum(), couples * GERMANY_COUPLES, rtol=0, atol=1e-6)
    (line,) = [r.getMessage() for r in caplog.records if "Germany" in r.getMessage()]
    assert "HH_Familientyp" in line and "1 of 5 squares" in line and f"{couples:.1f} households" in line


def test_family_type_refuses_a_living_arrangement_of_another_fit():
    parents = _parents()
    cells = _with_living(parents, _cells())
    cells.loc[[0, 1], FAMILY.child_row_total_col] += 0.0009     # within 0.001
    _fit(parents, cells, [FAMILY])
    cells.loc[[0, 1, 4], FAMILY.child_row_total_col] += 0.01
    with pytest.raises(ValueError, match="3 of 11 rows.*other settings"):
        _fit(parents, cells, [FAMILY])


def test_large_counts_may_differ_by_a_relative_trace():
    parents = _parents()
    cells = _with_living(parents, _cells())
    cells[LIVING.child_cat_cols] *= 1e4
    cells[FAMILY.child_row_total_col] = cells[LIVING.child_cat_cols].sum(axis=1) * (1 + 5e-5)
    _fit(parents, cells, [FAMILY])
    cells[FAMILY.child_row_total_col] *= 1 + 1e-3
    with pytest.raises(ValueError, match="other settings"):
        _fit(parents, cells, [FAMILY])


# --- rows without a square ---------------------------------------------------------------

ALL = [ROOMS, SIZE, LIVING, FAMILY, BIRTH]


def _finished():
    """All cells fitted as 32-bit numbers. The last three have no square and still carry their own values."""
    parents, cells = _parents(), _cells()
    done = _with_living(parents, cells)
    for topic, result in _fit(parents, done, [ROOMS, FAMILY, BIRTH]).items():
        done[result.columns] = result
    done["is_orphan"] = [False] * 8 + [True] * 3
    own = [((3, 2, 0, 0, 0, 0), (3, 2, 0, 0, 0, 0, 0), (3, 2, 0, 0, 0)), (NO_SIZE, NO_LIVING, NO_FAMILY),
           ((4, 0, 0, 0, 0, 0), (4, 0, 0, 0, 3, 0, 0), (4, 0, 0, 3, 0))]
    for row, (values, total) in enumerate(zip(own, (6.0, 9.0, 7.0)), 8):
        for spec, cats in zip((SIZE, LIVING, FAMILY), values):
            done.loc[row, spec.child_cat_cols] = [float(v) for v in cats]
            done.loc[row, spec.child_row_total_col] = total
    numbers = done.select_dtypes("float64").columns
    return parents, done.astype({c: "float32" for c in numbers})


def test_rows_without_a_square_share_the_groups():
    _, cells = _finished()
    before = cells.copy()
    impute_orphans(cells, specs=ALL, two_level=True)
    assert list(cells.columns) == list(before.columns) and (cells.dtypes == before.dtypes).all()
    assert_bitwise_equal(cells.iloc[:8], before.iloc[:8])

    others = [ROOMS, SIZE, BIRTH]
    former = before.copy()
    impute_orphan_rows_100m(former, specs=hierarchy.fitting_specs(others), verbose=False)
    for spec in others:
        assert_bitwise_equal(cells[spec.child_cat_cols], former[spec.child_cat_cols], spec.name)

    size, living, family = (cells.loc[8:, s.child_cat_cols].to_numpy(float) for s in (SIZE, LIVING, FAMILY))
    np.testing.assert_array_equal(living[:, 0], size[:, 0])
    np.testing.assert_allclose(living.sum(axis=1), [6, 9, 7], rtol=1e-6)
    np.testing.assert_array_equal(family[:, 0], living[:, 0])
    np.testing.assert_array_equal(family[:, 3], np.float32(living[:, 4:6].sum(axis=1)))
    np.testing.assert_array_equal(family[:, 4], living[:, 6])
    np.testing.assert_allclose(family[:, 1:3].sum(axis=1), living[:, 1:4].sum(axis=1), rtol=1e-6)
    assert living[1, 1:].min() > 0     # no own value: the mix of the other cells


def test_rows_without_a_square_also_refuse_another_fit():
    _, cells = _finished()
    impute_orphans(cells, specs=[SIZE, LIVING], two_level=True)
    cells.loc[8, FAMILY.child_row_total_col] += 1
    with pytest.raises(ValueError, match="1 of 3 rows.*other settings"):
        impute_orphans(cells, specs=[FAMILY], two_level=True)


def test_no_rows_without_a_square():
    _, cells = _finished()
    cells["is_orphan"] = False
    before = cells.copy()
    impute_orphans(cells, specs=ALL, two_level=True)
    assert_bitwise_equal(cells, before)


# --- the finished tables -----------------------------------------------------------------

def test_accounting_rules_find_no_difference():
    parents, cells = _finished()
    impute_orphans(cells, specs=ALL, two_level=True)
    report = audit(cells, parents, stage="candidate")
    rules = ("singles", "single_parents", "couples", "multi_person_without_nuclear_family")
    found = report[(report["level"] == "100m") & report["rule"].isin(rules)]
    assert len(found) == 5     # one-person households in two tables
    assert (found["status"] == "pass").all() and (found["checked"] == len(cells)).all(), found.iloc[:, :8]


def test_is_shared(tmp_path):
    path = tmp_path / "cells.parquet"
    _, cells = _finished()
    impute_orphans(cells, specs=ALL, two_level=True)
    cells.to_parquet(path)
    assert is_shared(path, "100m") is True
    assert is_shared(path, "1km") is None
    column = LIVING.child_cat_cols[0]
    cells[column] += np.float32(0.0005)
    cells.to_parquet(path)
    assert is_shared(path, "100m") is True
    cells.loc[2, column] += 0.01
    cells.to_parquet(path)
    assert is_shared(path, "100m") is False
    cells.drop(columns=column).to_parquet(path)
    assert is_shared(path, "100m") is None


def test_limited_singles_are_still_shared(tmp_path):
    """The next run has to accept the file: computing it again would give the same numbers."""
    path = tmp_path / "cells.parquet"
    cells = _with_living(*_more_singles_than_households(), "float32")
    cells.to_parquet(path)
    assert is_shared(path, "100m") is True
    cells.drop(columns=LIVING.child_cat_cols[1]).to_parquet(path)
    assert is_shared(path, "100m") is False
    cells.loc[4, LIVING.child_cat_cols[1]] = 1.0
    cells.to_parquet(path)
    assert is_shared(path, "100m") is False


def test_is_shared_is_none_where_no_row_has_a_one_person_household(tmp_path):
    path = tmp_path / "cells.parquet"
    _, cells = _finished()
    impute_orphans(cells, specs=ALL, two_level=True)
    cells[[SIZE.child_cat_cols[0], LIVING.child_cat_cols[0]]] = 0.0
    cells.to_parquet(path)
    assert is_shared(path, "100m") is None
