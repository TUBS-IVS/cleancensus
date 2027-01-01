"""Residents per building: inputs by hand, the comparison of two maps and the official limits."""

import numpy as np
import pandas as pd
import pytest
import shapely as sh

from cleancensus.estimation import buildings as b


def houses(*rows):
    """One row per building: x, y, footprint, levels, use, addressed."""
    frame = pd.DataFrame(rows, columns=["x", "y", "footprint_m2", "levels", "use", "addressed"])
    return frame.assign(perimeter_m=4 * np.sqrt(frame.footprint_m2), height=np.nan, kind=0, flats=np.nan, poi=0)


def test_cells_are_described_by_their_homes_and_by_the_cells_around():
    frame = houses((50, 50, 100., 2., 1, True), (50, 50, 30., np.nan, -1, False), (150, 50, 400., 4., -1, True), (950, 50, 80., 1., 0, False))
    cells, at = np.unique(b.cell_key(frame.x, frame.y), return_inverse=True)
    sums = b.cell_sums(frame, at, len(cells))
    assert sums["objects"].tolist() == [2, 1, 1]
    assert sums["home_area"].tolist() == [100, 400, 0]  # the shed is too small, the office is no home
    assert sums["home_proxy"].tolist() == [200, 1600, 0] and sums["home_large"].tolist() == [0, 1, 0]
    assert b.around(cells, sums["home_area"], 1).tolist() == [500, 500, 0]
    assert b.around(cells, sums["area"], 9).tolist() == [610, 610, 610]
    table = b.cell_inputs(cells, sums, np.zeros((3, len(b.LAND_USE)), np.float32), [1, 0, 0], np.zeros(3))
    assert table.shape == (3, 31) and np.isfinite(table).all()


