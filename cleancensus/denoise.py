"""Census denoising: field registry, noise table, local profile, features, models.

The Zensus 2022 grid counts are published after a small random shift.  This
module lists the grid fields that take part (the registry), gives the exact
probability table "published value given true value" of the noise model, and
turns the published values of a cell into standardised features: the deviation
from what the surroundings of the cell let one expect.  Linear models then learn
how each target value follows from all other tables of the same cell, and
``denoise_cells`` combines that prediction with the published value.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
from functools import cache
from math import erf, sqrt
from pathlib import Path
from typing import Iterator, NamedTuple, Sequence

import numpy as np
import pandas as pd
from scipy.optimize import root
from scipy.special import logsumexp

from .logsetup import get_logger

log = get_logger("denoise")

POPULATION = "Einwohner_Bevoelkerungszahl"


@dataclass(frozen=True)
class Field:
    """One grid count field: its column base name and what it counts."""

    base: str
    unit: str  # persons, households, families, buildings, dwellings


def column(base: str, level: str) -> str:
    """Full merged column name of a field at a grid level ("10km", "1km", "100m")."""
    return f"{base}_{level}-Gitter"


def _fields(unit: str, bases: list[str]) -> tuple[Field, ...]:
    return tuple(Field(b, unit) for b in bases)


# Bases are the z22.FEATURE_MAP names, except the Destatis supplement columns,
# which destatis_csv builds as "<data_col>_<csv stem without Zensus2022_>".
_AGE_LONG = [
    "Unter10", "a10bis19", "a20bis29", "a30bis39", "a40bis49",
    "a50bis59", "a60bis69", "a70bis79", "a80undaelter",
]
TEN_YEAR = _fields("persons", [f"{n}_Alter_in_10er-Jahresgruppen" for n in _AGE_LONG])
FIVE_CLASS = _fields("persons", [
    f"{n}_Alter_in_5_Altersklassen"
    for n in ("Unter18", "a18bis29", "a30bis49", "a50bis64", "a65undaelter")
])
SIZES = _fields("households", [
    f"{n}_Groesse_des_privaten_Haushalts"
    for n in ("1_Person", "2_Personen", "3_Personen", "4_Personen",
              "5_Personen", "6_Personen_und_mehr")
])
HOUSEHOLDS = Field("Insgesamt_Haushalte_Groesse_des_privaten_Haushalts", "households")
TARGETS = TEN_YEAR + FIVE_CLASS + SIZES + (HOUSEHOLDS,)

_PERSONS_OTHER = _fields("persons", [
    "Ledig_Familienstand", "Verheiratet_Familienstand", "Verwitwet_Familienstand",
    "Geschieden_Familienstand", "EingetrLebenspartnerschaft_Familienstand",
    "EingetrLebenspartVerstorben_Familienstand",
    "EingetrLebenspartAufgehoben_Familienstand", "OhneAngabe_Familienstand",
    "Ausland_Sonstige_Staatsangehoerigkeit",
    "EU27_Land_Staatsangehoerigkeit_Gruppen",
    "Sonstiges_Europa_Staatsangehoerigkeit_Gruppen",
    "Sonstige_Welt_Staatsangehoerigkeit_Gruppen",
    "Sonstige_Staatsangehoerigkeit_Gruppen",
    "Deutschland_Geburtsland_Gruppen", "EU27_Land_Geburtsland_Gruppen",
    "Sonstiges_Europa_Geburtsland_Gruppen", "Sonstige_Welt_Geburtsland_Gruppen",
    "Sonstige_Geburtsland_Gruppen",
    "Deutsche_ab18_Deutsche_Staatsangehoerige_ab18",
])
_HOUSEHOLDS_OTHER = _fields("households", [
    f"{n}_Seniorenstatus_eines_privaten_Haushalts"
    for n in ("HH_nurSenioren", "HH_mitSenioren", "HH_ohneSenioren")
] + [
    f"{n}_Typ_priv_HH_Familie"
    for n in ("Paare_ohneKind", "Paare_mitKind", "Alleinerziehende",
              "MehrpersHHohneKernfam")
] + [
    f"{n}_Typ_priv_HH_Lebensform" for n in ("Ehepaare", "NichtehelLebensg")
])
_FAMILY_TYPES = (
    "Ehep_ohneKind", "Ehep_mind_1Kind_unter18", "Ehep_Kinder_ab18",
    "EingetrLP_ohneKind", "EingetrLP_mind_1Kind_unter18", "EingetrLP_Kinder_ab18",
    "NichtehelLG_ohneKind", "NichtehelLG_mind_1Kind_unter18",
    "NichtehelLG_Kinder_ab18", "Vater_mind_1Kind_unter18", "Vater_Kinder_ab18",
    "Mutter_mind_1Kind_unter18", "Mutter_Kinder_ab18",
)
_FAMILIES = _fields("families", (
    ["Insgesamt_Familien_Grosse_Kernfamilie_bis6undmehrPers"]
    + [f"{n}_Typ_der_Kernfamilie_nach_Kindern" for n in _FAMILY_TYPES]
    + [f"{n}_Grosse_Kernfamilie_bis6undmehrPers"
       for n in ("a2Personen", "a3Personen", "a4Personen", "a5Personen",
                 "a6Pers_und_mehr")]
))
_BUILDING_TYPES = (
    "FreiEFH", "EFH_DHH", "EFH_Reihenhaus", "Freist_ZFH", "ZFH_DHH",
    "ZFH_Reihenhaus", "MFH_3bis6Wohnungen", "MFH_7bis12Wohnungen",
    "MFH_13undmehrWohnungen", "AndererGebaeudetyp",
)
_BUILDINGS = _fields("buildings", (
    ["Insgesamt_Gebaeude_Gebaeude_nach_Baujahr_in_MZ_Klassen"]
    + [f"{n}_Geb_Gebaeudetyp_Groesse" for n in _BUILDING_TYPES]
    + [f"{n}_Gebaeude_nach_Anzahl_der_Wohnungen"
       for n in ("1_Wohnung", "2_Wohnungen", "3bis6_Wohnungen",
                 "7bis12_Wohnungen", "13undmehr_Wohnungen")]
    + [f"{n}_Gebaeude_nach_Baujahr_in_MZ_Klassen"
       for n in ("Vor1919", "a1919bis1948", "a1949bis1978", "a1979bis1990",
                 "a1991bis2000", "a2001bis2010", "a2011bis2019",
                 "a2020undspaeter")]
))
_FLOOR_SPACE = (
    ["unter30"] + [f"{n}bis{n + 9}" for n in range(30, 180, 10)] + ["180undmehr"]
)
_DWELLINGS = _fields("dwellings", (
    [f"{n}_Wohnung_Gebaeudetyp_Groesse" for n in _BUILDING_TYPES]
    + [f"{n}_Wohnungen_nach_Zahl_der_Raeume"
       for n in ("1Raum", "2Raeume", "3Raeume", "4Raeume", "5Raeume", "6Raeume",
                 "7undmehrRaeume")]
    + [f"{n}_Flaeche_der_Wohnung_10m2_Intervalle" for n in _FLOOR_SPACE]
))

COUNT_FIELDS = (
    TEN_YEAR + FIVE_CLASS + _PERSONS_OTHER
    + (HOUSEHOLDS,) + SIZES + _HOUSEHOLDS_OTHER
    + _FAMILIES + _BUILDINGS + _DWELLINGS
)

# Averages enter as inputs; Durchschnittsalter and DurchschnHHGroesse do not
# (yardstick.py compares the result with them), nor do the age-share columns.
AVERAGE_FIELDS = (
    "AnteilAuslaenderAb18_Auslaenderanteil_ab18",
    "durchschnFlaechejeWohn_Durchschn_Flaeche_je_Wohnung",
    "durchschnFlaechejeBew_Durchschn_Flaeche_je_Bewohner",
    "Eigentuemerquote_Eigentuemerquote",
    "Leerstandsquote_Leerstandsquote",
    "durchschnMieteQM_Durchschn_Nettokaltmiete",
)
YARDSTICK_BASES = (
    "Durchschnittsalter_Durchschnittsalter",
    "DurchschnHHGroesse_Durchschn_Haushaltsgroesse",
)


@dataclass(frozen=True)
class Noise:
    """Noise model of the published grid counts."""

    sd: float = 1.385
    max_shift: int = 4
    gauss_from: int = 9  # published values 0..gauss_from-1 have an exact table
    grid_max: int = 24  # largest true value in the table

    @property
    def variance(self) -> float:
        return self.sd**2 + 1 / 12


def _norm_cdf(x: float) -> float:
    return 0.5 * (1.0 + erf(x / sqrt(2.0)))


def _shift_probabilities(noise: Noise) -> np.ndarray:
    """P(shift) for the shifts -max_shift..max_shift of a large true count.

    Large means from 3 + max_shift on, where no shift leads to 1 or 2.
    """
    m = noise.max_shift
    cdf = [_norm_cdf((k + 0.5) / noise.sd) for k in range(-m - 1, m + 1)]
    probabilities = np.diff(cdf)
    probabilities[0] += cdf[0]  # the clipped tails go to the end shifts
    probabilities[-1] += 1.0 - cdf[-1]
    return probabilities


def _possible_shifts(true: int, noise: Noise) -> np.ndarray:
    """Shifts of a true count from 3 on; 1 and 2 are never published."""
    shifts = np.arange(-noise.max_shift, noise.max_shift + 1)
    return shifts[(true + shifts == 0) | (true + shifts >= 3)]


def _small_count_noise(true: int, noise: Noise) -> tuple[np.ndarray, np.ndarray]:
    """Published values of a small true count from 3 on and their probabilities.

    The mean shift is 0 and the variance that of the noise model.  Of all such
    distributions over the possible shifts k it is the one with the largest
    entropy, exp(a k + b k^2) up to a factor: it assumes nothing further.
    """
    shifts = _possible_shifts(true, noise)
    powers = np.stack([shifts, shifts**2]).astype(np.float64)
    wanted = np.array([0.0, noise.variance])

    def probabilities(ab):
        exponent = ab @ powers
        return np.exp(exponent - logsumexp(exponent))

    def covariance(ab):  # of the powers: the slope of their means
        p = probabilities(ab)
        centred = powers - (powers @ p)[:, None]
        return (centred * p) @ centred.T

    solution = root(lambda ab: powers @ probabilities(ab) - wanted, (0.0, 0.0),
                    jac=covariance, method="lm", tol=1e-15)
    p = probabilities(solution.x)
    if np.abs(powers @ p - wanted).max() > 1e-9:
        raise ValueError(f"no noise found for the true count {true} with sd {noise.sd} and "
                         f"max_shift {noise.max_shift}: {solution.message}")
    return true + shifts, p


def published_given_true(noise: Noise) -> np.ndarray:
    """P(published | true), shape (gauss_from, grid_max + 1): row published, column true.

    True 0 stays 0.  True 1 and 2 are published as 3 with probability 1/3 and
    2/3, else 0.  From true 3 the published values are 0, 3, 4, ... at most
    max_shift away, with a mean shift of 0.  Where 1 or 2 would be in reach,
    ``_small_count_noise`` gives the probabilities; farther up nothing is
    excluded and the shift is round(N(0, sd)) clipped to +-max_shift.

    Raises ValueError if no such distribution exists for ``noise``.
    """
    first_large = 3 + noise.max_shift
    # Shifts from -low to high with the mean 0 have a variance of at most low * high.
    reach = [_possible_shifts(true, noise) for true in range(3, first_large + 1)]
    highest = min(-int(k.min()) * int(k.max()) for k in reach)
    if noise.variance >= highest:
        raise ValueError(
            f"no noise table for sd {noise.sd} (variance {noise.variance:.2f}) and max_shift "
            f"{noise.max_shift}: 1 and 2 are never published, so the shifts of small counts "
            f"can only average 0 with max_shift >= 3 and, here, a variance below {highest}"
        )

    table = np.zeros((noise.gauss_from, noise.grid_max + 1))
    table[0, 0] = 1.0
    table[0, 1], table[3, 1] = 2 / 3, 1 / 3
    table[0, 2], table[3, 2] = 1 / 3, 2 / 3
    large = _shift_probabilities(noise)
    for true in range(3, noise.grid_max + 1):
        if true < first_large:
            values, p = _small_count_noise(true, noise)
        else:
            values, p = true + _possible_shifts(true, noise), large
        shown = values < noise.gauss_from
        table[values[shown], true] = p[shown]
    return table


def _counts(values: np.ndarray) -> np.ndarray:
    """float64 copy in which unpublished (NaN) counts are 0."""
    return np.nan_to_num(np.array(values, dtype=np.float64), copy=False)


def _sums_3x3(counts: np.ndarray, pop: np.ndarray, km: np.ndarray,
              squares: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Counts and inhabitants summed over the 3x3 km around each of ``squares``.

    ``squares`` are rows of ``km``; the sum includes the square itself, and
    squares that are not in ``km`` count as zero.  Only the requested squares
    are summed, so a block of cells pays for its own squares, not for all.
    """
    # One integer key per square, with an empty margin of one km so that a
    # neighbour beyond the edge never gets the key of another square.
    km = np.asarray(km, dtype=np.int64)
    offset = km - km.min(axis=0) + 1
    width = int(offset[:, 1].max()) + 2
    key = offset[:, 0] * width + offset[:, 1]
    order = np.argsort(key)
    sorted_key = key[order]

    sums = np.zeros((len(squares), counts.shape[1]))
    pop_sums = np.zeros(len(squares))
    for east in (-1, 0, 1):
        for north in (-1, 0, 1):
            wanted = key[squares] + east * width + north
            at = np.minimum(np.searchsorted(sorted_key, wanted), len(key) - 1)
            hit = np.flatnonzero(sorted_key[at] == wanted)
            rows = order[at[hit]]
            sums[hit] += _counts(counts[rows])
            pop_sums[hit] += _counts(pop[rows])
    return sums, pop_sums


