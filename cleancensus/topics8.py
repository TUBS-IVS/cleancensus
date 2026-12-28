"""topics8 stage: harmonize the 8 ORIGINAL categorical topics (10km -> 1km -> 100m).

Port of notebooks_archive/other_binned_data.ipynb (cell 1 main block + cell 2 orphan pass),
with the happyorphans imputation run INLINE after the 100m downscale instead of as a
separate second pass.

Reuses harmonization.py and stages.DOWNSCALE_KW. The 100 m fit also balances
residuals for independent topics if the final rake hits its limit.

Topics (8):
    Familienstand, Energietraeger, Heizungsart, Haushaltsgroesse,
    Lebensform, Raeume, Wohnflaeche, Geburtsland
"""
from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from typing import Optional

import numpy as np
import pandas as pd

from cleancensus.atomic import replacing
from cleancensus.config import DenoiseConfig, V8
from cleancensus.denoise_stage import apply_denoised, household_total_columns
from cleancensus.harmonization import (
    TrustBlend,
    build_topic_specs_for_level,
    normalize_parent_categories_for_specs,
    apply_adj_for_all_topics,
    impute_orphan_rows_100m,
)
from cleancensus.hierarchy import downscale_topics, fitting_specs
from cleancensus import hidden_cells, names
from cleancensus.logsetup import get_logger
from cleancensus.shared_groups import LIVING, check_family_columns, complete, family_columns, impute_orphans
from cleancensus.shared_groups import downscale_topics as downscale_shared
from cleancensus.stages import DOWNSCALE_KW

log = get_logger("topics8")


def _active_rules(specs, fill_hidden: bool, shared_groups: bool) -> tuple[bool, bool]:
    """Whether hidden cells are filled and household groups shared: only if a topic of the run is concerned."""
    return (fill_hidden and bool(hidden_cells.fillable(specs)),
            shared_groups and any(spec.name == LIVING for spec in specs))


# ---------------------------------------------------------------------------
# 1km stage: 10km -> 1km
# ---------------------------------------------------------------------------

def run_topics8_1km(
    df10_path: str | Path, df1_path: str | Path, out_1_path: str | Path, *, two_level: bool = True,
    fill_hidden: bool = False, shared_groups: bool = False,
) -> None:
    """Port of the notebook 10km->1km block for the 8 original categorical topics.

    Reads the 10km and 1km pickles, applies the 8-topic harmonization, and writes
    the enriched 1km parquet to out_1_path. ``two_level`` fits country of birth as
    domestic/foreign first and the foreign groups second (see hierarchy.downscale_topics).
    ``fill_hidden`` fills inhabited squares without published households (hidden_cells.py),
    ``shared_groups`` fits the household tables to the same groups (shared_groups.py). The
    published totals of the output stay.
    """
    df10_path = Path(df10_path)
    df1_path = Path(df1_path)
    out_1_path = Path(out_1_path)

    from cleancensus.stages import load_frame

    log.info(f"reading {df10_path} ...")
    df10 = load_frame(df10_path).reset_index(drop=False)
    log.info(f"reading {df1_path} ...")
    df1 = load_frame(df1_path).reset_index(drop=False)

    # Clean NaNs/±inf
    for df in (df10, df1):
        df.replace([np.inf, -np.inf], np.nan, inplace=True)
        df.fillna(0, inplace=True)

    # Drop werterlaeuternde_Zeichen columns
    drop_pat = "werterlaeuternde_Zeichen"
    df10 = df10.drop(columns=[c for c in df10.columns if drop_pat in c])
    df1 = df1.drop(columns=[c for c in df1.columns if drop_pat in c])

    # Normalize IDs
    df10["GITTER_ID_10km"] = df10["GITTER_ID_10km"].astype(str).str.strip()
    df1["GITTER_ID_10km"] = df1["GITTER_ID_10km"].astype(str).str.strip()
    df1["GITTER_ID_1km"] = df1["GITTER_ID_1km"].astype(str).str.strip()

    log.info("building specs ...")
    specs = build_topic_specs_for_level("1km")
    log.info(f"{len(specs)} topics: {[s.name for s in specs]}")
    fills, shares = _active_rules(specs, fill_hidden, shared_groups)
    if fills:
        hidden_cells.check_columns(df1.columns, "1km", df1_path, specs)
    if shares:
        check_family_columns(df10.columns, "10km", df10_path)
        check_family_columns(df1.columns, "1km", df1_path)
        for df, level in ((df10, "10km"), (df1, "1km")):
            completed = complete(df, level)
            df[completed.columns] = completed

    normalize_parent_categories_for_specs(
        parent_df=df10,
        specs=fitting_specs(specs, two_level=two_level),
        child_level="1km",
        verbose=True,
    )
    if fills:
        published = hidden_cells.published_totals(df1, specs)
        specs = hidden_cells.fill_in_place(df1, "1km", specs, hidden_cells.hidden_rows(df1, "1km"))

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
        two_level=two_level,
        label="topics8/1km",
        **DOWNSCALE_KW,
    )
    for spec in specs:
        res = results[spec.name]
        for c in spec.child_cat_cols:
            df1[c] = res[c].values
    if fills:
        hidden_cells.restore_published(df1, specs, published)

    out_1_path.parent.mkdir(parents=True, exist_ok=True)
    with replacing(out_1_path) as tmp:
        df1.to_parquet(tmp, index=False)
    log.info(f"wrote {out_1_path} ({len(df1):,} rows, {len(df1.columns)} cols)")


