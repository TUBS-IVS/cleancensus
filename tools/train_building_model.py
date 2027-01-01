"""Train the nets of ``cleancensus.estimation.buildings`` on the census, and test them on parts of the country they have not seen.

    uv run --with numba python tools/train_building_model.py test DATA            five parts, prints the errors
    uv run --with numba python tools/train_building_model.py final DATA MODEL.npz  all cells, several nets

DATA is a folder with the files of tools/read_osm_buildings.py (any number of ``*-buildings.parquet`` and ``*-cells.parquet``, one map date)
and ``census.parquet``: key (cell, see buildings.cell_key), residents (CleanCensus 2022) and part (0 to 4). A part is made of whole blocks of
10 km, drawn at random within settlement type and federal state. The table needs every populated cell and every cell with a building, also
without residents. A populated cell without a building cannot teach the net anything, but it counts as an error of the test. Leave such cells out
where the map data is missing and not the building. Only whole blocks of 10 km without any building are recognized as missing.

The census gives one number per cell. The net gives one number per building. Their sum over the cell is compared with the census by the
likelihood of counts, and the error goes back to every building. All of Germany takes about 10 minutes per net on 16 cores and 10 GB.
"""
import argparse
import json
from pathlib import Path
import time

import numba as nb
import numpy as np
import pandas as pd

from cleancensus.estimation import buildings as b

HIDDEN, EPOCHS, BATCH, RATE, SEEDS = (192, 64), 14, 4096, .003, 5
LATE = .5    # a cell is left out of the training if this share of its homes was drawn after census day: the map is younger than the census
LEAN = 5000  # m2 of homes at which the census density of a 10 km block counts as much as that of the country


