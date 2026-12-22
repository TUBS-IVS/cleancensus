"""Audit wide CleanCensus tables without replacing unobserved values with zero."""
from __future__ import annotations

from functools import lru_cache

import numpy as np
import pandas as pd

from cleancensus.ages_stage import age_cols, make_fiveclass_bins, make_tenyear_bins
from cleancensus.harmonization import build_topic_specs_for_level
from cleancensus.hierarchy import HIERARCHICAL_TOPICS
from cleancensus.tenure import SPEC as TENURE
from cleancensus.topics import build_new_topic_specs
from cleancensus.vacancy import SPEC as VACANCY


_LEVELS = ("100m", "1km", "10km")
_ATOL = 1e-5
_RTOL = 1e-6


@lru_cache(maxsize=3)
def _catalog(level):
    child_level = "1km" if level == "10km" else level
    specs = build_topic_specs_for_level(child_level) + build_new_topic_specs(child_level, tiers=(1, 2, 3))
    if level == "10km":
        return {
            spec.name: (spec.parent_cat_cols, spec.child_row_total_col.replace("_1km-Gitter", "_10km-Gitter"))
            for spec in specs
        }
    return {spec.name: (spec.child_cat_cols, spec.child_row_total_col) for spec in specs}


def _identifier(frame, column):
    if column in frame.columns:
        return frame[column].astype("string").str.strip().reset_index(drop=True)
    if frame.index.name == column:
        return pd.Series(frame.index, dtype="string").str.strip()
    if frame.empty:
        return pd.Series(dtype="string")
    raise ValueError(f"Missing identifier {column}")


class _Table:
    def __init__(self, frame, level, stage):
        self.frame = frame
        self.level = level
        self.stage = stage
        self.ids = _identifier(frame, f"GITTER_ID_{level}")
        if self.ids.duplicated().any() or self.ids.isna().any() or self.ids.eq("").any():
            raise ValueError(f"GITTER_ID_{level} must contain unique, nonempty IDs")
        self.columns = set(frame.columns)
        self.catalog = _catalog(level)
        self.active = frame.attrs.get("active_topics")
        self.values = {}

    @property
    def result(self):
        return self.stage != "raw"

    def total(self, topic):
        col = self.catalog[topic][1]
        return col + "_adj" if self.result and self.level != "10km" else col

    def categories(self, topic):
        return self.catalog[topic][0]

    def inactive(self, topic):
        return self.active is not None and topic in self.catalog and topic not in self.active

    def required(self, topic):
        return self.active is not None and topic in self.active

    def column(self, name):
        if name not in self.values:
            data = self.frame[name].reset_index(drop=True) if name in self.columns else pd.Series(
                np.nan, index=range(len(self.frame))
            )
            values = pd.to_numeric(data, errors="coerce").to_numpy(dtype=float, na_value=np.nan)
            self.values[name] = np.where(np.isfinite(values) & (values >= 0), values, np.nan)
        return self.values[name]

    def sum(self, cols, weights=None):
        if weights is None:
            weights = (1,) * len(cols)
        return sum(self.column(col) * weight for col, weight in zip(cols, weights, strict=True))


def _compare(
    table, topic, rule, actual, target, *,
    missing_columns=(), required=False, inactive=False, invalid=None, upper_bound=False,
):
    observed = np.isfinite(actual) & np.isfinite(target)
    if inactive:
        observed = np.zeros(len(table.ids), dtype=bool)
    if invalid is None:
        invalid = (
            ~observed if required and table.result and not missing_columns
            else np.zeros(len(table.ids), dtype=bool)
        )
    error = not inactive and table.result and ((required and bool(missing_columns)) or invalid.any())
    delta = actual[observed] - target[observed]
    magnitudes = np.maximum(delta, 0) if upper_bound else np.abs(delta)
    reference = np.abs(target[observed])
    over = magnitudes > _ATOL + _RTOL * reference
    checked = int(observed.sum())
    status = "inactive"
    if not inactive:
        if error:
            status = "error"
        elif not checked:
            status = "unavailable"
        else:
            status = "fail" if over.any() else "pass"
    return {
        "stage": table.stage,
        "level": table.level,
        "topic": topic,
        "rule": rule,
        "status": status,
        "checked": checked,
        "missing": len(table.ids) - checked,
        "coverage": checked / len(table.ids) if len(table.ids) else np.nan,
        "violations": int(over.sum()) if checked else None,
        "at_least_one": int((magnitudes >= 1).sum()) if checked else None,
        "absolute_sum": float(magnitudes.sum()) if checked else np.nan,
        "maximum": float(magnitudes.max()) if checked else np.nan,
        "affected_ids": tuple(table.ids[observed][over]),
        "differences": tuple(delta[over]),
        "missing_ids": tuple(table.ids[~observed]),
        "invalid_ids": tuple(table.ids[invalid]),
        "missing_columns": tuple(missing_columns),
    }


