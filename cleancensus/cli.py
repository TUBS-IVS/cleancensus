"""Pipeline entry point: run all configured stages in order with one config.

Usage:
  uv run cleancensus --config config.toml
  uv run cleancensus --config config.toml --dry-run
  uv run cleancensus --config config.toml --force
  uv run cleancensus --config config.toml --from gender
  uv run cleancensus --config config.toml --gemeinde-controls
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from cleancensus import __version__, names, report
from cleancensus.atomic import replacing
from cleancensus.config import load_config
from cleancensus.logsetup import get_logger, setup_logging
from cleancensus.pipeline import check_extend_inputs, plan, run_pipeline

log = get_logger("cli")


def _git_sha() -> str:
    """Commit of the checkout this package runs from, "unknown" without one."""
    checkout = Path(__file__).resolve().parent.parent
    if not (checkout / ".git").exists():
        return "unknown"
    try:
        out = subprocess.run(["git", "-C", str(checkout), "rev-parse", "HEAD"], capture_output=True,
                             text=True, timeout=10, check=True)
        return out.stdout.strip()
    except Exception:
        return "unknown"


def _mtime(path) -> int | None:
    return path.stat().st_mtime_ns if path.exists() else None


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="cleancensus")
    ap.add_argument("--config", required=True, help="path to the TOML config")
    ap.add_argument("--dry-run", action="store_true",
                    help="print the resolved plan and exit")
    ap.add_argument("--force", action="store_true",
                    help="re-run enabled stages even if their output already exists")
    ap.add_argument("--from", dest="from_stage", default=None,
                    help="skip the stages before this one; from here on, stages whose output "
                         "is missing run (with --force: all of them)")
    ap.add_argument(
        "--gemeinde-controls",
        action="store_true",
        dest="gemeinde_controls",
        help=(
            "Parse Zensus Regionaltabellen (P2/P4) into Gemeinde-level control tables "
            "(Erwerbsstatus, Schulabschluss, berufl. Abschluss) and write parquets to "
            "outputs_dir/gemeinde_controls/. Also writes Kreis-level tables "
            "(kreis_erwerbsstatus, kreis_schulabschluss, kreis_berufl_abschluss) with "
            "few suppressed values. Runs immediately after config load; "
            "skips all pipeline stages. Source file: "
            "data/raw/regionaltabellen/Regionaltabelle_Bildung_Erwerbstaetigkeit.xlsx "
            "(or set regionaltabellen_xlsx in your config)."
        ),
    )
    ap.add_argument(
        "--fill",
        dest="fill",
        choices=["none", "harmonize"],
        help=(
            "Suppression handling for Gemeinde tables (requires --gemeinde-controls). "
            "none (default): keep NaN for suppressed cells. "
            "harmonize: fill only the suppressed values, from what the published values "
            "leave of the Kreis (population shares and IPF). "
            "Adds is_estimated bool column. "
            "Requires data/raw/regionaltabellen/Regionaltabelle_Bevoelkerung.xlsx."
        ),
    )
    ap.add_argument("-v", "--verbose", action="store_true",
                    help="verbose logging (DEBUG): per-cell diagnostics, every detail")
    ap.add_argument("-q", "--quiet", action="store_true",
                    help="quiet logging (WARNING): only warnings and errors")
    args = ap.parse_args(argv)
    if args.fill is not None and not args.gemeinde_controls:
        ap.error("--fill requires --gemeinde-controls")

    level = "DEBUG" if args.verbose else "WARNING" if args.quiet else "INFO"
    setup_logging(level)

    cfg = load_config(args.config)

    # --gemeinde-controls: parse Regionaltabellen and exit
    if args.gemeinde_controls:
        from cleancensus.gemeinde_controls import run_gemeinde_controls
        log.info("parsing Regionaltabelle_Bildung_Erwerbstaetigkeit.xlsx ...")
        run_gemeinde_controls(cfg, fill=args.fill or "none")
        log.info("gemeinde-controls done")
        return 0

    check_extend_inputs(cfg)
    steps = plan(cfg, force=args.force, from_stage=args.from_stage)

    report.print_banner(cfg, steps)
    log.info("topics : %s", ", ".join(cfg.topics))
    log.info("outputs: %s, %s  (dir: %s)", cfg.out_1.name, cfg.out_100.name, cfg.outputs_dir)
    for i, step in enumerate(steps, 1):
        log.info("  %2d. %-10s [%-13s] %s", i, step["name"], step["action"], step["desc"])
    if args.dry_run:
        return 0

    consistency = cfg.outputs_dir / names.consistency(cfg.version_tag, subset=cfg.mode == "subset")
    old_report = _mtime(consistency)
    started = datetime.now(timezone.utc).isoformat()
    t0 = time.perf_counter()
    timings, failures = run_pipeline(cfg, force=args.force, from_stage=args.from_stage)
    total_elapsed = time.perf_counter() - t0

    if cfg.write_manifest:
        denoise = {}
        if cfg.denoise.enabled:
            from cleancensus.denoise_stage import manifest_block
            denoise = {"denoise": manifest_block(cfg)}
        manifest = {
            "cleancensus_version": __version__,
            "git_sha": _git_sha(),
            "config_file": str(cfg.config_path),
            "config_resolved": {
                "version_tag": cfg.version_tag,
                **({"ab90_reference": cfg.ab90_reference} if cfg.ab90_reference else {}),
                "topics": cfg.topics,
                "derived_vacancy": cfg.derived_vacancy,
                "derived_tenure": cfg.derived_tenure,
                "two_level_topics": cfg.two_level_topics,
                "full_weight_dwelling_types": cfg.full_weight_dwelling_types,
                "building_types_from_dwellings": cfg.building_types_from_dwellings,
                "owner_quote_dash_as_zero": cfg.owner_quote_dash_as_zero,
                "vacancy_gaps_from_households": cfg.vacancy_gaps_from_households,
                "fine_age_groups": cfg.fine_age_groups,
                "fill_hidden_cells": cfg.fill_hidden_cells,
                "residents_outside_households": cfg.residents_outside_households,
                "shared_household_groups": cfg.shared_household_groups,
                "expected_owners": cfg.expected_owners,
                "consistency_report": cfg.consistency_report,
                "mode": cfg.mode,
                "ars_prefixes": cfg.ars_prefixes,
                "sanity": cfg.sanity,
                "stages": cfg.stages,
            } | denoise,
            "started_utc": started,
            "finished_utc": datetime.now(timezone.utc).isoformat(),
            "timings_seconds": timings,
            "sanity_failures": failures,
            "outputs": {
                p.name: p.stat().st_size
                for p in (cfg.out_1, cfg.out_100,
                          cfg.out_100.with_name(cfg.out_100.stem + "_SUBSET.parquet"),
                          cfg.outputs_dir / names.conflicts(
                              cfg.version_tag, subset=cfg.mode == "subset"),
                          consistency)
                # an older consistency report can still be there: switched off, or it was locked
                if p.exists() and not (p == consistency and _mtime(p) == old_report)
            },
        }
        mpath = cfg.outputs_dir / f"run_manifest_{cfg.version_tag}.json"
        with replacing(mpath) as tmp:
            tmp.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
        log.info("wrote manifest %s", mpath.name)

    existing_outputs = [p for p in (cfg.out_1, cfg.out_100) if p.exists()]
    report.print_summary(cfg, timings, failures, existing_outputs, total_elapsed)
    return 1 if (failures and cfg.sanity == "fail") else 0


if __name__ == "__main__":
    sys.exit(main())
