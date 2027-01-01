#!/usr/bin/env python
"""Compute the figures that compare a national release with its base grid and with the published census.

    python -m tools.release_evidence --base CELLS --release CELLS [--other NAME=CELLS] --raw DIR --out DIR

CELLS are finished 100 m files with the same cells in the same order, ``--raw`` holds the Destatis archives. Writes
``evidence.json``, the same figures as ``evidence.txt``, and ``contradictions.csv`` (sums per square of 10 km). The
README, its figures and the release notes take their numbers from these files. The acceptance conditions are checked by
household_release.py.

Definitions
- **Shortfall** of a cell: persons that its household sizes need at least (six for the open class) beyond its residents.
  Published sizes are compared with the published residents, fitted sizes with the residents in private households.
- **Comparable cells** have positive published residents and households.
- **Error of the mean age**: absolute difference between the mean of the single ages and the published mean age, weighted by
  residents, after the weighted mean difference of all cells used is taken off. Sections 4 and 5 use the comparable cells
  without residents outside private households, section 3 the cells of the explained share.
- **Explained share**: how much of the differences in the published mean age between the cells of a square the household
  sizes explain. Weighted regression of the mean age on the shares of the sizes 2 to 6, all relative to the weighted mean of
  the square, with FOLDS groups of whole squares: every group is predicted from the others. It uses the comparable cells that
  have a square, a published mean age and fewer than 0.5 residents outside private households, and no cell of LEFT_OUT, whose
  figures were known when the length of the household step was chosen. The interval of a difference between two files is
  that of a ratio of sums over squares (95 %).
- **Missing persons** in sections 3 and 6: sum of the shortfalls, or of their parts beyond 1.41 per cell, over all cells
  outside LEFT_OUT, also those with homes and those without published values, relative to the base grid.
- **Length of the step**: the file of a release stores how far it goes from the base grid to the full solution
  (household_strength, 1 without this entry). Every other length follows from the two files.
"""
from __future__ import annotations

import argparse
import json
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from hashlib import file_digest
from pathlib import Path
from typing import Sequence

import numpy as np
import pandas as pd
import pyarrow.parquet as pq

from cleancensus import households as h
from cleancensus.ab90_grid import OUTSIDE, RAW_POP, RULE_2022, _gaps, private_residents
from cleancensus.ab90_inputs import load_sizes
from cleancensus.denoise import Noise, _shift_probabilities
from cleancensus.plausibility import HH_RAW
from cleancensus.stages import read_fit
from tools.household_release import AVG_AGE, MAX_SHORTFALL_RATIO

FACTS = [h._CELL, h._GROUP, "Land", RAW_POP, HH_RAW, h._POP, h.HH_ADJ_100, OUTSIDE, AVG_AGE]
SIZES = np.arange(1, 7)
FOLDS, SEED = 5, 20261230
LEFT_OUT = (3_170_000, 3_304_000, 4_319_000, 4_396_000)  # rectangle around the Braunschweig region: north, east (EPSG:3035)
LIMITS = (1, RULE_2022.gap_tolerance, 2, 3, 4, 5)        # persons short
LENGTHS = tuple(round(.1 * k, 1) for k in range(11))       # of the household step, besides that of the release
CELL_SIZES = (("All cells", 1, np.inf), ("1 to 10", 1, 10), ("11 to 30", 11, 30), ("31 to 100", 31, 100), ("Over 100", 101, np.inf))
STATES = ("Schleswig-Holstein", "Hamburg", "Lower Saxony", "Bremen", "North Rhine-Westphalia", "Hesse", "Rhineland-Palatinate",
          "Baden-Württemberg", "Bavaria", "Saarland", "Berlin", "Brandenburg", "Mecklenburg-Vorpommern", "Saxony", "Saxony-Anhalt", "Thuringia")


@dataclass
class Grid:
    """One finished file: the 21 household categories, the residents under 65 and from 65 on, and the mean of the ages."""

    households: np.ndarray
    young: np.ndarray
    old: np.ndarray
    mean_age: np.ndarray

    @property
    def sizes(self) -> np.ndarray:
        return self.households[:, :6]


