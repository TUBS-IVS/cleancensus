"""Residents of every cell by sex and single age.

The residents of the census grow older, follow the change of the buildings and the vacancy of their town, and change
their homes (``ages``). Care homes that still exist keep their residents. The official residents of every municipality
by sex and age band hold at every step.
"""
import json

import geopandas as gp
import numpy as np
import pandas as pd
import scipy.sparse as sp
import shapely as sh

from .. import ages, households as h, population as pop
from ..conservative import profiles
from ..controls import AGE_MIN, SEX
from ..trends import stabilize_care
from .inputs import BRAUNSCHWEIG, SALZGITTER, WOLFSBURG

YEAR = 2025
YEARS = YEAR - 2022
WIDTHS = np.tile(np.diff([*AGE_MIN, 101]), 2)
NOBODY = 1e-8
WITHOUT_2022 = (BRAUNSCHWEIG,)  # no table by district and age for the end of 2022, so the level of 2024 counts there
TEN_KM = "GITTER_ID_10km"
XY = ["x_mp_100m", "y_mp_100m"]
REGION_TYPES = ["RegioStaR2", "RegioStaR7"]
PROFILE = [h.HH_ADJ_100, *h.SIZE, *h.LIVING, *h.FAMILY, *h.SENIOR, *h.MINORS, h.OWN_100, h.RENT_100]


def divide(a, b, fill=0.0):
    return np.divide(a, b, out=np.full(np.broadcast(a, b).shape, fill, dtype=float), where=np.asarray(b) > 0)


def in_bands(single):
    """Cells x 202 single ages to cells x 34 age bands."""
    return np.add.reduceat(single.reshape(-1, 2, 101), AGE_MIN, axis=2).reshape(-1, 34)


def in_single_ages(single, bands):
    """Back to single ages with the profile of the cell, or of the municipality where the cell had nobody."""
    initial = in_bands(single)
    missing = (initial == 0) & (bands > 0)
    weights = np.divide(bands, initial, out=np.zeros_like(bands), where=initial > 0)
    result = single * np.repeat(weights, WIDTHS, axis=1)
    if missing.any():
        totals = initial.sum(axis=0)
        factor = np.divide(np.where(missing, bands, 0), totals, out=np.zeros_like(bands), where=totals > 0)
        result += np.repeat(factor, WIDTHS, axis=1) * single.sum(axis=0)
    if np.max(np.abs(in_bands(result) - bands)) >= 1e-8:
        raise ValueError("Single ages do not add up to their bands")
    return result


def follow_buildings(base, before, after, start, cap):
    """Move residents (cells x bands) like the building weights moved beyond what ageing explains.

    ``start`` holds the residents of the census. A cell changes by at most its residents or ``cap``. Cells whose
    weight is gone keep their residents. The bands of the municipality stay.
    """
    total = base.sum(axis=1)
    missing = np.isnan(before) | np.isnan(after)
    keep = ~missing & ~((after == 0) & (total > 0) & ~missing)
    target = base[keep].sum(axis=0)
    mass = target.sum()
    b, b0 = total[keep], start[keep]
    a0, a1 = before[keep], after[keep]
    if min(mass, a0.sum(), a1.sum(), b0.sum()) <= 0:
        raise ValueError("No buildings or residents to compare")
    delta = mass * (a1 / a1.sum() - a0 / a0.sum() - (b / mass - b0 / b0.sum()))
    limit = np.maximum(b, cap)
    desired = np.maximum(0.0, b + np.clip(delta, -limit, limit))
    desired *= mass / desired.sum()
    typical = base.sum(axis=0) / total.sum()
    prior = np.divide(base[keep], b[:, None], out=np.tile(typical, (len(b), 1)), where=b[:, None] > 0) * desired[:, None]
    empty = (prior.sum(axis=0) == 0) & (target > 0)
    prior[:, empty] = desired[:, None] / mass * target[empty]
    sums = prior.sum(axis=0)
    prior *= np.divide(target, sums, out=np.zeros_like(target), where=sums > 0)
    out = base.copy()
    out[keep] = prior
    return out


