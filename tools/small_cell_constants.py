#!/usr/bin/env python
"""Measure the constants of the small-cell rules again from the merged census tables.

The census hides counts of 1 and 2.  A 1 km square is almost never hidden, so the difference
"number of the square minus the sum of its 100 m cells" shows on average what is missing in the
cells.  A weighted regression of that difference on the number of cells per group gives the
expected content of one cell of the group.  This tool does exactly that for

* the totals of a hidden cell (households, families, dwellings, buildings, persons) by published residents,
* the household sizes of a hidden cell, shifted so that households and persons in private households both fit,
* one fixed profile per table,
* the share of couples without children in hidden cells,
* the buildings of another type in hidden cells,
* the profile of the buildings by type, derived from the profile of the dwellings by type,
* the owners of a cell by kind of cell, next to the constants that the rule in cleancensus/expected_owners.py uses.

The definitions are in docs/superpowers/specs/2026-12-24-small-cells-design.md.  The tool measures and
prints; it changes nothing.

    PYTHONPATH=. python -m tools.small_cell_constants --merged DIR --quotes DIR --out constants.json

``--merged`` holds 01_merge_100m.parquet, 01_merge_1km.parquet and 01_merge_10km.parquet, ``--quotes``
the raw owner-quote tables as <level>/owner_occupier_0.parquet (a dash is a row without a number).
"""
from __future__ import annotations

import argparse
import json
import math
import sys
import time
from pathlib import Path
from typing import Callable, Mapping, NamedTuple, Sequence

import numpy as np
import pandas as pd
import pyarrow.parquet as pq

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from cleancensus import expected_owners as rule  # noqa: E402
from cleancensus.building_types import DWELLINGS_PER_BUILDING  # noqa: E402

# Columns of the merged tables, without the level suffix.
POP = "Einwohner_Bevoelkerungszahl"
HH = "Insgesamt_Haushalte_Groesse_des_privaten_Haushalts"
AVERAGE_SIZE = "DurchschnHHGroesse_Durchschn_Haushaltsgroesse"
FAMILIES = "Insgesamt_Familien_Grosse_Kernfamilie_bis6undmehrPers"
DWELLINGS_A = "Insgesamt_Wohnungen_Wohnungen_nach_Zahl_der_Raeume"
DWELLINGS_B = "Insgesamt_Energietraeger_Energietraeger"
BUILDINGS = "Insgesamt_Gebaeude_Gebaeude_nach_Baujahr_in_MZ_Klassen"
QUOTE = "Eigentuemerquote_Eigentuemerquote"
RENTED = rule.RENTED  # rented dwellings of the cell
COUPLES_WITHOUT_CHILD = "Paare_ohneKind_Typ_priv_HH_Familie"
COUPLES_WITH_CHILD = "Paare_mitKind_Typ_priv_HH_Familie"
OTHER_BUILDINGS = "AndererGebaeudetyp_Geb_Gebaeudetyp_Groesse"
OTHER_DWELLINGS = "AndererGebaeudetyp_Wohnung_Gebaeudetyp_Groesse"
ALL_BUILDINGS = "Insgesamt_Gebaeude_Geb_Gebaeudetyp_Groesse"
PRIVATE_PERSONS = "persons_in_private_households"  # derived: rounded average size times households

OPEN = 10**9  # upper end of an open class
SQUARE_VARIANCE = (2.0, 1.6)  # weight of a square: 1 / (2 + 1.6 * cells)
OWNER_VARIANCE = (4.0, 3.0)  # weight of a square for the owners: 1 / (4 + 3 * cells)
MIN_RESIDENTS, MAX_RESIDENTS, MIN_HOUSEHOLDS = 30, 3000, 10  # squares that are measured
PROFILE_MAX_RESIDENTS = 15  # profiles pool the classes of hidden cells up to this many residents
SIZE_TOPIC = "Haushaltsgroesse"
DWELLINGS_TOPIC, BUILDINGS_TOPIC = "Whg_Gebaeudetyp", "Geb_Gebaeudetyp"
OTHER_DWELLINGS_PER_BUILDING = 1.1  # buildings of another type in hidden cells, measured in measure_other_buildings
SIZE_PERSONS = np.array([1, 2, 3, 4, 5, 6.4])  # persons of a household by size; 6.4 in "6 and more"
ODD_CELL_HOUSEHOLDS = 10  # households beyond the dwellings that mark a home
MIN_REST_HOUSEHOLDS = 200  # households outside a square needed to know the surroundings of its owners
KEY = 10_000_000  # x * KEY + y names a cell

