"""The eleven fine age groups at 10 km and 1 km: the age fit uses them, and files of the fit with
them and of the fit without them are never mixed."""
from __future__ import annotations

import dataclasses
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from cleancensus import ages_stage, names, pipeline
from cleancensus.ages_stage import age_cols, make_fiveclass_bins, make_infr_bins, make_tenyear_bins
from cleancensus.config import PRODUCER_STAGES, load_config
from cleancensus.pipeline import plan
from cleancensus.stages import extend_fit, write_frame

LEVELS = ("10km", "1km", "100m")
FINE = {level: list(make_infr_bins(level).cols_to_ranges) for level in LEVELS}


@pytest.fixture(autouse=True)
def _one_worker(monkeypatch):
    monkeypatch.setenv("CLEANCENSUS_MAX_WORKERS", "1")


# --- the age stage -------------------------------------------------------------------------------

# True persons per year of age. The squares differ only inside the group of 10 to 19 years.
SQUARES = {"children": range(10, 16), "youths": range(16, 19), "young adults": range(19, 20)}


def _people(teens):
    ages = np.full(101, 10.0)
    ages[10:20] = 0
    ages[list(teens)] = 300 / len(teens)
    return ages


def _table(level, rows, fine):
    """The published tables of these cells: rows of (ids, true persons per year of age)."""
    bins = make_tenyear_bins(level).cols_to_ranges | make_fiveclass_bins(level).cols_to_ranges
    if fine:
        bins |= make_infr_bins(level).cols_to_ranges
    return pd.DataFrame([{**ids, f"POP_TOTAL_{level}": ages.sum(),
                          **{c: ages[lo:hi + 1].sum() for c, (lo, hi) in bins.items()}} for ids, ages in rows])


def _age_config(root, fine):
    """Total tables of one 10 km square with three 1 km squares of two cells each."""
    cfg = SimpleNamespace(work_dir=root / "work", fine_age_groups=fine)
    cfg.work_dir.mkdir(parents=True)
    people = {name: _people(teens) for name, teens in SQUARES.items()}
    everybody = sum(people.values())
    rows = {"10km": [({"GITTER_ID_10km": "T"}, everybody)],
            "1km": [({"GITTER_ID_10km": "T", "GITTER_ID_1km": k}, v) for k, v in people.items()],
            "100m": [({"GITTER_ID_1km": k, "GITTER_ID_100m": f"{k} {share}"}, v * share)
                     for k, v in people.items() for share in (0.25, 0.75)]}
    for level in LEVELS:
        _table(level, rows[level], fine and level != "100m").to_parquet(
            cfg.work_dir / names.work("totals", level), index=False)
    (root / "raw").mkdir()
    (root / "raw/national_age_vector.csv").write_text(
        "Alter;Zahl\n" + "".join(f"{a} Jahre;{v}\n" for a, v in enumerate(everybody)), encoding="utf-8")
    return cfg


def test_shares_inside_a_ten_year_group_follow_the_fine_groups(tmp_path):
    ages_stage.run_ages(on := _age_config(tmp_path / "on", True))
    ages_stage.run_ages(off := _age_config(tmp_path / "off", False))

    def in_right_group(cfg, level):
        """Share of the 10 to 19 year-olds of each square who are in the group that lives there."""
        table = pd.read_parquet(cfg.work_dir / names.work("ages", level)).groupby("GITTER_ID_1km")[age_cols()].sum()
        teens = table[age_cols()[10:20]].sum(axis=1)
        assert np.allclose(teens, 300, rtol=0.05)
        return {k: table.loc[k, [f"AGE_{a}" for a in ages]].sum() / teens[k] for k, ages in SQUARES.items()}

    for level in ("1km", "100m"):
        assert min(in_right_group(on, level).values()) > 0.97
        assert max(in_right_group(off, level).values()) < 0.75


def test_persons_per_square_and_cell_stay(tmp_path):
    ages_stage.run_ages(on := _age_config(tmp_path / "on", True))
    ages_stage.run_ages(off := _age_config(tmp_path / "off", False))
    for level in LEVELS:
        a, b = (pd.read_parquet(cfg.work_dir / names.work("ages", level)) for cfg in (on, off))
        total = f"POP_TOTAL_{level}_adj"
        assert a[total].tolist() == b[total].tolist()
        assert np.allclose(a[age_cols()].sum(axis=1), a[total], rtol=2e-4)
        # the columns go on into the later tables, so these show which fit they hold
        assert set(FINE[level]) & set(a.columns) == (set() if level == "100m" else set(FINE[level]))
        assert not set(FINE[level]) & set(b.columns)


