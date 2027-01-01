import json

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


def test_the_comparison_takes_out_a_lasting_gap(tmp_path):
    cells, links = goal_cells()
    cells[h.POP] = [66.0, 44.0, 5.0, 5.0]
    (tmp_path / "clean").mkdir()
    cells.to_parquet(tmp_path / "clean/cells_100m.parquet")
    links.to_parquet(tmp_path / "district_weights.parquet")
    registers = pd.DataFrame({"ars": cells[h.ARS], "city": list("xxyy"), "district": list("abcd"), "p22": [70.0, 30.0, np.nan, np.nan], "p25": [70.0, 30.0, 6.0, 4.0]})
    scores = compare.compare(tmp_path, registers).set_index(["scope", "metric"])
    assert scores.mae["x", "change"] == pytest.approx(0) and scores.mae["x", "level"] == pytest.approx(11)
    assert scores.n["all", "change"] == 2 and scores.mae["y", "level"] == pytest.approx(1)
