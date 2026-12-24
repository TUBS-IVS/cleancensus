"""Inhabited cells without a published household count: the contents expected for their residents.

Households, dwellings, buildings and families of such a cell come from fixed tables by published
residents, the classes of each table from fixed profiles. Rule, reasons and numbers:
docs/METHOD.md, "Inhabited cells without published households".
"""
from __future__ import annotations

from dataclasses import replace
from typing import Iterable

import numpy as np
import pandas as pd
import pyarrow.parquet as pq

from cleancensus.harmonization import TopicSpec, number_matrix
from cleancensus.logsetup import get_logger

log = get_logger("hidden_cells")

MAX_RESIDENTS = 20      # above it the cells are homes, which stay as they are
OWN_WEIGHT = 0.999      # weight of the filled values in the fit; the usual 0.4 would bring back the mix of the square
# Resident classes 3, 4, 5, 6, 7-8, 9-10, 11-12, 13-15, 16-20; 1 and 2 never occur and count as 3.
_EDGES = (4, 5, 6, 7, 9, 11, 13, 16)

# Totals per cell by resident class (docs/METHOD.md, "Inhabited cells without published households").
TOTALS: dict[str, tuple[float, ...]] = {
    "households": (1.160, 1.301, 1.452, 1.624, 1.914, 2.304, 2.677, 2.657, 1.594),
    "families": (0.892, 0.971, 1.051, 1.126, 1.243, 1.383, 1.497, 1.129, 0.221),
    "dwellings_a": (1.108, 1.208, 1.350, 1.495, 1.735, 2.078, 2.353, 2.259, 1.504),      # rooms, floor area
    "dwellings_b": (1.211, 1.312, 1.456, 1.640, 1.876, 2.204, 2.557, 2.462, 1.836),      # energy source, type, heating
    "buildings": (1.160, 1.211, 1.277, 1.441, 1.606, 1.894, 2.194, 1.997, 1.424),
}

# Households by size (1, 2, 3, 4, 5, 6 and more persons) per resident class; scaled to the households of the cell.
SIZES: tuple[tuple[float, ...], ...] = (
    (0.165, 0.567, 0.289, 0.096, 0.034, 0.009),
    (0.203, 0.241, 0.303, 0.427, 0.082, 0.045),
    (0.256, 0.281, 0.248, 0.278, 0.307, 0.083),
    (0.260, 0.347, 0.214, 0.385, 0.146, 0.272),
    (0.271, 0.432, 0.290, 0.406, 0.241, 0.276),
    (0.304, 0.506, 0.392, 0.450, 0.294, 0.358),
    (0.236, 0.526, 0.474, 0.621, 0.402, 0.418),
    (0.159, 0.388, 0.385, 0.743, 0.394, 0.589),
    (0.049, 0.065, 0.093, 0.197, 0.280, 0.909),
)

# Class profiles in percent, in the order of the catalog; scaled to the total of the cell.
# Lebensform has no single-person households: they come from the size table.
PROFILES: dict[str, tuple[float, ...]] = {
    "Lebensform": (61.2, 0.1, 7.8, 6.3, 2.2, 2.7),
    "HH_Seniorenstatus": (19.8, 21.3, 58.9),
    "Raeume": (0.2, 1.4, 6.3, 14.5, 20.2, 19.6, 37.7),
    "Wohnflaeche": (0, 0, 0, 0, 1.2, 2.1, 4.0, 4.4, 6.9, 4.9, 12.0, 6.7, 7.6, 8.9, 7.0, 3.6, 30.7),
    "Energietraeger": (31.4, 36.4, 18.8, 0.2, 5.3, 2.8, 0.7, 3.3, 1.1),
    "Whg_Gebaeudetyp": (72.3, 2.7, 0.7, 11.5, 0.4, 0.1, 0.8, 0, 0, 11.5),
    "Whg_Heizungsart": (3.4, 1.7, 1.0, 85.7, 7.0, 1.2),
    "Heizungsart": (2.7, 1.4, 1.0, 85.1, 8.2, 1.5),
    "Geb_Gebaeudetyp": (78.3, 2.9, 0.8, 6.2, 0.2, 0.1, 0.2, 0, 0, 11.3),
    "Geb_AnzahlWohnungen": (87.9, 12.1, 0, 0, 0),
    "Geb_Baujahr": (19.9, 13.2, 29.4, 10.0, 11.6, 8.3, 6.0, 1.6),
    "Geb_Energietraeger": (30.4, 35.7, 18.7, 0.3, 6.3, 3.5, 1.0, 2.6, 1.6),
    "Fam_Groesse": (41.9, 25.9, 22.6, 7.8, 1.9),
    "Fam_TypNachKindern": (28.6, 31.0, 24.0, 0.1, 0, 0, 5.3, 2.9, 0.5, 0.4, 1.9, 1.1, 4.3),
}

