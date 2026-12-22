import textwrap

import pytest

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
