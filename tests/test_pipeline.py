import itertools
import json
import os
import textwrap

import pandas as pd
import pytest

from cleancensus import names, pipeline
from cleancensus.config import load_config, PRODUCER_STAGES
from cleancensus.denoise_stage import manifest_block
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
FINAL = ("extend_100m", "tenure", "vacancy")
# Stand-in stages: the files each one writes, and the 100 m stages whose values it takes over.
WRITES = {"merge": names.LEVELS, "totals": names.LEVELS, "ages_1km": ("10km", "1km"), "topics8_1km": ("1km",)}
READS = {"ages_100m": ("denoise",), "gemeinde": ("ages_100m",), "gender": ("gemeinde",),
         "topics8_100m": ("gender", "denoise"), "aggs": ("topics8_100m",), "regiostar": ("aggs",),
         "extend_100m": ("regiostar", "denoise"), "tenure": ("extend_100m",), "vacancy": ("extend_100m",)}
COLUMNS = ["M_AGE_0_9_agg", "RegioStaR2", "EigentuemerHH_Tenure_100m-Gitter", "BewohntWhg_Leerstand_100m-Gitter"]


def _run_config(tmp_path, tag="a_dn", enabled=True, **denoise):
    values = "".join(f"{k} = {v}\n" for k, v in denoise.items())
    path = tmp_path / f"{tag}.toml"
    path.write_text(
        f'[data]\nversion_tag = "{tag}"\n[harmonize]\nderived_tenure = true\nderived_vacancy = true\n'
        f"[denoise]\nenabled = {str(enabled).lower()}\n{values}[stages]\n"
        + "".join(f"{s} = true\n" for s in PRODUCER_STAGES), encoding="utf-8")
    return load_config(path)


@pytest.fixture
def run(monkeypatch):
    """``run(cfg, die_in=None, **plan options)`` gives the names of the stages that ran.

    Every file holds the set of noise_sd values that went into it (``_made_with``),
    and is one second newer than the one written before.
    """
    clock = itertools.count(1_000_000)

    def put(path, made_with=()):
        path.parent.mkdir(parents=True, exist_ok=True)
        pd.DataFrame({"made_with": [sorted(made_with)], **{c: [1] for c in COLUMNS}}).to_parquet(path)
        os.utime(path, (next(clock),) * 2)

    def stage(name, cfg):
        if name == "denoise":
            put(cfg.work_dir / "09_denoise_100m.parquet", {cfg.denoise.noise_sd})
            (cfg.work_dir / "09_denoise_model.npz").write_text(str(cfg.denoise.noise_sd))
            (cfg.work_dir / "09_denoise_report.json").write_text(json.dumps({"parameters": cfg.denoise.parameters()}))
        elif name == "extend_1km":
            put(cfg.out_1)
        elif name in READS:
            sources = [pipeline._output_100m(r, cfg) for r in READS[name]]
            put(pipeline._output_100m(name, cfg), set().union(*(_made_with(p) for p in sources if p.exists())))
        else:
            for level in WRITES[name]:
                put(cfg.work_dir / names.work(name.split("_")[0], level))

    monkeypatch.setattr("cleancensus.stages.run_stage_b", lambda cfg: stage("extend_100m", cfg))

    def run(cfg, die_in=None, **kw):
        ran = []
        for step in plan(cfg, **kw):
            name = step["name"]
            if step["action"] != "run" or name == "sanity":
                continue
            if name == die_in:
                break
            if name == "extend_100m":
                pipeline._run_extend_100m(cfg)  # the real one, which also keeps the report
            else:
                stage(name, cfg)
            ran.append(name)
        return ran
    return run


def _made_with(path):
    return set(pd.read_parquet(path)["made_with"].iloc[0])


def _snapshot(tmp_path):
    return {p: p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()}


def test_finished_denoised_run_stays_cached(tmp_path, run):
    cfg = _run_config(tmp_path)
    assert set(run(cfg)) == {s for s in STAGE_NAMES if s != "sanity"}
    assert run(cfg) == []


