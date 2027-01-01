"""Exercise municipal boundaries, file output, and the conditions of the release."""
from dataclasses import replace
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow.parquet as pq
import pytest

from cleancensus import ab90_release as release, households as h, names
from cleancensus.ab90_grid import (
    ARS, OUTSIDE, RAW_POP, RULE_2022, Rule, _anchors, _block, check, private_residents, reconcile, solve_grid,
)
from cleancensus.config import load_config
from cleancensus.pipeline import plan
from cleancensus.plausibility import HH_RAW
from cleancensus.stages import read_fit

ROOT = Path(__file__).resolve().parents[1]
WHOLE_WAY = Rule()  # simple numbers: no accepted gap, the full step


def candidate():
    return load_config(ROOT / "config_cleancensus_2022.toml")


def test_reference_and_limits(tmp_path):
    cfg = candidate()
    original = load_config(ROOT / "config_base_grids.toml")
    assert cfg.ab90_reference == original.version_tag == "v8_midctrl_dn"
    assert cfg.version_tag == "cleancensus_2022"
    assert replace(cfg, version_tag=original.version_tag, ab90_reference=None) == original
    assert [s["name"] for s in plan(cfg)] == ["ab90", "sanity"]
    with pytest.raises(ValueError, match="ab90"):
        plan(cfg, from_stage="tenure")
    with pytest.raises(FileNotFoundError, match="reference"):
        release.build(replace(cfg, outputs_dir=tmp_path))
    with pytest.raises(ValueError, match="version_tag"):
        release.build(replace(cfg, version_tag=cfg.ab90_reference))
    with pytest.raises(ValueError, match="v8_midctrl"):
        path = tmp_path / "unsafe.toml"
        path.write_text(cfg.config_path.read_text(encoding="utf-8").replace('"cleancensus_2022"', '"v8_midctrl_dn"'), encoding="utf-8")
        load_config(path)
    assert not list(tmp_path.glob("*.parquet"))


def test_archived_v8_uses_the_original_national_controls(tmp_path, monkeypatch):
    from cleancensus import destatis_csv
    from cleancensus.topics import build_new_topic_specs

    cfg = replace(candidate(), inputs_dir=tmp_path / "inputs")
    columns = [s.child_row_total_col.replace("_1km-", "_10km-")
               for s in build_new_topic_specs("1km", names=cfg.topics)]
    raw = pd.DataFrame([[2, 4, 3, 3]], columns=columns)
    monkeypatch.setattr(destatis_csv, "merge_destatis_tables", lambda *args, **kwargs: raw)
    pd.testing.assert_frame_equal(release._national_controls(cfg), raw)
    raw.pop(columns[-1])
    with pytest.raises(ValueError, match="10 km control"):
        release._national_controls(cfg)


def test_reconcile_preserves_cells_with_no_ars_and_both_sides_of_border(tmp_path):
    # A and B have room to exchange, C is in the next municipality.
    # D and E must not exchange values even though both lack an ARS.
    x = np.zeros((5, 21))
    x[[0, 3], 5] = x[[1, 2, 4], 1] = 1.
    x[:, [7, 14, 20]] = 1.
    pop = np.array([2., 4., 7., 2., 7.])
    fixed = np.column_stack([pop, np.ones(5), pop, np.zeros(5)])
    frame = pd.DataFrame(x, columns=h._CATEGORIES)
    frame[h._CELL] = ["B", "A", "C", "D", "E"]
    frame[h._GROUP] = "square"
    frame[h._POP] = pop
    frame[ARS] = ["031010000000", "031010000000", "031030000000", None, None]
    frame["other"] = [5., np.nan, 0., 2., 1.]
    frame[OUTSIDE] = 0.
    y = reconcile(frame, fixed, np.full((5, 6), np.nan), workers=1, cache=tmp_path, rule=WHOLE_WAY)
    np.testing.assert_array_equal(y[2:], x[2:])
    np.testing.assert_allclose(y[:2, 5], [.55, .45], atol=1e-8, rtol=0)
    src, dst = tmp_path / "v8.parquet", tmp_path / "new.parquet"
    frame.to_parquet(src, index=False)
    release.write_grid(src, dst, y)
    expected = frame.copy()
    expected[h._CATEGORIES] = y
    pd.testing.assert_frame_equal(pd.read_parquet(dst), expected, check_exact=True)
    pd.testing.assert_frame_equal(pd.read_parquet(src), frame, check_exact=True)
    assert read_fit(dst)["ab90_reference"] == "v8_midctrl_dn"
    assert pq.read_schema(src).equals(pq.read_schema(dst))
    with pytest.raises(ValueError, match="improvement"):
        release.write_grid(src, tmp_path / "no-change.parquet", x)


