import pandas as pd
import pytest

from cleancensus.yardstick import (
    calibration_slope,
    household_size_error,
    mean_age_error,
    score,
)


def test_mean_age_error_ignores_a_constant_offset():
    assert mean_age_error([40, 50], [42, 52], [1, 3]) == pytest.approx(0.0)


def test_mean_age_error_is_weighted():
    assert mean_age_error([40, 50], [41, 49], [3, 1]) == pytest.approx(0.75)


def test_household_size_error_in_percent():
    assert household_size_error([30, 20], [15, 10], [2.2, 2.0], [15, 10]) == pytest.approx(5.6604, abs=1e-3)


def test_calibration_slope():
    assert calibration_slope([40, 50, 60], [38, 50, 62], [1, 1, 1]) == pytest.approx(1.2)


def test_population_scope_drops_cells_with_many_residents_outside_households():
    # second cell: 60 inhabitants, 10 households of 2.0 -> 40 residents outside
    cells = pd.DataFrame({"mean_age": [40.0, 80.0], "persons": [40, 60], "households": [20, 10],
        "census_age": [40.0, 30.0], "census_size": [2.0, 2.0],
        "census_persons": [40, 60], "census_households": [20, 10]})
    assert score(cells, scope="population").n_cells == 1
    assert score(cells, scope="targets").n_cells == 2