# Family type: the rest after the single-person households goes to couples (the first three life forms),
# single parents (the next two) and others. Couples without children: 66 % at 3 residents, else 30 %.
_COUPLES = sum(PROFILES["Lebensform"][:3])
_SINGLE_PARENTS = sum(PROFILES["Lebensform"][3:5])
_OTHERS = PROFILES["Lebensform"][5]
_CHILDLESS = (0.66,) + (0.30,) * 8

# Which table belongs to which total.
GROUPS = {
    "households": ("Haushaltsgroesse", "Lebensform", "HH_Seniorenstatus", "HH_Familientyp"),
    "families": ("Fam_Groesse", "Fam_TypNachKindern"),
    "buildings": ("Geb_Gebaeudetyp", "Geb_AnzahlWohnungen", "Geb_Baujahr", "Geb_Energietraeger", "Heizungsart"),
    "dwellings_a": ("Raeume", "Wohnflaeche"),
    "dwellings_b": ("Energietraeger", "Whg_Gebaeudetyp", "Whg_Heizungsart"),
}
_GROUP_OF = {name: group for group, names in GROUPS.items() for name in names}


def residents_column(level: str) -> str:
    return f"Einwohner_Bevoelkerungszahl_{level}-Gitter"


def _households_column(level: str) -> str:
    return f"Insgesamt_Haushalte_Groesse_des_privaten_Haushalts_{level}-Gitter"


def _off() -> str:
    return "[harmonize] fill_hidden_cells = false leaves these cells as published"


def check_columns(columns: Iterable[str], level: str, path, specs: Iterable[TopicSpec]) -> None:
    """Refuse a table without the columns that the rule reads for ``specs``, or with fitted totals of them.

    The fit keeps an adjusted total that is already there. In the output of an earlier run without the
    rule it is 0 in hidden cells, and the filled numbers would never be used.
    """
    present = set(columns)
    tables = fillable(specs)
    for column in (residents_column(level), _households_column(level),
                   *(c for spec in tables for c in (spec.child_row_total_col, *spec.child_cat_cols))):
        if column not in present:
            raise ValueError(f"{path}: missing column {column!r}. fill_hidden_cells needs it to fill inhabited cells "
                             f"without published households; {_off()}")
    for spec in tables:
        total = spec.child_row_total_col
        if f"{total}_adj" in present:
            raise ValueError(f"{path} is the output of an earlier run (it has {total}_adj). Inhabited cells without "
                             f"published households are filled before the fit, and fitted totals would stay as they "
                             f"are. Use the tables from before that run; {_off()}")


def fillable(specs: Iterable[TopicSpec]) -> list[TopicSpec]:
    """The topics with households, families, dwellings or buildings."""
    return [spec for spec in specs if spec.name in _GROUP_OF]


def hidden_rows(df: pd.DataFrame, level: str) -> np.ndarray:
    """Rows with published residents and without a published household count (missing counts as 0)."""
    people, published = number_matrix(df, [residents_column(level), _households_column(level)]).T
    return (people > 0) & (published <= 0)


def _classes(name: str, size_class: np.ndarray) -> np.ndarray:
    """Expected classes of one table for rows of the given resident classes, one row per input row."""
    households = np.array(TOTALS["households"])[size_class]
    sizes = np.array(SIZES)[size_class]
    sizes = sizes / sizes.sum(axis=1, keepdims=True) * households[:, None]
    if name == "Haushaltsgroesse":
        return sizes
    group = np.array(TOTALS[_GROUP_OF[name]])[size_class]
    if name in ("Lebensform", "HH_Familientyp"):
        singles, rest = sizes[:, 0], households - sizes[:, 0]
        rest_share = rest / sum(PROFILES["Lebensform"])
        if name == "Lebensform":
            return np.column_stack([singles, rest_share[:, None] * np.array(PROFILES["Lebensform"])])
        pairs = rest_share * _COUPLES
        childless = np.array(_CHILDLESS)[size_class]
        return np.column_stack([singles, pairs * childless, pairs * (1 - childless),
                                rest_share * _SINGLE_PARENTS, rest_share * _OTHERS])
    profile = np.array(PROFILES[name], dtype=float)
    return group[:, None] * profile / profile.sum()


