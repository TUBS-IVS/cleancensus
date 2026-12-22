import os
import textwrap

import pandas as pd
import pytest

from cleancensus import names
from cleancensus.config import load_config, PRODUCER_STAGES
from cleancensus.pipeline import REGISTRY, STAGE_NAMES, plan, run_pipeline


def _cfg(tmp_path, body=""):
    p = tmp_path / "config.toml"
    p.write_text(textwrap.dedent(body), encoding="utf-8")
    return load_config(p)


def test_registry_order_and_completeness():
    assert STAGE_NAMES == (
        "merge", "denoise", "totals", "ages_1km", "ages_100m", "gemeinde", "gender", "topics8_1km",
        "topics8_100m", "aggs", "regiostar", "extend_1km", "extend_100m", "tenure", "vacancy",
        "sanity",
    )
    impl = {s.name: s.implemented for s in REGISTRY}
    assert impl["merge"]    # R3: z22data ingest path
    assert impl["totals"]   # R3: population totals collapse + adjust
    assert impl["ages_1km"] and impl["ages_100m"]  # R4: single-year age decomposition
    assert impl["gemeinde"] # R5: Gemeinde/ARS join
    assert impl["gender"]   # R5: male/female split + orphan backfill
    assert impl["extend_1km"] and impl["extend_100m"]
    assert impl["tenure"] and impl["vacancy"] and impl["sanity"]
    assert impl["topics8_1km"] and impl["topics8_100m"] and impl["aggs"] and impl["regiostar"]


def test_default_plan_only_extend_runs(tmp_path):
    # no data files in a fresh tmp inputs dir -> extend would run, tenure disabled, sanity runs
    cfg = _cfg(tmp_path, """
        [data]
        inputs_dir = "in"
        outputs_dir = "out"
    """)
    actions = {s["name"]: s["action"] for s in plan(cfg)}
    assert actions["extend_1km"] == "run"
    assert actions["extend_100m"] == "run"
    assert actions["tenure"] == "skip-disabled"
    assert actions["vacancy"] == "skip-disabled"
    assert actions["sanity"] == "run"
    assert actions["merge"] == "skip-disabled"


def test_enabled_implemented_stage_is_run_or_cached(tmp_path):
    """gemeinde and gender are now implemented, so their plan action is 'run' (not 'planned')."""
    cfg = _cfg(tmp_path, """
        [stages]
        gender = true
    """)
    actions = {s["name"]: s["action"] for s in plan(cfg)}
    # 'run' because output does not exist yet; 'skip-cached' would mean it does
    assert actions["gender"] in ("run", "skip-cached")


def test_from_window_skips_earlier_even_if_enabled(tmp_path):
    cfg = _cfg(tmp_path, """
        [stages]
        gemeinde = true
        gender = true
    """)
    actions = {s["name"]: s["action"] for s in plan(cfg, from_stage="gender")}
    assert actions["gemeinde"] == "skip-cached"  # before the window: treated as done
    # gender is implemented; action depends on whether output exists (not 'planned')
    assert actions["gender"] in ("run", "skip-cached")


def test_unknown_stage_in_config_rejected(tmp_path):
    with pytest.raises(ValueError, match="unknown stage"):
        _cfg(tmp_path, """
            [stages]
            bogus = true
        """)


def test_producer_stages_constant_matches_registry():
    # every producer config key maps to at least one registry stage;
    # topics8 config key maps to topics8_1km + topics8_100m
    registry_names = set(STAGE_NAMES)
    for ps in PRODUCER_STAGES:
        assert ps in registry_names or any(
            n.startswith(ps + "_") for n in registry_names
        ), f"{ps} not found in registry"
    assert "tenure" not in PRODUCER_STAGES
    assert "vacancy" not in PRODUCER_STAGES
    assert "sanity" not in PRODUCER_STAGES


def test_denoise_is_skipped_without_the_switch(tmp_path):
    cfg = _cfg(tmp_path, "")
    actions = {s["name"]: s["action"] for s in plan(cfg)}
    assert actions["denoise"] == "skip-disabled"
    by_name = {s.name: s for s in REGISTRY}
    for name in ("ages_100m", "topics8_100m", "extend_100m"):
        assert "denoise" in by_name[name].deps


