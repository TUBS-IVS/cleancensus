"""The acceptance tool of the denoising (tools/denoise_check.py): limits, boxes, parents."""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import denoise_check as dc  # noqa: E402

from cleancensus.ages_stage import make_fiveclass_bins, make_tenyear_bins  # noqa: E402
from cleancensus.denoise import FIVE_CLASS, SIZES, TEN_YEAR, column  # noqa: E402

OK_BOXES = {"city": 1.16, "gifhorn": 2.58, "south_east": 2.37}


def test_check_fails_when_a_limit_is_broken():
    assert dc.verdict(OK_BOXES, remaining={"Unter18": 1.07}) == []
    assert dc.verdict({"city": 1.40, "gifhorn": 2.58, "south_east": 2.37},
                      remaining={"Unter18": 1.07}) == ["city: M1 1.40 > 1.25"]


def test_box_selection_uses_cell_centres():
    assert dc.in_box(x=4348050, y=3234050, box=dc.BOXES["city"])
    assert not dc.in_box(x=4347950, y=3234050, box=dc.BOXES["city"])


def test_box_selection_on_arrays():
    x = np.array([4348050, 4347950, 4367950, 4368050])
    y = np.full(4, 3234050)
    assert dc.in_box(x, y, dc.BOXES["city"]).tolist() == [True, False, True, False]


def test_every_box_lies_in_the_excluded_area():
    corners = lambda b: [(b[0], b[2]), (b[1] - 1, b[3] - 1)]  # noqa: E731
    for box in dc.BOXES.values():
        assert all(dc.in_box(x, y, dc.EXCLUDED_AREA) for x, y in corners(box))


def test_remaining_variance_limits_differ_for_the_age_group_18_to_29():
    assert dc.verdict(OK_BOXES, remaining={"a18bis29": 1.9}) == []
    assert dc.verdict(OK_BOXES, remaining={"a18bis29": 2.1}) == [
        "remaining variance a18bis29: 2.10 > 2.00"]
    assert dc.verdict(OK_BOXES, remaining={"a30bis49": 1.6}) == [
        "remaining variance a30bis49: 1.60 > 1.50"]


def test_a_value_that_could_not_be_measured_breaks_its_limit():
    assert dc.verdict({**OK_BOXES, "city": float("nan")}, remaining={"Unter18": None}) == [
        "city: M1 not measured", "remaining variance Unter18: not measured"]
    assert dc.verdict({**OK_BOXES, "city": None}, remaining={}) == ["city: M1 not measured"]


def _hidden(n=5000, error_variance=2.0, remaining_variance=1.0):
    return {"n": n, "error_variance": error_variance, "remaining_variance": remaining_variance}


def test_a_field_that_was_not_reliably_measured_breaks_its_limit():
    def broken(**record):
        return dc.verdict(OK_BOXES, remaining={"Unter18": _hidden(**record)})

    assert broken() == [] and broken(n=150) == []
    assert broken(remaining_variance=1.6) == ["remaining variance Unter18: 1.60 > 1.50"]
    assert broken(n=149) == ["remaining variance Unter18: only 149 cells compared, at least 150 needed"]
    assert broken(n=0, error_variance=None, remaining_variance=None) == [
        "remaining variance Unter18: only 0 cells compared, at least 150 needed"]
    for missing in (None, float("nan")):
        assert broken(error_variance=missing) == ["remaining variance Unter18: not measured"]
    # a negative variance counts as 0 in the remaining variance, so it would pass the limit
    assert broken(error_variance=-0.3, remaining_variance=0.0) == [
        "remaining variance Unter18: the error variance -0.30 is negative"]


@pytest.mark.parametrize("pair", [(float("nan"), 4.6), (4.5, float("nan")), (float("nan"), float("nan"))])
def test_a_pooled_selection_that_could_not_be_measured_is_broken(pair):
    assert dc.verdict(OK_BOXES, remaining={}, without_households=pair) == [
        "all areas together: M1 without published households not measured"]
    assert dc.single_area_notes({"city": pair}) == [
        "note: city: M1 without published households not measured (one area, not a limit)"]


def test_cells_without_households_are_judged_over_the_three_areas_together():
    # pooled better than raw, one area worse: no broken limit, but a note
    assert dc.verdict(OK_BOXES, remaining={}, without_households=(4.5, 4.6)) == []
    single = {"city": (3.9, 4.3), "gifhorn": (5.4, 5.9), "south_east": (4.54, 4.53)}
    assert dc.single_area_notes(single) == [
        "note: south_east: M1 without published households 4.54 > raw 4.53 (one area, not a limit)"]
    assert dc.single_area_notes({"city": (3.9, 4.3)}) == []
    # pooled worse than raw: broken
    assert dc.verdict(OK_BOXES, remaining={}, without_households=(4.7, 4.6)) == [
        "all areas together: M1 without published households 4.70 > raw 4.60"]


