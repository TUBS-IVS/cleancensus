"""Tables of the two figures of the regression, computed from the raw data with the functions of the pipeline.

As in ``tools/denoise_check.py``, nothing is learned from the area around Braunschweig, so that the example cell is new to the
regression. The ages of all cells in Germany are then fitted twice, to the published and to the estimated age classes, and their
mean is compared with the published mean age, which is no input of the calculation.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.optimize import linprog
from scipy.sparse import coo_matrix

from cleancensus import denoise as dn
from cleancensus.ages_stage import age_cols, make_fiveclass_bins, make_tenyear_bins
from cleancensus.config import DenoiseConfig
from cleancensus.national_age import read_national_age_vector
from tools import denoise_check as dc
from tools.readme_figures.extract import TABLES

CELL = (4_357_750, 3_228_350)  # center of the example cell; its numbers change as much as in the median cell of its size
GROUPS = (("Ages", 14), ("Status and origin", 19), ("Households", 16), ("Families", 19), ("Buildings", 24), ("Dwellings", 34),
          ("Averages", 6))  # COUNT_FIELDS and AVERAGE_FIELDS in their order
LABELS = ("Under 10", "10 to 19", "20 to 29", "30 to 39", "40 to 49", "50 to 59", "60 to 69", "70 to 79", "80 and older",
          "Under 18", "18 to 29", "30 to 49", "50 to 64", "65 and older",
          "1 person", "2 persons", "3 persons", "4 persons", "5 persons", "6 and more", "Households")  # TARGETS in their order
RAYS, FAINT = 34, 0.04  # rays per target at most; share of the strongest ray below which none is drawn
RESIDENTS_PER_LIGHT, CLASS_YEARS, REACH = 100_000, 0.5, 10.0  # the outer classes also hold all errors beyond the reach
PARTS = 12  # Germany is fitted in parts, which limits the memory
AGE_FIELDS = (*dn.TEN_YEAR, *dn.FIVE_CLASS)


def example(cells: pd.DataFrame, parents: pd.DataFrame, x: np.ndarray, y: np.ndarray, result: dn.DenoiseResult,
            noise: dn.Noise) -> dict:
    """All inputs and estimates of the cell CELL. A ray is the part of a prediction that one published number causes."""
    counts, averages = [f.base for f in dn.COUNT_FIELDS], dn.AVERAGE_FIELDS
    km_counts, km_averages = (dn._matrix(parents, [dn.column(b, "1km") for b in bases]) for bases in (counts, averages))
    km_residents = dn._counts(parents[dn.column(dn.POPULATION, "1km")])
    national = np.nansum(km_counts, axis=0, dtype=np.float64) / km_residents.sum()
    residents = dn._counts(cells[dn.column(dn.POPULATION, "100m")])
    square = pd.Index(parents["GITTER_ID_1km"]).get_indexer(cells["GITTER_ID_1km"])
    rows = np.flatnonzero(dc.in_box(x, y, dc.EXCLUDED_AREA) & (residents > 0) & (square >= 0))
    at, people = square[rows], residents[rows]
    own = dn._matrix(cells, [dn.column(b, "100m") for b in counts], rows)
    profile = dn.local_profile(own, people, at, km_counts, km_residents, dn._km_position(parents["GITTER_ID_1km"]), national)
    own_averages = dn._matrix(cells, [dn.column(b, "100m") for b in averages], rows)
    features = dn.build_features(own, own_averages, km_averages[at], people, profile, km_residents[at], noise)
    prediction, _ = dn.predict(result.model, features)
    published = dn._counts(own[:, features.target_columns])  # a number that is not published counts as 0

    cell = int(np.flatnonzero((x[rows] == CELL[0]) & (y[rows] == CELL[1])).item())
    group, shown = dn.size_class(people), len(counts) + len(averages)
    inputs = features.z[cell].astype(float)
    spread = features.z[group == group[cell]].std(axis=0)  # among the cells of the same size
    estimates = result.values.iloc[rows[cell]][[dn.column(t.base, "100m") for t in dn.TARGETS]].to_numpy(float)
    targets = []
    for j, (label, column) in enumerate(zip(LABELS, features.target_columns)):
        parts = (result.model.coefficients[group[cell], j] * inputs * features.scale[cell, column])[:shown]
        order = [int(k) for k in np.argsort(-np.abs(parts)) if abs(parts[k]) > FAINT * np.abs(parts).max()][:RAYS]
        targets.append({"label": label, "published": int(published[cell, j]), "prediction": round(float(prediction[cell, j]), 2),
                        "estimate": round(float(estimates[j]), 2), "rays": [[k, round(float(parts[k]), 2)] for k in order]})
    return {"center_m": list(CELL), "crs": "EPSG:3035", "residents": int(people[cell]),
            "not_published": int(np.isnan(own[cell]).sum() + np.isnan(own_averages[cell]).sum()), "groups": [list(g) for g in GROUPS],
            "deviations": (inputs / np.maximum(spread, 1e-6))[:shown].round(2).tolist(), "targets": targets}


def mean_ages(raw: Path, parents: pd.DataFrame, square_ids: pd.Series, residents: np.ndarray,
              variants: list[tuple[np.ndarray, float]]) -> list[np.ndarray]:
    """Mean age of every cell after the fit of the ages, per variant: age classes of the cells and trust threshold of the fit."""
    national = np.array(read_national_age_vector(raw / "genesis" / "1000A-2027_bevoelkerung_alter_geschlecht_gemeinden.csv"))
    names = {level: [dn.column(f.base, level) for f in AGE_FIELDS] for level in ("1km", "100m")}
    ranges = make_tenyear_bins("1km").cols_to_ranges | make_fiveclass_bins("1km").cols_to_ranges
    ranges, ten = [ranges[name] for name in names["1km"]], len(dn.TEN_YEAR)
    square = pd.Index(parents["GITTER_ID_1km"]).get_indexer(square_ids)
    km_residents, km_classes = parents[dn.column(dn.POPULATION, "1km")].to_numpy(float), dn._matrix(parents, names["1km"])
    known = (residents > 0) & (square >= 0) & np.isfinite(km_residents[square])
    out = [np.full(len(residents), np.nan) for _ in variants]
    for number, part in enumerate(np.array_split(np.unique(square[known]), PARTS), start=1):
        rows = np.flatnonzero(known & (square >= part[0]) & (square <= part[-1]))
        ids = parents["GITTER_ID_1km"].to_numpy()
        ages = dc.parent_single_years(national, km_classes[part, :ten], km_classes[part, ten:], km_residents[part],
                                      ranges[:ten], ranges[ten:])
        squares = pd.DataFrame(ages, columns=age_cols(100)).assign(GITTER_ID_1km=ids[part], POP_TOTAL_1km_adj=ages.sum(axis=1))
        for mean, (classes, trust) in zip(out, variants):
            cells = pd.DataFrame(classes[rows].astype(float), columns=names["100m"]).assign(
                GITTER_ID_1km=ids[square[rows]], GITTER_ID_100m=rows.astype(str), POP_TOTAL_100m=residents[rows].astype(float))
            fitted = dc.run_ages(squares, cells, trust)
            mean[rows] = fitted @ (np.arange(101) + 0.5) / np.maximum(fitted.sum(axis=1), 1e-9)
        print(f"fitted the ages of part {number} of {PARTS}", flush=True)
    return out


def whole(table: np.ndarray) -> np.ndarray:
    """The table in whole numbers. Every row and column keeps its own rounded sum, and the entries stay as close as possible."""
    def rounded(values: np.ndarray, total: int) -> np.ndarray:
        out = np.floor(values).astype(int)
        out[np.argsort(-(values - out), kind="stable")[:total - out.sum()]] += 1
        return out

    total, low = round(table.sum()), np.floor(table).astype(int)
    missing = [rounded(table.sum(axis=axis), total) - low.sum(axis=axis) for axis in (1, 0)]
    row, column = np.indices(table.shape).reshape(2, -1)
    entry = np.arange(table.size)
    sums = coo_matrix((np.ones(2 * table.size), (np.r_[row, len(table) + column], np.r_[entry, entry])))
    raised = linprog(-(table - low).ravel(), A_eq=sums, b_eq=np.concatenate(missing), bounds=(0, 1), method="highs")
    if not raised.success:
        raise ValueError(f"no whole numbers with these sums: {raised.message}")
    return low + raised.x.round().astype(int).reshape(table.shape)


def improved_districts(raw: Path, x: np.ndarray, y: np.ndarray, weight: np.ndarray, errors: list[np.ndarray]) -> tuple[int, int]:
    """Number of districts, and of those in which the mean error is smaller with the regression."""
    import geopandas as gpd

    outlines = gpd.read_file(raw / "vg250" / "DE_VG250.gpkg", layer="vg250_krs", where="GF = 4").to_crs(3035)
    cells = gpd.GeoDataFrame({"weight": weight, "without": errors[0] * weight, "with": errors[1] * weight},
                             geometry=gpd.points_from_xy(x, y), crs=3035)
    inside = gpd.sjoin(cells, outlines[["ARS", "geometry"]], predicate="within")
    sums = inside.groupby("ARS")[["weight", "without", "with"]].sum()
    return len(sums), int((sums["with"] < sums["without"]).sum())


def mean_age(raw: Path, x: np.ndarray, y: np.ndarray, published: np.ndarray, residents: np.ndarray,
             calculated: list[np.ndarray]) -> dict:
    """Residents by the error of the mean age in their cell, as whole lights that move from one class of errors to another.

    The mean difference of Germany is subtracted as in ``cleancensus.yardstick``. It amounts to half a year, because the published
    mean counts completed years.
    """
    known = (published > 0) & (residents > 0) & np.all(np.isfinite(calculated), axis=0)
    weight, errors = residents[known].astype(float), []
    for ages in calculated:
        difference = ages[known] - published[known]
        errors.append(difference - np.average(difference, weights=weight))
    count = round(2 * REACH / CLASS_YEARS)
    before, after = (np.clip(np.floor((e + REACH) / CLASS_YEARS).astype(int), 0, count - 1) for e in errors)
    people = np.bincount(before * count + after, weight, minlength=count ** 2).reshape(count, count)
    lights = whole(people / RESIDENTS_PER_LIGHT)
    sizes = [np.abs(e) for e in errors]
    districts, improved = improved_districts(raw, x[known], y[known], weight, sizes)
    return {"cells": int(known.sum()), "residents": round(weight.sum()), "residents_per_light": RESIDENTS_PER_LIGHT,
            "class_years": CLASS_YEARS, "classes": count,
            "mean_error": [round(float(np.average(size, weights=weight)), 3) for size in sizes],
            "residents_closer": round(float(np.average(sizes[1] < sizes[0], weights=weight)), 3),
            "districts": districts, "districts_improved": improved,
            "moves": [[int(a), int(b), int(lights[a, b])] for a, b in zip(*np.nonzero(lights))]}


def _text(content: dict) -> str:
    """JSON with one line per key, and one per entry of a list of objects."""
    def value(entry) -> str:
        if isinstance(entry, list) and isinstance(entry[0], dict):
            return "[\n" + ",\n".join("  " + json.dumps(e) for e in entry) + "\n ]"
        return json.dumps(entry)

    return "{\n" + ",\n".join(f' "{key}": {value(entry)}' for key, entry in content.items()) + "\n}\n"


def write(raw: Path, output: Path = TABLES) -> None:
    def dump(name: str, content: dict) -> None:
        (output / name).write_text(_text(content), encoding="utf-8", newline="\n")
        print(f"wrote {output / name}", flush=True)

    output.mkdir(parents=True, exist_ok=True)
    settings = DenoiseConfig()
    noise = dn.Noise(sd=settings.noise_sd, max_shift=settings.noise_max_shift)
    cells, parents, x, y, yardsticks = dc.load_raw(raw)
    result = dn.denoise_cells(cells, parents, noise, learn_share=settings.learn_share, seed=settings.seed,
                              exclude_from_learning=np.asarray(dc.in_box(x, y, dc.EXCLUDED_AREA)))
    dump("regression.json", example(cells, parents, x, y, result, noise))

    classes, ids = [dn.column(f.base, "100m") for f in AGE_FIELDS], cells["GITTER_ID_1km"]
    residents = dn._counts(cells[dn.column(dn.POPULATION, "100m")])
    variants = [(dn._counts(dn._matrix(cells, classes)), dc._AGES_TRUST_TODAY), (dn._matrix(result.values, classes), 0.0)]
    del cells, result
    calculated = mean_ages(raw, parents, ids, residents, variants)
    dump("mean_age.json", mean_age(raw, x, y, yardsticks[dn.YARDSTICK_BASES[0]], residents, calculated))
