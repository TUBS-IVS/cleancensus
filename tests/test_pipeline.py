import itertools
import json
import os
import textwrap
from dataclasses import replace

import pandas as pd
import pytest

from cleancensus import names, pipeline
from cleancensus.cli import main
from cleancensus.config import load_config, PRODUCER_STAGES
from cleancensus.denoise_stage import manifest_block
from cleancensus.pipeline import REGISTRY, STAGE_NAMES, check_extend_inputs, plan, run_pipeline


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


# ---------------------------------------------------------------------------
# extend takes its three input tables from one source
# ---------------------------------------------------------------------------

RAW_STAGES = [s for s in PRODUCER_STAGES if s != "extend"]


def _stages(tmp_path, on, extend=True):
    return _cfg(tmp_path, "[stages]\n" + "".join(f"{s} = true\n" for s in on)
                + f"extend = {str(extend).lower()}\n")


@pytest.mark.parametrize("on,off", [
    ([s for s in RAW_STAGES if s != "regiostar"], ["regiostar"]),
    ([s for s in RAW_STAGES if s != "topics8"], ["topics8"]),
    ([s for s in RAW_STAGES if s != "ages"], ["ages"]),
    (["merge", "totals"], ["ages", "topics8", "regiostar"]),
    (["regiostar"], ["ages", "topics8"]),
])
def test_extend_refuses_tables_from_two_sources(tmp_path, on, off):
    cfg = _stages(tmp_path, on)
    with pytest.raises(ValueError, match="extend would read") as error:
        run_pipeline(cfg)
    assert f"switch on {', '.join(off)}" in str(error.value)
    # The dry run says so, too, instead of showing a plan that cannot run.
    with pytest.raises(ValueError, match="extend would read"):
        main(["--config", str(cfg.config_path), "--dry-run"])


@pytest.mark.parametrize("on,extend", [
    ([], True),                                 # prepared files for all three levels
    (RAW_STAGES, True),
    (["ages", "topics8", "regiostar"], True),   # the other stages are done already
    (["merge", "totals"], False),               # only the raw stages
])
def test_extend_accepts_one_source(tmp_path, on, extend):
    check_extend_inputs(_stages(tmp_path, on, extend))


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
# Stand-in stages: the work files each one writes and the stages whose files it reads. The extend
# stages write the two output files; tenure and vacancy add columns to both, first at 1 km.
WRITES = {"merge": names.LEVELS, "denoise": ("100m",), "totals": names.LEVELS, "ages_1km": ("10km", "1km"),
          "ages_100m": ("100m",), "gemeinde": ("100m",), "gender": ("100m",), "topics8_1km": ("1km",),
          "topics8_100m": ("100m",), "aggs": ("100m",), "regiostar": ("100m",)}
READS = {"merge": (), "denoise": ("merge",), "totals": ("merge",), "ages_1km": ("totals",),
         "ages_100m": ("totals", "ages_1km", "denoise"), "gemeinde": ("ages_100m",), "gender": ("gemeinde",),
         "topics8_1km": ("ages_1km",), "topics8_100m": ("gender", "topics8_1km", "denoise"),
         "aggs": ("topics8_100m",), "regiostar": ("aggs",), "extend_1km": ("ages_1km", "topics8_1km"),
         "extend_100m": ("extend_1km", "regiostar", "denoise")}
ADDS = {"tenure": "EigentuemerHH_Tenure_100m-Gitter", "vacancy": "BewohntWhg_Leerstand_100m-Gitter"}


def _files(name, cfg):
    if name == "topics8_100m" and cfg.mode == "subset":
        path = cfg.work_dir / names.work("topics8", "100m")
        return [path.with_name(path.stem + "_SUBSET.parquet")]
    if name == "extend_1km":
        return [cfg.out_1]
    if name == "extend_100m":
        return [cfg.out_100.with_name(cfg.out_100.stem + "_SUBSET.parquet") if cfg.mode == "subset" else cfg.out_100]
    return [cfg.work_dir / names.work(name.split("_")[0], level) for level in WRITES[name]]


def _run_config(tmp_path, tag="a_dn", enabled=True, subset=False, **denoise):
    values = "".join(f"{k} = {v}\n" for k, v in denoise.items())
    scope = '[scope]\nmode = "subset"\nars_prefixes = ["03101"]\n' if subset else ""
    path = tmp_path / f"{tag}{'_subset' if subset else ''}.toml"
    path.write_text(
        f'[data]\nversion_tag = "{tag}"\n[harmonize]\nderived_tenure = true\nderived_vacancy = true\n'
        f"[denoise]\nenabled = {str(enabled).lower()}\n{values}{scope}[stages]\n"
        + "".join(f"{s} = true\n" for s in PRODUCER_STAGES), encoding="utf-8")
    return load_config(path)


