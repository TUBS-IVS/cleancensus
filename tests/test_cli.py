import json
import subprocess
import textwrap
from pathlib import Path

import pandas as pd
import pytest

from cleancensus import cli
from cleancensus.cli import main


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


def test_manifest_records_settings_rows_and_the_commit_of_the_package(tmp_path, monkeypatch):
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
    assert manifest["output_rows"] == {name: 3}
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