def _cells(ages, persons, census_age, first_id=0):
    n = len(ages)
    return pd.DataFrame({
        "GITTER_ID_100m": [f"cell{first_id + i}" for i in range(n)],
        "census_age": census_age, "census_persons": persons, "census_households": 0.0,
        "census_size": np.nan, "mean_age": ages, "persons": persons, "households": 0.0})


def test_pooled_m1_is_one_call_over_all_cells_with_one_common_offset():
    # area A: model is 5 years too old everywhere, area B: exact. Per area the offset is
    # removed (M1 0 each); pooled there is one offset, so the error does not vanish.
    a = _cells(np.array([45.0, 55.0]), np.array([10.0, 10.0]), np.array([40.0, 50.0]))
    b = _cells(np.array([30.0, 40.0]), np.array([10.0, 10.0]), np.array([30.0, 40.0]), first_id=2)
    pooled = dc.pooled_m1({"a": a, "b": b})
    assert dc.pooled_m1({"a": a}) == pytest.approx(0.0)
    assert pooled == pytest.approx(2.5)  # offset -2.5, errors 2.5 in every cell


def test_a_cell_in_two_overlapping_boxes_counts_once():
    a = _cells(np.array([45.0, 50.0]), np.array([10.0, 30.0]), np.array([40.0, 52.0]))
    b = _cells(np.array([50.0, 41.0]), np.array([30.0, 20.0]), np.array([52.0, 40.0]), first_id=1)
    both = _cells(np.array([45.0, 50.0, 41.0]), np.array([10.0, 30.0, 20.0]), np.array([40.0, 52.0, 40.0]))
    assert dc.pool({"a": a, "b": b})["GITTER_ID_100m"].tolist() == ["cell0", "cell1", "cell2"]
    assert dc.pooled_m1({"a": a, "b": b}) == pytest.approx(dc.pooled_m1({"both": both}))


def test_bootstrap_gives_the_chance_spread_of_the_difference():
    rng = np.random.default_rng(0)
    n = 400
    census, persons = rng.normal(45, 8, n), np.full(n, 10.0)
    raw = _cells(census + rng.normal(0, 6, n), persons, census)
    new = _cells(census + rng.normal(0, 4, n), persons, census)
    out = dc.bootstrap_difference(raw, new, draws=200)
    assert out["difference"] == pytest.approx(dc.pooled_m1({"a": new}) - dc.pooled_m1({"a": raw}))
    assert out["low"] < out["difference"] < out["high"] < 0
    # independent errors: sd of the mean absolute error is 0.603 * sigma / sqrt(n)
    assert out["sd"] == pytest.approx(0.603 * np.hypot(6, 4) / np.sqrt(n), rel=0.2)
    assert out == dc.bootstrap_difference(raw, new, draws=200)  # seeded
    same = dc.bootstrap_difference(raw, raw, draws=20)
    assert same["sd"] == same["difference"] == 0  # both variants get the same drawn cells
    empty = dc.bootstrap_difference(raw[:0], new[:0], draws=20)
    assert empty["cells"] == 0 and all(np.isnan(empty[k]) for k in ("difference", "sd", "low", "high"))


def test_limits_cover_the_cells_the_brief_lists():
    assert set(dc.REMAINING_LIMITS) == {
        "Unter18", "a18bis29", "a30bis49", "a50bis64", "a65undaelter",
        "1_Person", "2_Personen", "3_Personen", "Haushalte"}
    bases = {f.base for f in (*FIVE_CLASS, *SIZES)}
    assert {base for base, _ in dc.REMAINING_LIMITS.values() if base != dc.HOUSEHOLDS.base} <= bases


def test_impossible_pairs_are_a_control_of_the_shared_group_rule():
    from cleancensus.denoise import COUNT_FIELDS, POPULATION, Noise

    rng = np.random.default_rng(2)
    cells = pd.DataFrame({column(f.base, "100m"): rng.poisson(30, 1200).astype(np.float32)
                          for f in COUNT_FIELDS})
    cells[column(POPULATION, "100m")] = 30.0
    others = [f for f in COUNT_FIELDS if f.unit in ("families", "buildings", "dwellings")]

    clean = dc.impossible_pairs(cells, Noise())
    assert clean["pairs"] == 14 * len(others) and clean["hits"] == 0 and abs(clean["mean_share"]) < 0.01

    # a hit is what the rule itself would call the same group; households do not take part
    ages = column(TEN_YEAR[0].base, "100m")
    cells[column(others[0].base, "100m")] = cells[column(SIZES[0].base, "100m")] = cells[ages]
    cells.loc[:949, column(others[1].base, "100m")] = np.nan  # 250 cells are too few
    changed = dc.impossible_pairs(cells, Noise())
    assert changed["pairs"] == clean["pairs"] - 14 and changed["hits"] == 1
    assert changed["mean_share"] == pytest.approx(1 / changed["pairs"], abs=0.01)

    cells[column(POPULATION, "100m")] = 29.0
    assert dc.impossible_pairs(cells, Noise()) == {"pairs": 0, "hits": 0, "mean_share": None}


