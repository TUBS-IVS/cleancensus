"""Tables behind the figures of the README, computed from the published census tables in ``data/raw``.

Everything here is a sum or an excerpt of the published grid tables, except the harmonized values. They come from the
functions of the pipeline itself, applied to the 10 km squares that contain the examples, in the order of the stages:
buildings from the dwellings, inhabited cells without published households, adjusted totals, fit.
"""
from __future__ import annotations

import csv
import functools
import json
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.csv as pacsv
import pyarrow.parquet as pq

from cleancensus import hidden_cells, z22
from cleancensus.building_types import dwelling_columns, fill_from_dwellings
from cleancensus.destatis_csv import DESTATIS_TABLES, DESTATIS_TOTALS_ONLY, build_col_name
from cleancensus.harmonization import (
    apply_adj_for_all_topics, build_topic_specs_for_level, normalize_parent_categories_for_specs)
from cleancensus.hierarchy import HIERARCHICAL_TOPICS, downscale_topics, fitting_specs
from cleancensus.stages import DOWNSCALE_KW
from cleancensus.topics import RAW_TOPICS, build_new_topic_specs

LEVELS = {"10km": 10_000, "1km": 1_000, "100m": 100}
TABLES = Path(__file__).parent / "tables"
# Tables of the title figure, in the order in which it shows them. The transport model of Greater Braunschweig reads each of
# them from the cells: ages, household sizes and building types as targets of its population, floor areas for its homes.
HERO_TABLES = {"residents": "age_long", "households": "Haushaltsgroesse", "buildings": "Geb_Gebaeudetyp", "dwellings": "Wohnflaeche"}
EXAMPLE_TOPIC, EXAMPLE_KIND = "Geb_Gebaeudetyp", "MFH_3bis6Wohnungen"
EXAMPLE_KREIS = "03101"  # Braunschweig
DIAGONAL_TOPIC, DIAGONAL_KIND = "Wohnflaeche", "120bis129"
REGION, REGION_SIZE = (4_330_000, 3_220_000), 50_000  # 25 squares of 10 km with Braunschweig in the middle
# A square for the figure of the fit has to fulfil two things: exactly three inhabited cells, and a published number of
# households in every one of them. Cells without it are filled by the pipeline, and the figure would show a fourth row.
IPF_TOPIC, IPF_SQUARE = "HH_Seniorenstatus", (4_360_000, 3_250_000)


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

    @functools.cache
    def listed(self, level: str) -> tuple[np.ndarray, np.ndarray, int]:
        """Lower left corners of all cells that at least one z22data table lists, and the number of published values."""
        codes, values = np.array([], dtype=np.int64), 0
        for feature, category in z22.FEATURE_MAP:
            table = pq.read_table(self.raw / "z22" / level / f"{feature}_{category}.parquet", columns=["x", "y"])
            values += table.num_rows
            codes = np.union1d(codes, (table["y"].to_numpy() << 32) | table["x"].to_numpy())
        half = LEVELS[level] // 2
        return (codes & 0xFFFFFFFF) - half, (codes >> 32) - half, values

    def region(self, level: str, columns: list[str], corner: tuple[int, int], size: int, every_cell: bool = False) -> pd.DataFrame:
        """Cells of a square region with the given columns, one row per cell: those that the tables of these columns list,
        or, as in the merged tables of the pipeline, those that any table lists."""
        rows: dict[tuple[int, int], dict[str, float]] = {}
        if every_cell:
            x, y, _ = self.listed(level)
            inside = (x >= corner[0]) & (x < corner[0] + size) & (y >= corner[1]) & (y < corner[1] + size)
            rows = {(int(cx), int(cy)): dict.fromkeys(columns, 0.0) for cx, cy in zip(x[inside], y[inside])}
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


def hero_columns() -> dict[str, list[str]]:
    """Categories of the tables of the title figure (10 km names). The ages are the ten-year groups of z22data."""
    topics = topic_columns()
    return {name: topics.get(table) or [f"{base}_10km-Gitter" for (feature, _), base in z22.FEATURE_MAP.items() if feature == table]
            for name, table in HERO_TABLES.items()}


