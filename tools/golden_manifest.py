#!/usr/bin/env python
"""Fingerprint the golden (reference) artifacts and detect any later change to them.

  golden_manifest.py create ROOT OUT.json REL [REL ...]   # sha256 + size + mtime_ns
  golden_manifest.py check  ROOT OUT.json [--full]        # quick: size+mtime; --full: sha256
  golden_manifest.py sha256sum OUT.json                    # print "<sha>  <rel>" lines

Verification runs must never write into the golden directories; run_branch.py calls the
quick check before and after every run, and a full check is done at the end.
"""
from __future__ import annotations

import argparse
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from compare_golden import sha256_file  # noqa: E402


def create(root: Path, rels: list[str]) -> dict:
    with ThreadPoolExecutor(max_workers=8) as ex:
        shas = list(ex.map(lambda r: sha256_file(root / r), rels))
    out = {}
    for rel, sha in zip(rels, shas):
        st = (root / rel).stat()
        out[rel] = {"sha256": sha, "size": st.st_size, "mtime_ns": st.st_mtime_ns}
    return {"root": str(root), "files": out}


def check(root: Path, manifest: dict, full: bool = False) -> list[str]:
    problems = []
    files = manifest["files"]
    for rel, meta in files.items():
        p = root / rel
        if not p.exists():
            problems.append(f"missing: {rel}")
            continue
        st = p.stat()
        if st.st_size != meta["size"] or st.st_mtime_ns != meta["mtime_ns"]:
            problems.append(f"changed (size/mtime): {rel}")
    if full:
        rels = list(files)
        with ThreadPoolExecutor(max_workers=8) as ex:
            shas = list(ex.map(lambda r: sha256_file(root / r) if (root / r).exists() else None, rels))
        for rel, sha in zip(rels, shas):
            if sha is not None and sha != files[rel]["sha256"]:
                problems.append(f"changed (sha256): {rel}")
    return problems


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("create")
    c.add_argument("root", type=Path)
    c.add_argument("out", type=Path)
    c.add_argument("rel", nargs="+")
    k = sub.add_parser("check")
    k.add_argument("root", type=Path)
    k.add_argument("manifest", type=Path)
    k.add_argument("--full", action="store_true")
    s = sub.add_parser("sha256sum")
    s.add_argument("manifest", type=Path)
    args = ap.parse_args(argv)

    if args.cmd == "create":
        m = create(args.root, args.rel)
        args.out.write_text(json.dumps(m, indent=1))
        print(f"wrote {args.out} ({len(m['files'])} files)")
        return 0
    if args.cmd == "check":
        problems = check(args.root, json.loads(args.manifest.read_text()), full=args.full)
        for p in problems:
            print(f"GOLDEN CHANGED: {p}")
        print("golden intact" if not problems else f"{len(problems)} problem(s)")
        return 1 if problems else 0
    m = json.loads(args.manifest.read_text())
    for rel, meta in m["files"].items():
        print(f"{meta['sha256']}  {rel}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