def test_changed_denoise_values_redo_denoise_and_all_behind_it(tmp_path, run):
    run(_run_config(tmp_path))
    changed = _run_config(tmp_path, noise_sd=2.5)
    assert run(changed) == ["denoise", *AFTER_DENOISE]
    assert _made_with(changed.out_100) == {2.5} and run(changed) == []
    report = changed.work_dir / "09_denoise_report.json"
    report.write_text("{}")  # an older run, which did not record its values
    assert run(changed) == ["denoise", *AFTER_DENOISE]
    report.unlink()  # a rerun that broke off while renaming
    assert run(changed) == ["denoise", *AFTER_DENOISE]


@pytest.mark.parametrize("force", [False, True])
def test_two_tags_never_take_over_each_others_values(tmp_path, run, force):
    a, b = _run_config(tmp_path, "a_dn"), _run_config(tmp_path, "b_dn", noise_sd=2.5)
    run(a)
    run(b, force=force)
    assert _made_with(a.out_100) == {1.385} and _made_with(b.out_100) == {2.5}
    assert manifest_block(b)["noise_sd"] == 2.5
    # only the check of A: its output is untouched and described by its own report
    assert run(a, from_stage="sanity") == []
    assert manifest_block(a) == a.denoise.parameters()
    assert run(a) == ["denoise", *AFTER_DENOISE]
    assert _made_with(a.out_100) == {1.385} and _made_with(b.out_100) == {2.5}
    assert manifest_block(a) == a.denoise.parameters() and manifest_block(b) == b.denoise.parameters()


def test_new_tag_with_equal_values_keeps_model_and_report(tmp_path, run):
    run(_run_config(tmp_path, "a_dn"))
    b = _run_config(tmp_path, "b_dn")
    assert run(b) == ["extend_1km", *FINAL]
    assert (b.outputs_dir / names.denoise_model("b_dn")).read_text() == "1.385"
    report = json.loads((b.outputs_dir / names.denoise_report("b_dn")).read_text())
    assert report["parameters"] == b.denoise.parameters()
    assert not list(b.outputs_dir.glob("*.tmp"))


def test_from_after_denoise_with_foreign_values_is_refused(tmp_path, run):
    a, b = _run_config(tmp_path, "a_dn"), _run_config(tmp_path, "b_dn", noise_sd=2.5)
    run(a)
    before = _snapshot(tmp_path)
    for start in ("totals", "ages", "extend", "vacancy"):
        with pytest.raises(ValueError, match=r"noise_sd 1\.385 -> 2\.5.*--from denoise"):
            run_pipeline(b, force=True, from_stage=start)
    assert _snapshot(tmp_path) == before
    assert run(b, from_stage="sanity") == []
    (a.work_dir / "09_denoise_model.npz").unlink()
    with pytest.raises(ValueError, match="09_denoise_model.npz.*--from denoise"):
        plan(a, force=True, from_stage="extend")
    assert run(b, from_stage="denoise")[0] == "denoise" and _made_with(b.out_100) == {2.5}


def test_resumed_force_run_heals_after_from(tmp_path, run):
    run(_run_config(tmp_path))
    cfg = _run_config(tmp_path, noise_sd=2.5)
    run(cfg, force=True, die_in="ages_100m")
    run(cfg, from_stage="topics8")  # on the ages of the old values
    assert _made_with(cfg.out_100) == {1.385, 2.5}
    # the healing run breaks off as well, after the ages but before the tables
    assert run(cfg, die_in="topics8_100m") == ["ages_100m", "gemeinde", "gender"]
    assert run(cfg) == ["topics8_100m", "aggs", "regiostar", *FINAL]
    assert _made_with(cfg.out_100) == {2.5} and run(cfg) == []


def test_without_the_switch_nothing_of_this_is_looked_at(tmp_path, run, monkeypatch):
    cfg = _run_config(tmp_path, "a", enabled=False)
    ran = run(cfg)
    assert "denoise" not in ran and not list(cfg.outputs_dir.glob("denoise_*"))
    os.utime(cfg.work_dir / names.work("ages", "100m"), (2_000_000,) * 2)
    for name in ("_output_100m", "_denoise_complete"):
        monkeypatch.setattr(pipeline, name, None)  # a call would fail
    assert run(cfg) == [] and run(cfg, from_stage="extend") == []
