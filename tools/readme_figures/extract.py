"""Tables behind the figures of the README, computed from the published census tables in ``data/raw``.

Everything here is a sum or an excerpt of the published grid tables, except the harmonized values of the example square.
They come from the functions of the pipeline itself, applied to the 10 km square that contains the example.
"""
from __future__ import annotations

import csv
import json
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.csv as pacsv
import pyarrow.parquet as pq

from cleancensus import z22
from cleancensus.building_types import dwelling_columns, fill_from_dwellings
from cleancensus.destatis_csv import DESTATIS_TABLES, DESTATIS_TOTALS_ONLY, build_col_name
from cleancensus.harmonization import (
    apply_adj_for_all_topics, build_topic_specs_for_level, normalize_parent_categories_for_specs)
from cleancensus.hierarchy import HIERARCHICAL_TOPICS, downscale_topics, fitting_specs
from cleancensus.stages import DOWNSCALE_KW
from cleancensus.topics import RAW_TOPICS, build_new_topic_specs

LEVELS = {"10km": 10_000, "1km": 1_000, "100m": 100}
TABLES = Path(__file__).parent / "tables"
HERO_TOPIC = "Wohnflaeche"
EXAMPLE_TOPIC, EXAMPLE_KIND = "Geb_Gebaeudetyp", "MFH_3bis6Wohnungen"
EXAMPLE_KREIS = "03101"  # Braunschweig


def _sources() -> dict[str, tuple]:
    """Column name of the merged tables -> where the published numbers are."""
    found: dict[str, tuple] = {}
    for name, entry in DESTATIS_TOTALS_ONLY.items():
        for member in entry["csv_names"].values():
            found[build_col_name(entry["insgesamt_col"], member)] = (name, member, entry["insgesamt_col"])
    for name, entry in DESTATIS_TABLES.items():
        for member in entry["csv_names"].values():
            found |= {build_col_name(col, member): (name, member, col) for col in entry["data_cols"]}
    for (feature, category), base in z22.FEATURE_MAP.items():
        for level in LEVELS:
            found[f"{base}_{level}-Gitter"] = (level, f"{feature}_{category}.parquet")
    return found


class Census:
    """Published numbers by column name of the merged tables; a dash counts as 0."""

    def __init__(self, raw: Path):
        self.raw, self.sources = Path(raw), _sources()

    def column(self, name: str) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """Lower left corner (m, EPSG:3035) and value of every listed cell."""
        source, level = self.sources[name], name.rsplit("_", 1)[1].removesuffix("-Gitter")
        if len(source) == 2:
            table = pq.read_table(self.raw / "z22" / source[0] / source[1])
            x, y, value = (table[c] for c in ("x", "y", "value"))
        else:
            archive, member, col = source
            names = [f"x_mp_{level}", f"y_mp_{level}", col]
            with zipfile.ZipFile(self.raw / "destatis" / archive) as z, z.open(member) as f:
                table = pacsv.read_csv(f, parse_options=pacsv.ParseOptions(delimiter=";"), convert_options=pacsv.ConvertOptions(
                    include_columns=names, column_types=dict(zip(names, (pa.int64(), pa.int64(), pa.float64()))),
                    null_values=["–", ""]))
            x, y, value = (table[c] for c in names)
        half = LEVELS[level] // 2
        value = pc.fill_null(pc.cast(value, pa.float64()), 0.0)
        return x.to_numpy() - half, y.to_numpy() - half, value.to_numpy()

    def total(self, name: str) -> float:
        return float(self.column(name)[2].sum())

    def region(self, level: str, columns: list[str], corner: tuple[int, int], size: int) -> pd.DataFrame:
        """All cells of a square region with the given columns, one row per cell."""
        rows: dict[tuple[int, int], dict[str, float]] = {}
        for name in columns:
            x, y, value = self.column(name)
            inside = (x >= corner[0]) & (x < corner[0] + size) & (y >= corner[1]) & (y < corner[1] + size)
            for cx, cy, v in zip(x[inside], y[inside], value[inside]):
                rows.setdefault((int(cx), int(cy)), {})[name] = float(v)
        frame = pd.DataFrame.from_dict(rows, orient="index", columns=columns).fillna(0.0).sort_index()
        frame.insert(0, "x", [k[0] for k in frame.index])
        frame.insert(1, "y", [k[1] for k in frame.index])
        for grid in ("10km", "1km", "100m"):
            if LEVELS[grid] >= LEVELS[level]:
                frame[f"GITTER_ID_{grid}"] = [f"{cy // LEVELS[grid]}/{cx // LEVELS[grid]}" for cx, cy in zip(frame.x, frame.y)]
        return frame.reset_index(drop=True)


