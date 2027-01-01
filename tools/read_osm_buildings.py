"""Read the buildings and the land use of one OpenStreetMap extract for the building model.

    uv run --with osmium python tools/read_osm_buildings.py EXTRACT.osm.pbf OUTPUT_PREFIX [--box X0 Y0 X1 Y1]

Writes OUTPUT_PREFIX-buildings.parquet (one row per footprint, with the columns of ``cleancensus.estimation.buildings.COLUMNS``, the
outline ``geom`` as WKB and the OpenStreetMap id, relations negative) and OUTPUT_PREFIX-cells.parquet (100 m cells with a building: share
of each land use and number of address points). Coordinates are EPSG:3035. One federal state needs about 10 GB of memory; for all of
Germany read the extracts of the states and keep each id once. ``--box`` keeps the buildings of a rectangle.

Extracts of a past day: https://download.geofabrik.de, files such as niedersachsen-230101.osm.pbf.
"""
import argparse
from array import array
from pathlib import Path
import re

import numpy as np
import pandas as pd
from pyproj import Transformer
import shapely as sh

from cleancensus.estimation.buildings import KINDS, LAND_USE, cell_key

UNKNOWN = {"", "yes", "building", "other", "unknown", "mixed", "mixed_use"}
NO_BUILDING = {"no", "destroyed", "demolished", "razed", "proposed", "collapsed", "ruins", "ruin", "removed", "abandoned", "roof", "construction"}
RESIDENTIAL = {"apartments", "bungalow", "detached", "dormitory", "farm", "house", "houseboat", "residential", "semidetached_house", "terrace",
               "terraced_house", "semi-detached", "semi_detached", "living"}
WORDS = {
    "house": "house detached bungalow cabin chalet villa static_caravan houseboat farm",
    "row": "semidetached_house terrace terraced_house semi-detached semi_detached semi",
    "flats": "apartments residential dormitory living apartment",
    "garage": "garage garages carport parking",
    "shed": "shed hut outbuilding greenhouse barn stable sty cowshed farm_auxiliary allotment_house service bunker silo storage_tank tank "
            "container toilets transformer_tower kiosk boathouse conservatory gazebo",
    "industrial": "industrial warehouse manufacture hangar factory works hall storage",
    "commercial": "commercial retail office supermarket hotel shop store",
    "public": "school kindergarten university college hospital church chapel cathedral mosque synagogue public civic government fire_station "
              "train_station station sports_hall sports_centre museum castle townhall clinic nursing_home monastery transportation pavilion "
              "grandstand stadium riding_hall",
}
KIND = dict.fromkeys(UNKNOWN, 0) | {word: KINDS.index(name) for name, words in WORDS.items() for word in words.split()}
# Building sites and cleared land count as residential, see buildings.LAND_USE.
AREAS = {"residential": "residential", "construction": "residential", "brownfield": "residential", "industrial": "industrial",
         "commercial": "commercial", "retail": "commercial", "allotments": "allotments", "farmyard": "farmyard", "garages": "garages",
         "military": "military"}
GROUNDS = {"school", "university", "college", "hospital", "kindergarten", "prison"}
POINTS_OF_INTEREST = ("shop", "amenity", "office", "tourism", "craft", "industrial", "healthcare", "leisure", "man_made")
TO_GRID = Transformer.from_crs(4326, 3035, always_xy=True)
STEPS = np.arange(10, 100, 20)  # 25 points per cell measure the shares of the land use


def number(text, largest):
    found = re.fullmatch(r"([0-9]+(?:[.,][0-9]+)?)\s*m?", (text or "").strip())
    value = float(found[1].replace(",", ".")) if found else np.nan
    return value if 0 < value <= largest else np.nan


def use_of(tags):
    """The stated use, else the kind of building. 1 residential, 0 another use, -1 unknown."""
    use = tags.get("building:use", "").lower().strip()
    if use in UNKNOWN:
        use = tags.get("building", "").lower().strip()
    if use in UNKNOWN or ";" in use or "mixed" in use:
        return use, -1
    return use, int(use in RESIDENTIAL)