def test_cells_show_which_squares_they_belong_to(tmp_path):
    """The measure of the planning step on tables that the age stage wrote."""
    paths = {}
    for fine in (True, False):
        ages_stage.run_ages(cfg := _age_config(tmp_path / str(fine), fine))
        paths[fine] = [cfg.work_dir / names.work("ages", level) for level in ("100m", "1km")]
    for cells_fit in (True, False):
        for squares_fit in (True, False):
            moved = pipeline._moved_teens(pipeline._teens_per_square(paths[cells_fit][0]),
                                          pipeline._teens_per_square(paths[squares_fit][1]))
            assert moved < 1e-6 if cells_fit == squares_fit else moved > 0.3


@pytest.mark.parametrize("level", ["10km", "1km"])
@pytest.mark.parametrize("found", [0, 1, 10])
def test_incomplete_fine_groups_are_refused(tmp_path, level, found):
    cfg = _age_config(tmp_path, True)
    path = cfg.work_dir / names.work("totals", level)
    pd.read_parquet(path).drop(columns=FINE[level][found:]).to_parquet(path, index=False)
    with pytest.raises(ValueError) as error:
        ages_stage.run_ages_1km(cfg)
    message = str(error.value)
    assert str(path) in message and f"{found} of the 11" in message and "--from merge --force" in message
    # with a part of the columns neither value of the switch helps
    assert ("fine_age_groups = false" in message) == (found == 0)
    assert not (cfg.work_dir / names.work("ages", "10km")).exists()


@pytest.mark.parametrize("level", ["10km", "1km"])
@pytest.mark.parametrize("found", [1, 11])
def test_unwanted_fine_groups_are_refused(tmp_path, level, found):
    cfg = _age_config(tmp_path, False)
    path = cfg.work_dir / names.work("totals", level)
    pd.read_parquet(path).assign(**dict.fromkeys(FINE[level][:found], 1.0)).to_parquet(path, index=False)
    with pytest.raises(ValueError) as error:
        ages_stage.run_ages_1km(cfg)
    message = str(error.value)
    assert str(path) in message and f"{found} of the 11" in message and "--from merge --force" in message
    assert ("fine_age_groups = true" in message) == (found == 11)


# --- cached work files of the other fit ----------------------------------------------------------

TABLES = {"merge": LEVELS, "totals": LEVELS, "ages_1km": ("10km", "1km"), "ages_100m": ("100m",), "gemeinde": ("100m",),
          "gender": ("100m",), "topics8_1km": ("1km",), "topics8_100m": ("100m",), "aggs": ("100m",),
          "regiostar": ("100m",)}
CELL_TABLES = [s for s, levels in TABLES.items() if levels == ("100m",)]
# 16- and 17-year-olds of three squares in the fit with the fine groups and in the fit without them
TEENS = {True: [50.0, 30.0, 20.0], False: [41.0, 36.0, 23.0]}


def _config(tmp_path, fine=True, off=(), extra=""):
    """All stages on except ``off``; no denoising, no owners and no vacant dwellings."""
    path = tmp_path / "config.toml"
    path.write_text(f"[harmonize]\nfine_age_groups = {str(fine).lower()}\nderived_tenure = false\n"
                    "derived_vacancy = false\n[denoise]\nenabled = false\n[stages]\n"
                    + "".join(f"{s} = {str(s not in off).lower()}\n" for s in PRODUCER_STAGES) + extra, encoding="utf-8")
    return load_config(path)


def _path(cfg, stage, level):
    return cfg.work_dir / names.work(stage.split("_")[0], level)


def _put(cfg, stages, fine, teens=None):
    """Work files of the fit with (``fine``) or without the fine age groups."""
    teens = np.array(teens or TEENS[fine])
    cfg.work_dir.mkdir(parents=True, exist_ok=True)
    for stage in stages:
        for level in TABLES[stage]:
            share = 0.5 if level == "100m" else 1.0
            table = pd.DataFrame({"GITTER_ID_1km": ["a", "b", "c"], "AGE_16": 0.25 * share * teens,
                                  "AGE_17": 0.75 * share * teens})
            if level == "100m":  # two cells per square, and one whose square is not in the 1 km table
                other = pd.DataFrame({"GITTER_ID_1km": ["x"], "AGE_16": [9.0], "AGE_17": [np.nan]})
                table = pd.concat([table, table, other])
            elif fine:
                table = table.assign(**dict.fromkeys(FINE[level], 1.0))
            table.assign(M_AGE_0_9_agg=1, RegioStaR2=1).to_parquet(_path(cfg, stage, level), index=False)


def _actions(cfg, **options):
    return {s["name"]: s["action"] for s in plan(cfg, **options)}


