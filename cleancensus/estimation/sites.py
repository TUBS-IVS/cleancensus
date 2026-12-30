"""Remove spurious growth from movements of representative building points."""
import numpy as np
import pandas as pd

from . import calibration as cal, households as h


def building_evidence(objects):
    """Aggregate one row per positively weighted building at its current point.

    The upstream footprint overlay measures inherited weight on intersections
    with older buildings assigned to another square, including secondary IDs.
    """
    columns = ["cell_id", "oid", "anchor", "use", "shop", "amenity", "x", "y",
               "prob", "from_elsewhere"]
    if (objects[columns].isna().any().any() or objects.oid.duplicated().any()
            or not pd.api.types.is_bool_dtype(objects.anchor)
            or not objects.use.isin([-1, 0, 1]).all()
            or not np.isfinite(objects[["prob", "from_elsewhere", "x", "y"]]).all().all()
            or (objects.prob <= 0).any() or (objects.from_elsewhere < 0).any()
            or (objects.from_elsewhere > objects.prob + 1e-8).any()):
        raise ValueError("Invalid weighted building overlay")
    prior = objects[["x22", "y22", "prob22"]]
    moved = (np.isfinite(prior).all(axis=1) & objects.prob22.gt(0)
             & (objects.x.ne(objects.x22) | objects.y.ne(objects.y22)))
    other = (objects.use.eq(0) | objects.shop.ne("")
             | ~objects.amenity.isin(["", "nursing_home"]))
    other &= objects.anchor & objects.use.ne(1)
    return objects.assign(moved=moved, other=other).groupby("cell_id").agg(
        weight_after=("prob", "sum"), inherited_across=("from_elsewhere", "sum"),
        all_moved=("moved", "all"), other_use=("other", "all"),
    )


def areas(cells, weights, zones):
    """Exclude split district assignments and preserve separate stock boundaries."""
    whole = weights[~weights.cell_id.duplicated(keep=False) & weights.weight.eq(1)]
    keys = cells[[h.ARS]].copy()
    tables = [(weights.cell_id, whole.set_index("cell_id").district)]
    if zones is not None:
        tables.append((zones.index, zones.district))
    for i, (included, labels) in enumerate(tables):
        mapped = cells[h.CELL].isin(included)
        if mapped.groupby(cells[h.ARS]).nunique().gt(1).any():
            raise ValueError("Incomplete district coverage for site transfers")
        keys[str(i)] = cells[h.CELL].map(labels).where(mapped, "")
    return keys.groupby(list(keys)).ngroup()


