"""Strict bitwise equality for equivalence tests.

``assert_bitwise_equal(a, b)`` passes only if ``a`` and ``b`` would serialize to the same
bytes. It is deliberately stricter than ``pandas.testing.assert_frame_equal`` (even with
``check_exact=True``):

* floats are compared as raw bit patterns, so ``0.0`` vs ``-0.0`` and NaNs with different
  payloads are differences, and a 1-ulp change is caught;
* dtypes, column order, column-label types, index type/dtype/values/names must match;
* object columns are compared element by element *including the Python type*, so
  ``None`` vs ``NaN`` vs ``""`` and ``1`` vs ``1.0`` vs ``"1"`` are differences.

On mismatch an ``AssertionError`` names the first differing location and both values.
"""
from __future__ import annotations

import math
import struct
from typing import Any

import numpy as np
import pandas as pd

__all__ = ["assert_bitwise_equal", "BitwiseMismatch"]


class BitwiseMismatch(AssertionError):
    """Raised when two values are not bitwise identical."""


def _fmt(v: Any) -> str:
    if isinstance(v, (float, np.floating)):
        f = float(v)
        bits = struct.unpack("<Q", struct.pack("<d", f))[0]
        return f"{f!r} (bits=0x{bits:016x}, type={type(v).__name__})"
    return f"{v!r} (type={type(v).__name__})"


def _fail(label: str, msg: str) -> None:
    raise BitwiseMismatch(f"[{label}] {msg}")


def _scalar_equal(x: Any, y: Any) -> bool:
    if type(x) is not type(y):
        return False
    if isinstance(x, (float, np.floating)):
        return struct.pack("<d", float(x)) == struct.pack("<d", float(y))
    if x is y:
        return True
    try:
        eq = x == y
    except Exception:  # noqa: BLE001 - exotic objects: fall back to identity
        return False
    if isinstance(eq, (bool, np.bool_)):
        return bool(eq)
    return False


def _assert_object_arrays(x: np.ndarray, y: np.ndarray, label: str) -> None:
    for i, (u, v) in enumerate(zip(x.ravel(), y.ravel())):
        if not _scalar_equal(u, v):
            _fail(label, f"first difference at flat position {i}: {_fmt(u)} != {_fmt(v)}")


def _assert_arrays(x: np.ndarray, y: np.ndarray, label: str) -> None:
    if not isinstance(x, np.ndarray) or not isinstance(y, np.ndarray):
        _fail(label, f"expected ndarrays, got {type(x).__name__} / {type(y).__name__}")
    if x.dtype != y.dtype:
        _fail(label, f"dtype {x.dtype} != {y.dtype}")
    if x.shape != y.shape:
        _fail(label, f"shape {x.shape} != {y.shape}")
    if x.dtype.kind == "O":
        _assert_object_arrays(x, y, label)
        return
    xb = np.ascontiguousarray(x)
    yb = np.ascontiguousarray(y)
    if xb.dtype.itemsize == 0:
        return
    # compare raw bytes, element-wise (so the message can name the element)
    xv = xb.reshape(-1).view(np.uint8).reshape(-1, xb.dtype.itemsize)
    yv = yb.reshape(-1).view(np.uint8).reshape(-1, yb.dtype.itemsize)
    neq = np.any(xv != yv, axis=1)
    if neq.any():
        i = int(np.flatnonzero(neq)[0])
        pos = tuple(int(p) for p in np.unravel_index(i, x.shape)) if x.ndim > 1 else i
        _fail(
            label,
            f"{int(neq.sum())} element(s) differ; first at {pos}: "
            f"{_fmt(x.reshape(-1)[i])} != {_fmt(y.reshape(-1)[i])}",
        )


def _assert_index(a: pd.Index, b: pd.Index, label: str) -> None:
    if type(a) is not type(b):
        _fail(label, f"index type {type(a).__name__} != {type(b).__name__}")
    if a.dtype != b.dtype:
        _fail(label, f"index dtype {a.dtype} != {b.dtype}")
    if list(a.names) != list(b.names):
        _fail(label, f"index names {list(a.names)} != {list(b.names)}")
    if isinstance(a, pd.RangeIndex):
        if (a.start, a.stop, a.step) != (b.start, b.stop, b.step):
            _fail(label, f"RangeIndex {a!r} != {b!r}")
        return
    if isinstance(a, pd.MultiIndex):
        for lvl in range(a.nlevels):
            _assert_index(a.get_level_values(lvl), b.get_level_values(lvl), f"{label}.level{lvl}")
        return
    _assert_column_values(a.array, b.array, label)