def _refusal(cfg, **options):
    with pytest.raises(ValueError) as error:
        plan(cfg, **options)
    return str(error.value)


@pytest.mark.parametrize("fine", [True, False])
@pytest.mark.parametrize("old, named, start", [
    (list(TABLES), ("merge", "10km"), "merge"),                                       # files from before the switch
    ([s for s in TABLES if s not in ("merge", "totals")], ("ages_1km", "10km"), "ages"),
    (["ages_1km"], ("ages_1km", "10km"), "ages"),
    (CELL_TABLES, ("ages_100m", "100m"), "ages"),                                     # the 1 km table is right
    (["gender", "topics8_100m", "aggs", "regiostar"], ("gender", "100m"), "gender"),  # a forced run broke off
    (["topics8_1km"], ("topics8_1km", "1km"), "topics8"),
])
def test_cached_tables_of_the_other_fit_are_refused(tmp_path, fine, old, named, start):
    cfg = _config(tmp_path, fine)
    _put(cfg, TABLES, fine)
    _put(cfg, old, not fine)
    message = _refusal(cfg)
    assert str(_path(cfg, *named)) in message
    assert f"--from {start} --force" in message and f"fine_age_groups = {str(not fine).lower()}" in message
    # the first way out
    actions = _actions(cfg, force=True, from_stage=start)
    assert all(actions[s] == "run" for s in old)
    # the second one, if all tables are of that fit
    _put(cfg, TABLES, not fine)
    assert _actions(_config(tmp_path, not fine))["extend_1km"] == "run"


@pytest.mark.parametrize("fine", [True, False])
def test_cached_tables_of_the_right_fit_are_used(tmp_path, fine):
    cfg = _config(tmp_path, fine)
    _put(cfg, TABLES, fine)
    actions = _actions(cfg)
    assert all(actions[s] == "skip-cached" for s in TABLES) and actions["extend_1km"] == "run"
    # below the limit of 1 %: rounding, not another fit
    _put(cfg, CELL_TABLES, fine, teens=[t + d for t, d in zip(TEENS[fine], (0.9, -0.9, 0))])
    plan(cfg)
    _put(cfg, CELL_TABLES, fine, teens=[t + d for t, d in zip(TEENS[fine], (1.1, -1.1, 0))])
    assert "1.1 %" in _refusal(cfg)


@pytest.mark.parametrize("fine", [True, False])
def test_forced_run_replaces_old_tables(tmp_path, fine):
    cfg = _config(tmp_path, fine)
    _put(cfg, TABLES, not fine)
    assert set(_actions(cfg, force=True).values()) == {"run", "skip-disabled"}
    assert "--from merge --force" in _refusal(cfg, force=True, from_stage="ages")  # it would read the old tables


@pytest.mark.parametrize("missing", ["10km", "1km"])
def test_cached_cells_are_not_combined_with_squares_still_to_be_computed(tmp_path, missing):
    """Nobody can tell yet whether they belong together, and no value of the switch changes that."""
    cfg = _config(tmp_path)
    _put(cfg, TABLES, True)
    _path(cfg, "ages_1km", missing).unlink()
    message = _refusal(cfg)
    assert str(_path(cfg, "ages_100m", "100m")) in message and "--from ages --force" in message
    assert "fine_age_groups =" not in message
    for stage in CELL_TABLES:
        _path(cfg, stage, "100m").unlink()
    assert _actions(cfg)["ages_1km"] == "run"


@pytest.mark.parametrize("start", ["gemeinde", "extend"])
def test_cached_cells_without_their_squares_are_refused(tmp_path, start):
    cfg = _config(tmp_path)
    _put(cfg, TABLES, True)
    _path(cfg, "ages_1km", "1km").unlink()
    message = _refusal(cfg, from_stage=start)
    assert str(_path(cfg, "ages_1km", "1km")) in message and "missing" in message
    assert "--from ages --force" in message and "fine_age_groups =" not in message


def test_table_with_a_part_of_the_columns_fits_neither_value(tmp_path):
    for fine in (True, False):
        cfg = _config(tmp_path, fine)
        _put(cfg, TABLES, fine)
        path = _path(cfg, "totals", "1km")
        table = pd.read_parquet(path).drop(columns=FINE["1km"], errors="ignore")
        table.assign(**dict.fromkeys(FINE["1km"][:4], 1.0)).to_parquet(path, index=False)
        message = _refusal(cfg)
        assert str(path) in message and "4 of the 11" in message and "--from totals --force" in message
        assert "fine_age_groups =" not in message


