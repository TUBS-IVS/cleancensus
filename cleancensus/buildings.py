"""Reconcile local building and dwelling distributions after spatial IPF."""

import numpy as np
import pandas as pd
from scipy import sparse
from scipy.optimize import linprog

from cleancensus.topics import build_new_topic_specs


_CELL = "GITTER_ID_100m"
_GROUP = "GITTER_ID_1km"
_EPS = 1e-7
_TOPICS = ("Geb_Gebaeudetyp", "Whg_Gebaeudetyp", "Geb_AnzahlWohnungen")
_SPECS = {s.name: s for s in build_new_topic_specs("100m", names=_TOPICS)}
_CHILD = [col for topic in _TOPICS for col in _SPECS[topic].child_cat_cols]
_PARENT = [col for topic in _TOPICS for col in _SPECS[topic].parent_cat_cols]
_TOTALS = [_SPECS[topic].child_row_total_col + "_adj" for topic in _TOPICS]
_TABLE = np.repeat(np.arange(len(_TOPICS)), [len(_SPECS[t].child_cat_cols) for t in _TOPICS])
_ROW_SUM = np.equal.outer(np.arange(len(_TOPICS)), _TABLE).astype(float)

_SIZE_RULES = (
    ("1_Wohnung", 1, 1, ("FreiEFH", "EFH_DHH", "EFH_Reihenhaus")),
    ("2_Wohnungen", 2, 2, ("Freist_ZFH", "ZFH_DHH", "ZFH_Reihenhaus")),
    ("3bis6_Wohnungen", 3, 6, ("MFH_3bis6Wohnungen",)),
    ("7bis12_Wohnungen", 7, 12, ("MFH_7bis12Wohnungen",)),
    ("13undmehr_Wohnungen", 13, None, ("MFH_13undmehrWohnungen",)),
)


def _local_rules():
    """Build the signed rule rows and pair identically named building and dwelling types."""
    columns = dict(zip(_CHILD, np.eye(len(_CHILD))))
    rules, indices = {}, []
    for kind in [kind for _, _, _, kinds in _SIZE_RULES for kind in kinds] + ["AndererGebaeudetyp"]:
        building = f"{kind}_Geb_Gebaeudetyp_Groesse_100m-Gitter"
        dwelling = f"{kind}_Wohnung_Gebaeudetyp_Groesse_100m-Gitter"
        indices.append((kind, _CHILD.index(building), _CHILD.index(dwelling)))
    building_rows = {kind: columns[_CHILD[b]] for kind, b, _ in indices}
    dwelling_rows = {kind: columns[_CHILD[w]] for kind, _, w in indices}
    for size, lower, upper, kinds in _SIZE_RULES:
        for kind in kinds:
            b, w = building_rows[kind], dwelling_rows[kind]
            rules["capacity_shortfall", kind] = lower * b - w
            if upper is not None:
                rules["capacity_excess", kind] = w - upper * b
        # Other building types can account for a surplus in any size class.
        size_col = f"{size}_Gebaeude_nach_Anzahl_der_Wohnungen_100m-Gitter"
        rules["size_class_shortfall", size] = sum(building_rows[k] for k in kinds) - columns[size_col]
    return tuple(rules), np.stack(list(rules.values())), tuple(indices)


_RULE_NAMES, _RULES, _TYPE_INDICES = _local_rules()