def local_profile(own: np.ndarray, pop: np.ndarray, parent: np.ndarray,
                  parent_counts: np.ndarray, parent_pop: np.ndarray,
                  parent_km: np.ndarray, national: np.ndarray, *,
                  weight_km: float = 60.0, weight_area: float = 300.0) -> np.ndarray:
    """Expected count per inhabitant of each cell, shape (n, K), without the cell itself.

    The share in the rest of the km square is shrunk towards the share in the
    rest of its 3x3 km area (worth ``weight_km`` inhabitants), and that one
    towards the ``national`` share (``weight_area`` inhabitants).

    ``own`` and ``pop`` are the published counts and inhabitants of n cells,
    ``parent`` is the row of their km square in ``parent_counts``,
    ``parent_pop`` and ``parent_km`` (integer east, north in km).
    """
    parent = np.asarray(parent)
    if (parent < 0).any():
        raise ValueError("local_profile: every cell needs a km square (parent >= 0)")
    own, pop = _counts(own), _counts(pop)
    parent_counts, parent_pop = np.asarray(parent_counts), np.asarray(parent_pop)

    def share_of_rest(total, total_pop, prior, weight):
        # The cell's own values are subtracted because the profile predicts
        # them: left in, a cell's own noise would enter its expected value and
        # the regression would learn to reproduce the noise it has to remove.
        # The published totals carry their own noise, so a rest can fall below 0.
        total -= own
        np.maximum(total, 0, out=total)
        total += weight * prior
        total /= (np.maximum(total_pop - pop, 0) + weight)[:, None]
        return total

    squares, row = np.unique(parent, return_inverse=True)
    sums, pop_sums = _sums_3x3(parent_counts, parent_pop, parent_km, squares)
    area = share_of_rest(sums[row], pop_sums[row], np.asarray(national), weight_area)
    return share_of_rest(_counts(parent_counts[parent]), _counts(parent_pop[parent]),
                         area, weight_km)


