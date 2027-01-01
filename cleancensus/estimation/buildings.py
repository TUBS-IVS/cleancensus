"""Residents per building from the map, learned on the census of 2022 in all of Germany.

A small neural net judges every building on its own: footprint, floors, kind, address and the surroundings of its 100 m cell. The
census publishes cells, so only the sum of a cell was ever compared with it. The net therefore must not know what else stands in the
cell: otherwise it could give the residents of a block of flats to the garages beside it, and a new garage would bring new residents.
``docs/regional-estimates.md`` has the test on parts of Germany the net had not seen.

The yearly estimate needs the change between two maps, not the level:

1. ``Model.residents`` gives every building of a map its residents.
2. ``compare_maps`` decides which buildings are new, gone or only drawn anew.
3. ``housing_change`` ties new and lost housing to the official numbers of dwellings.

The result is used as a share within the municipality, whose residents are official.
"""
import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
import shapely as sh

MODEL = Path(__file__).with_name("models") / "buildings_2022.npz"
STRIDE = 100_000          # cell key = northing / 100 m * STRIDE + easting / 100 m, EPSG:3035
LEAST_AREA = 40.          # m2, smaller footprints are sheds and garages
DOUBT = 1.37              # one and the average error of the nets per cell. Differences within it prove nothing
LIVED_IN = .5             # residents from which an older building counts as a home
HALF = .5                 # a building is the same building while half of its footprint stands
CENSUS_DAY = 1_061_180_000  # OpenStreetMap ids grow with time: last known way of 15 May 2022 1,060,211,102, next 1,062,149,549
KINDS = ["unknown", "house", "row", "flats", "garage", "shed", "industrial", "commercial", "public", "other"]
# Building sites and cleared land belong to "residential". On census day nobody lived there, and a net that sees them keeps finished
# blocks empty whose land is still marked as a site.
LAND_USE = ["residential", "industrial", "commercial", "allotments", "farmyard", "garages", "military", "grounds"]
NO_HOME = [KINDS.index(k) for k in ("garage", "shed", "industrial")]
COLUMNS = ["x", "y", "footprint_m2", "perimeter_m", "levels", "height", "use", "addressed", "kind", "flats", "poi"]

# Sums over the 8 cells around a cell, and over the ring behind them (9 x 9 cells)
SURROUNDINGS = ["objects", "area", "homes", "home_area", "home_large", "home_proxy", "residential_area", "addressed", "level_area",
                "home_level_sum"]


