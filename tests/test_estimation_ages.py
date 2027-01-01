import numpy as np
import pandas as pd
import pytest

from cleancensus.estimation import ages


def town(cells):
    """cells: one list of (first age, last age, residents per single age and sex) per cell"""
    x = np.zeros((len(cells), 2, 101))
    for i, bands in enumerate(cells):
        for first, last, count in bands:
            x[i, :, first:last + 1] += count
    return x


def test_people_grow_older_and_children_are_born_where_small_children_live():
    x = town([[(0, 2, 10.0)], [(40, 49, 5.0)]])
    later = ages.grown(x, 3)
    np.testing.assert_allclose(later.sum(0)[:, 20:].sum(), x.sum(0)[:, 20:].sum())
    assert later[0, :, :3].sum() > 0 and later[1, :, :3].sum() == 0      # the births
    assert later[0].sum() == pytest.approx(x[0].sum() + 20 * (3 + ages.FRACTION))
    assert later[1, :, 40:43].sum() == 0


def test_children_stay_with_their_parents_and_young_adults_take_each_others_rooms():
    stay = ages.staying(3)
    assert stay.shape == (101,) and (stay >= 0).all() and (stay <= 1).all()
    assert (stay[20:28] == 0).all()
    np.testing.assert_allclose(stay[[10, 16, 40, 80]], np.exp(-ages.MOVES["rate"] * (3 + ages.FRACTION)))
    assert ages.staying(0)[40] > ages.staying(3)[40] > 0.7


def test_an_age_limit_within_a_year_counts_in_part():
    stay = ages.staying(3, rate=0.0, leave=18.25, settle=27.5)
    np.testing.assert_allclose(stay[[17, 18, 19, 26, 27, 28]], [1, 0.25, 0, 0, 0.5, 1])


def test_students_are_replaced_by_students():
    students, suburb = [(20, 24, 50.0)], [(14, 18, 20.0), (45, 50, 20.0), (20, 24, 2.0)]
    x = town([students, suburb])
    groups = np.zeros(2, int)
    aged = ages.grown(x, 3)
    aged *= np.divide(x.sum(0) + 1, aged.sum(0), out=np.zeros((2, 101)), where=aged.sum(0) > 0)
    new = ages.renewed(x, aged, groups, years=3)
    share = lambda v: v[0, :, 20:22].sum() / v[:, :, 20:22].sum()
    assert share(aged) < 0.05 and share(new) > 0.9
    np.testing.assert_allclose(new.sum(0), aged.sum(0))


def test_an_age_nobody_had_in_the_census_follows_the_grown_up_residents():
    x = town([[(30, 30, 4.0)], [(50, 50, 4.0)]])
    aged = ages.grown(x, 3)
    new = ages.renewed(x, aged, np.zeros(2, int), years=3)
    np.testing.assert_allclose(new, aged)


def test_the_share_that_stays_counts_from_census_day():
    """Two equal cells, one with people who are 60 in the census and one with people who will be 60 at the end of 2025."""
    x = town([[(60, 60, 100.0)], [(56, 57, 100.0)]])
    aged = ages.grown(x, 3)
    new = ages.renewed(x, aged, np.zeros(2, int), years=3)
    stays = np.exp(-ages.MOVES["rate"] * 3.63)
    assert aged[0, 0, 60] == 0 and new[1, 0, 60] / new[:, 0, 60].sum() == pytest.approx(stays, abs=1e-4)


def test_cells_that_cannot_hold_their_residents_are_refused():
    x = town([[(10, 10, 5.0)], [(40, 40, 3.0)]])
    values = town([[(10, 10, 3.0)], [(40, 40, 5.0)]])
    values[0, :, 10], values[1, :, 10], values[1, :, 40] = 4.0, 4.0, 0.0
    with pytest.raises(ValueError, match="do not fit the residents of every cell"):
        ages._balance(x.reshape(2, -1), np.array([10.0, 6.0]), values.sum(0).ravel())


def test_municipalities_do_not_mix():
    x = town([[(20, 24, 50.0)], [(60, 64, 50.0)], [(20, 24, 10.0)], [(60, 64, 10.0)]])
    aged = ages.grown(x, 2)
    groups = np.array([0, 0, 1, 1])
    new = ages.renewed(x, aged, groups, years=2)
    for g in (0, 1):
        np.testing.assert_allclose(new[groups == g].sum(0), aged[groups == g].sum(0))


