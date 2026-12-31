"""Private households and annual grids, with baseline observations kept as references."""
import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd

from cleancensus import consistency, shared_groups
from cleancensus.ages_stage import make_fiveclass_bins, make_tenyear_bins
from cleancensus.config import CLEANCENSUS_2022, V9
from cleancensus.harmonization import build_topic_specs_for_level, rake_to_margins
from cleancensus.households import share_singles
from cleancensus.residents_outside import AVERAGE_SIZE, COLUMN as OUTSIDE, RESIDENTS
from cleancensus.tenure import HH_ADJ_100, OWN_100, QUOTE_100, RENT_100
from cleancensus.topics import build_new_topic_specs
from cleancensus.vacancy import DWG_ADJ_100

from .controls import AGE_MIN, SEX
from .population import AGES

CELL, PARENT, ARS = "GITTER_ID_100m", "GITTER_ID_1km", "RegionalSchlüssel_ARS"
POP = "POP_TOTAL_100m_adj"
TOPICS = ("Haushaltsgroesse", "Lebensform", "HH_Familientyp", "HH_Seniorenstatus")
SPECS = {s.name: s for s in build_topic_specs_for_level("100m") + build_new_topic_specs("100m")}
SIZE = list(SPECS[TOPICS[0]].child_cat_cols)
LIVING = shared_groups.living_columns("100m")[:-1]
FAMILY = shared_groups.family_columns("100m")
SENIOR = list(SPECS[TOPICS[3]].child_cat_cols)
HOUSEHOLDS = [SPECS[t].child_row_total_col + "_adj" for t in TOPICS]
DWELLINGS_BY_TYPE = SPECS["Whg_Gebaeudetyp"].child_row_total_col + "_adj"
DWELLING_FIELDS = [DWG_ADJ_100, DWELLINGS_BY_TYPE, *SPECS["Whg_Gebaeudetyp"].child_cat_cols]
MINORS = [f"{name}_mind_1Kind_unter18_Typ_der_Kernfamilie_nach_Kindern_100m-Gitter"
          for name in ("Ehep", "EingetrLP", "NichtehelLG", "Mutter", "Vater")]
BANDS = [0, 3, 6, 15, 18, 25, 30, 40, 50, 65, 75]
CODES = [f"PERSON0{i}" for i in range(1, 6)] + ["PERSON06UM"]
REF = "reference_2022_"


def release_label(version_tag):
    """The short name of a baseline release in column names and texts, e.g. "v10"."""
    return version_tag if version_tag == CLEANCENSUS_2022 else version_tag.split("_", 1)[0]


def _ratio(num, den):
    return np.divide(num, den, out=np.zeros_like(num, dtype=float), where=den > 0)


def _members(ars, private, rates, prior):
    """Keep local baseline size profiles and municipal S01 membership margins by senior status."""
    data = rates.loc[rates.lower_age.notna() & rates.sex.isin(SEX) & rates.ars.isin(ars)]
    if (not data.size_code.isin(CODES).all() or not data.lower_age.isin(BANDS).all()
            or (data.persons.dropna() < 0).any()):
        raise ValueError("Invalid S01 membership rows")
    weights = data.pivot(index=["ars", "sex", "lower_age"], columns="size_code", values="persons")
    if len(weights) * 6 != len(data):
        raise ValueError("Expected six S01 size classes per age and sex")
    # Normalize published numeric members. A dash carries no observed weight.
    weights = weights[CODES].astype(float)
    pooled = weights.groupby(level=["sex", "lower_age"]).transform("sum")
    empty = weights.sum(axis=1).eq(0)
    weights.loc[empty] = pooled.loc[empty]
    weights = weights.div(weights.sum(axis=1), axis=0).fillna(0)
    areas = pd.Index(ars.unique())
    keys = pd.MultiIndex.from_product([areas, SEX, BANDS])
    shares = weights.reindex(keys, fill_value=0).to_numpy().reshape(len(areas), 22, 6)
    counts = np.add.reduceat(private, BANDS, axis=2).reshape(len(ars), 22)
    younger = np.zeros((len(ars), 6))
    seniors = np.zeros_like(younger)
    old = np.tile(np.array(BANDS) >= 65, 2)
    for i, area in enumerate(areas):
        rows = ars.eq(area).to_numpy()
        local = counts[rows]
        for mask, output in ((~old, younger), (old, seniors)):
            people = local[:, mask].sum(axis=1)
            estimate = local[:, mask] @ shares[i, mask]
            if not np.allclose(estimate.sum(axis=1), people, atol=1e-8, rtol=0):
                raise ValueError(f"{area}: missing S01 rates for private residents")
            # Smooth the baseline member profile with one person's worth of local
            # S01 shares. This only seeds the fit, adding no members to either margin.
            seed = prior[rows] + _ratio(estimate, people[:, None])
            seed *= _ratio(people, seed.sum(axis=1))[:, None]
            if not rake_to_margins(seed, people, estimate.sum(axis=0)):
                raise ValueError(f"{area}: household membership margins did not converge")
            output[rows] = seed
    return younger + seniors, seniors


