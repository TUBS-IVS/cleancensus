"""The owner households to expect in a row, by what the census publishes for it ([harmonize] expected_owners).

In a small cell the published owner quote is off in a known direction: the census publishes no 1 and no 2, so a few
owners become a dash and a few renters 100 %. Each kind of row therefore gets the owners measured for its kind. The
rule is the same for 1 km squares and 100 m cells. Its constants, how they were measured and where they do not hold:
docs/METHOD.md, "Expected owners".
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from cleancensus.logsetup import get_logger

log = get_logger("tenure")

RENTED = "Wohngebaeude_Anzahl_Wohnungen"  # rented dwellings: the census counts them in its table of rents

# All constants: docs/METHOD.md, "Expected owners".
FEW = 30.0                  # below this many households a row gets supplements
NO_COUNT_SHARE = 0.84       # no published number of households
DASH_THREE = 1.0            # dash, none rented, three households: owners
DASH_SHARE, DASH_MOST = 0.4, 8.0    # dash, none rented, from four households: this share of them, of at most eight
DASH_SOME_RENTED = 1.5      # dash, some rented: owners
FULL_QUOTE = 99.995         # percent; from here on a quote is 100 %
HIDDEN_RENTERS = ((5.0, 0.2), (7.0, 0.4), (FEW, 0.8))  # 100 %: renters below this many households
QUOTE_MORE = 1.0            # quote below 100 %, none rented: owners on top
NOT_LISTED_SHARE = 0.5


def _numbers(values) -> np.ndarray:
    return pd.to_numeric(pd.Series(values), errors="coerce").fillna(0.0).to_numpy(float)


def _kinds(quote, dash, households, rented) -> tuple[tuple[str, ...], np.ndarray, np.ndarray]:
    """The names of the kinds, and per row the place of its kind in them and the share of owners.

    The first kind that fits counts."""
    q, published, r = _numbers(quote), _numbers(households), _numbers(rented)
    dash = np.asarray(dash, dtype=bool)
    n = np.maximum(published, 3.0)  # the smallest number that the census publishes
    few, none_rented = n < FEW, r <= 0
    lone = np.where(n < 4, DASH_THREE, DASH_SHARE * np.minimum(n, DASH_MOST))
    renters = np.select([n < below for below, _ in HIDDEN_RENTERS], [hidden for _, hidden in HIDDEN_RENTERS], 0.0)
    rows = [
        ("no published number of households", published <= 0, NO_COUNT_SHARE),
        ("dash, few households, none rented", dash & few & none_rented, lone / n),
        ("dash, few households, some rented", dash & few & (r < n - 1), DASH_SOME_RENTED / n),
        ("any other dash", dash, 0.0),
        ("100 %", q >= FULL_QUOTE, 1.0 - renters / n),
        ("quote below 100 %, few households, none rented", (q > 0) & few & none_rented, q / 100.0 + QUOTE_MORE / n),
        ("any other quote", q > 0, q / 100.0),
        ("not listed", np.ones(len(n), dtype=bool), NOT_LISTED_SHARE),
    ]
    names, which, share = zip(*rows)
    return names, np.select(which, range(len(names))), np.clip(np.select(which, share), 0.0, 1.0)


def owner_share(quote, dash, households, rented) -> np.ndarray:
    """Share of the owners in the households of each row, between 0 and 1.

    ``quote``: published owner quote in percent, 0 or missing without one. ``dash``: the quote table lists the row
    with a dash. ``households`` and ``rented``: published households and rented dwellings.
    """
    return _kinds(quote, dash, households, rented)[2]


def expected_owners(level: str, quote, dash, published, rented, households) -> np.ndarray:
    """Owners among the adjusted ``households``: ``owner_share`` of the published numbers. Logs every kind of row."""
    names, kind, share = _kinds(quote, dash, published, rented)
    households = _numbers(households)
    inhabited = households > 0
    rows = np.bincount(kind[inhabited], minlength=len(names))
    in_them = np.bincount(kind, weights=households, minlength=len(names))
    for name, n, total in zip(names, rows, in_them, strict=True):
        log.info(f"expected owners, {level}, {name}: rows={n:,} households={total:,.0f}")
    owners = share * households
    log.info(f"expected owners, {level}: {owners.sum():,.0f} of {households.sum():,.0f} households, before the fit")
    return owners


def check_columns(present, needed: list[str], path) -> None:
    """Refuse a table without the columns of the rule."""
    for column in needed:
        if column not in present:
            raise ValueError(f"{path}: missing column {column!r}. The expected owners of a row depend on its published "
                             f"households and rented dwellings; [harmonize] expected_owners = false takes the owner "
                             f"quote as it is published")