@pytest.mark.parametrize("suffix", ["parquet", "pickle"])
def test_old_file_names_and_padded_ids(tmp_path, suffix):
    cfg = _config(tmp_path)
    _put(cfg, TABLES, True)
    for level, old in (("10km", "df10"), ("1km", "df1")):
        path = _path(cfg, "ages_1km", level)
        table = pd.read_parquet(path)
        table["GITTER_ID_1km"] = " " + table["GITTER_ID_1km"]
        getattr(table, f"to_{suffix}")(cfg.work_dir / f"{old}_with_single_years.{suffix}")
        path.unlink()
    assert _actions(cfg)["ages_1km"] == "skip-cached"
    _put(cfg, CELL_TABLES, False)
    assert f"df1_with_single_years.{suffix}" in _refusal(cfg)


def _put_outputs(cfg):
    """Finished output files of a run with this config."""
    cfg.outputs_dir.mkdir(parents=True, exist_ok=True)
    for path, level in ((cfg.out_1, "1km"), (cfg.out_100, "100m")):
        write_frame(pd.DataFrame({"x": [1.0]}), path, extend_fit(cfg, level))


PREPARED = [s for s in PRODUCER_STAGES if s != "extend"]  # off in a run on prepared inputs


@pytest.mark.parametrize("fine", [True, False])
def test_runs_on_prepared_inputs_are_not_checked(tmp_path, fine):
    """Neither old work files nor finished outputs: the switch says nothing about these ages."""
    cfg = _config(tmp_path, fine, off=PREPARED)
    _put(cfg, TABLES, not fine)
    assert _actions(cfg)["extend_100m"] == "run"
    _put_outputs(_config(tmp_path, not fine))
    assert _actions(_config(tmp_path, fine, off=PREPARED))["extend_100m"] == "skip-cached"


@pytest.mark.parametrize("fine", [True, False])
def test_output_of_prepared_inputs_does_not_pass_for_either_fit(tmp_path, fine):
    """Nobody knows how its ages were fitted. A missing entry would stand for a fit without the groups."""
    prepared = _config(tmp_path, off=PREPARED)
    assert extend_fit(prepared, "1km")["fine_age_groups"] is extend_fit(prepared, "100m")["fine_age_groups"] is None
    _put_outputs(prepared)
    plan(prepared)
    cfg = _config(tmp_path, fine)
    _put(cfg, TABLES, fine)
    message = _refusal(cfg)
    assert str(cfg.out_1) in message and "--from extend --force" in message
    assert "fine_age_groups is null in the file" in message and "keep" not in message
    # the subset run shares the 1 km file
    subset = _config(tmp_path, fine, extra='[scope]\nmode = "subset"\nars_prefixes = ["03101"]\n')
    cfg.out_1.unlink()
    message = _refusal(subset)
    assert "another version_tag, or start with --force" in message and "keep" not in message


@pytest.mark.parametrize("fine", [True, False])
def test_output_made_from_cached_ages_names_their_fit(tmp_path, fine):
    cached = _config(tmp_path, fine, off=("merge", "totals", "ages"))
    _put(cached, TABLES, fine)
    assert _actions(cached)["extend_100m"] == "run"
    for level in ("1km", "100m"):
        assert extend_fit(cached, level)["fine_age_groups"] is fine
    _put_outputs(cached)
    for off in (("merge", "totals", "ages"), ()):
        assert _actions(_config(tmp_path, fine, off=off))["extend_100m"] == "skip-cached"
        assert str(cached.out_1) in _refusal(_config(tmp_path, not fine, off=off))


@pytest.mark.parametrize("fine", [True, False])
@pytest.mark.parametrize("off", [(), ("merge",)])
def test_merged_tables_are_only_checked_if_the_ages_are_computed(tmp_path, fine, off):
    without_ages = [s for s in PRODUCER_STAGES if s not in ("merge", "totals", "extend")]
    cfg = _config(tmp_path, fine, off=[*without_ages, *off])
    _put(cfg, ("merge", "totals"), not fine)
    _path(cfg, "totals", "1km").unlink()
    assert _actions(cfg)["totals"] == "run"
    message = _refusal(_config(tmp_path, fine, off=off))
    assert str(_path(cfg, "merge", "10km")) in message and "--from merge --force" in message


