import json
from dataclasses import replace

import numpy as np
import pandas as pd
import pytest

from cleancensus import names
from cleancensus.config import load_config
from cleancensus.denoise_stage import apply_denoised, denoise_complete, run_denoise
from tests._synthetic_census import SIZE_COLUMNS, make_census


@pytest.fixture(scope="module")
def census():
    _, cells, parents = make_census(5, n_squares=60)
    return cells, parents


@pytest.fixture
def stage_cfg(tmp_path, census):
    p = tmp_path / "config.toml"
    p.write_text('[data]\nversion_tag = "v4_dn"\n[denoise]\nenabled = true\n', encoding="utf-8")
    cfg = load_config(p)
    cfg.work_dir.mkdir(parents=True)
    cells, parents = census
    cells.to_parquet(cfg.work_dir / names.work("merge", "100m"), index=False)
    parents.to_parquet(cfg.work_dir / names.work("merge", "1km"), index=False)
    return cfg


def test_stage_writes_its_three_files(stage_cfg):
    assert not denoise_complete(stage_cfg)
    run_denoise(stage_cfg)
    assert denoise_complete(stage_cfg)
    report = json.loads((stage_cfg.work_dir / "09_denoise_report.json").read_text(encoding="utf-8"))
    assert {"hidden_values", "excluded_pairs", "cells", "mixed_cells"} <= set(report)
    assert not list(stage_cfg.work_dir.glob("*.tmp"))


def test_saved_model_gives_the_same_values(stage_cfg):
    run_denoise(stage_cfg); first = pd.read_parquet(stage_cfg.work_dir / "09_denoise_100m.parquet")
    again = replace(stage_cfg, denoise=replace(stage_cfg.denoise, model_path=stage_cfg.work_dir / "09_denoise_model.npz"))
    run_denoise(again)
    pd.testing.assert_frame_equal(first, pd.read_parquet(again.work_dir / "09_denoise_100m.parquet"))


def test_values_are_matched_by_id(stage_cfg):
    run_denoise(stage_cfg); values = pd.read_parquet(stage_cfg.work_dir / "09_denoise_100m.parquet")
    frame = values.sample(frac=1, random_state=2).reset_index(drop=True)
    out = apply_denoised(frame.assign(**{SIZE_COLUMNS[0]: -1.0}), stage_cfg, SIZE_COLUMNS[:1])
    np.testing.assert_allclose(out[SIZE_COLUMNS[0]], frame[SIZE_COLUMNS[0]])


def test_missing_ids_are_named(stage_cfg):
    run_denoise(stage_cfg)
    with pytest.raises(KeyError, match="nope"):
        apply_denoised(pd.DataFrame({"GITTER_ID_100m": ["nope"], SIZE_COLUMNS[0]: [1.0]}), stage_cfg, SIZE_COLUMNS[:1])


def test_apply_keeps_frame_shape_and_dtype(stage_cfg):
    run_denoise(stage_cfg)
    values = pd.read_parquet(stage_cfg.work_dir / "09_denoise_100m.parquet")
    total = "Insgesamt_Haushalte_Groesse_des_privaten_Haushalts_100m-Gitter"
    other = "Insgesamt_Haushalte_Typ_X"
    frame = pd.DataFrame({"x": 1, "GITTER_ID_100m": values["GITTER_ID_100m"].to_numpy()[::-1] + " ",
                          total: np.float32(-1), other: np.float32(-1)}, index=range(10, 10 + len(values)))
    before = frame.copy()
    out = apply_denoised(frame, stage_cfg, [total, other])
    pd.testing.assert_frame_equal(frame, before)  # input untouched
    assert list(out.columns) == list(frame.columns) and out.index.equals(frame.index)
    assert out[total].dtype == np.float32
    np.testing.assert_allclose(out[total], values[total].to_numpy()[::-1], rtol=1e-6)
    np.testing.assert_array_equal(out[other], out[total])
    with pytest.raises(KeyError, match="Durchschnittsalter"):
        apply_denoised(frame, stage_cfg, ["Durchschnittsalter_Durchschnittsalter_100m-Gitter"])


def test_missing_input_column_is_named(stage_cfg):
    path = stage_cfg.work_dir / names.work("merge", "1km")
    df = pd.read_parquet(path)
    gone = SIZE_COLUMNS[0].replace("100m", "1km")
    df.drop(columns=[gone]).to_parquet(path, index=False)
    with pytest.raises(KeyError, match="1_Person"):
        run_denoise(stage_cfg)
