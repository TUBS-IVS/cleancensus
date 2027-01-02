import json
import os
from pathlib import Path
import shutil

import numpy as np
import pandas as pd
import pytest

from cleancensus.estimation import households as h
from cleancensus.estimation.greater_braunschweig import checks, compare, districts, households, residents, weights
from cleancensus.estimation.greater_braunschweig.inputs import LISTED, Inputs


class Tables:
    """Stands in for the input folder."""

    def __init__(self, **tables):
        self.tables = tables

    def csv(self, name, **_):
        return self.tables[name.split("/")[1].split(".")[0]].copy()

    parquet = csv


def people(seed=1, cells=12):
    rng = np.random.default_rng(seed)
    return rng.gamma(0.6, 3.0, (cells, 202)) * (rng.random((cells, 202)) < 0.6)


def test_every_input_is_listed_with_a_checksum_and_a_source():
    listed = json.loads(LISTED.read_bytes())
    assert len(listed) > 25
    for name, entry in listed.items():
        assert len(entry["sha256"]) == 64 and entry["content"], name
    assert not any("2025" in name and "register" in name for name in listed)


def test_changed_inputs_are_refused(tmp_path, monkeypatch):
    (tmp_path / "a.csv").write_text("ars,n\n031010000000,1\n")
    inputs = Inputs(tmp_path)
    inputs.listed = {"a.csv": {"sha256": h.sha256(tmp_path / "a.csv")}}
    inputs.check()
    assert inputs.csv("a.csv").ars[0] == "031010000000"
    (tmp_path / "a.csv").write_text("ars,n\n031010000000,2\n")
    with pytest.raises(ValueError, match="a.csv"):
        inputs.check()
    with pytest.raises(KeyError, match="not listed"):
        inputs.path("b.csv")


def test_bands_and_single_ages_go_together():
    single = people()
    bands = residents.in_bands(single)
    np.testing.assert_allclose(residents.in_single_ages(single, bands), single)
    bands[0] *= 1.5
    np.testing.assert_allclose(residents.in_single_ages(single, bands).sum(1), bands.sum(1))


def test_a_new_cell_gets_the_ages_of_the_town():
    single = people()
    single[3] = 0
    bands = residents.in_bands(single)
    bands[3] = bands.sum(0) * 0.1
    new = residents.in_single_ages(single, bands)[3]
    np.testing.assert_allclose(new / new.sum(), single.sum(0) / single.sum())


def test_residents_follow_new_buildings_and_the_town_keeps_its_ages():
    base = residents.in_bands(people())
    start = base.sum(1)
    before = start.copy()
    after = before.copy()
    after[2] += 60.0
    moved = residents.follow_buildings(base, before, after, start, cap=100.0)
    np.testing.assert_allclose(moved.sum(0), base.sum(0))
    assert moved[2].sum() > start[2] + 40 and (np.delete(moved.sum(1), 2) < np.delete(start, 2)).all()
    capped = residents.follow_buildings(base, before, after, start, cap=5.0)
    assert capped[2].sum() < start[2] + max(start[2], 5.0) + 1e-9


def test_residents_stay_where_the_map_lost_every_building():
    base = residents.in_bands(people())
    before = base.sum(1)
    after = before.copy()
    after[4] = 0.0
    moved = residents.follow_buildings(base, before, after, before, cap=100.0)
    np.testing.assert_allclose(moved[4], base[4])


def test_vacancy_is_refilled_without_changing_the_town():
    base = residents.in_bands(people())
    factor = np.ones(len(base))
    factor[1] = 1.2
    filled = residents.refill(base, factor)
    np.testing.assert_allclose(filled.sum(0), base.sum(0))
    assert filled[1].sum() > base[1].sum()


def test_a_shrinking_town_with_many_empty_homes_mostly_ages():
    growing, shrinking = residents.reliance([0.01, -0.01], np.array([0.01, 0.002]), np.array([0.01, 0.04]))
    assert growing == 1.0 and shrinking == pytest.approx(0.002 / 0.05)