def test_old_table_of_a_stage_that_is_off_is_refused_if_a_running_stage_reads_it(tmp_path):
    cfg = _config(tmp_path, off=("merge", "totals", "ages"))
    _put(cfg, ("merge", "totals", "ages_1km", "ages_100m"), True)
    assert _actions(cfg)["gemeinde"] == "run"
    _put(cfg, ("ages_1km", "ages_100m"), False)
    message = _refusal(cfg)
    assert "with ages = true in [stages] and --from ages --force" in message
    plan(_config(tmp_path, off=("merge", "totals")), force=True, from_stage="ages")
    # the hint starts where the other fit starts
    _put(cfg, ("merge", "totals"), False)
    assert "with merge = true, totals = true, ages = true in [stages] and --from merge --force" in _refusal(cfg)
    # nothing reads the merged tables
    _put(cfg, ("ages_1km", "ages_100m"), True)
    _put(cfg, ("merge", "totals"), False)
    plan(cfg)


def test_nothing_is_checked_if_nothing_is_built_on_the_tables(tmp_path):
    cfg = _config(tmp_path)
    _put(cfg, TABLES, False)
    plan(cfg, from_stage="sanity")


@pytest.mark.parametrize("stage", ["tenure", "vacancy"])
def test_a_national_stage_that_reads_only_the_outputs_does_not_depend_on_the_tables(tmp_path, stage):
    """A comparison run with the other fit can have left the tables; the outputs name their own fit."""
    def config(fine, extra=""):
        return dataclasses.replace(_config(tmp_path, fine, extra=extra), **{f"derived_{stage}": True})

    cfg = config(True)
    _put(cfg, TABLES, False)
    _put_outputs(cfg)
    for options in ({}, {"from_stage": stage, "force": True}):
        actions = {s["name"]: s["action"] for s in plan(cfg, **options)}
        assert actions[stage] == "run" and actions["extend_100m"] == "skip-cached"
    # the outputs are still checked
    assert str(cfg.out_1) in _refusal(config(False), from_stage=stage)
    # a subset run reads the 100 m table
    subset = config(True, '[scope]\nmode = "subset"\nars_prefixes = ["03101"]\n')
    path = cfg.out_100.with_name(cfg.out_100.stem + "_SUBSET.parquet")
    write_frame(pd.DataFrame({"x": [1.0]}), path, extend_fit(subset, "100m"))
    assert str(_path(cfg, "merge", "10km")) in _refusal(subset, from_stage=stage)


def test_finished_output_of_the_other_fit_is_refused(tmp_path):
    cfg = _config(tmp_path)
    assert extend_fit(cfg, "1km")["fine_age_groups"] is extend_fit(cfg, "100m")["fine_age_groups"] is True
    _put(cfg, TABLES, True)
    cfg.outputs_dir.mkdir(parents=True)
    for level, path in (("1km", cfg.out_1), ("100m", cfg.out_100)):    # files from before the switch
        before = {k: v for k, v in extend_fit(cfg, level).items() if k != "fine_age_groups"}
        write_frame(pd.DataFrame({"x": [1.0]}), path, before)
    for options in ({}, {"from_stage": "sanity"}):
        message = _refusal(cfg, **options)
        assert str(cfg.out_1) in message and "--from extend --force" in message
        assert "keep it with [harmonize] fine_age_groups = false" in message
    _put(cfg, TABLES, False)
    plan(_config(tmp_path, False))


def test_subset_run_checks_the_national_cells_that_aggs_reads(tmp_path):
    cfg = _config(tmp_path, extra='[scope]\nmode = "subset"\nars_prefixes = ["03101"]\n')
    _put(cfg, TABLES, True)
    plan(cfg)
    _put(cfg, ["topics8_100m"], False)
    message = _refusal(cfg, force=True, from_stage="topics8")
    assert str(_path(cfg, "topics8_100m", "100m")) in message and 'mode = "national"' in message


@pytest.mark.parametrize("fine", [True, False])
@pytest.mark.parametrize("column", ["AGE_16", "AGE_17", "GITTER_ID_1km"])
@pytest.mark.parametrize("stage, level, start", [("ages_1km", "1km", "ages"), ("aggs", "100m", "aggs")])
def test_age_table_whose_fit_cannot_be_told_is_refused(tmp_path, fine, column, stage, level, start):
    cfg = _config(tmp_path, fine)
    _put(cfg, TABLES, fine)
    path = _path(cfg, stage, level)
    pd.read_parquet(path).drop(columns=column).to_parquet(path, index=False)
    message = _refusal(cfg)
    assert str(path) in message and f"no column {column}" in message and f"--from {start} --force" in message
    assert "fine_age_groups =" not in message


def test_unreadable_table_is_named(tmp_path):
    cfg = _config(tmp_path)
    _put(cfg, TABLES, True)
    path = _path(cfg, "aggs", "100m")
    path.write_text("not a parquet file")
    assert "cannot read" in _refusal(cfg, from_stage="extend") and path.name in _refusal(cfg, from_stage="extend")
