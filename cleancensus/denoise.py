"""Census denoising: field registry and noise table.

The Zensus 2022 grid counts are published after a small random shift.  This
module lists the grid fields that take part (the registry) and gives the exact
probability table "published value given true value" of the noise model.
"""
from __future__ import annotations

from dataclasses import dataclass
from math import erf, sqrt

import numpy as np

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
# (they are yardsticks), nor do the age-share columns.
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


def published_given_true(noise: Noise) -> np.ndarray:
    """P(published | true), shape (gauss_from, grid_max + 1): row published, column true.

    True 0 stays 0.  True 1 and 2 are published as 3 with probability 1/3 and
    2/3, else 0.  From true 3 the shift is round(N(0, sd)) clipped to
    +-max_shift, and a result below 3 appears as 3.
    """
    m = noise.max_shift
    cdf = [_norm_cdf((k + 0.5) / noise.sd) for k in range(-m - 1, m + 1)]
    # P(k) for k = -m..m; the clipped tails go to the end shifts.
    p_shift = {k: cdf[k + m + 1] - cdf[k + m] for k in range(-m, m + 1)}
    p_shift[-m] += cdf[0]
    p_shift[m] += 1.0 - cdf[-1]

    table = np.zeros((noise.gauss_from, noise.grid_max + 1))
    table[0, 0] = 1.0
    table[0, 1], table[3, 1] = 2 / 3, 1 / 3
    table[0, 2], table[3, 2] = 1 / 3, 2 / 3
    for true in range(3, noise.grid_max + 1):
        for k, p in p_shift.items():
            pub = max(true + k, 3)
            if pub < noise.gauss_from:
                table[pub, true] += p
    return table
