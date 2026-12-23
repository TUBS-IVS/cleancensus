import json
import os
import textwrap

import pytest

from cleancensus.cli import main
from cleancensus.config import PRODUCER_STAGES


def _write(tmp_path, body=""):
    p = tmp_path / "config.toml"
    p.write_text(textwrap.dedent(body), encoding="utf-8")
    return p


def test_dry_run_lists_all_stages_and_exits_zero(tmp_path):
    from cleancensus.config import load_config
    from cleancensus.pipeline import plan

    cfg_path = _write(tmp_path, """
        [harmonize]
        derived_tenure = true
    """)
    # CLI dry-run exits cleanly...
    assert main(["--config", str(cfg_path), "--dry-run"]) == 0
    # ...and the plan lists every stage.
    names = {s["name"] for s in plan(load_config(str(cfg_path)))}
    for name in ("merge", "totals", "ages_1km", "ages_100m", "gemeinde", "topics8_1km",
                 "gender", "topics8_100m", "aggs", "regiostar", "extend_1km", "extend_100m",
                 "tenure", "sanity"):
        assert name in names


def test_dry_run_tenure_disabled_shows_skip(tmp_path):
    from cleancensus.config import load_config
    from cleancensus.pipeline import plan

    cfg_path = _write(tmp_path)  # derived_tenure defaults False
    assert main(["--config", str(cfg_path), "--dry-run"]) == 0
    steps = {s["name"]: s["action"] for s in plan(load_config(str(cfg_path)))}
    assert steps["tenure"] == "skip-disabled"


def test_unknown_from_stage_errors(tmp_path):
    cfg = _write(tmp_path)
    with pytest.raises(ValueError, match="unknown stage"):
        main(["--config", str(cfg), "--dry-run", "--from", "nope"])


DENOISE_CONFIG = """
    [data]
    version_tag = "v4_dn"
    [denoise]
    enabled = true
    seed = 5
    model_path = "m/model.npz"
    [stages]
""" + "".join(f"    {s} = true\n" for s in PRODUCER_STAGES)


def _manifest(tmp_path, monkeypatch, body, report=None, kept=None):
    """config_resolved of a run whose stages are left out; ``report`` is the denoise report in the
    work folder, ``kept`` the one next to the output."""
    def stages(cfg, **_):
        if report is not None:
            cfg.work_dir.mkdir(parents=True)
            (cfg.work_dir / "09_denoise_report.json").write_text(json.dumps(report), encoding="utf-8")
        if kept is not None:
            (cfg.outputs_dir / "denoise_report_v4_dn.json").write_text(json.dumps(kept), encoding="utf-8")
        return {}, 0

    monkeypatch.setattr("cleancensus.cli.run_pipeline", stages)
    (tmp_path / "data/outputs").mkdir(parents=True)
    assert main(["--config", str(_write(tmp_path, body))]) == 0
    (path,) = (tmp_path / "data/outputs").glob("run_manifest_*.json")
    return json.loads(path.read_text(encoding="utf-8"))["config_resolved"]


def _in_config(tmp_path):
    return {"noise_sd": 1.385, "noise_max_shift": 4, "learn_share": 0.09, "seed": 5,
            "model_path": str((tmp_path / "m/model.npz").resolve())}


def test_manifest_has_no_denoise_block_when_the_switch_is_off(tmp_path, monkeypatch):
    resolved = _manifest(tmp_path, monkeypatch, "[denoise]\nseed = 5\n", {"parameters": {"seed": 4}})
    assert set(resolved) == {
        "version_tag", "topics", "derived_tenure", "two_level_topics",
        "full_weight_dwelling_types", "owner_quote_dash_as_zero", "vacancy_gaps_from_households", "fine_age_groups",
        "consistency_report", "mode", "ars_prefixes", "sanity", "stages"}


def test_manifest_names_the_denoise_parameters(tmp_path, monkeypatch):
    used = _in_config(tmp_path)
    assert _manifest(tmp_path, monkeypatch, DENOISE_CONFIG, {"parameters": used})["denoise"] == used


def test_manifest_goes_by_the_report_next_to_the_output(tmp_path, monkeypatch):
    used = _in_config(tmp_path)
    foreign = {**used, "noise_sd": 2.5}  # another tag used the work folder since
    block = _manifest(tmp_path, monkeypatch, DENOISE_CONFIG, {"parameters": foreign}, {"parameters": used})
    assert block["denoise"] == used


def test_manifest_names_the_parameters_the_files_were_made_with(tmp_path, monkeypatch):
    used = {**_in_config(tmp_path), "noise_sd": 2.5, "seed": 4}
    block = _manifest(tmp_path, monkeypatch, DENOISE_CONFIG, kept={"parameters": used})["denoise"]
    assert block == {**used, "config_values_not_used": _in_config(tmp_path)}


@pytest.mark.parametrize("report, reason", [(None, "does not exist"), ({"cells": {}}, "names no parameters")])
def test_manifest_says_when_the_denoise_parameters_are_unknown(tmp_path, monkeypatch, report, reason):
    block = _manifest(tmp_path, monkeypatch, DENOISE_CONFIG, report)["denoise"]
    assert set(block) == {"parameters_unknown", "config_values"}
    assert reason in block["parameters_unknown"] and block["config_values"] == _in_config(tmp_path)


@pytest.mark.parametrize("before", [True, False])
@pytest.mark.parametrize("written", [True, False])
def test_manifest_lists_only_a_consistency_report_of_this_run(tmp_path, monkeypatch, before, written):
    """A report left by an earlier run of the tag (switch off, or the file was locked) is not listed."""
    outputs = tmp_path / "data/outputs"
    outputs.mkdir(parents=True)
    path = outputs / "consistency_t.csv"
    if before:
        path.write_text("level\n")
        os.utime(path, (1_000_000,) * 2)

    def stages(cfg, **_):
        if written:
            path.write_text("level\n")
        return {}, 0
    monkeypatch.setattr("cleancensus.cli.run_pipeline", stages)
    assert main(["--config", str(_write(tmp_path, '[data]\nversion_tag = "t"\n'))]) == 0
    manifest = json.loads((outputs / "run_manifest_t.json").read_text(encoding="utf-8"))
    assert (path.name in manifest["outputs"]) is written
