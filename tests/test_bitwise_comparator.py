"""Negative and positive controls for the bitwise comparator used by equivalence tests.

If the comparator cannot see a difference, every equivalence test built on it would pass
falsely. Each case below is a difference that changes the bytes a parquet writer emits
(or an in-memory result) and therefore MUST be reported.
"""
from __future__ import annotations

import copy

import numpy as np
import pandas as pd
import pytest

from tests._bitwise import BitwiseMismatch, assert_bitwise_equal, float_bits, nan_with_payload


def _frame():
    return pd.DataFrame(
        {
            "id": ["a", "b", "c", None],
            "x": np.array([0.1, 1.0, np.nan, 3.5]),
            "k": np.array([1, 2, 3, 4], dtype=np.int64),
            "f32": np.array([0.5, 0.25, 0.125, 1.0], dtype=np.float32),
            "flag": np.array([True, False, True, False]),
        }
    )


# ---------------------------------------------------------------- positive controls

def test_identical_copies_pass():
    a = _frame()
    assert_bitwise_equal(a, a.copy(deep=True))
    assert_bitwise_equal(a, copy.deepcopy(a))


def test_same_nan_bits_pass():
    a = np.array([np.nan, 1.0])
    assert_bitwise_equal(a, a.copy())


def test_memory_layout_does_not_matter():
    a = np.arange(12, dtype=float).reshape(3, 4)
    assert_bitwise_equal(a, np.asfortranarray(a))


# ---------------------------------------------------------------- negative controls

def _mutated(mutator):
    a = _frame()
    b = a.copy(deep=True)
    b = mutator(b)
    return a, b


NEGATIVE_CASES = {
    "one_ulp_in_one_cell": lambda b: b.assign(
        x=b["x"].where(b.index != 0, np.nextafter(0.1, 1.0))
    ),
    "positive_vs_negative_zero": None,  # separate test (needs a zero to flip)
    "nan_vs_zero": lambda b: b.assign(x=b["x"].fillna(0.0)),
    "float32_roundtrip": lambda b: b.assign(x=b["x"].astype(np.float32).astype(np.float64)),
    "swapped_rows": lambda b: b.iloc[[1, 0, 2, 3]].set_axis(b.index),
    "swapped_columns": lambda b: b[["x", "id", "k", "f32", "flag"]],
    "extra_column": lambda b: b.assign(extra=1.0),
    "missing_column": lambda b: b.drop(columns=["flag"]),
    "int_to_float_dtype": lambda b: b.assign(k=b["k"].astype(np.float64)),
    "index_dtype_change": lambda b: b.set_axis(pd.Index([0, 1, 2, 3], dtype="int64")),
    "index_values_change": lambda b: b.set_axis(pd.RangeIndex(1, 5)),
    "none_vs_nan_in_object": lambda b: b.assign(id=["a", "b", "c", np.nan]),
    "none_vs_empty_string": lambda b: b.assign(id=["a", "b", "c", ""]),
    "str_vs_int_in_object": lambda b: b.assign(id=["a", "b", "c", 1]),
    "bool_flip": lambda b: b.assign(flag=~b["flag"]),
    "float32_ulp": lambda b: b.assign(
        f32=b["f32"].where(b.index != 2, np.nextafter(np.float32(0.125), np.float32(1)))
    ),
    "string_dtype_vs_object": lambda b: b.assign(id=b["id"].astype("string")),
    "column_label_type": lambda b: b.rename(columns={"k": np.str_("k")}),
}


@pytest.mark.parametrize("case", [k for k, v in NEGATIVE_CASES.items() if v is not None])
def test_negative_controls_are_detected(case):
    a, b = _mutated(NEGATIVE_CASES[case])
    with pytest.raises(BitwiseMismatch):
        assert_bitwise_equal(a, b)


def test_positive_vs_negative_zero_detected():
    a = np.array([0.0, 1.0])
    b = np.array([-0.0, 1.0])
    assert (a == b).all()  # value-equal ...
    with pytest.raises(BitwiseMismatch):  # ... but not byte-identical
        assert_bitwise_equal(a, b)


def test_nan_payload_detected():
    a = np.array([np.nan])
    b = np.array([nan_with_payload(1234)])
    assert np.isnan(b).all()
    assert float_bits(a[0]) != float_bits(b[0])
    with pytest.raises(BitwiseMismatch):
        assert_bitwise_equal(a, b)


def test_negative_nan_detected():
    a = np.array([np.nan])
    b = -a  # sign bit set, still NaN
    with pytest.raises(BitwiseMismatch):
        assert_bitwise_equal(a, b)


def test_mismatch_message_names_location():
    a = np.zeros((3, 4))
    b = a.copy()
    b[2, 1] = 5e-324  # smallest subnormal
    with pytest.raises(BitwiseMismatch, match=r"\(2, 1\)"):
        assert_bitwise_equal(a, b)


def test_shape_and_type_differences():
    with pytest.raises(BitwiseMismatch):
        assert_bitwise_equal(np.zeros(3), np.zeros(4))
    with pytest.raises(BitwiseMismatch):
        assert_bitwise_equal(np.zeros(3), pd.Series(np.zeros(3)))
    with pytest.raises(BitwiseMismatch):
        assert_bitwise_equal(pd.Series([1.0], name="a"), pd.Series([1.0], name="b"))


def test_nested_containers():
    assert_bitwise_equal({"a": np.ones(2), "b": [1, 2.0]}, {"a": np.ones(2), "b": [1, 2.0]})
    with pytest.raises(BitwiseMismatch):
        assert_bitwise_equal({"a": [1, 2.0]}, {"a": [1, 2]})  # 2.0 vs 2
    with pytest.raises(BitwiseMismatch):
        assert_bitwise_equal({"a": 1, "b": 2}, {"b": 2, "a": 1})  # key order
