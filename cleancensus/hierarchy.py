"""Fit the top categories and the foreign breakdown of hierarchical person topics."""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import replace

import numpy as np
import pandas as pd

from cleancensus.harmonization import (
    TopicSpec,
    build_topic_specs_for_level,
    downscale_topic,
    make_child_totals_adj,
)
from cleancensus.topics import build_new_topic_specs


HIERARCHICAL_TOPICS = ("Geburtsland", "Pers_StaatsangGruppen")
_LEVELS = ("10km", "1km", "100m")
_EVENT_COLUMNS = ("topic", "level", "gitter_id", "parent_id", "rule", "event", "mass")


def split_hierarchy(spec: TopicSpec) -> tuple[TopicSpec, TopicSpec]:
    """Split a catalog spec into disjoint top categories and foreign subgroups."""
    if spec.name not in HIERARCHICAL_TOPICS:
        raise ValueError(f"{spec.name} is not a hierarchical topic")
    if any(len(cols) != 6 or len(set(cols)) != 6 for cols in (spec.parent_cat_cols, spec.child_cat_cols)):
        raise ValueError(f"{spec.name} requires six distinct categories at each level")
    upper = replace(spec, parent_cat_cols=spec.parent_cat_cols[:2], child_cat_cols=spec.child_cat_cols[:2])
    lower = replace(
        spec,
        parent_cat_cols=spec.parent_cat_cols[2:],
        child_cat_cols=spec.child_cat_cols[2:],
        child_row_total_col=upper.child_cat_cols[1],
    )
    return upper, lower


def _read_counts(frame, cols):
    counts = frame[cols].apply(pd.to_numeric, errors="coerce").astype(float)
    if np.isinf(counts.to_numpy()).any() or counts.lt(0).to_numpy().any():
        raise ValueError(f"Negative or infinite hierarchy input in {cols}")
    return counts


def _normalized_prior(weights, size):
    if weights is None:
        return None
    prior = np.asarray(weights, dtype=float)
    if prior.shape != (size,) or not np.isfinite(prior).all() or (prior < 0).any() or prior.sum() <= 0:
        raise ValueError(f"Expected {size} finite nonnegative prior weights with positive mass")
    return prior / prior.sum()