def squares(census: Census) -> list[tuple[int, ...]]:
    """Per 10 km square: position in units of 10 km, then for every table of the title figure the count in the 10 km table
    and the count that its 100 m cells publish."""
    tables = hero_columns()
    count: dict[tuple[int, int], list[float]] = {}
    for k, columns in enumerate(tables.values()):
        for column in columns:
            for m, level in enumerate(("10km", "100m")):
                x, y, value = census.column(at(level, column))
                codes, place = np.unique((y // 10_000 << 32) | (x // 10_000), return_inverse=True)
                for code, v in zip(codes, np.bincount(place, value)):
                    count.setdefault((int(code & 0xFFFFFFFF), int(code >> 32)), [0.0] * 2 * len(tables))[2 * k + m] += v
    return [(x, y, *map(round, values)) for (x, y), values in sorted(count.items())]


def grid_size(census: Census) -> dict[str, dict[str, int]]:
    """Cells and published values per grid."""
    out = {}
    for level in LEVELS:
        x, _, values = census.listed(level)
        out[level] = {"cells": len(x), "rows": values}
    return out


def fill_columns(level: str) -> list[str]:
    """The residents and the household total of a level: what the rule for hidden cells needs, whatever the topic."""
    return [hidden_cells.residents_column(level), f"Insgesamt_Haushalte_Groesse_des_privaten_Haushalts_{level}-Gitter"]


def harmonize(census: Census, topic: str, corner: tuple[int, int], size: int = 10_000) -> tuple[pd.DataFrame, pd.DataFrame]:
    """One topic in a region of whole 10 km squares, fitted as in the pipeline. Returns the 1 km and the 100 m table.

    Each level takes the steps of ``stages.run_stage_a`` and ``run_stage_b`` in their order: buildings by type from the
    dwellings, the expected contents of inhabited cells without published households, adjusted totals, fit.
    """
    buildings = topic == "Geb_Gebaeudetyp"

    def specs(level):
        base = [s for s in build_topic_specs_for_level(level) if s.name == topic]
        return base or build_new_topic_specs(level, names=[topic], building_types_from_dwellings=True)

    spec = specs("1km")[0]
    columns = [*spec.child_cat_cols, spec.child_row_total_col, *(dwelling_columns("1km") if buildings else ())]

    def wanted_at(level):
        names = [c.replace("_1km-Gitter", f"_{level}-Gitter") for c in columns]
        return list(dict.fromkeys([*names, *(fill_columns(level) if level != "10km" else [])]))

    tables = {level: census.region(level, wanted_at(level), corner, size, True) for level in LEVELS}
    for parent, child in (("10km", "1km"), ("1km", "100m")):
        wanted, cells = specs(child), tables[child]
        if buildings:
            filled = fill_from_dwellings(cells, child)
            cells[filled.columns] = filled
        published = hidden_cells.published_totals(cells, wanted)
        wanted = hidden_cells.fill_in_place(cells, child, wanted, hidden_cells.hidden_rows(cells, child))
        if parent == "10km":
            normalize_parent_categories_for_specs(parent_df=tables[parent], specs=fitting_specs(wanted),
                                                  child_level=child, verbose=False)
        ids = {"parent_id_col": f"GITTER_ID_{parent}", "child_parent_id_col": f"GITTER_ID_{parent}"}
        parents = tables[parent][tables[parent][ids["parent_id_col"]].isin(cells[ids["parent_id_col"]])]
        wanted = apply_adj_for_all_topics(parent_df=parents, child_df=cells, specs=wanted, verbose=False, **ids)
        fitted = downscale_topics(parent_df=parents, child_df=cells, specs=wanted, **ids, **DOWNSCALE_KW)[topic]
        cells[wanted[0].child_cat_cols] = fitted[wanted[0].child_cat_cols].to_numpy()
        if child == "1km":  # as in stage A: the published totals stay, only the adjusted ones are estimates
            hidden_cells.restore_published(cells, wanted, published)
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
    km, cells = harmonize(census, EXAMPLE_TOPIC, (x0 // 10_000 * 10_000, y0 // 10_000 * 10_000))

    def matrix(frame, name):
        out = [[None] * 10 for _ in range(10)]  # first row = north, None = no such cell in the table
        for x, y, v in zip(frame.x, frame.y, frame[name]):
            out[9 - (y - y0) // 100][(x - x0) // 100] = round(float(v), 3)
        return out

    def square(frame):
        return frame[(frame.x // 1_000 == x0 // 1_000) & (frame.y // 1_000 == y0 // 1_000)]

    buildings = f"{build_new_topic_specs('100m', names=[EXAMPLE_TOPIC])[0].child_row_total_col}_adj"
    dwellings = column.replace("_Geb_", "_Wohnung_")
    raw_cells = census.region("100m", [at("100m", column), at("100m", dwellings)], (x0, y0), 1_000)
    raw_square = census.region("1km", [at("1km", column), at("1km", dwellings)], (x0, y0), 1_000)
    return {"corner_m": [x0, y0], "crs": "EPSG:3035", "residents": people, "column": column,
            "square_published": raw_square[at("1km", column)].item(),
            "square_harmonized": round(float(square(km)[at("1km", column)].item()), 3),
            "square_dwellings_published": raw_square[at("1km", dwellings)].item(),
            "cells_published": matrix(raw_cells, at("100m", column)),
            "cells_dwellings_published": matrix(raw_cells, at("100m", dwellings)),
            "cells_harmonized": matrix(square(cells[cells[buildings] > 0]), at("100m", column))}


def diagonal(census: Census) -> pd.DataFrame:
    """One category in every square kilometer of the region that publishes it: number of the square and sum of its cells,
    before and after the fit."""
    column = next(c for c in topic_columns()[DIAGONAL_TOPIC] if c.startswith(DIAGONAL_KIND))
    km, cells = harmonize(census, DIAGONAL_TOPIC, REGION, REGION_SIZE)

    def sums(frame, level):
        return frame.groupby("GITTER_ID_1km")[at(level, column)].sum()

    def published(level):
        return sums(census.region(level, [at(level, column)], REGION, REGION_SIZE, every_cell=True), level)

    table = pd.DataFrame({"square_published": published("1km"), "cells_published": published("100m"),
                          "square_harmonized": sums(km, "1km"), "cells_harmonized": sums(cells, "100m")})
    table = table[table.square_published > 0].astype({"square_published": int, "cells_published": int})
    return table.round(3).sort_values(list(table.columns))


def ipf(census: Census) -> dict:
    """One topic in a square kilometer with few cells: published numbers, the sums that the fit has to meet, and its result."""
    x0, y0 = IPF_SQUARE
    km, cells = harmonize(census, IPF_TOPIC, (x0 // 10_000 * 10_000, y0 // 10_000 * 10_000))
    spec = build_new_topic_specs("100m", names=[IPF_TOPIC])[0]
    names, total = spec.child_cat_cols, f"{spec.child_row_total_col}_adj"
    square = km[(km.x == x0) & (km.y == y0)]
    in_square = cells[cells.GITTER_ID_1km == square.GITTER_ID_1km.item()]
    if hidden_cells.hidden_rows(in_square, "100m").any():
        raise ValueError(f"square {IPF_SQUARE} has an inhabited cell without published households: the pipeline "
                         "fills it, and the figure shows only cells with published numbers. Choose another square.")
    inside = in_square[in_square[total] > 0]
    numbers = census.region("100m", names, IPF_SQUARE, 1_000, every_cell=True)
    published = inside[["x", "y"]].merge(numbers, on=["x", "y"])
    return {"corner_m": [x0, y0], "crs": "EPSG:3035", "columns": names,
            "cells_published": published[names].to_numpy().tolist(),
            "totals_adjusted": inside[total].round(6).tolist(),
            "square_harmonized": square[spec.parent_cat_cols].iloc[0].round(6).tolist(),
            "cells_harmonized": inside[names].round(6).to_numpy().tolist()}


def write(raw: Path, output: Path = TABLES) -> None:
    census = Census(raw)
    output.mkdir(parents=True, exist_ok=True)

    def dump(name, content):
        (output / name).write_text(json.dumps(content, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
        print(f"wrote {output / name}")

    dump("topics.json", visible_counts(census))
    dump("grid.json", grid_size(census))
    dump("example.json", example(census))
    dump("ipf.json", ipf(census))
    diagonal(census).to_csv(output / "diagonal.csv", index=False, lineterminator="\n")
    print(f"wrote {output / 'diagonal.csv'}")
    with open(output / "squares.csv", "w", encoding="utf-8", newline="") as f:
        table = csv.writer(f, lineterminator="\n")
        table.writerow(["x_10km", "y_10km", *(f"{name}_in_{place}" for name in HERO_TABLES for place in ("10km_table", "100m_cells"))])
        table.writerows(squares(census))
    print(f"wrote {output / 'squares.csv'}")