@pytest.fixture
def run(monkeypatch):
    """``run(cfg, die_in=None, raw=1, **plan options)`` gives the names of the stages that ran.

    Every file holds the noise_sd values (``_made_with``) and the versions of the raw data
    (``_raw``) that went into it, and is one second newer than the one written before.
    ``die_in``: this stage fails; with ``others_finish`` all stages not behind it still run.
    """
    clock = itertools.count(1_000_000)

    def put(path, frame):
        path.parent.mkdir(parents=True, exist_ok=True)
        frame.to_parquet(path)
        os.utime(path, (next(clock),) * 2)

    def stage(name, cfg):
        sources = [f for r in READS[name] for f in _files(r, cfg) if f.exists()]
        noise = set().union(*map(_made_with, sources)) | ({cfg.denoise.noise_sd} if name == "denoise" else set())
        raw = set().union(*map(_raw, sources)) | ({run.raw} if name == "merge" else set())
        for path in _files(name, cfg):
            put(path, pd.DataFrame({"made_with": [sorted(noise)], "raw": [sorted(raw)],
                                    "M_AGE_0_9_agg": [1], "RegioStaR2": [1]}))
        if name == "denoise":
            (cfg.work_dir / "09_denoise_model.npz").write_text(str(cfg.denoise.noise_sd))
            (cfg.work_dir / "09_denoise_report.json").write_text(json.dumps({"parameters": cfg.denoise.parameters()}))

    def add_columns(name, cfg):
        for path in _files("extend_1km", cfg) + _files("extend_100m", cfg):
            put(path, pd.read_parquet(path).assign(**{ADDS[name]: 1}))
            if run.fail_between_files:
                raise OSError("disk full")

    monkeypatch.setattr("cleancensus.stages.run_stage_b", lambda cfg: stage("extend_100m", cfg))
    monkeypatch.setattr("cleancensus.tenure.run_tenure", lambda cfg: add_columns("tenure", cfg))
    monkeypatch.setattr("cleancensus.vacancy.run_vacancy", lambda cfg: add_columns("vacancy", cfg))
    real = {s.name: s.run for s in REGISTRY if s.name in FINAL}  # these do more than call the stage

    def run(cfg, die_in=None, others_finish=False, raw=None, **kw):
        run.raw = raw or run.raw
        ran = []
        for step in plan(cfg, **kw):
            name = step["name"]
            if step["action"] != "run" or name == "sanity":
                continue
            if name == die_in and not others_finish:
                break
            if others_finish and (name == die_in or die_in in pipeline._ANCESTORS[name]):
                continue
            real[name](cfg) if name in real else stage(name, cfg)
            ran.append(name)
        return ran
    run.raw, run.fail_between_files = 1, False
    run.stage = lambda name, cfg: real[name](cfg) if name in real else stage(name, cfg)
    return run


def _made_with(path):
    return set(pd.read_parquet(path)["made_with"].iloc[0])


def _raw(path):
    return set(pd.read_parquet(path)["raw"].iloc[0])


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
    ran = run(a)
    if force:  # B has also written the 1 km tables again
        ran.remove("extend_1km")
    assert ran == ["denoise", *AFTER_DENOISE]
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
    regiostar = cfg.work_dir / names.work("regiostar", "100m")
    assert cfg.out_1.stat().st_mtime > regiostar.stat().st_mtime  # the time vacancy wrote it
    os.utime(cfg.work_dir / names.work("ages", "100m"), (2_000_000,) * 2)
    for name in ("_outputs", "_denoise_complete"):
        monkeypatch.setattr(pipeline, name, None)  # a call would fail
    assert run(cfg) == [] and run(cfg, from_stage="extend") == []


@pytest.fixture
def run_real(run, monkeypatch):
    """``run_real(cfg, die_in=None, **options)``: run_pipeline itself, on the stand-in stages of ``run``."""
    def start(cfg, die_in=None, raw=None, **kw):
        run.raw = raw or run.raw
        ran = []

        def stand_in(name):
            def execute(cfg):
                if name == die_in:
                    raise OSError("disk full")
                if name != "sanity":
                    run.stage(name, cfg)
                    ran.append(name)
            return execute
        monkeypatch.setattr(pipeline, "REGISTRY", tuple(replace(s, run=stand_in(s.name)) for s in REGISTRY))
        monkeypatch.setattr(pipeline, "_MAX_PARALLEL", 1)  # in this process, which sees the stand-ins
        if die_in:
            with pytest.raises(OSError, match="disk full"):
                run_pipeline(cfg, **kw)
        else:
            run_pipeline(cfg, **kw)
        return ran
    return start