def three_cells():
    """A six-person household in A (two residents), a home in B (four of six residents), room in C."""
    x = np.zeros((3, 21))
    x[0, 5] = x[1:, 1] = 1.
    x[:, [7, 14, 20]] = 1.
    frame = pd.DataFrame(x, columns=h._CATEGORIES)
    frame[h._CELL] = ["A", "B", "C"]
    frame[h._GROUP] = "square"
    frame[ARS] = "031010000000"
    return frame, x, np.array([2., 6., 6.]), np.array([0., 4., 0.])


def fit(frame, residents, population, floors=None):
    fixed = np.column_stack([residents, np.ones(3), population, np.zeros(3)])
    return fixed, reconcile(frame, fixed, np.full((3, 6), np.nan), workers=1, floors=floors, rule=WHOLE_WAY)


def test_private_residents_never_negative_and_missing_estimates_count_as_zero():
    result = private_residents(np.array([10., 5., 3.]), np.array([4., np.nan, 7.]))
    np.testing.assert_array_equal(result, [6., 5., 0.])


def test_residents_of_a_home_are_no_room_for_households():
    frame, x, population, outside = three_cells()
    # Counting everyone, the large household moves into the home. Counting private residents, it moves to C.
    np.testing.assert_allclose(fit(frame, population, population)[1][:, 5], [.1, .9, 0.], atol=1e-8, rtol=0)
    private = private_residents(population, outside)
    np.testing.assert_allclose(fit(frame, private, population)[1][:, 5], [.1, 0., .9], atol=1e-8, rtol=0)


def test_published_counts_survive_and_the_check_rejects_a_loss():
    frame, x, population, outside = three_cells()
    private = private_residents(population, outside)
    floors = np.zeros_like(x)
    floors[0, 5] = .7
    fixed, y = fit(frame, private, population, floors)
    np.testing.assert_allclose(y[:, 5], [.73, 0., .27], atol=1e-8, rtol=0)
    _, unprotected = fit(frame, private, population)
    with pytest.raises(ValueError, match="published"):
        check(x, unprotected, fixed, np.array([0]), floors)
    floors[0, 5] = np.nan
    with pytest.raises(ValueError, match="published"):
        check(x, x, fixed, np.array([0]), floors)


def test_a_stored_block_is_checked_against_the_floors(tmp_path):
    frame, x, population, outside = three_cells()
    floors = np.zeros_like(x)
    floors[0, 5] = .7
    private = private_residents(population, outside)
    fixed, unprotected = fit(frame, private, population)
    values = np.column_stack([x, fixed, np.full((3, 6), np.nan), floors])
    block = values, np.array([0]), np.array(["square"]), tmp_path, WHOLE_WAY
    y = _block(*block)
    np.testing.assert_array_equal(_block(*block), y)
    stored, = tmp_path.glob("*.npy")
    np.save(stored, unprotected)
    with pytest.raises(ValueError, match="Emptied a published household count"):
        _block(*block)


