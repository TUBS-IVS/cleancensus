"""Pipeline stage ``denoise``: denoised values of the 21 target fields of every 100 m cell.

Reads the merged 100 m and 1 km tables (only the columns the estimate needs, as
float32), runs ``denoise_cells`` and writes three files to ``cfg.work_dir``:
the denoised values, the model and a JSON report.  Copies of the model and the
report go to ``cfg.outputs_dir`` under the version tag, so that a run can be
traced and repeated without learning.  The raw columns of all other tables are
untouched; later stages take the denoised values through
``apply_denoised``.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Sequence

import numpy as np
import pandas as pd
import pyarrow.parquet as pq

from . import names
from .denoise import (
    AVERAGE_FIELDS,
    COUNT_FIELDS,
    HOUSEHOLDS,
    POPULATION,
    TARGETS,
    LinearModel,
    Noise,
    column,
    denoise_cells,
)
from .ingest_totals import add_parent_ids_for_level
from .logsetup import get_logger

log = get_logger("denoise_stage")

_VALUES = names.work("denoise", "100m")
_MODEL = "09_denoise_model.npz"
_REPORT = "09_denoise_report.json"
_HOUSEHOLD_PREFIX = "Insgesamt_Haushalte_"
_TARGET_COLUMNS = tuple(column(t.base, "100m") for t in TARGETS)


def _needed_columns(level: str) -> list[str]:
    bases = [POPULATION] + [f.base for f in COUNT_FIELDS] + list(AVERAGE_FIELDS)
    return [column(b, level) for b in bases]


def _read(path: Path, id_column: str, level: str) -> pd.DataFrame:
    """The ID and the needed value columns of a merge file, values as float32."""
    schema = set(pq.ParquetFile(path).schema_arrow.names)
    wanted = [id_column] + _needed_columns(level)
    missing = [c for c in wanted if c not in schema]
    if missing:
        raise KeyError(f"{path.name}: missing column {missing[0]!r} ({len(missing)} missing)")
    with_parent = "GITTER_ID_1km" in schema and level == "100m"
    table = pq.read_table(path, columns=wanted + (["GITTER_ID_1km"] if with_parent else []))
    data = {}
    for name in table.column_names:
        col = table.column(name)
        if name.startswith("GITTER_ID"):
            data[name] = col.to_pandas().astype(str).str.strip()
        else:
            data[name] = col.to_numpy().astype(np.float32)
    del table
    frame = pd.DataFrame(data)
    if level == "100m" and not with_parent:
        frame = add_parent_ids_for_level(frame, level).drop(columns="GITTER_ID_10km")
    return frame


def run_denoise(cfg) -> None:
    d, work, outputs = cfg.denoise, cfg.work_dir, cfg.outputs_dir
    work.mkdir(parents=True, exist_ok=True)
    outputs.mkdir(parents=True, exist_ok=True)
    cells = _read(names.resolve(work, names.work("merge", "100m")), "GITTER_ID_100m", "100m")
    parents = _read(names.resolve(work, names.work("merge", "1km")), "GITTER_ID_1km", "1km")
    log.info(f"denoise: {len(cells):,} cells, {len(parents):,} km squares")

    # Load before anything is written: model_path may be the file this stage writes.
    model = LinearModel.load(d.model_path) if d.model_path is not None else None
    noise = Noise(sd=d.noise_sd, max_shift=d.noise_max_shift)
    result = denoise_cells(cells, parents, noise, learn_share=d.learn_share, seed=d.seed,
                           model=model)
    del cells, parents

    report = json.dumps(result.report | {"parameters": d.parameters()}, indent=1)
    model_copy = outputs / names.denoise_model(cfg.version_tag)
    report_copy = outputs / names.denoise_report(cfg.version_tag)

    # Write everything under temporary names and rename last.  The three files in work_dir
    # count for denoise_complete, so they come after the copies.
    tmp = {p: p.with_name(f"{p.name}.tmp") for p in
           (model_copy, report_copy, work / _VALUES, work / _MODEL, work / _REPORT)}
    result.values.to_parquet(tmp[work / _VALUES], index=False)
    for path in (model_copy, work / _MODEL):
        result.model.save(tmp[path])
    for path in (report_copy, work / _REPORT):
        tmp[path].write_text(report, encoding="utf-8")
    # In a rerun the old report would make a mix of old and new files count as complete.
    (work / _REPORT).unlink(missing_ok=True)
    for path, temporary in tmp.items():
        os.replace(temporary, path)
    log.info(f"wrote {_VALUES}, {_MODEL}, {_REPORT} to {work}; "
             f"{model_copy.name}, {report_copy.name} to {outputs}")


def denoise_complete(cfg) -> bool:
    return all((cfg.work_dir / n).exists() for n in (_VALUES, _MODEL, _REPORT))


def _recorded_parameters(cfg) -> dict:
    """The parameters the files in work_dir were made with; empty in reports of older runs."""
    report = json.loads((cfg.work_dir / _REPORT).read_text(encoding="utf-8"))
    return report.get("parameters", {})


def manifest_block(cfg) -> dict:
    """What the run manifest says about denoising: the parameters the files were made with.

    The config's values are added under a name of their own where they differ, or
    where the report does not tell what was used.
    """
    in_config = cfg.denoise.parameters()
    exists = (cfg.work_dir / _REPORT).exists()
    used = _recorded_parameters(cfg) if exists else {}
    if not used:
        reason = "names no parameters (older run)" if exists else "does not exist"
        return {"parameters_unknown": f"{_REPORT} {reason}", "config_values": in_config}
    return used if used == in_config else {**used, "config_values_not_used": in_config}


def warn_if_parameters_changed(cfg) -> None:
    """Warn that a finished stage is kept although its files come from other [denoise] values."""
    if not denoise_complete(cfg):
        return
    used = _recorded_parameters(cfg)
    changed = [f"{key} {used.get(key, 'not recorded')} -> {value}"
               for key, value in cfg.denoise.parameters().items()
               if used.get(key, "not recorded") != value]
    if changed:
        log.warning(f"denoise is skipped, but its files were made with other [denoise] values "
                    f"(file -> config): {', '.join(changed)}; run with --force to redo it and "
                    f"the stages after it")


def household_total_columns(frame: pd.DataFrame) -> list[str]:
    """The published 100 m household totals of all tables in ``frame``, not their ``_adj`` totals."""
    return [c for c in frame.columns
            if c.startswith(_HOUSEHOLD_PREFIX) and c.endswith("_100m-Gitter")]


def apply_denoised(frame: pd.DataFrame, cfg, columns: Sequence[str]) -> pd.DataFrame:
    """Copy of ``frame`` where ``columns`` hold the denoised values, matched by GITTER_ID_100m.

    Columns starting with ``Insgesamt_Haushalte_`` get the denoised household total.
    Index, row order, column order and dtypes of ``frame`` are kept, except that
    replaced integer columns become float64, because denoised values are fractions.
    """
    source = {}
    for c in columns:
        if c in _TARGET_COLUMNS:
            source[c] = c
        elif c.startswith(_HOUSEHOLD_PREFIX):
            source[c] = column(HOUSEHOLDS.base, "100m")
        else:
            raise KeyError(f"apply_denoised: {c!r} is not a denoised column")
    needed = sorted(set(source.values()))
    values = pd.read_parquet(cfg.work_dir / _VALUES, columns=["GITTER_ID_100m"] + needed)
    ids = pd.Index(values["GITTER_ID_100m"].astype(str).str.strip())
    if not ids.is_unique:
        raise ValueError(f"apply_denoised: {_VALUES} has duplicate GITTER_ID_100m")
    wanted = frame["GITTER_ID_100m"].astype(str).str.strip()
    at = ids.get_indexer(wanted)
    if (at < 0).any():
        raise KeyError(f"apply_denoised: {int((at < 0).sum())} GITTER_ID_100m not in the "
                       f"denoised values, first: {wanted[at < 0].iloc[0]!r}")
    out = frame.copy()
    for c, s in source.items():
        new = values[s].to_numpy()[at]
        is_float = c in out.columns and pd.api.types.is_float_dtype(out[c].dtype)
        out[c] = new.astype(out[c].dtype) if is_float else new
    log.info(f"denoised values in {len(source)} columns of {len(out):,} cells")
    return out
