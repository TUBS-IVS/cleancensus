"""Regression checks for the single-square AB90 household adjustment."""

import numpy as np
import pytest

from cleancensus import ab90
from cleancensus.ab90 import solve_square
from cleancensus.households import _CATEGORIES


def example(*population):
    """One under-65 household per cell, six people in the first and two elsewhere."""
    n = len(population)
    x = np.zeros((n, len(_CATEGORIES)))
    x[0, 5] = x[1:, 1] = 1.
    x[:, [7, 14, 20]] = 1.
    fixed = np.column_stack([population, np.ones(n), population, np.zeros(n)])
    return x, fixed, np.full((n, 6), np.nan)


def test_quota_uses_attainable_reduction_and_stops_before_fitting_the_anchor():
    x, fixed, targets = example(2, 4)
    targets[0, 5] = 0.
    # Only half the six-person household can move without overloading the second cell.
    expected = x.copy()
    expected[:, [1, 5]] = [[.45, .55], [.55, .45]]
    result = solve_square("quota", x, fixed, targets)
    assert result.dtype == np.float64
    np.testing.assert_allclose(result, expected, rtol=0, atol=1e-8)


def test_zero_anchor_is_protected_unless_the_quota_forces_a_loss():
    x, fixed, targets = example(2, 6, 6)
    targets[1, 5] = 0.
    result = solve_square("protected", x, fixed, targets)
    np.testing.assert_allclose(result[:, 5], [.1, 0., .9], atol=1e-8)
    targets[2, 5] = 0.
    result = solve_square("forced", x, fixed, targets)
    assert result[1:, 5].sum() == pytest.approx(.9, abs=1e-8)


@pytest.mark.parametrize("pure", [20, 18])
def test_rounding_cannot_hide_new_age_demand(pure):
    x, fixed, targets = example(3, 6)
    x[:, 20] = 0.
    x[0, 19] = 1.
    x[1, pure] = 1. + 1e-5
    fixed[:, 2:] = [[2., 1.], [2., 4.]] if pure == 20 else [[1., 2.], [4., 2.]]
    result = solve_square("rounded", x, fixed, targets)
    # Initially the second cell has only one size to assign despite the extra 1e-5.
    # After the move, all its pure households fit and their actual need must stay at two.
    _, two, _, _, _, six = result[1, :6]
    assert six == pytest.approx(.675)
    assert two < result[1, pure] < two + six
    need = result[1, 19] + 2 * two + 6 * (result[1, pure] - two)
    assert need == pytest.approx(2., abs=1e-8)


def test_no_excess_or_single_cell_keeps_v8_even_with_anchors():
    x, fixed, targets = example(6, 6)
    targets[0, 5] = 0.
    np.testing.assert_array_equal(solve_square("no excess", x, fixed, targets), x)
    fixed[0, [0, 2]] = 2.
    np.testing.assert_array_equal(solve_square("single", x[:1], fixed[:1], targets[:1]), x[:1])


@pytest.mark.parametrize("violated", ["B", "A"])
def test_final_counts_are_checked_independently_of_solver_slacks(monkeypatch, violated):
    x, fixed, targets = example(2, 6, 6)
    targets[1, 5] = 0.
    minimize = ab90._minimize

    def corrupt_counts(key, name, *args):
        sol = minimize(key, name, *args)
        if name == "L1":
            changes = sol.x[:x.size].reshape(x.shape)
            if violated == "B":
                changes[:] = 0.  # Undo the reduction.
            else:
                changes[[1, 2]] = changes[[2, 1]]  # Move into the protected cell.
        return sol

    monkeypatch.setattr(ab90, "_minimize", corrupt_counts)
    with pytest.raises(RuntimeError, match=f"square: AB90/{violated}"):
        solve_square("square", x, fixed, targets)


def test_floor_limits_the_move_and_the_quota_uses_what_stays_attainable():
    x, fixed, targets = example(2, 4)
    floors = np.zeros_like(x)
    floors[0, 5] = .7
    # Without a floor .5 can move and the quota takes .45. With .7 kept, .3 can move
    # and the quota takes .27.
    expected = x.copy()
    expected[:, [1, 5]] = [[.27, .73], [.73, .27]]
    result = solve_square("floor", x, fixed, targets, floors)
    np.testing.assert_allclose(result, expected, rtol=0, atol=1e-8)


def test_full_floor_and_cells_without_excess_stay_unchanged():
    x, fixed, targets = example(2, 4)
    result = solve_square("kept", x, fixed, targets, np.minimum(x, 1.))
    np.testing.assert_allclose(result, x, rtol=0, atol=1e-8)
    x, fixed, targets = example(6, 6)
    np.testing.assert_array_equal(solve_square("no excess", x, fixed, targets, np.minimum(x, 1.)), x)


@pytest.mark.parametrize("value", [1.5, -.1, np.nan])
def test_floor_outside_the_counts_is_rejected(value):
    x, fixed, targets = example(2, 4)
    floors = np.zeros_like(x)
    floors[0, 5] = value
    with pytest.raises(ValueError, match="floor"):
        solve_square("invalid", x, fixed, targets, floors)
    with pytest.raises(ValueError, match="floor"):
        solve_square("shape", x, fixed, targets, np.zeros((1, x.shape[1])))


def test_floor_above_the_count_by_rounding_keeps_the_count():
    # Taken literally, the floors of 100 cells would add households and leave no solution.
    x, fixed, targets = example(2, *[4] * 99)
    result = solve_square("rounded", x, fixed, targets, x + 9e-10)
    np.testing.assert_allclose(result, x, rtol=0, atol=1e-8)
    np.testing.assert_allclose(result.sum(axis=0), x.sum(axis=0), rtol=0, atol=1e-8)


def test_solver_tolerance_cannot_make_floors_infeasible():
    # Only rounding residuals can move here. The solver tolerance lets stage B gain a few 1e-9
    # that a later stage may not repeat. Without a reserve about one square in ten fails.
    rng = np.random.default_rng(1)
    shape = 10, len(_CATEGORIES)
    for square in range(50):
        x = rng.integers(0, 2, shape) * rng.normal(1, 1e-9, shape)
        fixed, targets = np.full((len(x), 4), 5.), np.round(x[:, :6])
        result = solve_square(f"residual {square}", x, fixed, targets, np.minimum(x, 1.))
        np.testing.assert_allclose(result, x, rtol=0, atol=1e-8)


def test_final_counts_are_checked_against_the_floors(monkeypatch):
    x, fixed, targets = example(2, 4)
    floors = np.zeros_like(x)
    floors[0, 5] = .7
    minimize = ab90._minimize

    def corrupt_counts(key, name, *args):
        sol = minimize(key, name, *args)
        if name == "L1":
            sol.x[5] = -.4  # Leaves .6 of the .7 households to keep.
        return sol

    monkeypatch.setattr(ab90, "_minimize", corrupt_counts)
    with pytest.raises(RuntimeError, match="square: AB90 invalid counts"):
        solve_square("square", x, fixed, targets, floors)