# Hidden cells by published residents (also the groups of the household sizes).
HIDDEN_CLASSES = [(3, 3), (4, 4), (5, 5), (6, 6), (7, 8), (9, 10), (11, 12), (13, 15), (16, 20), (21, OPEN)]
COARSE_HIDDEN_CLASSES = [(3, 6), (7, 15), (16, 20), (21, OPEN)]
PUBLISHED_CLASSES = [(3, 3), (4, 4), (5, 6), (7, 9), (10, 14), (15, 29), (30, OPEN)]
NO_NUMBER_CLASSES = [(3, 3), (4, 4), (5, 6), (7, OPEN)]
COUPLE_CLASSES = [(3, 3), (4, 4), (5, 6), (7, 8), (9, 12), (13, 20)]
OTHER_BUILDING_CLASSES = [(3, 3), (4, 6), (7, 15), (16, OPEN)]
OTHER_PUBLISHED_CLASSES = [(3, 3), (4, 4), (5, 6), (7, 9), (10, 14), (15, OPEN)]

UNIVERSES = {
    "households": HH,
    "families": FAMILIES,
    "dwellings A": DWELLINGS_A,
    "dwellings B": DWELLINGS_B,
    "buildings": BUILDINGS,
    "persons in private households": PRIVATE_PERSONS,
    "residents": POP,
}
HOUSEHOLD_BASED = ("households", "persons in private households", "residents")



class Topic(NamedTuple):
    """A table with a published total and its classes (base names without level)."""
    name: str
    total: str
    categories: list[str]


class Fit(NamedTuple):
    """Result of one regression of square shortfalls on cell groups."""
    coef: pd.DataFrame  # groups x targets
    se: pd.DataFrame
    cells: pd.Series  # cells per group in the measured squares
    squares: int


def label(low: int, high: int) -> str:
    """'3', '7-8' or '21+'."""
    if low == high:
        return str(low)
    return f"{low}+" if high >= OPEN else f"{low}-{high}"


# ----------------------------------------------------------------------------------------------- loading

def table_path(merged: Path, level: str) -> Path:
    return Path(merged) / f"01_merge_{level}.parquet"


