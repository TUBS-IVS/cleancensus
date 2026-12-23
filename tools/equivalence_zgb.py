"""Equivalence gate: compare two cleancensus output files cell-exactly.

Usage:
  uv run python tools/equivalence_zgb.py --new <new.parquet> --ref <ref.parquet> \
      [--atol 1e-3] [--sort-key COLUMN]

Compares rows by position. Every grid ID column present in both files (100 m
and 1 km) must match row by row; --sort-key sorts both files first when their
row order differs. Every numeric column of the reference must exist in the new
file, be missing in exactly the same rows and agree within the absolute
tolerance. Extra columns in the new file are ignored, text columns are not
compared. Reports per-column max|d| and a final PASS/FAIL line; exit code 0 on
pass.
"""
from __future__ import annotations

import argparse
import sys

import numpy as np
import pandas as pd


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--new", required=True)
    ap.add_argument("--ref", required=True)
    ap.add_argument("--atol", type=float, default=1e-3)
    ap.add_argument(
        "--sort-key",
        default=None,
        help="Sort both frames by this column before positional comparison "
             "(use when row order may differ between new and ref).",
    )
    args = ap.parse_args()

    new = pd.read_parquet(args.new)
    ref = pd.read_parquet(args.ref)

    if len(new) != len(ref):
        print(f"FAIL: row count differs: new={len(new):,} ref={len(ref):,}")
        return 1

    if args.sort_key:
        key = args.sort_key
        if key not in new.columns:
            print(f"FAIL: --sort-key '{key}' not in new file columns")
            return 1
        if key not in ref.columns:
            print(f"FAIL: --sort-key '{key}' not in ref file columns")
            return 1
        print(f"[info] sorting both frames by '{key}' before comparison")
        new = new.sort_values(key).reset_index(drop=True)
        ref = ref.sort_values(key).reset_index(drop=True)
        # Verify alignment after sort
        if not (new[key].astype(str).values == ref[key].astype(str).values).all():
            print(f"FAIL: {key} values do not match after sort (different cell sets?)")
            return 1
    for key in ("GITTER_ID_100m", "GITTER_ID_1km"):
        if key in new.columns and key in ref.columns:
            if not (new[key].astype(str).values == ref[key].astype(str).values).all():
                print(f"FAIL: {key} differs by row (use --sort-key with the finest grid ID to sort)")
                return 1

    shared = [c for c in ref.columns if c in new.columns
              and pd.api.types.is_numeric_dtype(ref[c])
              and pd.api.types.is_numeric_dtype(new[c])]
    lost = [c for c in ref.columns if c not in new.columns
            or (pd.api.types.is_numeric_dtype(ref[c]) and c not in shared)]
    if lost:
        print(f"FAIL: {len(lost)} reference columns missing or no longer numeric in the new file: "
              f"{lost[:5]}{'...' if len(lost) > 5 else ''}")
        return 1
    if not shared:
        print("FAIL: no shared numeric columns to compare")
        return 1

    worst = 0.0
    fails = []
    for c in shared:
        a, b = (df[c].to_numpy(dtype=float, na_value=np.nan) for df in (new, ref))
        gaps = int((np.isnan(a) != np.isnan(b)).sum())
        both = ~np.isnan(a) & ~np.isnan(b) & (a != b)
        mx = float(np.abs(a[both] - b[both]).max(initial=0.0))
        worst = max(worst, mx)
        ok = mx <= args.atol and not gaps
        if not ok:
            fails.append((c, mx))
        print(f"[{'OK ' if ok else 'FAIL'}] {c}: max|d|={mx:.6g}"
              + (f", missing in only one file: {gaps:,} rows" if gaps else ""))

    print(f"\ncompared {len(shared)} columns over {len(new):,} rows | worst max|d|={worst:.6g}")
    if fails:
        print(f"FAIL: {len(fails)} columns exceed atol={args.atol} or differ in missing values")
        return 1
    print("PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
