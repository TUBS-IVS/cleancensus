"""Tests for the census denoising module: field registry and noise table."""
from __future__ import annotations

import pytest

from cleancensus.denoise import (
    AVERAGE_FIELDS,
    COUNT_FIELDS,
    TARGETS,
    YARDSTICK_BASES,
    Noise,
    published_given_true,
)


def test_field_registry():
    assert len(COUNT_FIELDS) == 126 and len(TARGETS) == 21 and len(AVERAGE_FIELDS) == 6
    assert len({f.base for f in COUNT_FIELDS}) == 126
    assert set(TARGETS) <= set(COUNT_FIELDS)


def test_yardsticks_are_never_inputs():
    used = {f.base for f in COUNT_FIELDS} | set(AVERAGE_FIELDS)
    assert not used & set(YARDSTICK_BASES)
    assert not any(b.startswith(("AnteilUnter18", "AnteilUeber65")) for b in used)


def test_small_true_values_become_zero_or_three():
    t = published_given_true(Noise())
    assert t[0, 0] == 1.0
    assert t[[0, 3], 1] == pytest.approx([2 / 3, 1 / 3])
    assert t[[0, 3], 2] == pytest.approx([1 / 3, 2 / 3])
    assert t[1].sum() == 0 and t[2].sum() == 0
    assert t[3, 3] == pytest.approx(0.6410, abs=1e-4)
    assert t[8, 8] == pytest.approx(0.2819, abs=1e-4)


def test_noise_variance_is_two():
    assert Noise().variance == pytest.approx(2.0, abs=0.01)