def _family(cells, sizes):
    """Keep the fitted singles, then align shared living and family categories."""
    base = cells[[PARENT, *LIVING, *FAMILY]].copy()
    base[HH_ADJ_100] = sizes.sum(axis=1)
    base[SIZE[0]] = sizes[:, 0]
    for cols in (LIVING[1:], FAMILY[1:]):
        weights = base[cols].astype(float)
        missing = weights.sum(axis=1).eq(0)
        weights.loc[missing] = weights.groupby(cells[ARS]).transform("sum").loc[missing]
        base[cols] = weights
    fitted = share_singles(base)
    couples = fitted[LIVING[1:4]].sum(axis=1)
    with_children = _ratio(fitted[FAMILY[2]].to_numpy(), fitted[FAMILY[1:3]].sum(axis=1).to_numpy())
    fitted[FAMILY[2]] = np.minimum(couples * with_children, sizes[:, 2:].sum(axis=1))
    fitted[FAMILY[1]] = couples - fitted[FAMILY[2]]
    fitted[FAMILY[3]] = fitted[LIVING[4:6]].sum(axis=1)
    fitted[FAMILY[4]] = fitted[LIVING[6]]
    return fitted[LIVING + FAMILY]


def _senior_status(cells, sizes, members, seniors, occupancy):
    """Bound mixed households by both age margins per size, then split the rest."""
    # Use the old mixed share among multi-person households as a soft prior.
    rate = _ratio(cells[SENIOR[1]].to_numpy(float), cells[SIZE[1:]].sum(axis=1).to_numpy(float))
    mixed = np.minimum(sizes * rate[:, None], np.minimum(seniors, members - seniors))
    mixed[:, 0] = 0
    mixed = np.clip(mixed, 0, sizes)
    # A mixed household needs at least one member on either side of age 65.
    per_mixed = np.clip(_ratio(seniors, sizes), 1, occupancy - 1)
    only = np.clip((seniors - mixed * per_mixed) / occupancy, 0, sizes - mixed)
    return np.column_stack([x.sum(axis=1) for x in (only, mixed, sizes - mixed - only)])


def _minor_families(cells, result, children):
    """Keep family types distinct from estimates of households containing minors."""
    old = cells[MINORS].to_numpy(float)
    if not np.isfinite(old).all() or (old < 0).any():
        raise ValueError("Invalid reference families with minors")
    prior = old * _ratio(result[HH_ADJ_100].to_numpy(), cells[HH_ADJ_100].to_numpy())[:, None]
    limits = result[LIVING[1:6]].to_numpy(float)
    adults = (result.private_estimate.to_numpy() - children).clip(min=0)
    counts = np.minimum(prior, limits)
    groups = ((slice(0, 3), FAMILY[2]), (slice(3, 5), FAMILY[3]))
    for cols, key in groups:
        counts[:, cols] *= np.minimum(1, _ratio(result[key].to_numpy(), counts[:, cols].sum(1)))[:, None]
    parents = np.array([2., 2., 2., 1., 1.])
    factor = np.minimum(_ratio(children, counts.sum(1)), _ratio(adults, counts @ parents))
    counts *= np.minimum(1, factor)[:, None]
    capped = prior - counts

    # Return only the same family type within the municipality. Update shared
    # child, adult and family margins after each type consumes some of the room.
    for cols, key in groups:
        for i in range(cols.start, cols.stop):
            room = np.minimum.reduce([limits[:, i] - counts[:, i],
                                      result[key].to_numpy() - counts[:, cols].sum(1),
                                      children - counts.sum(1),
                                      (adults - counts @ parents) / parents[i]]).clip(min=0)
            pool = pd.DataFrame({"ars": cells[ARS], "room": room, "excess": capped[:, i]})
            totals = pool.groupby("ars").transform("sum")
            counts[:, i] += room * np.minimum(1, _ratio(totals.excess, totals.room))
    result[MINORS] = counts
    result["minor_families_prior"] = prior.sum(1)
    result["minor_families_capped"] = capped.sum(1)