def cell_key(x, y):
    """Key of the 100 m cell that holds a point."""
    return (np.asarray(y).astype(np.int64) // 100) * STRIDE + np.asarray(x).astype(np.int64) // 100


def possible_homes(b):
    """Buildings that may hold flats: residential, or of unknown use with an address. With their floor area."""
    area, levels, height, use = (b[c].to_numpy(dtype=np.float64) for c in ("footprint_m2", "levels", "height", "use"))
    home = (area >= LEAST_AREA) & ((use == 1) | ((use == -1) & b.addressed.to_numpy(dtype=bool)))
    floors = np.where(np.isfinite(levels), levels, np.where(np.isfinite(height), np.clip(height / 3, 1, 100), 2.))
    return home, floors


def building_inputs(b):
    """What the net sees of each building, unscaled."""
    area, perimeter, levels, height, use = (b[c].to_numpy(dtype=np.float32) for c in
                                            ("footprint_m2", "perimeter_m", "levels", "height", "use"))
    home, floors = possible_homes(b)
    kind, flats = b.kind.to_numpy(), b.flats.to_numpy(dtype=np.float32)
    columns = [np.log(area), 4 * np.pi * area / perimeter**2, np.isfinite(levels), np.nan_to_num(levels) / 3, np.isfinite(height),
               np.nan_to_num(height) / 10, np.log(area * floors), use == 1, use == 0, use == -1, b.addressed, home,
               np.minimum(area, 2000) / 500, *(kind == k for k in range(len(KINDS))), np.isfinite(flats),
               np.log1p(np.nan_to_num(flats)), b.poi.to_numpy() > 0]
    return np.column_stack([np.asarray(c, dtype=np.float32) for c in columns])


def cell_sums(b, at, count):
    """Sums over the buildings of each cell. ``at`` is the position of their cell."""
    area, levels, use = (b[c].to_numpy(dtype=np.float64) for c in ("footprint_m2", "levels", "use"))
    home, floors = possible_homes(b)
    living = area * home
    values = {"objects": np.ones(len(b)), "area": area, "homes": home, "home_area": living, "home_large": living >= 300, "home_proxy": living * floors,
              "residential_area": area * (use == 1), "addressed": b.addressed.to_numpy(dtype=bool), "level_area": living * np.isfinite(levels),
              "home_level_sum": living * np.nan_to_num(levels)}
    return {name: np.bincount(at, values[name], minlength=count) for name in SURROUNDINGS}


def around(cells, values, radius):
    """Sum over the square of cells within ``radius``, the cell included."""
    cy, cx = np.divmod(cells, STRIDE)
    y0, x0 = cy.min() - radius - 1, cx.min() - radius - 1
    grid = np.zeros((cy.max() - y0 + radius + 2, cx.max() - x0 + radius + 2))
    grid[cy - y0, cx - x0] = values
    grid = grid.cumsum(axis=0).cumsum(axis=1)
    top, bottom, left, right = cy - y0 + radius, cy - y0 - radius - 1, cx - x0 - radius - 1, cx - x0 + radius
    return grid[top, right] - grid[bottom, right] - grid[top, left] + grid[bottom, left]


def cell_inputs(cells, sums, land_use, address_points, place):
    """What the net sees around a building, unscaled: the neighbouring cells, land use and address points, and the density of the place."""
    table = {}
    for name in SURROUNDINGS:
        near, wide = around(cells, sums[name], 1), around(cells, sums[name], 4)
        table[f"near_{name}"] = np.maximum(near - sums[name], 0)
        table[f"outer_{name}"] = np.maximum(wide - near, 0)
    points = np.asarray(address_points, dtype=np.float32)
    return np.column_stack([*(np.log1p(v.astype(np.float32)) for v in table.values()), land_use, np.log1p(points),
                            points / np.maximum(sums["objects"], 1), place]).astype(np.float32)


class Model:
    """Nets trained with different starting values. Their residents are averaged."""

    def __init__(self, path=MODEL):
        with np.load(path) as stored:
            self.nets = [{k: stored[f"{i}_{k}"] for k in ("Wb", "Wc", "b1", "W2", "b2", "w3", "b3")} for i in range(int(stored["nets"]))]
            self.scales = {k: (stored[f"{k}_mean"], stored[f"{k}_std"]) for k in ("building", "cell")}
            self.blocks, self.density, self.average = stored["blocks"], stored["density"], float(stored["average"])
            self.about = json.loads(str(stored["about"]))

    def scaled(self, kind, values):
        mean, std = self.scales[kind]
        return np.clip((values - mean) / std, -8, 8).astype(np.float32)

    def place(self, cells):
        """Residents per m2 of homes in the 10 km block of the census of 2022, against Germany."""
        cy, cx = np.divmod(cells, STRIDE)
        block = cy // 100 * 10_000 + cx // 100
        at = np.searchsorted(self.blocks, block).clip(max=len(self.blocks) - 1)
        if not np.array_equal(self.blocks[at], block):
            raise ValueError("No census density for some of these places")
        return np.log(self.density[at] / self.average)

    def residents(self, buildings, land_use, address_points, *, chunk=200_000):
        """Residents of each building. ``land_use`` and ``address_points`` are indexed by cell key."""
        missing = set(COLUMNS) - set(buildings)
        if missing:
            raise ValueError(f"Missing building columns: {sorted(missing)}")
        key = cell_key(buildings.x, buildings.y)
        cells, at = np.unique(key, return_inverse=True)
        sums = cell_sums(buildings, at, len(cells))
        cell = self.scaled("cell", cell_inputs(cells, sums, land_use.reindex(cells, fill_value=0.)[LAND_USE].to_numpy(dtype=np.float32),
                                               address_points.reindex(cells, fill_value=0.).to_numpy(), self.place(cells)))
        used = np.flatnonzero((buildings.footprint_m2.to_numpy() >= LEAST_AREA) & ~buildings.kind.isin(NO_HOME).to_numpy())
        house = self.scaled("building", building_inputs(buildings.iloc[used]))
        out = np.zeros(len(buildings))
        for net in self.nets:
            common = cell @ net["Wc"] + net["b1"]
            for s in range(0, len(used), chunk):
                rows = slice(s, s + chunk)
                first = np.maximum(house[rows] @ net["Wb"] + common[at[used[rows]]], 0)
                second = np.maximum(first @ net["W2"] + net["b2"], 0)
                out[used[rows]] += np.exp(np.clip(second @ net["w3"] + net["b3"], -12, 8))
        return out / len(self.nets)


def compare_maps(old, new):
    """Same building or a new one? Residents of the later map, booked where they live.

    ``old`` and ``new`` need geometry ``geom``, ``residents`` and ``use``. An older building stands while half of its footprint is still built on.
    It keeps all its residents in its old cell, however the map draws it today. A later building is new if standing older ones
    cover less than half of it, and adds the residents of the uncovered part. Returns x, y and residents of both kinds.
    """
    first, later = old.geom.to_numpy(), new.geom.to_numpy()
    left, right = sh.STRtree(first).query(later, predicate="intersects")
    # Most outlines are identical in both maps. Buildings of one map do not overlap, so an identical pair needs no other.
    same = sh.equals_exact(later[left], first[right], tolerance=0.)
    done_new, done_old = np.zeros(len(new), dtype=bool), np.zeros(len(old), dtype=bool)
    done_new[left[same]], done_old[right[same]] = True, True
    open_ = ~same & ~done_new[left] & ~done_old[right]
    overlap = np.where(same, sh.area(first)[right], 0.)
    overlap[open_] = sh.area(sh.intersection(later[left[open_]], first[right[open_]]))
    stands = np.bincount(right, overlap, minlength=len(old)) >= HALF * sh.area(first)
    # A known home on the ground of a hall or a shed is new housing. Any other outline there may be the old building, drawn again.
    # The same outline is never new, and neither is a home that was one before, however few residents the nets expect in it.
    home_before = (old.residents.to_numpy(dtype=float) >= LIVED_IN) | (old.use.to_numpy() == 1)
    hides = stands[right] & (same | home_before[right] | (new.use.to_numpy()[left] != 1))
    share = np.bincount(left, overlap * hides, minlength=len(new)) / sh.area(later)
    added = np.where(share < HALF, new.residents.to_numpy(dtype=float) * (1 - share.clip(0, 1)), 0.)
    return pd.concat([old[["x", "y"]].assign(residents=old.residents.to_numpy(dtype=float) * stands, new=False),
                      new[["x", "y"]].assign(residents=added, new=True)], ignore_index=True)


def built_after_census(buildings, empty):
    """Buildings drawn after census day in cells where the census found nobody (``empty``: their cell keys).

    The first map dates from January 2023. What was built in between stands in both maps, and would otherwise stay without residents.
    """
    return (buildings.oid.to_numpy() > CENSUS_DAY) & np.isin(cell_key(buildings.x, buildings.y), empty)


def housing_change(cells, official, *, per_new_dwelling=2.12, least=.5, most=1.5, rounds=10):
    """Tie the growth and loss of building residents to the official dwellings of each municipality.

    ``cells``: ars, counted (residents of the census), before, after (residents by the maps). ``official``, by ars: residents of the
    year, built and lost dwellings since the census, residents per dwelling. Returns before and after with

    - no new housing for residents the census had already counted. Where it counted more than DOUBT times what the first map explains, houses
      were missing on that map. What was drawn there since is new housing only as far as it exceeds DOUBT times the census,
    - new housing for ``per_new_dwelling`` residents per completed dwelling, at most ``most`` times what the map says. New homes are fuller
      than the nets expect, in nine of ten places up to 1.5 times. What is still missing then is not on the map and stays without a place,
    - lost housing at most as large as the official losses,
    - no residents in cells the census found empty, unless their own buildings add at least ``least`` residents. If the completions are too few
      for all of them, the smallest cell gives way first and its share goes to the others.
    """
    columns = ["residents", "built", "lost", "per_dwelling"]
    towns = pd.Index(cells.ars.unique())
    known = np.isfinite(official.reindex(towns)[columns].astype(float)).all(axis=1)
    if not known.all():
        raise ValueError(f"No official dwellings for {sorted(towns[~known])[:3]}")
    town = cells.ars.to_numpy()
    residents, built, lost, per_dwelling = (official[c].loc[town].to_numpy(dtype=float) for c in columns)
    counted, before = (cells[c].to_numpy(dtype=float) for c in ("counted", "before"))
    empty = counted == 0
    change = cells.after.to_numpy(dtype=float) - before
    gain, loss = np.maximum(change, 0), np.maximum(-change, 0)
    total = lambda v: pd.Series(v).groupby(town).transform("sum").to_numpy()
    here = np.divide(counted, np.divide(total(counted), total(before), out=np.ones(len(cells)), where=total(before) > 0))
    missing = (counted > 0) & (here > DOUBT * before)
    gain = np.where(missing, np.minimum(gain, np.maximum(0, before + gain - DOUBT * here)), gain)
    gain[empty & (gain < least)] = 0.
    highest_gain, highest_loss, left = gain * most, loss, rounds
    while left:
        start = np.where(~empty | (gain > 0), before, 0.)  # cells that stay empty take no part
        gone = np.where(start > 0, loss, 0.)
        scale = residents / total(start + gain - gone)
        have = total(gain * scale)
        gain = np.minimum(highest_gain, gain * np.divide(built * per_new_dwelling, have, out=np.ones(len(cells)), where=have > 0))
        have = total(gone * scale)
        loss = np.minimum(highest_loss, gone * np.divide(lost * per_dwelling, have, out=np.ones(len(cells)), where=have > 0))
        small = pd.Series(gain)[empty & (gain > 0) & (gain < least)]
        if len(small):  # one cell of each municipality per round
            gain[small.groupby(town[small.index]).idxmin()] = 0.
            left = rounds
        else:
            left -= 1
    start = np.where(~empty | (gain > 0), before, 0.)
    return pd.DataFrame({"before": start, "after": start + gain - np.where(start > 0, loss, 0.)}, index=cells.index)


def main():
    parser = argparse.ArgumentParser(description="Residents per building of one map")
    parser.add_argument("buildings", type=Path, help="Parquet with " + ", ".join(COLUMNS))
    parser.add_argument("cells", type=Path, help="Parquet by cell key with address_points and the share of each land use")
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    buildings, cells = pd.read_parquet(args.buildings), pd.read_parquet(args.cells).set_index("key", verify_integrity=True)
    model = Model()
    buildings["residents"] = model.residents(buildings, cells[LAND_USE], cells.address_points)
    buildings.to_parquet(args.output, index=False)
    print(json.dumps(dict(buildings=len(buildings), residents=float(buildings.residents.sum()), model=model.about), indent=2))


if __name__ == "__main__":
    main()
