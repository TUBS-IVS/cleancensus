#!/usr/bin/env python
"""Run the cleancensus CLI from a specific worktree against a verification root.

Guarantees the code under test is the worktree's (the venv's editable install points at
the main checkout, and the `cleancensus` console script would import main's code):
the child process asserts `cleancensus.__file__` lies inside --worktree before running.

  run_branch.py --worktree W --config R/config.toml --log R/run.log \\
      [--workers N] [--python PY] [--golden-root G --golden-manifest M.json] [-- <cli args>]

Records wall time and peak RSS (largest process of the tree, not on Windows) and checks that the golden
artifacts were not modified (quick size+mtime check before and after).
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path

try:
    import resource
except ImportError:  # Windows
    resource = None

sys.path.insert(0, str(Path(__file__).resolve().parent))
from golden_manifest import check  # noqa: E402

# Interpreter for the child run: the one running this script (the project venv)
# unless --python names another.
VENV_PY = sys.executable

BOOTSTRAP = r"""
import sys, pathlib
wt = pathlib.Path(sys.argv[1]).resolve()
import cleancensus
pkg = pathlib.Path(cleancensus.__file__).resolve()
if wt not in pkg.parents:
    sys.exit(f"REFUSING TO RUN: imported cleancensus from {pkg}, expected inside {wt}")
print(f"[run_branch] cleancensus imported from {pkg.parent}", flush=True)
from cleancensus.cli import main
sys.exit(main(sys.argv[2:]))
"""


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--worktree", type=Path, required=True)
    ap.add_argument("--config", type=Path, required=True)
    ap.add_argument("--log", type=Path, required=True)
    ap.add_argument("--workers", type=int)
    ap.add_argument("--python", default=VENV_PY, help="interpreter for the run (default: this one)")
    ap.add_argument("--golden-root", type=Path)
    ap.add_argument("--golden-manifest", type=Path)
    ap.add_argument("cli_args", nargs="*")
    args = ap.parse_args(argv)

    wt = args.worktree.resolve()
    golden = None
    if args.golden_manifest:
        golden = json.loads(args.golden_manifest.read_text())
        problems = check(args.golden_root, golden)
        if problems:
            print("golden changed BEFORE run:", problems)
            return 2

    env = dict(os.environ)
    env["PYTHONPATH"] = str(wt)
    env["NO_COLOR"] = "1"
    if args.workers:
        env["CLEANCENSUS_MAX_WORKERS"] = str(args.workers)
    cmd = [args.python, "-c", BOOTSTRAP, str(wt), "--config", str(args.config), *args.cli_args]

    t0 = time.perf_counter()
    with open(args.log, "w") as logf:
        proc = subprocess.run(cmd, stdout=logf, stderr=subprocess.STDOUT, env=env, cwd=str(wt))
    wall = time.perf_counter() - t0

    summary = {
        "worktree": str(wt), "config": str(args.config), "returncode": proc.returncode,
        "wall_s": round(wall, 1), "workers_env": env.get("CLEANCENSUS_MAX_WORKERS"),
    }
    if resource is not None:
        maxrss_gb = resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss / 1024 / 1024
        summary["peak_rss_gb"] = round(maxrss_gb, 2)
    if golden is not None:
        problems = check(args.golden_root, golden)
        summary["golden_intact"] = not problems
        if problems:
            summary["golden_problems"] = problems
    print(json.dumps(summary, indent=1))
    return proc.returncode or (3 if golden is not None and not summary["golden_intact"] else 0)


if __name__ == "__main__":
    sys.exit(main())
