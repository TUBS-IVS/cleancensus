"""A small synthetic census in the shape of the merge stage, with known true counts.

Households of a few types (ages, size, family) live in dwellings and buildings.
Every count field of the registry is a count of one group of persons, households,
families, buildings or dwellings.

Noise per group: every unit has a random key, and the shift of a published number
is drawn from the sum of the keys of the counted units.  The same group therefore
gets the same number in every table and on both grid levels, as in the real census.
"""
from __future__ import annotations

from statistics import NormalDist

import numpy as np
import pandas as pd

from cleancensus.ages_stage import make_infr_bins
from cleancensus.denoise import (
    AVERAGE_FIELDS,
    COUNT_FIELDS,
    FIVE_CLASS,
    POPULATION,
    SIZES,
    TEN_YEAR,
    YARDSTICK_BASES,
    Noise,
    _small_count_noise,
    column,
)

TEN_YEAR_COLUMNS = [column(f.base, "100m") for f in TEN_YEAR]
FIVE_CLASS_COLUMNS = [column(f.base, "100m") for f in FIVE_CLASS]
SIZE_COLUMNS = [column(f.base, "100m") for f in SIZES]
U10, U18 = TEN_YEAR_COLUMNS[0], FIVE_CLASS_COLUMNS[0]
FINE_AGES = {c.removesuffix("_1km-Gitter"): ages for c, ages in make_infr_bins("1km", 120).cols_to_ranges.items()}
FINE_AGE_COLUMNS_1KM = [column(b, "1km") for b in FINE_AGES]

# Household types: share, age range of each member (adults first), married, family.
_TYPES = (
    (0.13, [(18, 27)], False, None),
    (0.15, [(28, 64)], False, None),
    (0.10, [(66, 92)], False, None),
    (0.10, [(20, 36), (20, 36)], False, "NichtehelLG_ohneKind"),
    (0.12, [(50, 69), (50, 69)], True, "Ehep_ohneKind"),
    (0.09, [(66, 88), (66, 88)], True, "Ehep_ohneKind"),
    (0.07, [(28, 50), (3, 17)], False, "Mutter_mind_1Kind_unter18"),
    (0.09, [(28, 46), (28, 46), (0, 14)], True, "Ehep_mind_1Kind_unter18"),
    (0.09, [(33, 52), (33, 52), (4, 17), (4, 17)], True, "Ehep_mind_1Kind_unter18"),
    (0.03, [(35, 52), (35, 52), (1, 17), (1, 17), (1, 17)], True, "Ehep_mind_1Kind_unter18"),
    (0.01, [(35, 52), (35, 52)] + [(0, 17)] * 4, True, "Ehep_mind_1Kind_unter18"),
    (0.02, [(19, 31), (19, 31), (19, 31)], False, None),
)
_FAMILY_WITH_CHILD = 7  # a household of three for cells with one or two households
_ORIGINS = ("Deutschland", "EU27_Land", "Sonstiges_Europa", "Sonstige_Welt", "Sonstige")
# Dwellings per building and share of the households, by building type.
_BUILDING_TYPES = {
    "FreiEFH": (1, 0.30), "EFH_DHH": (1, 0.10), "EFH_Reihenhaus": (1, 0.10), "Freist_ZFH": (2, 0.12),
    "MFH_3bis6Wohnungen": (4, 0.18), "MFH_7bis12Wohnungen": (9, 0.15), "MFH_13undmehrWohnungen": (16, 0.05),
}
_SHIFT_LIMITS = np.array([NormalDist(0, 1.385).cdf(k + 0.5) for k in range(-4, 4)])


def rmse(values, truth) -> float:
    return float(np.sqrt(np.mean((np.asarray(values, float) - np.asarray(truth, float)) ** 2)))


def publish(true: np.ndarray, u: np.ndarray) -> np.ndarray:
    """Published value of each true count from a uniform random number, 0 if unpublished."""
    shift = np.searchsorted(_SHIFT_LIMITS, u) - 4
    value = np.where(true < 3, np.where(u < true / 3, 3, 0), true + shift)
    for count in range(3, 7):  # some shifts would end at 1 or 2
        values, probabilities = _small_count_noise(count, Noise())
        at = true == count
        value[at] = values[np.searchsorted(np.cumsum(probabilities)[:-1], u[at])]
    return value


