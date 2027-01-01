"""Building weights of every cell at both dates, and how far a town refills its empty homes.

    python -m cleancensus.estimation.greater_braunschweig.weights CELLS.parquet TOWNS.csv OLD.parquet NEW.parquet OUT

Makes the inputs buildings/weights.parquet and towns/markets.csv of the estimate, as files of the same name in OUT.

CELLS  x, y (centre), ars, cell_id, original (a census cell), v9 (its residents), and from the census active_rate,
       vacancy_rate (percent), empty and occupied (dwellings)
TOWNS  ars, residents_census, residents_2022, residents_2025, dwellings_census, dwellings_2025 and new dwellings by year,
       new_2022 to new_2025, all official
OLD    buildings of the map of 1 January 2023 with residents by ``cleancensus.estimation.buildings``
NEW    the same for 1 January 2026
"""
import argparse
from pathlib import Path

import numpy as np
import pandas as pd
import shapely as sh

from .. import buildings as b

LOST_PER_YEAR = 16_500 / 43_100_000  # dwellings that left the stock in Germany in 2022, Destatis press release N050 of 12 September 2023
AFTER_CENSUS = 7.5 / 12              # part of the year 2022 after census day
YEARS = 3.63                         # census day to the end of 2025


def official(towns):
    """Dwellings built and lost since census day by municipality. The stock shows the losses, at least the national rate."""
    late, later = towns.new_2022 * AFTER_CENSUS, towns[["new_2023", "new_2024", "new_2025"]].sum(axis=1)
    gone = towns.dwellings_census + late + later - towns.dwellings_2025
    return pd.DataFrame({
        "residents": towns.residents_2025, "built": late + later,
        "lost": np.maximum(gone, towns.dwellings_census * LOST_PER_YEAR * YEARS),
        "per_dwelling": towns.residents_census / towns.dwellings_census})


def market(cells, towns):
    """Empty homes that are ready to move in, by km square against the mean of the town.

    Returns the potential of every cell, the share by which its square has more such homes than the town, and one row
    per town with the strength of its market: growth against new and empty homes.
    """
    square = (cells.x // 1000 * 10000 + cells.y // 1000).rename("square")
    ready = np.minimum(cells["empty"], np.minimum(cells.active_rate, cells.vacancy_rate) * (cells["empty"] + cells.occupied) / 100.0)
    squares = pd.DataFrame({"active": ready, "occupied": cells.occupied}).groupby([cells.ars, square]).sum()
    m = towns[["residents_2022", "residents_2025"]].join(squares.groupby(level=0).sum())
    m["built"] = towns[["new_2023", "new_2024", "new_2025"]].sum(axis=1)
    m["active_share"] = m.active / (m.active + m.occupied)
    m["growth"] = m.residents_2025 / m.residents_2022 - 1
    pressure = m.growth - m.built / m.occupied - m.active_share
    m["market"] = 1 / (1 + np.exp(-(pressure + 0.02) / 0.02))
    of_town = squares.index.get_level_values("ars").map(m.active_share)
    more = (squares.active - of_town * (squares.occupied + squares.active)).where(squares.occupied > 0, 0.0)
    by_town = lambda v: v.groupby(level=0).transform("sum")
    more -= by_town(more) * squares.occupied / by_town(squares.occupied)
    potential = more.div(squares.occupied.where(squares.occupied > 0)).fillna(0.0)
    potential = potential.reindex(pd.MultiIndex.from_arrays([cells.ars, square])).to_numpy()
    return np.where(~cells.original | cells.v9.eq(0), 0.0, potential), m.rename_axis("ars")


def weights(cells, towns, old, new):
    """Residents by the building model at both dates, with new and lost homes as large as the official numbers."""
    potential, m = market(cells, towns)
    d = cells[["x", "y", "ars", "cell_id", "original", "v9"]].copy()
    d["potential"], d["market"] = potential, d.ars.map(m.market)
    d["counted"] = d.v9.where(d.original, 0.0).fillna(0.0)
    empty = d.counted.eq(0)
    place = pd.MultiIndex.from_frame(d[["x", "y"]])
    at = lambda f: f.groupby(["x", "y"]).residents.sum().reindex(place, fill_value=0.0).to_numpy()
    late = b.built_after_census(old, b.cell_key(d.x[empty], d.y[empty]))
    d["before"], d["after"] = at(old[~late]), at(b.compare_maps(old, new))
    change = b.housing_change(d, official(towns))
    d["w22"], d["w25"] = change.before, change.after
    return d, m


def read_map(path):
    buildings = pd.read_parquet(path, columns=["oid", "x", "y", "geom", "use", "residents"])
    return buildings.assign(geom=sh.from_wkb(buildings.geom.to_numpy()))


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    for name in ("cells", "towns", "old", "new", "out"):
        parser.add_argument(name, type=Path)
    options = parser.parse_args()
    towns = pd.read_csv(options.towns, dtype={"ars": str}, float_precision="round_trip").set_index("ars")
    d, m = weights(pd.read_parquet(options.cells), towns, read_map(options.old), read_map(options.new))
    options.out.mkdir(parents=True, exist_ok=True)
    d.to_parquet(options.out / "weights.parquet", index=False, compression="zstd")
    m.to_csv(options.out / "markets.csv")
    grown = d.w25 > d.w22
    print(f"{len(d)} cells, {int(grown.sum())} with new homes, {int((grown & d.counted.eq(0)).sum())} of them empty in the census")


if __name__ == "__main__":
    main()
