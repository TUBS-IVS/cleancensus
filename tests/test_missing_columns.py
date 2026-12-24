"""The checks of tenure and vacancy on output files that do not have their columns (yet).

After an interrupted forced run ``--from sanity`` only warns, so the checks meet such files.
"""
from __future__ import annotations

import logging
import re
from dataclasses import replace

import pandas as pd
import pytest

from cleancensus import pipeline, tenure, vacancy
from cleancensus.config import PRODUCER_STAGES, load_config
from cleancensus.pipeline import plan
from cleancensus.stages import extend_fit, write_frame

STAGES = {"tenure": (tenure.check_tenure, tenure.SPEC), "vacancy": (vacancy.check_vacancy, vacancy.SPEC)}


def _files(tmp_path, lacking, mode="national", without=()):
    """Config and output files with all columns that the two checks read, but not those of ``lacking``: (stage, level).

    ``without``: other columns that the 100 m file does not have either."""
    (tmp_path / "c.toml").write_text(
        f'[data]\ninputs_dir = "data/inputs"\noutputs_dir = "data/outputs"\n[harmonize]\nderived_tenure = true\nderived_vacancy = true\n'
        f'[scope]\nmode = "{mode}"\n' + 'ars_prefixes = ["03101"]\n' * (mode == "subset"), encoding="utf-8")
    cfg = load_config(tmp_path / "c.toml")
    cfg.outputs_dir.mkdir(parents=True)
    for level, path in (("1km", cfg.out_1), ("100m", pipeline._final_100m_path(cfg))):
        columns = ["GITTER_ID_1km"] + ["is_orphan", *tenure.COUNT_COLS] * (level == "100m")
        for stage, (_, spec) in STAGES.items():
            if (stage, level) not in lacking:
                columns += spec.parent_cat_cols if level == "1km" else spec.child_cat_cols
        frame = pd.DataFrame(1.0, index=[0], columns=[c for c in columns if c not in without])
        write_frame(frame, path, {**extend_fit(cfg, level), **tenure.tenure_fit(cfg), **vacancy.vacancy_fit(cfg)})
    return cfg


def _failed_check(cfg, stage, caplog, monkeypatch):
    monkeypatch.setattr(logging.getLogger("cleancensus"), "propagate", True)
    caplog.clear()
    with caplog.at_level("INFO", logger="cleancensus"):
        assert STAGES[stage][0](cfg) > 0
    return "\n".join(r.getMessage() for r in caplog.records if "[FAIL]" in r.getMessage())


def _follow(cfg, stage, text):
    """The command in the message, which plan must accept and which must run the stage."""
    start, = set(re.findall(r"--from (\w+) --force", text))
    actions = {s["name"]: s["action"] for s in plan(cfg, force=True, from_stage=start)}
    assert actions[stage] == "run"
    return start


@pytest.mark.parametrize("mode", ["national", "subset"])
@pytest.mark.parametrize("levels", [("1km",), ("100m",), ("1km", "100m")])
@pytest.mark.parametrize("stage", STAGES)
def test_a_file_without_the_columns_is_a_failed_check(tmp_path, caplog, monkeypatch, stage, levels, mode):
    # a subset file gets the counts from the stage as well
    counts = tenure.COUNT_COLS if mode == "subset" and "100m" in levels else ()
    cfg = _files(tmp_path, {(stage, level) for level in levels}, mode, counts)
    text = _failed_check(cfg, stage, caplog, monkeypatch)
    spec = STAGES[stage][1]
    for level, path, columns in (("1km", cfg.out_1, spec.parent_cat_cols),
                                 ("100m", pipeline._final_100m_path(cfg), spec.child_cat_cols)):
        assert (str(path) in text) == (level in levels)
        assert all((c in text) == (level in levels) for c in columns)
    assert _follow(cfg, stage, text) == stage


@pytest.mark.parametrize("extend", [True, False])
@pytest.mark.parametrize("stage, column", [("tenure", tenure.HH_100), ("vacancy", vacancy.DWG_ADJ_100)])
def test_a_column_that_the_stage_does_not_write_comes_from_extend(tmp_path, caplog, monkeypatch, stage, column, extend):
    cfg = _files(tmp_path, set(), without=(column,))
    cfg = replace(cfg, stages={**cfg.stages, "extend": extend})
    text = _failed_check(cfg, stage, caplog, monkeypatch)
    assert column in text
    assert ("with extend = true in [stages]" in text) is not extend
    assert _follow(replace(cfg, stages={**cfg.stages, "extend": True}), "extend_100m", text) == "extend"


@pytest.mark.parametrize("stage", STAGES)
def test_the_command_covers_what_an_interrupted_forced_run_left(tmp_path, caplog, monkeypatch, stage):
    cfg = _files(tmp_path, {(stage, "1km")})
    pipeline._save_forced_left(cfg, set().union(*(
        pipeline._forced_entries(s, cfg) for s in ("extend_100m", "tenure", "vacancy"))))
    with pytest.raises(ValueError, match="interrupted"):
        plan(cfg, force=True, from_stage=stage)
    assert _follow(cfg, stage, _failed_check(cfg, stage, caplog, monkeypatch)) == "extend"

    # extend_1km had finished while the 100 m stages before extend_100m were still running
    cfg = replace(cfg, stages=dict.fromkeys(PRODUCER_STAGES, True))
    pipeline._save_forced_left(cfg, set().union(*(
        pipeline._forced_entries(s, cfg) for s in ("gemeinde", "gender", "extend_100m", "tenure", "vacancy"))))
    assert "--from gemeinde --force" in _failed_check(cfg, stage, caplog, monkeypatch)
