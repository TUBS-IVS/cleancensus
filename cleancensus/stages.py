"""Config-driven stage functions: stage_a (10km -> 1km) and stage_b (1km -> 100m).

Port of extend_topics.py, parameterized by Config instead of module constants.
The archived v8 profile retains the original final rake.
"""
from __future__ import annotations

import json
import sys
from dataclasses import replace

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

from cleancensus import hidden_cells, residents_outside
from cleancensus.atomic import replacing
from cleancensus.building_types import check_dwellings, dwelling_columns, fill_from_dwellings, total_column
from cleancensus.config import DenoiseConfig, V8
from cleancensus.denoise_stage import apply_denoised, household_total_columns
from cleancensus.harmonization import (
    normalize_parent_categories_for_specs,
    apply_adj_for_all_topics,
    impute_orphan_rows_100m,
)
from cleancensus.hierarchy import downscale_topics, fitting_specs
from cleancensus.logsetup import get_logger
from cleancensus.plausibility import HH_RAW, POP, UNPUBLISHED, household_count_unpublished
from cleancensus.progress import progress_iter
from cleancensus.shared_groups import FAMILY, check_living_columns, impute_orphans, living_columns
from cleancensus.shared_groups import downscale_topics as downscale_shared
from cleancensus.topics import build_new_topic_specs

log = get_logger("extend")

# Metadata key of the output files: the settings their values were fitted with, as JSON.
FIT_KEY = b"cleancensus_fit"
# Settings whose absence tells nothing: files from before they were stored had topics and a region, too.
UNKNOWN_IF_MISSING = ("topics", "ars_prefixes")


def extend_fit(cfg, level: str) -> dict:
    """The settings that change the values of an extend stage, as stored in its output file ("1km" or "100m").

    ``fine_age_groups`` is the switch if the ages come from a work file, also from a cached one:
    ``plan`` lets no file of the other fit through. In a prepared input nobody knows how they were
    fitted. Then it is None, because a missing entry stands for the former fit.
    ``residents_outside_households`` only exists at 100 m: None at 1 km.
    ``ars_prefixes``: the districts of the 100 m file, empty for Germany. The 1 km file always covers Germany.
    """
    from_work_files = cfg.stages.get("topics8" if level == "1km" else "regiostar", False)
    region = {"ars_prefixes": sorted(set(cfg.ars_prefixes))} if level == "100m" else {}
    return {"two_level_topics": cfg.two_level_topics,
            "full_weight_dwelling_types": cfg.full_weight_dwelling_types,
            "building_types_from_dwellings": cfg.building_types_from_dwellings,
            "fill_hidden_cells": cfg.fill_hidden_cells,
            "shared_household_groups": cfg.shared_household_groups,
            "residents_outside_households": cfg.residents_outside_households if level == "100m" else None,
            "fine_age_groups": cfg.fine_age_groups if from_work_files else None,
            "topics": sorted(set(cfg.topics)), **region}


def read_fit(path) -> dict:
    """The settings stored in an output file. A setting that is missing stands for the former fit
    (``false``): the file was written before the setting existed. None: the fit is not known.
    For ``UNKNOWN_IF_MISSING`` a missing entry means that the file does not tell."""
    return json.loads((pq.read_schema(path).metadata or {}).get(FIT_KEY, b"{}"))


def missing_columns(cfg, needed: dict, starts: tuple[str, ...], adds: set[str]) -> list[str]:
    """What the checks of tenure or vacancy lack: one text per output file, with the command that adds it.

    ``needed``: {file: columns}. ``adds``: the columns that the stage itself writes. If nothing else is
    missing, the command starts at the first of ``starts`` that ``plan`` accepts, otherwise at extend."""
    gaps = {path: [c for c in columns if c not in pq.read_schema(path).names] for path, columns in needed.items()}
    gaps = {path: columns for path, columns in gaps.items() if columns}
    if not gaps:
        return []
    from cleancensus.pipeline import command_from
    own = set().union(*gaps.values()) <= adds
    command = command_from(cfg, *(starts if own else ()), "extend")
    return [f"{path} lacks {', '.join(columns)}. {command}" for path, columns in gaps.items()]


def fit_metadata(fit: dict) -> dict:
    """Schema metadata that stores ``fit``. A stage that rewrites a file passes on what
    ``read_fit`` gives, with its own settings added."""
    return {FIT_KEY: json.dumps(fit).encode()}


