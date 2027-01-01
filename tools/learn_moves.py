"""Learn how fast people of each age are replaced by others of their age (cleancensus/estimation/ages.py, MOVES).

    python tools/learn_moves.py registers.csv census.csv

registers.csv  residents with their main home by district and age: city, district, date (YYYY-12-31), age, residents.
               ``age`` is the first age of a group. Only years before the estimated one.
census.csv     residents of the same districts in the census: city, district, sex (0 or 1), age (0 to 100), residents.

The totals of every district and every age group are set to the register, so only the mixture of ages inside the
districts counts. Where a table for the end of 2022 exists, the change since then is compared. The tool prints the
error in every town for numbers learned in the other towns, and the numbers learned from all of them.
"""
import argparse

import numpy as np
import pandas as pd
from scipy.optimize import least_squares

from cleancensus.estimation.ages import _margins, grown, moving_rate, renewed

START = np.array([np.log(0.05), np.log(0.5), 25.0, np.log(8.0)])
LOWER, UPPER = [-9, -9, 15, np.log(3)], [1.6, 1.6, 45, np.log(25)]


def rate(q):
    return moving_rate(np.exp(q[0]), np.exp(q[1]), q[2], np.exp(q[3]))


def estimate(census, years, goal, starts, moves):
    groups = np.zeros(len(census), int)
    x = renewed(census, grown(census, years), groups, years=years, rate=moves).sum(1)
    return _margins(np.add.reduceat(x, starts, axis=1), goal)


def miss(case, moves):
    """Estimate minus register by district and age group, for the change since the end of 2022 where possible."""
    census, years, starts, now, before = case
    gap = estimate(census, years, now, starts, moves) - now
    return gap if before is None else gap - (estimate(census, 0, before, starts, moves) - before)


def cases(registers, census):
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
        parts = [(miss(c, rate(q)) / np.sqrt(c[3] + 10)).ravel() / np.sqrt(c[3].size) for c in chosen]
        return np.concatenate([*parts, 0.01 * (q - START) / np.maximum(1, np.abs(START))])
    return least_squares(residuals, START, bounds=(LOWER, UPPER)).x


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("registers")
    parser.add_argument("census")
    options = parser.parse_args()
    towns = cases(pd.read_csv(options.registers), pd.read_csv(options.census))
    error = lambda chosen, moves: np.mean([np.abs(miss(c, moves)).mean() for c in chosen])
    rows = {}
    for city, own in towns.items():
        others = [c for name, t in towns.items() if name != city for c in t]
        rows[city] = {"nobody moves": error(own, np.zeros(101)), "learned elsewhere": error(own, rate(learn(others)))}
    print("mean error per district and age group, residents")
    print(pd.DataFrame(rows).T.round(2).to_string())
    q = learn([c for t in towns.values() for c in t])
    print("MOVES = dict(base=%.3f, peak=%.2f, age=%.1f, width=%.1f)" % (np.exp(q[0]), np.exp(q[1]), q[2], np.exp(q[3])))


if __name__ == "__main__":
    main()