def test_cells_on_a_border_belong_to_both_districts():
    import geopandas as gp
    import shapely as sh

    shapes = gp.GeoDataFrame({"name": ["west", "east"]}, geometry=[sh.box(0, 0, 1000, 1000), sh.box(1000, 0, 2000, 1000)], crs=3035)
    cells = pd.DataFrame({"id": ["a", "b", "c"], "ars": "031010000000", "x": [500, 1025, 5000], "y": [500, 500, 500]})
    links = residents.district_shares(cells, shapes).set_index(["cell_id", "district"])
    assert links.weight["a", "west"] == 1 and links.weight["b", "west"] == pytest.approx(0.25)
    assert links.weight["b", "east"] == pytest.approx(0.75)
    assert links.nearest_only["c", "east"] and links.weight["c", "east"] == 1


def test_household_sizes_of_an_empty_age_follow_the_county_and_then_germany():
    members = np.zeros((3, 22, 6))
    members[0, 0], members[2, 1] = [0, 2, 2, 0, 0, 0], [1, 0, 0, 0, 0, 0]
    members[:, 2:] = [1, 1, 1, 1, 1, 1]
    shares = households.size_shares(members, ["03101", "03101", "03151"])
    np.testing.assert_allclose(shares.sum(2), 1)
    np.testing.assert_allclose(shares[1, 0], [0, 0.5, 0.5, 0, 0, 0])      # county
    np.testing.assert_allclose(shares[2, 0], [0, 0.5, 0.5, 0, 0, 0])      # nobody in the county, so Germany
    np.testing.assert_allclose(shares[0, 1], [1, 0, 0, 0, 0, 0])


def test_households_with_minors_stay_between_their_limits():
    groups = pd.DataFrame({"hh_6plus": [0.0, 0.0, 1.0], "hh_5": 0.0, "hh_4": 0.0, "hh_3": [1.0, 1.0, 0.0], "hh_2": [1.0, 1.0, 0.0],
                           "size_6plus_members": [0.0, 0.0, 7.0], "private_estimate": [6.0, 6.0, 7.0], "adults": [3.0, 6.0, 1.0]})
    lower, upper = households._minor_limits(groups)
    np.testing.assert_allclose(lower, [2, 0, 1])
    np.testing.assert_allclose(upper, [2, 0, 1])


def goal_inputs(**changed):
    key = dict(ars=["031010000000"] * 2 + ["031530019019"] * 2, district=["a", "b", "c", "d"])
    prior = pd.DataFrame(dict(**key, city="x", prior_date="2024-12", population=[60.0, 40.0, 5.0, 5.0], hh=1.0, one=1.0, two=1.0, stock=np.nan))
    housing = pd.DataFrame(dict(**key, p24=prior.population, added=[0.0, 10.0, 0.0, 0.0], E=[55.0, 45.0, 4.0, 6.0]))
    seen = pd.DataFrame(dict(**key, p22=[50.0, 50.0, np.nan, np.nan], p24=prior.population))
    return Tables(prior_2024=prior, new_housing=housing.assign(**changed), residents=seen)


def goal_cells():
    cells = pd.DataFrame({h.CELL: list("ABCD"), h.ARS: ["031010000000"] * 2 + ["031530019019"] * 2, h.POP: [60.0, 50.0, 5.0, 5.0],
                          h.REF + h.POP: [60.0, 40.0, 5.0, 5.0]})
    links = pd.DataFrame({"cell_id": list("ABCD"), "ars": cells[h.ARS], "district": list("abcd"), "weight": 1.0})
    return cells, links


def test_district_goals_follow_the_change_of_the_register_and_new_homes():
    table, _ = districts.goals(goal_inputs(), *goal_cells())
    goal = table.set_index("district").target
    # Census 60 and 40, register 1.2 and 0.8 times 2022, so 72 to 32 of the 100 residents without new homes, then 10 in b.
    np.testing.assert_allclose(goal[["a", "b"]], [100 * 72 / 104, 100 * 32 / 104 + 10])
    np.testing.assert_allclose(goal[["c", "d"]], [4, 6])                  # only 2024 is known
    assert table.goal_type.tolist() == ["change", "change", "E", "E"]


