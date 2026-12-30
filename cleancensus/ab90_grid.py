"""Apply AB90 to the complete v8 grid without crossing municipal boundaries."""
from concurrent.futures import ProcessPoolExecutor, as_completed
from hashlib import sha256
from pathlib import Path

import numpy as np
import pyarrow.parquet as pq

from cleancensus import ab90, households as h, parallel, residents_outside
from cleancensus.ab90_inputs import load_anchors, load_published
from cleancensus.atomic import replacing
from cleancensus.hidden_cells import residents_column
from cleancensus.logsetup import get_logger
from cleancensus.plausibility import HH_RAW

log = get_logger("ab90")
ARS = "RegionalSchlüssel_ARS"
RAW_POP = residents_column("100m")
OUTSIDE = residents_outside.COLUMN
_KEYS = [ARS, h._GROUP, h._CELL]
_TOL = 1e-6


def private_residents(population: np.ndarray, outside: np.ndarray) -> np.ndarray:
    """Residents left for private households. A missing estimate counts as nobody outside."""
    return np.maximum(0., population - np.where(np.isnan(outside), 0., outside))


def _gaps(x, fixed):
    """Check age demand directly, independently of the optimizer's linear facets."""
    excess = x[:, :6] @ h._k - fixed[:, 0]
    gaps = [excess, *(x @ h._UPPER.T).T]
    for pure, available in [(20, 2), (18, 3)]:
        remaining = x[:, pure].copy()
        need = x[:, 19].copy()
        for k in range(6):
            used = np.minimum(x[:, k], remaining)
            need += (k + 1) * used
            remaining -= used
        gaps.append(need - fixed[:, available])
    return np.maximum(0., np.column_stack(gaps))


def check(x, y, fixed, starts, floors=None):
    """Preserve v8 residuals rather than requiring already rounded counts to agree."""
    if y.shape != x.shape or not np.isfinite(y).all() or y.min() < 0:
        raise ValueError("Invalid AB90 household counts")
    delta = y - x
    if np.max(abs(np.add.reduceat(delta, starts, axis=0))) > _TOL:
        raise ValueError("Changed a household margin within a municipality and square")
    if np.max(abs(delta @ h._EQUAL.T)) > _TOL:
        raise ValueError("Changed household totals or shared groups in a cell")
    if (_gaps(y, fixed) - _gaps(x, fixed)).max() > _TOL:
        raise ValueError("Increased a household conflict")
    if floors is not None and not (floors - y).max() <= _TOL:    # also fails on NaN
        raise ValueError("Emptied a published household count")


def _block(values, starts, keys, cache):
    x, fixed, targets = values[:, :21], values[:, 21:25], values[:, 25:31]
    # Floors come as 21 more columns, so the digest below covers them and is unchanged without them.
    floors = values[:, 31:] if values.shape[1] > 31 else None
    path = None
    if cache is not None:
        digest = sha256(Path(ab90.__file__).read_bytes())
        digest.update(values.tobytes())
        digest.update(starts.tobytes())
        path = cache / (digest.hexdigest() + ".npy")
        if path.exists():
            y = np.load(path, allow_pickle=False)
            check(x, y, fixed, starts, floors)
            return y

    y = x.copy()
    for name, lo, hi in zip(keys, starts, [*starts[1:], len(x)]):
        if hi - lo > 1:
            y[lo:hi] = ab90.solve_square(name, x[lo:hi], fixed[lo:hi], targets[lo:hi],
                                         None if floors is None else floors[lo:hi])
    check(x, y, fixed, starts, floors)
    if path is not None:
        with replacing(path) as tmp:
            np.save(tmp, y, allow_pickle=False)
    return y