def write_frame(df: pd.DataFrame, path, fit: dict) -> None:
    """``df.to_parquet(path, index=False)`` with the settings of the fit in the metadata, complete or not at all."""
    table = pa.Table.from_pandas(df, preserve_index=False)
    table = table.replace_schema_metadata({**(table.schema.metadata or {}), **fit_metadata(fit)})
    with replacing(path) as tmp:
        pq.write_table(table, tmp, compression="snappy")

DOWNSCALE_KW = dict(
    inner_passes=10,
    outer_iters=2,
    rake_max_iter=1000,
    validate_row_tol=2e-4,
    verbose=False,
)


def ensure_no_dup_columns(path):
    """Return a parquet path guaranteed free of duplicate column names.

    pyarrow's dataset reader raises ``ArrowInvalid: Can't unify schema with
    duplicate field names``. An upstream stage written by older code can leave a
    duplicate column (e.g. M_TOTAL/F_TOTAL appended twice). If ``path`` has
    duplicates, stream a deduplicated copy (keep the first occurrence of each
    name) next to it and return that; otherwise return ``path`` unchanged.
    """
    from collections import Counter
    from pathlib import Path

    import pyarrow as pa
    import pyarrow.parquet as pq

    path = Path(path)
    pf = pq.ParquetFile(path)
    names = pf.schema_arrow.names
    dups = [n for n, c in Counter(names).items() if c > 1]
    if not dups:
        return path

    keep_idx, seen = [], set()
    for i, n in enumerate(names):
        if n not in seen:
            seen.add(n)
            keep_idx.append(i)
    out = path.with_name(path.stem + ".deduped.parquet")
    log.info(f"source has duplicate columns {dups}; "
             f"writing deduplicated copy -> {out.name}")
    writer = None
    for batch in pf.iter_batches(batch_size=1_000_000):
        tbl = pa.Table.from_batches([batch]).select(keep_idx)
        if writer is None:
            writer = pq.ParquetWriter(out, tbl.schema, compression="snappy")
        writer.write_table(tbl)
    if writer is not None:
        writer.close()
    return out


def load_frame(path) -> "pd.DataFrame":
    """Load a DataFrame from path, dispatching on file suffix.

    Supports .parquet (pd.read_parquet) and .pickle / .pkl (pd.read_pickle).
    Raises ValueError for unrecognised suffixes.
    """
    from pathlib import Path
    p = Path(path)
    suffix = p.suffix.lower()
    if suffix == ".parquet":
        return pd.read_parquet(p)
    if suffix in (".pickle", ".pkl"):
        return pd.read_pickle(p)
    raise ValueError(f"load_frame: unrecognised file suffix {suffix!r} for {p}")


def build_subset_parents(cfg) -> "set[str] | None":
    """Return the set of GITTER_ID_1km parent ids for the configured ARS prefixes.

    Returns None for mode='national' (no filtering needed).
    For mode='subset', reads the 100m file and builds ARS-5 codes from
    Land (zfill 2) + Regierungsbezirk (zfill 1) + Kreis (zfill 2).
    """
    if cfg.mode == "national":
        return None

    df = pd.read_parquet(
        cfg.resolved_path_100,
        columns=["GITTER_ID_1km", "Kreis", "Land", "Regierungsbezirk"],
    )
    ars5 = (
        df["Land"].astype("Int64").astype(str).str.zfill(2)
        + df["Regierungsbezirk"].astype("Int64").astype(str).str.zfill(1)
        + df["Kreis"].astype("Int64").astype(str).str.zfill(2)
    )
    keep = ars5.isin(set(cfg.ars_prefixes))
    parents = set(df.loc[keep, "GITTER_ID_1km"].astype(str).str.strip().unique())
    log.info(f"ARS prefixes={cfg.ars_prefixes} -> {len(parents):,} parent 1km cells")
    return parents


def _topic_specs(cfg, level: str):
    return build_new_topic_specs(level, names=cfg.topics, full_weight_dwelling_types=cfg.full_weight_dwelling_types,
                                 building_types_from_dwellings=cfg.building_types_from_dwellings)


def _fills_building_types(cfg) -> bool:
    return cfg.building_types_from_dwellings and "Geb_Gebaeudetyp" in cfg.topics


def _fills_hidden_cells(cfg, specs) -> bool:
    return cfg.fill_hidden_cells and bool(hidden_cells.fillable(specs))


def _shares_groups(cfg) -> bool:
    return cfg.shared_household_groups and FAMILY in cfg.topics