def test_solve_grid_reads_the_outside_estimate_and_the_published_tables(tmp_path):
    from tests.test_ab90_inputs import FAMILY, LIVING, SENIOR, write_archive, write_table
    frame, x, population, outside = three_cells()
    ages = np.zeros((3, 101))
    ages[:, 30] = population
    frame[h._AGES] = ages
    frame[h._POP] = population
    frame[h.HH_ADJ_100] = 1.
    frame[HH_RAW] = np.nan                     # no published total, so no anchors and no total to agree with
    frame[OUTSIDE] = [np.nan, 4., 0.]
    source = tmp_path / "grid.parquet"
    frame.to_parquet(source, index=False)
    for archive in (LIVING, FAMILY, SENIOR):
        write_table(tmp_path, archive)
    write_archive(tmp_path)
    np.testing.assert_allclose(solve_grid(source, tmp_path, 1, rule=WHOLE_WAY)[:, 5], [.1, 0., .9], atol=1e-8, rtol=0)
    write_archive(tmp_path, "A;3;–;–;–;–;–;3")     # the six-person class of A is published
    np.testing.assert_allclose(solve_grid(source, tmp_path, 1, rule=WHOLE_WAY), x, atol=1e-8, rtol=0)
    frame.drop(columns=OUTSIDE).to_parquet(source, index=False)
    with pytest.raises(ValueError, match=OUTSIDE):
        solve_grid(source, tmp_path, 1)


def test_floors_follow_their_cells_and_split_the_block_store(tmp_path):
    # Two squares, file order unlike the sorted order. Floors left in file order would be valid
    # for the sorted rows too, but swapped between A and D, so only the values show it.
    frame, _, population, outside = three_cells()
    both = pd.concat([frame, frame.assign(**{h._CELL: ["D", "E", "F"], h._GROUP: "square 2"})], ignore_index=True)
    population = np.tile(population, 2)
    residents = private_residents(population, np.tile(outside, 2))
    fixed = np.column_stack([residents, np.ones(6), population, np.zeros(6)])
    floors = np.zeros((6, 21))
    floors[[0, 3], 5] = .7, .4
    order = [3, 5, 1, 0, 2, 4]
    for given, expected in [(floors[order], [.73, 0., .27, .46, 0., .54]), (None, [.1, 0., .9, .1, 0., .9])]:
        y = reconcile(both.iloc[order], fixed[order], np.full((6, 6), np.nan), workers=1, cache=tmp_path, floors=given,
                      rule=WHOLE_WAY)
        np.testing.assert_allclose(y[:, 5], np.array(expected)[order], atol=1e-8, rtol=0)
    assert len(list(tmp_path.glob("*.npy"))) == 2


@pytest.mark.parametrize("value", [-.1, 1.1, np.nan])
def test_floors_must_lie_between_zero_and_the_v8_count(value):
    # The cells are alone in their squares, where no solver looks at the floors.
    frame, x, population, _ = three_cells()
    frame[h._GROUP] = ["1", "2", "3"]
    floors = np.zeros_like(x)
    floors[0, 5] = value
    with pytest.raises(ValueError, match="floor"):
        fit(frame, population, population, floors)
    with pytest.raises(ValueError, match="floor"):
        fit(frame, population, population, np.zeros((4, 21)))


