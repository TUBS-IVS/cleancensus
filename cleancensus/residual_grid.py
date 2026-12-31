"""Apply the final IPF correction to a completed national AB90 grid."""
import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

from cleancensus.harmonization import (
    CONSISTENCY_ATOL, CONSISTENCY_RTOL, _balance_residuals, build_topic_specs_for_level,
)
from cleancensus.logsetup import get_logger
from cleancensus.stages import fit_metadata, read_fit
from cleancensus.topics import build_new_topic_specs

log = get_logger("residuals")
KEY = "GITTER_ID_1km"
TOLERANCE = dict(atol=CONSISTENCY_ATOL, rtol=CONSISTENCY_RTOL)


def independent_specs(cfg):
    specs = build_topic_specs_for_level("100m") + build_new_topic_specs("100m", names=cfg.topics)
    return [s for s in specs if s.balance_residuals]


def corrections(spec, groups, values, targets):
    """Return only rows of out-of-tolerance squares. Never pool orphan cells."""
    if (not targets.index.is_unique or not np.isfinite(targets.values).all()
            or not np.isfinite(values).all() or (values < 0).any() or (targets.values < 0).any()):
        raise ValueError(f"Invalid counts or duplicate squares for {spec.name}")
    sums = pd.DataFrame(values).groupby(groups, sort=False).sum()
    shared = sums.index.intersection(targets.index, sort=False)
    bad = ~np.isclose(sums.loc[shared].values, targets.loc[shared].values, **TOLERANCE).all(axis=1)
    ids = shared[bad]
    rows = np.flatnonzero(pd.Index(groups).isin(ids))
    changed = values[rows].copy()
    for pid, pos in pd.Series(groups[rows]).groupby(groups[rows], sort=False).indices.items():
        block = changed[pos]
        reference = targets.loc[pid].to_numpy(dtype=float)
        # v8.1 stored the fitted vectors at float32 precision. Absorb only
        # storage roundoff in the target mix, preserving each stored row sum.
        total, expected = block.sum(), reference.sum()
        if total <= 0 or expected <= 0 or not np.isclose(total, expected, **TOLERANCE):
            raise ValueError(f"Incompatible totals for {spec.name} in {pid}")
        _balance_residuals(block, reference * (total / expected), spec.name, pid)
        if not np.allclose(block.sum(axis=0), reference, **TOLERANCE):
            raise ValueError(f"Residual outside tolerance for {spec.name} in {pid}")
        changed[pos] = block
    if not np.allclose(changed.sum(axis=1), values[rows].sum(axis=1), rtol=0, atol=1e-8):
        raise ValueError(f"Changed a cell total for {spec.name}")
    log.info("%s: %d comparable squares, %d corrected, %d changed rows", spec.name,
             len(shared), len(ids), (changed != values[rows]).any(axis=1).sum())
    return rows, changed


def residual_edits(base):
    """(columns, rows, new values) of every independent topic, read one topic at a time."""
    src = pq.ParquetFile(base.out_100)
    groups = src.read(columns=[KEY]).column(KEY).to_numpy()
    edits = []
    for spec in independent_specs(base):
        parents = pd.read_parquet(base.out_1, columns=[KEY, *spec.parent_cat_cols]).set_index(KEY)
        values = src.read(columns=spec.child_cat_cols).to_pandas().to_numpy(dtype=float)
        rows, changed = corrections(spec, groups, values, parents)
        edits.append((spec.child_cat_cols, rows, changed))
        del values
    return edits


def apply_edits(arrays, schema, edits, offset):
    """Put the new values of the rows of one batch into its ``arrays``."""
    size = len(arrays[0])
    for columns, rows, changed in edits:
        a, b = rows.searchsorted([offset, offset + size])
        if a == b:
            continue
        for j, name in enumerate(columns):
            i = schema.get_field_index(name)
            data = arrays[i].to_numpy().copy()
            data[rows[a:b] - offset] = changed[a:b, j]
            arrays[i] = pa.array(data, type=schema.field(i).type)


def write_balanced_grid(base, target):
    """Stream the output with sparse replacements."""
    src, edits = pq.ParquetFile(base.out_100), residual_edits(base)
    meta = fit_metadata({**read_fit(base.out_100), "residual_reference": base.version_tag})
    schema = src.schema_arrow.with_metadata({**(src.schema_arrow.metadata or {}), **meta})
    offset = 0
    with pq.ParquetWriter(target, schema, compression="snappy") as writer:
        for batch in src.iter_batches(batch_size=131072):
            arrays = list(batch.columns)
            apply_edits(arrays, schema, edits, offset)
            writer.write_batch(pa.RecordBatch.from_arrays(arrays, schema=schema))
            offset += len(batch)
    if offset != src.metadata.num_rows:
        raise ValueError("Incomplete residual output")