def read(path):
    import osmium
    columns = {k: array(t) for k, t in dict(oid="q", use="b", addressed="b", levels="f", height="f", kind="b", flats="f", poi="b").items()}
    outlines, areas, area_use, lon, lat = [], [], [], array("d"), array("d")
    factory, keys = osmium.geom.WKBFactory(), ("building", "landuse", "amenity")
    stream = (osmium.FileProcessor(str(path)).with_locations("sparse_mem_array").with_areas(osmium.filter.KeyFilter(*keys))
              .with_filter(osmium.filter.EntityFilter(osmium.osm.AREA | osmium.osm.NODE)).with_filter(osmium.filter.KeyFilter(*keys, "addr:housenumber")))
    for item in stream:
        tags = item.tags
        if item.is_node():
            if "addr:housenumber" in tags:
                lon.append(item.location.lon)
                lat.append(item.location.lat)
            continue
        tag = tags.get("building", "").lower().strip()
        land = AREAS.get(tags.get("landuse", ""), "grounds" if tags.get("amenity", "") in GROUNDS else None)
        house = "building" in tags
        if (house and (tag in NO_BUILDING or tags.get("area") == "no")) or not (house or land):
            continue
        try:
            outline = bytes.fromhex(factory.create_multipolygon(item))
        except (RuntimeError, ValueError):
            continue  # an outline that does not close
        if not house:
            areas.append(outline)
            area_use.append(LAND_USE.index(land))
            continue
        use, residential = use_of(tags)
        outlines.append(outline)
        row = dict(oid=item.orig_id() if item.from_way() else -item.orig_id(), use=residential, addressed="addr:housenumber" in tags,
                   levels=number(tags.get("building:levels"), 100), height=number(tags.get("height"), 400), kind=KIND.get(use, len(KINDS) - 1),
                   flats=number(tags.get("building:flats"), 1000), poi=any(k in tags for k in POINTS_OF_INTEREST))
        for name, value in row.items():
            columns[name].append(value)
    frame = pd.DataFrame({k: np.frombuffer(v, v.typecode) for k, v in columns.items()}).astype({"addressed": bool})
    x, y = TO_GRID.transform(np.frombuffer(lon, "d"), np.frombuffer(lat, "d"))
    return frame, grid(outlines), grid(areas), np.array(area_use, dtype=int), cell_key(x, y)


def grid(outlines):
    shapes = sh.transform(sh.from_wkb(np.array(outlines, dtype=object)), TO_GRID.transform, interleaved=False)
    broken = ~sh.is_valid(shapes)
    shapes[broken] = sh.make_valid(shapes[broken])
    return shapes


def without_overlaps(frame, shapes):
    """Ground that two outlines share goes to the one with a known use, then to relations, then to the older id."""
    order = np.lexsort((frame.oid, -((frame.use >= 0) * 3 + (frame.oid < 0))))
    frame, shapes = frame.iloc[order].reset_index(drop=True), shapes[order]
    first, second = sh.STRtree(shapes).query(shapes)
    once = first < second
    first, second = first[once], second[once]
    both = sh.relate_pattern(shapes[first], shapes[second], "T********")
    for i, j in sorted(zip(first[both], second[both]), key=lambda pair: pair[1]):
        if not (shapes[i].is_empty or shapes[j].is_empty):
            shapes[j] = sh.difference(shapes[j], shapes[i])
    left = sh.area(shapes) > 1e-6
    return frame[left].reset_index(drop=True), shapes[left]


def land_shares(cells, areas, area_use):
    """Share of 25 points of each cell in every land use. The smallest area that holds a point decides."""
    order = np.argsort(sh.area(areas), kind="stable")
    tree, area_use = sh.STRtree(areas[order]), area_use[order]
    shares = np.zeros((len(cells), len(LAND_USE)), np.float32)
    east, north = np.meshgrid(STEPS, STEPS)
    for part in np.array_split(np.arange(len(cells)), max(1, len(cells) // 50_000)):
        y, x = np.divmod(cells[part], 100_000)
        at = sh.points((x[:, None] * 100 + east.ravel()).ravel(), (y[:, None] * 100 + north.ravel()).ravel())
        point, area = tree.query(at, predicate="within")
        smallest = np.full(len(at), len(area_use))
        np.minimum.at(smallest, point, area)
        hit = np.flatnonzero(smallest < len(area_use))
        np.add.at(shares, (part[hit // 25], area_use[smallest[hit]]), 1 / 25)
    return shares


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("extract", type=Path)
    parser.add_argument("output")
    parser.add_argument("--box", type=float, nargs=4, metavar=("X0", "Y0", "X1", "Y1"))
    args = parser.parse_args()
    frame, shapes, areas, area_use, addresses = read(args.extract)
    if args.box:
        inside = sh.contains(sh.box(*args.box), sh.point_on_surface(shapes))
        frame, shapes = frame[inside].reset_index(drop=True), shapes[inside]
    frame, shapes = without_overlaps(frame, shapes)
    point = sh.point_on_surface(shapes)
    frame["px"], frame["py"] = sh.get_x(point), sh.get_y(point)
    frame["x"], frame["y"] = (frame[c].astype("int64") // 100 * 100 + 50 for c in ("px", "py"))
    frame["footprint_m2"], frame["perimeter_m"], frame["geom"] = sh.area(shapes), sh.length(shapes), sh.to_wkb(shapes)
    cells = np.unique(cell_key(frame.x, frame.y))
    points = pd.Series(1, index=addresses).groupby(level=0).sum().reindex(cells, fill_value=0)
    table = pd.DataFrame(land_shares(cells, areas, area_use), columns=LAND_USE).assign(key=cells, address_points=points.to_numpy())
    frame.to_parquet(f"{args.output}-buildings.parquet", index=False, compression="zstd")
    table.to_parquet(f"{args.output}-cells.parquet", index=False, compression="zstd")
    print(f"{len(frame):,} buildings in {len(cells):,} cells, {int((frame.use == 1).sum()):,} known as residential, {len(areas):,} areas of land use")


if __name__ == "__main__":
    main()
