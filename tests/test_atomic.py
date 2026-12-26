"""A stage output has its final name only when it is complete.

Every stage runs on tiny inputs with a writer that breaks off. The files that were there
before must stay as they were, and nothing else may be left behind. The computing functions
of the stages are replaced where their result does not matter here.
"""
from __future__ import annotations

import textwrap

import geopandas as gpd
import numpy as np
import pandas as pd
import pyarrow.parquet as pq
import pytest
from shapely.geometry import box

import cleancensus.pipeline as pl
from cleancensus import (
    ages_stage, enrich, gemeinde_stage, gender_stage, ingest_totals, names, z22,
)
from cleancensus.atomic import replacing
from cleancensus.config import PRODUCER_STAGES, load_config
from cleancensus.harmonization import build_topic_specs_for_level
from cleancensus.tenure import COUNT_COLS, HH_ADJ_1, QUOTE_1 as OWNER_1, QUOTE_100 as OWNER_100
from cleancensus.topics import build_new_topic_specs
from cleancensus.vacancy import DWG_ADJ_1, QUOTE_1 as VACANT_1, QUOTE_100 as VACANT_100


def test_replacing_swaps_in_the_finished_file(tmp_path):
    target = tmp_path / "a.parquet"
    target.write_text("old")
    with replacing(target) as tmp:
        assert tmp.parent == target.parent and tmp.suffix == ".parquet"
        tmp.write_text("new")
        assert target.read_text() == "old"
    assert target.read_text() == "new"
    assert list(tmp_path.iterdir()) == [target]


@pytest.mark.parametrize("error", [ValueError, KeyboardInterrupt])
def test_replacing_keeps_the_old_file_on_failure(tmp_path, error):
    target = tmp_path / "a.parquet"
    target.write_text("old")
    with pytest.raises(error):
        with replacing(target) as tmp:
            tmp.write_text("half")
            raise error
    assert target.read_text() == "old"
    assert list(tmp_path.iterdir()) == [target]


# ------------------------------------------------------------------ the stages

TOPIC = "HH_Seniorenstatus"
IDS_1KM = ["CRS3035RES1000mN2689000E4337000", "CRS3035RES1000mN2689000E4338000"]
ID_10KM = "CRS3035RES10000mN2680000E4330000"
IDS_100M = [f"CRS3035RES100mN2689{n}00E{e}{x}00" for e in (4337, 4338) for n in (1, 2) for x in (3, 4)]


def _category_columns(level, total):
    """Every topic column of a level, with everything in the first category."""
    out = {}
    out[f"Einwohner_Bevoelkerungszahl_{level}-Gitter"] = total
    out[f"DurchschnHHGroesse_Durchschn_Haushaltsgroesse_{level}-Gitter"] = 1.0
    for s in build_topic_specs_for_level(level) + build_new_topic_specs(level, names=[TOPIC, "HH_Familientyp"]):
        out.update({c: total * (i == 0) for i, c in enumerate(s.child_cat_cols)})
        out[s.child_row_total_col] = out[s.child_row_total_col + "_adj"] = total
    return out


def _to_10km(columns):
    return {c.replace("_1km", "_10km"): v * 2 for c, v in columns.items()}


