"""Regression tests for the optional regional calibration."""

import json

import numpy as np
import pandas as pd
import pytest

from cleancensus.estimation import (
    calibration as cal,
    households as h,
    regional,
    seniors,
)


def test_local_shares_capacity_and_fixed_cells():
    # Identical local profiles leave one transferable direction between districts.
    n = 6
    cols = list(dict.fromkeys([*cal.AGETOTAL, *cal.HH]))
    z = pd.DataFrame(0.0, index=range(n), columns=cols)
    z[h.CELL] = list("abcdef")
    z[
        [
            h.POP,
            "private_estimate",
            "M_AGE_40",
            "private_M_AGE_40",
            h.SIZE[0],
            h.HH_ADJ_100,
        ]
    ] = 10.0
    z["dwellings"] = [12.0, 12.0, 10.1, 10.0, 12.0, 12.0]
    z["adult_shortfall"] = z["outside_estimate"] = z["children_target"] = 0.0
    z["pooled"] = [False] * 4 + [True, False]
    z["has_reference_2022"] = [True] * 5 + [False]
    prior = pd.DataFrame(
        {"population": [8.0, 52.0], "hh": np.nan, "one": np.nan, "two": np.nan},
        index=["A", "B"],
    )
    weights = pd.DataFrame(
        {"cell_id": z[h.CELL], "weight": 1.0, "district": list("AABBBB")}
    )
    out = cal.calibrate(z, cal.weights_for(z, prior, weights), prior)
    assert out[h.POP].sum() == pytest.approx(60)
    assert out.loc[2, h.POP] == pytest.approx(10.1)
    assert out.loc[3:, h.POP].eq(10).all()
    np.testing.assert_allclose(out[h.SIZE[0]], out[h.POP])
    weights.loc[0, "weight"] = 0.75
    with pytest.raises(ValueError, match="sum to one"):
        cal.weights_for(z, prior, weights)


def test_age_refinement_keeps_status_even_with_empty_age_columns():
    cells = pd.DataFrame(0.0, index=range(2), columns=[*h.AGES, *cal.PRIV])
    cells["F_AGE_80"] = [5.0, 3.0]
    cells["private_F_AGE_80"] = [3.0, 2.0]
    totals = pd.DataFrame(0.0, index=range(101), columns=["male", "female"])
    totals.loc[[80, 85], "female"] = [2.0, 6.0]
    out = cal.refine(cells, totals)
    np.testing.assert_allclose(out["F_AGE_85"].sum(), 6.0)
    np.testing.assert_allclose(out[cal.PRIV].sum(axis=1), [3, 2])
    np.testing.assert_allclose(out[h.AGES].sum(axis=1), [5, 3])
    totals.loc[85, "female"] = 5.0
    with pytest.raises(ValueError, match="margins"):
        cal.refine(cells, totals)


def test_status_is_balanced_between_cells_of_one_parent_only():
    frame = pd.DataFrame(
        {
            "ars": ["town"] * 2,
            "parent": "P",
            "resolution": "100m",
            "households": 1.0,
            "hh_1": 1.0,
            "private_estimate": 1.0,
            "adults": 1.0,
        }
    )
    for key in ["hh_2", "hh_3", "hh_4", "hh_5", "hh_6plus", "size_6plus_members"]:
        frame[key] = 0.0
    for sex in ("male", "female"):
        for band in ("65_69", "70_74", "75_79", "80_100"):
            frame[f"private_{sex}_{band}"] = 0.0
    frame["private_male_65_69"] = [1.0, 0.0]
    frame[h.SENIOR] = [[0.0, 0.0, 1.0], [1.0, 0.0, 0.0]]
    result, n = seniors.balance(frame, 0.0)
    assert n == 2
    np.testing.assert_allclose(result, [[1.0, 0.0, 0.0], [0.0, 0.0, 1.0]])
    frame.loc[1, "ars"] = "other"
    with pytest.raises(ValueError, match="municipal"):
        seniors.balance(frame, 0.0)


def test_wrong_prior_date_and_compounded_run_are_rejected(tmp_path):
    (tmp_path / "prior.csv").write_text(
        "ars,district,prior_date\n000000000001,A,2025-12\n"
    )
    (tmp_path / "ages.csv").write_text(
        "ars,start,year,male,female\n000000000001,0,2025,2,2\n"
    )
    with pytest.raises(ValueError, match="previous December"):
        regional.load_inputs(tmp_path, 2025, {"000000000001"})
    (tmp_path / "manifest.json").write_text(
        json.dumps(dict(year=2025, reference_date="2025-12-31", method=regional.METHOD))
    )
    with pytest.raises(ValueError, match="uncalibrated"):
        regional.run(tmp_path, tmp_path, tmp_path / "out")
    assert not (tmp_path / "out").exists()


def test_normal_export_derives_missing_support_without_marking_new_sites_as_old():
    cells = pd.DataFrame(0.0, index=range(2), columns=cal.PRIV)
    cells["private_M_AGE_40"] = [1.0, 2.0]
    cells[h.HH_ADJ_100] = 2.0
    cells[h.REF + h.POP] = [2.0, np.nan]
    cells["method"] = "cohort"
    regional.add_support(cells)
    assert cells.has_reference_2022.tolist() == [True, False]
    assert cells.adult_shortfall.tolist() == [1.0, 0.0]
    cells["has_reference_2022"] = False
    regional.add_support(cells)
    assert not cells.has_reference_2022.any()


def test_legacy_capacity_zero_is_ambiguous():
    cells = pd.DataFrame({h.REF + h.POP: [0.0], "method": ["capacity"]})
    with pytest.raises(ValueError, match="has_reference_2022"):
        regional.add_support(cells)


def test_child_targets_must_match_both_year_and_grid(tmp_path):
    path = tmp_path / "with_minors_soft.parquet"
    data = pd.DataFrame(dict(year=[2025], grid_sha256=["abc"], with_minors_by_size=[1.0]))
    data.to_parquet(path)
    assert regional.load_children(path, 2025, "abc").with_minors_by_size.item() == 1
    for year, checksum in [(2024, "abc"), (2025, "old")]:
        with pytest.raises(ValueError, match="year and annual grid"):
            regional.load_children(path, year, checksum)


def test_annual_geography_blocker_survives_calibration(tmp_path):
    meta = dict(
        year=2025,
        reference_date="2025-12-31",
        method="cohort",
        coverage={},
        conflicts=dict(unassigned_ars=["031010000000"], unresolved_cells=0),
    )
    (tmp_path / "manifest.json").write_text(json.dumps(meta))
    with pytest.raises(ValueError, match="coverage"):
        regional.run(tmp_path, tmp_path, tmp_path / "out")
    assert not (tmp_path / "out").exists()
