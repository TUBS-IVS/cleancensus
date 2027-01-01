"""Hold a finished grid against registers of the end of 2025, which no step of the estimate reads.

    python -m cleancensus.estimation.greater_braunschweig.compare OUT REGISTERS.csv [CONTROL]

Writes districts.csv and scores.csv into OUT, with CONTROL also k7.csv.
"""
import argparse
from pathlib import Path

import pandas as pd

from .. import households as h


def compare(out, registers, control=None):
    """Districts at the end of 2025 by the grid and the registers, and the cells against the control without trend.

    registers: ars, city, district, p22 and p25. Every town is set to its official total first. ``change`` compares
    the change since the census with the change in the register, so a lasting gap between both does not count.
    """
    cells = pd.read_parquet(out / "clean/cells_100m.parquet", columns=[h.CELL, h.ARS, h.POP, h.REF + h.POP])
    links = pd.read_parquet(out / "district_weights.parquet")
    joined = links.merge(cells, left_on=["cell_id", "ars"], right_on=[h.CELL, h.ARS], validate="m:1")
    found = joined[[h.POP, h.REF + h.POP]].mul(joined.weight, axis=0).groupby([joined.ars, joined.district]).sum()
    table = registers.set_index(["ars", "district"]).join(found.set_axis(["grid", "census"], axis=1), how="inner")
    towns = cells.groupby(h.ARS)[h.POP].sum()
    scaled = lambda v: v * v.index.get_level_values("ars").map(towns) / v.groupby(level="ars").transform("sum")
    table["level"] = scaled(table.grid) - scaled(table.p25)
    known = table.p22.notna()
    part = table[known]
    table.loc[known, "change"] = scaled(part.grid) - scaled(part.census) - scaled(part.p25) + scaled(part.p22)
    table.loc[known, "unchanged"] = scaled(part.p22) - scaled(part.p25)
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
            gap = (b - a).abs()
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