def test_solve_grid_hands_over_private_room_every_age_and_floors_of_at_most_one(tmp_path, monkeypatch, caplog):
    from tests.test_ab90_inputs import FAMILY, LIVING, SENIOR, write_archive, write_table
    frame, x, population, outside = three_cells()
    x[0, [0, 20]] = 2.5, .3
    frame[h._CATEGORIES] = x
    ages = np.zeros((3, 101))
    ages[:, 30], ages[:, 70] = population - 1, 1
    frame = frame.join(pd.DataFrame(ages, columns=h._AGES))
    frame[h._POP] = population
    frame[h.HH_ADJ_100] = 1.
    frame[HH_RAW] = [3., 3., np.nan]           # A and B are published with three households, C is not
    frame[OUTSIDE] = outside
    order = [2, 0, 1]                          # the file starts with C
    source = tmp_path / "grid.parquet"
    frame.iloc[order].to_parquet(source, index=False)
    write_archive(tmp_path, "A;3;3;–;–;–;–;–", "B;3;0;3;–;–;–;–")
    write_table(tmp_path, LIVING, "B;3;–;3;–;–;–;–;–")
    write_table(tmp_path, FAMILY)
    write_table(tmp_path, SENIOR, "A;3;–;–;3")
    seen = []
    monkeypatch.setattr("cleancensus.ab90_grid.reconcile",
                        lambda cells, fixed, anchors, *, floors=None, **_: seen.append((fixed, floors, anchors)))
    with caplog.at_level("INFO"):
        solve_grid(source, tmp_path, 1)
    assert "Haushaltsgroesse 2, Lebensform 1, HH_Familientyp 0, HH_Seniorenstatus 1" in caplog.text
    floors = np.zeros_like(x)
    floors[0, 0], floors[0, 20], floors[1, 1], floors[1, 7] = 1., .3, 1., 1.
    np.testing.assert_array_equal(seen[0][0], np.array([[2., 1., 1., 1.], [2., 1., 5., 1.], [6., 1., 5., 1.]])[order])
    np.testing.assert_array_equal(seen[0][1], floors[order])
    np.testing.assert_array_equal(seen[0][2], np.array([[3, 0, 0, 0, 0, 0], [0, 3, 0, 0, 0, 0], [np.nan] * 6])[order])
    # Other ages for the same residents change only the two age groups.
    solve_grid(source, tmp_path, 1, ages=ages[order][:, ::-1])
    np.testing.assert_array_equal(seen[1][0], seen[0][0][:, [0, 1, 3, 2]])


def test_the_shortfall_of_private_residents_gates_the_file(tmp_path):
    frame, x, population, outside = three_cells()
    frame[h._POP] = population
    frame[OUTSIDE] = outside
    src = tmp_path / "v8.parquet"
    frame.to_parquet(src, index=False)
    into_home, beside = x.copy(), x.copy()
    into_home[:2, [1, 5]] = [[.9, .1], [.1, .9]]
    beside[[0, 2]] = into_home[:2]
    with pytest.raises(ValueError, match="deficit"):
        release.write_grid(src, tmp_path / "home.parquet", into_home)
    release.write_grid(src, tmp_path / "private.parquet", beside)
    np.testing.assert_array_equal(pd.read_parquet(tmp_path / "private.parquet")[h._CATEGORIES], beside)


def test_a_missing_outside_estimate_counts_as_nobody_in_the_file_check(tmp_path):
    frame, x, population, _ = three_cells()
    frame[h._POP] = population
    frame[OUTSIDE] = [0., np.nan, 0.]
    src, dst = tmp_path / "v8.parquet", tmp_path / "new.parquet"
    frame.to_parquet(src, index=False)
    y = x.copy()
    y[:2, [1, 5]] = [[.9, .1], [.1, .9]]
    release.write_grid(src, dst, y)
    np.testing.assert_array_equal(pd.read_parquet(dst)[h._CATEGORIES], y)


def test_build_starts_from_the_base_grids_and_writes_beside_them(tmp_path, monkeypatch):
    class Written(Exception):
        pass

    def write_release(cfg, base, target, cache):
        seen.append((cfg.version_tag, base.version_tag, target.name, cache))
        raise Written

    seen = []
    cfg = replace(candidate(), outputs_dir=tmp_path)
    base = replace(cfg, version_tag=cfg.ab90_reference, ab90_reference=None)
    monkeypatch.setattr(release, "_reference", lambda cfg: base)
    monkeypatch.setattr(release, "_national_controls", lambda base: None)
    monkeypatch.setattr(release, "_write", write_release)
    with pytest.raises(Written):
        release.build(cfg)
    assert seen == [("cleancensus_2022", "v8_midctrl_dn", cfg.out_100.name, cfg.work_dir / "ab90")]


