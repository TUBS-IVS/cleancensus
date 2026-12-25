#!/usr/bin/env python
"""Create an isolated data root for running (part of) the pipeline from a branch worktree.

The root gets its own data/{inputs,work,outputs} and a config.toml that pins the external
reference files explicitly. The package-relative defaults (data/raw/... next to the
package) would otherwise resolve inside the worktree, where data/ is empty.

Nothing a candidate run writes may reach the reference root:

* data/raw is a real directory. raw/z22 is a private copy: the merge stage downloads
  missing z22 files there. The other raw sources are symlinked; no stage writes them.
* --link symlinks a reference artifact. It is refused for any path an enabled stage
  may write (its work files, their legacy aliases, outputs/), for files the runner
  always writes, and for paths the tool cannot attribute to a stage. Use --copy for
  those: a private copy.

  verify_root.py --root R --golden-data /path/to/reference/data \\
      --stages totals,ages \\
      --link work/01_merge_10km.parquet work/01_merge_1km.parquet work/01_merge_100m.parquet \\
      [--copy outputs/...] [--topics all] [--derived-tenure] [--derived-vacancy] \\
      [--version-tag v3_full] [--sanity skip]
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from cleancensus import names  # noqa: E402

PRODUCER_STAGES = (
    "merge", "totals", "ages", "gemeinde", "gender", "topics8", "aggs", "regiostar", "extend",
)
LEVELS = ("10km", "1km", "100m")

# Extra work files a stage writes besides names.work(stage, level).
_EXTRA_WORK = {"gender": ("backfilled_rows_log.csv",)}
# Stages that write data/outputs/ (extend writes the products; tenure and vacancy
# rewrite them in place).
_OUTPUT_WRITERS = ("extend", "derived_tenure", "derived_vacancy")
# Written by every run (pipeline timings, run manifest) or by its sanity checks.
_ALWAYS_WRITTEN = ("outputs/.stage_timings.json", "outputs/run_manifest_",
                   "outputs/person_household_conflicts_")


def _work_writer(rel: str) -> str | None:
    """The producer stage that writes work file ``rel`` (canonical name, a level or
    _SUBSET variant, or a legacy alias), or None if no stage is known to."""
    name = rel.split("/", 1)[1]
    for stage in PRODUCER_STAGES:
        try:
            canon = {names.work(stage)} | {names.work(stage, lvl) for lvl in LEVELS}
        except KeyError:          # stage without work files (extend writes outputs/)
            continue
        known = set(canon) | set(_EXTRA_WORK.get(stage, ()))
        for c in canon:
            known |= set(names.legacy_aliases(c))
            known.add(c.replace(".parquet", "_SUBSET.parquet"))
        if name in known:
            return stage
    return None


def _refuse_link(rel: str, enabled: dict[str, bool]) -> str | None:
    """Why ``rel`` must not be a symlink into the reference root, or None if safe."""
    copy = "use --copy for a private copy"
    if rel.startswith("raw/"):
        return f"{rel}: data/raw is built by this tool (raw/z22 private, sources linked)"
    if rel.startswith(_ALWAYS_WRITTEN):
        return f"{rel}: every run writes this file; {copy}"
    if rel.startswith("outputs/"):
        writers = [s for s in _OUTPUT_WRITERS if enabled.get(s)]
        if writers:
            return f"{rel}: enabled stage(s) {', '.join(writers)} write outputs/; {copy}"
        return None
    if rel.startswith("work/"):
        stage = _work_writer(rel)
        if stage is None:
            return f"{rel}: cannot tell which stage writes this work file; {copy}"
        if enabled.get(stage):
            return f"{rel}: enabled stage {stage} may write this file; {copy}"
        return None
    if rel.startswith("inputs/"):
        return None
    return f"{rel}: unknown location; {copy}"


def _build_raw(raw: Path, golden_raw: Path) -> None:
    """data/raw as a real directory: raw/z22 copied, every other source symlinked."""
    if raw.is_symlink():          # old layout: the whole raw/ linked to the reference
        raw.unlink()              # removes the link only, never its target
    raw.mkdir(parents=True, exist_ok=True)
    (raw / "z22").mkdir(exist_ok=True)
    for entry in sorted(golden_raw.iterdir()):
        dst = raw / entry.name
        if entry.name == "z22":
            shutil.copytree(entry, dst, dirs_exist_ok=True, symlinks=False)
        elif not (dst.exists() or dst.is_symlink()):
            dst.symlink_to(entry, target_is_directory=entry.is_dir())


def _toml_string(value) -> str:
    """TOML basic string. The escapes of JSON (backslash, quote) are valid there, too."""
    return json.dumps(str(value), ensure_ascii=False)


def build(args) -> Path:
    root = args.root.resolve()
    gd = args.golden_data.resolve()
    data = root / "data"

    stages = {s: False for s in PRODUCER_STAGES}
    for s in filter(None, args.stages.split(",")):
        if s not in stages:
            sys.exit(f"unknown stage {s!r}")
        stages[s] = True
    enabled = {**stages, "derived_tenure": args.derived_tenure,
               "derived_vacancy": args.derived_vacancy}

    refused = [why for rel in args.link if (why := _refuse_link(rel, enabled))]
    if refused:
        sys.exit("refusing --link (it would let the run write into the reference):\n  "
                 + "\n  ".join(refused))
    for rel in [*args.link, *args.copy]:
        if not (gd / rel).is_file():
            sys.exit(f"not a file in the reference root: {gd / rel}")

    for d in ("inputs", "work", "outputs"):
        (data / d).mkdir(parents=True, exist_ok=True)
    _build_raw(data / "raw", gd / "raw")

    for rel in args.link:
        dst = data / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        if dst.exists() or dst.is_symlink():
            dst.unlink()
        dst.symlink_to(gd / rel)
    for rel in args.copy:
        dst = data / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        if dst.exists() or dst.is_symlink():
            dst.unlink()
        shutil.copy2(gd / rel, dst)

    topics = '"all"' if args.topics == "all" else "[" + ", ".join(
        f'"{t}"' for t in args.topics.split(",")) + "]"
    raw_g = gd / "raw"
    lines = [
        "# generated by tools/verify_root.py",
        "[data]",
        'inputs_dir = "data/inputs"',
        'outputs_dir = "data/outputs"',
        f"version_tag = {_toml_string(args.version_tag)}",
        f"vg250_gpkg_path = {_toml_string(raw_g / 'vg250' / 'DE_VG250.gpkg')}",
        "gemeinde_age_csv_path = " + _toml_string(
            raw_g / "genesis" / "1000A-2027_bevoelkerung_alter_geschlecht_gemeinden.csv"),
        "regiostar_ref = " + _toml_string(
            raw_g / "regiostar" / "bbsr-referenz-gebietsstand-2022.xlsx"),
        "",
        "[harmonize]",
        f"topics = {topics}",
        f"derived_tenure = {str(args.derived_tenure).lower()}",
        f"derived_vacancy = {str(args.derived_vacancy).lower()}",
        "",
        "[scope]",
        'mode = "national"',
        "",
        "[run]",
        f'sanity = "{args.sanity}"',
        "write_manifest = false",
        "",
        "[stages]",
    ] + [f"{s} = {str(on).lower()}" for s, on in stages.items()] + [
        "",
        "[denoise]",
        "enabled = false",        # the reference files are without denoising
    ]
    cfg = root / "config.toml"
    cfg.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return cfg


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", type=Path, required=True)
    ap.add_argument("--golden-data", type=Path, required=True)
    ap.add_argument("--stages", default="")
    ap.add_argument("--link", nargs="*", default=[])
    ap.add_argument("--copy", nargs="*", default=[])
    ap.add_argument("--topics", default="all")
    ap.add_argument("--derived-tenure", action="store_true")
    ap.add_argument("--derived-vacancy", action="store_true")
    ap.add_argument("--version-tag", default="v3_full")
    ap.add_argument("--sanity", default="skip", choices=["fail", "warn", "skip"])
    args = ap.parse_args(argv)
    cfg = build(args)
    print(cfg)
    return 0


if __name__ == "__main__":
    sys.exit(main())