def check_private(cells):
    """Reject impossible floating-point margins before any downstream rounding."""
    minimum = cells[SIZE].to_numpy() @ np.arange(1, 7)
    if (minimum > cells.private_estimate + 1e-7).any():
        raise ValueError("Household minimum exceeds private residents")
    counts = cells[[POP, OUTSIDE, "private_estimate", "unresolved", *SIZE, *FAMILY, *LIVING, *SENIOR]]
    if not np.isfinite(counts).all().all() or (counts < 0).any().any():
        raise ValueError("Invalid household or person counts")
    if not np.allclose(cells.private_estimate + cells[OUTSIDE] + cells.unresolved, cells[POP],
                       rtol=0, atol=1e-7):
        raise ValueError("Private and other residents do not balance")
    for columns in (SIZE, LIVING, FAMILY, SENIOR):
        if not np.allclose(cells[columns].sum(axis=1), cells[HH_ADJ_100], rtol=0, atol=1e-7):
            raise ValueError("Inconsistent household totals")
    if not (cells[SIZE[0]].eq(cells[LIVING[0]]) & cells[SIZE[0]].eq(cells[FAMILY[0]])).all():
        raise ValueError("Inconsistent singles")
    if MINORS[0] in cells:
        ages = [f"private_{sex}_AGE_{age}" for sex in ("M", "F") for age in range(18)]
        counts = cells[MINORS].to_numpy(dtype=float)
        children = cells[ages].sum(axis=1)
        pairs = counts[:, :3].sum(1)
        singles = counts[:, 3:].sum(1)
        if (not np.isfinite(counts).all() or (counts < 0).any()
                or (counts > cells[LIVING[1:6]].to_numpy() + 1e-7).any()
                or (pairs > cells[FAMILY[2]] + 1e-7).any() or (singles > cells[FAMILY[3]] + 1e-7).any()
                or (pairs + singles > children + 1e-7).any()
                or (2 * pairs + singles > cells.private_estimate - children + 1e-7).any()):
            raise ValueError("Invalid family counts for the available parents and private minors")


def _matrix(cells, population):
    """Validate and read the complete keyed single-age grid in cell order."""
    if len(population) != len(cells) * 202 or cells[CELL].duplicated().any():
        raise ValueError("Expected 202 ages per unique cell")
    row = pd.Index(cells[CELL]).get_indexer(population.cell_id)
    age = population.age.to_numpy()
    sex = pd.Categorical(population.sex, categories=SEX).codes
    if ((row < 0).any() or (sex < 0).any() or age.dtype.kind not in "iu"
            or (age < 0).any() or (age > 100).any()):
        raise ValueError("Invalid population key")
    codes = pd.Categorical(population.ars, categories=cells[ARS].unique())
    if not np.array_equal(codes.codes, pd.Categorical(cells[ARS], categories=codes.categories).codes[row]):
        raise ValueError("Cell ARS mismatch")
    index = row * 202 + sex * 101 + age
    if not (np.bincount(index) == 1).all():
        raise ValueError("Duplicate population key")
    values = np.empty(len(population))
    values[index] = population.residents
    if not np.isfinite(values).all() or (values < 0).any():
        raise ValueError("Invalid population counts")
    return values.reshape(-1, 2, 101)


def _open_sizes(ars, residual, counts, baseline="v9"):
    """Pool residuals and households together when a single household matters.

    With residual R and count H, adding one household changes the raw mean
    by |R/H| / (H+1). Require a change below one person per household.
    """
    residual_column, household_column = f"open_size_residual_{baseline}", f"open_size_households_{baseline}"
    totals = pd.DataFrame({"ars": ars, residual_column: residual,
                           household_column: counts.astype(float)}).groupby("ars").sum()

    def evaluate(group):
        households = group[household_column]
        mean = group[residual_column] / households.replace(0, np.nan)
        stable = (households >= 1) & (mean.abs() / (households + 1) < 1)
        return mean, stable

    local, stable = evaluate(totals)
    district, district_ok = evaluate(totals.groupby(totals.index.str[:5]).transform("sum"))
    region, region_ok = evaluate(totals.groupby(np.zeros(len(totals), dtype=int)).transform("sum"))
    result = totals.copy()
    result["open_size_raw_mean"] = local
    result["open_size_pool_reason"] = np.select(
        [stable, totals[household_column] < 1],
        ["none", "below_one_household"], default="sensitive_to_one_household")
    masks = [stable, district_ok, region_ok]
    result["open_size_source"] = np.select(
        masks, ["municipality", "district", "region"], default="minimum")
    result["open_size_mean"] = np.maximum(6, np.select(masks, [local, district, region], default=6))
    return result


