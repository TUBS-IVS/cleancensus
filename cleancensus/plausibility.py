"""Cells whose household tables cannot be read at face value.

Two facts about a 100 m cell that the harmonized numbers alone do not show:

* The census publishes no household count below 3; such a cell is missing from the household
  tables. With up to 20 residents its harmonized count is the number expected for them
  (docs/METHOD.md, "Inhabited cells without published households"). With more residents, or with
  ``fill_hidden_cells = false``, it is 0, or an equal share of its 1 km square if no cell of the
  square has any count. ``household_count_unpublished`` flags the cells that have residents, so
  that none of these values is taken for a published one.
* Persons and household sizes are harmonized separately. ``person_household_conflicts`` lists
  the cells where the two contradict each other. The published counts are perturbed, so many
  small contradictions are expected: the list is a report, not a failed check.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from cleancensus import names
from cleancensus.atomic import replacing
from cleancensus.config import DenoiseConfig
from cleancensus.harmonization import build_topic_specs_for_level
from cleancensus.logsetup import get_logger

log = get_logger("sanity")

_SIZE = next(s for s in build_topic_specs_for_level("100m") if s.name == "Haushaltsgroesse")
SIZE_COLS = _SIZE.child_cat_cols            # 1, 2, 3, 4, 5, 6 and more persons
HH_RAW = _SIZE.child_row_total_col          # as published
HH_ADJ = HH_RAW + "_adj"
POP = "POP_TOTAL_100m_adj"
UNPUBLISHED = "hh_count_unpublished_100m-Gitter"
TOLERANCE = 0.5                             # persons, as in the other sanity checks


def household_count_unpublished(cells: pd.DataFrame) -> pd.Series:
    """True for cells with residents but without a published household count.

    Mostly cells with one or two households. In cells with many residents it is more likely
    that nobody lives in a private household (institutions); the census does not tell.
    """
    return (cells[POP] > 0) & ~(cells[HH_RAW] > 0)


def person_household_conflicts(cells: pd.DataFrame) -> pd.DataFrame:
    """The cells whose number of persons does not fit their households by size.

    ``missing_persons``: the household sizes need more persons than the cell has.
    ``surplus_persons``: the cell has more persons than its household sizes hold. Only cells
    with less than half a household of 6 and more persons have such an upper limit. Residents outside
    private households also count here. So do all residents of a cell with a published count
    that the scaling set to 0, because its 1 km square has no published count. Cells without
    any household count are left out, see ``household_count_unpublished``.
    """
    sizes = cells[SIZE_COLS].to_numpy(dtype=float)
    persons = cells[POP].to_numpy(dtype=float)
    households = cells[HH_ADJ].to_numpy(dtype=float)
    published = cells[HH_RAW].fillna(0).to_numpy(dtype=float)
    needed = sizes @ np.arange(1, len(SIZE_COLS) + 1)
    # The harmonization leaves traces of large households in most cells.
    limited = (sizes[:, -1] < 0.5) & ((households > 0) | (published > 0))
    result = cells[["GITTER_ID_100m", "GITTER_ID_1km"]].assign(
        persons=persons, households_published=published, households=households,
        persons_needed=needed,
        missing_persons=np.maximum(0, needed - persons),
        surplus_persons=np.where(limited, np.maximum(0, persons - needed), 0))
    return result[result[["missing_persons", "surplus_persons"]].max(axis=1) > TOLERANCE]


def report_person_household_conflicts(cfg) -> None:
    """Log the conflicts of a run and write the cells next to its output files.

    The subset output does not carry the columns. They are read from the input of the extend
    stages then, which do not change them. With denoising all tags share that input: if it
    holds the values of another config, no report is written.
    """
    subset = cfg.mode == "subset"
    path = cfg.outputs_dir / names.conflicts(cfg.version_tag, subset=subset)
    if subset and getattr(cfg, "denoise", DenoiseConfig()).enabled:
        from cleancensus.denoise_stage import denoise_mismatch
        reason = denoise_mismatch(cfg)
        if reason:
            log.warning(f"{path.name} is not written, an existing one stays as it is: {reason}")
            return
    cells = pd.read_parquet(
        cfg.resolved_path_100 if subset else cfg.out_100,
        columns=["GITTER_ID_100m", "GITTER_ID_1km", POP, HH_RAW, HH_ADJ, *SIZE_COLS]).fillna(0)
    if subset:
        ids = pd.read_parquet(cfg.out_100.with_name(cfg.out_100.stem + "_SUBSET.parquet"),
                              columns=["GITTER_ID_1km"])["GITTER_ID_1km"]
        cells = cells[cells["GITTER_ID_1km"].astype(str).str.strip().isin(set(ids))]
    found = person_household_conflicts(cells)
    inhabited = int(((cells[HH_ADJ] > 0) | (cells[HH_RAW] > 0)).sum())
    for column, text in (("missing_persons", "household sizes need more persons"),
                         ("surplus_persons", "more persons than household sizes hold")):
        values = found[column]
        log.info(f"[INFO] {text}: {int((values > TOLERANCE).sum()):,} of {inhabited:,} cells "
                 f"with households ({values.sum():,.0f} persons), "
                 f"{int((values > 5).sum()):,} by more than 5 persons")
    lost = found[(found["households_published"] > 0) & (found["households"] == 0)]
    log.info(f"[INFO] published households set to 0 by the scaling: {len(lost):,} cells "
             f"({lost['persons'].sum():,.0f} persons)")
    with replacing(path) as tmp:
        found.to_parquet(tmp, index=False)
    log.info(f"wrote {path} ({len(found):,} cells)")
