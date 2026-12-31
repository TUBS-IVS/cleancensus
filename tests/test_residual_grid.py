"""Production safeguards for the national residual correction."""
from dataclasses import replace
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from cleancensus import ab90_release, names
from cleancensus.config import load_config
from cleancensus.pipeline import plan
from cleancensus.residual_grid import corrections, independent_specs

ROOT = Path(__file__).resolve().parents[1]
CHAINS = [("superseded/config_v9.toml", "superseded/config_v81.toml"), ("superseded/config_v10.toml", "superseded/config_v82.toml")]


@pytest.mark.parametrize("profile,previous", CHAINS)
def test_national_chain_and_reference_guard(profile, previous, tmp_path):
    cfg = load_config(ROOT / profile)
    prev = load_config(ROOT / previous)
    assert load_config(ROOT / "config_base_grids.toml").work_dir != cfg.work_dir
    assert cfg.ab90_reference == prev.version_tag
    assert cfg.version_tag in ("v9_ab90_midctrl_dn", "v10_midctrl_dn")
    assert replace(cfg, version_tag=prev.version_tag, ab90_reference=prev.ab90_reference) == prev
    assert [s["name"] for s in plan(cfg)] == ["residuals", "sanity"]
    with pytest.raises(FileNotFoundError, match=prev.version_tag):
        ab90_release.build(replace(cfg, outputs_dir=tmp_path))
    with pytest.raises(ValueError, match="distinct"):
        ab90_release.build(replace(cfg, ab90_reference="v8_midctrl_dn"))


@pytest.mark.parametrize("profile,previous", CHAINS)
def test_report_requires_the_targeted_rules_to_pass(profile, previous, tmp_path):
    cfg = replace(load_config(ROOT / profile), outputs_dir=tmp_path)
    base = replace(load_config(ROOT / previous), outputs_dir=tmp_path)
    before = pd.DataFrame([
        ["1km", s.name, "child_category/" + col, True, "fail", 10, 1, 1, 1.]
        for s in independent_specs(cfg) for col in s.child_cat_cols
    ], columns=["level", "topic", "rule", "guaranteed", "status", "checked",
                "violations", "at_least_one", "maximum"])
    before.to_csv(tmp_path / names.consistency(base.version_tag), index=False)
    report = tmp_path / names.consistency(cfg.version_tag)
    before.to_csv(report, index=False)
    with pytest.raises(ValueError, match="residual"):
        ab90_release.check_reports(base, cfg)
    after = before.assign(status="pass", violations=0, at_least_one=0, maximum=1e-7)
    after.to_csv(report, index=False)
    ab90_release.check_reports(base, cfg)
    for field, value in [("checked", 9), ("maximum", np.nan), ("violations", 1)]:
        broken = after.copy()
        broken.loc[0, field] = value
        broken.to_csv(report, index=False)
        with pytest.raises(ValueError):
            ab90_release.check_reports(base, cfg)


def test_the_release_needs_solved_residuals_and_a_smaller_shortfall(tmp_path):
    """It does the work of both former steps in one, so its report has to meet the conditions of both."""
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