def test_district_tables_of_different_years_are_refused():
    inputs = goal_inputs()
    inputs.tables["residents"]["p24"] += 1
    with pytest.raises(ValueError, match="belong together"):
        districts.goals(inputs, *goal_cells())


def group(**changed):
    values = dict(one=1.0, two=1.0, three=1.0, four=0.0, five=0.0, more=0.0, members=0.0, minors=1.0, younger=3.0, with_minors=1.0,
                  old=1.0, mixed=0.0, young=2.0) | changed
    return np.array(list(values.values()))


def test_controls_with_real_households_behind_them_pass():
    # A senior alone, a couple, a couple with a child.
    assert checks.residual(group(younger=4.0)) < 1e-9


def test_controls_nobody_can_live_in_fail():
    assert checks.residual(group(younger=4.0, minors=3.0)) == np.inf      # more minors than places
    assert checks.residual(group(younger=4.0, with_minors=3.0)) == np.inf


def test_large_households_keep_their_mean_size():
    # Half a household of 6 and half of 7: six and a half people in one household, one of them an adult at least.
    assert checks.residual(group(one=0.0, two=0.0, three=0.0, more=1.0, members=6.5, minors=4.5, younger=2.0,
                                 old=0.0, young=1.0)) < 1e-9


def town_cells():
    """Two km squares of one town. The first has empty homes ready to move in."""
    cells = pd.DataFrame({"x": [50, 150, 1050, 1150], "y": 50, "ars": "031010000000", "cell_id": list("ABCD"), "original": [True, True, True, False],
                          "v9": [50.0, 50.0, 100.0, 0.0], "active_rate": [10.0, 0.0, 0.0, 0.0], "vacancy_rate": [20.0, 0.0, 0.0, 0.0],
                          "empty": [5.0, 0.0, 0.0, 0.0], "occupied": [20.0, 25.0, 50.0, 0.0]})
    towns = pd.DataFrame({"residents_census": 200.0, "residents_2022": 200.0, "residents_2025": 206.0, "dwellings_census": 100.0, "dwellings_2025": 103.0,
                          "new_2022": 0.0, "new_2023": 1.0, "new_2024": 1.0, "new_2025": 1.0}, index=pd.Index(["031010000000"], name="ars"))
    return cells, towns


def test_empty_homes_draw_residents_into_their_square():
    potential, m = weights.market(*town_cells())
    assert potential[0] == potential[1] > 0 > potential[2] and potential[3] == 0
    np.testing.assert_allclose(potential[:3] @ [20.0, 25.0, 50.0], 0, atol=1e-12)
    assert 0 < m.market.iat[0] < 1 and m.built.iat[0] == 3


def test_new_homes_follow_the_official_completions():
    import shapely as sh

    cells, towns = town_cells()
    house = lambda x: sh.box(x, 40, x + 20, 60)
    old = pd.DataFrame({"oid": [1, 2, 3], "x": [50, 150, 1050], "y": 50, "geom": [house(40), house(140), house(1040)], "use": 1, "residents": [50.0, 50.0, 100.0]})
    new = pd.concat([old, pd.DataFrame({"oid": [9], "x": [1150], "y": [50], "geom": [house(1140)], "use": [1], "residents": [5.0]})], ignore_index=True)
    d, _ = weights.weights(cells, towns, old, new)
    share = d.w25 / d.w25.sum() * 206
    np.testing.assert_allclose(d.w22[:3], d.w25[:3])
    assert d.w22[3] == 0 and share[3] == pytest.approx(3 * 2.12, rel=0.05)      # three dwellings, 2.12 residents each