def _write_inputs(cfg):
    """One 10 km cell, two 1 km cells, eight 100 m cells, under the name of every stage."""
    ages = {f"{p}AGE_{a}": 1.0 for p in ("", "M_", "F_") for a in range(101)}
    df10 = pd.DataFrame({"GITTER_ID_10km": [ID_10KM], "POP_TOTAL_10km": 80.0, "POP_TOTAL_10km_adj": 80.0,
                         **_to_10km(_category_columns("1km", 16.0))})
    df1 = pd.DataFrame({"GITTER_ID_1km": IDS_1KM, "GITTER_ID_10km": ID_10KM, "has_no_children": False,
                        "POP_TOTAL_1km": 40.0, "POP_TOTAL_1km_adj": 40.0, OWNER_1: 50.0, VACANT_1: 5.0,
                        **_category_columns("1km", 16.0)})
    df1 = df1.assign(**{c: 16.0 for c in (HH_ADJ_1, DWG_ADJ_1)})
    df100 = pd.DataFrame({"GITTER_ID_100m": IDS_100M, "GITTER_ID_1km": np.repeat(IDS_1KM, 4),
                          "POP_TOTAL_100m": 10.0, "POP_TOTAL_100m_adj": 10.0, "is_orphan": False,
                          OWNER_100: 50.0, VACANT_100: 5.0, **_category_columns("100m", 4.0), **ages})
    df100 = df100.assign(**{c: 4.0 for c in COUNT_COLS})
    with_ars = df100.assign(**{"RegionalSchlüssel_ARS": "031010000000", "Land": 3, "Regierungsbezirk": 1,
                               "Kreis": 1})

    def before(stage, df):
        """The table without the adjusted totals that ``stage`` writes: a fitted input is refused."""
        return df[[c for c in df if not c.endswith("-Gitter_adj") or stage == "extend" and "Seniorenstatus" not in c]]

    for d in (cfg.work_dir, cfg.outputs_dir):
        d.mkdir(parents=True)
    for stage in ("merge", "totals", "ages"):
        for level, df in (("10km", df10), ("1km", df1), ("100m", df100)):
            before("topics8", df).to_parquet(cfg.work_dir / names.work(stage, level), index=False)
    before("extend", df1).to_parquet(cfg.work_dir / names.work("topics8", "1km"), index=False)
    for stage in ("gemeinde", "gender", "topics8", "aggs", "regiostar"):
        before("topics8" if stage in ("gemeinde", "gender") else "extend", with_ars).to_parquet(
            cfg.work_dir / names.work(stage, "100m"), index=False)
    df1.to_parquet(cfg.out_1, index=False)
    with_ars.to_parquet(pl._final_100m_path(cfg), index=False)


def _replace_computations(monkeypatch):
    def set_(module, name, fn):
        monkeypatch.setattr(module, name, fn)

    cells = pd.DataFrame({"GITTER_ID_1km": IDS_1KM, "x": 1.0})
    set_(z22, "download_z22", lambda *a, **k: [])
    set_(z22, "build_merged_table", lambda level, _dir: pd.DataFrame({f"GITTER_ID_{level}": ["a", "b"], "x": 1.0}))
    set_(ingest_totals, "collapse_population_totals", lambda df, level: (df, f"POP_TOTAL_{level}"))
    set_(ages_stage, "_load_nat", lambda cfg: None)
    set_(ages_stage, "fit_single_years_10km",
         lambda df, nat: (pd.DataFrame(1.0, index=df.index, columns=range(101)), df["POP_TOTAL_10km"]))
    set_(ages_stage, "downscale_single_years",
         lambda child_df, **k: pd.DataFrame({"fitted": 1.0}, index=child_df.index))
    set_(gemeinde_stage, "_resolve_vg250", lambda cfg: (None, None))
    set_(gemeinde_stage, "load_gemeinde_layer", lambda path, layer: gpd.GeoDataFrame(
        {c: ["031010000000"] for c in gemeinde_stage.ARS_NEW_COLS},
        geometry=[box(4_000_000, 2_000_000, 5_000_000, 3_000_000)], crs="EPSG:3035"))
    set_(gender_stage, "_resolve_1000a_csv", lambda cfg: None)
    set_(gender_stage, "load_age_csv_to_matrices", lambda path: (cells, cells, cells))
    set_(gender_stage, "add_gender_split", lambda df, m, f: df)
    set_(gender_stage, "backfill_orphans", lambda df, m, f, log_path: (df.assign(backfilled=1), 0))
    set_(enrich, "_find_regiostar_ref", lambda cfg: None)
    set_(enrich, "_load_regiostar_ref", lambda path, sheet: pd.DataFrame(
        {"commune_id": ["03101000"], **{c: [1.0] for c in enrich.REGIOSTAR_COLS}}))


