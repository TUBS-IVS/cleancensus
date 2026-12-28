"""Exercise municipal boundaries, file output, and the v8.1 release conditions."""
from dataclasses import replace
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow.parquet as pq
import pytest

from cleancensus import ab90_release as release, households as h, names
from cleancensus.ab90_grid import ARS, reconcile
from cleancensus.config import load_config
from cleancensus.pipeline import plan
from cleancensus.stages import read_fit

ROOT = Path(__file__).resolve().parents[1]


def candidate():
    return load_config(ROOT / "config_denoise.toml")


def test_reference_and_limits(tmp_path):
    cfg = candidate()
    original = load_config(ROOT / "config_v8.toml")
    assert cfg.ab90_reference == original.version_tag == "v8_midctrl_dn"
    assert cfg.version_tag == "v8.1_midctrl_dn"
    assert replace(cfg, version_tag=original.version_tag, ab90_reference=None) == original
    assert [s["name"] for s in plan(cfg)] == ["ab90", "sanity"]
    with pytest.raises(ValueError, match="ab90"):
        plan(cfg, from_stage="tenure")
    with pytest.raises(FileNotFoundError, match="reference"):
        release.build(replace(cfg, outputs_dir=tmp_path))
    with pytest.raises(ValueError, match="distinct"):
        release.build(replace(cfg, version_tag=cfg.ab90_reference))
    with pytest.raises(ValueError, match="v8_midctrl"):
        path = tmp_path / "unsafe.toml"
        path.write_text(cfg.config_path.read_text(encoding="utf-8").replace("v8.1_", "v8_"), encoding="utf-8")
        load_config(path)
    assert not list(tmp_path.glob("*.parquet"))


def test_archived_v8_uses_the_original_national_controls(tmp_path, monkeypatch):
    from cleancensus import destatis_csv
    from cleancensus.topics import build_new_topic_specs

    cfg = replace(candidate(), inputs_dir=tmp_path / "inputs")
    columns = [s.child_row_total_col.replace("_1km-", "_10km-")
               for s in build_new_topic_specs("1km", names=cfg.topics)]
    raw = pd.DataFrame([[2, 4, 3, 3]], columns=columns)
    monkeypatch.setattr(destatis_csv, "merge_destatis_tables", lambda *args, **kwargs: raw)
    pd.testing.assert_frame_equal(release._national_controls(cfg), raw)
    raw.pop(columns[-1])
    with pytest.raises(ValueError, match="10 km control"):
        release._national_controls(cfg)


def test_reconcile_preserves_cells_with_no_ars_and_both_sides_of_border(tmp_path):
    # A and B have room to exchange, C is in the next municipality.
    # D and E must not exchange values even though both lack an ARS.
    x = np.zeros((5, 21))
    x[[0, 3], 5] = x[[1, 2, 4], 1] = 1.
    x[:, [7, 14, 20]] = 1.
    pop = np.array([2., 4., 7., 2., 7.])
    fixed = np.column_stack([pop, np.ones(5), pop, np.zeros(5)])
    frame = pd.DataFrame(x, columns=h._CATEGORIES)
    frame[h._CELL] = ["B", "A", "C", "D", "E"]
    frame[h._GROUP] = "square"
    frame[h._POP] = pop
    frame[ARS] = ["031010000000", "031010000000", "031030000000", None, None]
    frame["other"] = [5., np.nan, 0., 2., 1.]
    y = reconcile(frame, fixed, np.full((5, 6), np.nan), workers=1, cache=tmp_path)
    np.testing.assert_array_equal(y[2:], x[2:])
    np.testing.assert_allclose(y[:2, 5], [.55, .45], atol=1e-8, rtol=0)
    src, dst = tmp_path / "v8.parquet", tmp_path / "v81.parquet"
    frame.to_parquet(src, index=False)
    release.write_grid(src, dst, y)
    expected = frame.copy()
    expected[h._CATEGORIES] = y
    pd.testing.assert_frame_equal(pd.read_parquet(dst), expected, check_exact=True)
    pd.testing.assert_frame_equal(pd.read_parquet(src), frame, check_exact=True)
    assert read_fit(dst)["ab90_reference"] == "v8_midctrl_dn"
    assert pq.read_schema(src).equals(pq.read_schema(dst))
    with pytest.raises(ValueError, match="improvement"):
        release.write_grid(src, tmp_path / "no-change.parquet", x)


def test_reports_must_confirm_gain_and_preserve_existing_rules(tmp_path):
    cfg = replace(candidate(), outputs_dir=tmp_path)
    base = replace(cfg, version_tag=cfg.ab90_reference, ab90_reference=None)
    before = pd.DataFrame([
        ["100m", "Haushaltsgroesse", "minimum_persons_vs_population", False, "fail", 20, 7, 3., 20.],
        ["1km", "Energietraeger", "child_category/Gas", True, "fail", 2, 1, 2., 2.],
    ], columns=["level", "topic", "rule", "guaranteed", "status", "checked",
                "at_least_one", "maximum", "absolute_sum"])
    before.to_csv(tmp_path / names.consistency(base.version_tag), index=False)
    report = tmp_path / names.consistency(cfg.version_tag)
    before.to_csv(report, index=False)
    with pytest.raises(ValueError, match="reduction"):
        release.check_reports(base, cfg)
    after = before.copy()
    after.loc[0, "absolute_sum"] = 6.
    after.to_csv(report, index=False)
    release.check_reports(base, cfg)
    for field, value in [("at_least_one", 2), ("maximum", 3.), ("checked", 1)]:
        broken = after.copy()
        broken.loc[1, field] = value
        broken.to_csv(report, index=False)
        with pytest.raises(ValueError, match="consistency"):
            release.check_reports(base, cfg)
