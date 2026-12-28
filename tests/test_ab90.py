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
