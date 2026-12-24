"""The same one-person households, couples, single parents and other households in every household table.

The tables are fitted one after the other: household size, then living arrangement (Lebensform), then
family type (HH_Familientyp). Each takes over the groups that the one before has fixed and fits only the
classes in between. Rule, reasons and numbers: docs/METHOD.md, "Shared household groups".
"""
from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import replace

import numpy as np
import pandas as pd
import pyarrow.parquet as pq

from cleancensus import hierarchy
from cleancensus.harmonization import (
    TopicSpec,
    build_topic_specs_for_level,
    downscale_topics_parallel,
    impute_orphan_rows_100m,
    levelize,
    number_matrix,
)
from cleancensus.logsetup import get_logger
from cleancensus.topics import build_new_topic_specs

log = get_logger("shared_groups")

SIZE, LIVING, FAMILY = "Haushaltsgroesse", "Lebensform", "HH_Familientyp"
_CATALOG = {s.name: s for s in build_topic_specs_for_level("1km") + build_new_topic_specs("1km", names=[FAMILY])}

# Shares for Germany (docs/METHOD.md, "Shared household groups"), in catalog order.
COUPLES = np.array([84.4, 0.1, 15.5]) / 100                                # married, registered, unmarried
SINGLE_PARENTS = np.array([80.8, 19.2]) / 100                              # mothers, fathers
# For the classes a table fits itself: the living arrangements without one-person households, and
# couples without and with children.
_OPEN_SHARES = {LIVING: np.array([69.27, 0.11, 12.71, 10.53, 2.51, 4.87]) / 100,
                FAMILY: np.array([54.2, 45.8]) / 100}
_OPEN = {LIVING: slice(1, 7), FAMILY: slice(1, 3)}

# The kernel rejects a square with less than 1e-9 households and drops its classes below 1e-9.
_TINY = 1e-8
_ATOL, _RTOL = 1e-3, 1e-4      # households of one row that two tables may differ by
_REST = "_households_outside_shared_groups"


def _classes(topic: str, level: str) -> list[str]:
    return levelize(_CATALOG[topic].parent_cat_cols, level)


def _level(spec: TopicSpec) -> str:
    return spec.child_cat_cols[0].rsplit("_", 1)[1].removesuffix("-Gitter")


def _completed_columns(level: str) -> list[str]:
    """What ``complete`` changes: the six household sizes and the seven living arrangements."""
    return [*_classes(SIZE, level), *_classes(LIVING, level)]


def family_columns(level: str) -> list[str]:
    """The five classes of the family type ("10km", "1km" or "100m")."""
    return _classes(FAMILY, level)


def living_columns(level: str) -> list[str]:
    """The seven classes of the living arrangement and its adjusted total ("1km" or "100m")."""
    total = levelize([_CATALOG[LIVING].child_row_total_col.replace("_1km-", "_10km-")], level)[0]
    return [*_classes(LIVING, level), f"{total}_adj"]


def _check(needed: list[str], columns: Iterable[str], path, why: str) -> None:
    present = set(columns)
    for column in needed:
        if column not in present:
            raise ValueError(f"{path}: missing column {column!r}. {why}; "
                             f"[harmonize] shared_household_groups = false fits every household table on its own")


def check_family_columns(columns: Iterable[str], level: str, path) -> None:
    """Refuse a table without a column that ``complete`` reads."""
    _check([*_completed_columns(level), *family_columns(level)], columns, path,
           "The published family types complete the household sizes and living arrangements")


def check_living_columns(columns: Iterable[str], level: str, path) -> None:
    """Refuse a table without the fitted living arrangement. Only a fitted table has the ``_adj`` total."""
    _check(living_columns(level), columns, path,
           f"{FAMILY} takes over the household groups of the fitted living arrangement ({LIVING})")