def fill_hidden_cells(df: pd.DataFrame, level: str, specs: list[TopicSpec],
                      hidden: np.ndarray) -> tuple[pd.DataFrame, list[TopicSpec]]:
    """Totals, classes and a weight column of the tables in ``specs``, filled in hidden cells.

    A table is filled in a row that is hidden, has at most MAX_RESIDENTS residents and no total of its
    own in ``df``. Returns the changed columns as float64 (missing counts as 0; ``df`` stays unchanged)
    and all ``specs`` in their order, the filled tables with ``own_weight_col``.
    """
    people = number_matrix(df, [residents_column(level)])[:, 0]
    eligible = np.asarray(hidden, dtype=bool) & (people <= MAX_RESIDENTS)
    size_class = np.digitize(people, _EDGES)
    columns: dict[str, np.ndarray] = {}
    out_specs: list[TopicSpec] = []
    kept: dict[str, int] = {}
    for spec in specs:
        if spec.name not in _GROUP_OF:
            out_specs.append(spec)
            continue
        names = [spec.child_row_total_col, *spec.child_cat_cols]
        values = number_matrix(df, names)
        fill = eligible & (values[:, 0] <= 0)
        kept[spec.name] = int((eligible & ~fill).sum())
        classes = _classes(spec.name, size_class[fill])
        if classes.shape[1] != len(spec.child_cat_cols):
            raise ValueError(f"table {spec.name!r}: {classes.shape[1]} expected classes, {len(spec.child_cat_cols)} "
                             f"columns in the catalog")
        values[fill, 0] = classes.sum(axis=1)
        values[fill, 1:] = classes
        columns.update(zip(names, values.T))
        weight = f"_own_weight_{spec.name}"
        columns[weight] = np.where(fill, OWN_WEIGHT, 0.0)
        out_specs.append(replace(spec, own_weight_col=weight))

    households = np.array(TOTALS["households"])[size_class]
    log.info(f"{level}: {int(eligible.sum()):,} rows have up to {MAX_RESIDENTS} residents and no published "
             f"households; by their residents {float(households[eligible].sum()):,.0f} households are expected in them")
    for name, count in kept.items():
        log.info(f"{level}: {name}: {count:,} of these rows keep their published total")
    return pd.DataFrame(columns, index=df.index, copy=False), out_specs      # one copy of 3 million rows is enough


def fill_in_place(df: pd.DataFrame, level: str, specs: list[TopicSpec], hidden: np.ndarray) -> list[TopicSpec]:
    """Write ``fill_hidden_cells`` into ``df`` and return the specs for the fit.

    Only the filled rows are written, in the precision of the column: 3 million rows are not copied, and all
    others stay bit by bit. If ``df`` is also the output, take ``published_totals`` before and
    ``restore_published`` after the fit.
    """
    filled, out = fill_hidden_cells(df, level, specs, hidden)
    for spec in fillable(out):
        rows = filled[spec.own_weight_col].to_numpy() > 0
        for column in (spec.child_row_total_col, *spec.child_cat_cols):
            dtype = df[column].dtype
            if dtype.kind == "f":
                df.loc[rows, column] = filled[column].to_numpy()[rows].astype(dtype)
            else:       # whole numbers cannot hold the expected ones
                df[column] = filled[column]
        df[spec.own_weight_col] = filled[spec.own_weight_col]
    return out


def published_totals(df: pd.DataFrame, specs: Iterable[TopicSpec]) -> pd.DataFrame:
    """A copy of the totals that ``fill_in_place`` changes."""
    return df[[spec.child_row_total_col for spec in fillable(specs)]].copy()


def restore_published(df: pd.DataFrame, specs: Iterable[TopicSpec], published: pd.DataFrame) -> None:
    """Undo ``fill_in_place`` except for the classes, which the fit has replaced: only ``_adj`` totals are estimates."""
    df[published.columns] = published
    df.drop(columns=[spec.own_weight_col for spec in specs if spec.own_weight_col], inplace=True)


def is_filled(path, level: str) -> bool | None:
    """Whether most rows of up to MAX_RESIDENTS residents without published households have adjusted households.

    None when a column is missing or no row is of that kind. Reads only the columns it needs.
    """
    people, published = residents_column(level), _households_column(level)
    wanted = [people, published, f"{published}_adj"]
    if not set(wanted) <= set(pq.ParquetFile(path).schema_arrow.names):
        return None
    table = pd.read_parquet(path, columns=wanted)
    values = number_matrix(table, wanted)
    rows = (values[:, 0] > 0) & (values[:, 0] <= MAX_RESIDENTS) & (values[:, 1] <= 0)
    if not rows.any():
        return None
    return bool((values[rows, 2] > 0).mean() > 0.5)
