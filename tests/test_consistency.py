import numpy as np
import pandas as pd
import pytest

from cleancensus.harmonization import build_topic_specs_for_level
from cleancensus.topics import build_new_topic_specs


def _specs(level):
    return {
        spec.name: spec
        for spec in build_topic_specs_for_level(level)
        + build_new_topic_specs(level, tiers=(1, 2, 3))
    }


def _summary(result, topic, rule, level="100m"):
    row = result[
        (result["topic"] == topic) & (result["rule"] == rule) & (result["level"] == level)
    ]
    assert len(row) == 1
    return row.iloc[0]


def _row(topic, categories, total, *, level="100m", adjusted=False):
    spec = _specs(level)[topic]
    return {
        **dict(zip(spec.child_cat_cols, categories)),
        spec.child_row_total_col + ("_adj" if adjusted else ""): total,
    }


def test_catalog_coverage():
    from cleancensus.consistency import audit

    cells = pd.DataFrame({"GITTER_ID_100m": ["c"]})
    parents = pd.DataFrame({"GITTER_ID_1km": ["p"]})
    summary = audit(cells, parents, stage="baseline")
    topics = summary[(summary.rule == "row_total") & (summary.level == "100m")
                     & ~summary.topic.isin(["HH_Tenure", "Whg_Leerstand"])]
    assert len(topics) == topics.topic.nunique() == 22
    assert set(topics.status) == {"unavailable"}
    active = build_topic_specs_for_level("100m") + build_new_topic_specs("100m", tiers=(1, 2))
    cells.attrs["active_topics"] = [s.name for s in active]
    summary = audit(cells, parents, stage="baseline")
    topics = summary[(summary.rule == "row_total") & (summary.level == "100m")
                     & ~summary.topic.isin(["HH_Tenure", "Whg_Leerstand"])]
    assert (topics.status == "inactive").sum() == 5
    assert (topics.status == "error").sum() == 17


def test_missing_is_not_zero():
    from cleancensus.consistency import audit

    topic = "Pers_Staatsangehoerigkeit"
    cells = pd.DataFrame([
        {"GITTER_ID_100m": "published", **_row(topic, (0, 0), 0)},
        {"GITTER_ID_100m": "suppressed", **_row(topic, ("–", 0), 0)},
        {"GITTER_ID_100m": "absent"},
        {"GITTER_ID_100m": "unknown", **_row(topic, (np.nan, 0), 0)},
        {"GITTER_ID_100m": "different", **_row(topic, (1, 0), 3)},
    ])
    row = _summary(audit(cells, pd.DataFrame(), stage="raw"), topic, "row_total")
    assert (row["checked"], row["missing"], row["violations"], row["at_least_one"]) == (2, 3, 1, 1)
    assert (row["absolute_sum"], row["maximum"], row["coverage"]) == (2, 2, 0.4)
    assert row["affected_ids"] == ("different",)
    assert row["missing_ids"] == ("suppressed", "absent", "unknown")


def test_bad_group():
    from cleancensus.consistency import audit

    topic = "Pers_Staatsangehoerigkeit"
    cells = pd.DataFrame([
        {"GITTER_ID_100m": "c1", "GITTER_ID_1km": "p1", **_row(topic, (2, 0), 2)},
        {"GITTER_ID_100m": "c2", "GITTER_ID_1km": "p2", **_row(topic, (0, 1), 1)},
        {"GITTER_ID_100m": "orphan", "GITTER_ID_1km": None, **_row(topic, (9, 0), 9)},
    ])
    parents = pd.DataFrame([
        {"GITTER_ID_1km": p, **_row(topic, (2, 1), 3, level="1km")}
        for p in ["p1", "p2"]
    ])
    cells.attrs["complete_parent_ids"] = {"p1"}
    row = _summary(audit(cells, parents, stage="raw"), topic, "child_total", "1km")
    assert (row["checked"], row["missing"], row["violations"]) == (1, 1, 1)
    assert row["affected_ids"] == ("p1",)
    assert row["missing_ids"] == ("p2",)
    cells.loc[1, "GITTER_ID_100m"] = "c1"
    with pytest.raises(ValueError, match="GITTER_ID_100m"):
        audit(cells, parents, stage="raw")


def test_cross_table_and_hierarchy_violations_with_valid_row_sums():
    from cleancensus.consistency import audit

    cells = pd.DataFrame([{
        "GITTER_ID_100m": "c",
        "POP_TOTAL_100m_adj": 20,
        **_row("Haushaltsgroesse", (3, 1, 6, 0, 0, 0), 10, adjusted=True),
        **_row("Lebensform", (4, 2, 0, 0, 2, 1, 1), 10, adjusted=True),
        **_row("HH_Familientyp", (5, 1, 2, 1, 1), 10, adjusted=True),
        **_row("HH_Seniorenstatus", (2, 8, 0), 10, adjusted=True),
        **_row("Geburtsland", (17, 3, 2, 0, 0, 0), 20, adjusted=True),
    }])
    summary = audit(cells, pd.DataFrame(), stage="candidate")
    assert _summary(summary, "Lebensform", "row_total")["violations"] == 0
    assert _summary(summary, "Lebensform", "singles")["maximum"] == 1
    assert _summary(summary, "HH_Familientyp", "singles")["maximum"] == 2
    assert _summary(summary, "HH_Familientyp", "single_parents")["maximum"] == 2
    assert _summary(summary, "HH_Seniorenstatus", "mixed_vs_multi_person")["maximum"] == 1
    assert _summary(summary, "Geburtsland", "row_total")["violations"] == 0
    assert _summary(summary, "Geburtsland", "foreign_subgroups")["maximum"] == 1