@dataclass(frozen=True)
class Features:
    """Standardised inputs of the regressions for n cells.

    ``z`` (n, F) holds the count fields, the averages, their missing flags, the
    size features and a column of ones, named by ``names``.  ``expected`` and
    ``scale`` (n, K) undo the standardisation of the count fields.
    """

    names: tuple[str, ...]
    z: np.ndarray
    expected: np.ndarray
    scale: np.ndarray
    pop: np.ndarray
    target_columns: np.ndarray  # columns of the target fields in z


def build_features(own: np.ndarray, averages: np.ndarray, parent_averages: np.ndarray,
                   pop: np.ndarray, profile: np.ndarray, parent_pop_of_cell: np.ndarray,
                   noise: Noise, *, targets: Sequence[int] | None = None) -> Features:
    """Standardise the published values of n cells against their local profile.

    ``averages`` and ``parent_averages`` are the published averages of the cell
    and of its km square.  ``targets`` are the columns of the target fields in
    ``own``; by default the positions of TARGETS for the full registry, else all.
    """
    own, pop = _counts(own), _counts(pop)
    n, k = own.shape
    full = k == len(COUNT_FIELDS)
    if targets is None:
        targets = [COUNT_FIELDS.index(t) for t in TARGETS] if full else range(k)
    target_columns = np.array(targets, dtype=np.int64)

    expected = pop[:, None] * profile
    scale = np.sqrt(noise.variance + expected)
    difference = np.asarray(averages, dtype=np.float64) - parent_averages
    missing = np.isnan(difference)
    difference = np.where(missing, 0.0, np.clip(difference, -60, 60))
    z = np.concatenate([
        ((own - expected) / scale).astype(np.float32),
        difference.astype(np.float32),
        missing.astype(np.float32),
        # Published populations start at 3; the floor only keeps the log finite.
        np.log(np.maximum(pop, 1.0)).astype(np.float32)[:, None],
        np.log1p(_counts(parent_pop_of_cell)).astype(np.float32)[:, None],
        (30 * profile[:, target_columns]).astype(np.float32),
        np.ones((n, 1), dtype=np.float32),
    ], axis=1)

    count_names = [f.base for f in COUNT_FIELDS] if full else [f"count_{i}" for i in range(k)]
    n_averages = difference.shape[1]
    average_names = (list(AVERAGE_FIELDS) if n_averages == len(AVERAGE_FIELDS)
                     else [f"average_{i}" for i in range(n_averages)])
    names = (
        count_names + average_names + [f"{a}_missing" for a in average_names]
        + ["log_population", "log1p_population_1km"]
        + [f"{count_names[c]}_profile_x30" for c in target_columns] + ["constant"]
    )
    return Features(tuple(names), z, expected, scale, pop, target_columns)


# Lower edges of the size classes; each class has its own regressions.
SIZE_CLASS_EDGES = (3, 5, 7, 10, 14, 20, 30, 45, 70, 110, 200)
_BLOCK = 50_000  # cells held as float64 at a time
_FEW_LEARNING_CELLS = 100_000  # fit warns below; a national run has about 270,000


def size_class(pop: np.ndarray) -> np.ndarray:
    """Size class (0 to 10) of each number of inhabitants; below 3 counts as class 0."""
    return np.maximum(np.searchsorted(SIZE_CLASS_EDGES, _counts(pop), side="right") - 1, 0)


