"""The two regression figures of the README: tables from the functions of the pipeline, and lights that stay countable."""
import json
from pathlib import Path

import geopandas as gpd
import numpy as np
import pytest
from shapely.geometry import box

from cleancensus import yardstick
from cleancensus.denoise import (
    AVERAGE_FIELDS, COUNT_FIELDS, FIVE_CLASS, POPULATION, TARGETS, TEN_YEAR, YARDSTICK_BASES, Noise, column, denoise_cells, size_class)
from tests._synthetic_census import make_census
from tools import denoise_check as dc
from tools.readme_figures import extract_regression as er, regression
from tools.readme_figures.build import load

ROOT = Path(__file__).parents[1]
TARGET_COLUMNS = [column(t.base, "100m") for t in TARGETS]
UNITS = {"Ages": "persons", "Status and origin": "persons", "Households": "households", "Families": "families",
         "Buildings": "buildings", "Dwellings": "dwellings"}


@pytest.fixture(scope="module")
def census():
    """A small synthetic census with the centers of its cells and its estimate."""
    _, cells, parents = make_census(5)
    corner = cells["GITTER_ID_100m"].str.extract(r"N(?P<y>\d+)E(?P<x>\d+)$").astype(int)
    result = denoise_cells(cells, parents, Noise(), learn_share=0.5, seed=4)
    return cells, parents, corner["x"].to_numpy() + 50, corner["y"].to_numpy() + 50, result


def test_the_circle_has_the_inputs_of_the_regression_in_their_order():
    named = [UNITS[name] for name, count in er.GROUPS[:-1] for _ in range(count)]
    assert named == [f.unit for f in COUNT_FIELDS] and er.GROUPS[-1] == ("Averages", len(AVERAGE_FIELDS))
    assert COUNT_FIELDS[:er.GROUPS[0][1]] == (*TEN_YEAR, *FIVE_CLASS) and len(er.LABELS) == len(TARGETS)


def test_the_example_shows_the_estimates_of_the_pipeline(census, monkeypatch):
    cells, parents, x, y, result = census
    learned = result.model.coefficients.any(axis=(1, 2))
    row = int(np.flatnonzero(learned[size_class(cells[column(POPULATION, "100m")].to_numpy())])[0])
    monkeypatch.setattr(er, "CELL", (int(x[row]), int(y[row])))
    monkeypatch.setattr(dc, "EXCLUDED_AREA", (x.min(), x.max() + 1, y.min(), y.max() + 1))
    cell = er.example(cells, parents, x, y, result, Noise())
    json.dumps(cell)
    assert [t["estimate"] for t in cell["targets"]] == result.values.loc[row, TARGET_COLUMNS].astype(float).round(2).tolist()
    assert [t["published"] for t in cell["targets"]] == cells.loc[row, TARGET_COLUMNS].astype(float).fillna(0).tolist()
    assert len(cell["deviations"]) == len(COUNT_FIELDS) + len(AVERAGE_FIELDS)
    for field, target in zip(TARGETS, cell["targets"]):
        rays = [number for number, _ in target["rays"]]
        assert 0 < len(rays) <= er.RAYS and max(rays) < len(cell["deviations"])
        assert COUNT_FIELDS.index(field) not in rays  # a number never predicts itself


def test_the_mean_ages_come_close_to_the_published_ones_and_do_not_depend_on_the_parts(census, monkeypatch):
    cells, parents, *_ = census
    monkeypatch.setattr(er, "read_national_age_vector", lambda path: [1000 - 9 * age for age in range(101)])
    few = cells["GITTER_ID_1km"].isin(parents["GITTER_ID_1km"][:6])
    classes, residents = cells.loc[few, TARGET_COLUMNS[:14]].fillna(0).to_numpy(), cells.loc[few, column(POPULATION, "100m")].to_numpy()
    ages = {}
    for parts in (1, 2):
        monkeypatch.setattr(er, "PARTS", parts)
        (ages[parts],) = er.mean_ages(ROOT, parents, cells.loc[few, "GITTER_ID_1km"], residents, [(classes, dc._AGES_TRUST_TODAY)])
    np.testing.assert_allclose(ages[1], ages[2], atol=1e-9)
    assert yardstick.mean_age_error(ages[1], cells.loc[few, column(YARDSTICK_BASES[0], "100m")], residents) < 3


