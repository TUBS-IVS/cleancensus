"""Published 100 m counts: the household tables (AB90 anchors and every numeric entry) and the eleven age groups."""

from io import BufferedReader, BytesIO
from itertools import batched
from pathlib import Path
from zipfile import ZipFile

import numpy as np
import pandas as pd

from cleancensus import destatis_csv, households
from cleancensus.hidden_cells import residents_column
from cleancensus.household_feasibility import CELL, SIZES, _check_keys
from cleancensus.plausibility import HH_RAW, SIZE_COLS

_ZIP = "Zensus2022_Groesse_des_privaten_Haushalts_in_Gitterzellen.zip"
_CSV = destatis_csv.DESTATIS_TOTALS_ONLY[_ZIP]["csv_names"]["100m"]
_SUFFIX = destatis_csv.build_col_name("", _CSV)
_COUNTS = [name.removesuffix(_SUFFIX) for name in [HH_RAW, *SIZE_COLS]]
_BATCH_SIZE = 16_384
_ARCHIVES = (
    _ZIP,
    "Typ_des_privaren_Haushalts_Lebensform.zip",
    "Typ_des_privaten_Haushalts_Familien.zip",
    "Seniorenstatus_eines_privaten_Haushalts.zip",
)
_REGISTRY = destatis_csv.DESTATIS_TABLES | destatis_csv.DESTATIS_TOTALS_ONLY


def _table(archive, categories):
    """The archive, its 100 m file name and the raw column of each category."""
    csv_name = _REGISTRY[archive]["csv_names"]["100m"].rsplit("/", 1)[-1]
    suffix = destatis_csv.build_col_name("", csv_name)
    if not all(name.endswith(suffix) for name in categories):
        raise ValueError(f"Household categories do not belong to {csv_name}")
    return archive, csv_name, [name.removesuffix(suffix) for name in categories]


# In the order of households._CATEGORIES.
_TABLES = [_table(archive, spec.child_cat_cols) for archive, spec in zip(_ARCHIVES, households._TOPICS, strict=True)]


def _published(ids, destatis_dir, archive_name, csv_name, columns):
    """Filter the national CSV by grid ID before parsing the numeric columns."""
    path = destatis_dir / archive_name
    member = destatis_csv._member_named(path, csv_name)
    wanted = {key.encode() for key in ids}
    seen = np.zeros(len(ids), dtype=bool)
    with ZipFile(path) as archive, BufferedReader(archive.open(member), 1 << 20) as stream:
        header = stream.readline()
        key = header.decode("utf-8-sig").partition(";")[0]
        if key.upper() != CELL.upper():  # some archives write GITTER_ID_100M
            raise ValueError(f"Expected {CELL} first in {member}")
        rows = (line for line in stream if line.partition(b";")[0] in wanted)
        for batch in batched(rows, _BATCH_SIZE):
            frame = pd.read_csv(
                BytesIO(header + b"".join(batch)), sep=";", usecols=[key, *columns],
                dtype={key: str, **dict.fromkeys(columns, float)},
                na_values=[destatis_csv._SUPPRESSED, ""], keep_default_na=False,
            ).rename(columns={key: CELL})
            _check_keys(frame, CELL)
            counts = frame[columns].to_numpy()
            if (counts < 0).any() or np.isinf(counts).any():
                raise ValueError(f"Expected finite nonnegative counts in {member}")
            at = ids.get_indexer(frame[CELL])
            if seen[at].any():
                raise ValueError(f"Duplicate {CELL} in {csv_name}")
            seen[at] = True
            yield at, counts


def _numbers(cells, destatis_dir, archive_name, csv_name, columns):
    """Every published number of one table in input order, NaN where there is none."""
    _check_keys(cells, CELL)
    ids = pd.Index(cells[CELL])
    values = np.full((len(ids), len(columns)), np.nan)
    for at, counts in _published(ids, destatis_dir, archive_name, csv_name, columns):
        values[at] = counts
    return values


def load_sizes(cells: pd.DataFrame, destatis_dir: Path) -> np.ndarray:
    """Return every number of the size table for sizes 1 to 6+ as float64 in input order.

    NaN stands for a dash, an empty field or a cell without a row. No plausibility selection.
    """
    return _numbers(cells, destatis_dir, _ZIP, _CSV, _COUNTS)[:, 1:]


def load_published(cells: pd.DataFrame, destatis_dir: Path) -> np.ndarray:
    """Return where the published table of a category states a number above zero.

    One row per cell in input order, one column per entry of households._CATEGORIES.
    """
    return np.hstack([_numbers(cells, destatis_dir, *table) > 0 for table in _TABLES])


def load_anchors(cells: pd.DataFrame, destatis_dir: Path) -> np.ndarray:
    """Return float64 counts for sizes 1 to 6+ in input order, NaN where ineligible.

    Only numeric entries in the original CSV are anchors. A dash contributes
    nothing to the two sums but stays unknown, unlike an explicit zero.
    """
    _check_keys(cells, CELL)
    ids = pd.Index(cells[CELL])
    pop = cells[residents_column("100m")].to_numpy(dtype=float, na_value=np.nan)
    hh = cells[HH_RAW].to_numpy(dtype=float, na_value=np.nan)
    anchors = np.full((len(ids), len(SIZES)), np.nan)
    seen = np.zeros(len(ids), dtype=bool)
    for at, counts in _published(ids, destatis_dir, _ZIP, _CSV, _COUNTS):
        seen[at] = True
        residents, households = pop[at], hh[at]
        mismatch = ~np.isnan(households) & (np.nan_to_num(counts[:, 0]) != households)
        if mismatch.any():
            raise ValueError(f"Household totals differ for {ids[at[mismatch][0]]} in {_CSV} and {HH_RAW}")
        sizes = counts[:, 1:]
        reported = np.nan_to_num(sizes)
        plausible = (
            np.isfinite(residents) & (residents > 0) & (households > 0)
            & (np.abs(reported.sum(axis=1) - households) < 1e-4)
            & (reported @ SIZES - residents < 1e-4)
        )
        anchors[at[plausible]] = sizes[plausible]
    missing = (hh > 0) & ~seen
    if missing.any():
        raise ValueError(f"Missing published household totals for {ids[missing][0]} in {_CSV}")
    return anchors


_AGE_ARCHIVE, = destatis_csv.DESTATIS_FINE_AGES
_AGE_GROUPS = destatis_csv.DESTATIS_FINE_AGES[_AGE_ARCHIVE]["data_cols"]
_AGE_CSV = destatis_csv.DESTATIS_FINE_AGES[_AGE_ARCHIVE]["csv_names"]["1km"].replace("_1km-", "_100m-")


def load_fine_ages(cells: pd.DataFrame, destatis_dir: Path) -> np.ndarray:
    """Return the published numbers of the eleven age groups, NaN for a dash or a cell without a row.

    The table repeats the residents. Another number than in the population table means another set of cells.
    """
    table = _numbers(cells[[CELL]], destatis_dir, _AGE_ARCHIVE, _AGE_CSV, ["Insgesamt_Bevoelkerung", *_AGE_GROUPS])
    residents = cells[residents_column("100m")].to_numpy(dtype=float, na_value=np.nan)
    differs = np.nan_to_num(table[:, 0]) != np.nan_to_num(residents)
    if differs.any():
        raise ValueError(f"Residents differ in {differs.sum()} cells between {_AGE_CSV} and the population table, "
                         f"first in {cells[CELL].iloc[int(np.argmax(differs))]}")
    return table[:, 1:]