def reconcile(cells, fixed, anchors, *, workers, cache=None, floors=None):
    """Sort within each ARS/square by cell ID, return the original file order.

    Floors are in file order like all other inputs, one per cell and category. No count falls below its floor.
    """
    if cells[h._CELL].duplicated().any() or cells[[h._GROUP, h._CELL]].isna().any().any():
        raise ValueError("Missing or duplicate grid identifiers")
    known = cells[ARS].notna()
    if not cells.loc[known, ARS].str.fullmatch(r"[0-9]{12}").all():
        raise ValueError("Invalid ARS")
    x = cells[h._CATEGORIES].to_numpy(dtype=float)
    if (not np.isfinite(x).all() or x.min() < 0 or not np.isfinite(fixed).all()
            or fixed.min() < 0 or np.isinf(anchors).any() or (anchors < 0).any()):
        raise ValueError("Invalid v8 inputs")
    # The solver checks floors too, but it never sees a square with a single cell.
    if floors is not None and (floors.shape != x.shape or not ((floors >= 0) & (floors <= x + 1e-9)).all()):
        raise ValueError("Invalid household floors")
    # No geographical evidence to pool cells without ARS. Keep these exactly as in v8.
    out = x.copy()
    ordered = cells[_KEYS].reset_index(drop=True).loc[known.to_numpy()].sort_values(_KEYS)
    order = ordered.index.to_numpy()
    keys = ordered.drop_duplicates(_KEYS[:2])
    names = (keys[ARS] + "|" + keys[h._GROUP]).to_numpy()
    edges = np.r_[np.flatnonzero(~ordered.duplicated(_KEYS[:2])), len(order)]
    if not len(names):
        raise ValueError("No municipal keys")
    columns = [x, fixed, anchors] if floors is None else [x, fixed, anchors, floors]
    chunks = parallel.partition_contiguous(np.diff(edges), 1 + len(order) // 7000)
    if cache is not None:
        cache.mkdir(parents=True, exist_ok=True)
    log.info("%d square parts, %d cells without ARS, %d blocks, %d workers",
             len(names), len(x) - len(order), len(chunks), workers)
    with ProcessPoolExecutor(max_workers=workers, mp_context=parallel.mp_context()) as pool:
        jobs = {}
        for a, b in chunks:
            idx = order[edges[a]:edges[b]]
            values = np.column_stack([column[idx] for column in columns])
            task = pool.submit(_block, values, edges[a:b] - edges[a], names[a:b], cache)
            jobs[task] = idx
        for i, job in enumerate(as_completed(jobs), start=1):
            out[jobs[job]] = job.result()
            if i == 1 or i % 10 == 0 or i == len(jobs):
                log.info("%d/%d blocks checked", i, len(jobs))
    return out


def solve_grid(source, destatis_dir, workers, cache=None, *, protect=False):
    """Read only the required fields, keeping the 101 ages in memory one batch at a time.

    With protect, residents outside private households are no room for households, and a
    count the 100 m tables publish above zero keeps up to one household.
    """
    cols = [*_KEYS, RAW_POP, HH_RAW, h._POP, h.HH_ADJ_100, *h._CATEGORIES]
    grid = pq.ParquetFile(source)
    if protect:
        if OUTSIDE not in grid.schema_arrow.names:
            raise ValueError(f"{source}: missing column {OUTSIDE!r}")
        cols.append(OUTSIDE)
    cells = grid.read(columns=cols).to_pandas()
    fixed = np.empty((len(cells), 4))
    fixed[:, :2] = cells[[h._POP, h.HH_ADJ_100]]
    pos = 0
    for batch in grid.iter_batches(columns=[h._POP, *h._AGES], batch_size=65536):
        fixed[pos:pos + len(batch), 2:] = h._available(batch.to_pandas(), "AB90")
        pos += len(batch)
    if pos != len(cells):
        raise ValueError("Incomplete v8 age data")
    anchors = load_anchors(cells[[h._CELL, RAW_POP, HH_RAW]], destatis_dir)
    if not protect:
        log.info("%d cells, %d anchors", len(cells), np.isfinite(anchors).sum())
        return reconcile(cells, fixed, anchors, workers=workers, cache=cache)
    # Only the room for persons changes. The two age limits still count every resident.
    outside = cells[OUTSIDE].to_numpy(dtype=float)
    fixed[:, 0] = private_residents(fixed[:, 0], outside)
    published = load_published(cells[[h._CELL]], destatis_dir)
    floors = np.where(published, np.minimum(cells[h._CATEGORIES].to_numpy(dtype=float), 1.), 0.)
    log.info("%d cells, %d anchors, %d floors above zero, %d cells without an estimate of residents outside",
             len(cells), np.isfinite(anchors).sum(), (floors > 0).sum(), np.isnan(outside).sum())
    # A table whose cell IDs match nothing shows up here as a zero.
    starts = np.cumsum([0, *(len(spec.child_cat_cols) for spec in h._TOPICS[:-1])])
    counts = np.add.reduceat((floors > 0).sum(axis=0), starts)
    log.info("Floors above zero per table: %s", ", ".join(f"{s.name} {n}" for s, n in zip(h._TOPICS, counts)))
    return reconcile(cells, fixed, anchors, workers=workers, cache=cache, floors=floors)
