"""Linked household tables of a cell: their categories, shared groups and limits."""

import numpy as np
import pandas as pd

from cleancensus.harmonization import build_topic_specs_for_level
from cleancensus.tenure import HH_ADJ_100
from cleancensus.topics import build_new_topic_specs


_CELL = "GITTER_ID_100m"
_GROUP = "GITTER_ID_1km"
_SPECS = {s.name: s for s in build_topic_specs_for_level("100m") + build_new_topic_specs("100m")}
_SIZE, _LIFE, _FAMILY, _STATUS = _TOPICS = [
    _SPECS[name] for name in ("Haushaltsgroesse", "Lebensform", "HH_Familientyp", "HH_Seniorenstatus")
]
_CATEGORIES = [c for s in _TOPICS for c in s.child_cat_cols]
_COUNT = len(_CATEGORIES)
_k = np.arange(1, 7)  # fewest persons of each household size
_POP = "POP_TOTAL_100m_adj"
_AGES = [f"AGE_{i}" for i in range(101)]

# Unit rows in the catalog order encode the linear rules for one cell.
_size, _life, _family, _status = np.split(np.eye(_COUNT), [6, 13, 18])
_EQUAL = np.array([
    _size.sum(axis=0), _life.sum(axis=0), _family.sum(axis=0), _status.sum(axis=0),
    _size[0] - _life[0],
    _size[0] - _family[0],
    _life[-1] - _family[-1],
    _life[4] + _life[5] - _family[3],
    _life[1:4].sum(axis=0) - _family[1] - _family[2],
])
_UPPER = np.array([
    _family[2] - _size[2:].sum(axis=0),
    _status[1] - _size[1:].sum(axis=0),
])


def share_singles(cells: pd.DataFrame) -> pd.DataFrame:
    """Rescale non-singles, using joined parent values or complete sibling totals."""
    result = cells.copy()
    singles = cells[_SIZE.child_cat_cols[0]].to_numpy(dtype=float)
    counts = cells[HH_ADJ_100].to_numpy(dtype=float)
    invalid = (~np.isfinite(counts) | ~np.isfinite(singles) | (counts < 0) | (singles < 0)
               | ((singles > counts) & ~np.isclose(singles, counts, atol=1e-5, rtol=1e-6)))
    if invalid.any():
        raise ValueError(f"{cells.loc[invalid, _GROUP].iloc[0]}: invalid household or single count")
    remaining = np.maximum(0, counts - singles)
    for spec in (_LIFE, _FAMILY):
        first, *others = spec.child_cat_cols
        weights = cells[others].astype(float)
        missing = weights.eq(0).all(axis=1) & (remaining > 0)
        if missing.any():
            parent_cols = spec.parent_cat_cols[1:]
            if all(c in cells for c in parent_cols):
                totals = cells[parent_cols]
            else:
                totals = weights.groupby(cells[_GROUP]).transform("sum")
            weights.loc[missing] = totals.loc[missing].to_numpy(dtype=float)
        invalid = (~np.isfinite(weights) | (weights < 0)).any(axis=1)
        if invalid.any():
            group = cells.loc[invalid, _GROUP].iloc[0]
            raise ValueError(f"{group}: expected finite nonnegative weights for {spec.name}")
        total = weights.sum(axis=1)
        unresolved = missing & (total == 0)
        if unresolved.any():
            group = cells.loc[unresolved, _GROUP].iloc[0]
            raise ValueError(f"{group}: no non-single signal for {spec.name}")
        result[first] = singles
        result[others] = weights.div(total.replace(0, 1), axis=0).mul(remaining, axis=0)
        result[spec.child_row_total_col + "_adj"] = cells[HH_ADJ_100]
    return result


def _available(cells, group):
    """Residents under 65 and from 65 on per cell, checked against the residents of the cell."""
    missing = [c for c in [*_AGES, _POP] if c not in cells]
    if missing:
        raise ValueError(f"{group}: missing age or population column {missing[0]}")
    ages = cells[_AGES].to_numpy(dtype=float)
    population = cells[_POP].to_numpy(dtype=float)
    if (not np.isfinite(ages).all() or (ages < 0).any()
            or not np.isfinite(population).all() or (population < 0).any()
            or not np.allclose(ages.sum(axis=1), population, atol=1e-5, rtol=1e-6)):
        raise ValueError(f"{group}: invalid ages or mismatch with {_POP}")
    return np.column_stack([ages[:, :65].sum(axis=1), ages[:, 65:].sum(axis=1)])