def _assert_column_values(x: Any, y: Any, label: str) -> None:
    """Compare the values of one column / index (numpy or extension array)."""
    if isinstance(x, pd.Categorical) or isinstance(y, pd.Categorical):
        if not (isinstance(x, pd.Categorical) and isinstance(y, pd.Categorical)):
            _fail(label, "categorical vs non-categorical")
        if x.ordered != y.ordered:
            _fail(label, "categorical 'ordered' differs")
        _assert_index(x.categories, y.categories, f"{label}.categories")
        _assert_arrays(np.asarray(x.codes), np.asarray(y.codes), f"{label}.codes")
        return
    if isinstance(x, pd.api.extensions.ExtensionArray) and not isinstance(x, pd.arrays.NumpyExtensionArray):
        if type(x) is not type(y):
            _fail(label, f"array type {type(x).__name__} != {type(y).__name__}")
        _assert_object_arrays(
            np.asarray(x.to_numpy(dtype=object)), np.asarray(y.to_numpy(dtype=object)), label
        )
        return
    _assert_arrays(np.asarray(x), np.asarray(y), label)


def _assert_frames(a: pd.DataFrame, b: pd.DataFrame, label: str) -> None:
    if a.shape != b.shape:
        _fail(label, f"shape {a.shape} != {b.shape}")
    ca, cb = list(a.columns), list(b.columns)
    if ca != cb or [type(c) for c in ca] != [type(c) for c in cb]:
        diff = [(i, u, v) for i, (u, v) in enumerate(zip(ca, cb)) if u != v or type(u) is not type(v)]
        _fail(label, f"columns differ (first: {diff[:3]}; lens {len(ca)} vs {len(cb)})")
    _assert_index(a.columns, b.columns, f"{label}.columns")
    _assert_index(a.index, b.index, f"{label}.index")
    for j, col in enumerate(ca):
        da, db = a.dtypes.iloc[j], b.dtypes.iloc[j]
        if da != db:
            _fail(label, f"column {col!r}: dtype {da} != {db}")
        _assert_column_values(a.iloc[:, j].array, b.iloc[:, j].array, f"{label}[{col!r}]")


def assert_bitwise_equal(a: Any, b: Any, label: str = "value") -> None:
    """Raise :class:`BitwiseMismatch` unless ``a`` and ``b`` are bitwise identical."""
    if type(a) is not type(b):
        _fail(label, f"type {type(a).__name__} != {type(b).__name__}")
    if isinstance(a, pd.DataFrame):
        _assert_frames(a, b, label)
    elif isinstance(a, pd.Series):
        if a.name != b.name or type(a.name) is not type(b.name):
            _fail(label, f"series name {a.name!r} != {b.name!r}")
        if a.dtype != b.dtype:
            _fail(label, f"series dtype {a.dtype} != {b.dtype}")
        _assert_index(a.index, b.index, f"{label}.index")
        _assert_column_values(a.array, b.array, label)
    elif isinstance(a, pd.Index):
        _assert_index(a, b, label)
    elif isinstance(a, np.ndarray):
        _assert_arrays(a, b, label)
    elif isinstance(a, dict):
        if list(a.keys()) != list(b.keys()):
            _fail(label, f"dict keys {list(a)} != {list(b)}")
        for k in a:
            assert_bitwise_equal(a[k], b[k], f"{label}[{k!r}]")
    elif isinstance(a, (list, tuple)):
        if len(a) != len(b):
            _fail(label, f"length {len(a)} != {len(b)}")
        for i, (u, v) in enumerate(zip(a, b)):
            assert_bitwise_equal(u, v, f"{label}[{i}]")
    else:
        if not _scalar_equal(a, b):
            _fail(label, f"{_fmt(a)} != {_fmt(b)}")


def float_bits(x: float) -> int:
    """Raw IEEE-754 bits of a float (helper for tests)."""
    return struct.unpack("<Q", struct.pack("<d", float(x)))[0]


def nan_with_payload(payload: int) -> float:
    """A quiet NaN with a custom payload (helper for negative controls)."""
    bits = 0x7FF8000000000000 | (payload & 0x0007FFFFFFFFFFFF)
    v = struct.unpack("<d", struct.pack("<Q", bits))[0]
    assert math.isnan(v)
    return v