def _row_rules(table, results):
    def add(topic, rule, left, right, *, dependencies=(), upper_bound=False,
            left_weights=None, right_weights=None):
        needed = set(left) | set(right)
        missing = sorted(needed - table.columns)
        inactive = any(table.inactive(name) for name in (topic, *dependencies))
        required = not missing
        if rule == "row_total" or rule == "foreign_subgroups":
            required |= bool(set(left) & table.columns) or table.required(topic)
            if rule == "row_total" and topic in table.catalog:
                required |= table.total(topic) in table.columns
        if topic == "Alter" and rule == "population":
            required |= bool(set(left) & table.columns)
        if topic == "Geschlecht":
            required |= any(c.startswith(("M_AGE_", "F_AGE_")) for c in table.columns)
        results.append(_compare(
            table, topic, rule, table.sum(left, left_weights), table.sum(right, right_weights),
            missing_columns=missing, inactive=inactive, required=required, upper_bound=upper_bound,
        ))

    cats = table.categories
    tot = table.total
    for topic in table.catalog:
        columns = cats(topic)
        if topic in HIERARCHICAL_TOPICS:
            add(topic, "row_total", columns[:2], [tot(topic)])
            add(topic, "foreign_subgroups", columns[2:], [columns[1]])
        else:
            add(topic, "row_total", columns, [tot(topic)])

    population = f"POP_TOTAL_{table.level}"
    if table.result and table.level != "10km":
        population += "_adj"
    if table.stage == "raw" and population not in table.columns:
        population = f"Einwohner_Bevoelkerungszahl_{table.level}-Gitter"
    household_size = "Haushaltsgroesse"
    living_arrangement = "Lebensform"
    family = "HH_Familientyp"
    senior = "HH_Seniorenstatus"
    for topic in (living_arrangement, family, senior):
        add(topic, "households", [tot(topic)], [tot(household_size)], dependencies=(household_size,))
    for topic in (living_arrangement, family):
        add(topic, "singles", cats(topic)[:1], cats(household_size)[:1], dependencies=(household_size,))
    add(family, "multi_person_without_nuclear_family", cats(family)[4:], cats(living_arrangement)[6:],
        dependencies=(living_arrangement,))
    add(family, "single_parents", cats(family)[3:4], cats(living_arrangement)[4:6],
        dependencies=(living_arrangement,))
    add(family, "couples", cats(family)[1:3], cats(living_arrangement)[1:4], dependencies=(living_arrangement,))
    add(family, "couples_with_children_vs_size", cats(family)[2:3], cats(household_size)[2:],
        dependencies=(household_size,), upper_bound=True)
    add(senior, "mixed_vs_multi_person", cats(senior)[1:2], cats(household_size)[1:],
        dependencies=(household_size,), upper_bound=True)
    add(household_size, "households_vs_population", [tot(household_size)], [population], upper_bound=True)
    add(household_size, "minimum_persons_vs_population", cats(household_size), [population],
        left_weights=range(1, 7), upper_bound=True)

    simple = "Pers_Staatsangehoerigkeit"
    grouped = "Pers_StaatsangGruppen"
    add(simple, "population", [tot(simple)], [population])
    for i, label in enumerate(("domestic", "foreign")):
        add(grouped, "simple_citizenship_" + label, cats(grouped)[i:i + 1], cats(simple)[i:i + 1],
            dependencies=(simple,))

    if table.result:
        ages = age_cols()
        add("Alter", "population", ages, [population])
        _age_household_rules(table, results, household_size, senior, population, ages)
        for age, column in enumerate(ages):
            add("Geschlecht", f"age_{age}", [f"M_{column}", f"F_{column}"], [column])
        for sex in ("M", "F"):
            add("Geschlecht", f"{sex}_total", [f"{sex}_{column}" for column in ages], [f"{sex}_TOTAL"])
        if table.level != "10km":
            for spec, anchor in ((TENURE, household_size), (VACANCY, "Raeume")):
                columns = spec.child_cat_cols if table.level == "100m" else spec.parent_cat_cols
                add(spec.name, "row_total", columns, [tot(anchor)], dependencies=(anchor,))
    else:
        add("Alter", "Alter_in_5_Altersklassen", list(make_fiveclass_bins(table.level).cols_to_ranges), [population])
        add("Alter", "Alter_in_10er-Jahresgruppen", list(make_tenyear_bins(table.level).cols_to_ranges), [population])

    buildings = "Geb_Gebaeudetyp"
    size = "Geb_AnzahlWohnungen"
    dwellings = "Whg_Gebaeudetyp"
    for topic in (size, "Geb_Baujahr", "Heizungsart", "Geb_Energietraeger"):
        add(topic, "buildings", [tot(topic)], [tot(buildings)], dependencies=(buildings,))
    add("Whg_Heizungsart", "dwelling_stock_b", [tot("Whg_Heizungsart")], [tot(dwellings)], dependencies=(dwellings,))
    add("Wohnflaeche", "dwelling_stock_a", [tot("Wohnflaeche")], [tot("Raeume")], dependencies=("Raeume",))
    bounds = {
        "FreiEFH": (1, 1),
        "EFH_DHH": (1, 1),
        "EFH_Reihenhaus": (1, 1),
        "Freist_ZFH": (2, 2),
        "ZFH_DHH": (2, 2),
        "ZFH_Reihenhaus": (2, 2),
        "MFH_3bis6Wohnungen": (3, 6),
        "MFH_7bis12Wohnungen": (7, 12),
        "MFH_13undmehrWohnungen": (13, None),
    }
    suffix = f"_{table.level}-Gitter"
    by_capacity = {minimum: [] for minimum in (1, 2, 3, 7, 13)}
    for label, (minimum, maximum) in bounds.items():
        building = f"{label}_Geb_Gebaeudetyp_Groesse{suffix}"
        dwelling = f"{label}_Wohnung_Gebaeudetyp_Groesse{suffix}"
        by_capacity[minimum].append(building)
        add(dwellings, "capacity_min_" + label, [building], [dwelling],
            dependencies=(buildings,), left_weights=[minimum], upper_bound=True)
        if maximum is not None:
            add(dwellings, "capacity_max_" + label, [dwelling], [building],
                dependencies=(buildings,), right_weights=[maximum], upper_bound=True)
        _add_zero_building_check(table, results, dwellings, buildings, label, building, dwelling)
    other = f"AndererGebaeudetyp_Geb_Gebaeudetyp_Groesse{suffix}"
    for (minimum, known), size_col in zip(by_capacity.items(), cats(size), strict=True):
        add(size, f"known_capacity_min_{minimum}", known, [size_col], dependencies=(buildings,), upper_bound=True)
        add(size, f"known_capacity_max_{minimum}", [size_col], [*known, other],
            dependencies=(buildings,), upper_bound=True)
    _add_zero_building_check(table, results, dwellings, buildings, "total", tot(buildings), tot(dwellings))


