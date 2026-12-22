import json
import logging
import os
from dataclasses import replace

import numpy as np
import pandas as pd
import pytest

from cleancensus import names
from cleancensus.config import PRODUCER_STAGES, load_config
from cleancensus.denoise import LinearModel
from cleancensus.denoise_stage import _read, apply_denoised, denoise_complete, run_denoise
from cleancensus.pipeline import REGISTRY, run_pipeline
from tests._synthetic_census import SIZE_COLUMNS, make_census


@pytest.fixture(scope="module")
def census():
    """Half of its 3,600 cells are enough to learn regressions in some size classes."""
    _, cells, parents = make_census(5)
    return cells, parents


@pytest.fixture
def stage_cfg(tmp_path, census):
    p = tmp_path / "config.toml"
    p.write_text('[data]\nversion_tag = "v4_dn"\n[denoise]\nenabled = true\nlearn_share = 0.5\n[stages]\n'
                 + "".join(f"{s} = true\n" for s in PRODUCER_STAGES), encoding="utf-8")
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
    assert LinearModel.load(stage_cfg.work_dir / "09_denoise_model.npz").coefficients.any()


def test_model_and_report_are_kept_with_the_outputs(stage_cfg):
    run_denoise(stage_cfg)
    out, work = stage_cfg.outputs_dir, stage_cfg.work_dir
    assert sorted(p.name for p in out.iterdir()) == ["denoise_model_v4_dn.npz", "denoise_report_v4_dn.json"]
    assert (out / names.denoise_model("v4_dn")).read_bytes() == (work / "09_denoise_model.npz").read_bytes()
    assert (out / names.denoise_report("v4_dn")).read_bytes() == (work / "09_denoise_report.json").read_bytes()


def test_kept_model_can_be_loaded_while_it_is_written_again(stage_cfg):
    run_denoise(stage_cfg)
    first = pd.read_parquet(stage_cfg.work_dir / "09_denoise_100m.parquet")
    kept = stage_cfg.outputs_dir / names.denoise_model("v4_dn")
    learned = LinearModel.load(kept)
    again = replace(stage_cfg, denoise=replace(stage_cfg.denoise, model_path=kept))
    run_denoise(again)
    pd.testing.assert_frame_equal(first, pd.read_parquet(again.work_dir / "09_denoise_100m.parquet"))
    np.testing.assert_array_equal(LinearModel.load(kept).coefficients, learned.coefficients)
    report = json.loads((again.outputs_dir / names.denoise_report("v4_dn")).read_text(encoding="utf-8"))
    assert report["parameters"]["model_path"] == str(kept) and report["cells"]["learned"] == 0


def test_report_names_the_parameters(stage_cfg):
    run_denoise(stage_cfg)
    report = json.loads((stage_cfg.work_dir / "09_denoise_report.json").read_text(encoding="utf-8"))
    assert report["parameters"] == {
        "noise_sd": 1.385, "noise_max_shift": 4, "learn_share": 0.5, "seed": 4, "model_path": None}


@pytest.fixture
def caplog(caplog, monkeypatch):
    """caplog on the module logger itself, whether or not setup_logging ran before."""
    logger = logging.getLogger("cleancensus.denoise_stage")
    monkeypatch.setattr(logger, "propagate", False)
    logger.addHandler(caplog.handler)
    yield caplog
    logger.removeHandler(caplog.handler)


def _warnings_of_a_skip(cfg, caplog):
    """Warnings of a pipeline run in which the finished denoise stage is skipped."""
    before = (cfg.work_dir / "09_denoise_report.json").read_bytes()
    caplog.clear()
    registry = [s for s in REGISTRY if s.name in ("merge", "denoise")]
    with caplog.at_level(logging.WARNING, logger="cleancensus.denoise_stage"):
        timings, _ = run_pipeline(cfg, registry=registry)
    assert timings == {} and denoise_complete(cfg)  # only a warning: nothing was redone
    assert (cfg.work_dir / "09_denoise_report.json").read_bytes() == before
    return [r.getMessage() for r in caplog.records]