AFTER_DENOISE = ("ages_100m", "gemeinde", "gender", "topics8_100m", "aggs", "regiostar", "extend_100m",
                 "tenure", "vacancy")
NOT_AFTER_DENOISE = ("merge", "totals", "ages_1km", "topics8_1km", "extend_1km")


def _finished_run(tmp_path, *, denoise=True):
    """Config of a full run and its output files by name, the later the stage, the newer the file."""
    cfg = _cfg(tmp_path, f"""
        [data]
        version_tag = "{'v4_dn' if denoise else 'v4'}"
        [harmonize]
        derived_tenure = true
        derived_vacancy = true
        [denoise]
        enabled = {str(denoise).lower()}
        [stages]
        """ + "\n".join(f"        {s} = true" for s in PRODUCER_STAGES))
    cfg.work_dir.mkdir(parents=True)
    cfg.outputs_dir.mkdir(parents=True)
    work = [names.work(s, level) for s, levels in (
        ("merge", names.LEVELS), ("denoise", ("100m",)), ("totals", names.LEVELS), ("ages", names.LEVELS),
        ("gemeinde", ("100m",)), ("gender", ("100m",)), ("topics8", ("1km", "100m")),
        ("aggs", ("100m",)), ("regiostar", ("100m",))) for level in levels]
    files = [cfg.work_dir / n for n in work] + [cfg.out_1, cfg.out_100]
    columns = ["M_AGE_0_9_agg", "RegioStaR2", "EigentuemerHH_Tenure_100m-Gitter", "BewohntWhg_Leerstand_100m-Gitter"]
    for i, path in enumerate(files):
        pd.DataFrame({c: [1] for c in columns}).to_parquet(path)
        os.utime(path, (1_000_000 + i, 1_000_000 + i))
    for name in ("09_denoise_model.npz", "09_denoise_report.json"):
        (cfg.work_dir / name).touch()
    return cfg


def _actions(cfg, **kw):
    return {s["name"]: s["action"] for s in plan(cfg, **kw) if s["name"] != "sanity"}  # never cached


def _touch(path, seconds):
    os.utime(path, (1_000_000 + seconds,) * 2)


def test_finished_denoised_run_stays_cached(tmp_path):
    assert set(_actions(_finished_run(tmp_path)).values()) == {"skip-cached"}


def test_stages_older_than_the_denoised_values_are_redone(tmp_path):
    cfg = _finished_run(tmp_path)
    _touch(cfg.work_dir / names.work("denoise", "100m"), 500)
    actions = _actions(cfg)
    assert {n for n, a in actions.items() if a == "run"} == set(AFTER_DENOISE)
    assert {n for n, a in actions.items() if a == "skip-cached"} == {"denoise", *NOT_AFTER_DENOISE}
    # the run broke off after ages_100m: only the stages behind it are still old
    _touch(cfg.work_dir / names.work("ages", "100m"), 501)
    assert {n for n, a in _actions(cfg).items() if a == "run"} == set(AFTER_DENOISE) - {"ages_100m"}
    # stages before the --from window are left alone, as ever
    actions = _actions(cfg, from_stage="aggs")
    assert {n for n, a in actions.items() if a == "run"} == {
        "aggs", "regiostar", "extend_100m", "tenure", "vacancy"}


def test_old_final_output_is_redone(tmp_path):
    cfg = _finished_run(tmp_path)
    _touch(cfg.out_100, 0)
    assert {n for n, a in _actions(cfg).items() if a == "run"} == {"extend_100m", "tenure", "vacancy"}


def test_stages_after_a_denoise_stage_that_has_to_run_are_redone(tmp_path):
    cfg = _finished_run(tmp_path)
    (cfg.work_dir / "09_denoise_report.json").unlink()  # a rerun that broke off while renaming
    assert {n for n, a in _actions(cfg).items() if a == "run"} == {"denoise", *AFTER_DENOISE}


def test_file_ages_are_not_looked_at_without_the_switch(tmp_path):
    cfg = _finished_run(tmp_path, denoise=False)
    _touch(cfg.work_dir / names.work("denoise", "100m"), 500)
    actions = _actions(cfg)
    assert actions.pop("denoise") == "skip-disabled"
    assert set(actions.values()) == {"skip-cached"}