def refill(bands, factor):
    """Scale the cells by ``factor`` and every band back to its total."""
    x = bands * factor[:, None]
    return x * np.divide(bands.sum(0), x.sum(0), out=np.ones(bands.shape[1]), where=x.sum(0) > 0)


def reliance(growth, construction, vacancy):
    """How far residents follow buildings and vacancy. A town that loses residents and builds little mostly ages."""
    growth = np.asarray(growth)
    return np.minimum(1.0, divide(np.maximum(growth, 0) + construction, vacancy + np.maximum(-growth, 0), 1.0))


def grow_older(cells, targets):
    """Residents at the end of the year if nobody had moved, scaled to the official age bands."""
    area = pd.Index(cells[h.ARS].unique())
    wanted = targets.reindex(pd.MultiIndex.from_product([area, SEX, AGE_MIN])).to_numpy(float).reshape(-1, 2, len(AGE_MIN))
    values = cells[h.AGES].to_numpy(dtype=float, copy=True).reshape(-1, 2, 101)
    if not np.isfinite(wanted).all() or not np.isfinite(values).all() or (values < 0).any():
        raise ValueError("Missing or invalid ages")
    for ars, rows in cells.groupby(h.ARS).indices.items():
        values[rows], _ = pop._calibrate(values[rows], wanted[area.get_loc(ars)], YEAR, "cohort", np.zeros(len(rows)))
    return values


def census(inputs):
    """Census cells of the region in their municipality of 2025."""
    keys = inputs.csv("cells/keys.csv").set_index(h.CELL, verify_integrity=True)
    grid = inputs.parquet("cells/census_2022.parquet", columns=json.loads(inputs.path("cells/columns.json").read_text()))
    cells = grid.set_index(h.CELL, drop=False, verify_integrity=True).loc[keys.index].copy()
    if not cells[h.ARS].eq(keys[h.ARS]).all() or keys.unresolved.any():
        raise ValueError("The municipality keys belong to another grid")
    cells["target_ars"] = keys.target_ars
    cells["geo_method"] = keys.method
    types = inputs.csv("cells/region_types.csv").set_index(h.ARS)
    for field in REGION_TYPES:
        cells[field] = cells.target_ars.map(types[field])
    cells[h.ARS] = cells.target_ars
    return cells.reset_index(drop=True)


def district_shares(cells, shapes):
    """Share of every cell (id, ars, x, y) in the districts by area, the nearest district for cells outside all of them."""
    poly = shapes.geometry.array
    tree = sh.STRtree(poly)
    points = sh.points(cells.x, cells.y)
    box = np.asarray(sh.box(cells.x - 50, cells.y - 50, cells.x + 50, cells.y + 50))
    i, j = tree.query(box, predicate="intersects")
    a = sh.area(sh.intersection(box[i], poly[j]))
    good = a > 1e-6
    i, j, a = i[good], j[good], a[good]
    a /= np.bincount(i, a, minlength=len(cells))[i]
    other = np.flatnonzero(np.bincount(i, minlength=len(cells)) == 0)
    j, i = np.r_[j, tree.nearest(points[other])], np.r_[i, other]
    return pd.DataFrame({
        "cell_id": cells.id.to_numpy()[i], "ars": cells.ars.to_numpy()[i], "district": shapes.name.to_numpy()[j],
        "weight": np.r_[a, np.ones(len(other))],
        "nearest_only": np.r_[np.zeros(len(a), bool), np.ones(len(other), bool)]})


def town_shapes(inputs, city):
    shapes = gp.read_parquet(inputs.path("districts/shapes.parquet"), columns=["city", "district", "geometry"])
    return shapes[shapes.city.eq(city)].rename(columns={"district": "name"}).reset_index(drop=True)