@pytest.mark.parametrize("failing", [None, "run_sanity", "check_reports"])
def test_build_publishes_only_after_both_checks(tmp_path, monkeypatch, failing):
    def write_release(cfg, base, target, cache):
        target.write_text("grid")

    def sanity(staged, national_controls):
        for path in (staged.outputs_dir / names.consistency(staged.version_tag), staged.outputs_dir / names.conflicts(staged.version_tag)):
            path.write_text("report")
        return failing == "run_sanity"

    def reports(base, staged):
        if failing == "check_reports":
            raise ValueError("checks failed")

    cfg = replace(candidate(), outputs_dir=tmp_path)
    base = replace(cfg, version_tag=cfg.ab90_reference, ab90_reference=None)
    for path in (base.out_1, *release.kept_files(base)):
        path.write_text("base")
    before = {path.name for path in tmp_path.iterdir()}
    for name, stub in (("_reference", lambda cfg: base), ("_national_controls", lambda base: None), ("_write", write_release),
                       ("run_sanity", sanity), ("check_reports", reports)):
        monkeypatch.setattr(release, name, stub)
    if failing is None:
        release.build(cfg)
        new = {cfg.out_100.name, cfg.out_1.name, names.consistency(cfg.version_tag), names.conflicts(cfg.version_tag),
               *(path.name for path in release.kept_files(cfg))}
        assert {path.name for path in tmp_path.iterdir()} == before | new
        with pytest.raises(FileExistsError, match="--force"):
            release.build(cfg)
    else:
        with pytest.raises(ValueError, match="checks failed"):
            release.build(cfg)
        assert {path.name for path in tmp_path.iterdir()} == before     # nothing published, no staged file left


# --- accepted gap, length of the step, published numbers

def test_the_strength_goes_part_of_the_way_and_shares_the_stored_solution(tmp_path):
    frame, x, population, _ = three_cells()
    fixed = np.column_stack([population, np.ones(3), population, np.zeros(3)])
    results = [reconcile(frame, fixed, np.full((3, 6), np.nan), workers=1, cache=tmp_path, rule=Rule(strength=s))
               for s in (1., .75, .75)]
    assert len(list(tmp_path.glob("*.npy"))) == 1
    np.testing.assert_allclose(results[0][0, 5], .1, atol=1e-8)
    np.testing.assert_allclose(results[1], x + .75 * (results[0] - x), atol=1e-12)
    np.testing.assert_array_equal(results[1], results[2])     # the stored block holds the full solution, not the mix
    reconcile(frame, fixed, np.full((3, 6), np.nan), workers=1, cache=tmp_path, rule=Rule(gap_tolerance=1.41))
    assert len(list(tmp_path.glob("*.npy"))) == 2
    for wrong in (dict(strength=0.), dict(strength=1.1), dict(gap_tolerance=-1.), dict(gap_tolerance=np.inf)):
        with pytest.raises(ValueError, match="rule"):
            Rule(**wrong)


def test_a_mix_may_add_rounding_residues_but_no_conflict(monkeypatch):
    from cleancensus import ab90_grid
    frame, x, population, _ = three_cells()
    fixed = np.column_stack([population, np.ones(3), population, np.zeros(3)])
    gaps = ab90_grid._gaps
    for extra, passes in ((5e-5, True), (5e-4, False)):
        def mixed(values, limits, extra=extra):
            return gaps(values, limits) + extra * (0 < values[0, 5] < 1 and abs(values[0, 5] - .1) > .01)
        monkeypatch.setattr(ab90_grid, "_gaps", mixed)
        values = np.column_stack([x, fixed, np.full((3, 6), np.nan)])
        run = lambda: _block(values, np.array([0]), ["square"], None, Rule(strength=.75))
        if passes:
            run()
        else:
            with pytest.raises(ValueError, match="conflict"):
                run()