def _note(cfg):
    return cfg.work_dir / "forced_run.json"


@pytest.mark.parametrize("die_in", ["merge", "ages_100m", "extend_1km", "extend_100m"])
def test_old_files_of_an_interrupted_force_run_are_not_taken_as_finished(tmp_path, run_real, die_in):
    cfg = _run_config(tmp_path, "a", enabled=False)
    run_real(cfg)
    done = run_real(cfg, die_in=die_in, raw=2, force=True)
    before = _snapshot(tmp_path)
    for options in ({}, {"from_stage": "vacancy"}, {"from_stage": "vacancy", "force": True}):
        with pytest.raises(ValueError, match=rf"{die_in}.*--from {die_in} --force, or .*forced_run\.json"):
            run_pipeline(cfg, **options)
    assert _snapshot(tmp_path) == before
    assert run_real(cfg, from_stage="sanity") == []
    again = run_real(cfg, from_stage=die_in, force=True)
    assert set(done) | set(again) == {s for s in STAGE_NAMES if s not in ("sanity", "denoise")}
    assert _raw(cfg.out_1) == _raw(cfg.out_100) == {2}
    assert run_real(cfg) == [] and not _note(cfg).exists()


@pytest.mark.parametrize("die_in, rest", [("tenure", ["tenure", "vacancy"]), ("vacancy", ["vacancy"])])
def test_columns_that_an_interrupted_force_run_did_not_add_follow_by_themselves(tmp_path, run_real, die_in, rest):
    cfg = _run_config(tmp_path, "a", enabled=False)
    run_real(cfg)
    run_real(cfg, die_in=die_in, force=True)  # the files of extend are new and lack them
    assert run_real(cfg) == rest and run_real(cfg) == [] and not _note(cfg).exists()


def test_interrupted_force_run_with_denoising(tmp_path, run_real):
    """Denoising redoes outdated stages by itself, but not merge, before which nothing is newer."""
    cfg = _run_config(tmp_path)
    run_real(cfg)
    run_real(cfg, die_in="merge", raw=2, force=True)
    with pytest.raises(ValueError, match="--from merge --force"):
        run_real(cfg)
    run_real(cfg, die_in="gender", force=True)
    assert run_real(cfg)[0] == "gender"
    assert _raw(cfg.out_100) == {2} and run_real(cfg) == [] and not _note(cfg).exists()


def test_interrupted_force_run_of_another_tag(tmp_path, run_real):
    a, b = (_run_config(tmp_path, tag, enabled=False) for tag in "ab")
    run_real(a)
    run_real(b)
    run_real(a, die_in="extend_1km", force=True)
    assert run_real(b) == []  # the output files of A are not its own
    run_real(a, die_in="gender", force=True)
    with pytest.raises(ValueError, match="gender, topics8_1km.*regiostar. Compute"):
        run_real(b)  # the work files are


def test_national_and_subset_run_do_not_hide_what_the_other_left(tmp_path, run_real):
    national = _run_config(tmp_path, "a", enabled=False)
    subset = _run_config(tmp_path, "a", enabled=False, subset=True)
    run_real(national)
    run_real(subset)
    # the shared 1 km file has lost the added columns
    run_real(subset, die_in="extend_100m", force=True, from_stage="extend")
    with pytest.raises(ValueError, match="tenure, vacancy. Compute them again with --from extend --force, or"):
        run_real(national)
    run_real(subset, force=True, from_stage="extend")
    assert run_real(national) == run_real(subset) == []
    # a subset run cannot write the national tables of topics8
    run_real(national, die_in="topics8_100m", raw=2, force=True)
    with pytest.raises(ValueError, match='--from topics8_100m --force and a config with mode = "national"'):
        run_real(subset)
    run_real(national, from_stage="topics8_100m", force=True)
    assert _raw(national.out_100) == {2} and run_real(national) == []