def _fit(group, baseline, totals, targets):
    n, width = baseline.shape
    category_count = baseline.size
    rule_count = n * len(_RULES)
    variables = sparse.eye(2 * category_count + rule_count, format="csr")
    values = variables[:category_count]
    movement = variables[category_count:2 * category_count]
    slack = variables[2 * category_count:]

    parent_sums = sparse.kron(np.ones((1, n)), sparse.eye(width), format="csr") @ values
    difference = totals.sum(axis=0) - _ROW_SUM @ targets
    compatible = np.abs(difference) <= _EPS
    adjusted_targets = targets.copy()
    for table in np.flatnonzero(compatible):
        indices = np.flatnonzero(_TABLE == table)
        largest = indices[targets[indices].argmax()]
        adjusted_targets[largest] += difference[table]

    fixed = compatible[_TABLE]
    # When the parent total differs, minimal L1 error requires all changes to have
    # the same sign as the difference in totals.
    direction = np.sign(difference[_TABLE][~fixed])
    a_eq = sparse.vstack([
        sparse.kron(sparse.eye(n), _ROW_SUM, format="csr") @ values,
        parent_sums[fixed],
    ], format="csr")
    b_eq = np.concatenate([totals.ravel(), adjusted_targets[fixed]])
    a_ub = sparse.vstack([
        parent_sums[~fixed].multiply(-direction[:, None]),
        sparse.kron(sparse.eye(n), _RULES, format="csr") @ values - slack,
        values - movement,
        -values - movement,
    ], format="csr")
    b_ub = np.concatenate([
        -direction * targets[~fixed], np.zeros(rule_count), baseline.ravel(), -baseline.ravel(),
    ])
    objective = np.concatenate([np.zeros(category_count), np.ones(category_count + rule_count)])
    result = linprog(
        objective, A_eq=a_eq, b_eq=b_eq, A_ub=a_ub, b_ub=b_ub, method="highs",
        options={"primal_feasibility_tolerance": 1e-9, "dual_feasibility_tolerance": 1e-9},
    )
    if not result.success:
        raise RuntimeError(f"{group}: building fit failed: {result.message}")
    solution = np.maximum(result.x, 0)
    if (not np.isfinite(solution).all() or np.any(result.x < -_EPS)
            or np.any(np.abs(a_eq @ solution - b_eq) > _EPS)
            or np.any(a_ub @ solution - b_ub > _EPS)):
        raise RuntimeError(f"{group}: building fit violated model constraints")
    return solution[:category_count].reshape(baseline.shape)


def _diagnostics(group, cell_ids, before, after, targets, totals):
    frames = []

    def report(metric, category, old, new, ids=cell_ids):
        frames.append(pd.DataFrame({
            _GROUP: group, _CELL: ids, "metric": metric, "category": category,
            "before": np.where(old > _EPS, old, 0.0),
            "after": np.where(new > _EPS, new, 0.0),
        }))

    for (metric, category), old, new in zip(_RULE_NAMES, _RULES @ before.T, _RULES @ after.T):
        report(metric, category, old, new)
    for kind, b, w in _TYPE_INDICES:
        report(
            "dwellings_without_buildings", kind,
            np.where(before[:, b] <= _EPS, before[:, w], 0.0),
            np.where(after[:, b] <= _EPS, after[:, w], 0.0),
        )
    stock_gap = np.abs(totals[:, 0] - totals[:, 2])
    report("building_stock_gap", None, stock_gap, stock_gap)
    report("ipf_change", None, np.zeros(len(before)), np.abs(after - before).sum(axis=1))
    report(
        "parent_margin", _PARENT,
        np.abs(before.sum(axis=0) - targets), np.abs(after.sum(axis=0) - targets), ids=None,
    )
    return pd.concat(frames, ignore_index=True)


def fit_buildings(cells: pd.DataFrame, parent: pd.Series) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Fit the three wide IPF tables for a caller-supplied complete 1 km group.

    The result preserves each adjusted table total and minimizes unit-cost
    local discrepancies and absolute changes. Diagnostics contain summable
    nonnegative before/after magnitudes by metric and category. Parent margin
    rows carry a 1 km ID and have no 100 m ID.
    """
    group = parent.get(_GROUP, parent.name)
    cell_ids = cells.get(_CELL, cells.index).to_numpy()
    if (cells.empty or (_GROUP in cells and not cells[_GROUP].eq(group).fillna(False).all())
            or (_CELL in cells and (cells[_CELL].isna().any() or not cells[_CELL].is_unique))):
        raise ValueError(f"{group}: expected unique cells of one parent")
    baseline = cells[_CHILD].to_numpy(dtype=float)
    totals = cells[_TOTALS].to_numpy(dtype=float)
    targets = parent[_PARENT].to_numpy(dtype=float)
    if any(not np.isfinite(a).all() or np.any(a < 0) for a in (baseline, totals, targets)):
        raise ValueError(f"{group}: expected finite nonnegative counts")

    fitted = _fit(group, baseline, totals, targets)
    result = cells.copy()
    if not np.array_equal(fitted, baseline):
        result[_CHILD] = fitted
    return result, _diagnostics(group, cell_ids, baseline, fitted, targets, totals)
