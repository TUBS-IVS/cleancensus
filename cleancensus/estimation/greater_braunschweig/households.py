"""Private households of every cell for the residents of the estimate.

The census gives the household size of every age and sex by municipality. These shares are set to the households of
CleanCensus 2022 and then follow the national change of the microcensus. The fit keeps the residents of every cell.
"""
import numpy as np
import pandas as pd

from .. import calibration, households as h, regional
from ..controls import SEX
from ..trends import AGE_CUTS, census_anchor, membership_trend
from .inputs import SALZGITTER

YEAR = 2025
LOWER_SAXONY = "03"


def census_members(inputs, areas):
    """Residents by municipality of 2025, sex and age, and household size in the census. Split municipalities keep their old key."""
    mapping = inputs.csv("households/blocks.csv", usecols=["year", "ars", "block"])
    old, new = (mapping[mapping.year == year].set_index("ars", verify_integrity=True).block
                for year in (2022, 2025))
    split = new.duplicated(keep=False)
    target = pd.Series(new.index, index=new.to_numpy())[~split.to_numpy()]
    assignments = old.map(target)
    divided = old.isin(new[split])
    assignments.loc[divided] = old.index[divided]
    if areas.difference(assignments).size or areas.difference(new.index).size:
        raise ValueError("Unknown municipality in the household table of the census")
    counts = inputs.parquet("households/sizes_by_age.parquet")
    counts["ars"] = counts.ars.map(assignments)
    counts["sex"] = counts.sex.map({"GESM": "male", "GESW": "female"})
    total = counts.groupby(["ars", "sex", "age", "size"])["count"].sum(min_count=1).unstack()
    rows = pd.MultiIndex.from_product([areas, h.SEX, h.BANDS])
    return np.nan_to_num(total.reindex(index=rows, columns=h.CODES).to_numpy().reshape(len(areas), 22, 6))


def size_shares(members, county):
    """Household sizes by age and sex. Empty rows follow the county, and Germany where the county has nobody either."""
    area = pd.factorize(np.asarray(county, dtype=object))[0]
    totals = np.zeros((area.max() + 1, 22, 6))
    np.add.at(totals, area, members)
    group = totals[area]
    group = np.where(group.sum(2, keepdims=True) > 0, group, members.sum(axis=0))
    group /= group.sum(2, keepdims=True)
    data = np.where(members.sum(2, keepdims=True) > 0, members, group)
    return data / data.sum(2, keepdims=True)


def _exposure(values, ars, areas):
    counts = np.add.reduceat(values, h.BANDS, axis=2).reshape(len(values), 22)
    result = np.zeros((len(areas), 22))
    np.add.at(result, areas.get_indexer(ars), counts)
    return result


def national_change(inputs):
    table = inputs.csv("households/national_ages.csv")
    table = table[table.year.isin([2022, YEAR])].copy()
    table["age_min"] = np.take(AGE_CUTS, np.searchsorted(AGE_CUTS, table.age_min, side="right") - 1)
    return table.groupby(["year", "age_min"], as_index=False)[["n1", "n2", "n3", "n4", "n5plus"]].sum()


def shares_2025(inputs, cells, prior, values, *, trend=True):
    """Household size by municipality, age and sex, and the official dwellings of all municipalities."""
    every = inputs.csv("towns/dwellings.csv").set_index("ars").sort_index()
    base = size_shares(census_members(inputs, every.index), every.index.str[:5])
    towns = inputs.csv("towns/households_2022.csv").set_index("ars")
    areas = towns.index
    if set(areas) != set(cells[h.ARS]):
        raise ValueError("Household totals and cells cover different municipalities")
    shares = base[every.index.get_indexer(areas)]
    private = np.where(prior[h.HH_ADJ_100].gt(0),
                       1 - np.minimum(1, h._ratio(prior[h.OUTSIDE].to_numpy(), prior[h.POP].to_numpy())), 0.0)
    before = cells[h.AGES].to_numpy(float).reshape(-1, 2, 101)
    then = _exposure(before * private[:, None, None], cells[h.ARS], areas)
    now = _exposure(values * private[:, None, None], cells[h.ARS], areas)
    sizes = cells.groupby(h.ARS)[h.SIZE].sum().loc[areas].to_numpy(float)
    shares = census_anchor(shares, then, sizes, towns.households_cleancensus_2022.to_numpy(), towns.open_size_mean.to_numpy())
    if trend:
        context = towns[["dwellings", "open_size_mean"]].assign(group=areas.str[:5])
        shares, _ = membership_trend(shares, now, context, None, national_change(inputs), year=YEAR, anchor="change")
    return pd.Series(list(shares), index=areas), every.dwellings_2025


