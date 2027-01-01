"""Linked household tables of a cell: their categories, shared groups and limits."""

import numpy as np
import pandas as pd
from scipy import sparse
from scipy.optimize import linprog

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
_PARENT_COLS = [c for s in _TOPICS for c in s.parent_cat_cols]
_COUNT = len(_CATEGORIES)
_EPS = 1e-7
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

# One joint table by minimum size and senior status. In a mixed household,
# u counts under-65 members among the k required people. The bounds on u
# imply m[0] = 0 for singles. No upper bound applies to actual occupancy.
_k = np.arange(1, 7)
_y, _s, _m, _u, _short = np.split(np.eye(26), [6, 12, 18, 24])
_MARGINS = np.vstack([_size, _status])
_AGE_EQUAL = np.vstack([_y + _s + _m, _s.sum(axis=0), _m.sum(axis=0), _y.sum(axis=0)])
_AGE_UPPER = np.vstack([
    _m - _u,
    _u - (_k - 1)[:, None] * _m,
    _k @ _y + _u.sum(axis=0) - _short[0],
    _k @ (_s + _m) - _u.sum(axis=0) - _short[1],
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


def _solve(group, objective, equal, upper):
    """Solve nonnegative sparse blocks and check feasibility independently of status."""
    a_eq = sparse.vstack([a for a, _ in equal], format="csr")
    b_eq = np.concatenate([b for _, b in equal])
    a_ub = sparse.vstack([a for a, _ in upper], format="csr")
    b_ub = np.concatenate([b for _, b in upper])
    # Presolve can eliminate tiny margins whose sum exceeds its tolerance.
    # Check a reported infeasibility against the unmodified LP before failing.
    for presolve in (True, False):
        result = linprog(
            objective, A_ub=a_ub, b_ub=b_ub, A_eq=a_eq, b_eq=b_eq, method="highs",
            options={"primal_feasibility_tolerance": 1e-9, "dual_feasibility_tolerance": 1e-9,
                     "presolve": presolve},
        )
        if result.status != 2:
            break
    if not result.success:
        raise RuntimeError(f"{group}: {result.message}")
    x = np.maximum(result.x, 0)
    if (not np.isfinite(x).all() or np.any(result.x < -_EPS)
            or np.any(np.abs(a_eq @ x - b_eq) > _EPS)
            or np.any(a_ub @ x - b_ub > _EPS)):
        raise RuntimeError(f"{group}: invalid household solution")
    return x


def _available(cells, group):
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


def _age_blocks(available):
    n = len(available)
    rhs = np.zeros((n, len(_AGE_UPPER)))
    rhs[:, -2:] = available
    blocks = sparse.eye(n)
    return (
        sparse.kron(blocks, _AGE_EQUAL, format="csr"),
        sparse.kron(blocks, _AGE_UPPER, format="csr"),
        rhs.ravel(),
        np.tile(_short.sum(axis=0), n),
    )


def _fixed_shortage(group, fitted, available):
    """With fixed margins the global minimum is the sum of independent cell minima."""
    margins, needs, rhs, cost = _age_blocks(available)
    solution = _solve(group, cost, [(margins, (fitted @ _MARGINS.T).ravel())], [(needs, rhs)])
    return solution.reshape(len(fitted), -1)[:, -2:].sum(axis=1)


def household_shortages(cells: pd.DataFrame) -> pd.DataFrame:
    """Report the minimum shortage per fitted cell, split into fixed floor and excess."""
    group = cells[_GROUP].iloc[0]
    available = _available(cells, group)
    shortage = _fixed_shortage(group, cells[_CATEGORIES].to_numpy(dtype=float), available)
    result = cells[[_GROUP, _CELL]].copy()
    result["floor"] = np.maximum(0, cells[HH_ADJ_100] - cells[_POP])
    result["shortage"] = shortage
    result["excess"] = np.maximum(0, shortage - result["floor"])
    return result


def _fit(group, totals, baseline, targets, *, parent_limit=None, available=None, shortage_limit=None):
    """Optimize parent deviations, shortage or local changes under earlier budgets."""
    n = len(totals)
    count = baseline.size
    local = parent_limit is not None and (available is None or shortage_limit is not None)
    age_start = count + _COUNT + (count if local else 0)
    age_count = n * _AGE_EQUAL.shape[1] if available is not None else 0
    variables = sparse.eye(age_start + age_count, format="csr")
    x = variables[:count]
    parent_dev = variables[count:count + _COUNT]
    blocks = sparse.eye(n)
    equal = [(sparse.kron(blocks, _EQUAL, format="csr") @ x,
              np.outer(totals, [1] * 4 + [0] * (len(_EQUAL) - 4)).ravel())]
    sums = sparse.kron(np.ones((1, n)), sparse.eye(_COUNT), format="csr") @ x
    upper = [
        (sparse.kron(blocks, _UPPER, format="csr") @ x, np.zeros(n * len(_UPPER))),
        (sums - parent_dev, targets),
        (-sums - parent_dev, -targets),
    ]
    objective = np.asarray(parent_dev.sum(axis=0)).ravel()
    if parent_limit is not None:
        upper.append((sparse.csr_matrix(objective), [parent_limit]))
    if available is not None:
        margins, needs, rhs, cost = _age_blocks(available)
        age = variables[age_start:]
        links = sparse.kron(blocks, _MARGINS, format="csr") @ x
        equal.append((margins @ age - links, np.zeros(links.shape[0])))
        upper.append((needs @ age, rhs))
        objective = np.pad(cost, (age_start, 0))
        if shortage_limit is not None:
            upper.append((sparse.csr_matrix(objective), [shortage_limit]))
    if local:
        local_dev = variables[count + _COUNT:age_start]
        upper.extend([
            (x - local_dev, baseline.ravel()),
            (-x - local_dev, -baseline.ravel()),
        ])
        objective = np.asarray(local_dev.sum(axis=0)).ravel()
    solution = _solve(group, objective, equal, upper)
    return solution[:count].reshape(baseline.shape), float(objective @ solution)


def fit_households(
    cells: pd.DataFrame, parent: pd.Series, *, relief: float | None
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Fit one complete 1 km group and report changes to each parent category.

    With relief in [0, 1], reduce the baseline shortage F0 by that fraction
    of the attainable improvement. F0 and Fmin are repeated group totals.
    """
    group = parent.get(_GROUP, parent.name)
    if relief is not None and not 0 <= relief <= 1:
        raise ValueError(f"{group}: relief must lie in [0, 1]")
    if (pd.isna(group) or cells.empty or cells[_GROUP].isna().any()
            or not cells[_GROUP].eq(group).all() or cells[_CELL].isna().any()
            or not cells[_CELL].is_unique):
        raise ValueError(f"{group}: expected unique cells of one parent")
    order = np.argsort(cells[_CELL].to_numpy())
    totals = cells[HH_ADJ_100].to_numpy(dtype=float)[order]
    baseline = cells[_CATEGORIES].to_numpy(dtype=float)[order]
    targets = parent[_PARENT_COLS].to_numpy(dtype=float)
    for values in (totals, baseline, targets):
        if not np.isfinite(values).all() or (values < 0).any():
            raise ValueError(f"{group}: expected finite nonnegative household counts")

    available = _available(cells, group)[order] if relief is not None else None
    _, parent_cost = _fit(group, totals, baseline, targets)
    limit = parent_cost + _EPS
    fitted, _ = _fit(group, totals, baseline, targets, parent_limit=limit)
    metrics = {}
    if available is not None:
        initial = _fixed_shortage(group, fitted, available).sum()
        minimum = 0.0
        if initial > 0:
            _, minimum = _fit(group, totals, baseline, targets, parent_limit=limit, available=available)
        if initial - minimum > _EPS and relief > 0:
            fitted, _ = _fit(
                group, totals, baseline, targets, parent_limit=limit, available=available,
                shortage_limit=initial - relief * (initial - minimum) + _EPS,
            )
        metrics = {"F0": initial, "Fmin": minimum}
    result = cells.copy()
    if np.allclose(fitted, baseline, atol=1e-12, rtol=0):
        fitted = baseline
    else:
        result[_CATEGORIES] = fitted[np.argsort(order)]
    for spec in _TOPICS[1:]:
        result[spec.child_row_total_col + "_adj"] = result[HH_ADJ_100]
    new = fitted.sum(axis=0)
    deviations = pd.DataFrame({
        _GROUP: group,
        "topic": [s.name for s in _TOPICS for _ in s.parent_cat_cols],
        "category": _PARENT_COLS, "old": targets, "new": new, "delta": new - targets,
        **metrics,
    })
    return result, deviations