def _balance_adults(ars, members, seniors, occupancy, adults):
    """Exchange equal weights of under-65 members across size classes within each ARS."""
    slack = adults - (members / occupancy).sum(axis=1)
    for rows in ars.groupby(ars, observed=True).indices.values():
        free = slack[rows]
        if free.min() >= -1e-8:
            continue
        young = np.maximum(0, members[rows] - seniors[rows])
        # Occupancy is constant within a municipality. Try the most efficient
        # exchanges first, keeping senior membership fixed for every size.
        rates = 1 / occupancy[rows[0]]

        def exchange(i, j, need, spare):
            demand, supply = need.sum(), spare.sum()
            if min(demand, supply) > 0:
                move = need * min(1., supply / demand) - spare * min(1., demand / supply)
                young[:, i] -= move
                young[:, j] += move
                free[:] += move * (rates[i] - rates[j])

        for small in range(5):
            for large in range(5, small, -1):
                if free.min() >= -1e-8:
                    break
                saving = rates[small] - rates[large]
                need = np.minimum(young[:, small], np.maximum(-free, 0) / saving)
                spare = np.minimum(young[:, large], np.maximum(free, 0) / saving)
                exchange(small, large, need, spare)
                # A balanced cell can have the needed large class and a still
                # smaller class. Free just enough room there for a second swap.
                for other in range(small):
                    need = np.minimum(young[:, small], np.maximum(-free, 0) / saving)
                    if need.sum() < 1e-8:
                        break
                    price = rates[other] - rates[small]
                    bridge = np.where(np.abs(free) < 1e-10,
                                      np.minimum(young[:, other], young[:, large] * saving / price), 0)
                    if bridge.sum() > 0:
                        bridge *= min(1., need.sum() * saving / price / bridge.sum())
                        exchange(other, small, bridge, np.minimum(young[:, small], free.clip(min=0) / price))
                        exchange(small, large, need, np.minimum(young[:, large], free.clip(min=0) / saving))
        members[rows] = young + seniors[rows]