def read(path: Path) -> Grid:
    def columns(names):
        table = pq.read_table(path, columns=names)
        return [np.nan_to_num(table[name].to_numpy().astype(float)) for name in names]

    young = old = weighted = 0.
    for start in range(0, len(h._AGES), 13):                    # 101 columns at once would need several GB
        for age, persons in enumerate(columns(h._AGES[start:start + 13]), start):
            young, old = young + persons * (age < 65), old + persons * (age >= 65)
            weighted = weighted + age * persons
    total = young + old
    mean = np.divide(weighted, total, out=np.full(len(total), np.nan), where=total > 0)
    return Grid(np.column_stack(columns(h._CATEGORIES)), young, old, mean)


class Explained:
    """Explained share of the household sizes on a fixed set of cells and folds."""

    def __init__(self, cells: pd.DataFrame, used: np.ndarray):
        self.rows = np.flatnonzero(used)
        self.square = pd.factorize(cells[h._GROUP].to_numpy()[self.rows])[0]
        self.count = self.square.max() + 1
        self.weight = cells[RAW_POP].to_numpy(dtype=float)[self.rows]
        self.sums = np.bincount(self.square, self.weight, self.count)
        self.fold = np.random.default_rng(SEED).integers(0, FOLDS, self.count)[self.square]
        self.age = self._inside(cells[AVG_AGE].to_numpy(dtype=float)[self.rows])
        self.total = self.weight * self.age ** 2

    def _inside(self, values):
        """Difference to the weighted mean of the square."""
        return values - (np.bincount(self.square, self.weight * values, self.count) / self.sums)[self.square]

    def errors(self, sizes: np.ndarray) -> np.ndarray:
        """Weighted squared error of every cell when its fold is predicted from the others."""
        sizes = sizes[self.rows]
        households = np.maximum(sizes.sum(axis=1), 1e-9)
        x = np.column_stack([self._inside(sizes[:, k] / households) for k in range(1, 6)])
        parts = [self.fold == f for f in range(FOLDS)]
        gram = np.stack([(x[p] * self.weight[p, None]).T @ x[p] for p in parts])
        moment = np.stack([(x[p] * self.weight[p, None]).T @ self.age[p] for p in parts])
        left = np.empty(len(x))
        for f, p in enumerate(parts):
            left[p] = self.age[p] - x[p] @ np.linalg.solve(gram.sum(axis=0) - gram[f], moment.sum(axis=0) - moment[f])
        return self.weight * left ** 2

    def share(self, errors: np.ndarray, cells: np.ndarray | None = None) -> float:
        inside = slice(None) if cells is None else cells
        return float(1 - errors[inside].sum() / self.total[inside].sum())

    def interval(self, before: np.ndarray, after: np.ndarray) -> list[float]:
        """95 % interval of the gain in the explained share, over squares."""
        total = np.bincount(self.square, self.total, self.count)
        gain = np.bincount(self.square, before - after, self.count)
        ratio = gain.sum() / total.sum()
        margin = 1.96 * np.sqrt(((gain - ratio * total) ** 2).sum()) / total.sum()
        return [round(float(ratio - margin), 4), round(float(ratio + margin), 4)]


def _left_out(cells: pd.DataFrame) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """North and east of every cell in metres, and whether it lies in the rectangle LEFT_OUT."""
    place = cells[h._CELL].str.extract(r"N(\d+)E(\d+)$").astype("int64").to_numpy()
    south, north, west, east = LEFT_OUT
    return place[:, 0], place[:, 1], (place[:, 0] >= south) & (place[:, 0] < north) & (place[:, 1] >= west) & (place[:, 1] < east)