def test_whole_lights_keep_every_sum():
    table = np.random.default_rng(1).gamma(0.3, 2.0, (12, 12))
    lights = er.whole(table)
    assert lights.sum() == round(table.sum()) and np.abs(lights - table).max() < 1
    for axis in (0, 1):
        assert np.abs(lights.sum(axis=axis) - table.sum(axis=axis)).max() < 1


def test_the_error_is_the_one_of_the_yardstick_and_is_compared_per_district(tmp_path):
    rng = np.random.default_rng(2)
    x, y = 4_300_050 + 100 * np.arange(400), np.full(400, 3_200_050)
    published, residents = rng.uniform(30, 60, 400), rng.integers(1_000, 90_000, 400)
    west = x < 4_320_000
    without = published + rng.normal(0.5, 3, 400)
    better = published + 0.5 + (without - published - 0.5) * np.where(west, 0.5, 1.5)
    outlines = gpd.GeoDataFrame({"ARS": ["01001", "01002"], "GF": [4, 4]}, crs=3035, geometry=[
        box(4_300_000, 3_200_000, 4_320_000, 3_201_000), box(4_320_000, 3_200_000, 4_340_000, 3_201_000)])
    (tmp_path / "vg250").mkdir()
    outlines.to_file(tmp_path / "vg250" / "DE_VG250.gpkg", layer="vg250_krs")
    table = er.mean_age(tmp_path, x, y, published, residents, [without, better])
    expected = [yardstick.mean_age_error(ages, published, residents) for ages in (without, better)]
    assert table["mean_error"] == [round(e, 3) for e in expected]
    assert (table["districts"], table["districts_improved"]) == (2, 1)
    assert sum(n for _, _, n in table["moves"]) == round(residents.sum() / er.RESIDENTS_PER_LIGHT)


def test_every_light_has_a_place_of_its_own():
    result = load("mean_age.json")
    stay, flying = regression.moves(result)
    assert sum(stay) + len(flying) == round(result["residents"] / result["residents_per_light"])
    for column_of, rank_of in ((0, 1), (2, 3)):
        for number in range(result["classes"]):
            taken = sorted(light[rank_of] for light in flying if light[column_of] == number)
            assert taken == list(range(stay[number], stay[number] + len(taken)))


def test_the_text_names_the_numbers_of_the_figures():
    text = " ".join((ROOT / "docs/HOW_IT_WORKS.md").read_text(encoding="utf-8").split())
    cell, germany = load("regression.json"), load("mean_age.json")
    without, with_regression = germany["mean_error"]
    children = cell["targets"][0]
    for part in (f"a cell with {cell['residents']} residents", f"of which {cell['not_published']} are not published",
                 f"publishes {children['published']} residents under 10 years, and the estimate is {children['estimate']:.1f}",
                 f"amounts to {without:.2f} years", f"decreases to {with_regression:.2f} years, i.e. by {1 - with_regression / without:.0%}".replace("%", " %"),
                 f"each of the {germany['districts_improved']} districts", f"For {100 * germany['residents_closer']:.0f} % of the residents"):
        assert part in text, part
    short = " ".join((ROOT / "README.md").read_text(encoding="utf-8").split())
    for part in (f"This cell has {cell['residents']} residents.", f"publishes {children['published']} of them under 10 years",
                 f"the estimate is {children['estimate']:.1f}", f"from {without:.2f} to {with_regression:.2f} years",
                 f"each of the {germany['districts_improved']} districts"):
        assert part in short, part
    assert germany["districts_improved"] == germany["districts"]