def finished_run(folder):
    """A grid of four districts, two of them with a register of 2022, and the registers of 2025."""
    cells, links = goal_cells()
    cells[h.POP] = [66.0, 44.0, 5.0, 5.0]
    cells = pd.concat([cells, pd.DataFrame(0.0, index=cells.index, columns=["dwellings", "private_estimate", *h.AGES])], axis=1)
    for stage in ("annual", "clean"):
        (folder / stage).mkdir(parents=True)
        cells.to_parquet(folder / stage / "cells_100m.parquet")
    links.to_parquet(folder / "district_weights.parquet")
    registers = pd.DataFrame({"ars": cells[h.ARS], "city": list("xxyy"), "district": list("abcd"), "p22": [70.0, 30.0, np.nan, np.nan], "p25": [70.0, 30.0, 6.0, 4.0]})
    registers[["ars", "district"]].assign(goal_type=["change", "change", "E", "E"], p24=[78.0, 22.0, 6.0, 4.0]).to_csv(folder / "goals.csv", index=False)
    return registers


def test_the_comparison_takes_out_a_lasting_gap(tmp_path):
    scores = compare.compare(tmp_path, finished_run(tmp_path)).set_index(["scope", "metric"])
    assert scores.mae["x", "change"] == pytest.approx(0) and scores.mae["x", "level"] == pytest.approx(11)
    assert scores.n["all", "change"] == 2 and scores.mae["y", "level"] == pytest.approx(1)
    # Who carries the registers of 2024 on misses 78 and 22 of 100 residents by 8 each, in a town of 110.
    carried_on = pd.read_csv(tmp_path / "districts.csv").carried_on
    assert carried_on.to_numpy() == pytest.approx([8.8, -8.8, np.nan, np.nan], nan_ok=True)


def test_the_registers_of_2024_come_from_the_goals(tmp_path):
    """A table of registers that holds them as well changes nothing."""
    registers = finished_run(tmp_path)
    compare.compare(tmp_path, registers)
    expected = (tmp_path / "districts.csv").read_bytes()
    compare.compare(tmp_path, registers.assign(p24=1.0))
    assert (tmp_path / "districts.csv").read_bytes() == expected


@pytest.mark.parametrize("damage", ["lost", "double", "unknown", "no 2025", "no 2022", "2022 where none belongs"])
def test_incomplete_registers_are_refused(tmp_path, damage):
    registers = finished_run(tmp_path)
    if damage == "lost":
        registers = registers.drop(index=0)
    elif damage == "double":
        registers = pd.concat([registers, registers[:1]], ignore_index=True)
    elif damage == "unknown":
        registers.loc[3, "district"] = "z"
    else:
        row, column, value = {"no 2025": (2, "p25", np.nan), "no 2022": (1, "p22", np.nan), "2022 where none belongs": (3, "p22", 4.0)}[damage]
        registers.loc[row, column] = value
    with pytest.raises(ValueError, match="registers"):
        compare.compare(tmp_path, registers)


@pytest.mark.parametrize("column", ["p25", "p22"])
def test_a_town_of_zeros_is_refused_and_a_district_of_zeros_is_not(tmp_path, column):
    """A town without residents cannot be set to its official total. Its districts dropped out of the score unnoticed."""
    registers = finished_run(tmp_path)
    compare.compare(tmp_path, registers.assign(**{column: registers[column].mask(registers.index == 1, 0.0)}))
    with pytest.raises(ValueError, match="without residents"):
        compare.compare(tmp_path, registers.assign(**{column: registers[column].mask(registers.index < 2, 0.0)}))


def test_a_grid_without_a_cell_of_a_district_is_refused(tmp_path):
    registers, path = finished_run(tmp_path), tmp_path / "clean/cells_100m.parquet"
    pd.read_parquet(path)[1:].to_parquet(path)
    with pytest.raises(ValueError, match="not in the grid"):
        compare.compare(tmp_path, registers)


def test_the_control_needs_the_same_cells_in_any_order(tmp_path):
    registers = finished_run(tmp_path / "run")
    finished_run(tmp_path / "control")
    path = tmp_path / "control/annual/cells_100m.parquet"
    cells = pd.read_parquet(path)
    cells[::-1].to_parquet(path)
    compare.compare(tmp_path / "run", registers, tmp_path / "control")
    assert pd.read_csv(tmp_path / "run/k7.csv").people.eq(0).all()
    for damaged in (cells[1:], cells.assign(dwellings=[np.nan, 0.0, 0.0, 0.0])):
        damaged.to_parquet(path)
        with pytest.raises(ValueError, match="control"):
            compare.compare(tmp_path / "run", registers, tmp_path / "control")