def rearranged(seed=3, cells=40):
    rng = np.random.default_rng(seed)
    x = rng.gamma(0.5, 4.0, (cells, 2, 101)) * (rng.random((cells, 2, 101)) < 0.5)
    x[5] = 0                                                              # a cell the census counted as empty
    groups = np.r_[np.zeros(cells // 2, int), np.ones(cells - cells // 2, int)]
    aged = ages.grown(x, 3)
    values = aged * rng.uniform(0.7, 1.3, cells)[:, None, None]
    values[5] = aged[0] * 0.2                                             # new housing
    return x, aged, values, groups


def test_rearranging_keeps_the_residents_of_every_cell_and_all_ages():
    x, aged, values, groups = rearranged()
    new = ages.rearrange(x, aged, values, groups, years=3)
    assert (new >= 0).all() and np.abs(new - values).sum() > 1
    np.testing.assert_allclose(new.sum((1, 2)), values.sum((1, 2)), atol=1e-6)
    for g in (0, 1):
        np.testing.assert_allclose(new[groups == g].sum(0), values[groups == g].sum(0), atol=1e-6)


def test_an_age_only_the_estimate_has_is_not_lost():
    x, aged, values, groups = rearranged()
    x[groups == 0, :, 33] = aged[groups == 0, :, 33] = values[groups == 0, :, 33] = 0
    values[1, :, 33] = 3.0
    new = ages.rearrange(x, aged, values, groups, years=3)
    np.testing.assert_allclose(new[groups == 0].sum(0), values[groups == 0].sum(0), atol=1e-6)
    assert new[1, 0, 33] == pytest.approx(3.0, abs=1e-6)


def test_cells_whose_census_ages_are_no_guide_only_grow_older():
    x, aged, values, groups = rearranged()
    unclear = np.zeros(len(x), bool)
    unclear[[3, 30]] = True
    new = ages.renewed(x, aged, groups, years=3, unclear=unclear)
    np.testing.assert_array_equal(new[unclear], aged[unclear])
    np.testing.assert_allclose(new[groups == 0].sum(0), aged[groups == 0].sum(0))
    share = lambda v: v[unclear] / v[unclear].sum((1, 2), keepdims=True)
    free = ages.rearrange(x, aged, values, groups, years=3)
    kept = ages.rearrange(x, aged, values, groups, years=3, unclear=unclear)
    assert np.abs(share(kept) - share(values)).sum() < np.abs(share(free) - share(values)).sum() / 5
    np.testing.assert_allclose(kept.sum((1, 2)), values.sum((1, 2)), atol=1e-6)
    np.testing.assert_allclose(kept[groups == 1].sum(0), values[groups == 1].sum(0), atol=1e-6)


def test_only_children_without_enough_adults_are_no_guide():
    """A hall of residence has as many adults as households, give or take the noise of the census, and has to keep its students."""
    hall, noise, family = [(20, 24, 40.0)], [(6, 12, 0.5), (40, 40, 0.3)], [(5, 9, 1.0), (35, 39, 1.0)]
    households = np.array([404.0, 1.8, 6.0])
    np.testing.assert_array_equal(ages.no_guide(town([hall, noise, family]), households), [False, True, False])


STARTS = [0, 18, 65]


def districts(x, links):
    return np.add.reduceat((links.T @ x.reshape(len(x), -1)).reshape(-1, 2, 101).sum(1), STARTS, axis=1)


def register(table):
    return pd.DataFrame(table, index=["a", "b", "c"], columns=STARTS)


def setting():
    x, aged, values, groups = rearranged(7, 60)
    values, x = values[groups == 0], x[groups == 0]
    links = np.zeros((len(x), 3))
    links[np.arange(len(x)), np.arange(len(x)) % 3] = 1.0
    links[0] = [0.5, 0.5, 0.0]                                            # a cell on a border
    return x, values, links


def test_a_register_that_agrees_with_the_model_changes_nothing():
    x, values, links = setting()
    model = ages.renewed(x, ages.grown(x, 2), np.zeros(len(x), int), years=2)
    goal = ages.register_goal(x, values, links, ["a", "b", "c"], register(districts(model, links)), years=2)
    np.testing.assert_allclose(goal, districts(values, links), rtol=1e-6)


def test_the_register_is_held_against_the_same_model_as_the_cells():
    x, values, links = setting()
    unclear = np.arange(len(x)) % 7 == 0
    model = ages.renewed(x, ages.grown(x, 2), np.zeros(len(x), int), years=2, unclear=unclear)
    goal = ages.register_goal(x, values, links, ["a", "b", "c"], register(districts(model, links)), years=2, unclear=unclear)
    np.testing.assert_allclose(goal, districts(values, links), rtol=1e-6)


def test_the_goal_follows_what_the_register_showed_and_keeps_the_margins():
    x, values, links = setting()
    model = districts(ages.renewed(x, ages.grown(x, 2), np.zeros(len(x), int), years=2), links)
    seen = model + np.array([[20.0, -20.0, 0], [-20.0, 20.0, 0], [0, 0, 0]])
    now = districts(values, links)
    goal = ages.register_goal(x, values, links, ["a", "b", "c"], register(seen), years=2)
    np.testing.assert_allclose(goal.sum(0), now.sum(0))
    np.testing.assert_allclose(goal.sum(1), now.sum(1), rtol=1e-6)
    assert goal[0, 0] - now[0, 0] > 10 and goal[1, 0] - now[1, 0] < -10
    # The same gap at the end of 2022 is a difference between census and register, not a change.
    start = districts(ages.renewed(x, ages.grown(x, 0), np.zeros(len(x), int), years=0), links) + np.array([[20.0, -20.0, 0], [-20.0, 20.0, 0], [0, 0, 0]])
    same = ages.register_goal(x, values, links, ["a", "b", "c"], register(seen), years=2, before=register(start))
    assert np.abs(same - now).max() < np.abs(goal - now).max() / 2


def test_cells_reach_the_goal_of_their_districts():
    x, values, links = setting()
    now = districts(values, links)
    goal = now.copy()
    goal[0, 0] += 15; goal[0, 1] -= 15; goal[1, 0] -= 15; goal[1, 1] += 15
    new = ages.to_districts(values, links, goal, STARTS)
    np.testing.assert_allclose(districts(new, links), goal, atol=0.05)
    np.testing.assert_allclose(new.sum((1, 2)), values.sum((1, 2)), atol=1e-6)
    np.testing.assert_allclose(new.sum(0), values.sum(0), atol=1e-6)


def test_cells_outside_the_known_districts_keep_their_residents():
    x, values, links = setting()
    links[links[:, 2] == 1] = 0                                           # district c is not published
    part = links[:, :2]
    goal = districts(values, part)
    goal[0, 0] += 5; goal[0, 1] -= 5; goal[1, 0] -= 5; goal[1, 1] += 5
    new = ages.to_districts(values, part, goal, STARTS)
    np.testing.assert_allclose(districts(new, part), goal, atol=0.05)
    np.testing.assert_allclose(new.sum((1, 2)), values.sum((1, 2)), atol=1e-6)


@pytest.mark.parametrize("bad", [np.nan, -1.0])
def test_invalid_register_values_are_refused(bad):
    x, values, links = setting()
    table = districts(values, links)
    table[1, 1] = bad
    with pytest.raises(ValueError, match="register"):
        ages.register_goal(x, values, links, ["a", "b", "c"], register(table), years=2)


@pytest.mark.parametrize("date", ["2025-12-31", "2024-06-30"])
def test_the_moves_are_not_learned_from_the_estimated_year_or_the_middle_of_a_year(date):
    from tools import learn_moves

    registers = pd.DataFrame({"city": "x", "district": ["a", "b"], "date": ["2023-12-31", date], "age": 0, "residents": 10})
    census = pd.DataFrame({"city": "x", "district": ["a", "b"], "sex": 0, "age": 30, "residents": 10.0})
    with pytest.raises(ValueError, match="end of a year before 2025"):
        learn_moves.cases(registers, census)


def test_the_tool_finds_the_numbers_behind_a_register():
    """Registers made with known numbers. Ten districts with their own mixture of ages give them back."""
    from tools import learn_moves

    rng = np.random.default_rng(2)
    census = rng.gamma(0.4, 30.0, (10, 2, 101))
    truth, starts = dict(rate=0.08, leave=19.0, settle=27.0), [0, 10, 18, 25, 35, 50, 65]
    table = lambda years: np.add.reduceat(ages.renewed(census, ages.grown(census, years), np.zeros(10, int), years=years, moves=truth).sum(1), starts, axis=1)
    found = learn_moves.learn([(census, 2, starts, table(2), table(0)), (census, 1, starts, table(1), table(0))])
    assert found["rate"] == pytest.approx(0.08, abs=0.02)
    assert found["leave"] == pytest.approx(19.0, abs=0.6) and found["settle"] == pytest.approx(27.0, abs=0.6)