def _balanced(sizes: np.ndarray, living: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """The household sizes with the mean share of one-person households of both tables, and which rows that concerns.

    The living arrangement takes over the fitted one-person households and shares the rest. With the share of the
    household size alone, the noise of both tables would end up in its other classes. Each row keeps its sum. Rows in
    which a table publishes no one-person household or nothing else stay as they are.
    """
    singles, larger, others = sizes[:, 0], sizes[:, 1:].sum(axis=1), living[:, 1:].sum(axis=1)
    both = (singles > 0) & (larger > 0) & (others > 0)
    single, larger, others = singles[both], larger[both], others[both]
    total = single + larger
    wanted = total * (single / total + single / (single + others)) / 2
    out = sizes.copy()
    out[both, 0] = wanted
    out[both, 1:] *= ((total - wanted) / larger)[:, None]
    return out, both


def complete(df: pd.DataFrame, level: str) -> pd.DataFrame:
    """The own values of the household sizes and the living arrangements, before the fit.

    A group that one table does not publish comes from the others. The household sizes then get the mean share of
    one-person households of both tables (``_balanced``). Only the changed columns are returned; missing values count
    as 0 and ``df`` stays unchanged.
    """
    columns = _completed_columns(level)
    before = number_matrix(df, columns)
    sizes, living, family = before[:, :6].copy(), before[:, 6:], number_matrix(df, family_columns(level))

    singles = np.maximum(np.maximum(sizes[:, 0], living[:, 0]), family[:, 0])
    sizes[:, 0] = singles
    filled = living.copy()
    filled[:, 0] = singles
    filled[:, 6] = np.maximum(living[:, 6], family[:, 4])
    for part, other, shares in ((slice(1, 4), family[:, 1:3].sum(axis=1), COUPLES),
                                (slice(4, 6), family[:, 3], SINGLE_PARENTS)):
        own = living[:, part].sum(axis=1)
        wanted = np.where((own > 0) & (other > 0), (own + other) / 2, own + other)
        factor = np.divide(wanted, own, out=np.zeros_like(own), where=own > 0)
        filled[:, part] = np.where((own > 0)[:, None], living[:, part] * factor[:, None], wanted[:, None] * shares)

    for name, old, new in (("one-person households by size", before[:, :1], sizes[:, :1]),
                           ("living arrangements", living, filled)):
        changed = (new != old).any(axis=1)
        log.info(f"{name}, {level}: {int(changed.sum()):,} of {len(df):,} rows completed from the other household "
                 f"tables, {old[changed].sum():,.0f} -> {new[changed].sum():,.0f} households")
    sizes, both = _balanced(sizes, filled)
    log.info(f"one-person households, {level}: mean share of household size and living arrangement in "
             f"{int(both.sum()):,} of {len(df):,} rows, {singles[both].sum():,.0f} -> {sizes[both, 0].sum():,.0f} "
             f"households")
    return pd.DataFrame(np.column_stack([sizes, filled]), index=df.index, columns=columns)


def _take_over(spec: TopicSpec, rows: pd.DataFrame, fitted: pd.DataFrame) -> tuple[np.ndarray, np.ndarray]:
    """The classes of ``spec`` with the shared groups filled in, and the households left for the open classes.

    ``rows`` has the total of ``spec``, ``fitted`` the table fitted before: the household size for the
    living arrangement, the living arrangement for the family type.
    """
    total = number_matrix(rows, [spec.child_row_total_col])[:, 0]
    values = np.zeros((len(rows), len(spec.child_cat_cols)))
    if spec.name == LIVING:
        values[:, 0] = number_matrix(fitted, _classes(SIZE, _level(spec))[:1])[:, 0]
        excess = values[:, 0] - total
        over = excess > np.maximum(_ATOL, _RTOL * total)
        if over.any():
            log.warning(f"{LIVING}: {int(over.sum()):,} of {len(rows):,} rows have more one-person households than "
                        f"households ({excess[over].sum():,.1f} too many), they are limited to the households of the "
                        f"row and the other classes are 0")
            values[over, 0] = total[over]
        return values, np.maximum(-excess, 0.0)

    living = number_matrix(fitted, _classes(LIVING, _level(spec)))
    off = np.abs(living.sum(axis=1) - total)
    wrong = off > np.maximum(_ATOL, _RTOL * total)
    if wrong.any():
        raise ValueError(f"{spec.name}: in {int(wrong.sum()):,} of {len(rows):,} rows the classes of the living "
                         f"arrangement ({LIVING}) do not add up to {spec.child_row_total_col}, by up to "
                         f"{off.max():,.3f} households. The living arrangement was fitted with other settings; "
                         f"fit it again with those of this run")
    values[:, 0] = living[:, 0]
    values[:, 3] = living[:, 4:6].sum(axis=1)
    values[:, 4] = living[:, 6]
    return values, living[:, 1:4].sum(axis=1)


def _fit_open_classes(parent_df, child_df, spec, rest, *, parent_id_col, child_parent_id_col, **kw) -> np.ndarray:
    """Fit the open classes of ``spec`` so that every row adds up to ``rest``.

    The square only gives the shares: its margins always sum to the ``rest`` of its cells. A square
    without any of the classes gets the shares for Germany.
    """
    part = _OPEN[spec.name]
    spec = replace(spec, parent_cat_cols=spec.parent_cat_cols[part], child_cat_cols=spec.child_cat_cols[part])
    codes, squares = pd.factorize(child_df[child_parent_id_col].astype(str).str.strip())
    published = pd.DataFrame(number_matrix(parent_df, spec.parent_cat_cols), columns=spec.parent_cat_cols)
    published = published.groupby(parent_df[parent_id_col].astype(str).str.strip().to_numpy()).sum()
    published = published.reindex(squares).fillna(0.0).to_numpy()

    sums = published.sum(axis=1)
    wanted = np.bincount(codes, weights=rest, minlength=len(squares))
    without = (sums <= 0) & (wanted >= _TINY)     # less is rounding, not worth a warning
    shares = np.where((sums > 0)[:, None], published / np.where(sums > 0, sums, 1.0)[:, None],
                      _OPEN_SHARES[spec.name])
    tiny = (wanted > 0) & (wanted < _TINY)
    log.info(f"{spec.name}: {int((rest > 0).sum()):,} of {len(rest):,} rows with {rest.sum():,.1f} households fitted "
             f"inside the shared groups, {int(tiny.sum()):,} of {len(squares):,} squares carried proportionally "
             f"(below {_TINY:.0e} households)")
    if without.any():
        log.warning(f"{spec.name}: {int(without.sum()):,} of {len(squares):,} squares have none of the classes that "
                    f"their cells need, {wanted[without].sum():,.1f} households get the shares for Germany")

    margins = pd.DataFrame(shares * np.where(tiny, 0.0, wanted)[:, None], columns=spec.parent_cat_cols)
    margins[parent_id_col] = squares
    own = [] if spec.own_weight_col is None else [spec.own_weight_col]
    narrow = child_df[[child_parent_id_col, *spec.child_cat_cols, *own]].copy()
    narrow[_REST] = rest
    fitted = downscale_topics_parallel(
        margins, narrow, parent_id_col=parent_id_col, child_parent_id_col=child_parent_id_col,
        specs=[replace(spec, child_row_total_col=_REST)], **kw)[spec.name].to_numpy(copy=True)
    carried = tiny[codes]
    fitted[carried] = rest[carried, None] * shares[codes[carried]]
    return fitted


def downscale_topics(
    parent_df: pd.DataFrame,
    child_df: pd.DataFrame,
    *,
    parent_id_col: str,
    child_parent_id_col: str,
    specs: Sequence[TopicSpec],
    two_level: bool = True,
    **kw,
) -> dict[str, pd.DataFrame]:
    """Like ``hierarchy.downscale_topics``, with living arrangement and family type inside the shared groups.

    The living arrangement needs the household size in the same call. The family type reads the fitted
    living arrangement (``living_columns``) from ``child_df``. All other topics are fitted as before.
    """
    specs = list(specs)
    by_name = {spec.name: spec for spec in specs}
    if LIVING in by_name and SIZE not in by_name:
        raise ValueError(f"{LIVING} takes its one-person households from {SIZE}: fit both in the same call")
    ids = dict(parent_id_col=parent_id_col, child_parent_id_col=child_parent_id_col)
    first = [spec for spec in specs if spec.name not in _OPEN]
    results = hierarchy.downscale_topics(
        parent_df, child_df, specs=first, two_level=two_level, **ids, **kw) if first else {}
    for name in (LIVING, FAMILY):
        if name not in by_name:
            continue
        spec = by_name[name]
        fitted = results[SIZE] if name == LIVING else results.get(LIVING, child_df)
        values, rest = _take_over(spec, child_df, fitted)
        values[:, _OPEN[name]] = _fit_open_classes(parent_df, child_df, spec, rest, **ids, **kw)
        results[name] = pd.DataFrame(values, index=child_df.index, columns=spec.child_cat_cols)
    return {spec.name: results[spec.name] for spec in specs}


def impute_orphans(df: pd.DataFrame, *, specs: Sequence[TopicSpec], two_level: bool) -> None:
    """Like ``impute_orphan_rows_100m`` for all topics, with the same shared groups. Changes ``df`` in place.

    Needs the columns of ``living_columns`` for the family type, and the household size for the living
    arrangement, in ``specs`` or already finished.
    """
    others = [spec for spec in specs if spec.name not in _OPEN]
    impute_orphan_rows_100m(df, specs=hierarchy.fitting_specs(others, two_level=two_level))
    if "is_orphan" not in df.columns or not df["is_orphan"].any():
        return
    orphans = df["is_orphan"].to_numpy(bool)
    by_name = {spec.name: spec for spec in specs}
    for name in (LIVING, FAMILY):
        if name not in by_name:
            continue
        spec = by_name[name]
        rows = df.loc[orphans]
        values, rest = _take_over(spec, rows, rows)
        open_classes = spec.child_cat_cols[_OPEN[name]]
        df[_REST] = 0.0
        df.loc[orphans, _REST] = rest
        impute_orphan_rows_100m(df, specs=[replace(spec, child_cat_cols=open_classes, child_row_total_col=_REST)])
        df.drop(columns=_REST, inplace=True)
        for position, column in enumerate(spec.child_cat_cols):
            if column not in open_classes:
                df.loc[orphans, column] = values[:, position].astype(np.float32)


def is_shared(path, level: str) -> bool | None:
    """Whether household size and living arrangement of a file have the same one-person households in every row.

    A row may have fewer in the living arrangement if it has no other household there: ``_take_over`` limits them.
    None: one of the two columns is missing, or no row has a one-person household in either table.
    """
    columns, present = [_classes(topic, level)[0] for topic in (SIZE, LIVING)], set(pq.read_schema(path).names)
    if set(columns) - present:
        return None
    size, living = number_matrix(pd.read_parquet(path, columns=columns), columns).T
    if not ((size > 0) | (living > 0)).any():
        return None
    off = np.abs(size - living) > _ATOL
    others = _classes(LIVING, level)[1:]
    if not off.any() or (living > size)[off].any() or set(others) - present:
        return not off.any()
    return bool((number_matrix(pd.read_parquet(path, columns=others), others)[off] <= _ATOL).all())
