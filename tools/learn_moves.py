"""Learn how fast people of each age are replaced by others of their age (cleancensus/estimation/ages.py, MOVES).

    python tools/learn_moves.py registers.csv census.csv

registers.csv  residents with their main home by district and age: city, district, date (YYYY-12-31), age, residents.
               ``age`` is the first age of a group. Years from --estimate on are refused: they only serve to check.
census.csv     residents of the same districts in the census: city, district, sex (0 or 1), age (0 to 100), residents.

The totals of every district and every age group are set to the register, so only the mixture of ages inside the
districts counts. Where a table for the end of 2022 exists, the change since then is compared. The tool prints the
error in every town for numbers learned in the other towns, and the numbers learned from all of them.
"""
import argparse

import numpy as np
import pandas as pd
from scipy.optimize import least_squares

from cleancensus.estimation.ages import _margins, grown, renewed

# rate (log), leave, settle. Several starts, because the error has steps where an age limit passes a group of a register.
STARTS = ([np.log(0.05), 17.6, 27.6], [np.log(0.05), 16.5, 30.5], [np.log(0.05), 18.4, 25.5])
LOWER, UPPER = np.array([-9.0, 14.0, 23.0]), np.array([0.0, 22.0, 40.0])
NOBODY_MOVES = dict(rate=0.0, leave=20.0, settle=20.0)


def numbers(q):
    return dict(rate=float(np.exp(q[0])), leave=float(q[1]), settle=float(q[2]))


def estimate(census, years, goal, starts, moves):
    groups = np.zeros(len(census), int)
    x = renewed(census, grown(census, years), groups, years=years, moves=moves).sum(1)
    return _margins(np.add.reduceat(x, starts, axis=1), goal)


def miss(case, moves):
    """Estimate minus register by district and age group, for the change since the end of 2022 where possible."""
    census, years, starts, now, before = case
    gap = estimate(census, years, now, starts, moves) - now
    return gap if before is None else gap - (estimate(census, 0, before, starts, moves) - before)


def cases(registers, census, estimated=2025):
    dates = pd.to_datetime(registers.date)
    if (dates.dt.year >= estimated).any() or not dates.dt.strftime("%m-%d").eq("12-31").all():
        raise ValueError(f"Expected registers for the end of a year before {estimated}")
    found = {}
    for city, table in registers.groupby("city"):
        home = census[census.city.eq(city)]
        years = {int(date[:4]) - 2022: t.pivot(index="district", columns="age", values="residents").dropna()
                 for date, t in table.groupby("date")}
        before = years.pop(0, None)
        for year, now in years.items():
            names = now.index.intersection(home.district.unique())
            names = names if before is None else names.intersection(before.index)
            x = home.pivot_table(index="district", columns=["sex", "age"], values="residents").loc[names]
            found.setdefault(city, []).append((x.to_numpy().reshape(len(names), 2, 101), year, list(now.columns),
                                               now.loc[names].to_numpy(float),
                                               None if before is None else before.loc[names].to_numpy(float)))
    return found


def learn(chosen):
    def residuals(q):
        return np.concatenate([(miss(c, numbers(q)) / np.sqrt(c[3] + 10)).ravel() / np.sqrt(c[3].size) for c in chosen])

    fits = [least_squares(residuals, start, bounds=(LOWER, UPPER), diff_step=[1e-3, 3e-3, 3e-3]) for start in STARTS]
    q = min(fits, key=lambda fit: fit.cost).x
    if (np.minimum(q - LOWER, UPPER - q) < 1e-3).any():
        print("warning: a number lies on the edge of its range, so the range decides it and not the registers", numbers(q))
    return numbers(q)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("registers")
    parser.add_argument("census")
    parser.add_argument("--estimate", type=int, default=2025, help="year of the estimate, registers from then on are refused")
    options = parser.parse_args()
    towns = cases(pd.read_csv(options.registers), pd.read_csv(options.census), options.estimate)
    error = lambda chosen, moves: np.mean([np.abs(miss(c, moves)).mean() for c in chosen])
    rows = {}
    for city, own in towns.items():
        others = [c for name, t in towns.items() if name != city for c in t]
        rows[city] = {"nobody moves": error(own, NOBODY_MOVES), "learned elsewhere": error(own, learn(others))}
    print("mean error per district and age group, residents")
    print(pd.DataFrame(rows).T.round(2).to_string())
    print("MOVES = dict(rate=%(rate).3f, leave=%(leave).1f, settle=%(settle).1f)" % learn([c for t in towns.values() for c in t]))


if __name__ == "__main__":
    main()