def run_stage_a(cfg) -> None:
    """Port of stage_a: downscale 10km -> 1km, writes cfg.out_1.

    The published totals of the output stay, also where a rule fills them for the fit.
    """
    specs = _topic_specs(cfg, "1km")
    log.info(f"{len(specs)} topics: {[s.name for s in specs]}")
    if not specs:
        sys.exit("[stage_a] no specs matched topics; aborting")

    df10 = load_frame(cfg.resolved_path_10).reset_index(drop=False)
    df1 = load_frame(cfg.resolved_path_1)
    for df in (df10, df1):
        df.replace([np.inf, -np.inf], np.nan, inplace=True)
        df.fillna(0, inplace=True)
    df10["GITTER_ID_10km"] = df10["GITTER_ID_10km"].astype(str).str.strip()
    df1["GITTER_ID_10km"] = df1["GITTER_ID_10km"].astype(str).str.strip()
    df1["GITTER_ID_1km"] = df1["GITTER_ID_1km"].astype(str).str.strip()

    fills, shares = _fills_hidden_cells(cfg, specs), _shares_groups(cfg)
    if fills:
        hidden_cells.check_columns(df1.columns, "1km", cfg.resolved_path_1, specs)
    if shares:
        check_living_columns(df1.columns, "1km", cfg.resolved_path_1)
    if _fills_building_types(cfg):
        check_dwellings(df1.columns, "1km", cfg.resolved_path_1)
        published_total = df1[total_column("1km")].copy()
        filled = fill_from_dwellings(df1, "1km")
        df1[filled.columns] = filled
    if fills:
        # After the building types: published dwellings say more about the buildings than the residents do.
        published = hidden_cells.published_totals(df1, specs)
        specs = hidden_cells.fill_in_place(df1, "1km", specs, hidden_cells.hidden_rows(df1, "1km"))

    normalize_parent_categories_for_specs(
        parent_df=df10, specs=fitting_specs(specs, two_level=cfg.two_level_topics),
        child_level="1km", verbose=True,
    )
    specs = apply_adj_for_all_topics(
        parent_df=df10,
        child_df=df1,
        parent_id_col="GITTER_ID_10km",
        child_parent_id_col="GITTER_ID_10km",
        specs=specs,
        verbose=True,
    )

    # Topics are independent (downscale_topics_parallel asserts that no topic reads a
    # column another one writes), so running them together and applying the results in
    # spec order equals the former one-topic-at-a-time loop.
    fit = downscale_shared if shares else downscale_topics
    results = fit(
        parent_df=df10,
        child_df=df1,
        parent_id_col="GITTER_ID_10km",
        child_parent_id_col="GITTER_ID_10km",
        specs=specs,
        two_level=cfg.two_level_topics,
        label="stage_a/topics-1km",
        **DOWNSCALE_KW,
    )
    for spec in specs:
        res = results[spec.name]
        for c in spec.child_cat_cols:
            df1[c] = res[c].values.astype(np.float32)
    if fills:
        hidden_cells.restore_published(df1, specs, published)
    if _fills_building_types(cfg):
        df1[total_column("1km")] = published_total  # only the _adj total is an estimate

    cfg.outputs_dir.mkdir(parents=True, exist_ok=True)
    write_frame(df1, cfg.out_1, extend_fit(cfg, "1km"))
    log.info(f"wrote {cfg.out_1} cols={len(df1.columns)}")


