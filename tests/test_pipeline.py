import dataclasses
import itertools
import json
import os
import textwrap

import pandas as pd
import pytest

from cleancensus import names, pipeline
from cleancensus.config import load_config, PRODUCER_STAGES
from cleancensus.denoise_stage import manifest_block
from cleancensus.harmonization import build_topic_specs_for_level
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
    assert _made_with(cfg.out_100) == {2.5} and not list(cfg.outputs_dir.glob("denoise_*"))
    assert run(cfg) == [*FINAL]
    assert manifest_block(cfg)["noise_sd"] == 2.5
    for name in (names.denoise_model("a_dn"), names.denoise_report("a_dn")):
        (cfg.outputs_dir / name).unlink()
        assert run(cfg) == [*FINAL] and run(cfg) == []


def test_national_and_subset_output_of_a_tag_keep_their_own_report(tmp_path, run):
    national, subset = _run_config(tmp_path), _run_config(tmp_path, subset=True, noise_sd=2.5)
    run(national)
    run(_run_config(tmp_path, "b_dn", noise_sd=2.5))
    assert run(subset) == [*FINAL]
    assert manifest_block(national)["noise_sd"] == 1.385 and manifest_block(subset)["noise_sd"] == 2.5
    assert (national.outputs_dir / names.denoise_model("a_dn", subset=True)).read_text() == "2.5"


# --- cached country-of-birth files of the other fit ------------------------------------------

def _put_births(cfg, level, *, two_level, foreign=20.0, name=None):
    """A topics8 work file as the two-step or the former fit leaves it: 100 persons per cell."""
    spec = next(s for s in build_topic_specs_for_level(level) if s.name == "Geburtsland")
    values = [100 - foreign, foreign] + [foreign / 4] * 4
    if not two_level:
        values = [v * 100 / (100 + foreign) for v in values]  # all six add up to the persons
    frame = pd.DataFrame([values] * 3, columns=spec.child_cat_cols, dtype="float32")
    frame[spec.child_row_total_col + "_adj"] = 100.0
    cfg.work_dir.mkdir(parents=True, exist_ok=True)
    path = cfg.work_dir / (name or names.work("topics8", level))
    frame.to_parquet(path)
    return path


def _birth_config(tmp_path, two_level, *, topics8=True, extra=""):
    return _cfg(tmp_path, f"[harmonize]\ntwo_level_topics = {str(two_level).lower()}\n"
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
    plan(_birth_config(tmp_path, True, topics8=False))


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