def maps(old, new, use=1, before=None):
    """Each building is a rectangle (x0, y0, x1, y1) with residents. Its cell follows from the middle, as on the map."""
    def frame(rows, use):
        geom = sh.box(*np.array([r[:4] for r in rows], dtype=float).T)
        middle = sh.centroid(geom)
        cell = lambda v: (v // 100 * 100 + 50).astype(int)
        return pd.DataFrame(dict(geom=geom, use=use, residents=[r[4] for r in rows], x=cell(sh.get_x(middle)), y=cell(sh.get_y(middle))))
    booked = b.compare_maps(frame(old, use if before is None else before), frame(new, use))
    return booked[booked.residents > 0].groupby(["x", "new"]).residents.sum().to_dict()


def test_a_redrawn_building_keeps_its_residents_in_its_old_cell():
    # The outline moves by 4 m and its middle slips into the next cell. The study moved the residents next door.
    assert maps([(88, 0, 108, 10, 3.)], [(92, 0, 112, 10, 5.)]) == {(50, False): 3.}


def test_one_outline_split_into_a_row_of_houses_is_not_new_housing():
    assert maps([(0, 0, 30, 10, 9.)], [(0, 0, 10, 10, 4.), (10, 0, 20, 10, 4.), (20, 0, 30, 10, 4.)]) == {(50, False): 9.}


def test_homes_on_the_ground_of_a_hall_are_new_housing():
    """Blocks of flats in Wolfsburg stood on the outline of an older hall and were taken for it."""
    hall, flats = [(0, 0, 60, 40, .2)], [(0, 0, 60, 18, 40.), (0, 22, 60, 40, 30.)]
    assert maps(hall, flats, before=0) == {(50, False): .2, (50, True): 70.}
    # Without a known use the later outline may be the hall itself, drawn more exactly.
    assert maps(hall, flats, use=-1) == {(50, False): .2}


def test_a_small_home_on_both_maps_is_not_new_housing():
    """The nets expect less than half a resident in hundreds of small homes. Each stands on both maps and must count once."""
    small = [(0, 0, 10, 8, .4)]
    assert maps(small, small) == {(50, False): .4}
    assert maps(small, [(0, 0, 11, 8, .45)]) == {(50, False): .4}  # drawn a little larger
    assert maps(small, small, before=-1) == {(50, False): .4}  # only its use became known


def test_new_lost_and_replaced_buildings():
    old = [(0, 0, 10, 10, 2.), (200, 0, 210, 10, 4.), (400, 0, 410, 10, 1.)]
    new = [(0, 0, 10, 10, 9.), (40, 0, 50, 10, 5.), (404, 0, 444, 10, 20.)]
    # Unchanged, next to it a new one. The second is gone. The third still stands by 60 percent, and the block over it is new by 85 percent.
    assert maps(old, new) == {(50, False): 2., (50, True): 5., (450, False): 1., (450, True): 17.}


def test_only_late_buildings_in_empty_cells_count_as_built_after_the_census():
    frame = pd.DataFrame(dict(oid=[b.CENSUS_DAY - 1, b.CENSUS_DAY + 1, b.CENSUS_DAY + 1, -7], x=[50, 50, 150, 50], y=50))
    assert b.built_after_census(frame, b.cell_key([50], [50])).tolist() == [False, True, False, False]


def test_housing_follows_the_official_dwellings():
    cells = pd.DataFrame(dict(ars="a", counted=[100., 50., 0., 0., 20.], before=[100., 50., 0., 3., 20.], after=[110., 50., 10., 3.2, 0.]))
    official = pd.DataFrame(dict(residents=[200.], built=[5.], lost=[2.], per_dwelling=[2.]), index=["a"])
    result = b.housing_change(cells, official)
    change = result.after - result.before
    scale = 200 / result.after.sum()
    assert change[change > 0].sum() * scale == pytest.approx(5 * 2.12, abs=1e-3)  # five dwellings, shared as the map shows them
    assert change[0] == pytest.approx(change[2])
    assert -change[4] * scale == pytest.approx(4., abs=1e-2)  # two lost dwellings, not the whole cell
    assert result.loc[3].tolist() == [0., 0.]  # the census found nobody here and nothing was built


def test_few_completions_fill_some_cells_instead_of_none():
    """Ten houses in ten empty cells, but two completed dwellings. Shared by all, every cell would fall below the least size."""
    cells = pd.DataFrame(dict(ars="a", counted=[100.] + [0.] * 10, before=[100.] + [0.] * 10, after=[100.] + [2.5] * 9 + [3.]))
    official = pd.DataFrame(dict(residents=[104.24], built=[2.], lost=[0.], per_dwelling=[2.]), index=["a"])
    change = b.housing_change(cells, official).eval("after - before")
    assert change.sum() == pytest.approx(2 * 2.12, abs=1e-6)
    filled = change[change > 0]
    assert len(filled) == 8 and filled.min() >= .5 and change.iloc[10] == filled.max()  # the largest stays


def test_unknown_official_numbers_are_refused():
    cells = pd.DataFrame(dict(ars="a", counted=[100.], before=[100.], after=[110.]))
    for column in ("residents", "built", "lost", "per_dwelling"):
        official = pd.DataFrame(dict(residents=[100.], built=[1.], lost=[0.], per_dwelling=[2.]), index=["a"]).assign(**{column: np.nan})
        with pytest.raises(ValueError, match="No official dwellings"):
            b.housing_change(cells, official)


def test_residents_counted_by_the_census_are_not_counted_again_as_new_housing():
    """A cell of Fallersleben had 85 residents in 2022 and one house on the map of 2023. The others were only drawn later."""
    cells = pd.DataFrame(dict(ars="a", counted=[85., 0., 100.], before=[11., 0., 100.], after=[93., 82., 100.]))
    official = pd.DataFrame(dict(residents=[275.], built=[1000.], lost=[0.], per_dwelling=[2.]), index=["a"])
    change = b.housing_change(cells, official).eval("after - before")
    town = (85 + 100) / 111  # the census against all houses of the first map
    assert change[0] == pytest.approx(1.5 * (93 - b.DOUBT * 85 / town), rel=1e-6) and change[1] == pytest.approx(1.5 * 82)
    # A difference within the usual error of the net is no evidence of houses drawn late.
    usual = cells.assign(counted=[14., 0., 100.])
    assert b.housing_change(usual, official).eval("after - before")[0] == pytest.approx(1.5 * 82)


def test_a_municipality_without_completions_gets_no_new_housing_and_the_map_bounds_the_rest():
    cells = pd.DataFrame(dict(ars=["a", "a", "b", "b"], counted=10., before=10., after=[30., 10., 11., 10.]))
    official = pd.DataFrame(dict(residents=20., built=[0., 50.], lost=0., per_dwelling=2.), index=["a", "b"])
    result = b.housing_change(cells, official)
    assert result.after[:2].tolist() == [10., 10.]
    assert result.after[2] == pytest.approx(11.5)  # 1.5 times what the map shows, however many dwellings the statistics report
    with pytest.raises(ValueError, match="No official dwellings"):
        b.housing_change(cells.assign(ars="c"), official)


def test_the_trained_nets_give_the_residents_of_the_training_code():
    """Invented buildings near Braunschweig. The expected values come from the compiled code that trained the nets."""
    rows = [(4356550, 3238250, 110., 45., 2., np.nan, 1, True, 1, np.nan, 0),  # a house
            (4356550, 3238250, 420., 88., 4., np.nan, 1, True, 3, 12., 0),  # a block of twelve flats
            (4356550, 3238250, 90., 40., np.nan, np.nan, 0, False, 4, np.nan, 0),  # garages
            (4356650, 3238250, 150., 52., np.nan, 7.5, -1, True, 0, np.nan, 0),
            (4356650, 3238250, 60., 32., np.nan, np.nan, -1, False, 0, np.nan, 0),
            (4356750, 3238350, 900., 130., np.nan, np.nan, 0, True, 7, np.nan, 1)]  # a shop
    houses = pd.DataFrame(rows, columns=b.COLUMNS)
    cells = np.unique(b.cell_key(houses.x, houses.y))
    land = pd.DataFrame(0., index=cells, columns=b.LAND_USE)
    land["residential"] = [1, .8, .4]
    residents = b.Model().residents(houses, land, pd.Series([2., 1., 0.], index=cells))
    np.testing.assert_allclose(residents, [2.4732, 8.3304, 0., 2.4932, 1.0080, 1.9660], atol=2e-3)


def test_a_place_without_a_census_density_is_refused():
    with pytest.raises(ValueError, match="No census density"):
        b.Model().place(b.cell_key([1_000_050], [1_000_050]))