def evidence(cells: pd.DataFrame, grids: dict[str, Grid], sizes: np.ndarray, strength: float) -> tuple[dict, pd.DataFrame]:
    """All figures and the sums per square of 10 km.

    ``cells`` holds the FACTS of the release. ``grids`` maps "base", "release" and further names to files. ``sizes`` are the
    published household sizes, NaN for a dash. ``strength`` is the length of the household step in the release.
    """
    base, release = grids["base"], grids["release"]
    residents, households, outside, published_age = (cells[c].to_numpy(dtype=float, na_value=np.nan) for c in (RAW_POP, HH_RAW, OUTSIDE, AVG_AGE))
    residents, households = np.nan_to_num(residents), np.nan_to_num(households)
    private = private_residents(cells[h._POP].to_numpy(dtype=float), outside)
    outside = np.nan_to_num(outside)
    comparable = (residents > 0) & (households > 0)
    shown = np.nan_to_num(sizes)
    gaps = {"published": shown @ SIZES - residents} | {name: grid.sizes @ SIZES - private for name, grid in grids.items()}
    north, east, left_out = _left_out(cells)
    state = pd.to_numeric(cells["Land"], errors="coerce").fillna(0).to_numpy(dtype=int)
    result: dict = {"cells": len(cells), "comparable_cells": int(comparable.sum())}

    result["shortfall"] = {"limits": list(LIMITS)} | {
        name: [int((gap[comparable] > limit).sum()) for limit in LIMITS] for name, gap in gaps.items()}

    # Where the largest gaps stay: the comparable cells of the whole square need more persons than they have.
    square = pd.factorize(cells[h._GROUP])[0]
    known = square >= 0                                         # a few cells have no square
    short = comparable & (gaps["release"] > 5)
    whole = np.where(known, np.bincount(square[comparable & known], gaps["release"][comparable & known], square.max() + 1)[square], -np.inf)
    rest = comparable & ~short
    result["left"] = {"cells": int(short.sum()), "square_is_short": int((short & (whole > 0)).sum()),
                      "residents_per_household": [round(float(residents[c].sum() / households[c].sum()), 3) for c in (short, rest)]}

    # Published sizes: numbers, and dashes of rows with a published number of households.
    rows = households > 0
    number, dash = (shown > 0) & rows[:, None], (shown == 0) & rows[:, None]

    def by_size(values: np.ndarray, where: np.ndarray) -> list[int]:
        """Sums of the six size classes and of all."""
        sums = np.where(where, values, 0).sum(axis=0)
        return [round(float(v)) for v in (*sums, sums.sum())]

    result["sizes"] = {
        "numbers": by_size(number, number), "dashes": by_size(dash, dash),
        "distance_to_numbers": {name: by_size(np.abs(grid.sizes - shown), number) for name, grid in grids.items()},
        "households_in_dashes": {name: by_size(grid.sizes, dash) for name, grid in grids.items()},
        "at_most_one": {name: int((grid.sizes[number] <= 1 + 1e-6).sum()) for name, grid in grids.items()},
        "below_half": {name: int((grid.sizes[number] < .5 * shown[number]).sum()) for name, grid in grids.items()},
        "households": {"fitted": round(float(cells[h.HH_ADJ_100].to_numpy(dtype=float)[rows].sum())), "published": round(float(households.sum())),
                       "sum_of_sizes": round(float(shown[rows].sum()))},
        "cells_without_a_size": int((rows & (shown.sum(axis=1) == 0)).sum()),
        "mean_shift_by_noise": round(float(np.abs(np.arange(-Noise().max_shift, Noise().max_shift + 1)) @ _shift_probabilities(Noise())), 3)}

    # Residents that the households lack by age, with the ages of the own file and with those of the release.
    def by_age(grid: Grid, ages: Grid) -> list[int]:
        fixed = np.column_stack([private, cells[h.HH_ADJ_100].to_numpy(dtype=float), ages.young, ages.old])
        missing = _gaps(grid.households, fixed)[:, 3:5].sum(axis=0)
        return [round(float(missing[1])), round(float(missing[0]))]

    result["missing_by_age"] = {"order": ["65 and over", "under 65"], "base": by_age(base, base), "release": by_age(release, release),
                                "base_with_the_ages_of_the_release": by_age(base, release)}

    # Error of the mean age.
    with_ages = np.isfinite(published_age) & np.all([np.isfinite(grid.mean_age) for grid in grids.values()], axis=0)
    aged = comparable & (outside == 0) & with_ages

    def age_errors(grid: Grid, used: np.ndarray) -> np.ndarray:
        error = grid.mean_age[used] - published_age[used]
        return error - np.average(error, weights=residents[used])

    weight, both = residents[aged], [np.abs(age_errors(grid, aged)) for grid in (base, release)]
    mean = lambda values, inside: round(float(np.average(values[inside], weights=weight[inside])), 4)
    groups = [(name, (weight >= low) & (weight <= high)) for name, low, high in CELL_SIZES]
    result["mean_age"] = {"cells": int(aged.sum()), "groups": [[name, int(g.sum()), *(mean(e, g) for e in both)] for name, g in groups if g.any()],
                          "residents_closer": round(float(weight[both[1] < both[0]].sum() / weight.sum()), 3)}

    # Explained share.
    used = comparable & known & np.isfinite(published_age) & (outside < .5) & ~left_out
    model = Explained(cells, used)
    errors = {name: model.errors(grid.sizes) for name, grid in grids.items()}
    judged = used & with_ages
    years = {name: age_errors(grid, judged) for name, grid in grids.items()}
    outside_region = {name: np.maximum(0, gap[~left_out]) for name, gap in gaps.items()}
    beyond = lambda gap: float(np.maximum(0, gap - RULE_2022.gap_tolerance).sum())
    result["explained"] = {"cells": int(used.sum()), "cells_of_the_missing": int((~left_out).sum()), "files": {name: {
        "share": round(model.share(errors[name]), 4), "against_base": model.interval(errors["base"], errors[name]),
        "missing": round(float(outside_region[name].sum() / outside_region["base"].sum()), 4),
        "missing_beyond_noise": round(beyond(outside_region[name]) / beyond(outside_region["base"]), 4),
        "mean_age_error": round(float(np.average(np.abs(years[name]), weights=residents[judged])), 4)} for name in grids}}

    # Every length of the step.
    full = base.sizes + (release.sizes - base.sizes) / strength
    where = state[model.rows]
    present = [int(n) for n in np.unique(where[where > 0])]

    def step(length: float) -> tuple[list[float], list[float]]:
        mixed = np.maximum(0, base.sizes + length * (full - base.sizes))
        error = model.errors(mixed)
        gap = np.maximum(0, mixed @ SIZES - private)[~left_out]
        return ([length, round(model.share(error), 4), round(beyond(gap) / beyond(outside_region["base"]), 4)],
                [round(model.share(error, where == n), 4) for n in present])

    with ThreadPoolExecutor(4) as pool:
        steps = list(pool.map(step, sorted({*LENGTHS, strength})))
    result["strength"] = {"cells": int(used.sum()), "release": strength, "limit": MAX_SHORTFALL_RATIO, "curve": [row for row, _ in steps],
                          "explained_by_state": [[n, *(shares[k] for _, shares in steps)] for k, n in enumerate(present)]}

    # States: published and fitted shortfall, error of the mean age, explained share.
    at = state[aged]
    result["states"] = [[
        int(n), STATES[n - 1], int((comparable & (state == n)).sum()),
        *(int((comparable & (state == n) & (gaps[name] > 5)).sum()) for name in ("published", "release")),
        *(mean(e, at == n) for e in both), *(round(model.share(errors[name], where == n), 4) for name in ("base", "release"))]
        for n in np.unique(state[aged]) if n > 0 and (where == n).any()]

    # Sums per square of 10 km with the state of most of its residents.
    table = pd.DataFrame({"x_10km": east // 10_000, "y_10km": north // 10_000, "state": state, "residents": cells[h._POP].to_numpy(dtype=float),
                          "comparable_cells": comparable, "short_published": comparable & (gaps["published"] > 5), "short_harmonized": short})
    key = ["x_10km", "y_10km"]
    main = (table[table.state > 0].groupby([*key, "state"]).residents.sum().reset_index().sort_values("residents", kind="stable")
            .drop_duplicates(key, keep="last").set_index(key).state)
    squares = table.groupby(key)[["comparable_cells", "short_published", "short_harmonized"]].sum().astype(int)
    squares.insert(0, "state", main.reindex(squares.index).fillna(0).astype(int))
    return result, squares.reset_index()