def _blocks(rows: np.ndarray) -> Iterator[np.ndarray]:
    for start in range(0, len(rows), _BLOCK):
        yield rows[start:start + _BLOCK]


# Rule for the household total (``calibrated_households``). The numbers are measured on the published km squares,
# see "Household total" in docs/METHOD.md.
_HOUSEHOLDS_BEHIND_3 = 2.72  # true households behind a published 3, on average
_HOUSEHOLDS_GAUSS_FROM = 4  # from here on the weighted mean: for 4 and 5 the noise table yields too many households
_HOUSEHOLDS_ERROR = 0.45  # smallest error variance per predicted household, 0.1 for the other fields


class SharedNoiseError(ValueError):
    """The prediction knows the noise of the value it was compared with."""


class SameGroup(NamedTuple):
    """Share of cells in which two fields count the same group (see ``same_group``)."""

    share: float
    error: float  # standard error of the share
    found: bool  # the share is large enough and beyond chance


@cache
def _highest_peak(noise: Noise) -> float:
    """How much more often than 1 two values with independent noise can differ by 0."""
    p = _shift_probabilities(noise)
    by_one = float(p[1:] @ p[:-1])
    return float(p @ p) / by_one if by_one else np.inf


def same_group(x: np.ndarray, y: np.ndarray, noise: Noise, *, min_value: int = 8,
               min_cells: int = 300, min_share: float = 0.05,
               min_errors: float = 3) -> SameGroup | None:
    """In how many cells the published counts ``x`` and ``y`` count the same group.

    Only cells in which both are at least ``min_value`` are used.  The same group
    has the same published number, but equal numbers also occur by chance, and
    more often than numbers that differ by one: differences peak at 0.  For a peak
    of normal shape ln(p0 / p1) is a third of ln(p1 / p2), where p0, p1 and p2 are
    the frequencies of the differences 0, 1 and 2, the latter two per sign.  So
    the frequency of the differences 1 and 2 gives the chance level at 0.  It is
    at least p1, and at most what independent noise allows.

    The frequencies have to cover the same range of the mean of both values.
    Equal pairs start at the mean ``min_value``, pairs that differ by one half a
    step higher.  Where counts get rare quickly this alone would look like a
    shared group.  Everything therefore starts at ``min_value`` + 0.5: equal
    pairs at ``min_value`` are left out, and pairs that differ by one and start
    there count half.

    The standard error takes the ratio of chance level and p1 as known.  Returns
    None if nothing can be said: fewer than ``min_cells`` cells, or only equal
    pairs at ``min_value``.
    """
    lower = np.minimum(x, y)
    both = lower >= min_value
    cells = np.count_nonzero(both)
    if cells < min_cells:
        return None
    difference, edge = np.abs(x[both] - y[both]), lower[both] == min_value
    equal, by_one = difference == 0, difference == 1
    equal_edge = np.count_nonzero(equal & edge)
    by_one_edge = np.count_nonzero(by_one & edge) / 2
    total = cells - equal_edge - by_one_edge
    if not total:
        return None
    n0 = np.count_nonzero(equal) - equal_edge
    n1 = (np.count_nonzero(by_one) - by_one_edge) / 2
    n2 = np.count_nonzero(difference == 2) / 2

    peak = 1.0  # chance level relative to n1; without n1 there is none
    if n1:
        peak = min(max((n1 / n2) ** (1 / 3) if n2 else np.inf, 1.0), _highest_peak(noise))
    share = float((n0 - peak * n1) / total)
    error = float(np.sqrt(n0 + peak**2 * n1 / 2) / total)
    return SameGroup(share, error, share >= min_share and share >= min_errors * error)


SHARED_GROUPS_MIN_POP = 30  # smaller cells are not used to look for shared groups

# One household can be one family in one dwelling in one building, so fields of these
# units can count the same group.  Persons are compared only with persons.
_LINKED_UNITS = frozenset({"households", "families", "buildings", "dwellings"})


def shared_groups(own: np.ndarray, pop: np.ndarray, units: Sequence[str],
                  targets: Sequence[int], noise: Noise) -> dict[int, tuple[int, ...]]:
    """Fields that too often carry the noise of a target, by target column.

    Two fields that count the same group carry the same published number, noise
    included, so such a field would hand the target its own noise.  ``same_group``
    decides from the cells with at least 30 inhabitants.

    Households, families, buildings and dwellings are compared with each other,
    persons only with persons.  A target of the linked units also loses the
    fields that share a group with one of its own shared fields.  This is one
    step and is not repeated.

    ``targets`` and the result are column positions of ``own``; targets without
    a shared field of their own do not appear.
    """
    own = _counts(np.asarray(own)[np.asarray(pop) >= SHARED_GROUPS_MIN_POP])
    linked = np.array([unit in _LINKED_UNITS for unit in units])

    @cache
    def sharing(of: int) -> frozenset[int]:
        """Fields that share a group with field ``of`` often enough."""
        comparable = linked if linked[of] else np.array([u == units[of] for u in units])
        results = {int(field): same_group(own[:, of], own[:, field], noise)
                   for field in np.flatnonzero(comparable) if field != of}
        return frozenset(field for field, result in results.items() if result and result.found)

    found = {}
    for target in map(int, targets):
        fields = direct = sharing(target)
        if linked[target]:
            fields = direct.union(*(sharing(field) for field in direct)) - {target}
        if fields:
            found[target] = tuple(sorted(fields))
    return found