# ---------------------------------------------------------------------------
# 100m stage: 1km -> 100m
# ---------------------------------------------------------------------------

def run_topics8_100m(
    df1_path_or_frame,
    path_100: str | Path,
    out_100_path: str | Path,
    parents: Optional[set] = None,
    cfg=None,
    *,
    two_level: bool = True,
    fill_hidden: bool = False,
    shared_groups: bool = False,
) -> None:
    """Port of the notebook 1km->100m block + inline happyorphans pass.

    Parameters
    ----------
    df1_path_or_frame : path or DataFrame
        The 1km binneds output from run_topics8_1km (or the path to it).
    path_100 : path
        Input 100m parquet (cells_100m_with_gender_backfilled.parquet).
    out_100_path : path
        Output path for the enriched 100m parquet.
    parents : set of str, optional
        If given, restrict to these GITTER_ID_1km values (subset mode).
        In subset mode, writes in-memory directly (no streaming).
    cfg : Config, optional
        With [denoise] enabled the IPF uses the denoised household sizes and totals.
        The raw totals of the output stay raw.
    two_level, fill_hidden, shared_groups : bool
        As in run_topics8_1km. Cells without a square are completed but not filled.
    """
    import pyarrow as pa
    import pyarrow.dataset as ds
    import pyarrow.parquet as pq

    path_100 = Path(path_100)
    out_100_path = Path(out_100_path)

    # Load 1km frame
    if isinstance(df1_path_or_frame, (str, Path)):
        df1 = pd.read_parquet(df1_path_or_frame)
    else:
        df1 = df1_path_or_frame.copy()
    df1["GITTER_ID_1km"] = df1["GITTER_ID_1km"].astype(str).str.strip()

    # Build needed columns for 100m
    topics_100m = build_topic_specs_for_level("100m")
    if getattr(cfg, "version_tag", None) == V8:
        topics_100m = [replace(s, balance_residuals=False) for s in topics_100m]
    needed_cols_100 = {"GITTER_ID_1km", "GITTER_ID_100m"}
    for spec in topics_100m:
        needed_cols_100.add(spec.child_row_total_col)
        needed_cols_100.update(spec.child_cat_cols)
    # Intersect with columns actually present in the file
    _pq_avail = set(pq.ParquetFile(path_100).schema_arrow.names)
    fills, shares = _active_rules(topics_100m, fill_hidden, shared_groups)
    if fills:
        hidden_cells.check_columns(_pq_avail, "100m", path_100, topics_100m)
        needed_cols_100.add(hidden_cells.residents_column("100m"))
    if shares:
        check_family_columns(_pq_avail, "100m", path_100)
        needed_cols_100.update(family_columns("100m"))
    needed_cols_100 = sorted(needed_cols_100 & _pq_avail)

    log.info(f"reading {path_100} (cols={len(needed_cols_100)}) ...")
    df100_min = pd.read_parquet(path_100, columns=needed_cols_100).reset_index(drop=False)

    # Clean + downcast
    df100_min.replace([np.inf, -np.inf], np.nan, inplace=True)
    df100_min.fillna(0, inplace=True)
    for c in df100_min.columns:
        if pd.api.types.is_float_dtype(df100_min[c]):
            df100_min[c] = df100_min[c].astype(np.float32)
    df100_min["GITTER_ID_1km"] = df100_min["GITTER_ID_1km"].astype(str).str.strip()

    # Subset filter
    if parents is not None:
        df1 = df1[df1["GITTER_ID_1km"].isin(parents)].copy()
        df100_min = df100_min[df100_min["GITTER_ID_1km"].isin(parents)].copy()
        df100_min.reset_index(drop=True, inplace=True)
        log.info(f"subset: {len(df1):,} parent 1km cells, {len(df100_min):,} 100m cells")

    # Columns that only the two rules read go again without a copy of the frame (del, not drop).
    if shares:
        completed = complete(df100_min, "100m").astype(np.float32)
        df100_min[completed.columns] = completed
        for c in family_columns("100m"):
            del df100_min[c]

    # Orphan flag: 100m cells whose 1km parent is not in df1
    p_1km = set(df1["GITTER_ID_1km"].unique())
    df100_min["is_orphan"] = ~df100_min["GITTER_ID_1km"].isin(p_1km)
    df100_ok = df100_min.loc[~df100_min["is_orphan"]].copy()
    df1_ok = df1.loc[df1["GITTER_ID_1km"].isin(df100_ok["GITTER_ID_1km"])].copy()

    log.info(f"non-orphan 100m cells: {len(df100_ok):,} | orphan: {df100_min['is_orphan'].sum():,}")

    if fills:
        hidden = hidden_cells.hidden_rows(df100_ok, "100m")  # by the published households, so before denoising
        del df100_min[hidden_cells.residents_column("100m")]
    if getattr(cfg, "denoise", DenoiseConfig()).enabled:
        # Only df100_ok, the input of the IPF. df100_min keeps the raw totals, which fill
        # the orphans and are written in subset mode.
        sizes = next(s for s in topics_100m if s.name == "Haushaltsgroesse")
        df100_ok = apply_denoised(
            df100_ok, cfg, sizes.child_cat_cols + household_total_columns(df100_ok))
        topics_100m = [replace(s, blend=TrustBlend(w_min=1.0)) if s is sizes else s
                       for s in topics_100m]
    if fills:
        # Also only df100_ok: rows without a square and the published totals of the output stay.
        topics_100m = hidden_cells.fill_in_place(df100_ok, "100m", topics_100m, hidden)

    # Create *_adj totals and flip specs
    topics_100m = apply_adj_for_all_topics(
        parent_df=df1_ok,
        child_df=df100_ok,
        parent_id_col="GITTER_ID_1km",
        child_parent_id_col="GITTER_ID_1km",
        specs=topics_100m,
        verbose=True,
    )
    adj_total_cols = [spec.child_row_total_col for spec in topics_100m]
    for col in adj_total_cols:
        if col in df100_ok.columns:
            df100_min.loc[df100_ok.index, col] = df100_ok[col].astype(np.float32).values

    # Downscale each topic (parallel worker processes; results identical to
    # the sequential loop — topics are independent, disjoint column sets)
    log.info(f"downscaling {len(topics_100m)} topics (parallel workers) ...")
    fit = downscale_shared if shares else downscale_topics
    results = fit(
        parent_df=df1_ok,
        child_df=df100_ok,
        parent_id_col="GITTER_ID_1km",
        child_parent_id_col="GITTER_ID_1km",
        specs=topics_100m,
        two_level=two_level,
        **DOWNSCALE_KW,
    )
    for spec in topics_100m:
        res = results[spec.name]
        for c in spec.child_cat_cols:
            df100_min.loc[df100_ok.index, c] = res[c].values.astype(np.float32)

    # Inline happyorphans pass: fill orphan _adj totals from raw Insgesamt before impute
    # (mirrors stages.py run_stage_b pattern exactly)
    for spec in topics_100m:
        raw_tot = spec.child_row_total_col[: -len("_adj")]
        mask = df100_min["is_orphan"]
        if raw_tot in df100_min.columns:
            df100_min.loc[mask, spec.child_row_total_col] = df100_min.loc[mask, raw_tot].values

    if shares:
        impute_orphans(df100_min, specs=topics_100m, two_level=two_level)
    else:
        impute_orphan_rows_100m(
            df=df100_min,
            specs=fitting_specs(topics_100m, two_level=two_level),
            orphan_flag_col="is_orphan",
            dtype_out=np.float32,
            verbose=True,
        )

    out_100_path.parent.mkdir(parents=True, exist_ok=True)

    if parents is not None:
        # Subset mode: write in-memory directly
        with replacing(out_100_path) as tmp:
            df100_min.to_parquet(tmp, index=False)
        log.info(f"subset wrote {out_100_path} ({len(df100_min):,} rows, {len(df100_min.columns)} cols)")
        return

    # National mode: stream-append new columns onto path_100 -> out_100_path
    dataset = ds.dataset(path_100, format="parquet")

    drop_pat = "werterlaeuternde_Zeichen"
    orig_names = dataset.schema.names
    drop_cols_100 = [c for c in orig_names if drop_pat in c]
    keep_cols_100 = [c for c in orig_names if c not in drop_cols_100]

    # new_cols: _adj totals + per-category results
    new_cols = []
    for spec in topics_100m:
        new_cols.append(spec.child_row_total_col)
        new_cols.extend(spec.child_cat_cols)

    # Ensure all new_cols exist in df100_min (fill with nan if missing)
    for c in new_cols:
        if c not in df100_min.columns:
            df100_min[c] = np.nan

    # Build writer schema: original (without dropped cols) + extra fields
    orig_schema = dataset.schema
    base_fields = [f for f in orig_schema if f.name in keep_cols_100]
    extra_fields = [pa.field(c, pa.float32()) for c in new_cols if c not in keep_cols_100]
    full_schema = pa.schema(list(base_fields) + extra_fields)

    pos = 0
    batch_size = 1_000_000

    scanner = dataset.scanner(columns=keep_cols_100, batch_size=batch_size)
    with replacing(out_100_path) as tmp, pq.ParquetWriter(tmp, full_schema) as writer:
        for rb in scanner.to_reader():
            tbl = pa.Table.from_batches([rb])
            n = tbl.num_rows

            combined = tbl
            for c in new_cols:
                if c in combined.schema.names:
                    expected_type = combined.schema.field(c).type
                else:
                    expected_type = pa.float32()

                arr = pa.array(df100_min[c].iloc[pos : pos + n].to_numpy(), type=expected_type)

                if c in combined.schema.names:
                    idx = combined.schema.get_field_index(c)
                    combined = combined.set_column(idx, c, arr)
                else:
                    combined = combined.append_column(c, arr)

            combined = combined.select([f.name for f in full_schema])

            writer.write_table(combined)
            pos += n

        assert pos == len(df100_min), (
            f"[topics8-100m] row mismatch: streamed {pos} vs frame {len(df100_min)}"
        )
    log.info(f"wrote {out_100_path} (+{len(extra_fields)} new cols, {pos:,} rows)")


