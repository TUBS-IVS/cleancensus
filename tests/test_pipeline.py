import dataclasses
import importlib
import itertools
import json
import os
import textwrap
from dataclasses import replace

import pandas as pd
import pytest

from cleancensus import names, pipeline
from cleancensus.ages_stage import make_infr_bins
from cleancensus.cli import main
from cleancensus.config import load_config, PRODUCER_STAGES
from cleancensus.denoise_stage import manifest_block
from cleancensus.gemeinde_stage import ARS_SINCE_VG250
from cleancensus.harmonization import build_topic_specs_for_level
from cleancensus.pipeline import REGISTRY, STAGE_NAMES, check_extend_inputs, plan, run_pipeline
from cleancensus.stages import extend_fit, read_fit, write_frame
from cleancensus.tenure import tenure_fit
from cleancensus.vacancy import vacancy_fit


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


def test_default_plan_runs_extend_and_what_follows(tmp_path):
    # no data files in a fresh tmp inputs dir -> extend would run, and tenure, vacancy and sanity after it
    cfg = _cfg(tmp_path, """
        [data]
        inputs_dir = "in"
        outputs_dir = "out"
    """)
    actions = {s["name"]: s["action"] for s in plan(cfg)}
    assert actions["extend_1km"] == "run"
    assert actions["extend_100m"] == "run"
    assert actions["tenure"] == "run"
    assert actions["vacancy"] == "run"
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
    return _cfg(tmp_path, "[denoise]\nenabled = false\n[stages]\n" + "".join(f"{s} = true\n" for s in on)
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


def test_denoise_is_skipped_on_prepared_inputs(tmp_path):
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


SETTINGS = {"tenure": tenure_fit, "vacancy": vacancy_fit}


def _added(stage, level):
    """A column that the stage adds to the output file of this level."""
    return ADDS[stage].replace("100m", level)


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
    (``_raw``) that went into it, and is one second newer than the one written before. All
    hold the same ages, with the fine age groups at 10 km and 1 km.
    ``die_in``: this stage fails; with ``others_finish`` all stages not behind it still run.
    """
    clock = itertools.count(1_000_000)

    def put(path, frame, fit=None):
        path.parent.mkdir(parents=True, exist_ok=True)
        write_frame(frame, path, fit) if fit else frame.to_parquet(path)
        os.utime(path, (next(clock),) * 2)

    def stage(name, cfg):
        sources = [f for r in READS[name] for f in _files(r, cfg) if f.exists()]
        noise = set().union(*map(_made_with, sources)) | ({cfg.denoise.noise_sd} if name == "denoise" else set())
        raw = set().union(*map(_raw, sources)) | ({run.raw} if name == "merge" else set())
        for path in _files(name, cfg):
            fine = [c for level in ("10km", "1km") if f"_{level}" in path.name for c in make_infr_bins(level).cols_to_ranges]
            put(path, pd.DataFrame({"made_with": [sorted(noise)], "raw": [sorted(raw)],
                                    "M_AGE_0_9_agg": [1], "RegioStaR2": [1], "GITTER_ID_1km": ["a"],
                                    "AGE_16": [1.0], "AGE_17": [1.0], **dict.fromkeys(fine, 1.0)}),
                extend_fit(cfg, name.split("_")[1]) if name.startswith("extend") else None)
        if name == "denoise":
            (cfg.work_dir / "09_denoise_model.npz").write_text(str(cfg.denoise.noise_sd))
            (cfg.work_dir / "09_denoise_report.json").write_text(json.dumps({"parameters": cfg.denoise.parameters()}))

    def add_columns(name, cfg):
        own = SETTINGS[name](cfg)
        for level in ("1km", "100m"):
            path, = _files(f"extend_{level}", cfg)
            put(path, pd.read_parquet(path).assign(**{_added(name, level): 1}), {**read_fit(path), **own})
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
    """--from tenure --force broke off: the 1 km and the 100 m file can hold columns of different runs."""
    cfg = _run_config(tmp_path, "a", enabled=False)
    run_real(cfg)
    run_real(cfg, die_in="tenure", force=True, from_stage="tenure")
    with pytest.raises(ValueError, match="--from extend --force"):
        run_real(cfg)
    assert run_real(cfg, force=True, from_stage="extend") == ["extend_1km", *FINAL] and run_real(cfg) == []


@pytest.mark.parametrize("setting, missing, again", [
    ("owner_quote_dash_as_zero", None, ["tenure", "vacancy"]),
    ("owner_quote_dash_as_zero", "vacancy", ["tenure", "vacancy"]),
    ("vacancy_gaps_from_households", None, ["vacancy"]),
    ("vacancy_gaps_from_households", "tenure", ["tenure", "vacancy"])])
def test_another_rule_for_added_columns_does_not_repeat_extend(tmp_path, run_real, setting, missing, again):
    """One command is enough, also if the files do not have the columns of the stage ``missing`` yet."""
    cfg = replace(_run_config(tmp_path, "a", enabled=False), **{setting: True})
    run_real(replace(cfg, **{setting: False}, **({f"derived_{missing}": False} if missing else {})))
    with pytest.raises(ValueError, match=f"{setting} is false in the file.*--from {again[0]} --force"):
        run_real(cfg)
    assert run_real(cfg, force=True, from_stage=again[0]) == again and run_real(cfg) == []


@pytest.mark.parametrize("keep_old_files", [False, True])
def test_interrupted_force_run_on_tables_with_ages_of_the_other_fit(tmp_path, run_real, keep_old_files):
    """The tables behind the interruption are from before the --force run and have the former ages: two
    checks apply. Each names a command that leads out, the one on the interruption first."""
    cfg = _run_config(tmp_path, "a", enabled=False)
    run_real(cfg, die_in="extend_1km")  # the output files are still to be made from these tables
    for stage in ("gemeinde", "gender", "topics8", "aggs", "regiostar"):
        path = cfg.work_dir / names.work(stage, "100m")
        pd.read_parquet(path).assign(AGE_16=2.0).to_parquet(path)
    with pytest.raises(ValueError, match="holds other ages than .*--from gemeinde --force"):
        run_real(cfg)
    run_real(cfg, die_in="gender", force=True, from_stage="gemeinde")

    expected = "a --force run was interrupted.*--from gender --force, or keep the old files by deleting"
    with pytest.raises(ValueError, match=expected):
        run_real(cfg)
    if keep_old_files:  # the other way out of the first message leads to the second check
        _note(cfg).unlink()
        with pytest.raises(ValueError, match="holds other ages than .*--from gender --force"):
            run_real(cfg)
    assert run_real(cfg, from_stage="gender", force=True)[0] == "gender"
    assert run_real(cfg) == [] and not _note(cfg).exists()


def test_sanity_does_not_describe_an_old_file_of_an_interrupted_force_run_by_new_settings(tmp_path, run_real):
    """The interruption alone would only be a warning, but the manifest names the settings of the config."""
    former = replace(_run_config(tmp_path, "a", enabled=False), full_weight_dwelling_types=False)
    cfg = replace(former, full_weight_dwelling_types=True)
    run_real(former)
    run_real(cfg, die_in="extend_100m", force=True, from_stage="extend")
    with pytest.raises(ValueError, match=f"{cfg.out_100.name}.*full_weight_dwelling_types is false in the file"
                                         ".*--from extend --force"):
        run_real(cfg, from_stage="sanity")
    with pytest.raises(ValueError, match="a --force run was interrupted.*--from extend_100m --force"):
        run_real(cfg)
    assert run_real(cfg, from_stage="extend_100m", force=True) == [*FINAL] and run_real(cfg) == []
    assert run_real(cfg, from_stage="sanity") == []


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


# --- cached country-of-birth files of the other fit ------------------------------------------

def _put_births(cfg, level, *, two_level, foreign=20.0, name=None):
    """A topics8 work file as the two-step or the former fit leaves it: 100 persons per cell.

    All tables hold the same ages, also the 1 km age table they belong to.
    """
    spec = next(s for s in build_topic_specs_for_level(level) if s.name == "Geburtsland")
    values = [100 - foreign, foreign] + [foreign / 4] * 4
    if not two_level:
        values = [v * 100 / (100 + foreign) for v in values]  # all six add up to the persons
    frame = pd.DataFrame([values] * 3, columns=spec.child_cat_cols, dtype="float32")
    frame[spec.child_row_total_col + "_adj"] = 100.0
    ages = pd.DataFrame({"GITTER_ID_1km": ["a", "b", "c"], "AGE_16": 1.0, "AGE_17": 1.0})
    frame[ages.columns] = ages
    cfg.work_dir.mkdir(parents=True, exist_ok=True)
    ages.to_parquet(cfg.work_dir / names.work("ages", "1km"))
    path = cfg.work_dir / (name or names.work("topics8", level))
    frame.to_parquet(path)
    return path


def _birth_config(tmp_path, two_level, *, topics8=True, extra=""):
    """Without the fine age groups: the 1 km tables of ``_put_births`` do not have them."""
    return _cfg(tmp_path, f"[harmonize]\nfine_age_groups = false\ntwo_level_topics = {str(two_level).lower()}\n"
                          "derived_tenure = false\nderived_vacancy = false\n"
                          f"[stages]\ntopics8 = {str(topics8).lower()}\naggs = true\n{extra}\n")


@pytest.mark.parametrize("level", ["1km", "100m"])
@pytest.mark.parametrize("wanted", [True, False])
def test_cached_births_of_the_other_fit_are_refused(tmp_path, level, wanted):
    cfg = _birth_config(tmp_path, wanted)
    paths = {lv: _put_births(cfg, lv, two_level=wanted if lv != level else not wanted) for lv in ("1km", "100m")}
    with pytest.raises(ValueError) as error:
        plan(cfg)
    message = str(error.value)
    assert str(paths[level]) in message
    assert "--from topics8 --force" in message
    assert f"two_level_topics = {str(not wanted).lower()}" in message
    # the first way out is open, and so is the second
    plan(cfg, force=True, from_stage="topics8")
    for lv in ("1km", "100m"):
        _put_births(cfg, lv, two_level=not wanted)
    plan(_birth_config(tmp_path, not wanted))


def test_cached_births_are_checked_under_the_old_file_name_and_before_the_from_window(tmp_path):
    cfg = _birth_config(tmp_path, True)
    path = _put_births(cfg, "100m", two_level=False, name=names.legacy_aliases("06_topics8_100m.parquet")[0])
    for options in ({}, {"from_stage": "extend"}):
        with pytest.raises(ValueError, match=path.name):
            plan(cfg, **options)


@pytest.mark.parametrize("wanted", [True, False])
def test_cached_births_that_fit_are_accepted(tmp_path, wanted):
    cfg = _birth_config(tmp_path, wanted)
    for foreign in (20.0, 0.0):
        for level in ("1km", "100m"):
            # without foreign-born persons both fits give the same values
            _put_births(cfg, level, two_level=wanted if foreign else not wanted, foreign=foreign)
        actions = {s["name"]: s["action"] for s in plan(cfg)}
        assert actions["topics8_1km"] == actions["topics8_100m"] == "skip-cached"
        assert actions["aggs"] == "run"


def test_cached_births_do_not_matter_if_nothing_is_built_on_them(tmp_path):
    cfg = _birth_config(tmp_path, True)
    _put_births(cfg, "1km", two_level=False)
    _put_births(cfg, "100m", two_level=False)
    plan(cfg, from_stage="sanity")
    # extend alone, on prepared inputs: nothing reads the work files
    cfg = _birth_config(tmp_path, True, topics8=False)
    plan(dataclasses.replace(cfg, stages={**cfg.stages, "aggs": False}))


def test_subset_run_checks_the_national_births_that_aggs_reads(tmp_path):
    """In subset mode topics8_100m writes a file of its own, which no later stage reads."""
    cfg = _birth_config(tmp_path, True, extra='[scope]\nmode = "subset"\nars_prefixes = ["03101"]')
    _put_births(cfg, "1km", two_level=True)
    national = _put_births(cfg, "100m", two_level=True)
    _put_births(cfg, "100m", two_level=False, name="06_topics8_100m_SUBSET.parquet")
    plan(cfg)
    _put_births(cfg, "100m", two_level=False)
    for options in ({}, {"force": True, "from_stage": "topics8"}):
        with pytest.raises(ValueError, match='mode = "national"') as error:
            plan(cfg, **options)
        assert str(national) in str(error.value)


def test_unreadable_or_foreign_birth_file(tmp_path):
    cfg = _birth_config(tmp_path, True)
    path = _put_births(cfg, "1km", two_level=True)
    pd.DataFrame({"other": [1]}).to_parquet(path)
    plan(cfg)  # no country of birth in it: not judged
    path.write_text("not a parquet file")
    with pytest.raises(ValueError, match=path.name):
        plan(cfg)


def test_resumed_run_does_not_take_over_births_of_the_other_fit_from_later_tables(tmp_path):
    """A forced run broke off after topics8: aggs and regiostar still hold the former fit."""
    cfg = _birth_config(tmp_path, True, extra="regiostar = true")
    old = {s: names.work(s, "100m") for s in ("aggs", "regiostar")}

    def put(stage, two_level):
        path = _put_births(cfg, "100m", two_level=two_level, name=old[stage])
        pd.read_parquet(path).assign(M_AGE_0_9_agg=1, RegioStaR2=1).to_parquet(path)

    _put_births(cfg, "1km", two_level=True)
    _put_births(cfg, "100m", two_level=True)
    for stage in old:
        put(stage, False)
    assert not cfg.out_100.exists()
    for stage in old:  # the command in the message starts at the first table that is old
        with pytest.raises(ValueError, match=f"{old[stage]}.*--from {stage} --force") as error:
            plan(cfg)
        assert "two_level_topics = false" in str(error.value)
        actions = {s["name"]: s["action"] for s in plan(cfg, force=True, from_stage=stage)}
        assert actions["topics8_100m"] == "skip-cached"
        assert actions[stage] == actions["regiostar"] == actions["extend_100m"] == "run"
        put(stage, True)
    plan(cfg)

    # aggs cannot be computed again before the missing table it reads
    put("aggs", False)
    (cfg.work_dir / names.work("topics8", "100m")).unlink()
    with pytest.raises(ValueError, match=f"{old['aggs']}.*--from topics8 --force"):
        plan(cfg)
    # a table of a stage that is switched off is not judged
    plan(dataclasses.replace(cfg, stages={**cfg.stages, "topics8": False, "aggs": False}))


@pytest.mark.parametrize("off, old, needed", [
    (("topics8",), ("topics8_100m",), "topics8"),                  # aggs would copy the table of topics8
    (("topics8",), ("topics8_100m", "aggs", "regiostar"), "topics8"),  # so would a repeated aggs
    (("topics8", "aggs"), ("aggs",), "aggs"),                      # regiostar would copy the table of aggs
    (("topics8", "aggs"), ("topics8_100m", "aggs"), "topics8"),
])
def test_old_births_of_a_stage_that_is_off_are_refused_if_a_running_stage_reads_them(tmp_path, off, old, needed):
    def put(two_level, stages):
        for stage in stages:
            path = _put_births(cfg, "100m", two_level=two_level, name=names.work(stage.split("_")[0], "100m"))
            if stage != "topics8_100m":
                pd.read_parquet(path).assign(M_AGE_0_9_agg=1, RegioStaR2=1).to_parquet(path)

    cfg = _birth_config(tmp_path, True, extra="regiostar = true")
    everything_on = cfg.stages
    cfg = dataclasses.replace(cfg, stages={**cfg.stages, **dict.fromkeys(off, False)})
    _put_births(cfg, "1km", two_level=True)
    put(True, ["topics8_100m"])
    put(False, old)
    with pytest.raises(ValueError, match=f"--from {needed} --force") as error:
        plan(cfg)
    message = str(error.value)
    to_switch_on = [s for s in off if f"{s} = true" in message]
    assert needed in to_switch_on and "[stages]" in message
    # the hint works
    cfg = dataclasses.replace(cfg, stages={**cfg.stages, **dict.fromkeys(to_switch_on, True)})
    plan(cfg, force=True, from_stage=needed)
    put(True, old)
    plan(dataclasses.replace(cfg, stages=everything_on))


def test_damaged_birth_table_is_named(tmp_path):
    """Intact schema, damaged data: pyarrow raises OSError and does not name the file."""
    cfg = _birth_config(tmp_path, True)
    path = _put_births(cfg, "1km", two_level=True)
    data = bytearray(path.read_bytes())
    data[20:200] = b"x" * 180
    path.write_bytes(data)
    with pytest.raises(OSError):
        pd.read_parquet(path)
    with pytest.raises(ValueError, match=path.name):
        plan(cfg)


# --- cached or prepared household tables of the other rules --------------------------------------

HOUSEHOLD_STAGES = ("topics8_1km", "topics8_100m", "aggs", "regiostar")
HOUSEHOLD_SWITCHES = ("fill_hidden_cells", "shared_household_groups")


def _household_config(tmp_path, *, off=(), extra="", **switches):
    cfg = _birth_config(tmp_path, True, extra=f"regiostar = true\n{extra}")
    return dataclasses.replace(cfg, stages={**cfg.stages, **dict.fromkeys(off, False)}, **switches)


def _household_columns(level):
    """What the two rules show in: residents, published and adjusted households, both one-person columns."""
    size, living = (next(s for s in build_topic_specs_for_level(level) if s.name == name)
                    for name in ("Haushaltsgroesse", "Lebensform"))
    total = size.child_row_total_col
    return [f"Einwohner_Bevoelkerungszahl_{level}-Gitter", total, f"{total}_adj",
            size.child_cat_cols[0], living.child_cat_cols[0]]


def _put_households(cfg, stage, *, fill_hidden_cells=True, shared_household_groups=True, prepared=False,
                    residents=4.0, without=(), singles=True):
    """A table as the stage leaves it with these switches. ``prepared``: the input file of extend at this level."""
    level = "1km" if stage == "topics8_1km" else "100m"
    path = _put_births(cfg, level, two_level=True, name=names.work(stage.split("_")[0], level))
    households = pd.DataFrame(dict(zip(_household_columns(level), (
        [residents, 9.0, 9.0], [None, 4.0, 5.0], [1.3 * fill_hidden_cells, 4.0, 5.0],
        [0.2 * singles, singles * 1.0, singles * 1.0],
        [0.2 * singles, singles * 1.0, singles * (1.0 if shared_household_groups else 2.0)]))))
    frame = pd.read_parquet(path).assign(M_AGE_0_9_agg=1, RegioStaR2=1).join(households.drop(columns=list(without)))
    if prepared:
        path = cfg.path_1 if level == "1km" else cfg.path_100
        path.parent.mkdir(parents=True, exist_ok=True)
    frame.to_parquet(path)
    return path


@pytest.mark.parametrize("wanted", [True, False])
@pytest.mark.parametrize("switch", HOUSEHOLD_SWITCHES)
@pytest.mark.parametrize("first", HOUSEHOLD_STAGES)
def test_cached_household_tables_of_the_other_rule_are_refused(tmp_path, first, switch, wanted):
    cfg = _household_config(tmp_path, **{switch: wanted})
    other = {switch: not wanted}
    old = HOUSEHOLD_STAGES[HOUSEHOLD_STAGES.index(first):]
    path = {s: _put_households(cfg, s, **(other if s in old else {switch: wanted})) for s in HOUSEHOLD_STAGES}
    start = first.split("_")[0]
    for options in ({}, {"from_stage": "extend"}):
        message = _refusal(cfg, **options)
        assert str(path[first]) in message and f"--from {start} --force" in message
        assert f"with {switch} = {str(not wanted).lower()}, but" in message
        assert f"[harmonize] {switch} = {str(not wanted).lower()}" in message
        assert not any(s in message for s in HOUSEHOLD_SWITCHES if s != switch)
    # both ways out
    plan(cfg, force=True, from_stage=start)
    for stage in HOUSEHOLD_STAGES:
        _put_households(cfg, stage, **other)
    plan(dataclasses.replace(cfg, **other))


def test_one_message_names_both_household_rules(tmp_path):
    cfg = _household_config(tmp_path)
    for stage in HOUSEHOLD_STAGES:
        _put_households(cfg, stage, **dict.fromkeys(HOUSEHOLD_SWITCHES, False))
    message = _refusal(cfg)
    assert "with fill_hidden_cells = false, shared_household_groups = false, but" in message
    assert "[harmonize] fill_hidden_cells = false, shared_household_groups = false" in message


def test_household_tables_that_show_no_other_rule_are_accepted(tmp_path, caplog):
    for switches in (dict.fromkeys(HOUSEHOLD_SWITCHES, False), {}):
        cfg = _household_config(tmp_path, **switches)
        for stage in HOUSEHOLD_STAGES:
            _put_households(cfg, stage, **switches)
        plan(cfg)
    # a table without any row that the first rule could fill
    _put_households(cfg, "topics8_100m", residents=0.0, fill_hidden_cells=False)
    plan(cfg)
    assert "household tables are not checked" not in caplog.text


@pytest.mark.parametrize("column, switch", zip(range(5), ["fill_hidden_cells"] * 3 + ["shared_household_groups"] * 2))
def test_household_tables_that_lack_a_column_only_get_a_warning(tmp_path, caplog, column, switch):
    cfg = _household_config(tmp_path)
    for stage in HOUSEHOLD_STAGES:
        _put_households(cfg, stage)
    missing = _household_columns("100m")[column]
    path = _put_households(cfg, "aggs", without=[missing], **{switch: False})
    plan(cfg)
    warning, = [r.getMessage() for r in caplog.records if "household tables are not checked" in r.getMessage()]
    assert str(path) in warning and missing in warning and switch in warning


@pytest.mark.parametrize("wanted", [True, False])
@pytest.mark.parametrize("switch", HOUSEHOLD_SWITCHES)
@pytest.mark.parametrize("old", ["topics8_1km", "regiostar"])
def test_prepared_household_tables_of_the_other_rule_are_refused(tmp_path, old, switch, wanted):
    """No stage of the config writes them, so the message names no stage to start from."""
    cfg = _household_config(tmp_path, off=RAW_STAGES, **{switch: wanted})
    other = {switch: not wanted}
    path = {s: _put_households(cfg, s, prepared=True, **(other if s == old else {switch: wanted}))
            for s in ("topics8_1km", "regiostar")}
    for options in ({}, {"force": True, "from_stage": "extend"}):
        message = _refusal(cfg, **options)
        assert str(path[old]) in message and "current version" in message and "--from" not in message
        assert f"[harmonize] {switch} = {str(not wanted).lower()}" in message
    # nothing reads them
    plan(cfg, from_stage="sanity")
    plan(dataclasses.replace(cfg, stages={**cfg.stages, "extend": False}))
    # both ways out
    _put_households(cfg, old, prepared=True, **{switch: wanted})
    plan(cfg)
    for stage in path:
        _put_households(cfg, stage, prepared=True, **other)
    plan(dataclasses.replace(cfg, **other))


@pytest.mark.parametrize("wanted", [True, False])
def test_household_tables_without_one_person_households_are_accepted_either_way(tmp_path, wanted):
    """No row tells the shared groups there: neither switch is refused."""
    cfg = _household_config(tmp_path, shared_household_groups=wanted)
    for stage in HOUSEHOLD_STAGES:
        _put_households(cfg, stage, singles=False)
    plan(cfg)


def test_a_finished_1km_file_leaves_only_the_prepared_100m_table_to_check(tmp_path):
    cfg = _household_config(tmp_path, off=RAW_STAGES)
    _put_households(cfg, "topics8_1km", prepared=True, fill_hidden_cells=False)
    path = _put_households(cfg, "regiostar", prepared=True)
    _put_output(cfg, "1km", extend_fit(cfg, "1km"))
    plan(cfg)
    _put_households(cfg, "regiostar", prepared=True, fill_hidden_cells=False)
    assert str(path) in _refusal(cfg)


def test_household_tables_are_read_once_and_only_if_the_run_uses_them(tmp_path, monkeypatch):
    read = []
    for module, name in (("hidden_cells", "is_filled"), ("shared_groups", "is_shared")):
        real = getattr(importlib.import_module(f"cleancensus.{module}"), name)
        monkeypatch.setattr(f"cleancensus.{module}.{name}",
                            lambda path, level, real=real, name=name: read.append((name, path)) or real(path, level))
    cfg = _household_config(tmp_path)
    for stage in HOUSEHOLD_STAGES:
        for prepared in (True, False):
            _put_households(cfg, stage, prepared=prepared, fill_hidden_cells=False)
    plan(cfg, force=True, from_stage="topics8")
    plan(cfg, from_stage="sanity")
    assert not read
    _refusal(cfg)
    assert read and len(read) == len(set(read)) and not any(path.parent == cfg.inputs_dir for _, path in read)


# --- cached files with municipal keys from before the correction --------------------------------

KEY_STAGES = ("gemeinde", "gender", "topics8", "aggs", "regiostar")


def _key_config(tmp_path, off=(), extra=""):
    return _cfg(tmp_path, "[harmonize]\nfine_age_groups = false\nderived_tenure = false\nderived_vacancy = false\n[stages]\n"
                + "".join(f"{s} = true\n" for s in KEY_STAGES if s not in off) + extra)


def _put_keys(cfg, old=()):
    """All 100 m work files that carry the municipal key; those of ``old`` with the key of 1 January 2022."""
    for stage in KEY_STAGES:
        frame = pd.DataFrame({"GITTER_ID_1km": ["a", "b", "c"], "AGE_16": 1.0, "AGE_17": 1.0,
                              "M_AGE_0_9_agg": 1, "RegioStaR2": 1})
        _put_births(cfg, "1km", two_level=True)
        frame["RegionalSchlüssel_ARS"] = ["031010000000", None, "120735310440" if stage in old else "120735051440"]
        frame.to_parquet(cfg.work_dir / names.work(stage, "100m"))


@pytest.mark.parametrize("first", KEY_STAGES)
def test_cached_tables_with_old_municipal_keys_are_refused(tmp_path, first):
    cfg = _key_config(tmp_path)
    _put_keys(cfg)
    plan(cfg)
    _put_keys(cfg, old=KEY_STAGES[KEY_STAGES.index(first):])
    path = cfg.work_dir / names.work(first, "100m")
    for options in ({}, {"from_stage": "extend"}):
        message = _refusal(cfg, **options)
        assert str(path) in message and f"--from {first} --force" in message
    assert plan(cfg, force=True, from_stage=first)
    plan(cfg, from_stage="sanity")  # nothing is built on them


def test_the_way_out_of_old_municipal_keys_starts_where_they_come_from(tmp_path):
    cfg = _key_config(tmp_path, off=("gemeinde",))
    _put_keys(cfg, old=KEY_STAGES)
    assert "with gemeinde = true in [stages] and --from gemeinde --force" in _refusal(cfg)
    subset = _key_config(tmp_path, extra='[scope]\nmode = "subset"\nars_prefixes = ["12073"]\n')
    assert '--from gemeinde --force and a config with mode = "national"' in _refusal(subset)
    plan(dataclasses.replace(cfg, stages={**cfg.stages, **dict.fromkeys(KEY_STAGES, False)}))  # prepared inputs


@pytest.mark.parametrize("old, new", ARS_SINCE_VG250.items())
def test_every_corrected_municipal_key_is_noticed(tmp_path, old, new):
    cfg = _key_config(tmp_path)
    for key in (new, old):
        _put_keys(cfg)
        path = cfg.work_dir / names.work("gemeinde", "100m")
        pd.read_parquet(path).assign(**{"RegionalSchlüssel_ARS": ["031010000000", None, key]}).to_parquet(path)
        if key == new:
            plan(cfg)
    assert str(path) in _refusal(cfg)


def _put_finished(cfg, key):
    """Finished output files; the 100 m file carries the municipal key as the extend stage leaves it (None: not)."""
    for level, path in (("1km", cfg.out_1), ("100m", _files("extend_100m", cfg)[0])):
        path.parent.mkdir(parents=True, exist_ok=True)
        frame = pd.DataFrame({"x": [1.0]})
        if level == "100m" and key:
            frame["RegionalSchlüssel_ARS"] = key
        write_frame(frame, path, extend_fit(cfg, level))
    return path


@pytest.mark.parametrize("tenure", [True, False])
def test_a_finished_output_with_old_municipal_keys_is_refused(tmp_path, tenure):
    """The work files are corrected, the output is not: tenure or only the checks would build on it."""
    cfg = dataclasses.replace(_key_config(tmp_path), derived_tenure=tenure)
    _put_keys(cfg)
    _put_finished(cfg, "120735051440")
    plan(cfg)
    path = _put_finished(cfg, "120735310440")
    for options in ({}, {"from_stage": "sanity"}, {"from_stage": "vacancy"}):
        message = _refusal(cfg, **options)
        # extend needs the stage ages switched on as well, see test_extend_refuses_tables_from_two_sources
        assert str(path) in message and "with ages = true in [stages] and --from gemeinde --force" in message
    off = dataclasses.replace(cfg, stages={**cfg.stages, "gender": False, "extend": False})
    assert "with ages = true, gender = true, extend = true in [stages] and --from gemeinde --force" in _refusal(off)
    # what replaces the file is accepted, and so is a run that does not touch it
    for start in ("gemeinde", "extend"):
        plan(cfg, force=True, from_stage=start)
    plan(dataclasses.replace(cfg, derived_tenure=False, sanity="skip"))


def test_a_finished_output_whose_municipal_keys_no_stage_can_correct(tmp_path, caplog):
    cfg = _key_config(tmp_path)
    _put_keys(cfg)
    path = _put_finished(cfg, None)
    plan(cfg)
    assert f"{path} has no column" in caplog.text
    # extend read a prepared table: repeating the stages would not change it
    prepared = _key_config(tmp_path, off=KEY_STAGES)
    path = _put_finished(prepared, "120735310440")
    caplog.clear()
    plan(prepared)
    assert f"{path} holds municipal keys of 1 January 2022" in caplog.text
    # a subset file never carries the key
    subset = _key_config(tmp_path, extra='[scope]\nmode = "subset"\nars_prefixes = ["12073"]\n')
    path = _put_finished(subset, None)
    caplog.clear()
    plan(subset)
    assert path.name not in caplog.text


# --- output files of another fit ---------------------------------------------------------------

FORMER = {"two_level_topics": False, "full_weight_dwelling_types": False, "building_types_from_dwellings": False,
          "fill_hidden_cells": False, "residents_outside_households": False, "shared_household_groups": False,
          "expected_owners": False}
NEW = {name: True for name in FORMER}


def _linked(setting, value):
    """expected_owners follows the reading of the dash: a test that sets one sets both."""
    return {"expected_owners": value} if setting == "owner_quote_dash_as_zero" else {}


def _output_config(tmp_path, settings, *, subset=False, extend=True):
    """Without owners and vacant dwellings unless ``settings`` asks for them."""
    settings = {"derived_tenure": False, "derived_vacancy": False, **settings}
    scope = '[scope]\nmode = "subset"\nars_prefixes = ["03101"]\n' if subset else ""
    return _cfg(tmp_path, "[harmonize]\n" + "".join(f"{k} = {str(v).lower()}\n" for k, v in settings.items())
                + scope + f"[stages]\nextend = {str(extend).lower()}\n")


def _put_output(cfg, level, fit, column="x"):
    """An output file with the settings ``fit``; None: a file from before the settings were stored."""
    path = cfg.out_1 if level == "1km" else _files("extend_100m", cfg)[0]
    path.parent.mkdir(parents=True, exist_ok=True)
    frame = pd.DataFrame({column: [1.0]})
    frame.to_parquet(path) if fit is None else write_frame(frame, path, fit)
    return path


def _refusal(cfg, **options):
    with pytest.raises(ValueError) as error:
        plan(cfg, **options)
    return str(error.value)


@pytest.mark.parametrize("subset", [False, True])
@pytest.mark.parametrize("in_file, wanted", [(FORMER, NEW), (NEW, FORMER), (None, NEW)])
def test_100m_fit_on_a_1km_output_of_the_other_fit_is_refused(tmp_path, in_file, wanted, subset):
    """A run broke off between the two extend stages, or the national run of the tag wrote the 1 km file."""
    cfg = _output_config(tmp_path, wanted, subset=subset)
    path = _put_output(cfg, "1km", in_file)
    message = _refusal(cfg)
    assert str(path) in message and "--from extend --force" in message
    for name, value in wanted.items():
        if name in ("residents_outside_households", "expected_owners"):  # not stored in the extend 1 km file
            assert name not in message
            continue
        assert f"{name} is {str(not value).lower()} in the file and {str(value).lower()} in the config" in message
        assert f"{name} = {str(not value).lower()}" in message.split("[harmonize]")[1]
    # both ways out
    actions = {s["name"]: s["action"] for s in plan(cfg, force=True, from_stage="extend")}
    assert actions["extend_1km"] == actions["extend_100m"] == "run"
    plan(_output_config(tmp_path, in_file or FORMER, subset=subset))


@pytest.mark.parametrize("subset", [False, True])
@pytest.mark.parametrize("in_file, wanted", [(FORMER, NEW), (NEW, FORMER), (None, NEW)])
def test_finished_outputs_are_not_described_by_other_settings(tmp_path, in_file, wanted, subset):
    """Only sanity would run, and the manifest would name the settings of the config."""
    cfg = _output_config(tmp_path, wanted, subset=subset)
    _put_output(cfg, "1km", wanted)
    path = _put_output(cfg, "100m", in_file)
    for options in ({}, {"from_stage": "sanity"}):
        assert str(path) in _refusal(cfg, **options)
    # a stage that is off cannot repeat the file before it is switched on
    message = _refusal(_output_config(tmp_path, wanted, subset=subset, extend=False))
    assert str(path) in message and "extend = true in [stages]" in message


def test_only_the_setting_that_differs_is_named(tmp_path):
    cfg = _output_config(tmp_path, NEW)
    path = _put_output(cfg, "1km", {"two_level_topics": True})  # written before the other setting existed
    message = _refusal(cfg)
    assert str(path) in message and "full_weight_dwelling_types" in message and "two_level_topics" not in message


@pytest.mark.parametrize("wanted, in_file", [
    (NEW, NEW), (FORMER, FORMER), (FORMER, None), (FORMER, {}), (NEW, {**NEW, "of_another_stage": True})])
def test_outputs_with_the_settings_of_the_config_are_accepted(tmp_path, wanted, in_file):
    cfg = _output_config(tmp_path, wanted)
    for level in ("1km", "100m"):
        _put_output(cfg, level, in_file)
        actions = {s["name"]: s["action"] for s in plan(cfg)}
        assert actions["extend_1km"] == "skip-cached" and actions["sanity"] == "run"
    assert actions["extend_100m"] == "skip-cached"


@pytest.mark.parametrize("subset", [False, True])
@pytest.mark.parametrize("old_level", ["1km", "100m"])
@pytest.mark.parametrize("in_file, wanted", [(False, True), (None, True), (True, False)])
@pytest.mark.parametrize("stage, setting", [("tenure", "owner_quote_dash_as_zero"),
                                            ("vacancy", "vacancy_gaps_from_households")])
def test_added_columns_of_the_other_rule_are_refused(tmp_path, stage, setting, in_file, wanted, old_level, subset):
    """One of the two files comes from a run in which the stage used its other rule for cells without a quote."""
    settings = {**NEW, f"derived_{stage}": True, setting: wanted, **_linked(setting, wanted)}
    cfg = _output_config(tmp_path, settings, subset=subset)
    path = {}
    for level in ("1km", "100m"):
        value = in_file if level == old_level else wanted
        fit = NEW if value is None else {**NEW, setting: value, **_linked(setting, value)}
        path[level] = _put_output(cfg, level, fit, _added(stage, level))
    for options in ({}, {"from_stage": "sanity"}):
        message = _refusal(cfg, **options)
        assert str(path[old_level]) in message
        assert f"Compute it again with --from {stage} --force, or keep it with [harmonize] {setting} = " in message
        assert f"{setting} is {str(not wanted).lower()} in the file" in message
        assert "two_level_topics" not in message
    # the stage reads the finished files of extend, which can be off
    assert f"Compute it again with --from {stage} --force" in _refusal(
        dataclasses.replace(cfg, stages={**cfg.stages, "extend": False}))
    for start in (stage, "extend"):
        plan(cfg, force=True, from_stage=start)
    plan(dataclasses.replace(cfg, **{f"derived_{stage}": False}))  # nobody asks for these columns


@pytest.mark.parametrize("subset", [False, True])
@pytest.mark.parametrize("stage, setting", [("tenure", "owner_quote_dash_as_zero"),
                                            ("vacancy", "vacancy_gaps_from_households"),
                                            ("extend_1km", "two_level_topics")])
def test_a_run_keeps_the_1km_file_that_the_other_mode_shares(tmp_path, stage, setting, subset, caplog):
    """A national and a subset run of a tag have one 1 km file. The second one may not refit it unasked."""
    on = {f"derived_{stage}": True} if stage in ADDS else {}
    cfg = _output_config(tmp_path, {**NEW, **on, setting: False, **_linked(setting, False)}, subset=subset)
    other = dataclasses.replace(cfg, mode="national" if subset else "subset")
    if stage in ADDS:
        _put_output(cfg, "1km", {**NEW, setting: True, **_linked(setting, True)})
    path = _put_output(other, "100m", {**NEW, setting: True, **_linked(setting, True)}, ADDS.get(stage, "x"))
    message = _refusal(cfg)
    assert str(path) in message and "shares the 1 km file" in message and "version_tag" in message
    assert f"{setting} is true in the file and false in the config" in message
    assert "again afterwards" not in caplog.text
    plan(cfg, force=True)  # asked for: the next run of the other mode is refused
    assert f"compute {path.name} again afterwards" in caplog.text
    plan(dataclasses.replace(cfg, **{setting: True}, **_linked(setting, True)))
    if stage in ADDS:  # the other file has no such columns yet, so nothing is lost
        _put_output(cfg, "1km", {**NEW})
        _put_output(other, "100m", {**NEW})
        plan(cfg)


@pytest.mark.parametrize("fine", [True, False])
def test_each_file_is_compared_with_the_settings_of_its_own_level(tmp_path, fine):
    """The 1 km ages come from the stages, the 100 m table is a prepared one: nobody knows how it was fitted."""
    def config(mode):
        return _cfg(tmp_path, f"[harmonize]\nfine_age_groups = {str(fine).lower()}\n"
                              f"[stages]\ntopics8 = true\nextend = true\n[scope]\nmode = \"{mode}\"\n"
                              + 'ars_prefixes = ["03101"]\n' * (mode == "subset"))

    national, subset = config("national"), config("subset")
    fit = extend_fit(national, "100m")
    assert fit["fine_age_groups"] is None and extend_fit(national, "1km")["fine_age_groups"] is fine
    path = _put_output(national, "100m", fit)
    for level in ("1km", "100m"):
        _put_births(subset, level, two_level=True)
    for stage in ("ages", "topics8") * fine:
        file = subset.work_dir / names.work(stage, "1km")
        pd.read_parquet(file).assign(**dict.fromkeys(make_infr_bins("1km").cols_to_ranges, 1.0)).to_parquet(file)
    plan(subset)
    # a setting that both files know still counts
    _put_births(subset, "100m", two_level=True).unlink()
    path = _put_output(national, "100m", {**fit, "two_level_topics": False})
    message = _refusal(subset)
    assert str(path) in message and "two_level_topics is false in the file" in message
    assert "fine_age_groups" not in message


def test_a_setting_that_does_not_reach_the_1km_file_does_not_protect_it(tmp_path):
    """The mirrored case: the 1 km table is a prepared one, so the run writes the same 1 km file with either setting."""
    cfg = _cfg(tmp_path, '[harmonize]\nfine_age_groups = false\n[stages]\nregiostar = true\n'
                         '[scope]\nmode = "subset"\nars_prefixes = ["03101"]\n')
    assert extend_fit(cfg, "1km")["fine_age_groups"] is None and extend_fit(cfg, "100m")["fine_age_groups"] is False
    national = dataclasses.replace(cfg, mode="national")
    fit = {**extend_fit(cfg, "100m"), "fine_age_groups": True}
    _put_output(national, "100m", fit)
    assert {s["name"]: s["action"] for s in plan(cfg)}["extend_1km"] == "run"
    path = _put_output(national, "100m", {**fit, "two_level_topics": False})
    message = _refusal(cfg)
    assert str(path) in message and "two_level_topics is false" in message and "fine_age_groups" not in message


def _put_scoped(cfg):
    return [_put_output(cfg, level, extend_fit(cfg, level)) for level in ("1km", "100m")]


def test_a_subset_of_another_region_is_refused(tmp_path):
    """Same version_tag, other districts: the finished file holds the cells of the former ones."""
    cfg = _output_config(tmp_path, NEW, subset=True)
    path = _put_scoped(cfg)[1]
    other = dataclasses.replace(cfg, ars_prefixes=["03102", "03101"])
    for options in ({}, {"from_stage": "sanity"}):
        message = _refusal(other, **options)
        assert str(path) in message and "topics" not in message
        assert 'ars_prefixes is ["03101"] in the file and ["03101", "03102"] in the config' in message
        assert 'keep it with [scope] ars_prefixes = ["03101"]' in message
    # the 1 km file covers Germany, so only the 100 m file has to be computed again
    assert "--from extend_100m --force" in message
    actions = {s["name"]: s["action"] for s in plan(other, force=True, from_stage="extend_100m")}
    assert (actions["extend_1km"], actions["extend_100m"]) == ("skip-cached", "run")
    cfg.out_1.unlink()  # extend_100m alone could not run without it
    assert "--from extend --force" in _refusal(other)


def test_the_order_of_districts_and_topics_does_not_matter(tmp_path):
    cfg = dataclasses.replace(_output_config(tmp_path, NEW, subset=True), ars_prefixes=["03102", "03101"])
    _put_scoped(cfg)
    same = dataclasses.replace(cfg, ars_prefixes=["03101", "03102", "03101"], topics=cfg.topics[::-1])
    assert {s["name"]: s["action"] for s in plan(same)}["extend_100m"] == "skip-cached"


@pytest.mark.parametrize("subset", [False, True])
def test_outputs_with_other_topics_are_refused(tmp_path, subset):
    cfg = _output_config(tmp_path, NEW, subset=subset)
    files = _put_scoped(cfg)
    fewer = dataclasses.replace(cfg, topics=cfg.topics[1:])
    for path in files:
        message = _refusal(fewer)
        assert str(path) in message and "--from extend --force" in message and "ars_prefixes" not in message
        assert f"[harmonize] topics = {json.dumps(sorted(cfg.topics))}" in message
        _put_output(cfg, "1km", extend_fit(fewer, "1km"))


@pytest.mark.parametrize("subset", [False, True])
def test_national_and_subset_share_the_1km_file_only_with_the_same_topics(tmp_path, subset):
    cfg = _output_config(tmp_path, NEW, subset=subset)
    other = _output_config(tmp_path, NEW, subset=not subset)
    path = _put_output(other, "100m", extend_fit(other, "100m"))
    assert {s["name"]: s["action"] for s in plan(cfg)}["extend_1km"] == "run"  # the region is no conflict
    message = _refusal(dataclasses.replace(cfg, topics=cfg.topics[1:]))
    assert str(path) in message and "shares the 1 km file" in message and "ars_prefixes" not in message


def test_a_file_that_does_not_name_its_region_and_topics_is_accepted_with_a_warning(tmp_path, caplog):
    """Files from before they were stored. Nobody can tell what is in them, but they stay usable."""
    cfg = _output_config(tmp_path, NEW, subset=True)
    path = [_put_output(cfg, level, NEW) for level in ("1km", "100m")][1]
    assert {s["name"]: s["action"] for s in plan(cfg)}["extend_100m"] == "skip-cached"
    assert f"{path} does not name its topics, ars_prefixes" in caplog.text
    caplog.clear()
    _put_scoped(cfg)
    plan(cfg)
    assert "does not name" not in caplog.text


@pytest.mark.parametrize("subset", [False, True])
def test_a_run_warns_if_the_file_that_shares_its_1km_file_does_not_name_its_topics(tmp_path, subset, caplog):
    cfg = _output_config(tmp_path, NEW, subset=subset)
    path = _put_output(_output_config(tmp_path, NEW, subset=not subset), "100m", NEW)
    assert {s["name"]: s["action"] for s in plan(cfg)}["extend_1km"] == "run"
    assert f"{path} does not name its topics, because" in caplog.text  # the region does not matter here


def test_files_without_tenure_columns_yet_are_accepted(tmp_path):
    cfg = _output_config(tmp_path, {**NEW, "derived_tenure": True})
    for level in ("1km", "100m"):
        _put_output(cfg, level, NEW)
    assert {s["name"]: s["action"] for s in plan(cfg)}["tenure"] == "run"


@pytest.mark.parametrize("subset", [False, True])
@pytest.mark.parametrize("stage, starts", [("tenure", ("vacancy", "sanity")), ("vacancy", ("sanity",))])
def test_a_start_behind_a_stage_that_has_not_run_names_this_stage(tmp_path, stage, starts, subset):
    """The files have no such columns yet. That is no fit with other settings, and nothing else is to be repeated."""
    cfg = _output_config(tmp_path, {**NEW, f"derived_{stage}": True, "derived_vacancy": True}, subset=subset)
    for level in ("1km", "100m"):
        path = _put_output(cfg, level, NEW)
    for start in starts:
        for present in ("neither file", "1km"):  # a run can also break off between the two files
            message = _refusal(cfg, from_stage=start)
            assert f"has no columns of the stage {stage} yet" in message and f"--from {stage}," in message
            assert f"derived_{stage} = false" in message
            assert "other settings" not in message and "--force" not in message
            _put_output(cfg, "1km", {**NEW, **SETTINGS[stage](cfg)}, _added(stage, "1km"))
            assert (str(path) in message) == (present == "1km")
        _put_output(cfg, "1km", NEW)
    assert {s["name"]: s["action"] for s in plan(cfg, from_stage=stage)}[stage] == "run"
    # Only the 100 m file has them: the stage counts as finished, so it has to be forced.
    _put_output(cfg, "100m", {**NEW, **SETTINGS[stage](cfg)}, _added(stage, "100m"))
    assert f"--from {stage} --force," in _refusal(cfg, from_stage="sanity")
    assert {s["name"]: s["action"] for s in plan(cfg, force=True, from_stage=stage)}[stage] == "run"


@pytest.mark.parametrize("subset", [False, True])
@pytest.mark.parametrize("vacancy_1km", ["missing", "other rule"])
def test_tenure_comes_first_if_both_stages_have_to_run(tmp_path, vacancy_1km, subset):
    """No file has the tenure columns, and the 1 km file needs new vacancy columns. One command computes both."""
    cfg = _output_config(tmp_path, {**NEW, "derived_tenure": True, "derived_vacancy": True}, subset=subset)
    if vacancy_1km == "missing":
        _put_output(cfg, "1km", NEW)
    else:
        _put_output(cfg, "1km", {**NEW, "vacancy_gaps_from_households": False}, _added("vacancy", "1km"))
    _put_output(cfg, "100m", {**NEW, **SETTINGS["vacancy"](cfg)}, _added("vacancy", "100m"))
    for options in ({}, {"from_stage": "vacancy"}, {"from_stage": "sanity"}):
        assert " with --from tenure --force, or " in _refusal(cfg, **options)
    actions = {s["name"]: s["action"] for s in plan(cfg, force=True, from_stage="tenure")}
    assert actions["tenure"] == actions["vacancy"] == "run" and actions["extend_100m"] == "skip-cached"


@pytest.mark.parametrize("stage", ["tenure", "vacancy"])
def test_a_national_stage_behind_extend_does_not_read_the_old_tables(tmp_path, stage):
    """Country of birth and municipal keys, as in the test of the ages: the outputs hold values of their own."""
    cfg = dataclasses.replace(_key_config(tmp_path), **{f"derived_{stage}": True})
    _put_keys(cfg, old=KEY_STAGES)
    _put_births(cfg, "100m", two_level=False, name=names.work("regiostar", "100m"))
    _put_finished(cfg, "120735051440")
    assert {s["name"]: s["action"] for s in plan(cfg, from_stage=stage)}[stage] == "run"
    subset = _key_config(tmp_path, extra='[scope]\nmode = "subset"\nars_prefixes = ["12073"]\n')
    subset = dataclasses.replace(subset, **{f"derived_{stage}": True})
    _put_finished(subset, None)
    assert "municipal keys of 1 January 2022" in _refusal(subset, from_stage=stage)
    _put_keys(cfg)
    path = _put_births(cfg, "100m", two_level=False)
    assert str(path) in _refusal(subset, from_stage=stage)


def test_unreadable_output_is_named(tmp_path):
    cfg = _output_config(tmp_path, NEW)
    path = _put_output(cfg, "1km", NEW)
    path.write_bytes(b"not a parquet file")
    assert path.name in _refusal(cfg)


def test_the_message_on_old_birth_tables_comes_first(tmp_path):
    cfg = _birth_config(tmp_path, True)
    _put_births(cfg, "1km", two_level=False)
    _put_output(cfg, "1km", FORMER)
    assert "--from topics8 --force" in _refusal(cfg)


def test_residents_outside_households_is_a_setting_of_the_100m_file_only(tmp_path):
    cfg = _output_config(tmp_path, NEW)
    # a 1 km file carries no such setting, so whatever it holds does not matter
    _put_output(cfg, "1km", {**NEW, "residents_outside_households": False})
    path = _put_output(cfg, "100m", {**NEW, "residents_outside_households": False})
    message = _refusal(cfg)
    assert str(path) in message
    assert "residents_outside_households is false in the file and true in the config" in message
    _put_output(cfg, "100m", NEW)
    plan(cfg)


@pytest.mark.parametrize("switch", HOUSEHOLD_SWITCHES)
def test_an_output_of_other_household_rules_is_computed_again_from_topics8(tmp_path, switch):
    """topics8 holds these values, too. The other settings only reach the extend stages."""
    cfg = _household_config(tmp_path)
    cfg = dataclasses.replace(cfg, stages=dict.fromkeys(PRODUCER_STAGES, True))
    path = _put_output(cfg, "1km", {**extend_fit(cfg, "1km"), switch: False})
    assert f"{path} was fitted" in (message := _refusal(cfg)) and "with --from topics8 --force" in message
    plan(cfg, force=True, from_stage="topics8")
    off = dataclasses.replace(cfg, stages={**cfg.stages, "ages": False, "aggs": False, "extend": False})
    assert "with ages = true, aggs = true, extend = true in [stages] and --from topics8 --force" in _refusal(off)
    _put_output(cfg, "1km", {**extend_fit(cfg, "1km"), "full_weight_dwelling_types": False})
    assert "with --from extend --force" in _refusal(cfg)
    # prepared inputs: no stage writes them, and extend checks them itself
    prepared = _household_config(tmp_path, off=RAW_STAGES)
    _put_output(cfg, "1km", {**extend_fit(cfg, "1km"), switch: False})
    assert "with --from extend --force" in _refusal(prepared)


@pytest.mark.parametrize("switch", HOUSEHOLD_SWITCHES)
def test_a_subset_output_of_other_household_rules_leads_to_the_national_tables(tmp_path, switch):
    """A subset run cannot rebuild them, and the national run does not replace the subset file."""
    cfg = _household_config(tmp_path, extra='[scope]\nmode = "subset"\nars_prefixes = ["03101"]\n')
    for stage in HOUSEHOLD_STAGES:
        _put_households(cfg, stage, **{switch: False})
    _put_output(cfg, "1km", extend_fit(cfg, "1km"))
    path = _put_output(cfg, "100m", {**extend_fit(cfg, "100m"), switch: False})
    message = _refusal(cfg)
    assert str(path) in message and "with --from extend --force" in message
    message = _refusal(cfg, force=True, from_stage="extend")
    assert '--from topics8 --force and a config with mode = "national"' in message
    for stage in HOUSEHOLD_STAGES:
        _put_households(cfg, stage)
    plan(cfg, force=True, from_stage="extend")


def test_the_message_on_old_household_tables_comes_before_that_on_the_output(tmp_path):
    cfg = _household_config(tmp_path)
    path = [_put_households(cfg, stage, fill_hidden_cells=False) for stage in HOUSEHOLD_STAGES][0]
    _put_output(cfg, "1km", FORMER)
    assert str(path) in _refusal(cfg)