@dataclass(frozen=True)
class LinearModel:
    """One linear model per size class and target field.

    ``coefficients`` (11, T, F) apply to the F features ``names``; excluded
    inputs and the target itself have the coefficient 0.  ``error_ratio``
    (11, T) is the error variance per expected count.  ``excluded`` lists by
    target the fields that can carry its noise (see ``shared_groups``).
    ``size_class_edges`` and ``noise_variance`` are those the model was learned
    with, ``calibrated_households`` tells whether a published 3 was learned as the
    households behind it (see ``fit``).  ``predict`` checks the edges; it does not
    know the noise model and the rule, so whoever loads a model has to compare them.
    """

    names: tuple[str, ...]
    targets: tuple[str, ...]
    coefficients: np.ndarray
    error_ratio: np.ndarray
    excluded: dict[str, tuple[str, ...]]
    size_class_edges: tuple[int, ...]
    noise_variance: float
    calibrated_households: bool = False

    def save(self, path: str | Path) -> None:
        pairs = [(target, field) for target, fields in self.excluded.items() for field in fields]
        with open(path, "wb") as fh:  # an open file keeps numpy from changing the name
            np.savez(fh, names=np.array(self.names), targets=np.array(self.targets),
                     coefficients=self.coefficients, error_ratio=self.error_ratio,
                     excluded=np.array(pairs, dtype=np.str_).reshape(-1, 2),
                     size_class_edges=np.array(self.size_class_edges),
                     noise_variance=np.array(self.noise_variance),
                     calibrated_households=np.array(self.calibrated_households))

    @classmethod
    def load(cls, path: str | Path) -> LinearModel:
        with np.load(path, allow_pickle=False) as data:
            excluded: dict[str, tuple[str, ...]] = {}
            for target, field in data["excluded"].tolist():
                excluded[target] = excluded.get(target, ()) + (field,)
            return cls(tuple(data["names"].tolist()), tuple(data["targets"].tolist()),
                       data["coefficients"], data["error_ratio"], excluded,
                       tuple(data["size_class_edges"].tolist()), float(data["noise_variance"]),
                       # Files from before the rule do not have the entry.
                       "calibrated_households" in data and bool(data["calibrated_households"]))


def _barred_inputs(names: Sequence[str], columns: np.ndarray,
                   shared: dict[int, tuple[int, ...]]) -> np.ndarray:
    """Inputs a regression must not use, bool (size classes, targets, features)."""
    barred = np.zeros((len(SIZE_CLASS_EDGES), len(columns), len(names)), dtype=bool)
    for j, c in enumerate(columns):
        barred[:, j, [c, *shared.get(int(c), ())]] = True
    # In small cells the classes of the two age tables often hold the same people.
    # shared_groups looks only at larger cells, so the other table is left out here.
    small = np.array(SIZE_CLASS_EDGES) < 30
    for table, other in ((TEN_YEAR, FIVE_CLASS), (FIVE_CLASS, TEN_YEAR)):
        bases = {f.base for f in table}
        rows = [j for j, c in enumerate(columns) if names[c] in bases]
        other_bases = {f.base for f in other}
        inputs = [i for i, name in enumerate(names) if name in other_bases]
        barred[np.ix_(small, rows, inputs)] = True
    return barred


def _linear_prediction(features: Features, rows: np.ndarray,
                       coefficients: np.ndarray) -> np.ndarray:
    """Predicted target values of cells ``rows``, all of one size class."""
    at = np.ix_(rows, features.target_columns)
    deviation = features.z[rows].astype(np.float64) @ coefficients.T
    return np.maximum(features.expected[at] + features.scale[at] * deviation, 0)


def fit(features: Features, own: np.ndarray, learn: np.ndarray, units: Sequence[str],
        noise: Noise, *, min_class_cells: int = 300,
        calibrated_households: bool = False) -> LinearModel:
    """Learn each target field from all other features, on the cells ``learn`` (bool).

    One ridge regression per size class and target.  ``own`` are the published
    counts (n, K) and ``units`` their units, in the order of the count fields.

    A size class with fewer than ``min_class_cells`` learning cells is not
    learned: about 160 inputs would fit so few cells almost exactly and the error
    ratio would come out far too small.  It gets the coefficients 0, so its
    prediction is the local profile, and the error ratio of the profile (not of
    the more precise regression) in the nearest learned class.  If no class is
    learned the ratio is 1, the variance of a Poisson count.

    The error ratios are measured on the learning cells themselves, which is
    accurate only for many cells; a warning is logged below 100,000.

    With ``calibrated_households`` a published household total of 3 is learned as
    the mean of the true totals behind it, since 1 and 2 are published as 3 too.
    Its error ratio still compares with the published 3; ``denoise_cells`` puts a
    larger smallest error in its place.
    """
    own, learn = np.asarray(own), np.asarray(learn)
    n, k = features.expected.shape
    if own.shape != (n, k) or learn.shape != (n,) or learn.dtype != bool or len(units) != k:
        raise ValueError(
            f"fit: expected own ({n}, {k}), a bool mask learn ({n},) and {k} units, "
            f"got own {own.shape}, learn {learn.dtype} {learn.shape}, {len(units)} units"
        )
    names, columns = features.names, features.target_columns
    households = names.index(HOUSEHOLDS.base) if calibrated_households else None
    # Population 0 takes a cell out of the comparison without copying the rest.
    shared = shared_groups(own, np.where(learn, features.pop, 0), units, columns, noise)
    barred = _barred_inputs(names, columns, shared)

    classes = size_class(features.pop)
    cells = np.bincount(classes[learn], minlength=len(SIZE_CLASS_EDGES))
    coefficients = np.zeros(barred.shape)
    error_ratio = np.ones(barred.shape[:2])
    profile_ratio = np.ones(barred.shape[:2])
    learned = np.flatnonzero(cells >= max(min_class_cells, 1))
    for b in learned:
        rows = np.flatnonzero(learn & (classes == b))
        gram = np.zeros((len(names), len(names)))
        fewer = np.zeros(len(names))
        for block in _blocks(rows):
            z = features.z[block].astype(np.float64)
            gram += z.T @ z
            if calibrated_households:
                three = own[block, households] == 3
                fewer += (_HOUSEHOLDS_BEHIND_3 - 3) / features.scale[block[three], households] @ z[three]
        gram_ridge = gram + (20 + 0.002 * len(rows)) * np.eye(len(names))
        if calibrated_households:  # below, this column is only the right-hand side of its own regression
            gram[:, households] += fewer
        for j, c in enumerate(columns):
            use = np.flatnonzero(~barred[b, j])
            coefficients[b, j, use] = np.linalg.solve(gram_ridge[np.ix_(use, use)], gram[use, c])

        squared, profile_squared, total = np.zeros((3, len(columns)))
        for block in _blocks(rows):
            at = np.ix_(block, columns)
            expected, published = features.expected[at], _counts(own[at])
            # Noise of the published value itself.  A true 0 (Poisson probability
            # exp(-expected)) is published without noise.
            noise_part = noise.variance * (1 - np.exp(-expected))
            value = _linear_prediction(features, block, coefficients[b])
            squared += ((value - published) ** 2 - noise_part).sum(axis=0)
            profile_squared += ((expected - published) ** 2 - noise_part).sum(axis=0)
            total += expected.sum(axis=0)
        total = np.maximum(total, 1e-9)
        error_ratio[b] = np.maximum(squared / total, 0.02)
        profile_ratio[b] = np.maximum(profile_squared / total, 0.02)

    not_learned = np.setdiff1d(np.arange(len(cells)), learned)
    if len(learned):
        for b in not_learned:
            distance = np.abs(learned - b)
            error_ratio[b] = profile_ratio[learned[distance == distance.min()]].max(axis=0)
    excluded = {names[c]: tuple(names[f] for f in fields) for c, fields in shared.items()}
    # The names are in ``excluded`` and in the report; for some targets there are many.
    left_out = ", ".join(f"{target} ({len(fields)})" for target, fields in excluded.items())
    log.info(
        f"learned from {cells.sum():,} cells; "
        f"number of fields left out for counting the same group: {left_out or 'none'}"
    )
    if len(not_learned):
        log.warning(
            f"{len(learned)} of {len(cells)} size classes learned, the others use the local "
            f"profile only; fewer than {min_class_cells} learning cells in class (cells): "
            + ", ".join(f"{b} ({cells[b]:,})" for b in not_learned)
        )
    if cells.sum() < _FEW_LEARNING_CELLS:
        log.warning(
            f"only {cells.sum():,} learning cells (fewer than {_FEW_LEARNING_CELLS:,}): the error "
            f"ratios are too optimistic, and fields that count the same group may stay undetected"
        )
    return LinearModel(names, tuple(names[c] for c in columns), coefficients, error_ratio,
                       excluded, SIZE_CLASS_EDGES, noise.variance, calibrated_households)