def _fit_pass(local, targets, ids, parent, links, spec, prior, record):
    """Fit complete linked groups, then normalize individual rows with no usable margin."""
    values = local[spec.child_cat_cols].to_numpy(dtype=float)
    signals = np.nan_to_num(values, nan=0.0)
    signal_sum = signals.sum(axis=1)
    fitted = np.full_like(signals, np.nan)
    fitted[targets == 0] = 0.0
    use_parent = np.zeros(len(local), dtype=bool)
    if parent is not None:
        parent_id_col = links.name
        parent_margins = parent[spec.parent_cat_cols]
        available = parent_margins.notna().all(axis=1)
        use_parent = links.isin(parent.index[available]).to_numpy()
        if use_parent.any():
            no_signal = use_parent & (targets > 0) & (signal_sum == 0)
            record(no_signal, "parent_prior", targets)
            # Supply already normalized local seeds so a missing row uses exactly the parent prior.
            rows = np.flatnonzero(use_parent)
            local_seeds = signals[rows].copy()
            parent_rows = parent_margins.reindex(links.iloc[rows]).to_numpy()
            parent_sums = parent_rows.sum(axis=1)
            shares = np.divide(
                parent_rows, parent_sums[:, None],
                out=np.zeros_like(parent_rows), where=parent_sums[:, None] > 0,
            )
            local_seeds[no_signal[rows]] = shares[no_signal[rows]] * targets[rows][no_signal[rows], None]
            # The existing kernel prunes targets below 1e-9. A first pass can
            # produce foreign totals in that range, so carry them proportionally.
            regular = parent_sums >= 1e-9
            fitted[rows[~regular]] = shares[~regular] * targets[rows[~regular], None]
            if regular.any():
                child_fit = pd.DataFrame(local_seeds[regular], columns=spec.child_cat_cols)
                child_fit[parent_id_col] = links.iloc[rows[regular]].to_numpy()
                child_fit[spec.child_row_total_col] = targets[rows[regular]]
                parent_fit = parent_margins.loc[child_fit[parent_id_col].unique()].reset_index()
                fitted[rows[regular]] = downscale_topic(
                    parent_fit, child_fit, parent_id_col=parent_id_col, child_parent_id_col=parent_id_col,
                    spec=spec, rake_max_iter=1000,
                )[spec.child_cat_cols].to_numpy()
            expected = parent_margins.loc[links.iloc[rows].unique()]
            actual = pd.DataFrame(fitted[rows], columns=spec.parent_cat_cols).groupby(
                links.iloc[rows].to_numpy()
            ).sum().reindex(expected.index)
            if not np.allclose(actual, expected, rtol=1e-6, atol=1e-5):
                raise ValueError(f"{spec.name}: hierarchy parent margins failed for {ids.name}")

    positive = ~use_parent & (targets > 0)
    observed = positive & (signal_sum > 0)
    fitted[observed] = signals[observed] * (targets[observed] / signal_sum[observed])[:, None]
    if prior is not None:
        use_prior = positive & (signal_sum == 0)
        fitted[use_prior] = targets[use_prior, None] * prior
        record(use_prior, "regional_prior", targets)
    record(np.isnan(fitted).any(axis=1), "unresolved", targets)
    solved = np.isfinite(fitted).all(axis=1)
    if not np.allclose(fitted[solved].sum(axis=1), targets[solved], rtol=1e-6, atol=1e-5):
        raise ValueError(f"{spec.name}: hierarchy row margins failed for {ids.name}")
    return fitted