WEST, EAST = "031010000000", "031020000000"                                # towns with a register, the first without one for 2022


def city(monkeypatch, drop=None):
    """Two towns with two districts of two cells each: students in "a", teenagers with their parents in "b"."""
    import geopandas as gp
    import shapely as sh

    table = pd.DataFrame({"cell_id": [f"{t}{i}" for t in "we" for i in range(4)], "ars": [WEST] * 4 + [EAST] * 4, "original": True,
                          "x": [50, 150, 1050, 1150] * 2, "y": [50] * 4 + [5050] * 4})
    census = np.zeros((8, 202))
    for i in range(8):
        for sex in (0, 101):
            if i % 4 < 2:
                census[i, sex + 20:sex + 25], census[i, sex + 60:sex + 65] = 30.0, 5.0
            else:
                census[i, sex + 15:sex + 20], census[i, sex + 20:sex + 25], census[i, sex + 45:sex + 50] = 30.0, 1.0, 40.0
    source = pd.DataFrame(census, columns=h.AGES, index=table.cell_id).assign(**{h.HH_ADJ_100: 1.0})
    cohort = pd.DataFrame(residents.ages.grown(census.reshape(8, 2, 101), 3).reshape(8, 202), index=table.cell_id, columns=h.AGES)
    table = pd.concat([table, cohort.reset_index(drop=True)], axis=1)
    boxes = [sh.box(x, y, x + 1000, y + 1000) for y in (0, 5000) for x in (0, 1000)]
    shapes = gp.GeoDataFrame({"city": ["West", "West", "East", "East"], "district": list("abab")}, geometry=boxes, crs=3035)
    monkeypatch.setattr(residents, "town_shapes", lambda _, name: shapes[shapes.city.eq(name)].rename(columns={"district": "name"}).reset_index(drop=True))
    rows = [dict(ars=ars, city=name, district=d, date=f"{year}-12-31", age=age, residents=n)
            for ars, name, years in ((WEST, "West", (2024,)), (EAST, "East", (2022, 2024))) for year in years
            for d, counts in (("a", (400, 200, 100)), ("b", (600, 820, 0))) for age, n in zip((0, 25, 60), counts)]
    return Tables(registers_by_age=pd.DataFrame(rows)), table, source, cohort


def test_students_stay_where_students_live(monkeypatch):
    inputs, table, source, cohort = city(monkeypatch)
    before = table[h.AGES].to_numpy().copy()
    young = [name for name in h.AGES if int(name.split("_")[-1]) in range(20, 23)]
    share = lambda t: t[young].sum(axis=1)[[0, 1]].sum() / t[young].sum(axis=1)[:4].sum()
    after, notes = residents.who_lives_where(inputs, table.copy(), source, cohort)
    assert share(table) < 0.05 and share(after) > 0.4       # not more: every cell keeps its residents
    np.testing.assert_allclose(after[h.AGES].sum(axis=1), before.sum(1), atol=1e-6)
    np.testing.assert_allclose(after[h.AGES].to_numpy()[:4].sum(0), before[:4].sum(0), atol=1e-6)
    assert notes["West"]["compared_with"] == "level" and notes["East"]["compared_with"] == "change since 2022"
    assert notes["West"]["districts"] == 2 and notes["West"]["largest_gap"] < 1


def test_the_register_of_2024_is_held_against_the_model_of_2024(monkeypatch):
    inputs, table, source, cohort = city(monkeypatch)
    asked, goal = [], residents.ages.register_goal

    def watch(*args, years, before, unclear):
        asked.append((years, before is not None, len(unclear)))
        return goal(*args, years=years, before=before, unclear=unclear)

    monkeypatch.setattr(residents.ages, "register_goal", watch)
    residents.who_lives_where(inputs, table, source, cohort)
    assert asked == [(2, False, 4), (2, True, 4)]