def test_parent_single_years_meet_the_published_classes():
    nat = np.arange(1, 102, dtype=float)[::-1] ** 1.5
    ten = [column(f.base, "1km") for f in TEN_YEAR]
    five = [column(f.base, "1km") for f in FIVE_CLASS]
    ranges10 = [make_tenyear_bins("1km").cols_to_ranges[c] for c in ten]
    ranges5 = [make_fiveclass_bins("1km").cols_to_ranges[c] for c in five]
    t10 = np.array([[30, 40, 50, 60, 70, 80, 90, 40, 20]] * 2, dtype=float)
    t10[1, 3] = np.nan  # an unpublished class
    t5 = np.array([[60, 70, 120, 140, 60]] * 2, dtype=float)
    population = np.array([480.0, 500.0])
    ages = dc.parent_single_years(nat, t10, t5, population, ranges10, ranges5)
    assert ages.shape == (2, 101)
    assert ages.sum(axis=1) == pytest.approx(population)
    for lo, hi in ranges5:  # the last table raked is met almost exactly
        want = t5[0] * population[0] / t5[0].sum()
        got = [ages[0, a:b + 1].sum() for a, b in ranges5]
        assert got == pytest.approx(want, rel=1e-3)
    assert (ages[1, 30:40].sum() > 0)  # the unpublished class is not empty


def test_household_parents_fill_missing_values():
    sizes = np.array([[10.0, 20.0, 0.0, 0.0, 0.0, 0.0], [np.nan] * 6])
    out = dc.parent_households(sizes, np.array([60.0, np.nan]), np.array([60.0, 40.0]))
    assert out["total"].tolist() == [60.0, 40.0]  # the missing total is the cells' sum
    assert out["sizes"][0].sum() == pytest.approx(60.0)
    assert out["sizes"][1] == pytest.approx(np.full(6, 40 / 6))  # all missing: 0.5 each, scaled
    assert out["sizes"][0, 2] > 0  # a missing size next to published ones gets 0.5, not 0


def test_a_box_without_cells_is_not_measured():
    from tests._synthetic_census import make_census

    _, cells, parents = make_census(5, n_squares=4)
    out = dc.evaluate_box("empty", np.array([], dtype=int), cells, parents, None, None, None)
    assert out["cells"] == 0 and np.isnan(out["denoised"]["m1"])
    frames = out["_frames"]
    assert np.isnan(dc.pooled_m1({"empty": frames["raw"]}))
    assert dc.verdict({"city": out["denoised"]["m1"]}, remaining={}) == ["city: M1 not measured"]


def test_a_box_is_scored_with_raw_today_and_denoised_values(monkeypatch):
    from cleancensus.denoise import POPULATION, YARDSTICK_BASES, Noise, denoise_cells
    from tests._synthetic_census import make_census

    monkeypatch.setenv("CLEANCENSUS_MAX_WORKERS", "1")
    _, cells, parents = make_census(5, n_squares=60)
    result = denoise_cells(cells, parents, Noise(), learn_share=0.5, seed=1)
    published = {k: cells[column(b, "100m")].to_numpy() for k, b in
                 (("age", YARDSTICK_BASES[0]), ("size", YARDSTICK_BASES[1]))}
    national = np.linspace(2.0, 1.0, 101)
    rows = np.flatnonzero(cells[column(POPULATION, "100m")].notna().to_numpy())

    out = dc.evaluate_box("synthetic", rows, cells, parents, result.values, published, national)

    assert out["cells"] == len(rows) and out["squares"] <= len(parents)
    for variant in ("raw", "today", "denoised"):
        assert set(out[variant]) == {"m1", "m1_small", "m2", "slope", "cells"}
        assert out[variant]["cells"] > 0 and np.isfinite(out[variant]["m1"])
    assert set(out["without_households"]) == {"raw", "denoised", "cells"}
    frames = out.pop("_frames")  # the cells for the pooled check; never written to the JSON
    assert set(frames) == {"raw", "denoised"} and len(frames["raw"]) == out["without_households"]["cells"]