def topic_columns() -> dict[str, list[str]]:
    """Categories of all 22 topics (10 km names). Of the two topics with subgroups only the two groups above them."""
    topics = {s.name: list(s.parent_cat_cols) for s in build_topic_specs_for_level("1km")}
    topics |= {name: list(cats) for tier in RAW_TOPICS.values() for name, _, cats, _ in tier}
    return {name: cats[:2] if name in HIERARCHICAL_TOPICS else cats for name, cats in topics.items()}


def at(level: str, column: str) -> str:
    return column.replace("_10km-Gitter", f"_{level}-Gitter")


def visible_counts(census: Census) -> dict[str, dict[str, float]]:
    """Sum of all published categories over Germany, per topic and grid."""
    return {topic: {"categories": len(cats), **{level: sum(census.total(at(level, c)) for c in cats) for level in LEVELS}}
            for topic, cats in topic_columns().items()}


def squares(census: Census, topic: str = HERO_TOPIC) -> list[tuple[int, int, int, int]]:
    """Per 10 km square: position in units of 10 km, count in the 10 km table, count that its 100 m cells publish."""
    count: dict[tuple[int, int], list[float]] = {}
    for column in topic_columns()[topic]:
        for k, level in enumerate(("10km", "100m")):
            x, y, value = census.column(at(level, column))
            codes, place = np.unique((y // 10_000 << 32) | (x // 10_000), return_inverse=True)
            for code, v in zip(codes, np.bincount(place, value)):
                count.setdefault((int(code & 0xFFFFFFFF), int(code >> 32)), [0.0, 0.0])[k] += v
    return [(x, y, round(a), round(b)) for (x, y), (a, b) in sorted(count.items())]


def grid_size(census: Census) -> dict[str, dict[str, int]]:
    """Cells and published values per grid: every cell that at least one z22data table lists."""
    out = {}
    for level in LEVELS:
        cells, values = np.array([], dtype=np.int64), 0
        for feature, category in z22.FEATURE_MAP:
            table = pq.read_table(census.raw / "z22" / level / f"{feature}_{category}.parquet", columns=["x", "y"])
            values += table.num_rows
            cells = np.union1d(cells, (table["y"].to_numpy() << 32) | table["x"].to_numpy())
        out[level] = {"cells": len(cells), "rows": values}
    return out


def harmonize_buildings(census: Census, corner: tuple[int, int]) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Buildings by type in one 10 km square, fitted as in the extend stages. Returns the 1 km and the 100 m table."""
    def specs(level):
        return build_new_topic_specs(level, names=[EXAMPLE_TOPIC], building_types_from_dwellings=True)

    tables = {}
    for level in LEVELS:
        spec = specs("1km")[0]
        columns = [*spec.child_cat_cols, spec.child_row_total_col, *dwelling_columns("1km")]
        tables[level] = census.region(level, [c.replace("_1km-Gitter", f"_{level}-Gitter") for c in columns], corner, 10_000)
    for parent, child in (("10km", "1km"), ("1km", "100m")):
        wanted, cells = specs(child), tables[child]
        filled = fill_from_dwellings(cells, child)
        cells[filled.columns] = filled
        if parent == "10km":
            normalize_parent_categories_for_specs(parent_df=tables[parent], specs=fitting_specs(wanted),
                                                  child_level=child, verbose=False)
        ids = {"parent_id_col": f"GITTER_ID_{parent}", "child_parent_id_col": f"GITTER_ID_{parent}"}
        parents = tables[parent][tables[parent][ids["parent_id_col"]].isin(cells[ids["parent_id_col"]])]
        wanted = apply_adj_for_all_topics(parent_df=parents, child_df=cells, specs=wanted, verbose=False, **ids)
        fitted = downscale_topics(parent_df=parents, child_df=cells, specs=wanted, **ids, **DOWNSCALE_KW)[EXAMPLE_TOPIC]
        cells[wanted[0].child_cat_cols] = fitted[wanted[0].child_cat_cols].to_numpy()
    return tables["1km"], tables["100m"]


def fullest_square(census: Census, kreis: str = EXAMPLE_KREIS) -> tuple[int, int, int]:
    """The square kilometer with the most residents whose center lies in the given Kreis: corner and residents."""
    import geopandas as gpd

    outline = gpd.read_file(census.raw / "vg250" / "DE_VG250.gpkg", layer="vg250_krs", where=f"ARS = '{kreis}' AND GF = 4")
    x, y, people = census.column("Einwohner_Bevoelkerungszahl_1km-Gitter")
    inside = gpd.GeoSeries(gpd.points_from_xy(x + 500, y + 500), crs=3035).within(outline.to_crs(3035).union_all()).to_numpy()
    best = np.flatnonzero(inside)[people[inside].argmax()]
    return int(x[best]), int(y[best]), int(people[best])


def example(census: Census, kind: str = EXAMPLE_KIND) -> dict:
    """One building type in one square kilometer: published and harmonized numbers of its 100 cells."""
    x0, y0, people = fullest_square(census)
    column = next(c for c in topic_columns()[EXAMPLE_TOPIC] if c.startswith(kind))
    km, cells = harmonize_buildings(census, (x0 // 10_000 * 10_000, y0 // 10_000 * 10_000))

    def matrix(frame, name):
        out = [[None] * 10 for _ in range(10)]  # first row = north, None = no such cell in the table
        for x, y, v in zip(frame.x, frame.y, frame[name]):
            out[9 - (y - y0) // 100][(x - x0) // 100] = round(float(v), 3)
        return out

    def square(frame):
        return frame[(frame.x // 1_000 == x0 // 1_000) & (frame.y // 1_000 == y0 // 1_000)]

    dwellings = column.replace("_Geb_", "_Wohnung_")
    raw_cells = census.region("100m", [at("100m", column), at("100m", dwellings)], (x0, y0), 1_000)
    raw_square = census.region("1km", [at("1km", column), at("1km", dwellings)], (x0, y0), 1_000)
    return {"corner_m": [x0, y0], "crs": "EPSG:3035", "residents": people, "column": column,
            "square_published": raw_square[at("1km", column)].item(),
            "square_harmonized": round(float(square(km)[at("1km", column)].item()), 3),
            "square_dwellings_published": raw_square[at("1km", dwellings)].item(),
            "cells_published": matrix(raw_cells, at("100m", column)),
            "cells_dwellings_published": matrix(raw_cells, at("100m", dwellings)),
            "cells_harmonized": matrix(square(cells), at("100m", column))}


def write(raw: Path, output: Path = TABLES) -> None:
    census = Census(raw)
    output.mkdir(parents=True, exist_ok=True)

    def dump(name, content):
        (output / name).write_text(json.dumps(content, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
        print(f"wrote {output / name}")

    dump("topics.json", visible_counts(census))
    dump("grid.json", grid_size(census))
    dump("example.json", example(census))
    with open(output / "squares.csv", "w", encoding="utf-8", newline="") as f:
        table = csv.writer(f, lineterminator="\n")
        table.writerow(["x_10km", "y_10km", "in_10km_table", "in_100m_cells"])
        table.writerows(squares(census))
    print(f"wrote {output / 'squares.csv'}")