def test_a_register_of_the_estimated_year_is_refused(monkeypatch):
    inputs, table, source, cohort = city(monkeypatch)
    inputs.tables["registers_by_age"]["date"] = inputs.tables["registers_by_age"].date.replace("2024-12-31", "2025-12-31")
    with pytest.raises(ValueError, match="one year before"):
        residents.who_lives_where(inputs, table, source, cohort)


def test_a_lost_table_of_2022_does_not_turn_change_into_level(monkeypatch):
    inputs, table, source, cohort = city(monkeypatch)
    seen = inputs.tables["registers_by_age"]
    inputs.tables["registers_by_age"] = seen[~(seen.city.eq("East") & seen.date.eq("2022-12-31"))]
    with pytest.raises(ValueError, match="2022"):
        residents.who_lives_where(inputs, table, source, cohort)


def test_a_district_with_a_suppressed_age_group_has_no_goal(monkeypatch):
    inputs, table, source, cohort = city(monkeypatch)
    seen = inputs.tables["registers_by_age"] = inputs.tables["registers_by_age"].astype({"residents": float})
    seen.loc[seen.city.eq("East") & seen.date.eq("2024-12-31") & seen.district.eq("b") & seen.age.eq(25), "residents"] = np.nan
    _, notes = residents.who_lives_where(inputs, table, source, cohort)
    assert notes["East"]["districts"] == 1 and notes["East"]["without_goal"] == 1 and notes["West"]["districts"] == 2


def test_care_homes_on_both_maps_keep_the_ages_of_the_census():
    """One care home that stays, one that closes, and shared housing with and without old people."""
    cells = pd.DataFrame({h.CELL: list("ABCD"), h.ARS: WEST, h.POP: 20.0, h.OUTSIDE: 10.0})
    before = np.zeros((4, 2, 101))
    before[:3, :, 85], before[3, :, 30] = 10.0, 10.0
    cells = pd.concat([cells, pd.DataFrame(before.reshape(4, 202), columns=h.AGES)], axis=1)
    values = residents.ages.grown(before, 3)
    site = lambda ids, uses: pd.DataFrame({"id": ids, "key": [f"k{i}" for i in ids], "use": uses, "ars": WEST})
    inputs = Tables(sites_2022=site(list("ABCD"), ["care", "care", "group", "group"]), sites_2025=site(list("ACD"), ["care", "group", "group"]))
    after, share = residents.keep_care_homes(inputs, cells, values)
    np.testing.assert_allclose(share, [0.5, 0, 0.5, 0])
    assert after[0, 0, 85] > after[1, 0, 85]
    np.testing.assert_allclose(after.sum((1, 2)).sum(), values.sum())


def test_census_cells_change_by_at_most_five_percent():
    cells = pd.DataFrame({h.POP: [100.0, 50.0], h.HH_ADJ_100: [50.0, 20.0]})
    new = pd.Series([False, True])
    with pytest.raises(ValueError, match="more than the limit"):
        districts.check_limits(cells, new, np.array([90.0, 10.0]), np.array([50.0, 20.0]))


@pytest.mark.parametrize("name, value", [("M_AGE_20_29_agg", 10), ("AGE_80_plus_agg", 42), ("F_AGE_15_17_agg", 3), ("AGE_33", 2), ("M_TOTAL", 101),
                                         ("Unter18_Alter_in_5_Altersklassen_100m-Gitter", 36), ("a18bis29_Alter_in_5_Altersklassen_100m-Gitter", 24),
                                         ("Unter10_Alter_in_10er-Jahresgruppen_100m-Gitter", 20), ("a80undaelter_Alter_in_10er-Jahresgruppen_100m-Gitter", 42)])
def test_ages_are_added_up_apart_from_the_export(name, value):
    frame = pd.DataFrame(np.ones((1, 202)), columns=h.AGES).assign(**{name: float(value)})
    assert checks._age_totals(frame) == 0
    frame[name] += 1
    assert checks._age_totals(frame) == 1