def predict(model: LinearModel, features: Features) -> tuple[np.ndarray, np.ndarray]:
    """Predicted target values and their error variances, both (n, T).

    The published value of a target is not an input of its own prediction, but a
    trace of its noise is.  The local profile subtracts the value from a km total
    that has noise of its own, so the value's noise enters ``expected`` and the
    ``_profile_x30`` input of the target with a minus sign, and the regression
    partly adds it back.  This known, small approximation comes with the
    specified profile; without the profile inputs the measured error is larger.
    """
    if model.size_class_edges != SIZE_CLASS_EDGES:
        raise ValueError(
            f"predict: the model was learned with the size class edges "
            f"{model.size_class_edges}, not {SIZE_CLASS_EDGES}"
        )
    columns = features.target_columns
    if tuple(features.names) != model.names:
        different = [f"{a} / {b}" for a, b in zip(model.names, features.names) if a != b][:3]
        raise ValueError(
            f"predict: the model was learned with other features ({len(model.names)} in the "
            f"model, {len(features.names)} here; first differences: {different})"
        )
    targets = tuple(features.names[c] for c in columns)
    if targets != model.targets:
        raise ValueError(f"predict: the model has the target fields {model.targets}, not {targets}")

    classes = size_class(features.pop)
    value = np.empty((len(classes), len(columns)))
    profile_only = 0
    for b in np.unique(classes):
        rows = np.flatnonzero(classes == b)
        profile_only += 0 if model.coefficients[b].any() else len(rows)
        for block in _blocks(rows):
            value[block] = _linear_prediction(features, block, model.coefficients[b])
    variance = model.error_ratio[classes] * features.expected[:, columns]
    if profile_only:
        log.warning(
            f"{profile_only:,} of {len(classes):,} cells are in size classes the model "
            f"has not learned: predicted from the local profile only"
        )
    bad = ~(np.isfinite(value) & np.isfinite(variance)).all(axis=1)
    if bad.any():
        raise ValueError(f"predict: {bad.sum():,} cells have features that are not finite")
    return value, variance


_COMPARISON_MIN_POP = 30  # smaller cells are left out of the hidden-value comparison


def hidden_value_error(prediction: np.ndarray, variance: np.ndarray, own: np.ndarray,
                       expected: np.ndarray, pop: np.ndarray, noise: Noise, *,
                       fields: Sequence[str] = tuple(t.base for t in TARGETS)) -> pd.DataFrame:
    """Error variance of predictions, measured against the published values left out of them.

    All arrays are (n, T) over the target ``fields``, ``pop`` is (n,).  The
    noise of a hidden value is taken as independent of its prediction, so the
    mean squared difference is the error variance plus the noise variance.  This
    is a close approximation: a small trace of the noise reaches the prediction
    through the local profile (see ``predict``).
    ``remaining_variance`` is the error variance of the estimate, i.e. of the mean
    of prediction and published value with the weights that ``combine`` takes from
    ``variance`` (see ``applied_variance``).  Uses cells with at least 30
    inhabitants and an expected count of at least 8.

    Raises SharedNoiseError if an error variance from 150 cells or more is
    negative: then the prediction follows the noise of the hidden value.
    """
    prediction, variance, own, expected, pop = map(np.asarray, (prediction, variance, own, expected, pop))
    shape = (len(pop), len(fields))
    if not prediction.shape == variance.shape == own.shape == expected.shape == shape:
        raise ValueError(
            f"hidden_value_error: expected the shape {shape} (cells, fields), got prediction "
            f"{prediction.shape}, variance {variance.shape}, own {own.shape}, expected {expected.shape}"
        )
    finite = np.isfinite(prediction)
    if not finite.all():
        bad = [field for field, ok in zip(fields, finite.all(axis=0)) if not ok]
        raise ValueError(f"hidden_value_error: predictions that are not finite in {', '.join(bad)}")
    nv = noise.variance
    rows = []
    for j, field in enumerate(fields):
        q = (pop >= _COMPARISON_MIN_POP) & (expected[:, j] >= 8)
        n = int(np.count_nonzero(q))
        v = remaining = np.nan
        if n:
            squared = (prediction[q, j] - _counts(own[q, j])) ** 2
            v = np.mean(squared) - nv
            weight = nv / (variance[q, j].astype(np.float64) + nv)  # of the prediction
            # A variance estimated from few cells can fall below 0.
            remaining = max(np.mean(weight ** 2 * (squared - nv)), 0.0) + np.mean((1 - weight) ** 2) * nv
        rows.append((field, n, v, remaining))
    table = pd.DataFrame(rows, columns=["field", "n", "error_variance", "remaining_variance"])
    alarm = table[(table["n"] >= 150) & (table["error_variance"] < 0)]
    if len(alarm):
        found = ", ".join(f"{r.field} ({r.error_variance:.2f}, n={r.n})" for r in alarm.itertuples())
        raise SharedNoiseError(
            f"negative error variance: the prediction follows the noise of the hidden value, "
            f"so an input counts the same group: {found}"
        )
    return table


