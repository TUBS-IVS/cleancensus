"""Residents who live outside private households (homes, dormitories), from published numbers of the same cell.

Rule, reasons and numbers: docs/METHOD.md, "Residents outside private households".
"""
from __future__ import annotations

from typing import Iterable

import numpy as np
import pandas as pd

from cleancensus.harmonization import number_matrix
from cleancensus.logsetup import get_logger
from cleancensus.plausibility import HH_RAW, POP

log = get_logger("residents_outside")

COLUMN = "Pers_ausserhalb_HH_100m-Gitter"
RESIDENTS = "Einwohner_Bevoelkerungszahl_100m-Gitter"
AVERAGE_SIZE = "DurchschnHHGroesse_Durchschn_Haushaltsgroesse_100m-Gitter"
NEEDED = (RESIDENTS, AVERAGE_SIZE)      # besides the published households and the adjusted residents

# Constants of the rule (docs/METHOD.md, "Residents outside private households").
MIN_RESIDENTS = 10      # with households: smaller cells have none outside
MIN_GAP = 6             # with households: residents beyond the households' size count from this gap
NOBODY_OUTSIDE_UP_TO = 15       # without households: up to this many residents none live outside
ALL_OUTSIDE_ABOVE = 20          # without households: above this many residents all live outside
IN_HOUSEHOLDS_BETWEEN = 8.5     # in between: so many of the residents live in private households, on average


def check_columns(columns: Iterable[str], path) -> None:
    """Refuse a table without the published residents or average household size."""
    present = set(columns)
    for column in NEEDED:
        if column not in present:
            raise ValueError(f"{path}: missing column {column!r}. Residents outside private households are the "
                             f"difference to the households of the cell and need it; "
                             f"[harmonize] residents_outside_households = false leaves the column out")


def residents_outside_households(df: pd.DataFrame) -> np.ndarray:
    """The column for every row of ``df`` as float32. Missing numbers count as 0."""
    people, average, households, adjusted = number_matrix(df, [RESIDENTS, AVERAGE_SIZE, HH_RAW, POP]).T
    average = np.round(average, 2)      # published with two decimals
    gap = people - np.rint(average * households)
    with_households = np.where((people >= MIN_RESIDENTS) & (average > 0) & (gap >= MIN_GAP), gap, 0.0)
    without = np.where(people > ALL_OUTSIDE_ABOVE, people,
                       np.where(people > NOBODY_OUTSIDE_UP_TO, people - IN_HOUSEHOLDS_BETWEEN, 0.0))
    outside = np.where(households > 0, with_households, without)
    value = np.minimum(outside, adjusted).astype(np.float32)
    asked, limited = (households > 0) & (people >= MIN_RESIDENTS), outside > adjusted
    log.info(f"{int((asked & (average <= 0)).sum()):,} of {int(asked.sum()):,} cells with households and at least "
             f"{MIN_RESIDENTS} residents have no published average size and count as 0 residents outside")
    log.info(f"{int(limited.sum()):,} of {int((outside > 0).sum()):,} cells are limited to their adjusted residents, "
             f"which takes away {float((outside - adjusted)[limited].sum()):,.0f} residents")
    log.info(f"{int((value > 0).sum()):,} cells with {float(value.sum(dtype=np.float64)):,.0f} residents "
             f"outside private households")
    return value