def _age_household_rules(table, results, household_size, senior, population, ages):
    sizes = table.categories(household_size)
    statuses = table.categories(senior)
    missing = sorted(set([population, *ages, *sizes, *statuses]) - table.columns)
    inactive = table.inactive(household_size) or table.inactive(senior)
    pop = table.column(population)
    age_valid = np.isclose(table.sum(ages), pop, atol=_ATOL, rtol=_RTOL)
    mixed = table.column(statuses[1])
    size_counts = [table.column(col) for col in sizes]
    household_valid = (
        np.isclose(sum(size_counts), table.sum(statuses), atol=_ATOL, rtol=_RTOL)
        & (mixed <= sum(size_counts[1:]) + _ATOL)
    )
    for label, status_col, age_group in (
        ("under65", statuses[2], ages[:65]), ("65plus", statuses[0], ages[65:]),
    ):
        # A marginal minimum assigns single-age households to the smallest
        # sizes, reserving the largest multiperson households for mixed status.
        remaining = table.column(status_col).copy()
        demand = mixed.copy()
        for size, number in enumerate(size_counts, start=1):
            assigned = np.minimum(number, remaining)
            demand += size * assigned
            remaining -= assigned
        demand[~(age_valid & household_valid)] = np.nan
        results.append(_compare(
            table, senior, "minimum_" + label, demand, table.sum(age_group),
            missing_columns=missing, inactive=inactive, upper_bound=True,
        ))