def report(result: dict) -> str:
    """The figures as plain text."""
    names = [name for name in result["shortfall"] if name not in ("limits", "published")]
    lines = ["Evidence for the national grids, computed by tools/release_evidence.py, which also holds the definitions.", ""]
    lines += [f"{name:10s} {entry['bytes']:>16,d} bytes  sha256 {entry['sha256']}" for name, entry in result.get("files", {}).items()]
    lines += ["", f"1. Cells whose household sizes need more persons than the cell has, {result['comparable_cells']:,} comparable cells",
              "   short by more than  " + "".join(f"{name:>12s}" for name in ("published", *names))]
    lines += [f"   {limit:<19g}" + "".join(f"{result['shortfall'][name][k]:12,d}" for name in ("published", *names)) for k, limit in enumerate(result["shortfall"]["limits"])]
    left = result["left"]
    lines += ["", f"2. Of the {left['cells']:,} cells of the release that are short by more than five, {left['square_is_short']:,} ({left['square_is_short'] / max(left['cells'], 1):.1%}) lie in a square of 1 km",
              "   whose comparable cells need more persons in sum than they have. Published residents per household there and in the other",
              f"   comparable cells: {left['residents_per_household'][0]} and {left['residents_per_household'][1]}"]
    explained = result["explained"]
    lines += ["", "3. Germany without the region that was used for the choice of the household step: fit to the published mean age (explained share",
              f"   and error) in {explained['cells']:,} cells, and missing persons in all {explained['cells_of_the_missing']:,} cells, relative to the base grid",
              f"   {'':10s} {'explained':>10s} {'gain against base, 95 %':>25s} {'missing':>9s} {'beyond 1.41':>12s} {'error, years':>13s}"]
    lines += [f"   {name:10s} {e['share']:10.4f} {'[' + ', '.join(f'{v:+.4f}' for v in e['against_base']) + ']':>25s} {e['missing']:9.1%} {e['missing_beyond_noise']:12.1%} {e['mean_age_error']:13.3f}"
              for name, e in explained["files"].items()]
    lines += ["", "4. Error of the mean age, years, all cells without residents outside private households"]
    lines += [f"   {name:12s} {cells:10,d} cells  {before:.4f} -> {after:.4f}" for name, cells, before, after in result["mean_age"]["groups"]]
    lines += [f"   residents whose cell comes closer to its published mean age: {result['mean_age']['residents_closer']:.1%}"]
    lengths, best = [row[0] for row in result["strength"]["curve"]], {}
    for number, *shares in result["strength"]["explained_by_state"]:
        top = shares.index(max(shares))
        one_peak = shares[:top + 1] == sorted(shares[:top + 1]) and shares[top:] == sorted(shares[top:], reverse=True)
        best[number] = f"{lengths[top]:.0%}{'' if one_peak else ' (not the only peak)'}"
    lines += ["", "5. States: comparable cells, short by more than five as published and in the release, error of the mean age in years and explained share",
              "   in base and release, and the length of the household step with the highest explained share (it rises up to there and then falls)"]
    lines += [f"   {name:24s} {cells:8,d} {a:8,d} {b:6,d}   {c:.4f} -> {d:.4f}   {e:.4f} -> {f:.4f} {best[number]:>5s}" for number, name, cells, a, b, c, d, e, f in result["states"]]
    lines += ["", "6. Length of the household step, cells as in section 3: explained share, share of the missing persons beyond 1.41 per cell that is left"]
    lines += [f"   {length:5.0%} {share:8.4f} {rest:8.1%}{'   release' if length == result['strength']['release'] else ''}" for length, share, rest in result["strength"]["curve"]]
    sizes = result["sizes"]
    lines += ["", f"7. Published household sizes: absolute difference to {sizes['numbers'][-1]:,} numbers, and households in {sizes['dashes'][-1]:,} dashes",
              "   size " + "".join(f"{'numbers ' + name:>20s}{'dashes ' + name:>20s}" for name in names)]
    lines += [f"   {size:<5}" + "".join(f"{sizes['distance_to_numbers'][name][k]:20,d}{sizes['households_in_dashes'][name][k]:20,d}" for name in names)
              for k, size in enumerate(("1", "2", "3", "4", "5", "6+", "all"))]
    lines += [f"   {words:62s}" + "".join(f"{name:>10s}{sizes[key][name]:10,d}" for name in names)
              for key, words in (("at_most_one", "numbers with an estimate of at most one household"), ("below_half", "numbers with an estimate below half of them"))]
    lines += [f"   households in these cells: {sizes['households']['fitted']:,} fitted, {sizes['households']['published']:,} published, {sizes['households']['sum_of_sizes']:,} as sum of the published sizes",
              f"   cells without any size number: {sizes['cells_without_a_size']:,}. Mean absolute shift by the noise model, true counts from 7 on: {sizes['mean_shift_by_noise']}"]
    age = result["missing_by_age"]
    lines += ["", "8. Residents that the households lack by age (ab90_grid._gaps, all cells)", f"   {'':36s} {'65 and over':>12s} {'under 65':>12s}"]
    lines += [f"   {words:36s} {age[key][0]:12,d} {age[key][1]:12,d}" for words, key in (("base", "base"), ("base with the ages of the release", "base_with_the_ages_of_the_release"), ("release", "release"))]
    return "\n".join(lines) + "\n"


