import json
import os
import subprocess
import textwrap
from pathlib import Path

import pandas as pd
import pytest

from cleancensus import cli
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

    cfg_path = _write(tmp_path, "[harmonize]\nderived_tenure = false\n")
    assert main(["--config", str(cfg_path), "--dry-run"]) == 0
    steps = {s["name"]: s["action"] for s in plan(load_config(str(cfg_path)))}
    assert steps["tenure"] == "skip-disabled"


def test_unknown_from_stage_errors(tmp_path):
    cfg = _write(tmp_path)
    with pytest.raises(ValueError, match="unknown stage"):
        main(["--config", str(cfg), "--dry-run", "--from", "nope"])


@pytest.mark.parametrize("fill", ["none", "harmonize"])
def test_fill_needs_gemeinde_controls(tmp_path, monkeypatch, capsys, fill):
    monkeypatch.setattr(cli, "run_pipeline", lambda *a, **k: pytest.fail("pipeline started"))
    with pytest.raises(SystemExit) as stop:
        main(["--config", str(_write(tmp_path)), "--fill", fill])
    assert stop.value.code == 2
    assert "--fill requires --gemeinde-controls" in capsys.readouterr().err


@pytest.mark.parametrize("argv,fill", [([], "none"), (["--fill", "harmonize"], "harmonize")])
def test_gemeinde_controls_pass_the_fill_on(tmp_path, monkeypatch, argv, fill):
    from cleancensus import gemeinde_controls

    seen = []
    monkeypatch.setattr(gemeinde_controls, "run_gemeinde_controls",
                        lambda cfg, fill: seen.append(fill))
    assert main(["--config", str(_write(tmp_path)), "--gemeinde-controls", *argv]) == 0
    assert seen == [fill]


def test_manifest_records_settings_and_the_commit_of_the_package(tmp_path, monkeypatch):
    cfg_path = _write(tmp_path, """
        [data]
        outputs_dir = "out"
        [harmonize]
        derived_vacancy = true
    """)

    def fake_run(cfg, **kwargs):
        cfg.outputs_dir.mkdir()
        pd.DataFrame({"x": [1, 2, 3]}).to_parquet(cfg.out_1)
        return {"extend_1km": 1.0}, 0

    monkeypatch.setattr(cli, "run_pipeline", fake_run)
    monkeypatch.chdir(tmp_path)              # started from outside of the checkout
    assert main(["--config", str(cfg_path)]) == 0
    manifest = json.loads((tmp_path / "out" / "run_manifest_v2.json").read_text(encoding="utf-8"))
    assert manifest["config_resolved"]["derived_vacancy"] is True
    name = "zensus2022_grid_1km_de_v2.parquet"
    assert manifest["outputs"].keys() == {name}
    repo = Path(cli.__file__).resolve().parent.parent
    if (repo / ".git").exists():
        head = subprocess.run(["git", "-C", str(repo), "rev-parse", "HEAD"],
                              capture_output=True, text=True, check=True).stdout.strip()
        assert manifest["git_sha"] == head


def test_commit_is_unknown_for_a_package_without_a_checkout(tmp_path, monkeypatch):
    """An installed package below some other repository must not report that one's commit."""
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    package = tmp_path / "site-packages" / "cleancensus"
    package.mkdir(parents=True)
    monkeypatch.setattr(cli, "__file__", str(package / "cli.py"))
    assert cli._git_sha() == "unknown"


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
            "model_path": str((tmp_path / "m/model.npz").resolve()), "calibrated_households": True}


def test_manifest_has_no_denoise_block_when_the_switch_is_off(tmp_path, monkeypatch):
    resolved = _manifest(tmp_path, monkeypatch, "[denoise]\nseed = 5\n", {"parameters": {"seed": 4}})
    assert set(resolved) == {
        "version_tag", "topics", "derived_tenure", "derived_vacancy", "two_level_topics",
        "full_weight_dwelling_types", "building_types_from_dwellings", "owner_quote_dash_as_zero",
        "vacancy_gaps_from_households", "fine_age_groups",
        "fill_hidden_cells", "residents_outside_households", "shared_household_groups", "expected_owners",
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