@pytest.mark.parametrize("start", ["merge", "gender", "topics8"])
def test_subset_run_that_would_mix_new_tables_with_the_old_national_one_is_refused(tmp_path, run_real, start):
    national = _run_config(tmp_path, "a", enabled=False)
    subset = _run_config(tmp_path, "a", enabled=False, subset=True)
    run_real(national)
    before = _snapshot(tmp_path)
    with pytest.raises(ValueError, match='a subset run cannot rebuild them.*"national" first'):
        run_real(subset, raw=2, force=True, from_stage=start)
    assert _snapshot(tmp_path) == before
    assert run_real(subset, force=True, from_stage="aggs")[0] == "aggs" and not _note(subset).exists()


def _stages_config(tmp_path, *stages):
    path = tmp_path / "some_stages.toml"
    path.write_text('[data]\nversion_tag = "a"\n[stages]\n' + "".join(f"{s} = true\n" for s in stages)
                    + f"extend = {str('regiostar' in stages).lower()}\n", encoding="utf-8")
    return load_config(path)


def test_interrupted_force_run_and_a_config_with_fewer_stages(tmp_path, run_real):
    cfg = _run_config(tmp_path, "a", enabled=False)
    run_real(cfg)
    run_real(cfg, die_in="gender", force=True)
    assert run_real(_stages_config(tmp_path, "merge", "totals")) == []  # reads none of the old files
    some = _stages_config(tmp_path, "ages", "topics8", "regiostar")
    with pytest.raises(ValueError, match="--from gender --force and a config with gender = true, aggs = true, or"):
        run_real(some)
    run_real(cfg, from_stage="gender", force=True)
    assert run_real(some) == [] and not _note(cfg).exists()


@pytest.mark.parametrize("broken, start", [("national", "merge"), ("national", "gender"), ("national", "aggs"),
                                           ("national", "extend"), ("subset", "aggs"), ("subset", "extend")])
def test_the_command_in_the_message_always_leads_out(tmp_path, run_real, broken, start):
    """After an interruption at any later stage, both modes run again once the messages were followed."""
    configs = {"national": _run_config(tmp_path, "a", enabled=False),
               "subset": _run_config(tmp_path, "a", enabled=False, subset=True)}
    for cfg in configs.values():
        run_real(cfg)
    behind = STAGE_NAMES[STAGE_NAMES.index("extend_1km" if start == "extend" else start):-1]
    for die_in in [s for s in behind if s != "denoise"]:
        run_real(configs[broken], die_in=die_in, force=True, from_stage=start)
        for mode in ("subset", "national", "subset"):
            try:
                run_real(configs[mode])
            except ValueError as refusal:
                message = str(refusal)
                needed = "national" if 'mode = "national"' in message else mode
                stage = message.split("--from ")[1].split(" --force")[0]
                run_real(configs[needed], force=True, from_stage=stage)
                run_real(configs[mode])
        assert run_real(configs["national"]) == run_real(configs["subset"]) == [], die_in
        assert not _note(cfg).exists(), die_in


def test_force_run_over_work_files_with_their_old_names(tmp_path, run_real):
    cfg = _run_config(tmp_path, "a", enabled=False)
    run_real(cfg)
    new = cfg.work_dir / names.work("aggs", "100m")
    new.rename(new.with_name(names.legacy_aliases(new.name)[0]))
    run_real(cfg, force=True)
    assert not _note(cfg).exists()


def test_failed_tenure_rerun_names_the_way_out(tmp_path, run_real, monkeypatch):
    """--from tenure --force on a finished file fails; the next run must not try the same again."""
    cfg = _run_config(tmp_path, "a", enabled=False)
    run_real(cfg)
    run_real(cfg, die_in="tenure", force=True, from_stage="tenure")
    with pytest.raises(ValueError, match="--from extend --force"):
        run_real(cfg)
    assert run_real(cfg, force=True, from_stage="extend") == ["extend_1km", *FINAL] and run_real(cfg) == []


def test_finished_runs_of_several_tags_and_scopes_stay_cached(tmp_path, run):
    """Tenure and vacancy rewrite the 1 km file, which national and subset runs of a tag share."""
    configs = [_run_config(tmp_path, "a_dn"), _run_config(tmp_path, "a_dn", subset=True),
               _run_config(tmp_path, "b_dn"), _run_config(tmp_path, "s_dn", subset=True)]
    for i, cfg in enumerate(configs):
        assert run(cfg)
        assert [run(c) for c in configs[:i + 1]] == [[]] * (i + 1)


