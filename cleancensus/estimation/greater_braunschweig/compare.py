"""Hold a finished grid against registers of the end of 2025, which no step of the estimate reads.

    python -m cleancensus.estimation.greater_braunschweig.compare OUT REGISTERS.csv [CONTROL]

Writes districts.csv and scores.csv into OUT, with CONTROL also k7.csv.
"""
import argparse
from pathlib import Path

import numpy as np
import pandas as pd

from .. import households as h
from .checks import exactly

KEY = ["ars", "district"]


def _complete(registers, goals):
    """The registers by district: one row for each district of the estimate, and p22 exactly where its goal follows the change."""
    table, goals = registers.set_index(KEY), goals.set_index(KEY)
    exactly(table.index, goals.index, "the registers")
    if not np.isfinite(table.p25).all() or not np.isfinite(table.p22).eq(goals.goal_type.eq("change").reindex(table.index)).all():
        raise ValueError("Missing or unexpected residents in the registers")
    return table[["city", "p22", "p25"]]


def compare(out, registers, control=None):
    """Districts at the end of 2025 by the grid and the registers, and the cells against the control without trend.

    registers: ars, city, district, p22 and p25, complete for the districts of OUT/goals.csv. Every town is set to its
    official total first. ``change`` compares the change since the census with the change in the register, so a lasting
    gap between both does not count. Two simple guesses for the same districts stand beside it: ``unchanged`` keeps the
    shares of the register of 2022, and ``carried_on`` those of 2024, which the estimate knows.
    """
    goals = pd.read_csv(out / "goals.csv", dtype={"ars": str})
    registers = _complete(registers, goals)
    cells = pd.read_parquet(out / "clean/cells_100m.parquet", columns=[h.CELL, h.ARS, h.POP, h.REF + h.POP])
    links = pd.read_parquet(out / "district_weights.parquet")
    joined = links.merge(cells, left_on=["cell_id", "ars"], right_on=[h.CELL, h.ARS], validate="m:1")
    if len(joined) != len(links):
        raise ValueError("A cell of a district is not in the grid")
    found = joined[[h.POP, h.REF + h.POP]].mul(joined.weight, axis=0).groupby([joined.ars, joined.district]).sum()
    exactly(found.index, registers.index, "district_weights.parquet")
    table = registers.join(found.set_axis(["grid", "census"], axis=1)).join(goals.set_index(KEY).p24)
    towns = cells.groupby(h.ARS)[h.POP].sum()

    def scaled(residents):
        """Residents by district, every town set to its official total."""
        now = residents.groupby(level="ars").transform("sum")
        if not (np.isfinite(now) & now.gt(0)).all():
            raise ValueError("A town without residents in the grid or the registers")
        return residents * residents.index.get_level_values("ars").map(towns) / now

    table["level"] = scaled(table.grid) - scaled(table.p25)
    known = table.p22.notna()
    part = table[known]
    table.loc[known, "change"] = scaled(part.grid) - scaled(part.census) - scaled(part.p25) + scaled(part.p22)
    table.loc[known, "unchanged"] = scaled(part.p22) - scaled(part.p25)
    table.loc[known, "carried_on"] = scaled(part.p24) - scaled(part.p25)
    table.to_csv(out / "districts.csv")
    rows = []
    for town, group in [("all", table), *table.groupby("city")]:
        rows += [dict(scope=town, metric=name, n=int(group[name].notna().sum()), mae=group[name].abs().mean())
                 for name in ("level", "change", "unchanged")]
    scores = pd.DataFrame(rows)
    scores.to_csv(out / "scores.csv", index=False)
    if control is not None:
        fields = [h.POP, "dwellings", "private_estimate", *h.AGES]
        read = lambda folder, stage: pd.read_parquet(folder / stage / "cells_100m.parquet", columns=[h.CELL, *fields]).set_index(h.CELL).sort_index()
        rows = []
        for stage in ("annual", "clean"):
            a, b = read(control, stage), read(out, stage)
            if not a.index.is_unique or not a.index.equals(b.index):
                raise ValueError(f"The control does not hold the same cells: {stage}")
            gap = (b - a).abs()
            if not np.isfinite(gap.to_numpy()).all():
                raise ValueError(f"Missing values in the grid or its control: {stage}")
            rows.append(dict(stage=stage, people=gap[h.POP].sum() / 2, max_people=gap[h.POP].max(),
                             max_age_sex=gap[h.AGES].max().max(), max_dwellings=gap.dwellings.max(),
                             max_private=gap.private_estimate.max(), cells_over_one=int(gap[h.POP].gt(1).sum())))
        pd.DataFrame(rows).to_csv(out / "k7.csv", index=False)
    return scores


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("out", type=Path)
    parser.add_argument("registers", type=Path, help="ars, city, district, p22 and p25")
    parser.add_argument("control", type=Path, nargs="?", help="folder of the control without trend")
    options = parser.parse_args()
    registers = pd.read_csv(options.registers, dtype={"ars": str}, float_precision="round_trip")
    print(compare(options.out, registers, options.control).round(2).to_string(index=False))


if __name__ == "__main__":
    main()
