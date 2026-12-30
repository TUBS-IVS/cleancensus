"""Exercise municipal boundaries, file output, and the v8.1 release conditions."""
from dataclasses import replace
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow.parquet as pq
import pytest

from cleancensus import ab90_release as release, households as h, names
from cleancensus.ab90_grid import ARS, OUTSIDE, RAW_POP, _block, check, private_residents, reconcile, solve_grid
from cleancensus.config import load_config
from cleancensus.pipeline import plan
from cleancensus.plausibility import HH_RAW
from cleancensus.stages import read_fit

ROOT = Path(__file__).resolve().parents[1]


def candidate():
    return load_config(ROOT / "config_v81.toml")


def test_reference_and_limits(tmp_path):
    cfg = candidate()
    original = load_config(ROOT / "config_v8.toml")
    assert cfg.ab90_reference == original.version_tag == "v8_midctrl_dn"
    assert cfg.version_tag == "v8.1_midctrl_dn"
    assert replace(cfg, version_tag=original.version_tag, ab90_reference=None) == original
    assert [s["name"] for s in plan(cfg)] == ["ab90", "sanity"]
    with pytest.raises(ValueError, match="ab90"):
        plan(cfg, from_stage="tenure")
    with pytest.raises(FileNotFoundError, match="reference"):
        release.build(replace(cfg, outputs_dir=tmp_path))
    with pytest.raises(ValueError, match="distinct"):
        release.build(replace(cfg, version_tag=cfg.ab90_reference))
    with pytest.raises(ValueError, match="v8_midctrl"):
        path = tmp_path / "unsafe.toml"
        path.write_text(cfg.config_path.read_text(encoding="utf-8").replace("v8.1_", "v8_"), encoding="utf-8")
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
    y = reconcile(frame, fixed, np.full((5, 6), np.nan), workers=1, cache=tmp_path)
    np.testing.assert_array_equal(y[2:], x[2:])
    np.testing.assert_allclose(y[:2, 5], [.55, .45], atol=1e-8, rtol=0)
    src, dst = tmp_path / "v8.parquet", tmp_path / "v81.parquet"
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


def test_reports_must_confirm_gain_and_preserve_existing_rules(tmp_path):
    cfg = replace(candidate(), outputs_dir=tmp_path)
    base = replace(cfg, version_tag=cfg.ab90_reference, ab90_reference=None)
    before = pd.DataFrame([
        ["100m", "Haushaltsgroesse", "minimum_persons_vs_population", False, "fail", 20, 7, 3., 20.],
        ["1km", "Energietraeger", "child_category/Gas", True, "fail", 2, 1, 2., 2.],
    ], columns=["level", "topic", "rule", "guaranteed", "status", "checked",
                "at_least_one", "maximum", "absolute_sum"])
    before.to_csv(tmp_path / names.consistency(base.version_tag), index=False)
    report = tmp_path / names.consistency(cfg.version_tag)
    before.to_csv(report, index=False)
    with pytest.raises(ValueError, match="reduction"):
        release.check_reports(base, cfg)
    after = before.copy()
    after.loc[0, "absolute_sum"] = 6.
    after.to_csv(report, index=False)
    release.check_reports(base, cfg)
    for field, value in [("at_least_one", 2), ("maximum", 3.), ("checked", 1)]:
        broken = after.copy()
        broken.loc[1, field] = value
        broken.to_csv(report, index=False)
        with pytest.raises(ValueError, match="consistency"):
            release.check_reports(base, cfg)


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
    return fixed, reconcile(frame, fixed, np.full((3, 6), np.nan), workers=1, floors=floors)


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
    block = values, np.array([0]), np.array(["square"]), tmp_path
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
    frame[h._POP] = frame[RAW_POP] = population
    frame[h.HH_ADJ_100] = 1.
    frame[HH_RAW] = np.nan                     # no published total, so no anchors and no total to agree with
    frame[OUTSIDE] = [np.nan, 4., 0.]
    source = tmp_path / "grid.parquet"
    frame.to_parquet(source, index=False)
    for archive in (LIVING, FAMILY, SENIOR):
        write_table(tmp_path, archive)
    write_archive(tmp_path)
    np.testing.assert_allclose(solve_grid(source, tmp_path, 1)[:, 5], [.1, .9, 0.], atol=1e-8, rtol=0)
    np.testing.assert_allclose(solve_grid(source, tmp_path, 1, protect=True)[:, 5], [.1, 0., .9], atol=1e-8, rtol=0)
    write_archive(tmp_path, "A;3;–;–;–;–;–;3")     # the six-person class of A is published
    np.testing.assert_allclose(solve_grid(source, tmp_path, 1, protect=True), x, atol=1e-8, rtol=0)
    frame.drop(columns=OUTSIDE).to_parquet(source, index=False)
    with pytest.raises(ValueError, match=OUTSIDE):
        solve_grid(source, tmp_path, 1, protect=True)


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
        y = reconcile(both.iloc[order], fixed[order], np.full((6, 6), np.nan), workers=1, cache=tmp_path, floors=given)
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
    frame[h._POP] = frame[RAW_POP] = population
    frame[h.HH_ADJ_100] = 1.
    frame[HH_RAW] = np.nan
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
                        lambda cells, fixed, anchors, *, floors=None, **_: seen.append((fixed, floors)))
    with caplog.at_level("INFO"):
        solve_grid(source, tmp_path, 1, protect=True)
    assert "Haushaltsgroesse 2, Lebensform 1, HH_Familientyp 0, HH_Seniorenstatus 1" in caplog.text
    solve_grid(source, tmp_path, 1)
    floors = np.zeros_like(x)
    floors[0, 0], floors[0, 20], floors[1, 1], floors[1, 7] = 1., .3, 1., 1.
    np.testing.assert_array_equal(seen[0][0], np.array([[2., 1., 1., 1.], [2., 1., 5., 1.], [6., 1., 5., 1.]])[order])
    np.testing.assert_array_equal(seen[0][1], floors[order])
    np.testing.assert_array_equal(seen[1][0][:, 0], population[order])
    assert seen[1][1] is None


