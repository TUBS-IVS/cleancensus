"""Residents who live outside private households (homes, dormitories), from published numbers of the same cell.

Rule, reasons and numbers: docs/METHOD.md, "Residents outside private households".
"""
from __future__ import annotations

from typing import Iterable

import numpy as np
import pandas as pd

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
FREE_WITHOUT_HOUSEHOLDS = 15    # without households: up to this many residents there are none
HOME_SIZE_WITHOUT_HOUSEHOLDS = 20   # without households: up to here the residents count less 8.5, above all
HOME_SHARE_OFFSET = 8.5


def check_columns(columns: Iterable[str], path) -> None:
    """Refuse a table without the published residents or average household size."""
    present = set(columns)
    for column in NEEDED:
        if column not in present:
            raise ValueError(f"{path}: missing column {column!r}. Residents outside private households are the "
                             f"difference to the households of the cell and need it; "
                             f"[harmonize] residents_outside_households = false leaves the column out")


def _numbers(df: pd.DataFrame, column: str) -> np.ndarray:
    return np.nan_to_num(pd.to_numeric(df[column], errors="coerce").to_numpy(dtype=np.float64, na_value=np.nan),
                         nan=0.0, posinf=0.0, neginf=0.0)


def residents_outside_households(df: pd.DataFrame) -> np.ndarray:
    """The column for every row of ``df`` as float32. Missing numbers count as 0."""
    people, average = _numbers(df, RESIDENTS), np.round(_numbers(df, AVERAGE_SIZE), 2)   # published with two decimals
    households, adjusted = _numbers(df, HH_RAW), _numbers(df, POP)
    gap = people - np.rint(average * households)
    with_households = np.where((people >= MIN_RESIDENTS) & (average > 0) & (gap >= MIN_GAP), gap, 0.0)
    without = np.where(people > HOME_SIZE_WITHOUT_HOUSEHOLDS, people,
                       np.where(people > FREE_WITHOUT_HOUSEHOLDS, people - HOME_SHARE_OFFSET, 0.0))
    value = np.minimum(np.where(households > 0, with_households, without), adjusted).astype(np.float32)
    log.info(f"{int((value > 0).sum()):,} cells with {float(value.sum(dtype=np.float64)):,.0f} residents "
             f"outside private households")
    return value