def _add_zero_building_check(table, results, dwellings, buildings, label, building, dwelling):
    """Report dwellings with zero published buildings as their own condition."""
    missing = sorted({building, dwelling} - table.columns)
    b = table.column(building)
    d = table.column(dwelling)
    with_buildings = np.where(np.isfinite(b), np.where(b == 0, 0, d), np.nan)
    results.append(_compare(
        table, dwellings, f"dwellings_without_buildings_{label}", d, with_buildings,
        missing_columns=missing, required=not missing,
        inactive=table.inactive(dwellings) or table.inactive(buildings), upper_bound=True,
    ))


def _spatial_rules(cells, parents, results):
    key = f"GITTER_ID_{parents.level}"
    complete = cells.frame.attrs.get("complete_parent_ids", ())
    # Completeness requires evidence from the original child IDs, established by the caller.
    included = parents.ids.isin(complete).to_numpy()
    links = (
        _identifier(cells.frame, key) if key in cells.columns or cells.frame.index.name == key
        else pd.Series(pd.NA, index=range(len(cells.ids)), dtype="string")
    )
    grouped = links.isin(parents.ids[included])
    index = parents.ids.to_numpy()
    for topic in cells.catalog:
        inactive = cells.inactive(topic) or parents.inactive(topic)
        pairs = [("child_total", cells.total(topic), parents.total(topic))]
        for col_child, col_parent in zip(cells.categories(topic), parents.categories(topic), strict=True):
            label = col_child.removesuffix(f"_{cells.level}-Gitter")
            pairs.append(("child_category/" + label, col_child, col_parent))
        for rule, col_child, col_parent in pairs:
            parent_values = parents.column(col_parent)
            child_values = cells.column(col_child)
            sums = pd.Series(child_values[grouped]).groupby(links[grouped].to_numpy())
            expected_counts = sums.size()
            totals = sums.sum(min_count=1).where(sums.count() == expected_counts).reindex(index).to_numpy(dtype=float)
            missing = tuple(
                col for table, col in ((cells, col_child), (parents, col_parent)) if col not in table.columns
            )
            required = bool(grouped.any()) and (len(missing) < 2 or cells.required(topic) or parents.required(topic))
            invalid = np.zeros(len(index), dtype=bool)
            if cells.result and required and not missing and not inactive:
                invalid = parents.ids.isin(expected_counts.index).to_numpy() & (
                    ~np.isfinite(totals) | ~np.isfinite(parent_values)
                )
            results.append(_compare(
                parents, topic, rule, totals, parent_values, missing_columns=missing,
                required=required, inactive=inactive, invalid=invalid,
            ))


def audit(cells: pd.DataFrame, parents: pd.DataFrame, *, stage: str) -> pd.DataFrame:
    """Return one summary row per rule and grid level.

    Supports 100 m → 1 km and 1 km → 10 km. Optional `attrs["active_topics"]`
    on either frame records that frame's topic profile. Absent evidence is
    unavailable, and inputs missing from an active result rule are errors.
    Cross-grid sums require `cells.attrs["complete_parent_ids"]` verified by the
    caller against the full input inventory. Orphans still enter local rules.
    Mask unverified raw observations before calling. The audit never treats
    strings such as a suppression dash, or NA, as a count. Missing IDs and
    signed differences (aligned with affected IDs) are included for reporting.
    """
    if stage not in ("raw", "baseline", "candidate"):
        raise ValueError(f"Unknown audit stage: {stage}")
    levels = [
        level for level in _LEVELS
        if f"GITTER_ID_{level}" in cells.columns or cells.index.name == f"GITTER_ID_{level}"
    ]
    cell_level = levels[0] if levels else "100m"
    if cell_level == "10km":
        raise ValueError("Audit cells must be at 100 m or 1 km")
    parent_level = _LEVELS[_LEVELS.index(cell_level) + 1]
    cell_table = _Table(cells, cell_level, stage)
    parent_table = _Table(parents, parent_level, stage)
    results = []
    _row_rules(cell_table, results)
    _row_rules(parent_table, results)
    _spatial_rules(cell_table, parent_table, results)
    return pd.DataFrame(results)