def fit_private(cells: pd.DataFrame, population: pd.DataFrame, rates: pd.DataFrame,
                *, prior_cells=None, balance_adults=False, baseline_label="v9") -> pd.DataFrame:
    """Apply 2022 outside shares and membership rates to the annual population."""
    cells = cells.reset_index(drop=True)
    source = cells
    if prior_cells is not None:
        cells = prior_cells.reset_index(drop=True)
        if not cells[[CELL, ARS, POP]].equals(source[[CELL, ARS, POP]]):
            raise ValueError("Fitting prior does not match the baseline grid")
    total = _matrix(cells, population)
    residents = total.sum(axis=(1, 2))
    prior = cells[[POP, OUTSIDE, HH_ADJ_100, *SIZE, *LIVING, *FAMILY, *SENIOR]]
    if not np.isfinite(prior).all().all() or (prior < 0).any().any():
        raise ValueError(f"Invalid {baseline_label} household signal")
    outside_share = np.minimum(1, _ratio(cells[OUTSIDE].to_numpy(), cells[POP].to_numpy()))
    outside = outside_share * residents
    unresolved = np.where(cells[HH_ADJ_100].eq(0), residents - outside, 0)
    private = residents - outside - unresolved
    private_ages = total * _ratio(private, residents)[:, None, None]
    # Old sizes may imply more people than available. Record that gap before fitting.
    baseline = source[POP] - np.minimum(source[POP], source[OUTSIDE])
    residual = baseline - source[SIZE[:5]].to_numpy(float) @ np.arange(1, 6)
    # Neither a borrowed profile nor people with no size data constitute
    # evidence of the occupancy of households with six or more members.
    observed = residual if prior_cells is None else residual.where(source[HH_ADJ_100].gt(0), 0.)
    open_sizes = _open_sizes(source[ARS], observed, source[SIZE[-1]], baseline_label)
    occupancy = np.tile(np.arange(1., 7.), (len(cells), 1))
    occupancy[:, -1] = cells[ARS].map(open_sizes.open_size_mean)

    def membership(ages):
        members, seniors = _members(cells[ARS], ages, rates, cells[SIZE].to_numpy(float) * occupancy)
        if balance_adults:
            _balance_adults(cells[ARS], members, seniors, occupancy, ages[:, :, 18:].sum(axis=(1, 2)))
        return members, seniors

    members, seniors = membership(private_ages)
    sizes = members / occupancy
    family = _family(cells, sizes)
    status = _senior_status(cells, sizes, members, seniors, occupancy)
    geo = [CELL, PARENT, ARS, "GITTER_ID_10km", "x_mp_100m", "y_mp_100m",
           "RegioStaR7", "RegioStaR2", "complete_parent", "has_reference_2022"]
    result = cells[[c for c in geo if c in cells]].copy()
    for key in ("year", "method"):
        result[key] = np.asarray(population[key].unique()).item()
    result[POP], result[OUTSIDE] = residents, outside
    result["private_estimate"], result["unresolved"] = private, unresolved
    result["outside_estimate"] = outside
    if balance_adults:
        adults = private_ages[:, :, 18:].sum(axis=(1, 2))
        result["adult_shortfall"] = np.maximum(0, sizes.sum(axis=1) - adults)
    if AGES[0] in source:
        # Replay the same fit on census ages, including the same support and outside shares.
        census = source[AGES].to_numpy(dtype=float, copy=True).reshape(-1, 2, 101)
        if not np.isfinite(census).all() or (census < 0).any():
            raise ValueError("Invalid census ages for the household comparison")
        census *= np.where(cells[HH_ADJ_100].gt(0), 1 - outside_share, 0)[:, None, None]
        census_members, _ = membership(census)
        result["households_model_2022"] = (census_members / occupancy).sum(axis=1)
    result = result.join(open_sizes, on=ARS, validate="many_to_one")
    result["reference_2022_minimum_gap"] = source[SIZE[-1]] * 6 - residual
    result["size_6plus_members"] = members[:, -1]
    result[SIZE], result[LIVING + FAMILY], result[SENIOR] = sizes, family, status
    for col in HOUSEHOLDS:
        result[col] = sizes.sum(axis=1)
        result[col.removesuffix("_adj")] = result[col]
    if OWN_100 in cells:
        result[OWN_100] = result[HH_ADJ_100] * _ratio(
            cells[OWN_100].to_numpy(float), (cells[OWN_100] + cells[RENT_100]).to_numpy(float))
        result[RENT_100] = result[HH_ADJ_100] - result[OWN_100]
    if MINORS[0] in cells:
        _minor_families(cells, result, private_ages[:, :, :18].sum(axis=(1, 2)))
    for col in DWELLING_FIELDS:
        if col in cells:
            result[col] = cells[col].astype(float)
    reference = [POP, OUTSIDE, HH_ADJ_100, RESIDENTS, AVERAGE_SIZE, *SIZE, *LIVING,
                 *FAMILY, *SENIOR, *MINORS, *(c.removesuffix("_adj") for c in HOUSEHOLDS)]
    raw = source[[c for c in reference if c in source]].add_prefix(REF)
    fitted = pd.concat([result, raw,
                        pd.DataFrame(total.reshape(-1, 202), columns=AGES),
                        pd.DataFrame(private_ages.reshape(-1, 202), columns=["private_" + c for c in AGES])],
                       axis=1)
    check_private(fitted)
    return fitted