def harmonize_hierarchy(
    grid_10km: pd.DataFrame,
    grid_1km: pd.DataFrame,
    grid_100m: pd.DataFrame,
    *,
    topics: Sequence[str] = ("Geburtsland",),
    priors: Mapping[str, tuple[Sequence[float] | None, Sequence[float] | None]] | None = None,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Return three harmonized copies in coarse-to-fine order, followed by events.

    Use original topic categories and totals. Unknown observations should be NA.
    Priors are documented regional weights in catalog order, supplied separately
    for the top categories and the foreign subgroups. Missing priors leave positive
    mass without a local or parent signal unresolved (NA categories). An NA child
    total counts as 0, without an event, if other children of its group have mass:
    the grid tables do not list empty cells. In a group without any mass it is
    estimated.

    Supply every child of every linked group. If a child frame carries
    `attrs["complete_parent_ids"]`, linked groups must appear in that collection.
    Results preserve input IDs, index, row order and other topics. The topic's own
    1 km and 100 m adjusted totals are recalculated using the existing scalar
    adjustment, independently of the fixed general population and age columns.
    Event masses describe the affected distribution or estimated component.
    """
    if len(set(topics)) != len(topics) or set(topics) - set(HIERARCHICAL_TOPICS):
        raise ValueError(f"Expected distinct hierarchical topics, got {topics}")
    levels = dict(zip(_LEVELS, (grid_10km.copy(), grid_1km.copy(), grid_100m.copy())))
    id_cols = {level: f"GITTER_ID_{level}" for level in _LEVELS}
    ids = {level: frame[id_cols[level]].astype("string").str.strip() for level, frame in levels.items()}
    for level, id_values in ids.items():
        if id_values.isna().any() or id_values.eq("").any() or id_values.duplicated().any():
            raise ValueError(f"{id_cols[level]} must contain unique, nonempty IDs")

    events = []
    for topic in topics:
        prior_upper, prior_lower = (priors or {}).get(topic, (None, None))
        prior_upper = _normalized_prior(prior_upper, 2)
        prior_lower = _normalized_prior(prior_lower, 4)
        specs = {}
        for level in ("1km", "100m"):
            catalog = build_topic_specs_for_level(level) + build_new_topic_specs(level, tiers=(3,))
            specs[level] = next(spec for spec in catalog if spec.name == topic)
        mid_spec = specs["1km"]
        specs["10km"] = replace(
            mid_spec, child_cat_cols=mid_spec.parent_cat_cols,
            child_row_total_col=mid_spec.child_row_total_col.replace("_1km-Gitter", "_10km-Gitter"),
        )
        parent = None
        parent_level = None
        for level, frame in levels.items():
            spec = specs[level]
            upper, lower = split_hierarchy(spec)
            total_col = spec.child_row_total_col
            counts = _read_counts(frame, [total_col, *spec.child_cat_cols]).reset_index(drop=True)
            total = counts[total_col].to_numpy(copy=True)
            links = (
                frame[id_cols[parent_level]].astype("string").str.strip().reset_index(drop=True)
                if parent_level is not None else pd.Series(pd.NA, index=counts.index, dtype="string")
            )

            def record(mask, event, mass, rule="row_total"):
                for pos in np.flatnonzero(mask):
                    events.append((
                        topic, level, ids[level].iat[pos], links.iat[pos], rule, event, mass[pos],
                    ))

            if parent is not None:
                complete = frame.attrs.get("complete_parent_ids")
                linked = links.isin(parent.index)
                if complete is not None:
                    incomplete = set(links[linked]) - set(complete)
                    if incomplete:
                        raise ValueError(f"Incomplete {parent_level} groups: {sorted(incomplete)}")
                anchored = links.isin(parent.index[parent[parent_target].notna()])
                if anchored.any():
                    adjustment = pd.DataFrame({
                        links.name: links[anchored],
                        total_col: counts.loc[anchored, total_col],
                    })
                    adjusted = make_child_totals_adj(
                        parent.reset_index(), adjustment, parent_id_col=links.name, child_parent_id_col=links.name,
                        parent_adj_col=parent_target, child_total_col=total_col,
                    )
                    total[anchored] = adjusted.to_numpy()
                    estimated_total = anchored.to_numpy() & counts[total_col].isna().to_numpy() & (total > 0)
                    record(estimated_total, "estimated_total", total)
                frame[total_col + "_adj"] = total

            domestic_col, foreign_col = upper.child_cat_cols
            parts = counts[lower.child_cat_cols].sum(axis=1, min_count=1)
            estimated = counts[foreign_col].isna() & (parts > 0)
            counts.loc[estimated, foreign_col] = parts.loc[estimated]
            record(estimated.to_numpy(), "estimated_foreign", parts.to_numpy())
            for missing, known in ((domestic_col, foreign_col), (foreign_col, domestic_col)):
                observed = counts[missing].isna() & counts[known].notna() & counts[total_col].notna()
                residual = (counts[total_col] - counts[known]).clip(lower=0)
                counts.loc[observed, missing] = residual.loc[observed]
                record(observed.to_numpy(), "estimated_" + ("domestic" if missing == domestic_col else "foreign"),
                       residual.to_numpy())

            fitted = _fit_pass(counts, total, ids[level], parent, links, upper, prior_upper, record)
            frame[upper.child_cat_cols] = fitted
            foreign = fitted[:, 1]

            def record_subgroups(mask, event, mass):
                record(mask, event, mass, "foreign_subgroups")

            frame[lower.child_cat_cols] = _fit_pass(
                counts, foreign, ids[level], parent, links, lower, prior_lower, record_subgroups,
            )
            parent_target = total_col if level == "10km" else total_col + "_adj"
            parent = frame[[parent_target, *spec.child_cat_cols]].copy()
            parent[parent_target] = total
            parent.index = pd.Index(ids[level].array, name=id_cols[level])
            parent_level = level

    return (*levels.values(), pd.DataFrame(events, columns=_EVENT_COLUMNS))