CHAINS = [("config_v81.toml", "v8.1_midctrl_dn", "v8_midctrl_dn", "ab90"),
          ("config_v82.toml", "v8.2_midctrl_dn", "v8_midctrl_dn", "ab90"),
          ("config_v9.toml", "v9_ab90_midctrl_dn", "v8.1_midctrl_dn", "residuals"),
          ("config_denoise.toml", "v10_midctrl_dn", "v8.2_midctrl_dn", "residuals")]


@pytest.mark.parametrize("profile,tag,reference,step", CHAINS)
def test_every_profile_names_its_reference_and_step(profile, tag, reference, step, tmp_path):
    from cleancensus.config import balances_residuals
    cfg = load_config(ROOT / profile)
    assert (cfg.version_tag, cfg.ab90_reference) == (tag, reference)
    assert [s["name"] for s in plan(cfg)] == [step, "sanity"]
    assert balances_residuals(tag) == (step == "residuals")
    with pytest.raises(FileNotFoundError, match="reference"):
        release.build(replace(cfg, outputs_dir=tmp_path))


def test_only_the_superseded_release_keeps_the_old_rule():
    from cleancensus.config import V81, V82
    assert [release.protects(tag) for tag in (V81, V82)] == [False, True]


def test_private_deficit_gates_the_file_and_marks_the_rule(tmp_path):
    frame, x, population, outside = three_cells()
    frame[h._POP] = population
    frame[OUTSIDE] = outside
    src = tmp_path / "v8.parquet"
    frame.to_parquet(src, index=False)
    into_home, beside = x.copy(), x.copy()
    into_home[:2, [1, 5]] = [[.9, .1], [.1, .9]]
    beside[[0, 2]] = into_home[:2]
    release.write_grid(src, tmp_path / "all.parquet", into_home)
    assert "household_rule" not in read_fit(tmp_path / "all.parquet")
    with pytest.raises(ValueError, match="deficit"):
        release.write_grid(src, tmp_path / "home.parquet", into_home, private=True)
    release.write_grid(src, tmp_path / "private.parquet", beside, private=True)
    assert read_fit(tmp_path / "private.parquet")["household_rule"] == "private_floors"


def test_a_missing_outside_estimate_counts_as_nobody_in_the_file_check(tmp_path):
    frame, x, population, _ = three_cells()
    frame[h._POP] = population
    frame[OUTSIDE] = [0., np.nan, 0.]
    src, dst = tmp_path / "v8.parquet", tmp_path / "v82.parquet"
    frame.to_parquet(src, index=False)
    y = x.copy()
    y[:2, [1, 5]] = [[.9, .1], [.1, .9]]
    release.write_grid(src, dst, y, private=True)
    np.testing.assert_array_equal(pd.read_parquet(dst)[h._CATEGORIES], y)


@pytest.mark.parametrize("profile,rule", [("config_v81.toml", False), ("config_v82.toml", True)])
def test_build_hands_the_rule_of_the_version_to_both_steps(profile, rule, tmp_path, monkeypatch):
    class Written(Exception):
        pass

    def write_grid(*_, private):
        seen.append(private)
        raise Written

    seen = []
    cfg = replace(load_config(ROOT / profile), outputs_dir=tmp_path)
    monkeypatch.setattr(release, "_reference", lambda cfg: cfg)
    monkeypatch.setattr(release, "_national_controls", lambda base: None)
    monkeypatch.setattr(release, "solve_grid", lambda *_, protect, **__: seen.append(protect))
    monkeypatch.setattr(release, "write_grid", write_grid)
    with pytest.raises(Written):
        release.build(cfg)
    assert seen == [rule, rule]