def test_every_published_size_is_an_anchor_and_a_blank_class_of_a_published_row_is_zero(tmp_path):
    from tests.test_ab90_inputs import write_archive
    write_archive(tmp_path, "A;9;4;–;3;–;–;–", "B;–;–;–;–;–;–;–", "C;3;3;–;–;–;–;–")
    frame = pd.DataFrame({h._CELL: ["C", "A", "B", "no row"], HH_RAW: [3., 9., np.nan, np.nan]})
    expected = np.array([[3, 0, 0, 0, 0, 0], [4, 0, 3, 0, 0, 0], [np.nan] * 6, [np.nan] * 6])
    np.testing.assert_array_equal(_anchors(frame, tmp_path), expected)
    frame[HH_RAW] = [3., 8., np.nan, np.nan]
    with pytest.raises(ValueError, match="Household totals differ"):
        _anchors(frame, tmp_path)


def finished_file(path):
    """A small v8 output: two squares of three cells in mixed order, with every column that the release step reads or replaces."""
    from cleancensus.enrich import AGE_BINS
    rng = np.random.default_rng(4)
    x = np.zeros((6, 21))
    x[[0, 3], 5] = 3.                                   # three households of six in cells with ten residents
    x[[1, 2, 4, 5], 1] = 3.
    x[:, [7, 14, 20]] = 3.
    residents = np.array([10., 20., 9., 10., 20., 9.])
    ages = np.zeros((6, 101))
    ages[:, 5:60] = rng.random((6, 55)) + .2
    ages *= (residents / ages.sum(axis=1))[:, None]
    men = rng.uniform(.3, .7, 101)
    columns = {h._CELL: list("ABCDEF"), h._GROUP: ["1", "1", "1", "2", "2", "2"], ARS: "031010000000", h._POP: residents,
               RAW_POP: residents, h.HH_ADJ_100: 3., HH_RAW: 3., OUTSIDE: [0., 0., np.nan, 0., 4., 0.], "is_orphan": False,
               "other": np.arange(6.)}
    columns |= dict(zip(h._CATEGORIES, x.T)) | dict(zip(h._AGES, ages.T))
    columns |= {f"AGE_{label}_agg": ages[:, low:high + 1].sum(axis=1) for label, low, high in AGE_BINS}
    for sex, share in (("M", men), ("F", 1 - men)):
        part = ages * share
        columns |= {f"{sex}_{a}": part[:, i] for i, a in enumerate(h._AGES)} | {f"{sex}_TOTAL": part.sum(axis=1)}
        columns |= {f"{sex}_AGE_{label}_agg": part[:, low:high + 1].sum(axis=1) for label, low, high in AGE_BINS}
    frame = pd.DataFrame(columns).iloc[[4, 0, 2, 5, 1, 3]].reset_index(drop=True)
    frame.to_parquet(path, index=False)
    return frame