_POSTERIOR_BLOCK = 500_000  # values below gauss_from combined at a time (25 true values each)


def applied_variance(prediction: np.ndarray, variance: np.ndarray,
                     smallest_error: float | np.ndarray = 0.1) -> np.ndarray:
    """Error variance used for a prediction: at least 0.05 + ``smallest_error`` * prediction."""
    return np.maximum(variance, 0.05 + smallest_error * np.asarray(prediction, dtype=np.float64))


def combine(prediction: np.ndarray, variance: np.ndarray, published: np.ndarray,
            noise: Noise) -> np.ndarray:
    """Best estimate from a prediction and the published value, same shape as both.

    ``variance`` is the error variance of the prediction (see ``applied_variance``).
    From ``gauss_from`` on, the two are averaged with the inverse of their variances
    as weights.
    Smaller published values, and unpublished ones (0), are noisy in an uneven
    way: there the result is the mean over the possible true values, weighted by
    the exact noise table and a normal curve around the prediction.
    """
    prediction = np.asarray(prediction, dtype=np.float64)
    published = _counts(published)
    out = ((prediction / variance + published / noise.variance)
           / (1 / variance + 1 / noise.variance))

    with np.errstate(divide="ignore"):
        log_table = np.log(published_given_true(noise))
    true = np.arange(noise.grid_max + 1)
    small = np.flatnonzero(published < noise.gauss_from)
    for start in range(0, len(small), _POSTERIOR_BLOCK):
        at = small[start:start + _POSTERIOR_BLOCK]
        value = published.flat[at]
        row = value.astype(np.int64)
        if (row != value).any() or (row < 0).any() or np.isneginf(log_table[row]).all(axis=1).any():
            raise ValueError("combine: published counts are 0 or whole numbers from 3")
        # In logs, with the maximum subtracted: far from the prediction every
        # weight would otherwise round to 0.
        weight = true - prediction.flat[at][:, None]
        weight **= 2
        weight /= -2 * variance.flat[at][:, None]
        weight += log_table[row]
        weight -= weight.max(axis=1, keepdims=True)
        np.exp(weight, out=weight)
        out.flat[at] = weight @ true / weight.sum(axis=1)
    return out


_MIXED_BELOW = 6  # inhabitants


def _is_mixed(published: np.ndarray, pop: np.ndarray, households: np.ndarray,
              below: float) -> np.ndarray:
    """Cells of an age table that ``mix_small_cells`` changes (bool)."""
    small = (_counts(pop) < below) | (_counts(households) <= 0)
    return small & (_counts(published).sum(axis=1) > 0)


def mix_small_cells(estimate: np.ndarray, published: np.ndarray, pop: np.ndarray,
                    households: np.ndarray, *, below: float = _MIXED_BELOW,
                    raw_weight: float = 0.5) -> np.ndarray:
    """One age table (n, classes) in which small cells keep part of the published values.

    In cells with fewer than ``below`` inhabitants or without published
    ``households`` the result is the mean of estimate and published values, both
    scaled to ``pop`` and the latter with the weight ``raw_weight``.  Cells
    without any published class keep the estimate.
    """
    out = np.array(estimate, dtype=np.float64)
    rows = np.flatnonzero(_is_mixed(published, pop, households, below))
    inhabitants = _counts(pop)[rows, None]

    def scaled(values):
        return values * (inhabitants / np.maximum(values.sum(axis=1, keepdims=True), 1e-9))

    out[rows] = ((1 - raw_weight) * scaled(out[rows])
                 + raw_weight * scaled(_counts(published)[rows]))
    return out


@dataclass(frozen=True)
class DenoiseResult:
    """Denoised target fields, the model behind them and a JSON-serialisable report.

    ``values`` has the rows of the cells, GITTER_ID_100m and the 21 target
    columns under their raw names.  ``report`` holds ``hidden_values`` (the
    table of ``hidden_value_error`` as records), ``excluded_pairs`` (target,
    field left out), ``cells`` (numbers of cells) and ``mixed_cells`` (small
    cells that keep half of the published ages).
    """

    values: pd.DataFrame
    model: LinearModel
    report: dict


_PREDICTION_BLOCK = 250_000  # cells predicted at a time


def _matrix(frame: pd.DataFrame, columns: Sequence[str],
            rows: np.ndarray | slice = slice(None)) -> np.ndarray:
    """``columns`` of some ``rows`` as float32; counts are far below its limit of 2**24."""
    first = frame[columns[0]].to_numpy()[rows]
    out = np.empty((len(first), len(columns)), dtype=np.float32)
    for j, name in enumerate(columns):
        out[:, j] = frame[name].to_numpy()[rows]
    return out


def _km_position(ids: pd.Series) -> np.ndarray:
    """Integer (east, north) in km of 1 km grid IDs such as CRS3035RES1000mN2689000E4337000."""
    metres = ids.str.extract(r"N(?P<north>\d+)E(?P<east>\d+)$")[["east", "north"]]
    return metres.astype(np.int64).to_numpy() // 1000