def _register(cells, values):
    """Residents in the long form of ``households.fit_private``."""
    n = len(cells)
    return pd.DataFrame({
        "cell_id": pd.Categorical(cells[h.CELL]).repeat(202), "ars": pd.Categorical(cells[h.ARS]).repeat(202),
        "sex": pd.Categorical.from_codes(np.tile(np.repeat([0, 1], 101), n), categories=h.SEX),
        "age": np.tile(np.arange(101, dtype="int16"), 2 * n), "residents": values.ravel(),
        "year": np.full(n * 202, YEAR, dtype="int16"),
        "method": pd.Categorical.from_codes(np.zeros(n * 202, dtype="int8"), categories=["cohort_care_adaptive"])}, copy=False)


def _rates(cells, shares):
    areas = cells[h.ARS].unique()
    data = pd.MultiIndex.from_product([areas, h.SEX, h.BANDS, h.CODES],
                                      names=["ars", "sex", "lower_age", "size_code"]).to_frame(index=False)
    data["persons"] = np.stack(shares.loc[areas].to_list()).ravel()
    return data


def spare_dwellings_salzgitter(inputs, cells, links, zones):
    """Spread the empty dwellings of Salzgitter like the dwellings by district at the end of 2024."""
    mask = cells[h.ARS].eq(SALZGITTER)
    town = cells.loc[mask]
    stock = inputs.csv("districts/dwellings_salzgitter_2024.csv").set_index("district", verify_integrity=True)
    weights = calibration.weights_for(town, stock, links[links.ars.eq(SALZGITTER)])
    zone = stock.index.get_indexer(zones[SALZGITTER].loc[town[h.CELL]])
    units, homes = town.dwellings.to_numpy(), town[h.HH_ADJ_100].to_numpy()
    spare = np.maximum(0.0, units - homes)
    available = np.bincount(zone, weights=spare, minlength=len(stock))
    target = stock.units2024.to_numpy(float)
    delta = target * (units.sum() / target.sum()) - weights @ units
    amount = np.where(available > 0, np.maximum(0.0, available + delta), 0.0)
    if zone.min() < 0 or amount.sum() <= 0 or units.sum() < homes.sum():
        raise ValueError("The dwellings of Salzgitter cannot be spread")
    amount *= (units.sum() - homes.sum()) / amount.sum()
    cells.loc[mask, "dwellings"] = homes + spare * h._ratio(amount, available)[zone]
    cells["uncovered_households"] = (cells[h.HH_ADJ_100] - cells.dwellings).clip(lower=0)


def fit(inputs, cells, prior, values, about, links, zones, *, trend=True):
    shares, dwellings = shares_2025(inputs, cells, prior, values, trend=trend)
    fitted = h.fit_private(cells, _register(cells, values), _rates(cells, shares), prior_cells=prior, balance_adults=True,
                           baseline_label="cleancensus_2022")
    h.fit_dwellings(fitted, dwellings)
    for name, expected in ((h.POP, "residents"), ("private_estimate",) * 2, ("outside_estimate",) * 2):
        np.testing.assert_allclose(fitted[name], about[expected], rtol=0, atol=1e-6)
    for name in ("assignment_method", "spatial_model", "has_reference_2022", "profile_method", "care_turnover", "complete_parent"):
        fitted[name] = about[name]
    spare_dwellings_salzgitter(inputs, fitted, links, zones)
    h.check_private(fitted)
    return fitted