def _published(true: np.ndarray, key: np.ndarray) -> np.ndarray:
    """Published value of each true count, NaN where nothing is published."""
    # splitmix64 turns the key sum into a uniform number.
    h = (key ^ (key >> np.uint64(30))) * np.uint64(0xBF58476D1CE4E5B9)
    h = (h ^ (h >> np.uint64(27))) * np.uint64(0x94D049BB133111EB)
    u = (h ^ (h >> np.uint64(31))) / 2.0**64
    value = publish(true, u)
    return np.where(value > 0, value, np.nan)


def _groups(size, age, adults, married, family, origin, birth, unit_of_person):
    """Members of every group of persons, households and families, by field base."""
    persons = {POPULATION: np.ones(len(age), dtype=bool)}
    for i, f in enumerate(TEN_YEAR):
        persons[f.base] = np.minimum(age // 10, 8) == i
    for f, (low, high) in zip(FIVE_CLASS, ((0, 17), (18, 29), (30, 49), (50, 64), (65, 120))):
        persons[f.base] = (age >= low) & (age <= high)
    for base, (low, high) in FINE_AGES.items():  # published for the km squares only, see make_census
        persons[base] = (age >= low) & (age <= high)
    grown, wed = age >= 18, married[unit_of_person] & adults
    status = np.where(wed, 0, np.where((age >= 66) & grown, 1, np.where((age >= 45) & grown, 2, 3)))
    for i, name in enumerate(("Verheiratet", "Verwitwet", "Geschieden", "Ledig")):
        persons[f"{name}_Familienstand"] = status == i
    nation = origin[unit_of_person]
    persons["Ausland_Sonstige_Staatsangehoerigkeit"] = nation > 0
    persons["Deutsche_ab18_Deutsche_Staatsangehoerige_ab18"] = (nation == 0) & grown
    for i, name in enumerate(_ORIGINS):
        if i:
            persons[f"{name}_Staatsangehoerigkeit_Gruppen"] = nation == i
        persons[f"{name}_Geburtsland_Gruppen"] = birth == i

    n = len(size)
    old = np.bincount(unit_of_person[age >= 65], minlength=n)
    child = np.array([f is not None and "Kind_" in f for f in family])
    pair = np.array([f is not None and not f.startswith("Mutter") for f in family])
    core = np.array([f is not None for f in family])
    households = {"Insgesamt_Haushalte_Groesse_des_privaten_Haushalts": np.ones(n, dtype=bool)}
    for i, f in enumerate(SIZES):
        households[f.base] = size == i + 1
    for name, member in (("nurSenioren", old == size), ("mitSenioren", (old > 0) & (old < size)),
                         ("ohneSenioren", old == 0)):
        households[f"HH_{name}_Seniorenstatus_eines_privaten_Haushalts"] = member
    for name, member in (("Paare_ohneKind", pair & ~child), ("Paare_mitKind", pair & child),
                         ("Alleinerziehende", core & ~pair), ("MehrpersHHohneKernfam", ~core & (size > 1))):
        households[f"{name}_Typ_priv_HH_Familie"] = member
    households["Ehepaare_Typ_priv_HH_Lebensform"] = married
    households["NichtehelLebensg_Typ_priv_HH_Lebensform"] = pair & ~married

    families = {"Insgesamt_Familien_Grosse_Kernfamilie_bis6undmehrPers": core}
    for name in {f for f in family if f is not None}:
        families[f"{name}_Typ_der_Kernfamilie_nach_Kindern"] = np.array([f == name for f in family])
    for i, name in enumerate(("a2Personen", "a3Personen", "a4Personen", "a5Personen", "a6Pers_und_mehr")):
        families[f"{name}_Grosse_Kernfamilie_bis6undmehrPers"] = core & (size == i + 2)
    return persons, households, families


def _buildings(rng, cell_of_household):
    """Building of every household and the type and period of every building."""
    names, (capacity, share) = list(_BUILDING_TYPES), np.array(list(_BUILDING_TYPES.values())).T
    n = len(cell_of_household)
    kind = rng.choice(len(names), n, p=share)
    order = np.lexsort((kind, cell_of_household))
    group = cell_of_household[order] * len(names) + kind[order]
    first = np.r_[True, group[1:] != group[:-1]]
    position = np.arange(n) - np.flatnonzero(first)[np.cumsum(first) - 1]
    new = first | (position % capacity[kind[order]] == 0)
    building = np.empty(n, dtype=np.int64)
    building[order] = np.cumsum(new) - 1
    return building, cell_of_household[order][new], kind[order][new], rng.integers(0, 8, new.sum())


def _building_groups(names, kind, period, building, dwellings):
    counts = np.bincount(building)
    buildings = {"Insgesamt_Gebaeude_Gebaeude_nach_Baujahr_in_MZ_Klassen": np.ones(len(kind), dtype=bool)}
    for i, name in enumerate(names):
        buildings[f"{name}_Geb_Gebaeudetyp_Groesse"] = kind == i
        dwellings[f"{name}_Wohnung_Gebaeudetyp_Groesse"] = kind[building] == i
    for name, low, high in (("1_Wohnung", 1, 1), ("2_Wohnungen", 2, 2), ("3bis6_Wohnungen", 3, 6),
                            ("7bis12_Wohnungen", 7, 12), ("13undmehr_Wohnungen", 13, 99)):
        buildings[f"{name}_Gebaeude_nach_Anzahl_der_Wohnungen"] = (counts >= low) & (counts <= high)
    periods = [f.base for f in COUNT_FIELDS if f.base.endswith("_Gebaeude_nach_Baujahr_in_MZ_Klassen")][1:]
    for i, base in enumerate(periods):
        buildings[base] = period == i
    return buildings


def make_census(seed, n_squares=300, cells_per_square=12, small=0.25):
    """True counts, published 100 m cells and published km squares.

    ``truth`` has the row order and the count columns of ``cells`` and the bool
    column ``none_10_to_17``: nobody in the cell is 10 to 17 years old, and the
    number of children under 10 is published.

    Most cells have some 45 to 110 inhabitants, so that a few size classes hold
    enough learning cells for a regression.  The share ``small`` of the cells
    has 1 to 8 households; many of them have no published households.
    """
    rng = np.random.default_rng(seed)
    n = n_squares * cells_per_square
    width = int(np.ceil(np.sqrt(n_squares)))
    km_east = 4350 + np.arange(n_squares) % width
    km_north = 3240 + np.arange(n_squares) // width
    place = np.concatenate([np.sort(rng.choice(100, cells_per_square, replace=False)) for _ in range(n_squares)])
    square = np.repeat(np.arange(n_squares), cells_per_square)
    east, north = km_east[square] * 1000 + place % 10 * 100, km_north[square] * 1000 + place // 10 * 100

    # The mix of household types varies between squares and, more, between cells.
    share = np.array([t[0] for t in _TYPES])
    mix = rng.gamma(40 * share, size=(n_squares, len(share)))[square] / 40
    mix = rng.gamma(12 * mix + 1e-3)
    mix /= mix.sum(axis=1, keepdims=True)
    number = np.where(rng.random(n) < small, rng.integers(1, 9, n), rng.integers(24, 45, n))
    cell = np.repeat(np.arange(n), number)
    kind = (rng.random(len(cell))[:, None] > np.cumsum(mix, axis=1)[cell]).sum(axis=1)
    kind = np.minimum(kind, len(_TYPES) - 1)
    first = np.r_[0, np.cumsum(number)[:-1]]
    kind[first[number <= 2]] = _FAMILY_WITH_CHILD  # a populated cell has at least 3 inhabitants

    size = np.array([len(t[1]) for t in _TYPES])[kind]
    household = np.repeat(np.arange(len(kind)), size)
    member = np.arange(len(household)) - np.repeat(np.cumsum(size) - size, size)
    ranges = np.zeros((len(_TYPES), 6, 2), dtype=np.int64)
    for i, (_, ages, _, _) in enumerate(_TYPES):
        ranges[i, :len(ages)] = ages
    low, high = ranges[kind[household], member].T
    age = rng.integers(low, high + 1)
    married = np.array([t[2] for t in _TYPES])[kind]
    family = np.array([t[3] for t in _TYPES], dtype=object)[kind]
    origin = rng.choice(5, len(kind), p=[0.80, 0.08, 0.05, 0.05, 0.02])
    birth = np.where((age < 18) | (rng.random(len(age)) < 0.1), 0, origin[household])
    persons, households, families = _groups(
        size, age, low >= 18, married, family, origin, birth, household)

    # One dwelling per household; larger households have more rooms and space.
    rooms = np.clip(size + rng.integers(0, 4, len(size)), 1, 7)
    space = np.clip(rooms * 22 + rng.integers(-12, 25, len(size)), 20, 220)
    dwellings = {}
    for i, base in enumerate(f.base for f in COUNT_FIELDS if f.base.endswith("_Wohnungen_nach_Zahl_der_Raeume")):
        dwellings[base] = rooms == i + 1
    for i, base in enumerate(f.base for f in COUNT_FIELDS if f.base.endswith("_Flaeche_der_Wohnung_10m2_Intervalle")):
        dwellings[base] = np.clip(space // 10 - 2, 0, 16) == i
    building, cell_of_building, building_kind, period = _buildings(rng, cell)
    buildings = _building_groups(list(_BUILDING_TYPES), building_kind, period, building, dwellings)

    true, published, published_1km = {}, {}, {}
    for groups, home in ((persons, cell[household]), (households, cell), (families, cell),
                         (buildings, cell_of_building), (dwellings, cell)):
        keys = rng.integers(0, 2**64, len(home), dtype=np.uint64)
        while groups is persons:  # a cell whose population is published as 0 is not in the census
            key = np.zeros(n, dtype=np.uint64)
            np.add.at(key, home, keys)
            again = np.isnan(_published(np.bincount(home, minlength=n), key))[home]
            if not again.any():
                break
            keys[again] = rng.integers(0, 2**64, again.sum(), dtype=np.uint64)
        for base, inside in groups.items():
            count = np.bincount(home[inside], minlength=n)
            key = np.zeros(n, dtype=np.uint64)
            np.add.at(key, home[inside], keys[inside])
            true[base], published[base] = count, _published(count, key)
            published_1km[base] = _published(count.reshape(n_squares, -1).sum(axis=1),
                                             key.reshape(n_squares, -1).sum(axis=1, dtype=np.uint64))

    # Averages are published without noise, rounded.
    owner, vacant, rent = rng.random(len(cell)) < 0.45, rng.random(len(cell)) < 0.04, rng.normal(8, 1.5, len(cell))
    grown = age >= 18
    parts = {
        AVERAGE_FIELDS[0]: (100 * (origin[household] > 0)[grown], cell[household][grown], None),
        AVERAGE_FIELDS[1]: (space, cell, None),
        AVERAGE_FIELDS[2]: (space, cell, size),
        AVERAGE_FIELDS[3]: (100 * owner, cell, None),
        AVERAGE_FIELDS[4]: (100 * vacant, cell, None),
        AVERAGE_FIELDS[5]: (rent[~owner], cell[~owner], None),
        YARDSTICK_BASES[0]: (age, cell[household], None),
        YARDSTICK_BASES[1]: (size, cell, None),
    }

    def averages(area, n_areas):
        out = {}
        for base, (value, home, weight) in parts.items():
            total = np.bincount(area[home], weights=value, minlength=n_areas)
            units = np.bincount(area[home], weights=weight, minlength=n_areas)
            out[base] = np.round(np.divide(total, units, out=np.full(n_areas, np.nan), where=units > 0), 2)
        return out

    published |= averages(np.arange(n), n)
    published_1km |= averages(square, n_squares)

    bases = [POPULATION] + [f.base for f in COUNT_FIELDS]
    ids_1km = np.array([f"CRS3035RES1000mN{b}000E{a}000" for a, b in zip(km_east, km_north)], dtype=object)

    def frame(values, level, empty, extra=()):
        length = len(values[POPULATION])
        return {column(b, level): values.get(b, np.full(length, empty)) for b in [*bases, *extra]}

    cells = pd.DataFrame({
        "GITTER_ID_100m": [f"CRS3035RES100mN{b}E{a}" for a, b in zip(east, north)],
        "GITTER_ID_1km": ids_1km[square],
        **frame(published, "100m", np.nan, AVERAGE_FIELDS + YARDSTICK_BASES),
    })
    parents = pd.DataFrame({
        "GITTER_ID_1km": ids_1km,
        **frame(published_1km, "1km", np.nan, AVERAGE_FIELDS + YARDSTICK_BASES + tuple(FINE_AGES)),
    })
    truth = pd.DataFrame(frame(true, "100m", 0))
    teens = np.bincount(cell[household][(age >= 10) & (age <= 17)], minlength=n)
    truth["none_10_to_17"] = (teens == 0) & cells[U10].notna()
    return truth, cells, parents
