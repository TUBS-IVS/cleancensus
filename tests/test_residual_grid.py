"""Safeguards for the category balance of the national grid."""
from dataclasses import replace
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from cleancensus import ab90_release, names
from cleancensus.config import load_config
from cleancensus.residual_grid import corrections, independent_specs

ROOT = Path(__file__).resolve().parents[1]


def test_the_release_needs_solved_residuals_and_a_smaller_shortfall(tmp_path):
    cfg = replace(load_config(ROOT / "config_cleancensus_2022.toml"), outputs_dir=tmp_path)
    base = replace(load_config(ROOT / "config_base_grids.toml"), outputs_dir=tmp_path)
    before = pd.DataFrame([
        ["1km", s.name, "child_category/" + col, True, "fail", 10, 1, 1, 1., np.nan]
        for s in independent_specs(cfg) for col in s.child_cat_cols
    ] + [["100m", "Haushaltsgroesse", "minimum_persons_vs_population", False, "fail", 20, 7, 7, 3., 20.]],
        columns=["level", "topic", "rule", "guaranteed", "status", "checked",
                 "violations", "at_least_one", "maximum", "absolute_sum"])
    before.to_csv(tmp_path / names.consistency(base.version_tag), index=False)

    def report(solved, shortfall):
        after = before.copy()
        if solved:
            after.loc[after.guaranteed, ["status", "violations", "at_least_one", "maximum"]] = ["pass", 0, 0, 1e-7]
        after.loc[~after.guaranteed, "absolute_sum"] = shortfall
        after.to_csv(tmp_path / names.consistency(cfg.version_tag), index=False)

    report(solved=False, shortfall=6.)
    with pytest.raises(ValueError, match="residuals"):
        ab90_release.check_reports(base, cfg)
    report(solved=True, shortfall=20.)
    with pytest.raises(ValueError, match="reduction"):
        ab90_release.check_reports(base, cfg)
    report(solved=True, shortfall=6.)
    ab90_release.check_reports(base, cfg)
    path = tmp_path / names.consistency(cfg.version_tag)
    passing = pd.read_csv(path)
    for field, value in [("checked", 9), ("maximum", np.nan), ("maximum", 2.), ("at_least_one", 2), ("violations", 1)]:
        broken = passing.copy()
        broken.loc[0, field] = value
        broken.to_csv(path, index=False)
        with pytest.raises(ValueError):  # lost coverage or a new discrepancy
            ab90_release.check_reports(base, cfg)


def test_stored_values_keep_every_cell_and_exclude_orphans():
    spec = independent_specs(load_config(ROOT / "config_cleancensus_2022.toml"))[0]
    ids = np.array(["A", "B", "A", "orphan"])
    values = np.array([[2., 1.], [1., 1.], [4., 1.], [9., 7.]])
    target = pd.DataFrame([[4., 4.0000001], [1., 1.]], index=["A", "B"])
    rows, changed = corrections(spec, ids, values, target)
    np.testing.assert_array_equal(rows, [0, 2])
    np.testing.assert_allclose(changed.sum(1), [3, 5], atol=1e-10)
    np.testing.assert_allclose(changed.sum(0), target.loc["A"])
    assert (changed >= 0).all()
    with pytest.raises(ValueError, match="Incompatible totals"):
        corrections(spec, ids, values, target * 2)