def _minor_limits(controls):
    """Fewest and most households with minors if every household has an adult."""
    size = controls[["hh_6plus", "hh_5", "hh_4", "hh_3", "hh_2"]].to_numpy()
    members = controls.size_6plus_members.to_numpy()
    minors = (controls.private_estimate - controls.adults).clip(lower=0.0).to_numpy()
    capacity = size * np.array([5.0, 4.0, 3.0, 2.0, 1.0])
    capacity[:, 0] = np.maximum(members - size[:, 0], 0.0)
    if np.max(minors - capacity.sum(1)) >= 1e-7:
        raise ValueError("More minors than places in households")
    taken = np.cumsum(capacity, axis=1) - capacity
    take = (minors[:, None] - taken).clip(min=0)
    fraction = np.divide(take, capacity, out=np.zeros_like(size), where=capacity > 1e-12).clip(0, 1)
    lower = (fraction * size).sum(1)
    upper = np.minimum(minors, size.sum(1))
    return pd.Series(np.minimum(lower, upper), index=controls.index), pd.Series(upper, index=controls.index)


def _within_limits(controls):
    lower, upper = _minor_limits(controls)
    current = controls.with_minors_soft
    if (upper + 1e-7 < current).any() or ((current - lower).groupby(controls.ars).sum() < -1e-7).any():
        raise ValueError("Households with minors exceed their limits")
    excess, spare = (lower - current).clip(lower=0), (current - lower).clip(lower=0)
    balance = excess.groupby(controls.ars).sum() / spare.groupby(controls.ars).sum()
    fixed = (current + excess - spare * controls.ars.map(balance.fillna(0))).clip(lower=lower, upper=upper)
    return pd.DataFrame({"with_minors_soft": current, "with_minors_by_size": fixed, "lower": lower, "upper": upper})


def with_minors(inputs, cells, grid_sha256):
    """Control groups of the fit and their households with minors, by the families per minor of Lower Saxony.

    Cells with fewer adults than households are joined within their km square and municipality.
    """
    label = cells[h.ARS] + "_" + cells[h.PARENT]
    grouped = label.isin(label[cells.adult_shortfall > 1e-7])
    codes = cells[h.CELL].where(~grouped, label)
    keys = pd.DataFrame({"cell_id": cells[h.CELL], "ars": cells[h.ARS], "parent": cells[h.PARENT], "control_id": codes,
                         "resolution": np.where(grouped, "1km_within_ars", "100m")})
    controls, _ = regional.aggregate(cells, keys)
    state = inputs.csv("households/families_2024.csv").set_index("state").loc[LOWER_SAXONY]
    if not cells[h.ARS].str.startswith(LOWER_SAXONY).all():
        raise ValueError("The families per minor only hold for Lower Saxony")
    rate = (state.families_thousand * 1000) / (state.minors_thousand * 1000)
    minors = cells[["private_" + a for a in h.AGES if int(a.split("_")[-1]) < 18]].sum(1).to_numpy()
    cap = np.asarray(np.minimum(minors, np.minimum(
        cells[h.FAMILY[2:4]].sum(1), (cells[h.HH_ADJ_100] - cells[h.SIZE[0]]).clip(lower=0))))
    town, names = pd.factorize(cells[h.ARS])
    goal = np.minimum(rate * np.bincount(town, weights=minors), np.bincount(town, weights=cap))
    low, high = np.zeros(len(names)), np.ones(len(names))
    for _ in range(46):
        middle = (low + high) / 2
        under = np.bincount(town, weights=np.minimum(minors * middle[town], cap)) < goal
        low, high = np.where(under, middle, low), np.where(under, high, middle)
    final = np.minimum(minors * high[town], cap)
    np.testing.assert_allclose(np.bincount(town, weights=final), goal, atol=1e-6, rtol=0)
    controls["with_minors_soft"] = pd.Series(final).groupby(codes).sum()
    minors = _within_limits(controls)
    minors["core_conflict"] = minors.with_minors_by_size - controls[h.FAMILY[2:4]].sum(axis=1) > 1e-7
    minors["year"] = YEAR
    minors["grid_sha256"] = grid_sha256
    return keys, minors
