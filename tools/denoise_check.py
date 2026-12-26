#!/usr/bin/env python
"""Acceptance check of the census denoising on the raw Zensus 2022 grid.

Reads the raw tables column by column (z22data parquets and four Destatis ZIPs),
denoises all 3.1 million 100 m cells with the learning area left out, runs the age
and household-size IPF steps once with the published values (as today) and once with
the denoised values in three test areas, and scores both against the published
average age (M1).  Persons per household (M2) is a consistency check without a limit:
the published average size follows from inhabitants and households, which the estimate
uses.  The limits are those of the plan; the procedure is in docs/METHOD.md.

    PYTHONPATH=. python -m tools.denoise_check --raw data/raw --out data/outputs/denoise-check

Exit code 0 if every limit holds, else 1.  The JSON in ``--out`` holds aggregates only.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, replace
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from cleancensus import yardstick, z22  # noqa: E402
from cleancensus.ages_stage import (  # noqa: E402
    DownscaleConfig,
    age_cols,
    downscale_single_years,
    load_national_single_years,
    make_child_totals_adj,
    make_fiveclass_bins,
    make_tenyear_bins,
)
from cleancensus.config import DenoiseConfig  # noqa: E402
from cleancensus.denoise import (  # noqa: E402
    AVERAGE_FIELDS,
    COUNT_FIELDS,
    FIVE_CLASS,
    HOUSEHOLDS,
    POPULATION,
    SHARED_GROUPS_MIN_POP,
    SIZES,
    TEN_YEAR,
    YARDSTICK_BASES,
    Noise,
    SharedNoiseError,
    column,
    denoise_cells,
    same_group,
)
from cleancensus.destatis_csv import DESTATIS_TABLES, build_col_name, read_destatis_zip  # noqa: E402
from cleancensus.harmonization import (  # noqa: E402
    TrustBlend,
    apply_adj_for_all_topics,
    build_topic_specs_for_level,
    downscale_topics_parallel,
)
from cleancensus.logsetup import setup_logging  # noqa: E402
from cleancensus.stages import DOWNSCALE_KW  # noqa: E402

# Boxes in EPSG:3035 metres, (x0, x1, y0, y1); a cell belongs to a box by its centre,
# x0 <= x < x1 and y0 <= y < y1.
BOXES = {
    "city": (4348000, 4368000, 3234000, 3254000),
    "gifhorn": (4330000, 4372000, 3262000, 3300000),
    "south_east": (4366000, 4400000, 3205000, 3240000),
}
EXCLUDED_AREA = (4320000, 4410000, 3180000, 3310000)  # never learned from
M1_LIMITS = {"city": 1.25, "gifhorn": 2.80, "south_east": 2.55}  # years


def _short_names() -> dict[str, str]:
    """Short key of each target field: the part of its base name before the table name."""
    names = {f.base: f.base.split("_Alter_in_")[0] for f in FIVE_CLASS}
    names |= {f.base: f.base.split("_Groesse_")[0] for f in SIZES}
    names[HOUSEHOLDS.base] = "Haushalte"
    return names


_SHORT = _short_names()
# short key -> (field base, highest remaining variance)
REMAINING_LIMITS = {
    _SHORT[f.base]: (f.base, 2.0 if _SHORT[f.base] == "a18bis29" else 1.5)
    for f in (*FIVE_CLASS, *SIZES[:3], HOUSEHOLDS)
}

# Persons of a household of 1 .. 6 or more members; the 6.35 is the mean size of
# the class "6 persons and more" that the plan's prototype used.
PERSONS_PER_HOUSEHOLD_SIZE = np.array([1, 2, 3, 4, 5, 6.35])
_AGES = np.arange(101) + 0.5  # age midpoints; a constant offset is removed by the yardstick
_MIN_COMPARED = 150  # hidden values a field needs before its error variance counts as measured
_BOOTSTRAP_DRAWS, _BOOTSTRAP_SEED = 1000, 4
_READ_THREADS = 6  # raw files read at a time
_RAKE_ROUNDS = 40  # alternating rounds over the ten-year and five-class tables


def in_box(x, y, box):
    """True where the cell centre (x, y) lies in ``box``; works for numbers and arrays."""
    x0, x1, y0, y1 = box
    return (x >= x0) & (x < x1) & (y >= y0) & (y < y1)


def _measured(*values) -> bool:
    return all(v is not None and np.isfinite(v) for v in values)


def _remaining_problem(measured: float | dict | None, limit: float) -> str | None:
    """Why a field misses its limit, None if it holds."""
    value = measured
    if isinstance(measured, dict):
        value, error = measured["remaining_variance"], measured["error_variance"]
        if measured["n"] < _MIN_COMPARED:
            return f"only {measured['n']} cells compared, at least {_MIN_COMPARED} needed"
        if not _measured(error):
            return "not measured"
        if error < 0:
            return f"the error variance {error:.2f} is negative"
    if not _measured(value):
        return "not measured"
    return f"{value:.2f} > {limit:.2f}" if value > limit else None


def verdict(m1: dict[str, float], remaining: dict[str, float | dict | None], *,
            without_households: tuple[float, float] | None = None) -> list[str]:
    """The broken limits, one text each; empty if all hold.

    ``m1`` is the denoised M1 by box and ``remaining`` the remaining variance by
    short field key (see REMAINING_LIMITS); boxes or keys that are not given are not
    checked.  Instead of the bare variance a field can have its whole record of
    ``hidden_value_error``; then the limit is also broken if too few cells were
    compared or the error variance is missing or negative.  ``without_households`` is
    the pair (denoised, raw) of M1 over the cells without published households of all
    boxes together (see ``pooled_m1``).  What was not measured is a broken limit.
    """
    broken = []
    for box, limit in M1_LIMITS.items():
        if box not in m1:
            continue
        if not _measured(m1[box]):
            broken.append(f"{box}: M1 not measured")
        elif m1[box] > limit:
            broken.append(f"{box}: M1 {m1[box]:.2f} > {limit:.2f}")
    for key, (_, limit) in REMAINING_LIMITS.items():
        problem = _remaining_problem(remaining[key], limit) if key in remaining else None
        if problem:
            broken.append(f"remaining variance {key}: {problem}")
    if without_households is not None:
        denoised, raw = without_households
        if not _measured(denoised, raw):
            broken.append("all areas together: M1 without published households not measured")
        elif denoised > raw:
            broken.append(f"all areas together: M1 without published households "
                          f"{denoised:.2f} > raw {raw:.2f}")
    return broken


def single_area_notes(without_households: dict[str, tuple[float, float]]) -> list[str]:
    """One note per box whose own M1 (denoised, raw) on these cells is above the raw value.

    A note is information, not a limit: for a few hundred cells the difference of two
    estimates is dominated by chance (docs/superpowers/specs, section 7).
    """
    notes = []
    for box, (denoised, raw) in without_households.items():
        text = f"{denoised:.2f} > raw {raw:.2f}" if _measured(denoised, raw) else "not measured"
        if not denoised <= raw:
            notes.append(f"note: {box}: M1 without published households {text} "
                         f"(one area, not a limit)")
    return notes


def pool(frames: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """The cells of all boxes, each cell once: the boxes city and south_east overlap."""
    return (pd.concat(list(frames.values()), ignore_index=True)
            .drop_duplicates("GITTER_ID_100m", ignore_index=True))


def pooled_m1(frames: dict[str, pd.DataFrame]) -> float:
    """M1 over the cells of all boxes in one yardstick call: one weighting, one common offset."""
    return yardstick.score(pool(frames), scope="targets").m1


def bootstrap_difference(raw: pd.DataFrame, denoised: pd.DataFrame, *,
                         draws: int = _BOOTSTRAP_DRAWS, seed: int = _BOOTSTRAP_SEED) -> dict:
    """M1 denoised minus raw, and how far chance moves it.

    Both frames hold the same cells in the same order.  Each draw takes as many
    cells with replacement, the same ones for both.  ``sd`` is the standard deviation
    of the difference over the draws, ``low`` and ``high`` hold 95 % of them.
    """
    if raw["GITTER_ID_100m"].tolist() != denoised["GITTER_ID_100m"].tolist():
        raise ValueError("bootstrap_difference: the two frames hold different cells")
    raw, denoised = (f.drop(columns="GITTER_ID_100m") for f in (raw, denoised))

    def difference(at) -> float:
        new, old = (yardstick.score(f.iloc[at], scope="targets").m1 for f in (denoised, raw))
        return new - old

    n = len(raw)
    result = dict.fromkeys(("difference", "sd", "low", "high"), float("nan"))
    if n:
        rng = np.random.default_rng(seed)
        drawn = np.array([difference(rng.integers(0, n, n)) for _ in range(draws)])
        low, high = np.quantile(drawn, [0.025, 0.975])
        result = {"difference": difference(np.arange(n)), "sd": float(drawn.std(ddof=1)),
                  "low": float(low), "high": float(high)}
    return {**result, "cells": n, "draws": draws}


def impossible_pairs(cells: pd.DataFrame, noise: Noise) -> dict:
    """The rule for shared groups on pairs that cannot share one, over all large cells.

    An age group counts persons; families, buildings and dwellings are never the same
    group.  So the mean share should be about 0, and a hit is a false alarm of the rule.
    """
    rows = np.flatnonzero(cells[column(POPULATION, "100m")].to_numpy() >= SHARED_GROUPS_MIN_POP)

    def values(field):
        return np.nan_to_num(cells[column(field.base, "100m")].to_numpy()[rows])

    ages = [values(f) for f in (*TEN_YEAR, *FIVE_CLASS)]
    results = []
    for field in COUNT_FIELDS:
        if field.unit in ("families", "buildings", "dwellings"):
            other = values(field)
            results += [r for r in (same_group(age, other, noise) for age in ages) if r]
    return {"pairs": len(results), "hits": sum(r.found for r in results),
            "mean_share": float(np.mean([r.share for r in results])) if results else None}


# ---------------------------------------------------------------------------
# Reading the raw tables
# ---------------------------------------------------------------------------

_FILE_OF_BASE = {base: f"{feature}_{cat}" for (feature, cat), base in z22.FEATURE_MAP.items()}
_NEEDED_BASES = [POPULATION] + [f.base for f in COUNT_FIELDS] + list(AVERAGE_FIELDS)


def _supplement_columns(level: str) -> dict[str, dict[str, str]]:
    """{zip name: {base: column name in the frame read_destatis_zip returns}}."""
    out = {}
    for zip_name, info in DESTATIS_TABLES.items():
        member = info["csv_names"][level].rsplit("/", 1)[-1]
        names = [build_col_name(c, member) for c in info["data_cols"]]
        out[zip_name] = {n.removesuffix(f"_{level}-Gitter"): n for n in names}
    return out


class Level:
    """The raw tables of one grid level, one float32 array per merged column."""

    def __init__(self, raw: Path, level: str, extra: tuple[str, ...] = ()):
        self.level = level
        folder = raw / "z22" / level
        keys = self._keys(folder / "population_0.parquet")
        self.x, self.y = keys // 10_000_000, keys % 10_000_000
        self.ids = z22.make_gitter_ids(self.x, self.y, level)
        self.columns: dict[str, np.ndarray] = {}  # merged column name -> values
        self.extra: dict[str, np.ndarray] = {}  # base name -> values; never inputs of the estimate
        in_z22 = [b for b in _NEEDED_BASES if b in _FILE_OF_BASE]
        missing = [b for b in _NEEDED_BASES if b not in _FILE_OF_BASE]
        # Reading and matching a file is mostly parquet decoding, which releases the GIL.
        with ThreadPoolExecutor(_READ_THREADS) as pool:
            arrays = pool.map(lambda b: self._z22(folder / f"{_FILE_OF_BASE[b]}.parquet", keys),
                              [*in_z22, *extra])
            for base, values in zip([*in_z22, *extra], arrays):
                if base in extra:
                    self.extra[base] = values
                else:
                    self.columns[column(base, level)] = values
        self._supplements(raw / "destatis", missing)

    @staticmethod
    def _keys(path: Path) -> np.ndarray:
        frame = pd.read_parquet(path, columns=["x", "y"])
        return np.unique(frame["x"].to_numpy(np.int64) * 10_000_000 + frame["y"].to_numpy(np.int64))

    @staticmethod
    def _z22(path: Path, keys: np.ndarray) -> np.ndarray:
        frame = pd.read_parquet(path, columns=["x", "y", "value"])
        key = frame["x"].to_numpy(np.int64) * 10_000_000 + frame["y"].to_numpy(np.int64)
        at = np.minimum(np.searchsorted(keys, key), len(keys) - 1)
        hit = keys[at] == key
        out = np.full(len(keys), np.nan, dtype=np.float32)
        out[at[hit]] = frame["value"].to_numpy(np.float32)[hit]
        return out

    def _supplements(self, folder: Path, missing: list[str]) -> None:
        if not missing:
            return
        index = pd.Index(self.ids)
        for zip_name, bases in _supplement_columns(self.level).items():
            use = {b: c for b, c in bases.items() if b in missing}
            if not use:
                continue
            frame = read_destatis_zip(folder / zip_name, self.level)
            at = index.get_indexer(frame[f"GITTER_ID_{self.level}"].astype(str).str.strip())
            for base, col in use.items():
                out = np.full(len(self.ids), np.nan, dtype=np.float32)
                out[at[at >= 0]] = frame[col].to_numpy(np.float32)[at >= 0]
                self.columns[column(base, self.level)] = out
                missing.remove(base)
            del frame
        if missing:
            raise KeyError(f"no source for {sorted(missing)[:3]} ({len(missing)} in all)")

    def frame(self, parent_ids=None) -> pd.DataFrame:
        data = {f"GITTER_ID_{self.level}": self.ids, **self.columns}
        if parent_ids is not None:
            data["GITTER_ID_1km"] = parent_ids
        return pd.DataFrame(data, copy=False)


def load_raw(raw: Path):
    """cells, parents (merged column names, float32), cell centres and the 100 m yardsticks."""
    fine = Level(raw, "100m", extra=YARDSTICK_BASES)
    coarse = Level(raw, "1km")
    cells = fine.frame(parent_ids=z22.make_gitter_ids(
        fine.x // 1000 * 1000 + 500, fine.y // 1000 * 1000 + 500, "1km"))
    return cells, coarse.frame(), fine.x, fine.y, fine.extra


# ---------------------------------------------------------------------------
# Parents of one test area
# ---------------------------------------------------------------------------

def _filled(values) -> np.ndarray:
    return np.nan_to_num(np.asarray(values, dtype=np.float64))


def parent_single_years(national: np.ndarray, ten_year: np.ndarray, five_class: np.ndarray,
                        population: np.ndarray, ranges10, ranges5) -> np.ndarray:
    """Single-year ages (squares, ages 0..100) of km squares.

    The national profile times the population, raked in alternating rounds to the
    published ten-year and five-class tables.  A class that is 0 or unpublished
    counts as 1 before both tables are scaled to the population.
    """
    population = _filled(population)
    tables = []
    for values in (ten_year, five_class):
        table = _filled(values)
        table = np.where(table <= 0, 1.0, table)
        tables.append(table * (population / table.sum(axis=1))[:, None])
    ages = np.tile(national / national.sum(), (len(population), 1)) * population[:, None]
    for _ in range(_RAKE_ROUNDS):
        for table, ranges in zip(tables, (ranges10, ranges5)):
            for j, (low, high) in enumerate(ranges):
                part = ages[:, low:high + 1]
                part *= (table[:, j] / np.maximum(part.sum(axis=1), 1e-12))[:, None]
    return ages


def parent_households(sizes: np.ndarray, total: np.ndarray, cell_sum: np.ndarray) -> dict:
    """Household sizes and total of km squares.

    A missing or zero total becomes the sum of the cells' published totals.  Where the
    total is positive, a missing size counts 0.5; the sizes are scaled to the total.
    """
    total = _filled(total)
    total = np.where(total > 0, total, _filled(cell_sum))
    sizes = _filled(sizes)
    sizes = np.where((sizes <= 0) & (total[:, None] > 0), 0.5, sizes)
    sizes = sizes * (total / np.maximum(sizes.sum(axis=1), 1e-9))[:, None]
    return {"sizes": sizes, "total": total}


# ---------------------------------------------------------------------------
# The IPF steps and the scoring
# ---------------------------------------------------------------------------

_AGES_100M = dict(  # the arguments of run_ages_100m, without the trust threshold
    top_age=100, alpha_infr=0.80, alpha_10y=0.85, alpha_5c=0.90, inner_passes=10,
    outer_iters=2, tol_rel_row=2e-4, rake_tol=1e-10, rake_max_iter=50)
_AGES_TRUST_TODAY = 100.0  # run_ages_100m; with denoised values it uses 0.0 (weight 1)

_CLASSES = [*TEN_YEAR, *FIVE_CLASS]


def _class_columns(level: str) -> list[str]:
    return [column(f.base, level) for f in _CLASSES]


def run_ages(parents: pd.DataFrame, child: pd.DataFrame, trust_threshold: float) -> np.ndarray:
    """Single-year ages (cells, 101) from the IPF step of the ages stage."""
    child = child.copy()
    make_child_totals_adj(
        parent_df=parents, child_df=child, parent_id_col="GITTER_ID_1km",
        child_parent_id_col="GITTER_ID_1km", parent_adj_col="POP_TOTAL_1km_adj",
        child_pop_col="POP_TOTAL_100m")
    out = downscale_single_years(
        parent_df=parents, child_df=child, parent_id_col="GITTER_ID_1km",
        child_parent_id_col="GITTER_ID_1km", child_pop_col="POP_TOTAL_100m_adj",
        parent_age_cols=age_cols(100), child_level_for_bins="100m",
        cfg=DownscaleConfig(trust_threshold=trust_threshold, **_AGES_100M))
    ages = out.to_numpy()
    if not np.isfinite(ages).all():
        raise ValueError("the age downscale returned cells without a result")
    return ages


def _sizes_spec(denoised: bool):
    """The household-size topic of the 100 m stage, as the pipeline builds it."""
    spec = next(s for s in build_topic_specs_for_level("100m") if s.name == "Haushaltsgroesse")
    return replace(spec, blend=TrustBlend(w_min=1.0)) if denoised else spec


def run_sizes(parents: pd.DataFrame, child: pd.DataFrame, denoised: bool) -> np.ndarray:
    """Household sizes (cells, 6) from the IPF step of the topics stage."""
    child = child.copy()
    spec = _sizes_spec(denoised)
    (spec,) = apply_adj_for_all_topics(
        parent_df=parents, child_df=child, parent_id_col="GITTER_ID_1km",
        child_parent_id_col="GITTER_ID_1km", specs=[spec], verbose=False)
    result = downscale_topics_parallel(
        parent_df=parents, child_df=child, parent_id_col="GITTER_ID_1km",
        child_parent_id_col="GITTER_ID_1km", specs=[spec], label="denoise_check/sizes",
        _log_progress=False, **DOWNSCALE_KW)
    return result[spec.name].to_numpy()


def _age_frame(ages: np.ndarray, census: pd.DataFrame) -> pd.DataFrame:
    persons = ages.sum(axis=1)
    return census.assign(mean_age=ages @ _AGES / np.maximum(persons, 1e-9), persons=persons)


def _m1(ages: np.ndarray, census: pd.DataFrame) -> float:
    """M1 alone; the cells have no household table, so M2 and the sizes play no part."""
    return yardstick.score(_age_frame(ages, census).assign(households=0.0), scope="targets").m1


def _scores(ages: np.ndarray, sizes: np.ndarray, census: pd.DataFrame) -> dict:
    """M1, M1 small, M2 and slope of one variant; ages (cells, 101), sizes (cells, 6)."""
    frame = _age_frame(ages, census).assign(households=sizes.sum(axis=1))
    ages_score = yardstick.score(frame, scope="targets")
    # M2, the consistency check, counts the persons living in the households, which the age
    # table does not know.
    sizes_score = yardstick.score(
        frame.assign(persons=sizes @ PERSONS_PER_HOUSEHOLD_SIZE), scope="targets")
    return {"m1": ages_score.m1, "m1_small": ages_score.m1_small, "m2": sizes_score.m2,
            "slope": ages_score.slope, "cells": ages_score.n_cells}


def _unmeasured_box() -> dict:
    """The result of a box without cells: every score NaN, which breaks its limit."""
    nan = float("nan")
    scores = {"m1": nan, "m1_small": nan, "m2": nan, "slope": nan, "cells": 0}
    empty = pd.DataFrame({c: pd.Series(dtype=float) for c in (
        "census_age", "census_persons", "census_households", "census_size",
        "mean_age", "persons", "households")}).assign(GITTER_ID_100m=pd.Series(dtype=object))
    return {"squares": 0, "cells": 0, "raw": scores, "today": scores, "denoised": scores,
            "without_households": {"raw": nan, "denoised": nan, "cells": 0},
            "_frames": {"raw": empty, "denoised": empty}}


def raw_ages(ten_year: np.ndarray, national: np.ndarray, ranges10) -> np.ndarray:
    """Published ten-year values spread within each class by the national profile."""
    out = np.zeros((len(ten_year), len(national)))
    for j, (low, high) in enumerate(ranges10):
        share = national[low:high + 1] / national[low:high + 1].sum()
        out[:, low:high + 1] = ten_year[:, [j]] * share
    return out


def evaluate_box(name: str, rows: np.ndarray, cells: pd.DataFrame, parents: pd.DataFrame,
                 denoised: pd.DataFrame, published: dict, national: np.ndarray) -> dict:
    """Scores of the published values, today's IPF steps and the denoised ones in one box."""
    square = pd.Index(parents["GITTER_ID_1km"]).get_indexer(
        cells["GITTER_ID_1km"].to_numpy()[rows])
    parent_population = parents[column(POPULATION, "1km")].to_numpy()
    keep = (square >= 0) & ~np.isnan(parent_population[np.maximum(square, 0)])
    rows, square = rows[keep], square[keep]
    if not len(rows):
        return _unmeasured_box()
    used, local = np.unique(square, return_inverse=True)
    par = parents.iloc[used].reset_index(drop=True)

    def cell_values(names, source=cells):
        return _filled(_matrix(source, names, rows))

    ten, five = (make_tenyear_bins("1km").cols_to_ranges, make_fiveclass_bins("1km").cols_to_ranges)
    class_names_1km = _class_columns("1km")
    ranges10 = [ten[c] for c in class_names_1km[:len(TEN_YEAR)]]
    ranges5 = [five[c] for c in class_names_1km[len(TEN_YEAR):]]
    size_names = [column(f.base, "100m") for f in SIZES]
    total_name = column(HOUSEHOLDS.base, "100m")

    population = par[column(POPULATION, "1km")].to_numpy(np.float64)
    ages = parent_single_years(
        national, _matrix(par, class_names_1km[:len(TEN_YEAR)]),
        _matrix(par, class_names_1km[len(TEN_YEAR):]), population, ranges10, ranges5)
    own_total = cell_values([total_name])[:, 0]
    households = parent_households(
        _matrix(par, [column(f.base, "1km") for f in SIZES]),
        par[column(HOUSEHOLDS.base, "1km")].to_numpy(np.float64),
        np.bincount(local, weights=own_total, minlength=len(par)))
    spec = _sizes_spec(False)
    parent_frame = pd.DataFrame(ages, columns=age_cols(100))
    parent_frame["GITTER_ID_1km"] = par["GITTER_ID_1km"].to_numpy()
    parent_frame["POP_TOTAL_1km_adj"] = ages.sum(axis=1)
    for col, values in zip(spec.parent_cat_cols, households["sizes"].T):
        parent_frame[col] = values
    parent_frame[spec.child_row_total_col.replace("_100m-Gitter", "_1km-Gitter") + "_adj"] = (
        households["total"])

    def child_frame(source) -> pd.DataFrame:
        names = [*_class_columns("100m"), *size_names, total_name]
        frame = pd.DataFrame(cell_values(names, source), columns=names)
        frame["GITTER_ID_1km"] = par["GITTER_ID_1km"].to_numpy()[local]
        frame["GITTER_ID_100m"] = cells["GITTER_ID_100m"].to_numpy()[rows]
        frame["POP_TOTAL_100m"] = cell_values([column(POPULATION, "100m")])[:, 0]
        return frame

    census = pd.DataFrame({
        "GITTER_ID_100m": cells["GITTER_ID_100m"].to_numpy()[rows],
        # unpublished averages stay NaN and fail every validity test
        "census_age": published["age"][rows].astype(np.float64),
        "census_persons": cell_values([column(POPULATION, "100m")])[:, 0],
        "census_households": own_total,
        "census_size": published["size"][rows].astype(np.float64),
    })

    raw_child, new_child = child_frame(cells), child_frame(denoised)
    raw_ten = raw_child[_class_columns("100m")[:len(TEN_YEAR)]].to_numpy()
    raw_ages_table = raw_ages(raw_ten, national, ranges10)
    raw_sizes = raw_child[size_names].to_numpy()
    today_ages = run_ages(parent_frame, raw_child, _AGES_TRUST_TODAY)
    today_sizes = run_sizes(parent_frame, raw_child, denoised=False)
    new_ages = run_ages(parent_frame, new_child, 0.0)
    new_sizes = run_sizes(parent_frame, new_child, denoised=True)

    result = {
        "squares": int(len(par)), "cells": int(len(rows)),
        "raw": _scores(raw_ages_table, raw_sizes, census),
        "today": _scores(today_ages, today_sizes, census),
        "denoised": _scores(new_ages, new_sizes, census),
    }
    # Cells without published households but with a published ten-year class.
    chosen = (own_total <= 0) & (raw_ten.sum(axis=1) > 0)
    sub = census[chosen]
    frames = {"raw": _age_frame(raw_ages_table[chosen], sub).assign(households=0.0),
              "denoised": _age_frame(new_ages[chosen], sub).assign(households=0.0)}
    result["without_households"] = {
        "raw": _m1(raw_ages_table[chosen], sub), "denoised": _m1(new_ages[chosen], sub),
        "cells": int(chosen.sum()),
    }
    result["_frames"] = frames  # cell values for the pooled check; run() removes them
    return result