def main(argv: Sequence[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--base", type=Path, required=True, help="100 m file of the base grid")
    ap.add_argument("--release", type=Path, required=True, help="100 m file of the release")
    ap.add_argument("--other", action="append", default=[], metavar="NAME=CELLS", help="another 100 m file to compare")
    ap.add_argument("--raw", type=Path, required=True, help="folder with the Destatis archives")
    ap.add_argument("--out", type=Path, required=True, help="folder for the results")
    args = ap.parse_args(argv)
    files = {"base": args.base, **{name: Path(path) for name, path in (o.split("=", 1) for o in args.other)}, "release": args.release}

    def digest(path):
        with open(path, "rb") as stream:
            return {"bytes": path.stat().st_size, "sha256": file_digest(stream, "sha256").hexdigest()}

    cells = pq.read_table(args.release, columns=FACTS).to_pandas()
    with ThreadPoolExecutor(len(files) * 2) as pool:
        digests = {name: pool.submit(digest, path) for name, path in files.items()}
        grids = dict(zip(files, pool.map(read, files.values())))
        for path in (args.base, *(path for name, path in files.items() if name not in ("base", "release"))):
            if not pq.read_table(path, columns=[h._CELL])[h._CELL].to_pandas().equals(cells[h._CELL]):
                raise ValueError(f"{path} has other cells or another order")
        result, squares = evidence(cells, grids, load_sizes(cells[[h._CELL, HH_RAW]], args.raw), read_fit(args.release).get("household_strength", 1.))
        result = {"files": {name: job.result() for name, job in digests.items()}, **result}
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "evidence.json").write_text(_dump(result) + "\n", encoding="utf-8", newline="\n")
    (args.out / "evidence.txt").write_text(report(result), encoding="utf-8", newline="\n")
    squares.to_csv(args.out / "contradictions.csv", index=False, lineterminator="\n")
    print(report(result), end="")


def _dump(value, depth: int = 0) -> str:
    """JSON with one line per row of a table."""
    pad = " " * (depth + 1)
    if isinstance(value, dict):
        return "{\n" + ",\n".join(f"{pad}{json.dumps(str(k), ensure_ascii=False)}: {_dump(v, depth + 1)}" for k, v in value.items()) + "\n" + " " * depth + "}"
    if isinstance(value, list) and value and isinstance(value[0], list):
        return "[\n" + ",\n".join(pad + json.dumps(row, ensure_ascii=False) for row in value) + "\n" + " " * depth + "]"
    return json.dumps(value, ensure_ascii=False)


if __name__ == "__main__":
    main()