# ---------------------------------------------------------------------------
# Config-driven orchestration wrapper
# ---------------------------------------------------------------------------

def _switches(cfg) -> dict[str, bool]:
    return dict(two_level=cfg.two_level_topics, fill_hidden=cfg.fill_hidden_cells,
                shared_groups=cfg.shared_household_groups)


def run_topics8_1km_stage(cfg) -> None:
    """Pipeline entry point for the topics8 1km pass (10km -> 1km)."""
    work_dir = cfg.work_dir
    work_dir.mkdir(parents=True, exist_ok=True)
    df10_path = names.resolve(work_dir, names.work("ages", "10km"))
    df1_path = names.resolve(work_dir, names.work("ages", "1km"))
    out_1 = work_dir / names.work("topics8", "1km")
    log.info("running 1km pass ...")
    run_topics8_1km(df10_path, df1_path, out_1, **_switches(cfg))


def run_topics8_100m_stage(cfg) -> None:
    """Pipeline entry point for the topics8 100m pass (1km -> 100m)."""
    from cleancensus.stages import build_subset_parents

    work_dir = cfg.work_dir
    work_dir.mkdir(parents=True, exist_ok=True)
    # The same file _topics8_1km_complete() accepted (canonical name or legacy alias).
    out_1 = names.resolve(work_dir, names.work("topics8", "1km"))
    path_100 = names.resolve(work_dir, names.work("gender", "100m"))
    out_100 = work_dir / names.work("topics8", "100m")
    parents = build_subset_parents(cfg) if cfg.mode == "subset" else None
    if parents is not None:
        subset_out = out_100.with_name(out_100.stem + "_SUBSET.parquet")
        log.info(f"running 100m subset pass -> {subset_out}")
        run_topics8_100m(out_1, path_100, subset_out, parents=parents, cfg=cfg, **_switches(cfg))
    else:
        log.info("running 100m national pass ...")
        run_topics8_100m(out_1, path_100, out_100, parents=None, cfg=cfg, **_switches(cfg))


def run_topics8(cfg) -> None:
    """Run the full topics8 stage: 10km->1km then 1km->100m.

    Kept for backward compatibility; the pipeline now calls the two sub-stages
    separately (topics8_1km and topics8_100m) to allow parallel scheduling.
    """
    run_topics8_1km_stage(cfg)
    run_topics8_100m_stage(cfg)