def denoise_cells(cells: pd.DataFrame, parents: pd.DataFrame, noise: Noise, *,
                  learn_share: float, seed: int, model: LinearModel | None = None,
                  exclude_from_learning: np.ndarray | None = None,
                  calibrated_households: bool = True) -> DenoiseResult:
    """Denoise the target fields of all 100 m cells.

    ``cells`` and ``parents`` (km squares) carry the columns of the merge stage
    and GITTER_ID_1km, ``cells`` also GITTER_ID_100m.

    The regressions are learned on the cells of km squares drawn with the
    probability ``learn_share``.  Each square has its own random number, in the
    order of the sorted IDs, so neither the row order nor
    ``exclude_from_learning`` (bool, rows of ``cells`` never learned from)
    changes the draw.  With a ``model`` nothing is learned.

    Cells without inhabitants or without a row for their km square keep the
    published values, with 0 for unpublished ones.  Household sizes and total
    are not made to add up here.

    ``calibrated_households`` corrects the household total.  Its prediction is
    compared with the published number, whose noise other fields of a small cell
    carry and whose very presence their gaps reveal, so the measured error comes
    out far too small: the rule sets a larger one.  A published 3 is learned as the
    households behind it (see ``fit``), and only a 3 goes through the noise table,
    which yields too many households for a published 4 or 5.

    The hidden values of the report are out of sample: they are those of
    ``exclude_from_learning`` if given, else those of the squares not drawn.
    """
    if model is not None and model.noise_variance != noise.variance:
        raise ValueError(
            f"denoise_cells: the model was learned with the noise variance "
            f"{model.noise_variance}, not {noise.variance}"
        )
    if model is not None and model.calibrated_households != calibrated_households:
        raise ValueError(
            f"denoise_cells: the model was learned with calibrated_households = "
            f"{model.calibrated_households}, not {calibrated_households}"
        )
    n = len(cells)
    if exclude_from_learning is not None:
        exclude_from_learning = np.asarray(exclude_from_learning)
        if exclude_from_learning.shape != (n,) or exclude_from_learning.dtype != bool:
            raise ValueError(f"denoise_cells: exclude_from_learning must be a bool mask ({n},)")

    counts_100m, averages_100m, target_names = (
        [column(b, "100m") for b in bases]
        for bases in ([f.base for f in COUNT_FIELDS], AVERAGE_FIELDS, [t.base for t in TARGETS])
    )
    square_ids = pd.Index(parents["GITTER_ID_1km"])
    if not square_ids.is_unique:
        raise ValueError("denoise_cells: parents has more than one row for a GITTER_ID_1km")
    parent_counts = _matrix(parents, [column(f.base, "1km") for f in COUNT_FIELDS])
    parent_averages = _matrix(parents, [column(b, "1km") for b in AVERAGE_FIELDS])
    parent_pop = _counts(parents[column(POPULATION, "1km")])
    parent_km = _km_position(parents["GITTER_ID_1km"])
    national = np.nansum(parent_counts, axis=0, dtype=np.float64) / parent_pop.sum()

    pop = _counts(cells[column(POPULATION, "100m")])
    square = square_ids.get_indexer(cells["GITTER_ID_1km"])  # -1 without a square
    predicted = (pop > 0) & (square >= 0)

    order = np.argsort(square_ids.to_numpy())
    drawn_squares = np.empty(len(square_ids), dtype=bool)
    drawn_squares[order] = np.random.default_rng(seed).random(len(square_ids)) < learn_share
    drawn = predicted.copy()
    drawn[predicted] = drawn_squares[square[predicted]]
    if exclude_from_learning is None:
        learn, hidden = drawn, predicted & ~drawn
    else:
        learn, hidden = drawn & ~exclude_from_learning, predicted & exclude_from_learning

    def published_and_features(rows: np.ndarray) -> tuple[np.ndarray, Features]:
        own, at = _matrix(cells, counts_100m, rows), square[rows]
        profile = local_profile(own, pop[rows], at, parent_counts, parent_pop, parent_km, national)
        return own, build_features(own, _matrix(cells, averages_100m, rows), parent_averages[at],
                                   pop[rows], profile, parent_pop[at], noise)

    learned = 0
    if model is None:
        rows = np.flatnonzero(learn)
        learned = len(rows)
        own, features = published_and_features(rows)
        model = fit(features, own, np.ones(learned, dtype=bool), [f.unit for f in COUNT_FIELDS], noise,
                    calibrated_households=calibrated_households)
        del own, features

    values = np.empty((n, len(TARGETS)))
    raw_rows = np.flatnonzero(~predicted)
    values[raw_rows] = _counts(_matrix(cells, target_names, raw_rows))
    ten_year = slice(0, len(TEN_YEAR))
    five_class = slice(ten_year.stop, ten_year.stop + len(FIVE_CLASS))
    household_fields = slice(five_class.stop, len(TARGETS))  # sizes, then the total
    smallest_error = np.full(len(TARGETS), 0.1)
    if calibrated_households:
        smallest_error[-1] = _HOUSEHOLDS_ERROR
    compared, mixed_cells = [], 0
    predicted_rows = np.flatnonzero(predicted)
    for start in range(0, len(predicted_rows), _PREDICTION_BLOCK):
        rows = predicted_rows[start:start + _PREDICTION_BLOCK]
        own, features = published_and_features(rows)
        prediction, variance = predict(model, features)
        variance = applied_variance(prediction, variance, smallest_error)
        own = own[:, features.target_columns]
        expected = features.expected[:, features.target_columns]
        del features

        keep = hidden[rows] & (pop[rows] >= _COMPARISON_MIN_POP)
        compared.append([a[keep].astype(np.float32) for a in (prediction, variance, own, expected)]
                        + [pop[rows][keep]])

        estimate = combine(prediction, variance, own, noise)
        if calibrated_households:
            estimate[:, -1] = combine(prediction[:, -1], variance[:, -1], own[:, -1],
                                      replace(noise, gauss_from=_HOUSEHOLDS_GAUSS_FROM))
        households = _counts(own[:, -1])
        mixed = np.zeros(len(rows), dtype=bool)
        for table in (ten_year, five_class):
            estimate[:, table] = mix_small_cells(estimate[:, table], own[:, table],
                                                 pop[rows], households)
            mixed |= _is_mixed(own[:, table], pop[rows], households, _MIXED_BELOW)
        mixed_cells += int(np.count_nonzero(mixed))
        estimate[households <= 0, household_fields] = 0
        values[rows] = estimate

    hidden_values = []
    if hidden.any():
        table = hidden_value_error(*(np.concatenate(part) for part in zip(*compared)), noise)
        # None instead of NaN, which JSON does not know.
        hidden_values = table.astype(object).where(table.notna(), None).to_dict("records")

    numbers = {
        "total": n,
        "predicted": len(predicted_rows),
        "without_population": int(np.count_nonzero(pop <= 0)),
        "without_square": int(np.count_nonzero((pop > 0) & (square < 0))),
        "learned": learned,
        "hidden": int(np.count_nonzero(hidden)),
    }
    log.info(
        f"denoised {numbers['predicted']:,} of {n:,} cells; raw values kept in "
        f"{numbers['without_population']:,} cells without population and "
        f"{numbers['without_square']:,} without a km square; "
        f"{mixed_cells:,} small cells keep half of the published ages"
    )
    result = pd.DataFrame(values, index=cells.index, columns=target_names)
    result.insert(0, "GITTER_ID_100m", cells["GITTER_ID_100m"])
    pairs = [[target, field] for target, fields in model.excluded.items() for field in fields]
    return DenoiseResult(result, model, {
        "hidden_values": hidden_values, "excluded_pairs": pairs,
        "cells": numbers, "mixed_cells": mixed_cells,
    })