def fit_dwellings(cells: pd.DataFrame, targets: pd.Series, changes=None) -> None:
    """Allocate municipal dwelling stocks, keeping the census fields unchanged."""
    area = cells[ARS]
    stock = cells[DWELLINGS_BY_TYPE].to_numpy(dtype=float, copy=True)
    households = cells[HH_ADJ_100].to_numpy(dtype=float)
    target = area.map(targets).to_numpy(dtype=float)
    for values in (stock, households, target):
        if not np.isfinite(values).all() or (values < 0).any():
            raise ValueError("Missing or invalid dwelling inputs")

    def totals(values, keys):
        return pd.Series(values, index=cells.index).groupby(keys).transform("sum").to_numpy()

    growth = np.zeros(len(cells))
    ceiling = np.full(len(cells), np.inf)
    if changes is not None:
        sites = changes.set_index("cell_id", verify_integrity=True).reindex(cells[CELL])
        gone = sites.status.eq("demolished").to_numpy()
        stock[gone] = ceiling[gone] = 0
        added = sites.status.isin(["new", "changed"]) & sites.volume_change.gt(0)
        # capacity_change supplies resident equivalents. Volume-only inputs
        # from older direct callers supply relative weights without a rate.
        growth = sites.get("change", sites.volume_change).where(added, 0).to_numpy(float)
        if not np.isfinite(growth).all() or (growth[added] <= 0).any():
            raise ValueError("Invalid confirmed dwelling growth")
        if "change" in sites:
            ceiling[added] = stock[added] + growth[added]
    baseline = totals(stock, area)
    gap = np.maximum(target - baseline, 0)
    site = np.minimum(ceiling - stock, gap * _ratio(growth, totals(growth, area)))
    # Keep capped sites out of the fallback, including their original stock.
    remaining = np.maximum(0, gap - totals(site, area))
    weights = np.where(growth > 0, 0, stock)
    fallback = remaining * _ratio(weights, totals(weights, area))
    prior = stock * np.minimum(1, _ratio(target, baseline))
    prior += site + fallback
    if not np.allclose(totals(prior, area), target, atol=1e-6, rtol=0):
        raise ValueError("Municipal dwelling target lacks spatial support")
    if changes is not None:
        cells["dwelling_growth_site"] = site
        cells["dwelling_growth_stock"] = fallback
        cells["dwelling_site_limit"] = np.where(np.isfinite(ceiling), ceiling, np.nan)

    # One dwelling per household is a modelling assumption. Use spare capacity
    # in the same part of a kilometre square before drawing on other squares.
    cells["dwelling_prior"] = prior
    cells["dwelling_shortfall"] = np.maximum(0, households - prior)
    fitted = prior.copy()
    for keys in ([area, cells[PARENT]], area):
        need = np.maximum(0, np.minimum(households, ceiling) - fitted)
        spare = np.maximum(0, fitted - households)
        demand, supply = totals(need, keys), totals(spare, keys)
        transfer = np.minimum(demand, supply)
        fitted += need * _ratio(transfer, demand) - spare * _ratio(transfer, supply)
    if not np.allclose(totals(fitted, area), target, atol=1e-6, rtol=0):
        raise ValueError("Dwelling allocation changed municipal totals")
    cells["dwellings"] = fitted
    cells["uncovered_households"] = np.maximum(0, households - fitted)


def _grid(frame, level):
    """Derive age totals, control bands and ratios from the corresponding grid."""
    values = frame[AGES].to_numpy().reshape(-1, 2, 101)
    age = values.sum(axis=1)
    columns = {f"AGE_{i}": age[:, i] for i in range(101)}
    for prefix, counts in [("M_", values[:, 0]), ("F_", values[:, 1]), ("", age)]:
        if prefix:
            columns[prefix + "TOTAL"] = counts.sum(axis=1)
        for start, end in [(i, i + 10) for i in range(0, 80, 10)] + [(80, 101), (10, 15), (15, 18), (18, 20)]:
            label = f"{start}_{end - 1}" if end < 101 else "80_plus"
            columns[f"{prefix}AGE_{label}_agg"] = counts[:, start:end].sum(axis=1)
    for bins in (make_fiveclass_bins(level), make_tenyear_bins(level)):
        for name, (lo, hi) in bins.cols_to_ranges.items():
            columns[name] = age[:, lo:hi + 1].sum(axis=1)
    hh = frame[HH_ADJ_100.replace("100m", level)].to_numpy()
    columns[AVERAGE_SIZE.replace("100m", level)] = _ratio(frame.private_estimate.to_numpy(), hh)
    owner = OWN_100.replace("100m", level)
    if owner in frame:
        columns[QUOTE_100.replace("100m", level)] = 100 * _ratio(frame[owner].to_numpy(), hh)
    return pd.concat([frame, pd.DataFrame(columns)], axis=1)


