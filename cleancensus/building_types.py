"""Buildings by type: fill hidden numbers from the dwellings of the same row, before the fit.

A block of flats is one building and disappears from the published table; its dwellings stay visible.
Rule, reasons and numbers: docs/METHOD.md, section 3.
"""
from __future__ import annotations

from typing import Iterable

import numpy as np
import pandas as pd

from cleancensus.logsetup import get_logger

log = get_logger("building_types")

# From the 10 km table for Germany, where almost nothing is hidden.
DWELLINGS_PER_BUILDING = {"FreiEFH": 1.0, "EFH_DHH": 1.0, "EFH_Reihenhaus": 1.0,
                          "Freist_ZFH": 2.0, "ZFH_DHH": 2.0, "ZFH_Reihenhaus": 2.0,
                          "MFH_3bis6Wohnungen": 4.04, "MFH_7bis12Wohnungen": 8.75,
                          "MFH_13undmehrWohnungen": 22.0, "AndererGebaeudetyp": 2.79}
MAX_HIDDEN = 2.0            # buildings of a row without a published total: in truth 1.7 on average
_AT_LEAST_ONE = np.array([kind.startswith("MFH_") or kind == "AndererGebaeudetyp" for kind in DWELLINGS_PER_BUILDING])


def total_column(level: str) -> str:
    return f"Insgesamt_Gebaeude_Geb_Gebaeudetyp_Groesse_{level}-Gitter"


def dwelling_columns(level: str) -> list[str]:
    return [f"{kind}_Wohnung_Gebaeudetyp_Groesse_{level}-Gitter" for kind in DWELLINGS_PER_BUILDING]


def check_dwellings(columns: Iterable[str], level: str, path) -> None:
    """Refuse a table without the dwellings by type, or with fitted ones in place of the published.

    After a fit nearly every cell has a trace of every type, and each trace would become a building.
    The ``_adj`` totals show it: only the extend stages write them.
    """
    present = set(columns)
    off = "[harmonize] building_types_from_dwellings = false fits the buildings by type without them"
    for column in dwelling_columns(level):
        if column not in present:
            raise ValueError(f"{path}: missing column {column!r}. The hidden numbers of buildings by type are "
                             f"estimated from the published dwellings by type; {off}")
    for total in (f"Insgesamt_Wohnungen_Wohnung_Gebaeudetyp_Groesse_{level}-Gitter", total_column(level)):
        if f"{total}_adj" in present:
            raise ValueError(f"{path} is the output of an earlier run (it has {total}_adj). The hidden numbers of "
                             f"buildings by type are estimated from the published dwellings by type, not from "
                             f"fitted ones. Use the tables from before that run; {off}")


def _counts(df: pd.DataFrame, columns: list[str]) -> np.ndarray:
    return df[columns].apply(pd.to_numeric, errors="coerce").fillna(0.0).to_numpy(float)


def fill_from_dwellings(df: pd.DataFrame, level: str) -> pd.DataFrame:
    """The ten building types and their total ("1km" or "100m"), hidden numbers estimated from the dwellings.

    A type is filled where it has dwellings but no building, the total where it is not published.
    Published numbers are returned as they are; missing values count as 0. ``df`` stays unchanged.
    """
    types = [f"{kind}_Geb_Gebaeudetyp_Groesse_{level}-Gitter" for kind in DWELLINGS_PER_BUILDING]
    buildings, dwellings = _counts(df, types), _counts(df, dwelling_columns(level))
    total = _counts(df, [total_column(level)])[:, 0]

    estimate = dwellings / np.array([*DWELLINGS_PER_BUILDING.values()])
    estimate = np.where(_AT_LEAST_ONE & (dwellings > 0), np.maximum(estimate, 1.0), estimate)
    hidden = (buildings <= 0) & (dwellings > 0)
    all_types = estimate.sum(axis=1)
    no_total = (total <= 0) & (all_types > 0)

    log.info(f"buildings by type, {level}: of {len(df):,} rows {int(hidden.any(axis=1).sum()):,} get types and "
             f"{int(no_total.sum()):,} a total from their dwellings")
    filled = pd.DataFrame(np.where(hidden, estimate, buildings), index=df.index, columns=types)
    filled[total_column(level)] = np.where(no_total, all_types.clip(1.0, MAX_HIDDEN), total)
    return filled