def test_goals_are_computed_again_from_the_census():
    inputs, (cells, links) = goal_inputs(), goal_cells()
    table, _ = districts.goals(inputs, cells, links)
    census = cells.set_index(h.CELL)[h.REF + h.POP]
    totals = pd.Series({"031010000000": 110.0, "031530019019": 10.0})
    assert checks._goal_gap(inputs, table, links, census, totals) < 1e-9
    table.loc[0, "target"] += 1
    assert checks._goal_gap(inputs, table, links, census, totals) == pytest.approx(1)


def rows():
    """Cells of two towns in three squares, the two cells of the third joined to one control group."""
    cells = pd.DataFrame({h.ARS: ["w", "w", "e", "e"], h.PARENT: ["s1", "s2", "s3", "s3"]}, index=["c1", "c2", "c3", "c4"])
    keys = pd.DataFrame({"cell_id": cells.index, "control_id": ["c1", "c2", "e_s3", "e_s3"]})
    groups, towns = ["c1", "c2", "e_s3"], pd.DataFrame({"ars": ["w", "w", "e"], "district": ["a", "b", "a"]})
    return dict(cells=cells, squares=["s1", "s2", "s3"], keys=keys, controls=groups, pools=groups[2:], minors=groups, goals=towns,
                towns=["w", "e"], districts=towns)


def test_complete_tables_pass():
    checks.check_rows(**rows())


@pytest.mark.parametrize("table, name", [("squares", "cells_1km"), ("keys", "control_keys"), ("controls", "household_controls"),
                                         ("pools", "pooled_controls"), ("minors", "with_minors_soft"), ("goals", "goals.csv")])
@pytest.mark.parametrize("damage", ["lost", "double"])
def test_a_lost_or_double_row_is_refused(table, name, damage):
    given = rows()
    frame = given[table]
    if isinstance(frame, list):
        given[table] = frame[:-1] if damage == "lost" else frame + frame[-1:]
    else:
        given[table] = frame[:-1] if damage == "lost" else pd.concat([frame, frame[-1:]])
    with pytest.raises(ValueError, match=f"rows in {name}"):
        checks.check_rows(**given)


def test_a_lost_town_is_refused():
    given = rows()
    for table, field in (("goals", "ars"), ("cells", h.ARS)):
        with pytest.raises(ValueError, match="rows in"):
            checks.check_rows(**given | {table: given[table][given[table][field].ne("e")]})


def test_the_solver_of_every_town_is_recorded(monkeypatch):
    cells = pd.DataFrame({h.CELL: ["c1", "c2"], h.ARS: ["w", "w"], "has_reference_2022": True, h.POP: [4.0, 2.0], h.HH_ADJ_100: [2.0, 1.0],
                          "dwellings": [2.0, 1.0]})
    prior = pd.DataFrame({"ars": ["w"], "district": ["a"], "stock": [np.nan]})
    fits = [dict(ars="w", path="constrained", max_abs_margin_residual=1e-9)]
    monkeypatch.setattr(districts.regional, "fit", lambda *_: fits)
    solver, *_ = districts.calibrate(cells, prior, None, None, None)
    assert solver == dict(municipalities=fits, paths={"constrained": 1})
    fits[0]["path"] = "skipped"
    with pytest.raises(ValueError, match="No district fit"):
        districts.calibrate(cells, prior, None, None, None)