def _round_within_parent(values, parents):
    """Largest remainders for diagnostics. Keep the official estimates unrounded."""
    floor = np.floor(values)
    needed = values.groupby(parents).transform("sum").round() - floor.groupby(parents).transform("sum")
    rank = (values - floor).groupby(parents).rank(ascending=False, method="first")
    return floor.astype("int64") + (rank <= needed).astype("int64")


def _audit(cells, parents):
    complete = parents.loc[parents.complete_parent, PARENT]
    if complete.empty:
        return 0
    # Audit only the annual topics. The other raw baseline columns have a different date.
    wanted = [CELL, PARENT, POP, *AGES, *[f"AGE_{i}" for i in range(101)], "M_TOTAL", "F_TOTAL",
              *HOUSEHOLDS, *SIZE, *LIVING, *FAMILY, *SENIOR]
    if OWN_100 in cells:
        wanted.extend([OWN_100, RENT_100])
    child = cells.loc[cells[PARENT].isin(complete), wanted]
    parent = parents.loc[parents.complete_parent, [c.replace("100m", "1km") for c in wanted[1:]]]
    child.attrs["complete_parent_ids"] = complete.tolist()
    child.attrs["active_topics"] = parent.attrs["active_topics"] = list(TOPICS)
    audit = consistency.audit(child, parent, stage="candidate")
    bad = audit[audit.status.isin(["fail", "error"])]
    if not bad.empty:
        raise ValueError(f"Inconsistent annual grid: {bad[['level', 'topic', 'rule', 'status']].head()}")
    return int(audit.status.eq("pass").sum())


def sha256(path):
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def _balance(cells, controls, baseline):
    grouped = cells.groupby(ARS)
    result = grouped.agg(cells=(CELL, "size"), residents=(POP, "sum"),
                         private_estimate=("private_estimate", "sum"),
                         outside_estimate=(OUTSIDE, "sum"), unresolved=("unresolved", "sum"),
                         households=(HH_ADJ_100, "sum"),
                         **{f"residents_{baseline}": (REF + POP, "sum"),
                            f"outside_{baseline}": (REF + OUTSIDE, "sum"),
                            f"minimum_gap_{baseline}": (REF + "minimum_gap", "sum")})
    result.index.name = "ars"
    # Sum in double precision so the method effect still reconciles after CSV export.
    households = f"households_{baseline}"
    result[households] = cells[REF + HH_ADJ_100].astype(float).groupby(cells[ARS]).sum()
    if "households_model_2022" in cells:
        result["households_model_2022"] = grouped.households_model_2022.sum()
        result["household_method_effect"] = result.households_model_2022 - result[households]
        result["household_change"] = result.households - result.households_model_2022
    if "minor_families_prior" in cells:
        result = result.join(grouped[["minor_families_prior", "minor_families_capped"]].sum())
        result["minor_families"] = grouped[MINORS].sum().sum(axis=1)
        left = (result.minor_families_prior - result.minor_families).clip(lower=0)
        result["minor_families_unallocated"] = left
        result["minor_families_redistributed"] = (result.minor_families_capped - left).clip(lower=0)
    if "dwellings" in cells:
        fields = ["dwelling_prior", "dwelling_shortfall", "dwellings", "uncovered_households"]
        if "dwelling_growth_site" in cells:
            fields += ["dwelling_growth_site", "dwelling_growth_stock"]
        result = result.join(grouped[fields].sum())
    result = result.join(grouped[[c for c in cells if c.startswith("open_size_")]].first())
    for label, cols in zip(("size", "living", "family", "senior"), (SIZE, LIVING, FAMILY, SENIOR)):
        delta = np.abs(cells[cols].to_numpy() - cells[[REF + c for c in cols]].to_numpy())
        result[label + "_absolute_change"] = pd.Series(delta.sum(axis=1)).groupby(cells[ARS]).sum()
    if controls is None:
        return result, None
    age = grouped[AGES].sum().to_numpy().reshape(-1, 2, 101)
    index = pd.MultiIndex.from_product([result.index, SEX, AGE_MIN], names=["ars", "sex", "age_min"])
    estimated = pd.Series(np.add.reduceat(age, AGE_MIN, axis=2).ravel(), index=index)
    targets = controls.set_index(index.names, verify_integrity=True).sort_index()
    if not targets.index.equals(index.sort_values()):
        raise ValueError("Grid coverage differs from annual controls")
    targets["estimated"] = estimated
    targets["error"] = targets.estimated - targets.residents
    if not (targets.error.abs() < 1e-6).all():
        raise ValueError("Annual estimates miss official controls")
    result["target"] = targets.residents.groupby(level="ars").sum()
    result["max_abs_error"] = targets.error.abs().groupby(level="ars").max()
    return result, targets.reset_index()