def run_stage_b(cfg) -> None:
    """Port of stage_b: downscale 1km -> 100m, writes cfg.out_100 (or _SUBSET).

    Both files carry the flag for unpublished household counts (plausibility.py).
    For national mode: streams from cfg.resolved_path_100 and writes cfg.out_100.
    For subset mode: filters in-memory and writes cfg.out_100.with_name(..._SUBSET.parquet).

    With [denoise] enabled the IPF uses the denoised household total for every household
    table. The raw totals of the output stay raw.
    Cells without a square are not filled, but share the household groups.
    """
    import pyarrow.dataset as ds

    specs = _topic_specs(cfg, "100m")
    if getattr(cfg, "version_tag", None) == V8:
        specs = [replace(s, balance_residuals=False) for s in specs]
    log.info(f"{len(specs)} topics: {[s.name for s in specs]}")
    if not specs:
        sys.exit("[stage_b] no specs matched topics; aborting")

    df1 = pd.read_parquet(cfg.out_1)
    df1["GITTER_ID_1km"] = df1["GITTER_ID_1km"].astype(str).str.strip()

    needed = {"GITTER_ID_1km", "is_orphan", HH_RAW, POP}
    for spec in specs:
        needed.add(spec.child_row_total_col)
        needed.update(spec.child_cat_cols)
    denoised = getattr(cfg, "denoise", DenoiseConfig()).enabled
    if denoised:
        needed.add("GITTER_ID_100m")
    read_not_written = []       # read for a rule, deleted before the output is built
    fills, shares = _fills_hidden_cells(cfg, specs), _shares_groups(cfg)
    if _fills_building_types(cfg):
        check_dwellings(pq.read_schema(cfg.resolved_path_100).names, "100m", cfg.resolved_path_100)
        read_not_written = [c for c in dwelling_columns("100m") if c not in needed]
    if fills:
        hidden_cells.check_columns(pq.read_schema(cfg.resolved_path_100).names, "100m", cfg.resolved_path_100, specs)
        read_not_written.append(hidden_cells.residents_column("100m"))
    if cfg.residents_outside_households:
        residents_outside.check_columns(pq.read_schema(cfg.resolved_path_100).names, cfg.resolved_path_100)
        read_not_written.extend(c for c in residents_outside.NEEDED if c not in needed and c not in read_not_written)
    needed.update(read_not_written)
    if shares:
        check_living_columns(pq.read_schema(cfg.resolved_path_100).names, "100m", cfg.resolved_path_100)
        needed.update(living_columns("100m"))
    df100_min = (
        pd.read_parquet(cfg.resolved_path_100, columns=sorted(needed))
        .reset_index(drop=True)
    )
    df100_min.replace([np.inf, -np.inf], np.nan, inplace=True)
    df100_min.fillna(0, inplace=True)
    for c in df100_min.columns:
        if pd.api.types.is_float_dtype(df100_min[c]):
            df100_min[c] = df100_min[c].astype(np.float32)
    df100_min["GITTER_ID_1km"] = df100_min["GITTER_ID_1km"].astype(str).str.strip()
    df100_min["is_orphan"] = df100_min["is_orphan"].astype(bool)

    df100_min[UNPUBLISHED] = household_count_unpublished(df100_min)

    # Subset filter: build parent set and restrict both frames
    parents = build_subset_parents(cfg)
    if parents is not None:
        df1 = df1[df1["GITTER_ID_1km"].isin(parents)].copy()
        df100_min = df100_min[df100_min["GITTER_ID_1km"].isin(parents)].copy()
        df100_min.reset_index(drop=True, inplace=True)
        log.info(f"subset: {len(df1)} parents, {len(df100_min)} cells")
    log.info(f"cells with residents but no published household count: "
             f"{int(df100_min[UNPUBLISHED].sum()):,} "
             f"({df100_min.loc[df100_min[UNPUBLISHED], POP].sum():,.0f} persons)")

    # orphan: the flag already exists; recompute defensively (OR them)
    p_1km = set(df1["GITTER_ID_1km"].unique())
    df100_min["is_orphan"] = df100_min["is_orphan"] | ~df100_min["GITTER_ID_1km"].isin(p_1km)
    df100_ok = df100_min.loc[~df100_min["is_orphan"]].copy()
    df1_ok = df1.loc[df1["GITTER_ID_1km"].isin(df100_ok["GITTER_ID_1km"])].copy()

    if df100_ok.empty:
        sys.exit("[stage_b] no non-orphan cells matched; aborting")

    if fills:
        hidden = hidden_cells.hidden_rows(df100_ok, "100m")  # by the published households, so before denoising
    if denoised:
        # Only df100_ok, the input of the IPF. df100_min keeps the raw totals, which fill
        # the orphans and are written in subset mode, and the columns of a run without
        # denoising.
        df100_ok = apply_denoised(df100_ok, cfg, household_total_columns(df100_ok))
        df100_min = df100_min.drop(columns="GITTER_ID_100m")
    if _fills_building_types(cfg):
        # Also only df100_ok: rows without a square and the published total of the output stay.
        filled = fill_from_dwellings(df100_ok, "100m")
        df100_ok[filled.columns] = filled
    if fills:
        specs = hidden_cells.fill_in_place(df100_ok, "100m", specs, hidden)
    if cfg.residents_outside_households:     # the cells of the file, from the numbers as published
        df100_min[residents_outside.COLUMN] = residents_outside.residents_outside_households(df100_min)
    for c in read_not_written:
        del df100_min[c]        # drop would copy the frame

    specs = apply_adj_for_all_topics(
        parent_df=df1_ok,
        child_df=df100_ok,
        parent_id_col="GITTER_ID_1km",
        child_parent_id_col="GITTER_ID_1km",
        specs=specs,
        verbose=True,
    )
    adj_total_cols = [s.child_row_total_col for s in specs]
    # Single concat instead of one insert per topic (avoids DataFrame fragmentation).
    # reindex leaves orphan rows NaN, same as the per-column .loc assignment did;
    # the orphan raw-fill below overwrites every one of them.
    adj_batch = pd.DataFrame(
        {col: df100_ok[col].astype(np.float32).values for col in adj_total_cols},
        index=df100_ok.index,
    ).reindex(df100_min.index)
    df100_min = pd.concat([df100_min, adj_batch], axis=1)

    log.info(f"downscaling {len(specs)} topics (parallel workers) ...")
    fit = downscale_shared if shares else downscale_topics
    results = fit(
        parent_df=df1_ok,
        child_df=df100_ok,
        parent_id_col="GITTER_ID_1km",
        child_parent_id_col="GITTER_ID_1km",
        specs=specs,
        two_level=cfg.two_level_topics,
        **DOWNSCALE_KW,
    )
    for spec in specs:
        res = results[spec.name]
        for c in spec.child_cat_cols:
            df100_min.loc[df100_ok.index, c] = res[c].values.astype(np.float32)

    # Orphan raw-fill: _adj totals stay at raw Insgesamt value; fill before imputing
    for spec in specs:
        raw_tot = spec.child_row_total_col[: -len("_adj")]
        mask = df100_min["is_orphan"]
        df100_min.loc[mask, spec.child_row_total_col] = df100_min.loc[mask, raw_tot].values
    if shares:
        impute_orphans(df100_min, specs=specs, two_level=cfg.two_level_topics)
        for c in living_columns("100m"):
            del df100_min[c]    # read for the family type only
    else:
        impute_orphan_rows_100m(
            df=df100_min,
            specs=fitting_specs(specs, two_level=cfg.two_level_topics),
            orphan_flag_col="is_orphan",
            dtype_out=np.float32,
            verbose=True,
        )

    cfg.outputs_dir.mkdir(parents=True, exist_ok=True)

    if parents is not None:
        # Subset mode: write the SUBSET frame directly (no streaming)
        out = cfg.out_100.with_name(cfg.out_100.stem + "_SUBSET.parquet")
        write_frame(df100_min, out, extend_fit(cfg, "100m"))
        log.info(f"subset frame written to {out} (no streaming on subset runs)")
        return

    # National mode: stream-append to the full file
    base_100 = ensure_no_dup_columns(cfg.resolved_path_100)
    dataset = ds.dataset(base_100, format="parquet")
    keep_cols = list(dataset.schema.names)

    new_cols = [UNPUBLISHED]
    for spec in specs:
        new_cols.append(spec.child_row_total_col)
        new_cols.extend(spec.child_cat_cols)
    if cfg.residents_outside_households:
        new_cols.append(residents_outside.COLUMN)

    base_fields = [f for f in dataset.schema]
    extra_fields = [
        pa.field(c, pa.bool_() if c == UNPUBLISHED else pa.float32())
        for c in new_cols if c not in keep_cols
    ]
    full_schema = pa.schema(base_fields + extra_fields, metadata=fit_metadata(extend_fit(cfg, "100m")))

    pos, batch_size = 0, 1_000_000
    scanner = dataset.scanner(columns=keep_cols, batch_size=batch_size)
    # Approximate total batches from row-group metadata (best-effort)
    try:
        _n_rg = sum(
            pq.ParquetFile(f).metadata.num_row_groups
            for f in dataset.files
        )
    except Exception:
        _n_rg = None
    with replacing(cfg.out_100) as tmp, pq.ParquetWriter(tmp, full_schema) as writer:
        for rb in progress_iter(scanner.to_reader(), "stage_b/stream-write", total=_n_rg):
            tbl = pa.Table.from_batches([rb])
            n = tbl.num_rows
            combined = tbl
            for c in new_cols:
                in_schema = c in combined.schema.names
                expected_type = full_schema.field(c).type
                arr = pa.array(
                    df100_min[c].iloc[pos : pos + n].to_numpy(), type=expected_type
                )
                if in_schema:
                    combined = combined.set_column(
                        combined.schema.get_field_index(c), c, arr
                    )
                else:
                    combined = combined.append_column(c, arr)
            combined = combined.select([f.name for f in full_schema])
            writer.write_table(combined)
            pos += n
        assert pos == len(df100_min), (
            f"row mismatch: streamed {pos} vs frame {len(df100_min)}"
        )
    log.info(
        f"wrote {cfg.out_100} (+{len(extra_fields)} new cols, {pos:,} rows)"
    )