@pytest.mark.parametrize("others_finish", [False, True])
@pytest.mark.parametrize("die_in", [s for s in STAGE_NAMES if s not in ("merge", "sanity")])
def test_resumed_force_run_takes_over_changed_raw_data(tmp_path, run, die_in, others_finish):
    cfg = _run_config(tmp_path)
    run(cfg)
    finished = run(cfg, force=True, raw=2, die_in=die_in, others_finish=others_finish)
    assert not set(finished) & set(run(cfg))
    for name in READS:
        assert all(_raw(f) == {2} for f in _files(name, cfg)), name
    assert run(cfg) == []


def test_new_raw_data_of_one_tag_redo_the_1km_file_of_the_other(tmp_path, run):
    a, b = _run_config(tmp_path, "a_dn"), _run_config(tmp_path, "b_dn")
    run(a)
    run(b, force=True, raw=2)
    assert run(a) == ["extend_1km", *FINAL]
    assert _raw(a.out_1) == _raw(a.out_100) == {2} and run(a) == run(b) == []


def test_added_columns_do_not_hide_an_old_output(tmp_path, run):
    cfg = _run_config(tmp_path)
    run(cfg)
    run(cfg, force=True, raw=2, die_in="extend_100m")
    assert run(cfg, from_stage="tenure") == ["tenure", "vacancy"]
    assert run(cfg) == [*FINAL] and _raw(cfg.out_100) == {2}


def test_tenure_that_fails_between_its_files_is_the_only_stage_redone(tmp_path, run):
    cfg = _run_config(tmp_path)
    run(cfg, die_in="tenure")
    run.fail_between_files = True
    with pytest.raises(OSError):
        run(cfg)
    run.fail_between_files = False
    assert run(cfg) == ["tenure", "vacancy"]


def test_subset_run_never_rebuilds_the_shared_100m_tables(tmp_path, run):
    """In subset mode topics8_100m writes a file of its own, and aggs would read the old one."""
    run(_run_config(tmp_path))
    changed = _run_config(tmp_path, "s_dn", subset=True, noise_sd=2.5)
    before = _snapshot(tmp_path)
    for options in ({}, {"force": True}):
        with pytest.raises(ValueError, match="mode = .national."):
            run_pipeline(changed, **options)
    assert _snapshot(tmp_path) == before
    run(_run_config(tmp_path, "b_dn", noise_sd=2.5))
    assert run(changed) == ["extend_1km", *FINAL]


def test_output_without_its_model_or_report_is_not_finished(tmp_path, run, monkeypatch):
    from cleancensus import denoise_stage
    run(_run_config(tmp_path))
    cfg = _run_config(tmp_path, noise_sd=2.5)

    def full_disk(cfg):
        raise OSError("disk full")
    with monkeypatch.context() as patch:
        patch.setattr(denoise_stage, "keep_with_outputs", full_disk)
        with pytest.raises(OSError):
            run(cfg)
    # the old model stays until it is replaced; without the report the output is unfinished
    assert _made_with(cfg.out_100) == {2.5} and not list(cfg.outputs_dir.glob("denoise_report_*"))
    assert run(cfg) == [*FINAL]
    assert manifest_block(cfg)["noise_sd"] == 2.5
    for name in (names.denoise_model("a_dn"), names.denoise_report("a_dn")):
        (cfg.outputs_dir / name).unlink()
        assert run(cfg) == [*FINAL] and run(cfg) == []


def test_failed_extend_keeps_the_model_that_model_path_names(tmp_path, run, monkeypatch):
    first = _run_config(tmp_path)
    run(first)
    model = first.outputs_dir / names.denoise_model("a_dn")
    report = first.outputs_dir / names.denoise_report("a_dn")
    old = model.read_bytes()
    cfg = _run_config(tmp_path, model_path=f'"{model.as_posix()}"')

    def broken(cfg):
        raise OSError("stage failed")
    monkeypatch.setattr("cleancensus.stages.run_stage_b", broken)
    with pytest.raises(OSError, match="stage failed"):
        pipeline._run_extend_100m(cfg)
    assert model.read_bytes() == old and not report.exists()
    assert {s["name"]: s["action"] for s in plan(cfg)}["extend_100m"] == "run"


def test_national_and_subset_output_of_a_tag_keep_their_own_report(tmp_path, run):
    national, subset = _run_config(tmp_path), _run_config(tmp_path, subset=True, noise_sd=2.5)
    run(national)
    run(_run_config(tmp_path, "b_dn", noise_sd=2.5))
    assert run(subset) == [*FINAL]
    assert manifest_block(national)["noise_sd"] == 1.385 and manifest_block(subset)["noise_sd"] == 2.5
    assert (national.outputs_dir / names.denoise_model("a_dn", subset=True)).read_text() == "2.5"
