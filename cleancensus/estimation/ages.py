"""Who lives where some years after the census, for a given number of residents per cell.

Letting everybody grow older where they lived empties student quarters and fills suburbs with the grown-up children of
2022. People move, and others of the same age take their place. ``renewed`` mixes the two pictures: of each age, the
share that has stayed is spread like the residents who have grown older, the rest like this age in the census.

Towns publish residents by district and age. ``register_goal`` adds what such a register has shown beyond the
renewal, and ``to_districts`` carries it to the cells. Registers of the estimated year are not an input.
"""
import numpy as np

from .population import FRACTION, _advance

# Yearly moves by age: a base rate and a peak. Learned by tools/learn_moves.py from the registers of Braunschweig,
# Salzgitter and Wolfsburg up to the end of 2024. Chosen among four forms by the error in a town left out.
MOVES = dict(base=0.047, peak=2.09, age=22.0, width=3.0)
NOBODY = 1e-2  # smallest goal of a district and age group, residents


def _ratio(a, b, fill=0.0):
    a, b = np.broadcast_arrays(np.asarray(a, float), np.asarray(b, float))
    return np.divide(a, b, out=np.full(a.shape, fill), where=b > 0)


def moving_rate(base=MOVES["base"], peak=MOVES["peak"], age=MOVES["age"], width=MOVES["width"]):
    """Moves per year for the single ages 0 to 100."""
    return base + peak * np.exp(-0.5 * ((np.arange(101) - age) / width) ** 2)


def grown(census, years):
    """Residents (cells x sex x single age) at the end of 2022 + ``years`` if nobody had moved or died.

    Children born since live where the children under three of the census lived.
    """
    later = _advance(census, years)
    young = census[:, :, :3].sum(axis=(1, 2))
    births = census[:, :, :3].sum(axis=(0, 2)) / 3
    for age in range(years + 1):
        part = FRACTION if age == years else 1
        later[:, :, age] += np.outer(_ratio(young, young.sum()), births * part)
    return later


def no_guide(census, households):
    """Cells whose census ages are noise: more minors than adults, and fewer adults than households.

    Every household needs an adult, so such a cell does not show who lives there. A hall of residence has as many
    adults as households up to the noise of the census. It has no minors and stays a guide.
    """
    adults, minors = census[:, :, 18:].sum(axis=(1, 2)), census[:, :, :18].sum(axis=(1, 2))
    return (minors > adults) & (adults < households)


def renewed(census, aged, groups, *, years, rate=None, unclear=None):
    """Mix the residents who have grown older with the places of their age in the census.

    ``groups`` numbers the municipality of each cell. Its residents by sex and single age stay those of ``aged``.
    Cells marked ``unclear`` (``no_guide``) only grow older.
    """
    stay = np.exp(-(moving_rate() if rate is None else rate) * (years + FRACTION))
    guide = np.ones(len(census), bool) if unclear is None else ~unclear
    out = aged.copy()
    for group in np.unique(groups):
        rows = np.flatnonzero((groups == group) & guide)
        have, want = census[rows].sum(0), aged[rows].sum(0)
        kept = np.where(have > 0, stay, 1.0)
        out[rows] = kept * aged[rows] + (1 - kept) * census[rows] * _ratio(want, have)
    return out


def _balance(x, people, ages, rounds=200, tolerance=1e-7):
    """Scale cells x ages to the residents of every cell and the residents of every age."""
    for _ in range(rounds):
        x = x * _ratio(people, x.sum(1))[:, None]
        x = x * _ratio(ages, x.sum(0))
        if np.abs(x.sum(1) - people).max() < tolerance:
            break
    return x


def rearrange(census, aged, values, groups, *, years, unclear=None):
    """Give the residents of ``values`` the ages of the renewal.

    The residents of every cell and the sexes and single ages of every municipality stay. Cells without residents in
    the census keep the ages they have in ``values``.
    """
    shape, out = values.shape, values.reshape(len(values), -1).copy()
    new = renewed(census, aged, groups, years=years, unclear=unclear).reshape(out.shape)
    for group in np.unique(groups):
        rows = np.flatnonzero(groups == group)
        now = out[rows]
        start = np.where(new[rows].sum(1, keepdims=True) > 0, new[rows], now)
        people, ages = now.sum(1), now.sum(0)
        lost = (ages > 0) & (start[people > 0].sum(0) <= 0)
        start[:, lost] = now[:, lost]
        out[rows] = _balance(start, people, ages)
    return out.reshape(shape)


def _by_district(x, links, starts):
    single = (links.T @ x.reshape(len(x), -1)).reshape(-1, 2, 101).sum(1)
    return np.add.reduceat(single, starts, axis=1)


def _margins(x, goal, rounds=200):
    for _ in range(rounds):
        x = x * _ratio(goal.sum(1), x.sum(1))[:, None]
        x = x * _ratio(goal.sum(0), x.sum(0))
    return x


def register_goal(census, values, links, districts, register, *, years, before=None, unclear=None):
    """Residents of ``values`` by district and age group, corrected by what the register has shown.

    ``links`` holds the share of each cell in each district, ``register`` the published residents at the end of
    2022 + ``years``, its columns are the first ages of the groups. ``before`` is the same table for the end of 2022.
    With it only the change counts, and a lasting gap between census and register stays out. ``unclear`` marks the same
    cells as in ``rearrange``. The residents of every district and of every age group stay those of ``values``.
    """
    starts = list(register.columns)
    groups = np.zeros(len(census), int)

    def beyond(table, years):
        seen = table.loc[districts].to_numpy(float)
        if not np.isfinite(seen).all() or (seen < 0).any() or list(table.columns) != starts:
            raise ValueError("Invalid residents by district and age in a register")
        model = _by_district(renewed(census, grown(census, years), groups, years=years, unclear=unclear), links, starts)
        return (seen - _margins(model, seen)) / seen.sum()

    extra = beyond(register, years)
    if before is not None:
        extra = extra - beyond(before, 0)
    now = _by_district(values, links, starts)
    return _margins(np.maximum(now + extra * now.sum(), NOBODY), now)


def to_districts(values, links, goal, starts, *, rounds=60):
    """Scale the ages of the cells towards the goal of their districts.

    Cells on a border follow their shares, and what lies outside the districts has no goal. The residents of every cell
    and every single age of the municipality stay.
    """
    shape, x = values.shape, values.reshape(len(values), -1)
    people, ages = x.sum(1), x.sum(0)
    outside = 1 - np.asarray(links.sum(1)).ravel()
    edges = [*starts, 101]
    for _ in range(rounds):
        x = x.reshape(shape).copy()
        for j, (first, end) in enumerate(zip(edges, edges[1:])):
            have = links.T @ x[:, :, first:end].sum((1, 2))
            x[:, :, first:end] *= (links @ _ratio(goal[:, j], have, 1.0) + outside)[:, None, None]
        x = _balance(x.reshape(len(x), -1), people, ages, rounds=3)
    return _balance(x, people, ages).reshape(shape)
