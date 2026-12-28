"""Published 100 m household size counts eligible as AB90 anchors."""

from io import BufferedReader, BytesIO
from itertools import batched
from pathlib import Path
from zipfile import ZipFile

import numpy as np
import pandas as pd

from cleancensus import destatis_csv
from cleancensus.hidden_cells import residents_column
from cleancensus.household_feasibility import CELL, SIZES, _check_keys
from cleancensus.plausibility import HH_RAW, SIZE_COLS

_ZIP = "Zensus2022_Groesse_des_privaten_Haushalts_in_Gitterzellen.zip"
_CSV = destatis_csv.DESTATIS_TOTALS_ONLY[_ZIP]["csv_names"]["100m"]
_SUFFIX = destatis_csv.build_col_name("", _CSV)
_COUNTS = [name.removesuffix(_SUFFIX) for name in [HH_RAW, *SIZE_COLS]]
_BATCH_SIZE = 16_384


def _published(ids, destatis_dir):
    """Filter the national CSV by grid ID before parsing the numeric columns."""
    path = destatis_dir / _ZIP
    member = destatis_csv._member_named(path, _CSV)
    wanted = {key.encode() for key in ids}
    with ZipFile(path) as archive, BufferedReader(archive.open(member), 1 << 20) as stream:
        header = stream.readline()
        if header.decode("utf-8-sig").partition(";")[0] != CELL:
            raise ValueError(f"Expected {CELL} first in {member}")
        rows = (line for line in stream if line.partition(b";")[0] in wanted)
        for batch in batched(rows, _BATCH_SIZE):
            frame = pd.read_csv(
                BytesIO(header + b"".join(batch)), sep=";", usecols=[CELL, *_COUNTS],
                dtype={CELL: str, **dict.fromkeys(_COUNTS, float)},
                na_values=[destatis_csv._SUPPRESSED, ""], keep_default_na=False,
            )
            _check_keys(frame, CELL)
            counts = frame[_COUNTS].to_numpy()
            if (counts < 0).any() or np.isinf(counts).any():
                raise ValueError(f"Expected finite nonnegative household counts in {member}")
            yield ids.get_indexer(frame[CELL]), counts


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
    for at, counts in _published(ids, destatis_dir):
        if seen[at].any():
            raise ValueError(f"Duplicate {CELL} in {_CSV}")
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