def read_level(merged: Path, level: str, bases: Sequence[str]) -> pd.DataFrame:
    """The columns ``bases`` of one level as float32 (missing numbers 0), the cell centre and the squares above it.

    Adds x, y (EPSG:3035 metres), kx, ky (1 km square) and tx, ty (10 km square).
    """
    path = table_path(merged, level)
    if not path.exists():
        raise FileNotFoundError(f"{path} does not exist; --merged must hold the merged tables of the run")
    wanted = {base: f"{base}_{level}-Gitter" for base in dict.fromkeys(bases)}
    centre = [f"x_mp_{level}", f"y_mp_{level}"]
    present = set(pq.ParquetFile(path).schema_arrow.names)
    missing = [name for name in [*centre, *wanted.values()] if name not in present]
    if missing:
        raise ValueError(f"{path.name}: column {missing[0]} is missing ({len(missing)} missing in all); "
                         f"the tool needs it for the measurement, merge the tables again with the topics that hold it")
    table = pq.read_table(path, columns=centre + list(wanted.values()))
    frame = pd.DataFrame({
        base: pd.to_numeric(table.column(name).to_pandas(), errors="coerce").astype(np.float32).fillna(0)
        for base, name in wanted.items()})
    x, y = (table.column(name).to_numpy().astype(np.int64) for name in centre)
    frame["x"], frame["y"] = x, y
    frame["kx"], frame["ky"] = (x // 1000).astype(np.int32), (y // 1000).astype(np.int32)
    frame["tx"], frame["ty"] = (x // 10000).astype(np.int32), (y // 10000).astype(np.int32)
    return frame


def add_private_persons(frame: pd.DataFrame) -> pd.DataFrame:
    """Persons in private households: the average size times the households, rounded."""
    frame[PRIVATE_PERSONS] = (frame[AVERAGE_SIZE] * frame[HH]).round()
    return frame


def raw_quote_table(quotes: Path, level: str) -> pd.DataFrame:
    """The raw owner-quote rows (x, y, value) of one level."""
    path = Path(quotes) / level / "owner_occupier_0.parquet"
    if not path.exists():
        raise FileNotFoundError(f"{path} does not exist; --quotes must hold <level>/owner_occupier_0.parquet")
    raw = pd.read_parquet(path)
    absent = [name for name in ("x", "y", "value") if name not in raw.columns]
    if absent:
        raise ValueError(f"{path}: column {absent[0]} is missing")
    return raw


def cell_key(x, y) -> np.ndarray:
    return np.asarray(x, dtype=np.int64) * KEY + np.asarray(y, dtype=np.int64)


# ---------------------------------------------------------------------------------------------- regression

def populated_squares(squares: pd.DataFrame) -> pd.DataFrame:
    """Squares with 30 to 3,000 residents and at least 10 households."""
    keep = ((squares[POP] >= MIN_RESIDENTS) & (squares[POP] <= MAX_RESIDENTS) & (squares[HH] >= MIN_HOUSEHOLDS))
    return squares[keep].reset_index(drop=True)


def link_cells(cells: pd.DataFrame, squares: pd.DataFrame) -> tuple[pd.DataFrame, np.ndarray]:
    """The cells that lie in one of ``squares`` and the row of their square (cells without a square drop out)."""
    index = squares[["kx", "ky"]].copy()
    index["row"] = np.arange(len(squares))
    linked = cells.merge(index, on=["kx", "ky"], how="inner")
    return linked.drop(columns="row"), linked["row"].to_numpy()


def square_sums(row: np.ndarray, n_squares: int, columns: Mapping[str, np.ndarray]) -> np.ndarray:
    """Sum of each column over the cells of every square: squares x columns."""
    sums = [np.bincount(row, weights=np.asarray(values, dtype=np.float64), minlength=n_squares)
            for values in columns.values()]
    return np.column_stack(sums) if sums else np.zeros((n_squares, 0))


def square_weights(cells_per_square, variance: tuple[float, float]) -> np.ndarray:
    return 1.0 / (variance[0] + variance[1] * np.asarray(cells_per_square, dtype=np.float64))


def weighted_fit(design: np.ndarray, shortfall: np.ndarray, cells_per_square,
                 variance) -> tuple[np.ndarray, np.ndarray]:
    """Weighted least squares of the shortfalls on the design, with robust standard errors.

    Returns coefficients and standard errors, both groups x targets.
    """
    shortfall = shortfall.reshape(len(design), -1)
    root = np.sqrt(square_weights(cells_per_square, variance))
    scaled = design * root[:, None]
    inverse = np.linalg.pinv(scaled.T @ scaled)
    coef = np.zeros((design.shape[1], shortfall.shape[1]))
    se = np.zeros_like(coef)
    for j in range(shortfall.shape[1]):
        target = shortfall[:, j] * root
        beta = inverse @ (scaled.T @ target)
        meat = scaled * (target - scaled @ beta)[:, None]
        coef[:, j] = beta
        se[:, j] = np.sqrt(np.maximum(np.diag(inverse @ (meat.T @ meat) @ inverse), 0))
    return coef, se


def fit_hidden_cells(cells: pd.DataFrame, squares: pd.DataFrame,
                     make_groups: Callable[[pd.DataFrame], Mapping[str, np.ndarray]], targets: Sequence[str],
                     *, constant: bool = False) -> Fit:
    """Content per cell of each group: (square value - sum of its cells) regressed on the cells per group.

    Only squares of ``populated_squares`` that have cells are used. ``make_groups`` gets the cells of these
    squares and returns one boolean mask per group.  The weight of a square follows from the cells in groups.
    """
    squares = populated_squares(squares)
    cells, row = link_cells(cells, squares)
    has_cells = np.bincount(row, minlength=len(squares)) > 0
    groups = make_groups(cells)
    design = square_sums(row, len(squares), groups)[has_cells]
    cells_per_square = design.sum(axis=1)
    inside = square_sums(row, len(squares), {t: cells[t].to_numpy() for t in targets})[has_cells]
    shortfall = squares.loc[has_cells, list(targets)].to_numpy(np.float64) - inside
    names = list(groups)
    if constant:
        design = np.column_stack([design, np.ones(len(design))])
        names.append("constant")
    if not len(design):
        raise ValueError("no square with 30 to 3,000 residents and at least 10 households has cells in the table")
    coef, se = weighted_fit(design, shortfall, cells_per_square, SQUARE_VARIANCE)
    return Fit(pd.DataFrame(coef, index=names, columns=list(targets)),
               pd.DataFrame(se, index=names, columns=list(targets)),
               pd.Series(design[:, :len(groups)].sum(axis=0), index=list(groups)), int(len(design)))


# --------------------------------------------------------------------------------------------------- totals

def universe_groups(cells: pd.DataFrame, column: str, household_based: bool) -> dict[str, np.ndarray]:
    """Groups of cells for the total in ``column``: hidden by residents, published by size, and the rest."""
    pop, hh = cells[POP].to_numpy(), cells[HH].to_numpy()
    own = hh if household_based else cells[column].to_numpy()
    hidden = (pop > 0) & (hh <= 0)
    groups = {}
    for low, high in HIDDEN_CLASSES:
        in_class = hidden & (pop >= low) & (pop <= high)
        groups[f"hidden {label(low, high)}"] = in_class if household_based else in_class & (own <= 0)
    if not household_based:
        groups["hidden, number published"] = hidden & (own > 0)
    for low, high in PUBLISHED_CLASSES:
        groups[f"published {label(low, high)}"] = ~hidden & (own >= low) & (own <= high)
    if not household_based:
        for low, high in NO_NUMBER_CLASSES:
            groups[f"no number, households {label(low, high)}"] = (hh >= low) & (hh <= high) & (own <= 0)
    groups["nothing"] = (pop <= 0) & (own <= 0) & (hh <= 0)
    return groups


def measure_totals(cells: pd.DataFrame, squares: pd.DataFrame,
                   universes: Mapping[str, str] = UNIVERSES) -> dict:
    """What a hidden cell holds per published-residents class, for every universe.

    Returns values and standard errors (class x universe), the cells per class and the number of squares, and for
    the first universe (the households) the true minus the published number of the cells that show one.
    """
    values, errors = {}, {}
    cells_per_class, published, n_squares = None, None, 0
    for name, column in universes.items():
        fit = fit_hidden_cells(
            cells, squares, lambda part, c=column, n=name: universe_groups(part, c, n in HOUSEHOLD_BASED),
            [column], constant=True)
        rows = [f"hidden {label(low, high)}" for low, high in HIDDEN_CLASSES]
        values[name], errors[name] = fit.coef.loc[rows, column], fit.se.loc[rows, column]
        if cells_per_class is None:
            cells_per_class, n_squares = fit.cells[rows], fit.squares
            shown = [f"published {label(low, high)}" for low, high in PUBLISHED_CLASSES]
            published = pd.DataFrame({"true minus published": fit.coef.loc[shown, column],
                                      "se": fit.se.loc[shown, column], "cells": fit.cells[shown]})
    return {"values": pd.DataFrame(values), "se": pd.DataFrame(errors), "cells": cells_per_class,
            "squares": n_squares, "published": published}


# ----------------------------------------------------------------------------------------- sizes, profiles

def fit_sizes(measured: np.ndarray, households: float, persons: float) -> tuple[np.ndarray, float]:
    """The measured sizes, each times exp(theta * persons), so that they give the households and the persons."""
    shares = np.maximum(np.asarray(measured, dtype=np.float64), 0.002)
    low, high = -5.0, 5.0
    for _ in range(200):
        theta = (low + high) / 2
        sizes = shares * np.exp(theta * SIZE_PERSONS)
        sizes *= households / sizes.sum()
        if (sizes * SIZE_PERSONS).sum() < persons:
            low = theta
        else:
            high = theta
    if abs((sizes * SIZE_PERSONS).sum() - persons) > 1e-6 * max(1.0, persons):
        raise ValueError(f"no shift of the sizes gives {households:.3f} households and {persons:.3f} persons")
    return sizes, theta


def topic_groups(cells: pd.DataFrame, topic: Topic) -> dict[str, np.ndarray]:
    """Hidden cells (no number in this table) by residents, published totals by size, and the rest."""
    pop, hh = cells[POP].to_numpy(), cells[HH].to_numpy()
    own = cells[topic.total].to_numpy()
    hidden = (pop > 0) & (hh <= 0) & (own <= 0)
    classes = HIDDEN_CLASSES if topic.name == SIZE_TOPIC else COARSE_HIDDEN_CLASSES
    groups = {f"hidden {label(low, high)}": hidden & (pop >= low) & (pop <= high) for low, high in classes}
    for low, high in PUBLISHED_CLASSES:
        groups[f"published {label(low, high)}"] = (own >= low) & (own <= high)
    if topic.total != HH:
        groups["no number"] = (hh > 0) & (own <= 0)
    groups["nothing"] = (pop <= 0) & (own <= 0) & (hh <= 0)
    return groups


def measure_topic(cells: pd.DataFrame, squares: pd.DataFrame, topic: Topic) -> dict:
    """Content of a hidden cell per class of the table, and the profile pooled over the small cells.

    The profile is the pooled content (cells as weights) of the classes up to 15 residents, negative parts
    set to 0 and scaled to 100 %.
    """
    fit = fit_hidden_cells(cells, squares, lambda part: topic_groups(part, topic), topic.categories)
    classes = HIDDEN_CLASSES if topic.name == SIZE_TOPIC else COARSE_HIDDEN_CLASSES
    small = [f"hidden {label(low, high)}" for low, high in classes if high <= PROFILE_MAX_RESIDENTS]
    pooled = fit.coef.loc[small].mul(fit.cells[small], axis=0).sum() / fit.cells[small].sum()
    clipped = pooled.clip(lower=0)
    return {"coef": fit.coef, "se": fit.se, "cells": fit.cells, "squares": fit.squares,
            "profile": 100 * clipped / clipped.sum(), "unclipped_sum": float(pooled.sum()),
            "negative_part": float(pooled[pooled < 0].sum()), "max_se": float(fit.se.loc[small].max().max())}


def buildings_from_dwellings(dwellings_profile: pd.Series) -> np.ndarray:
    """Profile of the buildings by type in percent: each type of the dwellings divided by its dwellings per building.

    The census hides most single buildings, so the buildings of a hidden cell are not measured directly.
    """
    kinds = list(DWELLINGS_PER_BUILDING)
    if len(dwellings_profile) != len(kinds) or not all(
            str(name).startswith(f"{kind}_") for name, kind in zip(dwellings_profile.index, kinds)):
        raise ValueError(f"{DWELLINGS_TOPIC}: the classes {list(dwellings_profile.index)} are not the dwellings "
                         f"by building type {kinds} in this order")
    per_building = {**DWELLINGS_PER_BUILDING, "AndererGebaeudetyp": OTHER_DWELLINGS_PER_BUILDING}
    buildings = dwellings_profile.to_numpy(np.float64) / np.array([per_building[kind] for kind in kinds])
    return 100 * buildings / buildings.sum()


def shifted_sizes(size_fit: dict, totals: dict) -> dict:
    """Household sizes per hidden class (3 to 20 residents), shifted to the households and persons of ``totals``."""
    out = {}
    for low, high in HIDDEN_CLASSES[:-1]:
        name = f"hidden {label(low, high)}"
        households = float(totals["values"].loc[name, "households"])
        persons = float(totals["values"].loc[name, "persons in private households"])
        measured = size_fit["coef"].loc[name].to_numpy()
        sizes, theta = fit_sizes(measured, households, persons)
        out[label(low, high)] = {"measured": measured, "shifted": sizes, "theta": theta,
                                 "households": households, "persons": persons}
    return out


def measure_couples(cells: pd.DataFrame, squares: pd.DataFrame) -> dict:
    """Couples with and without children in hidden cells, by residents."""
    def groups(part):
        pop, hh = part[POP].to_numpy(), part[HH].to_numpy()
        hidden = (pop > 0) & (hh <= 0)
        found = {f"hidden {label(low, high)}": hidden & (pop >= low) & (pop <= high) for low, high in COUPLE_CLASSES}
        for low, high in PUBLISHED_CLASSES:
            found[f"published {label(low, high)}"] = (hh >= low) & (hh <= high)
        found["nothing"] = (pop <= 0) & (hh <= 0)
        return found

    fit = fit_hidden_cells(cells, squares, groups, [COUPLES_WITHOUT_CHILD, COUPLES_WITH_CHILD])
    rows = [f"hidden {label(low, high)}" for low, high in COUPLE_CLASSES]
    table = fit.coef.loc[rows].copy()
    table.columns = ["without children", "with children"]
    table["share without children"] = table["without children"] / table.sum(axis=1)
    pooled = table.iloc[1:, :2].mul(fit.cells[rows].iloc[1:], axis=0).sum()  # 4 to 20 residents
    return {"table": table, "cells": fit.cells[rows], "squares": fit.squares,
            "share_4_to_20": float(pooled["without children"] / pooled.sum())}


def measure_other_buildings(cells: pd.DataFrame, squares: pd.DataFrame) -> dict:
    """Buildings of another type in hidden cells without a building number, and their dwellings."""
    def groups(part):
        pop, hh = part[POP].to_numpy(), part[HH].to_numpy()
        total = part[ALL_BUILDINGS].to_numpy()
        hidden = (pop > 0) & (hh <= 0)
        found = {f"hidden {label(low, high)}": hidden & (pop >= low) & (pop <= high) & (total <= 0)
                 for low, high in OTHER_BUILDING_CLASSES}
        for low, high in OTHER_PUBLISHED_CLASSES:
            found[f"buildings {label(low, high)}"] = (total >= low) & (total <= high)
        found["no buildings"] = (hh > 0) & (total <= 0)
        found["nothing"] = (pop <= 0) & (hh <= 0) & (total <= 0)
        return found

    fit = fit_hidden_cells(cells, squares, groups, [OTHER_BUILDINGS, OTHER_DWELLINGS])
    rows = [f"hidden {label(low, high)}" for low, high in OTHER_BUILDING_CLASSES]
    table = fit.coef.loc[rows].copy()
    table.columns = ["other buildings", "their dwellings"]
    table["dwellings per building"] = table["their dwellings"] / table["other buildings"]
    return {"table": table, "se": fit.se.loc[rows].set_axis(["other buildings", "their dwellings"], axis=1),
            "cells": fit.cells[rows], "squares": fit.squares}


# ------------------------------------------------------------------------------------------------- owners

def prepare_owner_data(cells: pd.DataFrame, squares: pd.DataFrame, ten_km: pd.DataFrame,
                       dash: np.ndarray, listed: np.ndarray) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Squares and cells for the owner regression.

    ``dash``: cells that the raw quote table lists without a number; ``listed``: squares the raw 1 km table lists.
    A square counts if it has 30 to 3,000 residents, is listed, has no cell with 10 or more households beyond
    its dwellings (a home), and has at least 200 households around it in its 10 km square (to know the surroundings).
    Returns the cells of these squares (with ``row``, the square) and the squares (with ``own``, the owners).
    """
    cells = cells.assign(dash=np.asarray(dash, dtype=bool))
    squares = squares.assign(listed=np.asarray(listed, dtype=bool))
    squares["own"] = squares[QUOTE].astype(np.float64) / 100 * squares[HH]
    parents = ten_km.assign(own10=ten_km[QUOTE].astype(np.float64) / 100 * ten_km[HH]).rename(columns={HH: "hh10"})
    squares = squares.merge(parents[["tx", "ty", "own10", "hh10"]], on=["tx", "ty"], how="left")
    rest = squares["hh10"] - squares[HH]
    squares["surroundings"] = ((squares["own10"] - squares["own"]) / rest.where(rest >= MIN_REST_HOUSEHOLDS)).clip(0, 1)
    homes = cells[(cells[HH] - cells[DWELLINGS_A]) >= ODD_CELL_HOUSEHOLDS]
    home_squares = pd.MultiIndex.from_arrays([homes["kx"], homes["ky"]]).unique()
    in_home_square = pd.MultiIndex.from_arrays([squares["kx"], squares["ky"]]).isin(home_squares)
    keep = (~in_home_square & squares["surroundings"].notna() & squares["listed"]
            & (squares[POP] >= MIN_RESIDENTS) & (squares[POP] <= MAX_RESIDENTS))
    squares = squares[keep].reset_index(drop=True)
    linked, row = link_cells(cells, squares)
    linked["row"] = row
    return linked, squares


def full_quote_classes() -> list[tuple[int, int, float]]:
    """(lowest households, highest households, renters taken off) of the rows with 100 %, from the rule."""
    classes, low = [], 3
    for below, renters in rule.HIDDEN_RENTERS:
        classes.append((low, int(below) - 1, renters))
        low = int(below)
    return classes


def mix_rented_classes() -> list[tuple[int, int]]:
    few = int(rule.FEW)
    return [(3, 4), (5, 6), (7, 9), (10, 14), (15, few - 1), (few, OPEN)]


def owner_rule() -> dict[str, float]:
    """The constant that the rule multiplies with the variable of each group, by group name.

    "neither" has none: the rule does not treat rows without households and residents."""
    rule_values = {
        "dash, none rented, 3 households": rule.DASH_THREE,
        f"dash, none rented, 4+: share of min(n, {rule.DASH_MOST:g})": rule.DASH_SHARE,
        "dash, some rented": rule.DASH_SOME_RENTED,
        "dash, nearly all rented": 0.0,
        f"dash {int(rule.FEW)}+": 0.0,
    }
    for low, high, renters in full_quote_classes():
        rule_values[f"100% {low}-{high}"] = -renters
    rule_values["mix, no rented dwelling"] = rule.QUOTE_MORE
    for low, high in mix_rented_classes():
        rule_values[f"mix rented {label(low, high)}"] = 0.0
    rule_values["not listed: share of n"] = rule.NOT_LISTED_SHARE
    rule_values["hidden: share of the expected households"] = rule.NO_COUNT_SHARE
    return rule_values


def owner_groups(cells: pd.DataFrame, expected_households: Mapping[tuple[int, int], float]) -> dict[str, np.ndarray]:
    """The kinds of cells of the owner rule, as the mask times the variable the constant multiplies."""
    n, p, rented = cells[HH].to_numpy(np.float64), cells[POP].to_numpy(np.float64), cells[RENTED].to_numpy(np.float64)
    quote = cells[QUOTE].to_numpy(np.float64)
    q = quote / 100
    dash = cells["dash"].to_numpy()
    hidden = (n <= 0) & (p > 0)
    full = quote >= rule.FULL_QUOTE
    mix = (q > 0) & ~full
    not_listed = (n > 0) & (q <= 0) & ~dash
    nothing = (n <= 0) & (p <= 0)
    small = n < rule.FEW
    lone = dash & (rented <= 0) & small
    some = dash & (rented > 0) & (rented < n - 1) & small
    nearly = dash & (rented >= n - 1) & (rented > 0) & small
    expected = np.zeros(len(cells))
    for (low, high), value in expected_households.items():
        expected += value * (hidden & (p >= low) & (p <= high))
    groups = {
        "dash, none rented, 3 households": (lone & (n < 4)) * 1.0,
        f"dash, none rented, 4+: share of min(n, {rule.DASH_MOST:g})":
            (lone & (n >= 4)) * np.minimum(n, rule.DASH_MOST),
        "dash, some rented": some * 1.0,
        "dash, nearly all rented": nearly * 1.0,
        f"dash {int(rule.FEW)}+": (dash & ~small) * 1.0,
    }
    for low, high, _ in full_quote_classes():
        groups[f"100% {low}-{high}"] = (full & (n >= low) & (n <= high)) * 1.0
    groups["mix, no rented dwelling"] = (mix & (rented <= 0) & small) * 1.0
    for low, high in mix_rented_classes():
        groups[f"mix rented {label(low, high)}"] = (
            mix & ((rented > 0) | ~small) & (n >= low) & (n <= high)) * 1.0
    groups["not listed: share of n"] = not_listed * n
    groups["hidden: share of the expected households"] = hidden * expected
    groups["neither"] = nothing * 1.0
    return groups


def fit_owner_constants(cells: pd.DataFrame, squares: pd.DataFrame,
                        expected_households: Mapping[tuple[int, int], float]) -> dict:
    """Owners per cell by kind of cell: (owners of the square - published owners of its cells) on the kinds."""
    row, n_squares = cells["row"].to_numpy(), len(squares)
    if not n_squares:
        raise ValueError("no square is left for the owners (listed, 30 to 3,000 residents, no home, 10 km context)")
    published = cells[QUOTE].to_numpy(np.float64) / 100 * cells[HH].to_numpy(np.float64)
    shortfall = squares["own"].to_numpy() - np.bincount(row, published, n_squares)
    cells_per_square = np.bincount(row, minlength=n_squares)
    groups = owner_groups(cells, expected_households)
    design = square_sums(row, n_squares, groups)
    coef, se = weighted_fit(design, shortfall, cells_per_square, OWNER_VARIANCE)
    rule_values, rows = owner_rule(), []
    for i, name in enumerate(groups):
        mask = np.asarray(groups[name]) != 0
        rows.append({"name": name, "value": float(coef[i, 0]), "se": float(se[i, 0]), "cells": int(mask.sum()),
                     "sum": float(coef[i, 0] * np.asarray(groups[name], dtype=np.float64).sum()),
                     "rule": rule_values.get(name)})
    return {"constants": rows, "squares": n_squares, "cells": len(cells)}


def expected_households_from(totals: dict) -> dict[tuple[int, int], float]:
    """Households of a hidden cell by residents (3 to 20), as measured and rounded to 3 decimals."""
    return {(low, high): round(float(totals["values"].loc[f"hidden {label(low, high)}", "households"]), 3)
            for low, high in HIDDEN_CLASSES[:-1]}


def measure_owners(merged: Path, quotes: Path, expected_households) -> dict:
    cells = read_level(merged, "100m", [POP, HH, QUOTE, RENTED, DWELLINGS_A])
    squares = read_level(merged, "1km", [POP, HH, QUOTE])
    ten_km = read_level(merged, "10km", [HH, QUOTE])
    raw_cells, raw_squares = raw_quote_table(quotes, "100m"), raw_quote_table(quotes, "1km")
    no_number = ~(pd.to_numeric(raw_cells["value"], errors="coerce") > 0)
    dash = np.isin(cell_key(cells["x"], cells["y"]), cell_key(raw_cells["x"][no_number], raw_cells["y"][no_number]))
    listed_keys = cell_key(raw_squares["x"] // 1000, raw_squares["y"] // 1000)
    listed = np.isin(cell_key(squares["kx"], squares["ky"]), listed_keys)
    linked, kept = prepare_owner_data(cells, squares, ten_km, dash, listed)
    return fit_owner_constants(linked, kept, expected_households)


# ------------------------------------------------------------------------------------------------- the run

def catalog_topics() -> list[Topic]:
    """The tables with a published total and classes, with the columns of the 100 m level (names as in the catalog)."""
    from cleancensus.harmonization import build_topic_specs_for_level
    from cleancensus.topics import build_new_topic_specs

    def strip(column: str) -> str:
        return column.replace("_100m-Gitter", "")

    specs = build_topic_specs_for_level("100m") + build_new_topic_specs("100m", tiers=(1, 2, 3))
    return [Topic(s.name, strip(s.child_row_total_col), [strip(c) for c in s.child_cat_cols])
            for s in specs if "Bevoelkerung" not in s.child_row_total_col]


def read_pair(merged: Path, bases: Sequence[str]) -> tuple[pd.DataFrame, pd.DataFrame]:
    """The same columns of the 100 m and the 1 km table."""
    return read_level(merged, "100m", bases), read_level(merged, "1km", bases)


def run(merged: Path, quotes: Path, topics: Sequence[Topic] | None = None) -> dict:
    """All measurements; returns plain numbers and tables.

    Every measurement reads only its own columns: the 100 m table has more than 500.
    """
    topics = catalog_topics() if topics is None else list(topics)
    started = time.time()
    cells, squares = read_pair(merged, [POP, HH, AVERAGE_SIZE, *dict.fromkeys(
        column for column in UNIVERSES.values() if column not in (HH, POP, PRIVATE_PERSONS))])
    totals = measure_totals(add_private_persons(cells), add_private_persons(squares))
    result = {"totals": totals, "topics": {}, "sizes": None}
    for topic in topics:
        cells, squares = read_pair(merged, [POP, HH, topic.total, *topic.categories])
        result["topics"][topic.name] = measure_topic(cells, squares, topic)
    if SIZE_TOPIC in result["topics"]:
        result["sizes"] = shifted_sizes(result["topics"][SIZE_TOPIC], totals)
    both = {DWELLINGS_TOPIC, BUILDINGS_TOPIC} <= set(result["topics"])
    result["buildings_from_dwellings"] = None
    if both:
        types = [topic for topic in topics if topic.name == BUILDINGS_TOPIC][0].categories
        result["buildings_from_dwellings"] = pd.Series(
            buildings_from_dwellings(result["topics"][DWELLINGS_TOPIC]["profile"]), index=types)
    cells, squares = read_pair(merged, [POP, HH, COUPLES_WITHOUT_CHILD, COUPLES_WITH_CHILD])
    result["couples"] = measure_couples(cells, squares)
    cells, squares = read_pair(merged, [POP, HH, ALL_BUILDINGS, OTHER_BUILDINGS, OTHER_DWELLINGS])
    result["other_buildings"] = measure_other_buildings(cells, squares)
    del cells, squares
    result["owners"] = measure_owners(merged, quotes, expected_households_from(totals))
    result["seconds"] = round(time.time() - started, 1)
    return result


# ------------------------------------------------------------------------------------------------ reporting

def format_report(result: dict) -> str:
    """The measurements as text."""
    totals, lines = result["totals"], []
    table = totals["values"].round(3).join(totals["se"].add_suffix(" se").round(3))
    table["cells"] = totals["cells"].astype(int)
    lines += [f"Content of a hidden cell by published residents, {totals['squares']:,} squares", table.to_string(), ""]
    lines += ["Households of a cell that shows a number, true minus published",
              totals["published"].astype({"cells": int}).round(3).to_string(), ""]
    if result["sizes"]:
        lines.append("Household sizes of a hidden cell (1, 2, 3, 4, 5, 6 and more persons): measured | shifted")
        for name, item in result["sizes"].items():
            lines.append(f"  {name:6s} {np.round(item['measured'], 3)} sum {item['measured'].sum():.3f} | "
                         f"{np.round(item['shifted'], 3)} sum {item['shifted'].sum():.3f} "
                         f"persons {(item['shifted'] * SIZE_PERSONS).sum():.2f} theta {item['theta']:+.2f}")
        lines.append("")
    lines.append("Profiles in percent (hidden cells up to 15 residents, negative parts 0)")
    for name, item in result["topics"].items():
        lines.append(f"  {name}: " + ", ".join(f"{value:.1f}" for value in item["profile"]) +
                     f"   (unclipped sum {item['unclipped_sum']:.3f}, negative part {item['negative_part']:.3f}, "
                     f"se at most {item['max_se']:.3f})")
    if result["buildings_from_dwellings"] is not None:
        lines.append(f"  {BUILDINGS_TOPIC}, derived from {DWELLINGS_TOPIC} (dwellings per building as in the rule, "
                     f"{OTHER_DWELLINGS_PER_BUILDING} for another type): "
                     + ", ".join(f"{value:.1f}" for value in result["buildings_from_dwellings"]))
        lines.append(f"  The direct measurement of {BUILDINGS_TOPIC} above is not used: the census hides most "
                     f"single buildings.")
    lines += ["", "Couples in hidden cells", result["couples"]["table"].round(3).to_string(),
              f"4 to 20 residents, share without children {result['couples']['share_4_to_20']:.3f}", ""]
    other = result["other_buildings"]
    lines += ["Buildings of another type in hidden cells (per cell)", other["table"].round(4).to_string(), ""]
    owners = result["owners"]
    lines.append(f"Owners per cell by kind of cell, {owners['squares']:,} squares, {owners['cells']:,} cells "
                 f"(rule: the constant that the rule in expected_owners.py uses)")
    for item in owners["constants"]:
        used = "" if item["rule"] is None else f"rule {item['rule']:+.2f}"
        lines.append(f"  {item['name']:46s} {item['value']:+7.3f} +- {item['se']:.3f}   "
                     f"cells {item['cells']:9,d}   sum {item['sum']:+11,.0f}   {used}")
    lines.append(f"\nmeasured in {result['seconds']} s")
    return "\n".join(lines)


def to_json_value(value):
    """Plain JSON: tables as dicts, arrays as lists, NaN and infinity as null."""
    if isinstance(value, pd.DataFrame):
        return {str(i): to_json_value(row) for i, row in value.to_dict(orient="index").items()}
    if isinstance(value, pd.Series):
        return {str(i): to_json_value(v) for i, v in value.items()}
    if isinstance(value, np.ndarray):
        return [to_json_value(v) for v in value.tolist()]
    if isinstance(value, Mapping):
        return {str(k): to_json_value(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [to_json_value(v) for v in value]
    if isinstance(value, (np.floating, float)):
        return float(value) if math.isfinite(value) else None
    if isinstance(value, np.integer):
        return int(value)
    return value


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    parser.add_argument("--merged", type=Path, required=True,
                        help="folder with the merged tables 01_merge_<level>.parquet")
    parser.add_argument("--quotes", type=Path, required=True,
                        help="raw owner-quote folder, <level>/owner_occupier_0.parquet")
    parser.add_argument("--out", type=Path, default=None, help="write the numbers as JSON to this file")
    args = parser.parse_args(argv)
    result = run(args.merged, args.quotes)
    print(format_report(result), flush=True)
    if args.out is not None:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(to_json_value(result), indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