def test_new_homes_in_an_empty_census_cell_are_counted_as_left_out():
    cells = pd.DataFrame({h.CELL: ["CRS3035RES100mN3200000E4300000", "CRS3035RES100mN3200000E4300100"], h.ARS: "w", "target_ars": "w", h.PARENT: "s",
                          residents.TEN_KM: "t", "geo_method": "census", **{c: [0, 100] for c in residents.XY}, **dict.fromkeys(residents.REGION_TYPES, 1),
                          h.POP: [202.0, 0.0], h.HH_ADJ_100: [90.0, 0.0], h.DWELLINGS_BY_TYPE: [95.0, 0.0], **dict.fromkeys(h.AGES, 1.0)})
    table = pd.DataFrame(np.array([[1.0], [0.5]]) * np.ones(202), columns=h.AGES, index=cells[h.CELL]).assign(ars="w", original=True, km_id="s", x=0, y=0)
    everyone, values, left_out = residents.add_cells(cells, np.ones((2, 2, 101)), table)
    assert values[1].sum() == 0 and values[0].sum() == pytest.approx(404)   # the town keeps its residents
    assert left_out == dict(cells=1, residents=pytest.approx(101))


def test_the_manifest_leaves_out_the_module_that_stores_the_acceptance():
    from cleancensus.estimation.greater_braunschweig.__main__ import code

    assert "bs2025.py" not in code() and {"ages.py", "greater_braunschweig/checks.py"} <= set(code())


@pytest.mark.skipif("BS2025_RUN" not in os.environ, reason="needs the finished run and its inputs: BS2025_RUN, BS2025_INPUTS")
@pytest.mark.parametrize("damage, complaint", [("ages", "fails its audit"), ("goal", "max_goal_error"), ("private", "More residents of an age"),
                                               ("square", "rows in cells_1km"), ("control", "rows in household_controls"), ("town", "rows in goals.csv")])
def test_the_audit_refuses_a_damaged_grid(tmp_path, damage, complaint):
    run, inputs = Path(os.environ["BS2025_RUN"]), Inputs(os.environ["BS2025_INPUTS"])
    shutil.copytree(run / "clean", tmp_path / "clean")
    for name in ("goals.csv", "district_weights.parquet", "decisions.csv"):
        shutil.copyfile(run / name, tmp_path / name)
    assert checks.audit(inputs, tmp_path)["controls_with_age_gap"] == 0
    path = tmp_path / "clean/cells_100m.parquet"
    cells = pd.read_parquet(path)
    if damage == "ages":                                                  # five men of 30 become 40 in the largest cell
        row = cells[h.POP].idxmax()
        cells.loc[row, "M_AGE_30"] -= 5
        cells.loc[row, "M_AGE_40"] += 5
    elif damage == "private":                                             # the sum of the cell still holds
        row = cells.private_estimate.idxmax()
        moved = cells.loc[row, "M_AGE_40"] - cells.loc[row, "private_M_AGE_40"] + 0.5
        cells.loc[row, "private_M_AGE_40"] += moved
        cells.loc[row, "private_M_AGE_41"] -= moved
    elif damage in ("square", "control"):                                 # the last row is lost
        path = tmp_path / "clean" / {"square": "cells_1km.parquet", "control": "household_controls.parquet"}[damage]
        cells = pd.read_parquet(path)[:-1]
    else:
        goals = pd.read_csv(tmp_path / "goals.csv", dtype={"ars": str})
        goals.loc[[0, 1], "target"] += [5, -5]
        if damage == "town":
            goals = goals[goals.ars.ne("031010000000")]
        goals.to_csv(tmp_path / "goals.csv", index=False)
    cells.to_parquet(path)
    manifest = json.loads((tmp_path / "clean/manifest.json").read_bytes())
    manifest["outputs_sha256"][path.name] = h.sha256(path)
    (tmp_path / "clean/manifest.json").write_text(json.dumps(manifest))
    with pytest.raises(ValueError, match=complaint):
        checks.audit(inputs, tmp_path)


def test_a_cell_with_more_households_than_adults_shows_in_the_gaps():
    sizes = pd.DataFrame([[3.0, 0, 0, 0, 0, 0]], columns=checks.SIZES)
    people = pd.DataFrame([[1.0, 0.0, 2.0]], columns=h.SENIOR)
    gap = lambda adults: checks._age_gaps(people, pd.Series([adults]), pd.Series([1.0]), sizes, pd.Series([3.0]))
    assert gap(3.0).to_numpy().sum() == 0 and gap(2.0).adults[0] == 1
