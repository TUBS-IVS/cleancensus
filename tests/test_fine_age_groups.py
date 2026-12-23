"""The eleven fine age groups at 10 km and 1 km: the age fit uses them, and files of the fit with
them and of the fit without them are never mixed."""
from __future__ import annotations

from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from cleancensus import ages_stage, names
from cleancensus.ages_stage import age_cols, make_fiveclass_bins, make_infr_bins, make_tenyear_bins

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