def _matrix(frame: pd.DataFrame, names, rows=slice(None)) -> np.ndarray:
    return np.column_stack([frame[n].to_numpy()[rows] for n in names]).astype(np.float64)


# ---------------------------------------------------------------------------
# Run
# ---------------------------------------------------------------------------

def _peak_memory_gb() -> float:
    """Peak memory of this process (worker processes not counted), in GB."""
    if sys.platform == "win32":
        import ctypes
        from ctypes import wintypes

        class Counters(ctypes.Structure):
            _fields_ = [("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD),
                        ("PeakWorkingSetSize", ctypes.c_size_t), ("WorkingSetSize", ctypes.c_size_t),
                        ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
                        ("QuotaPagedPoolUsage", ctypes.c_size_t),
                        ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                        ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                        ("PagefileUsage", ctypes.c_size_t), ("PeakPagefileUsage", ctypes.c_size_t)]

        counters = Counters()
        counters.cb = ctypes.sizeof(Counters)
        handle = ctypes.windll.kernel32.GetCurrentProcess()
        ctypes.windll.psapi.GetProcessMemoryInfo(
            ctypes.c_void_p(handle), ctypes.byref(counters), counters.cb)
        return counters.PeakWorkingSetSize / 1e9
    import resource
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return peak * (1 if sys.platform == "darwin" else 1024) / 1e9


def _say(text: str = "") -> None:
    print(text, flush=True)


def _print_box(name: str, r: dict) -> None:
    _say(f"== {name}: {r['cells']:,} cells in {r['squares']:,} km squares")
    _say("   M1: average age, years; M2: persons per household, % (consistency check, no limit)")
    _say(f"   {'':16s}{'M1':>7s}{'M1 small':>10s}{'M2 %':>8s}{'slope':>8s}{'cells':>10s}")
    for label in ("raw", "today", "denoised"):
        s = r[label]
        _say(f"   {label:16s}{s['m1']:7.2f}{s['m1_small']:10.2f}{s['m2']:8.1f}"
             f"{s['slope']:8.3f}{s['cells']:10,d}")
    w = r["without_households"]
    _say(f"   cells without published households ({w['cells']:,}): M1 raw {w['raw']:.2f}, "
         f"denoised {w['denoised']:.2f}")


def run(raw: Path, out: Path) -> int:
    started = time.time()
    cells, parents, x, y, published = load_raw(raw)
    published = {"age": published[YARDSTICK_BASES[0]], "size": published[YARDSTICK_BASES[1]]}
    _say(f"read {len(cells):,} cells and {len(parents):,} km squares in {time.time() - started:.0f} s")
    national = load_national_single_years(raw / "national_age_vector.csv").to_numpy(float)

    d = DenoiseConfig()
    noise = Noise(sd=d.noise_sd, max_shift=d.noise_max_shift)
    try:
        result = denoise_cells(
            cells, parents, noise,
            learn_share=d.learn_share, seed=d.seed,
            exclude_from_learning=np.asarray(in_box(x, y, EXCLUDED_AREA)),
            calibrated_households=d.calibrated_households)
    except SharedNoiseError as error:
        print(f"denoise_check: FAILED, shared noise: {error}", file=sys.stderr)
        return 1
    _say(f"denoised in {time.time() - started:.0f} s")

    boxes, frames = {}, {}
    for name, box in BOXES.items():
        rows = np.flatnonzero(in_box(x, y, box) & ~np.isnan(cells[column(POPULATION, "100m")].to_numpy()))
        boxes[name] = evaluate_box(name, rows, cells, parents, result.values, published, national)
        frames[name] = boxes[name].pop("_frames")  # cell values: used below, never written out
        _print_box(name, boxes[name])

    table = {r["field"]: r for r in result.report["hidden_values"]}
    remaining = {key: table.get(base) for key, (base, _) in REMAINING_LIMITS.items()}
    _say("== remaining variance of the hidden values (learning area left out)")
    _say(f"   {'field':14s}{'cells':>9s}{'error var.':>12s}{'remaining':>11s}{'limit':>7s}")
    for key, (_, limit) in REMAINING_LIMITS.items():
        r = remaining[key]
        if r is None:
            _say(f"   {key:14s}{'n/a':>9s}{'n/a':>12s}{'n/a':>11s}{limit:7.2f}")
            continue
        shown = "n/a" if r["remaining_variance"] is None else f"{r['remaining_variance']:.2f}"
        error = "n/a" if r["error_variance"] is None else f"{r['error_variance']:.2f}"
        _say(f"   {key:14s}{r['n']:9,d}{error:>12s}{shown:>11s}{limit:7.2f}")
    pairs = result.report["excluded_pairs"]
    _say(f"== fields left out for counting the same group: {len(pairs)} pair(s)")
    for target, field in pairs:
        _say(f"   {target}  <-  {field}")
    control = impossible_pairs(cells, noise)
    share = "n/a" if control["mean_share"] is None else f"{100 * control['mean_share']:.2f} %"
    _say(f"   control on {control['pairs']:,} impossible pairs (age groups against families, "
         f"buildings, dwellings; information only): {control['hits']} hits, mean share {share}")

    # Cells without published households: judged over all boxes together, because for a few
    # hundred cells the difference of two estimates is dominated by chance (design, section 7).
    by_variant = {v: {n: f[v] for n, f in frames.items()} for v in ("raw", "denoised")}
    pooled = {v: pooled_m1(by_variant[v]) for v in by_variant}
    pooled["cells"] = len(pool(by_variant["raw"]))
    bootstrap = {n: bootstrap_difference(f["raw"], f["denoised"]) for n, f in frames.items()}
    bootstrap["pooled"] = bootstrap_difference(*(pool(by_variant[v]) for v in ("raw", "denoised")))
    singles = {n: (r["without_households"]["denoised"], r["without_households"]["raw"])
               for n, r in boxes.items()}
    notes = single_area_notes(singles)
    _say(f"== cells without published households, all areas together ({pooled['cells']:,}): "
         f"M1 raw {pooled['raw']:.2f}, denoised {pooled['denoised']:.2f}")
    _say(f"   (each cell once; spread of the difference from {_BOOTSTRAP_DRAWS:,} bootstrap "
         f"draws of the cells, information only)")
    for n, b in bootstrap.items():
        denoised, raw = singles.get(n, (pooled["denoised"], pooled["raw"]))
        _say(f"   {n:12s}raw {raw:.2f}, denoised {denoised:.2f}, difference {b['difference']:+.3f}, "
             f"sd {b['sd']:.3f}, 95 % {b['low']:+.2f} to {b['high']:+.2f} ({b['cells']:,} cells)")
    for line in notes:
        _say(f"   {line}")

    broken = verdict({name: r["denoised"]["m1"] for name, r in boxes.items()}, remaining,
                     without_households=(pooled["denoised"], pooled["raw"]))
    _say("== " + ("all limits kept" if not broken else "broken limits"))
    for line in broken:
        _say(f"   {line}")

    runtime, peak = time.time() - started, _peak_memory_gb()
    _say(f"runtime {runtime / 60:.1f} min, peak memory of the main process {peak:.1f} GB")
    out.mkdir(parents=True, exist_ok=True)
    (out / "denoise_check.json").write_text(json.dumps({
        "boxes": boxes, "without_households_pooled": pooled,
        "without_households_bootstrap": bootstrap, "notes": notes,
        "remaining_variance": result.report["hidden_values"],
        "excluded_pairs": pairs, "impossible_pairs": control, "cells": result.report["cells"],
        "limits": {"m1": M1_LIMITS, "remaining": {k: v[1] for k, v in REMAINING_LIMITS.items()}},
        "broken": broken, "runtime_s": round(runtime), "peak_memory_gb": round(peak, 1),
        "denoise": asdict(d),
    }, indent=1, default=lambda o: o.item()), encoding="utf-8")
    return 1 if broken else 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    parser.add_argument("--raw", type=Path, required=True, help="data/raw of the pipeline")
    parser.add_argument("--out", type=Path, required=True, help="folder for denoise_check.json")
    args = parser.parse_args(argv)
    setup_logging("INFO")
    return run(args.raw, args.out)


if __name__ == "__main__":
    sys.exit(main())