def export_year(cells: pd.DataFrame, out: Path, year: int, *, controls=None, metadata=None,
                references=None, excluded=None) -> None:
    """Write a new annual run. A manifest is written last, only after validation."""
    if out.exists() and any(out.iterdir()):
        raise FileExistsError(out)
    if not cells.year.eq(year).all() or cells.method.nunique() != 1:
        raise ValueError("Inconsistent year or method")
    if cells[CELL].duplicated().any() or cells[[CELL, ARS, PARENT]].isna().any().any():
        raise ValueError("Missing or duplicate grid keys")
    check_private(cells)
    # Columns name the baseline release. A caller without one gets the v9 names, as before v10.
    baseline = release_label((metadata or {}).get("baseline_version", V9))
    balance, targets = _balance(cells, controls, baseline)
    if references is not None:
        balance = balance.join(references, validate="one_to_one")
    municipal = [c for c in cells if c.startswith("open_size_") and c != "open_size_mean"]
    children = cells.drop(columns=municipal).reset_index(drop=True)
    for key, name in [(HH_ADJ_100, "households_rounded"), ("private_estimate", "private_rounded")]:
        children[name] = _round_within_parent(children[key], children[PARENT])
    if "complete_parent" not in children:
        children["complete_parent"] = False
    group = children.groupby(PARENT)
    additive = [c for c in children.select_dtypes("number") if c not in (
        "year", "open_size_mean", "x_mp_100m", "y_mp_100m", "RegioStaR7", "RegioStaR2",
        REF + AVERAGE_SIZE, "dwelling_site_limit")]
    parents = group[additive].sum().rename(columns=lambda c: c.replace("100m", "1km"))
    parents["complete_parent"] = group.complete_parent.all()
    parents["year"], parents["method"] = year, cells.method.iloc[0]
    parents["child_count"] = group.size()
    parents["open_size_mean"] = _ratio(parents.size_6plus_members.to_numpy(),
                                       parents[SIZE[-1].replace("100m", "1km")].to_numpy())
    parents = _grid(parents.reset_index(), "1km")
    children = _grid(children, "100m")
    passed = _audit(children, parents)
    coverage = dict((metadata or {}).get("coverage", {}))
    coverage.update(municipalities=len(balance), cells_100m=len(children), cells_1km=len(parents),
                    complete_parents=int(parents.complete_parent.sum()),
                    incomplete_parents=int((~parents.complete_parent).sum()))
    persons = {c: float(balance[c].sum()) for c in (
        "residents", "private_estimate", "outside_estimate", "unresolved", "households")}
    manifest = {
        **(metadata or {}), "year": year, "reference_date": f"{year}-12-31",
        "method": cells.method.iloc[0], "coverage": coverage, "population": persons,
        "grids": {"100m": "cells_100m.parquet", "1km": "cells_1km.parquet"},
        "official_controls": "controls.csv" if targets is not None else None,
        "control_count": len(targets) if targets is not None else 0,
        "max_abs_error": float(targets.error.abs().max()) if targets is not None else None,
        "balance": "balance.csv", "audit_rules_passed": passed,
        "conflicts": {"unresolved_persons": persons["unresolved"],
                      "unresolved_cells": int((children.unresolved > 1e-7).sum()),
                      "unassigned_ars": coverage.get("unassigned_ars", []),
                      "incomplete_parents": coverage["incomplete_parents"]},
    }
    out.mkdir(parents=True, exist_ok=True)
    paths = ["cells_100m.parquet", "cells_1km.parquet", "balance.csv"]
    children.to_parquet(out / paths[0], index=False, compression="zstd")
    parents.to_parquet(out / paths[1], index=False, compression="zstd")
    balance.to_csv(out / paths[2])
    if targets is not None:
        paths.append("controls.csv")
        targets.to_csv(out / paths[-1], index=False)
    if excluded is not None:
        paths.append("excluded_2022.parquet")
        excluded.to_parquet(out / paths[-1], index=False)
    manifest["outputs_sha256"] = {name: sha256(out / name) for name in paths}
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2, allow_nan=False), encoding="utf-8")