def test_the_release_changes_ages_households_and_residuals_in_one_file(tmp_path, monkeypatch):
    from cleancensus import residual_grid
    from cleancensus.enrich import AGE_BINS
    from cleancensus.config import CLEANCENSUS_2022
    from tests.test_ab90_inputs import FAMILY, LIVING, SENIOR, write_ages, write_archive, write_table
    frame = finished_file(tmp_path / "v8.parquet")
    write_archive(tmp_path, *(f"{c};3;–;–;–;–;–;3" for c in "AD"), *(f"{c};3;–;3;–;–;–;–" for c in "BCEF"))
    write_table(tmp_path, LIVING, *(f"{c};3;–;3;–;–;–;–;–" for c in "ABCDEF"))
    write_table(tmp_path, FAMILY)
    write_table(tmp_path, SENIOR)
    write_ages(tmp_path, *(f"{c};{n};–;–;–;–;–;–;{n};–;–;–;–" for c, n in zip("ABCDEF", (10, 20, 9, 10, 20, 9))))
    monkeypatch.setattr(residual_grid, "residual_edits", lambda base: [(["other"], np.array([1, 4]), np.array([[70.], [80.]]))])
    cfg = replace(load_config(ROOT / "config_cleancensus_2022.toml"), destatis_dir=tmp_path)
    assert cfg.version_tag == CLEANCENSUS_2022 and cfg.destatis_raw_dir == tmp_path

    class Base:
        out_100, version_tag = tmp_path / "v8.parquet", "v8_midctrl_dn"

    handed, solve = [], release.solve_grid
    monkeypatch.setattr(release, "solve_grid", lambda *args, **kwargs: handed.append(kwargs) or solve(*args, **kwargs))
    monkeypatch.setattr(release.parallel, "default_workers", lambda: 1)
    release._write(cfg, Base, tmp_path / "new.parquet", None)
    new = pd.read_parquet(tmp_path / "new.parquet")
    assert handed[0]["rule"] == RULE_2022
    np.testing.assert_array_equal(handed[0]["ages"], new[h._AGES])     # the household step sees the new ages
    assert list(new) == list(frame) and new[h._CELL].equals(frame[h._CELL])
    assert new["other"].tolist() == [4., 70., 2., 5., 80., 3.]
    # Ages: more persons from 25 to 39 in every cell is impossible, the squares keep their persons per age.
    old_ages, ages = (f[h._AGES].to_numpy() for f in (frame, new))
    assert np.abs(ages - old_ages).max() > .01
    for square in "12":
        rows = frame[h._GROUP] == square
        np.testing.assert_allclose(ages[rows].sum(axis=0), old_ages[rows].sum(axis=0), atol=1e-6)
    np.testing.assert_allclose(ages.sum(axis=1), frame[h._POP], atol=1e-6)
    np.testing.assert_allclose(new[[f"M_{a}" for a in h._AGES]].to_numpy() + new[[f"F_{a}" for a in h._AGES]].to_numpy(), ages)
    # Households: totals per cell and square stay, three quarters of 90 % of the shortfall above the tolerance goes.
    x, y = (f[h._CATEGORIES].to_numpy() for f in (frame, new))
    np.testing.assert_allclose(y[:, :6].sum(axis=1), 3)
    short = lambda v: np.maximum(0, v[:, :6] @ np.arange(1, 7) - private_residents(frame[h._POP].to_numpy(), frame[OUTSIDE].to_numpy()))
    a, d = (frame.index[frame[h._CELL] == c][0] for c in "AD")
    np.testing.assert_allclose(short(x)[[a, d]], 8)
    np.testing.assert_allclose(short(y)[[a, d]], 8 - .75 * .9 * (8 - 1.41), atol=1e-6)
    assert (short(y) <= short(x) + 1e-6).all()
    for sex in ("", "M_", "F_"):
        single = new[[f"{sex}{a}" for a in h._AGES]].to_numpy()
        for label, low, high in AGE_BINS:
            np.testing.assert_allclose(new[f"{sex}AGE_{label}_agg"], single[:, low:high + 1].sum(axis=1), atol=1e-9)
    changed = {*h._CATEGORIES, "other"} | {c for c in frame if c.startswith(("AGE_", "M_", "F_"))}
    pd.testing.assert_frame_equal(new.drop(columns=changed), frame.drop(columns=changed))
    fit = read_fit(tmp_path / "new.parquet")
    assert (fit["ab90_reference"], fit["household_rule"]) == ("v8_midctrl_dn", "noise_anchors")
    assert (fit["household_strength"], fit["household_gap_tolerance"]) == (RULE_2022.strength, RULE_2022.gap_tolerance)
    assert (fit["cell_ages"], fit["residual_reference"]) == ("fine_age_groups", "v8_midctrl_dn")