def transfers(cells, evidence, district, pooled, baseline, year, grid_sha256):
    """Plan bounded transfers as (source index, receiver index, fraction of source).

    Evidence aggregates the positively weighted objects in each cell. Only the
    inherited part is suspect. A changed outline is not evidence of demolition.
    """
    flags = ["osm_home", "other_use", "all_moved"]
    amounts = ["local_housing_m2", "weight_before", "weight_after", "inherited_across"]
    if (not {"cell_id", "ars", "year", "grid_sha256", *flags, *amounts} <= set(evidence)
            or not cells[h.CELL].is_unique or not evidence.cell_id.is_unique
            or set(evidence.cell_id) != set(cells[h.CELL])):
        raise ValueError("Expected one site evidence row per grid cell")
    e = evidence.set_index("cell_id").loc[cells[h.CELL]].set_axis(cells.index)
    if (e.isna()[["ars", "year", "grid_sha256", *flags, *amounts]].any().any()
            or not e.ars.eq(cells[h.ARS]).all() or not e.year.eq(year).all()
            or not e.grid_sha256.eq(grid_sha256).all()
            or any(not pd.api.types.is_bool_dtype(e[k]) for k in flags)
            or any(not pd.api.types.is_numeric_dtype(e[k]) or pd.api.types.is_bool_dtype(e[k])
                   for k in amounts)
            or not np.isfinite(e[amounts]).all().all() or (e[amounts] < 0).any().any()
            or (e.inherited_across > e.weight_after + 1e-8).any()):
        raise ValueError("Invalid site evidence or mismatched annual grid")

    eligible = (~pooled & district.notna() & cells.outside_estimate.eq(0) & cells.unresolved.eq(0)
                & cells.adult_shortfall.le(1e-9) & cells[h.POP].gt(0)
                & cells[h.HH_ADJ_100].gt(0))
    source = (eligible & ~cells.has_reference_2022 & e.local_housing_m2.eq(0)
              & ~e.osm_home & e.other_use & e.all_moved & e.weight_before.eq(0)
              & e.inherited_across.gt(0) & e.weight_after.gt(0))
    receiver = eligible & cells.has_reference_2022 & e.local_housing_m2.gt(0)
    # Use the remaining room after district calibration, not another five percent.
    cols = [h.POP, h.HH_ADJ_100, "dwellings"]
    room = ((1 + cal.CAP) * baseline[cols] - cells[cols]).clip(lower=0.)
    if "dwelling_site_limit" in cells:
        site_room = (cells.dwelling_site_limit.fillna(np.inf) - cells.dwellings).clip(lower=0.)
        room["dwellings"] = np.minimum(room.dwellings, site_room)
    moves = []
    for i in cells.loc[source].sort_values(h.CELL).index:
        row = cells.loc[i]
        within = receiver & cells[h.ARS].eq(row[h.ARS]) & district.eq(district.at[i])
        remaining = min(1., e.at[i, "inherited_across"] / e.at[i, "weight_after"])
        same = cells[h.PARENT].eq(row[h.PARENT])
        for where in (within & same, within & ~same):
            if remaining <= 1e-12:
                break
            capacity = room.loc[where].div(row[room.columns].astype(float)).min(axis=1)
            capacity = capacity[capacity > 0]
            total = capacity.sum()
            if total <= 0:
                continue
            share = min(remaining, total)
            fractions = capacity * (share / total)
            moves.extend((i, j, ratio) for j, ratio in fractions.items())
            used = np.outer(fractions, row[room.columns].to_numpy(dtype=float))
            room.loc[fractions.index] = (room.loc[fractions.index] - used).clip(lower=0.)
            remaining -= share
    return moves


def apply(cells, soft, moves):
    """Move complete household profiles and their child controls together."""
    fields = list(dict.fromkeys([*cal.AGETOTAL, *cal.HH, "dwellings"]))
    fields += [k for k in ("minor_families_prior", "minor_families_capped") if k in cells]
    children = ["with_minors_by_size", "with_minors_soft"]
    plan = pd.DataFrame(moves, columns=["source", "receiver", "fraction"])
    for i, group in plan.groupby("source"):
        ids = [i, *group.receiver]
        shares = group.fraction.to_numpy()
        total = min(1., shares.sum())
        factors = np.r_[1 - total, shares / shares.sum() * total]
        # Donors have no census reference. Receivers are disjoint from donors.
        for frame, rows, columns in [(cells, ids, fields),
                                     (soft, cells.loc[ids, h.CELL], children)]:
            data = frame.loc[rows, columns].to_numpy(dtype=float, copy=True)
            addition = np.outer(factors, data[0])
            data[0] = 0.
            frame.loc[rows, columns] = data + addition
    changed = pd.unique(plan[["source", "receiver"]].to_numpy().ravel())
    if len(changed):
        z = cells.loc[changed]
        cells.loc[changed, "dwelling_shortfall"] = (z[h.HH_ADJ_100] - z.dwelling_prior).clip(lower=0)
        cells.loc[changed, "uncovered_households"] = (z[h.HH_ADJ_100] - z.dwellings).clip(lower=0)
        cells.loc[changed, "spatial_model"] = "bounded_site_transfer"
    return plan
