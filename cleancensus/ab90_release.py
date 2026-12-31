"""Build the national AB90 and residual releases from verified reference files."""
from dataclasses import replace
import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
import time

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

from cleancensus import fine_ages, households as h, names, parallel
from cleancensus.ab90_grid import OUTSIDE, RULE_2022, V10_RULE, log, private_residents, solve_grid
from cleancensus.config import CLEANCENSUS_2022, REFERENCES, V8, V81, balances_residuals
from cleancensus.denoise_stage import kept_files
from cleancensus.sanity import run_sanity
from cleancensus.stages import fit_metadata, load_frame, read_fit
from cleancensus.topics import build_new_topic_specs


def protects(version_tag: str) -> bool:
    """Whether households fit the private residents and keep published counts. Only v8.1 has the old rule."""
    return version_tag != V81


def _national_controls(cfg):
    """Resolve the four original 10 km totals before writing a national grid."""
    if cfg.resolved_path_10.is_file():
        frame = load_frame(cfg.resolved_path_10)
    else:
        # Archived v8 releases need not retain the intermediate age tables.
        from cleancensus.destatis_csv import merge_destatis_tables
        frame = merge_destatis_tables("10km", cfg.destatis_raw_dir, max_workers=1)
    for spec in build_new_topic_specs("1km", names=cfg.topics):
        column = spec.child_row_total_col.replace("_1km-Gitter", "_10km-Gitter")
        if frame is None or column not in frame or not pd.to_numeric(frame[column]).sum() > 0:
            raise ValueError(f"Missing national 10 km control for {spec.name}")
    return frame


def _reference(cfg):
    """Refuse an incomplete reference or settings that would mislabel its values."""
    if cfg.version_tag not in REFERENCES or cfg.ab90_reference != REFERENCES[cfg.version_tag]:
        raise ValueError("Expected distinct, consecutive reference and output versions")
    base = replace(cfg, version_tag=cfg.ab90_reference, ab90_reference=REFERENCES.get(cfg.ab90_reference))
    path = base.outputs_dir / names.manifest(base.version_tag)
    if not path.is_file():
        raise FileNotFoundError(f"Missing completed {base.version_tag} reference including {path}")
    manifest = json.loads(path.read_text(encoding="utf-8"))
    settings = manifest["config_resolved"]
    if (manifest["sanity_failures"] != 0 or settings["version_tag"] != base.version_tag
            or settings.get("ab90_reference") != base.ab90_reference):
        raise ValueError("Invalid reference manifest")
    for key, value in settings.items():
        expected = base.denoise.parameters() if key == "denoise" else getattr(base, key)
        if value != expected:
            raise ValueError(f"Reference differs from configured {key}")
    for source in [base.out_100, base.out_1, base.outputs_dir / names.consistency(base.version_tag)]:
        if source.stat().st_size != manifest["outputs"][source.name]:
            raise ValueError(f"Reference size differs from manifest: {source}")
    if pq.read_metadata(base.out_100).num_rows != 3_148_482:
        raise ValueError("Expected the complete national grid")
    return base


def write_grid(source, target, values, *, private=False, ages=None, edits=(), fit=None):
    """Replace only the 21 fitted double columns. Preserve row order, types and other metadata.

    With private, the deficit counts only residents in private households, and the metadata names the rule.
    ``ages`` (cells, 101) also replace the ages and all columns that follow from them, ``edits`` the rows of
    ``residual_grid.residual_edits``. ``fit`` adds settings to the metadata.
    """
    from cleancensus.residual_grid import apply_edits

    src = pq.ParquetFile(source)
    if values.shape != (src.metadata.num_rows, len(h._CATEGORIES)):
        raise ValueError("AB90 result does not cover the source grid")
    if ages is not None and ages.shape != (src.metadata.num_rows, len(h._AGES)):
        raise ValueError("The new ages do not cover the source grid")
    rule = {"household_rule": "private_floors"} if private else {}
    meta = fit_metadata({**read_fit(source), "ab90_reference": V8, **rule, **(fit or {})})
    schema = src.schema_arrow.with_metadata({**(src.schema_arrow.metadata or {}), **meta})
    positions = [schema.get_field_index(name) for name in h._CATEGORIES]
    if any(i < 0 or schema[i].type != pa.float64() for i in positions):
        raise ValueError("Unexpected v8 household schema")
    offset = 0
    before = after = 0.
    with pq.ParquetWriter(target, schema, compression="snappy") as writer:
        for batch in src.iter_batches(batch_size=131072):
            arrays = list(batch.columns)
            segment = values[offset:offset + len(batch)]
            pop = batch.column(h._POP).to_numpy()
            if private:
                # A missing estimate is stored as null, which needs a copy to become NaN.
                pop = private_residents(pop, batch.column(OUTSIDE).to_numpy(zero_copy_only=False))
            need = sum(k * arrays[i].to_numpy() for k, i in enumerate(positions[:6], 1))
            old = np.maximum(need - pop, 0)
            new = np.maximum(segment[:, :6] @ h._k - pop, 0)
            if not np.all(new <= old + 1e-6):
                raise ValueError("AB90 increases a cell's minimum population deficit")
            before += old.sum()
            after += new.sum()
            for j, i in enumerate(positions):
                arrays[i] = pa.array(segment[:, j])
            if ages is not None:
                for name, column in fine_ages.age_columns(batch, ages[offset:offset + len(batch)]).items():
                    i = schema.get_field_index(name)
                    if i < 0:
                        raise ValueError(f"{source} has no column {name}")
                    arrays[i] = pa.array(column, type=schema.field(i).type)
            apply_edits(arrays, schema, edits, offset)
            writer.write_batch(pa.RecordBatch.from_arrays(arrays, schema=schema))
            offset += len(batch)
    if offset != len(values) or not after < before - 1e-6:
        raise ValueError("No complete improvement over v8")
    log.info("Minimum population deficit %.4f -> %.4f", before, after)