def follow_registers(inputs, table, start, values, unclear):
    """Carry the residents by district and age of three town registers to the cells. See ``ages.register_goal``.

    Returns the residents and, by town, how its register was used. Districts with suppressed values have no goal.
    """
    seen, notes = inputs.csv("districts/registers_by_age.csv"), {}
    last, first = f"{YEAR - 1}-12-31", "2022-12-31"
    if seen.date.max() != last:
        raise ValueError("The registers by age have to end one year before the estimate")
    for (ars, city), register in seen.groupby(["ars", "city"]):
        rows = np.flatnonzero(table.ars.eq(ars))
        cells = table.iloc[rows].rename(columns={"cell_id": "id"})[["id", "ars", "x", "y"]].reset_index(drop=True)
        links = district_shares(cells, town_shapes(inputs, city))
        links_all = links.district.nunique()
        years = {date: t.pivot(index="district", columns="age", values="residents").dropna()
                 for date, t in register.groupby("date")}
        if last not in years or (first not in years) != (ars in WITHOUT_2022):
            raise ValueError(f"The register of {city} by age needs the end of {YEAR - 1} and of 2022")
        now, before = years[last], years.get(first)
        known = now.index if before is None else now.index.intersection(before.index)
        names = [name for name in sorted(links.district.unique()) if name in known]
        if len(names) != len(known):
            raise ValueError(f"Unknown districts in the register of {city}")
        links = links[links.district.isin(names)]
        share = sp.csr_matrix(
            (links.weight, (pd.Index(cells.id).get_indexer(links.cell_id), pd.Index(names).get_indexer(links.district))),
            shape=(len(rows), len(names)))
        goal = ages.register_goal(start[rows], values[rows], share, names, now, years=YEARS - 1, before=before,
                                  unclear=unclear[rows])
        values[rows] = ages.to_districts(values[rows], share, goal, list(now.columns))
        gap = np.abs(ages._by_district(values[rows], share, list(now.columns)) - goal).max()
        notes[city] = dict(compared_with="level" if before is None else "change since 2022", districts=len(names),
                           without_goal=int(links_all - len(names)), age_groups=len(now.columns), largest_gap=float(gap))
    return values, notes


def who_lives_where(inputs, table, source, cohort):
    """Ages of the residents of the cells in the building weights. Their number stays. Returns the table and notes on the registers."""
    shape = (len(table), 2, 101)
    values, known = table[h.AGES].to_numpy(float).reshape(shape), table.original.to_numpy()
    start, aged = np.zeros(shape), np.zeros(shape)
    start[known] = source.loc[table.cell_id[known], h.AGES].to_numpy(float).reshape(-1, 2, 101)
    aged[known] = cohort.loc[table.cell_id[known]].to_numpy(float).reshape(-1, 2, 101)
    homes = np.zeros(len(table))
    homes[known] = source.loc[table.cell_id[known], h.HH_ADJ_100].to_numpy(float)
    unclear = ages.no_guide(start, homes)
    new = ages.rearrange(start, aged, values, pd.factorize(table.ars)[0], years=YEARS, unclear=unclear)
    new, notes = follow_registers(inputs, table, start, new, unclear)
    if np.abs(new.sum((1, 2)) - values.sum((1, 2))).max() > 1e-6:
        raise ValueError("The ages changed the residents of a cell")
    ages_now = pd.DataFrame(new.reshape(len(table), -1), columns=h.AGES, index=table.index)
    return pd.concat([table.drop(columns=h.AGES), ages_now], axis=1), notes | {"cells that only grow older": int(unclear.sum())}