def test_skipping_with_changed_parameters_warns(stage_cfg, caplog):
    stage_cfg = replace(stage_cfg, stages=dict.fromkeys(stage_cfg.stages, False))
    run_denoise(stage_cfg)
    assert _warnings_of_a_skip(stage_cfg, caplog) == []

    changed = replace(stage_cfg, denoise=replace(stage_cfg.denoise, seed=5, noise_sd=1.5))
    (message,) = _warnings_of_a_skip(changed, caplog)
    assert "noise_sd 1.385 -> 1.5" in message and "seed 4 -> 5" in message and "--force" in message
    assert "learn_share" not in message and "model_path" not in message

    off = replace(changed, denoise=replace(changed.denoise, enabled=False))
    off.work_dir.mkdir(parents=True)
    for name in ("09_denoise_100m.parquet", "09_denoise_model.npz", "09_denoise_report.json"):
        (off.work_dir / name).write_bytes((stage_cfg.work_dir / name).read_bytes())
    assert _warnings_of_a_skip(off, caplog) == []


def test_skipping_a_report_without_parameters_warns(stage_cfg, caplog):
    stage_cfg = replace(stage_cfg, stages=dict.fromkeys(stage_cfg.stages, False))
    run_denoise(stage_cfg)
    path = stage_cfg.work_dir / "09_denoise_report.json"
    report = json.loads(path.read_text(encoding="utf-8"))
    del report["parameters"]
    path.write_text(json.dumps(report), encoding="utf-8")
    (message,) = _warnings_of_a_skip(stage_cfg, caplog)
    assert "seed not recorded -> 4" in message and "model_path not recorded -> None" in message


@pytest.mark.parametrize("fails_at", range(5))
def test_rerun_that_breaks_off_while_renaming_is_not_complete(stage_cfg, monkeypatch, fails_at):
    run_denoise(stage_cfg)
    rename, calls = os.replace, []

    def failing(source, target):
        calls.append(target)
        if len(calls) == fails_at + 1:
            raise OSError("disk full")
        rename(source, target)

    monkeypatch.setattr(os, "replace", failing)
    with pytest.raises(OSError, match="disk full"):
        run_denoise(stage_cfg)
    assert not denoise_complete(stage_cfg)


def test_only_needed_id_columns_are_read(stage_cfg):
    cells = _read(stage_cfg.work_dir / names.work("merge", "100m"), "GITTER_ID_100m", "100m")
    assert [c for c in cells if c.startswith("GITTER_ID")] == ["GITTER_ID_100m", "GITTER_ID_1km"]


def test_square_ids_are_derived_when_the_merge_file_has_none(stage_cfg):
    path = stage_cfg.work_dir / names.work("merge", "100m")
    merged = pd.read_parquet(path)
    merged.drop(columns="GITTER_ID_1km").to_parquet(path, index=False)
    cells = _read(path, "GITTER_ID_100m", "100m")
    assert [c for c in cells if c.startswith("GITTER_ID")] == ["GITTER_ID_100m", "GITTER_ID_1km"]
    assert cells["GITTER_ID_1km"].str.match(r"CRS3035RES1000mN\d+E\d+$").all()


def test_saved_model_gives_the_same_values(stage_cfg):
    run_denoise(stage_cfg); first = pd.read_parquet(stage_cfg.work_dir / "09_denoise_100m.parquet")
    again = replace(stage_cfg, denoise=replace(stage_cfg.denoise, model_path=stage_cfg.work_dir / "09_denoise_model.npz"))
    run_denoise(again)
    pd.testing.assert_frame_equal(first, pd.read_parquet(again.work_dir / "09_denoise_100m.parquet"))
    assert LinearModel.load(again.denoise.model_path).coefficients.any()  # a model of zeros would prove nothing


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