@nb.njit(parallel=True, fastmath=True)
def step(house, cell, first, rows, wanted, Wb, Wc, b1, W2, b2, w3, b3, parts):
    """Gradient of one batch. A cell is handled as a whole: its buildings, their sum, and the way back."""
    n1, n2, n = len(b1), len(b2), len(rows)
    gWb, gWc = np.zeros((parts, Wb.shape[0], n1), np.float32), np.zeros((parts, Wc.shape[0], n1), np.float32)
    gb1, gW2, gb2 = np.zeros((parts, n1), np.float32), np.zeros((parts, n1, n2), np.float32), np.zeros((parts, n2), np.float32)
    gw3, gb3, error = np.zeros((parts, n2), np.float32), np.zeros((parts, 1), np.float32), np.zeros(parts)
    for p in nb.prange(parts):
        mine = range(p * n // parts, (p + 1) * n // parts)
        most = 1
        for q in mine:
            most = max(most, first[rows[q] + 1] - first[rows[q]])
        A1, A2, slope = np.empty((most, n1), np.float32), np.empty((most, n2), np.float32), np.empty(most, np.float32)
        common, back, d1, d2 = np.empty(n1, np.float32), np.empty(n1, np.float32), np.empty(n1, np.float32), np.empty(n2, np.float32)
        for q in mine:
            i = rows[q]
            s, e = first[i], first[i + 1]
            if e == s:
                error[p] += wanted[q]
                continue
            common[:] = b1
            back[:] = 0
            for j in range(cell.shape[1]):
                for h in range(n1):
                    common[h] += cell[i, j] * Wc[j, h]
            total = np.float32(0)
            for u in range(e - s):
                for h in range(n1):
                    A1[u, h] = common[h]
                for j in range(house.shape[1]):
                    v = house[s + u, j]
                    if v != 0:
                        for h in range(n1):
                            A1[u, h] += v * Wb[j, h]
                for k in range(n2):
                    A2[u, k] = b2[k]
                for h in range(n1):
                    v = max(A1[u, h], np.float32(0))
                    A1[u, h] = v
                    if v > 0:
                        for k in range(n2):
                            A2[u, k] += v * W2[h, k]
                z = b3[0]
                for k in range(n2):
                    A2[u, k] = max(A2[u, k], np.float32(0))
                    z += A2[u, k] * w3[k]
                slope[u] = np.exp(min(max(z, np.float32(-12)), np.float32(8)))
                total += slope[u]
            error[p] += abs(total - wanted[q])
            pull = max(1 - wanted[q] / max(total, np.float32(1e-3)), np.float32(-30)) / n
            for u in range(e - s):
                d3 = pull * slope[u]
                gb3[p, 0] += d3
                for k in range(n2):
                    gw3[p, k] += A2[u, k] * d3
                    d2[k] = d3 * w3[k] if A2[u, k] > 0 else np.float32(0)
                    gb2[p, k] += d2[k]
                for h in range(n1):
                    v, x = A1[u, h], np.float32(0)
                    if v > 0:
                        for k in range(n2):
                            gW2[p, h, k] += v * d2[k]
                            x += W2[h, k] * d2[k]
                    d1[h] = x
                    back[h] += x
                for j in range(house.shape[1]):
                    v = house[s + u, j]
                    if v != 0:
                        for h in range(n1):
                            gWb[p, j, h] += v * d1[h]
            for h in range(n1):
                gb1[p, h] += back[h]
            for j in range(cell.shape[1]):
                for h in range(n1):
                    gWc[p, j, h] += cell[i, j] * back[h]
    return gWb, gWc, gb1, gW2, gb2, gw3, gb3, error.sum()


NAMES = ("Wb", "Wc", "b1", "W2", "b2", "w3", "b3")


def train(house, cell, first, residents, rows, seed, threads, log=print):
    """Adam with a short warm-up and a cosine down to one fiftieth of the rate."""
    rng, (n1, n2), inputs = np.random.default_rng(seed), HIDDEN, house.shape[1] + cell.shape[1]
    draw = lambda a, c, scale=1.: rng.normal(0, scale * np.sqrt(2 / a), (a, c)).astype(np.float32)
    front = draw(inputs, n1)
    w = dict(Wb=front[:house.shape[1]].copy(), Wc=front[house.shape[1]:].copy(), b1=np.zeros(n1, np.float32), W2=draw(n1, n2),
             b2=np.zeros(n2, np.float32), w3=draw(n2, 1, .1).ravel(), b3=np.full(1, np.log(3), np.float32))
    m, v = ({k: np.zeros(x.shape) for k, x in w.items()} for _ in range(2))
    shuffle, steps, t, begin = np.random.default_rng(seed + 100), EPOCHS * (len(rows) // BATCH), 0, time.time()
    for epoch in range(EPOCHS):
        order, error, seen = shuffle.permutation(rows), 0., 0.
        for s in range(0, len(order) - BATCH + 1, BATCH):
            i = order[s:s + BATCH]
            *gradients, off = step(house, cell, first, i, residents[i], *(w[k] for k in NAMES), threads)
            t += 1
            rate = RATE * min(1, t / 300) * (.02 + .49 * (1 + np.cos(np.pi * t / steps)))
            for k, g in zip(NAMES, gradients):
                g = g.sum(0, dtype=np.float64)
                m[k] = .9 * m[k] + .1 * g
                v[k] = .999 * v[k] + .001 * g * g
                w[k] = (w[k] - rate * (m[k] / (1 - .9**t)) / (np.sqrt(v[k] / (1 - .999**t)) + 1e-8)).astype(np.float32)
            error, seen = error + off, seen + residents[i].sum()
        log(f"  epoch {epoch + 1}: error {100 * error / seen:.2f} % of the residents, {time.time() - begin:.0f} s", flush=True)
    return w


def block_of(keys):
    """Block of 10 km of a cell."""
    north, east = np.divmod(np.asarray(keys), b.STRIDE)
    return north // 100 * 10_000 + east // 100


def read(folder):
    """All buildings by cell, the cells, the census of these cells, and the populated cells in which the map shows no building.

    The last are left out where a whole block of 10 km has no building. There the map is missing, not the building.
    """
    houses = pd.concat([pd.read_parquet(p, columns=["oid", *b.COLUMNS]) for p in sorted(folder.glob("*-buildings.parquet"))], ignore_index=True)
    houses = houses.drop_duplicates("oid", ignore_index=True)
    houses["key"] = b.cell_key(houses.x, houses.y)
    houses = houses.sort_values("key", kind="stable", ignore_index=True)
    cells = pd.concat([pd.read_parquet(p) for p in sorted(folder.glob("*-cells.parquet"))]).groupby("key").first()
    census = pd.read_parquet(folder / "census.parquet").set_index("key", verify_integrity=True)
    keys, start = np.unique(houses.key.to_numpy(), return_index=True)
    if not pd.Index(keys).isin(census.index).all():
        raise ValueError("Every cell with a building needs a row in census.parquet, also without residents")
    lost = census[census.residents.gt(0) & ~census.index.isin(keys)]
    mapped = np.isin(block_of(lost.index), block_of(keys))
    print(f"{len(lost):,} populated cells have no building on the map, with {lost.residents.sum():,.0f} residents. "
          f"{lost.residents[~mapped].sum():,.0f} residents in blocks without any building are left out")
    return houses, cells.reindex(keys), census.loc[keys], lost[mapped], keys, np.append(start, len(houses))


def prepare(houses, cells, census, keys, start):
    """Inputs of the net with their scaling, and the census density of every 10 km block."""
    at = np.repeat(np.arange(len(keys)), np.diff(start))
    sums = b.cell_sums(houses, at, len(keys))
    home, floors = houses.use.to_numpy() != 0, b.possible_homes(houses)[1]
    area = houses.footprint_m2.to_numpy(dtype=float)
    floor = np.bincount(at, np.where(home & (area >= 40), area * floors, 0), minlength=len(keys))
    blocks, block = np.unique(block_of(keys), return_inverse=True)
    residents = census.residents.to_numpy(dtype=float)
    average = residents.sum() / floor.sum()
    density = (np.bincount(block, residents) + average * LEAN) / (np.bincount(block, floor) + LEAN)
    used = (area >= b.LEAST_AREA) & ~houses.kind.isin(b.NO_HOME).to_numpy()
    raw = {"building": b.building_inputs(houses[used]),
           "cell": b.cell_inputs(keys, sums, cells[b.LAND_USE].to_numpy(dtype=np.float32), cells.address_points.to_numpy(), np.log(density / average)[block])}
    scales = {k: (x.mean(0, dtype=float).astype(np.float32), np.maximum(x.std(0, dtype=float), .05).astype(np.float32)) for k, x in raw.items()}
    scaled = {k: np.ascontiguousarray(np.clip((x - scales[k][0]) / scales[k][1], -8, 8)) for k, x in raw.items()}
    late = np.bincount(at, area * (home & (area >= 40) & (houses.oid.to_numpy() > b.CENSUS_DAY)), minlength=len(keys))
    homes = np.bincount(at, area * (home & (area >= 40)), minlength=len(keys))
    fits = np.divide(late, homes, out=np.zeros(len(keys)), where=homes > 0) < LATE
    first = np.concatenate([[0], np.cumsum(used)])[start]
    return scaled, scales, first, fits, dict(blocks=blocks.astype(np.int32), density=density.astype(np.float32), average=average)


def errors(keys, residents, estimate):
    """Percent of the residents. The estimate is scaled to the census sum of every 10 km block, as the yearly estimate only uses shares."""
    north, east = np.divmod(keys, b.STRIDE)
    block = np.unique(block_of(keys), return_inverse=True)[1]
    have, want = np.bincount(block, estimate), np.bincount(block, residents)
    q = estimate * np.divide(want, have, out=np.zeros(len(want)), where=have > 0)[block]
    square = np.unique(north // 10 * 100_000 + east // 10, return_inverse=True)[1]
    percent = lambda x: round(100 * float(x) / residents.sum(), 2)
    return {"per km2": percent(np.abs(np.bincount(square, q - residents)).sum()), "per cell": percent(np.abs(q - residents).sum()),
            "in empty cells": percent(q[residents == 0].sum())}


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("job", choices=["test", "final"])
    parser.add_argument("data", type=Path)
    parser.add_argument("model", type=Path, nargs="?")
    parser.add_argument("--threads", type=int, default=nb.get_num_threads())
    args = parser.parse_args()
    houses, cells, census, lost, keys, start = read(args.data)
    inputs, scales, first, fits, places = prepare(houses, cells, census, keys, start)
    residents, part = census.residents.to_numpy(dtype=np.float32), census.part.to_numpy()
    print(f"{first[-1]:,} buildings in {len(keys):,} cells, {int((~fits).sum()):,} cells with a younger map left out of the training")
    if args.job == "test":
        for k in range(5):
            w = train(inputs["building"], inputs["cell"], first, residents, np.flatnonzero(fits & (part != k)), 1, args.threads)
            save(args.data / f"part-{k}.npz", [w], scales, places, {})
            model, rows = b.Model(args.data / f"part-{k}.npz"), np.flatnonzero(part == k)
            each = model.residents(houses, cells[b.LAND_USE], cells.address_points)  # all of them, for the surroundings of each cell
            total, here = np.add.reduceat(each, start[:-1]), lost[lost.part == k]
            print("part", k, "cells with a building", errors(keys[rows], residents[rows].astype(float), total[rows]))
            print("part", k, "every populated cell", errors(np.append(keys[rows], here.index), np.append(residents[rows], here.residents).astype(float),
                                                            np.append(total[rows], np.zeros(len(here)))), flush=True)
        return
    nets = [train(inputs["building"], inputs["cell"], first, residents, np.flatnonzero(fits), seed + 1, args.threads) for seed in range(SEEDS)]
    about = dict(trained_on="census 2022 and OpenStreetMap of 1 January 2023, all of Germany", buildings=int(first[-1]), cells=len(keys),
                 options=dict(hidden=HIDDEN, epochs=EPOCHS, batch=BATCH, rate=RATE))
    save(args.model, nets, scales, places, about)


def save(path, nets, scales, places, about):
    out = {f"{i}_{k}": w[k] for i, w in enumerate(nets) for k in NAMES}
    for kind, (mean, std) in scales.items():
        out |= {f"{kind}_mean": mean, f"{kind}_std": std}
    np.savez_compressed(path, nets=np.array(len(nets)), **out, **places, about=np.array(json.dumps(about)))


if __name__ == "__main__":
    main()
