#!/usr/bin/env python
"""Compare pipeline artifacts produced by a branch against the golden (reference) run.

Levels:
  L1 file : sha256 of the candidate file == golden sha256  (required)
  L2 data : on L1 failure, diagnose at the data level: Arrow schema incl. metadata, row
            count, and every column bitwise (floats as raw bits, null masks separately).
            L2 explains *why* L1 failed; it is never silently accepted.

Usage:
  compare_golden.py --golden-root G --candidate-root C [--manifest M] REL [REL ...]

REL are paths relative to both roots (e.g. work/03_ages_100m.parquet). With --manifest
(a `sha256sum`-style file: "<sha>  <rel>"), golden hashes come from the manifest instead
of re-reading the golden files. Exit code 0 only if every file passes L1.
"""
from __future__ import annotations

import argparse
import hashlib
import sys
from pathlib import Path

import numpy as np


def sha256_file(path: Path, bufsize: int = 16 << 20) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(bufsize):
            h.update(chunk)
    return h.hexdigest()


def read_manifest(path: Path) -> dict[str, str]:
    out = {}
    for line in Path(path).read_text().splitlines():
        if line.strip():
            sha, rel = line.split(None, 1)
            out[rel.strip()] = sha
    return out


def _bits(arr) -> tuple[np.ndarray, np.ndarray]:
    """(values-as-bytes, null-mask) of a fixed-width Arrow array."""
    import pyarrow as pa
    import pyarrow.compute as pc

    nulls = np.asarray(pc.is_null(arr).to_numpy(zero_copy_only=False), dtype=bool)
    if pa.types.is_boolean(arr.type):
        vals = np.asarray(arr.fill_null(False).to_numpy(zero_copy_only=False), dtype=np.uint8)
        return vals, nulls
    np_vals = arr.to_numpy(zero_copy_only=False)
    vals = np.ascontiguousarray(np_vals).view(np.uint8).reshape(len(arr), -1)
    return vals, nulls


def l2_compare(golden: Path, cand: Path) -> tuple[bool, str]:
    """Data-level comparison of two parquet files. Returns (equal, explanation)."""
    import pyarrow as pa
    import pyarrow.parquet as pq

    pg, pc_ = pq.ParquetFile(golden), pq.ParquetFile(cand)
    sg, sc = pg.schema_arrow, pc_.schema_arrow
    notes = []
    if sg.names != sc.names:
        missing = [n for n in sg.names if n not in sc.names]
        extra = [n for n in sc.names if n not in sg.names]
        return False, f"column names differ: missing={missing[:5]} extra={extra[:5]} (order or set)"
    if not sg.equals(sc, check_metadata=False):
        diffs = [(f.name, str(f.type), str(g.type)) for f, g in zip(sg, sc) if not f.equals(g)]
        return False, f"field types/nullability differ: {diffs[:5]}"
    if not sg.equals(sc, check_metadata=True):
        notes.append("schema metadata differs")
    if pg.metadata.num_rows != pc_.metadata.num_rows:
        return False, f"row count {pg.metadata.num_rows} != {pc_.metadata.num_rows}"
    if pg.metadata.num_row_groups != pc_.metadata.num_row_groups:
        notes.append(
            f"row-group layout differs ({pg.metadata.num_row_groups} vs {pc_.metadata.num_row_groups})"
        )
    for name in sg.names:
        a = pg.read(columns=[name]).column(0).combine_chunks()
        b = pc_.read(columns=[name]).column(0).combine_chunks()
        t = a.type
        fixed = pa.types.is_integer(t) or pa.types.is_floating(t) or pa.types.is_boolean(t) \
            or pa.types.is_temporal(t)
        if fixed:
            va, na = _bits(a)
            vb, nb = _bits(b)
            if not np.array_equal(na, nb):
                i = int(np.flatnonzero(na != nb)[0])
                return False, f"column {name!r}: null mask differs first at row {i}"
            neq = np.any(va != vb, axis=1) if va.ndim == 2 else (va != vb)
            neq &= ~na
            if neq.any():
                i = int(np.flatnonzero(neq)[0])
                x, y = a[i].as_py(), b[i].as_py()
                extra = ""
                if pa.types.is_floating(t):
                    fa = a.to_numpy(zero_copy_only=False).astype(np.float64)
                    fb = b.to_numpy(zero_copy_only=False).astype(np.float64)
                    with np.errstate(invalid="ignore"):
                        extra = f", max|d|={np.nanmax(np.abs(fa - fb)):.3e}"
                return False, (
                    f"column {name!r}: {int(neq.sum())} value(s) differ bitwise; "
                    f"first row {i}: {x!r} vs {y!r}{extra}"
                )
        elif not a.equals(b):
            return False, f"column {name!r} ({t}) differs"
    if notes:
        return True, "data identical; " + "; ".join(notes)
    return True, "data identical (difference is in file encoding only)"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--golden-root", type=Path, required=True)
    ap.add_argument("--candidate-root", type=Path, required=True)
    ap.add_argument("--manifest", type=Path)
    ap.add_argument("rel", nargs="+")
    args = ap.parse_args(argv)

    manifest = read_manifest(args.manifest) if args.manifest else {}
    all_l1 = True
    for rel in args.rel:
        cand = args.candidate_root / rel
        gold = args.golden_root / rel
        if not cand.exists():
            print(f"FAIL  {rel}: candidate missing ({cand})")
            all_l1 = False
            continue
        sha_g = manifest.get(rel) or sha256_file(gold)
        sha_c = sha256_file(cand)
        if sha_g == sha_c:
            print(f"L1 PASS  {rel}  sha256={sha_c[:16]}…")
            continue
        all_l1 = False
        ok, why = l2_compare(gold, cand)
        status = "L1 FAIL / L2 PASS" if ok else "L1 FAIL / L2 FAIL"
        print(f"{status}  {rel}: {why}")
    return 0 if all_l1 else 1


if __name__ == "__main__":
    sys.exit(main())