def by_buildings(inputs, cells, targets):
    """Residents of census cells and of cells with new homes, by the building weights."""
    signals = inputs.parquet("buildings/weights.parquet")
    if not np.isfinite(signals[["w22", "w25"]]).all().all():
        raise ValueError("Invalid building weights")
    original = signals.loc[signals.original]
    # The weights were made before the review of some municipalities. They keep their own keys up to the end of this step.
    source = cells.set_index(h.CELL, drop=False, verify_integrity=True).reindex(original.cell_id)
    lost = source[h.POP].isna().to_numpy()
    if lost.any():
        grid = inputs.parquet("cells/census_2022.parquet", columns=[h.CELL, h.POP, h.HH_ADJ_100, *h.AGES])
        rest = grid.set_index(h.CELL, drop=False).loc[original.cell_id[lost]]
        source.loc[lost, rest.columns] = rest
    source[h.ARS] = original.ars.to_numpy()
    np.testing.assert_array_equal(source[h.POP], original.v9)
    cohort = pd.DataFrame(grow_older(source, targets).reshape(len(source), -1), index=source.index)
    largest = in_bands(source.loc[source[h.ARS] == BRAUNSCHWEIG, h.AGES].to_numpy(float)).sum(1)
    cap = np.quantile(largest[largest > 0], 0.99)
    markets = inputs.csv("towns/markets.csv").set_index("ars")
    mix = pd.Series(reliance(markets.growth, markets.built / markets.occupied, markets.active_share), index=markets.index)
    pieces = []
    for ars, group in signals.groupby("ars"):
        single = cohort.reindex(group.cell_id, fill_value=0.0).to_numpy(float)
        moved = follow_buildings(in_bands(single), group.w22.to_numpy(), group.w25.to_numpy(), group.v9.to_numpy(), cap)
        moved = refill(moved, 1 + group.market.iat[0] * group.potential.to_numpy())
        values = single * (1 - mix[ars]) + in_single_ages(single, moved) * mix[ars]
        meta = group[["cell_id", "ars", "original", "x", "y"]].copy()
        meta["km_id"] = ("CRS3035RES1000mN" + (meta.y // 1000 * 1000).astype(str)
                         + "E" + (meta.x // 1000 * 1000).astype(str))
        keep = group.original | (values.sum(1) > NOBODY)
        pieces.append(pd.concat([meta, pd.DataFrame(values, index=meta.index, columns=h.AGES)], axis=1)[keep])
    table, notes = who_lives_where(inputs, pd.concat(pieces, ignore_index=True), source, cohort)
    table = table.set_index("cell_id")
    moved = inputs.csv("cells/reassigned.csv").set_index("cell_id").ars
    table = table.drop(index=moved.index[moved.isna()].intersection(table.index))
    both = moved.dropna().index.intersection(table.index)
    table.loc[both, "ars"] = moved[both]
    return table, notes


def _bands_by_town(values, index):
    groups = np.zeros((index.max() + 1, 2, len(AGE_MIN)))
    np.add.at(groups, index, np.add.reduceat(values, AGE_MIN, axis=2))
    return groups


def add_cells(cells, aged, table):
    """Append the cells with new homes and give every cell its residents, scaled to the official age bands.

    A census cell without residents, households and dwellings stays empty, also if the map shows new homes there. The
    third result counts these cells and the residents the building weights would have placed in them.
    """
    extra = table[~table.original]
    if extra.index.isin(cells[h.CELL]).any():
        raise ValueError("A new cell is part of the census")
    new = extra.reindex(columns=cells.columns, fill_value=0).copy()
    new[h.CELL] = extra.index
    new[h.ARS] = new["target_ars"] = extra.ars
    new[h.PARENT] = extra.km_id
    new[TEN_KM] = (extra.index.str.replace("RES100m", "RES10000m", regex=False)
                   .str.replace(r"\d{4}E", "0000E", regex=True).str.replace(r"\d{4}$", "0000", regex=True))
    new["geo_method"] = "annual_support"
    new[XY] = extra[["x", "y"]].to_numpy(dtype="int64")
    for field in REGION_TYPES:
        common = cells.groupby(h.ARS)[field].agg(lambda s: s.value_counts().index[0] if s.notna().any() else np.nan)
        new[field] = new[h.ARS].map(common)
    new[h.AGES] = 0.0
    everyone = pd.concat([cells, new], ignore_index=True)
    chosen = everyone[h.CELL].isin(table.index).to_numpy()
    index, _ = pd.factorize(everyone[h.ARS])
    values = np.zeros((len(everyone), 2, 101))
    values[:len(cells)] = aged
    np.testing.assert_array_equal(table.loc[everyone.loc[chosen, h.CELL], "ars"], everyone.loc[chosen, h.ARS])
    goals = _bands_by_town(values[chosen], index[chosen])
    estimate = table.loc[everyone.loc[chosen, h.CELL], h.AGES].to_numpy(dtype=float).reshape(-1, 2, 101)
    closed = (everyone[h.POP].eq(0) & everyone[h.HH_ADJ_100].eq(0) & everyone[h.DWELLINGS_BY_TYPE].le(0)
              & ~everyone.geo_method.eq("annual_support"))
    shut = closed.to_numpy()[chosen]
    left_out = dict(cells=int((estimate[shut].sum((1, 2)) > 0).sum()), residents=float(estimate[shut].sum()))
    estimate[shut] = 0
    have = _bands_by_town(estimate, index[chosen])
    if ((have == 0) & (goals > 1e-8)).any():
        raise ValueError("An age band of a municipality has no cell left")
    estimate *= h._ratio(goals, have)[index[chosen]][:, :, pop.GROUP]
    values[chosen] = estimate
    return everyone, values, left_out


def keep_care_homes(inputs, cells, values):
    """Homes on both maps keep the ages of the census. Returns the residents and the share that lives there."""
    def places(year):
        data = inputs.parquet(f"care/sites_{year}.parquet")
        return data[data.use.isin(["care", "group"])].drop_duplicates(["id", "key"])

    both = places(2022).merge(places(YEAR), on=["id", "key", "use", "ars"])
    use = cells[h.CELL].map(both.sort_values("use").drop_duplicates("id").set_index("id").use)
    use = use.where(cells[h.OUTSIDE].gt(0))
    before = cells[h.AGES].to_numpy(dtype=float).reshape(-1, 2, 101)
    share = h._ratio(cells[h.OUTSIDE].to_numpy(), cells[h.POP].to_numpy()).clip(0, 1)
    senior = h._ratio(before[:, :, 65:].sum((1, 2)), before.sum((1, 2)))
    homes = use.eq("care") | (use.eq("group") & (senior >= 0.5))
    return stabilize_care(cells, values, cells.loc[homes, h.CELL]), share * np.asarray(homes)


def borrow_profiles(cells, prior, values):
    """Cells with residents and no households in the census get the households of their km square or municipality."""
    new = (cells.geo_method.eq("annual_support")
           | (cells[h.POP].eq(0) & cells[h.HH_ADJ_100].eq(0) & (values.sum((1, 2)) > 0) & cells[h.DWELLINGS_BY_TYPE].gt(0)))
    if not new.any():
        return
    fields = [field for field in PROFILE if field in cells]
    donors = cells[h.HH_ADJ_100].gt(0) & cells[h.POP].gt(cells[h.OUTSIDE])
    source = cells.loc[donors, [h.ARS, h.PARENT, *fields]].copy()
    source["weight"] = cells.loc[donors, h.POP] - cells.loc[donors, h.OUTSIDE]
    need = cells.loc[new, [h.ARS, h.PARENT]].copy()
    need["people"] = values[new].sum((1, 2))
    for keys in ([h.ARS, h.PARENT], [h.ARS]):
        support = need.join(source.groupby(keys)[[*fields, "weight"]].sum(), on=keys)
        known = support[support.weight.gt(0)]
        prior.loc[known.index, fields] = known[fields].mul(known.people / known.weight, axis=0)
        need = need[~need.index.isin(known.index)]
    if len(need) or not prior.loc[new, h.HH_ADJ_100].gt(0).all():
        raise ValueError("No household profile for a new cell")


def household_prior(inputs, cells, values):
    """Census households as the starting point of the fit, filled in where a cell has residents but no profile."""
    evidence = inputs.csv("profiles/evidence.csv").set_index("id").evidence
    homes = set(inputs.csv("profiles/imputed.csv").cell_id)
    homes |= set(evidence.index[evidence.isin(["residential", "dwelling", "dated", "household"])])
    prior, _ = profiles(cells, homes.intersection(cells[h.CELL]))
    rounding = set(evidence.index[evidence == "residual"])
    no_homes = set(evidence.index[evidence == "outside_proxy"])
    special = cells[h.CELL].isin(rounding | no_homes)
    prior.loc[special, h.OUTSIDE] = cells.loc[special, h.POP]
    borrow_profiles(cells, prior, values)
    return prior, rounding, no_homes


def describe(cells, prior, values, care, rounding, no_homes, edge):
    """One row per cell for the export: residents inside and outside households and where the numbers come from."""
    residents = values.sum((1, 2))
    share = np.minimum(1, h._ratio(prior[h.OUTSIDE].to_numpy(), cells[h.POP].to_numpy()))
    new = cells.geo_method.eq("annual_support")
    missing = prior[h.HH_ADJ_100].eq(0)
    about = pd.DataFrame({
        "residents": residents, "outside_estimate": residents * share, "assignment_method": cells.geo_method,
        "spatial_model": "adaptive", "has_reference_2022": ~new, "care_turnover": care > 0,
        "complete_parent": ~cells[h.PARENT].isin(edge)})
    about["private_estimate"] = residents - about.outside_estimate
    if about.private_estimate[missing].gt(1e-7).any():
        raise ValueError("Residents of private households without a household profile")
    about["profile_method"] = np.select(
        [new, cells[h.POP].eq(0) & (residents > NOBODY), cells[h.CELL].isin(rounding), cells[h.CELL].isin(no_homes),
         cells[h.HH_ADJ_100].eq(0) & ~missing, missing & about.outside_estimate.gt(0), about.private_estimate.gt(0)],
        ["annual", "reoccupied", "precision", "outside_proxy", "borrowed", "outside", "reference"], default="empty")
    return about


def estimate(inputs):
    """Returns the cells with their census columns, the household prior, residents (cells x 2 x 101), ``describe`` and notes.

    Census cells that are not in the building weights (65 cells, mostly of unincorporated areas) only grow older.
    """
    targets = inputs.parquet("towns/age_targets.parquet").set_index(["ars", "sex", "age_min"], verify_integrity=True).residents
    cells = census(inputs)
    table, notes = by_buildings(inputs, cells, targets)
    cells, values, left_out = add_cells(cells, grow_older(cells, targets), table)
    notes["new homes in empty census cells, left out"] = left_out
    values, care = keep_care_homes(inputs, cells, values)
    prior, rounding, no_homes = household_prior(inputs, cells, values)
    edge = inputs.csv("cells/edge_squares.csv")
    edge = edge.loc[edge.other_region | edge.incomplete, "parent"]
    about = describe(cells, prior, values, care, rounding, no_homes, edge)
    towns = pd.factorize(cells[h.ARS])
    wanted = targets.reindex(pd.MultiIndex.from_product([towns[1], SEX, AGE_MIN])).to_numpy(float)
    np.testing.assert_allclose(_bands_by_town(values, towns[0]).ravel(), wanted, rtol=0, atol=1e-6)
    return cells, prior, values, about, notes


def districts(inputs, cells):
    """Share of every cell in the published districts, and one district per cell for the dwellings of two towns."""
    links, zones = [], {}
    shapes = gp.read_parquet(inputs.path("districts/shapes.parquet"), columns=["city", "district", "geometry"])
    prior = inputs.csv("districts/prior_2024.csv")
    for ars, city in prior[["ars", "city"]].drop_duplicates().itertuples(index=False):
        town = cells.loc[cells[h.ARS].eq(ars), [h.CELL, h.ARS, *XY]].copy()
        town.columns = ["id", "ars", "x", "y"]
        own = shapes[shapes.city.eq(city)].rename(columns={"district": "name"}).reset_index(drop=True)
        links.append(district_shares(town, own).assign(municipality=city, anchored_2022=False))
        if ars in (SALZGITTER, WOLFSBURG):
            nearest = sh.STRtree(own.geometry.array).nearest(sh.points(town.x, town.y))
            zones[ars] = pd.Series(own.name.to_numpy()[nearest], index=town.id.to_numpy(), name="district")
    table = pd.concat(links, ignore_index=True)
    if set(map(tuple, table[["ars", "district"]].drop_duplicates().to_numpy())) != set(map(tuple, prior[["ars", "district"]].to_numpy())):
        raise ValueError("A district has no cell")
    return table, zones