def _config(tmp_path, mode):
    scope = f'mode = "{mode}"' + ('\nars_prefixes = ["03101"]' if mode == "subset" else "")
    stages = "\n".join(f"{s} = true" for s in PRODUCER_STAGES)
    p = tmp_path / "config.toml"
    p.write_text(textwrap.dedent(f"""
        [data]
        inputs_dir = "data/inputs"
        outputs_dir = "data/outputs"
        [harmonize]
        topics = ["{TOPIC}"]
        owner_quote_dash_as_zero = false    # these two read raw files that are not there
        fine_age_groups = false
        """) + f"[scope]\n{scope}\n[stages]\n{stages}\n[denoise]\nenabled = false\n", encoding="utf-8")
    return load_config(p)


def _contents(cfg):
    return {p.name: p.read_bytes() for d in (cfg.work_dir, cfg.outputs_dir) for p in d.iterdir()}


# stage, number of the write that breaks off, mode
WRITES = [("merge", 1, "national"), ("totals", 1, "national"), ("ages_1km", 1, "national"),
          ("ages_100m", 1, "national"), ("gemeinde", 1, "national"), ("gender", 1, "national"),
          ("topics8_1km", 1, "national"), ("topics8_100m", 1, "national"),
          ("topics8_100m", 1, "subset"), ("aggs", 1, "national"), ("regiostar", 1, "national"),
          ("extend_1km", 1, "national"), ("extend_100m", 1, "national"),
          ("extend_100m", 1, "subset"), ("tenure", 1, "national"), ("tenure", 2, "national"),
          ("tenure", 2, "subset"), ("vacancy", 1, "national"), ("vacancy", 2, "national"),
          ("vacancy", 2, "subset")]


@pytest.mark.parametrize("stage,nth,mode", WRITES, ids=lambda v: str(v))
def test_interrupted_stage_keeps_the_former_files(tmp_path, monkeypatch, stage, nth, mode):
    monkeypatch.setenv("CLEANCENSUS_MAX_WORKERS", "1")
    cfg = _config(tmp_path, mode)
    _write_inputs(cfg)
    _replace_computations(monkeypatch)
    before = _contents(cfg)

    calls, real, after_first = [], pq.ParquetWriter.write_table, {}

    def write_and_break_off(self, *args, **kwargs):
        calls.append(self.where)
        if len(calls) == nth:
            after_first.update(_contents(cfg))
        real(self, *args, **kwargs)
        if len(calls) >= nth:
            raise OSError("disk full")

    monkeypatch.setattr(pq.ParquetWriter, "write_table", write_and_break_off)
    with pytest.raises(OSError, match="disk full"):
        pl._RUN[stage](cfg)
    assert len(calls) == nth
    unfinished = [n for n in after_first if ".tmp." in n]
    assert unfinished, f"{stage} writes to a final name: {calls[-1]}"
    now = _contents(cfg)
    assert now.keys() == before.keys()
    changed = {n for n in now if now[n] != before[n]}
    assert len(changed) <= nth - 1     # only the files that were finished before


@pytest.mark.parametrize("stage,mode", dict.fromkeys((s, m) for s, _, m in WRITES))
def test_finished_stage_leaves_no_temporary_file(tmp_path, monkeypatch, stage, mode):
    monkeypatch.setenv("CLEANCENSUS_MAX_WORKERS", "1")
    cfg = _config(tmp_path, mode)
    _write_inputs(cfg)
    _replace_computations(monkeypatch)
    before = _contents(cfg)
    pl._RUN[stage](cfg)
    now = _contents(cfg)
    assert not [n for n in now if ".tmp." in n]
    changed = [n for n in now if now[n] != before.get(n)]
    assert changed
    for n in changed:
        if n.endswith(".parquet"):
            pq.read_table(next(d / n for d in (cfg.work_dir, cfg.outputs_dir) if (d / n).exists()))