def test_age_gender_derived_stocks_and_building_capacity():
    from cleancensus.consistency import audit
    from cleancensus.tenure import OWN_100, RENT_100
    from cleancensus.vacancy import OCC_100, VAC_100

    ages = {f"{prefix}AGE_{age}": 0.0 for prefix in ("", "M_", "F_") for age in range(101)}
    ages.update({"AGE_64": 2, "AGE_65": 1, "M_AGE_64": 1, "F_AGE_65": 1})
    cells = pd.DataFrame([{
        **ages,
        "GITTER_ID_100m": "c",
        "POP_TOTAL_100m_adj": 4,
        "M_TOTAL": 1,
        "F_TOTAL": 1,
        **_row("Haushaltsgroesse", (1, 1, 0, 0, 0, 0), 2, adjusted=True),
        **_row("Raeume", (6, 0, 0, 0, 0, 0, 0), 6, adjusted=True),
        **_row("Geb_Gebaeudetyp", (0, 0, 0, 0, 0, 0, 2, 0, 1, 0), 3, adjusted=True),
        **_row("Whg_Gebaeudetyp", (0, 0, 0, 0, 0, 0, 14, 0, 30, 0), 44, adjusted=True),
        OWN_100: 1, RENT_100: 1, OCC_100: 4, VAC_100: 2,
    }])
    summary = audit(cells, pd.DataFrame(), stage="candidate")
    assert _summary(summary, "Alter", "population")["maximum"] == 1
    assert _summary(summary, "Geschlecht", "age_64")["maximum"] == 1
    assert _summary(summary, "HH_Tenure", "row_total")["maximum"] == 0
    assert _summary(summary, "Whg_Leerstand", "row_total")["maximum"] == 0
    assert _summary(summary, "Whg_Gebaeudetyp", "capacity_max_MFH_3bis6Wohnungen")["maximum"] == 2
    assert _summary(summary, "Whg_Gebaeudetyp", "capacity_min_MFH_13undmehrWohnungen")["maximum"] == 0
    assert "capacity_max_MFH_13undmehrWohnungen" not in set(summary.rule)


def test_minimum_age_group_members_uses_household_sizes_and_validated_ages():
    from cleancensus.consistency import audit

    ages = {f"AGE_{age}": 0.0 for age in range(101)}
    ages.update({"AGE_64": 4.0, "AGE_65": 2.0})
    common = {
        **ages,
        **_row("Haushaltsgroesse", (0, 0, 2, 0, 0, 0), 2, adjusted=True),
        **_row("HH_Seniorenstatus", (1, 0, 1), 2, adjusted=True),
    }
    cells = pd.DataFrame([
        {**common, "GITTER_ID_100m": "valid", "POP_TOTAL_100m_adj": 6},
        {**common, "GITTER_ID_100m": "bad_age_total", "POP_TOTAL_100m_adj": 7},
        {**common, "GITTER_ID_100m": "missing_age", "POP_TOTAL_100m_adj": 6, "AGE_0": np.nan},
    ])
    row = _summary(audit(cells, pd.DataFrame(), stage="baseline"), "HH_Seniorenstatus", "minimum_65plus")
    assert (row["checked"], row["maximum"]) == (1, 1)
    assert row["affected_ids"] == ("valid",)
    assert row["missing_ids"] == ("bad_age_total", "missing_age")


def test_complete_1km_to_10km_category_comparison_reads_parent_archive_names():
    from cleancensus.consistency import audit

    topic = "Geburtsland"
    cells = pd.DataFrame([{
        "GITTER_ID_1km": "mid", "GITTER_ID_10km": "top",
        **_row(topic, (4, 2, 1, 1, 0, 0), 6, level="1km", adjusted=True),
    }])
    cells.attrs["complete_parent_ids"] = {"top"}
    spec = _specs("1km")[topic]
    parent_total = spec.child_row_total_col.replace("_1km-Gitter", "_10km-Gitter")
    parents = pd.DataFrame([{
        "GITTER_ID_10km": "top", parent_total: 6,
        **dict(zip(spec.parent_cat_cols, (4, 2, 0, 2, 0, 0))),
    }])
    result = audit(cells, parents, stage="candidate")
    assert _summary(result, topic, "child_total", "10km")["maximum"] == 0
    category = _summary(result, topic, "child_category/EU27_Land_Geburtsland_Gruppen", "10km")
    assert category["differences"] == (1,)
    assert category["affected_ids"] == ("top",)


@pytest.mark.parametrize("value", [np.nan, np.inf, -1.0])
def test_invalid_result_values_report_error(value):
    from cleancensus.consistency import audit

    topic = "Pers_Staatsangehoerigkeit"
    cells = pd.DataFrame([
        {"GITTER_ID_100m": "c", **_row(topic, (value, 1), 2, adjusted=True)},
    ])
    row = _summary(audit(cells, pd.DataFrame(), stage="baseline"), topic, "row_total")
    assert row["status"] == "error"
    assert row["checked"] == 0
    assert row["invalid_ids"] == ("c",)
    assert pd.isna(row["violations"])
