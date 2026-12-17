"""Controls for tools/compare_golden.py: it must pass identical files, flag re-encoded
files at L1 while recognising identical data at L2, and fail value-level changes at L2."""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
from compare_golden import l2_compare, main as compare_main  # noqa: E402


def _df():
    rng = np.random.default_rng(0)
    return pd.DataFrame({
        "GITTER_ID": [f"id{i}" for i in range(500)],
        "v": rng.random(500),
        "n": np.arange(500, dtype=np.int64),
        "f32": rng.random(500).astype(np.float32),
        "ok": rng.random(500) > 0.5,
    })


def _write(df, path, **kw):
    pq.write_table(pa.Table.from_pandas(df), path, **kw)


@pytest.fixture
def roots(tmp_path):
    g, c = tmp_path / "g", tmp_path / "c"
    g.mkdir(), c.mkdir()
    _write(_df(), g / "a.parquet")
    return g, c


def test_identical_file_passes_l1(roots, capsys):
    g, c = roots
    _write(_df(), c / "a.parquet")
    assert compare_main(["--golden-root", str(g), "--candidate-root", str(c), "a.parquet"]) == 0
    assert "L1 PASS" in capsys.readouterr().out


def test_reencoded_identical_data_is_l1_fail_l2_pass(roots, capsys):
    g, c = roots
    _write(_df(), c / "a.parquet", compression="zstd", row_group_size=100)
    assert compare_main(["--golden-root", str(g), "--candidate-root", str(c), "a.parquet"]) == 1
    out = capsys.readouterr().out
    assert "L1 FAIL / L2 PASS" in out


@pytest.mark.parametrize("mut", ["ulp", "negzero", "nan", "f32", "int", "str", "bool", "colorder",
                                 "null"])
def test_value_changes_fail_l2(roots, mut):
    g, c = roots
    df = _df()
    if mut == "ulp":
        df.loc[123, "v"] = np.nextafter(df.loc[123, "v"], 2.0)
    elif mut == "negzero":
        df.loc[7, "v"] = 0.0
        _write(df, g / "a.parquet")
        df.loc[7, "v"] = -0.0
    elif mut == "nan":
        df.loc[5, "v"] = np.nan
    elif mut == "f32":
        df.loc[9, "f32"] = np.nextafter(df.loc[9, "f32"], np.float32(2))
    elif mut == "int":
        df.loc[499, "n"] = 0
    elif mut == "str":
        df.loc[42, "GITTER_ID"] = "id42 "
    elif mut == "bool":
        df.loc[0, "ok"] = not df.loc[0, "ok"]
    elif mut == "colorder":
        df = df[["v", "GITTER_ID", "n", "f32", "ok"]]
    elif mut == "null":
        df["GITTER_ID"] = df["GITTER_ID"].astype(object)
        df.loc[3, "GITTER_ID"] = None
    _write(df, c / "a.parquet")
    ok, why = l2_compare(g / "a.parquet", c / "a.parquet")
    assert not ok, why


def test_missing_candidate_fails(roots):
    g, c = roots
    assert compare_main(["--golden-root", str(g), "--candidate-root", str(c), "a.parquet"]) == 1