def check_reports(base, candidate):
    """Sanity logs some failures as warnings. Require comparable, complete reports."""
    def read(cfg):
        frame = pd.read_csv(cfg.outputs_dir / names.consistency(cfg.version_tag))
        return frame.set_index(["level", "topic", "rule"], verify_integrity=True).sort_index()

    old, new = read(base), read(candidate)
    if not new.index.equals(old.index) or not new.guaranteed.equals(old.guaranteed):
        raise ValueError("Different consistency checks for candidate and reference")
    # v8 already has discrepancies, including energy categories unrelated to AB90.
    # Compare like for like. Reject lost coverage or any new material discrepancy.
    previous, current = old.loc[old.guaranteed], new.loc[new.guaranteed]
    fields = ["checked", "at_least_one", "maximum"]
    if (new.status.eq("error").any() or current.empty
            or not np.isfinite(current[fields]).all().all()
            or not np.isfinite(previous[fields]).all().all()
            or not current.checked.equals(previous.checked)
            or (current.at_least_one > previous.at_least_one).any()
            or (current.maximum > previous.maximum + 1e-6).any()):
        raise ValueError("Required consistency checks failed")
    if balances_residuals(candidate.version_tag) or candidate.version_tag == CLEANCENSUS_2022:
        from cleancensus.residual_grid import independent_specs
        for spec in independent_specs(candidate):
            rules = current.loc[("1km", spec.name)]
            cats = rules[rules.index.str.startswith("child_category/")]
            if (len(cats) != len(spec.child_cat_cols) or not cats.status.eq("pass").all()
                    or not cats.violations.eq(0).all() or not (cats.checked > 0).all()):
                raise ValueError(f"Unresolved residuals for {spec.name}")
    if balances_residuals(candidate.version_tag):
        return
    key = ("100m", "Haushaltsgroesse", "minimum_persons_vs_population")
    if (new.loc[key, "checked"] != old.loc[key, "checked"]
            or not new.loc[key, "absolute_sum"] < old.loc[key, "absolute_sum"] - 1e-6):
        raise ValueError("No reduction in the saved household deficit")


def _write_2022(cfg, base, target, cache):
    """Ages, households and residual corrections of the version in one pass over the reference."""
    from cleancensus.residual_grid import residual_edits

    workers = parallel.default_workers()
    ages = fine_ages.refine_grid(base.out_100, cfg.destatis_raw_dir, workers)
    values = solve_grid(base.out_100, cfg.destatis_raw_dir, workers, cache=cache, protect=True, rule=RULE_2022, ages=ages)
    write_grid(base.out_100, target, values, private=True, ages=ages, edits=residual_edits(base), fit={
        "household_rule": "noise_anchors", "household_strength": RULE_2022.strength,
        "household_gap_tolerance": RULE_2022.gap_tolerance, "cell_ages": "fine_age_groups",
        "residual_reference": base.version_tag})


def build(cfg, *, force=False):
    """Stage both grids and reports before publishing, never write to the reference."""
    base = _reference(cfg)
    if not force and (cfg.out_100.exists() or cfg.out_1.exists()):
        raise FileExistsError(f"{cfg.version_tag} already exists. Use --force to rebuild only this version")
    start = time.monotonic()
    controls = _national_controls(base)
    with TemporaryDirectory(dir=cfg.outputs_dir, prefix="ab90-") as directory:
        staged = replace(cfg, outputs_dir=Path(directory))
        cache = None if force else cfg.work_dir / "ab90"
        if cfg.version_tag == CLEANCENSUS_2022:
            _write_2022(cfg, base, staged.out_100, cache)
        elif balances_residuals(cfg.version_tag):
            from cleancensus.residual_grid import write_balanced_grid
            write_balanced_grid(base, staged.out_100)
        else:
            values = solve_grid(base.out_100, cfg.destatis_raw_dir, parallel.default_workers(),
                                cache=cache, protect=protects(cfg.version_tag), rule=V10_RULE)
            write_grid(base.out_100, staged.out_100, values, private=protects(cfg.version_tag))
            del values
        shutil.copyfile(base.out_1, staged.out_1)
        for src, dst in zip(kept_files(base), kept_files(staged)):
            shutil.copyfile(src, dst)
        middle = time.monotonic()
        if run_sanity(staged, national_controls=controls):
            raise ValueError("AB90 sanity checks failed")
        check_reports(base, staged)
        for path in [*kept_files(staged), staged.outputs_dir / names.consistency(cfg.version_tag),
                     staged.outputs_dir / names.conflicts(cfg.version_tag), staged.out_1, staged.out_100]:
            path.replace(cfg.outputs_dir / path.name)
    step = "residuals" if balances_residuals(cfg.version_tag) else "ab90"
    return {step: middle - start, "sanity": time.monotonic() - middle}
