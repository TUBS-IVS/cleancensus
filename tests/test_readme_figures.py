"""Figures of the README: complete, self-contained and drawn from the committed tables and the current code."""
import json
import re
from dataclasses import replace
from pathlib import Path
from xml.etree import ElementTree

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from cleancensus import hidden_cells, z22
from cleancensus.harmonization import BLEND_OWN
from cleancensus.tenure import SPEC_EXPECTED
from cleancensus.topics import build_new_topic_specs
from tools.readme_figures import charts, extract, fit, svgkit as kit
from tools.readme_figures.build import figures, load
from tools.readme_figures.cards import CARDS, card
from tools.readme_figures.extract import Census, fill_columns

FIGURES = Path(__file__).parents[1] / "docs" / "assets" / "readme"


def test_the_committed_numbers_belong_to_the_current_tables_and_code():
    committed = json.loads((FIGURES / "facts.json").read_text(encoding="utf-8"))
    drawn = {name: draw(kit.WIDE)[1] for name, draw in figures().items()}
    assert json.loads(json.dumps(drawn)) == committed, "run: python -m tools.readme_figures draw"


@pytest.mark.parametrize("name", [*figures(), *(f"card-{card}" for card in CARDS)])
@pytest.mark.parametrize("variant", ["", "-phone"])
def test_github_can_show_the_figure(name, variant):
    content = (FIGURES / f"{name}{variant}.svg").read_text(encoding="utf-8")
    ElementTree.fromstring(content)
    assert "prefers-reduced-motion" in content
    for forbidden in ("<script", "<image", "<foreignObject", "@import", "@font-face", "url(http", "<text"):
        assert forbidden not in content
    used, defined = set(re.findall(r'href="#([^"]+)"', content)), set(re.findall(r' id="([^"]+)"', content))
    assert used <= defined


def test_a_card_refuses_a_text_that_does_not_fit(monkeypatch):
    draw, title, _ = CARDS["ages"]
    monkeypatch.setitem(CARDS, "ages", (draw, title, "far too many words for the two lines of a card " * 3))
    with pytest.raises(ValueError, match="does not fit"):
        card("ages")


def test_the_shown_steps_of_the_fit_lead_to_the_result_of_the_pipeline():
    example = load("ipf.json")
    np.testing.assert_allclose(fit.steps(example)[-1], example["cells_harmonized"], atol=2e-6)


def test_a_region_contains_the_cells_that_only_other_tables_list(tmp_path, monkeypatch):
    folder = tmp_path / "z22" / "100m"
    folder.mkdir(parents=True)
    monkeypatch.setattr(z22, "FEATURE_MAP", {("dwellings", 1): "Dwellings", ("persons", 1): "Persons"})
    pq.write_table(pa.table({"x": [4341150], "y": [2691750], "value": [5]}), folder / "dwellings_1.parquet")
    pq.write_table(pa.table({"x": [4341150, 4341250, 4351250], "y": [2691750] * 3, "value": [8, 3, 4]}),
                   folder / "persons_1.parquet")
    census, wanted = Census(tmp_path), (["Dwellings_100m-Gitter"], (4341000, 2691000), 1_000)
    assert census.region("100m", *wanted)["Dwellings_100m-Gitter"].tolist() == [5]
    assert census.region("100m", *wanted, every_cell=True)["Dwellings_100m-Gitter"].tolist() == [5, 0]


def test_numbers_stored_as_text_are_read_as_numbers(tmp_path):
    folder = tmp_path / "z22" / "100m"
    folder.mkdir(parents=True)
    pq.write_table(pa.table({"x": [4341150, 4341250], "y": [2691750, 2691750], "value": ["12", None]}), folder / "family_type_1.parquet")
    census = Census(tmp_path)
    name = next(column for column, source in census.sources.items() if source == ("100m", "family_type_1.parquet"))
    x, y, value = census.column(name)
    assert (x.tolist(), y.tolist(), value.tolist()) == ([4341100, 4341200], [2691700, 2691700], [12.0, 0.0])


def test_owners_and_renters_weigh_like_dwellings_and_buildings_by_type(monkeypatch):
    assert SPEC_EXPECTED.blend == BLEND_OWN, "the figure `trust` draws one curve for both: draw one for each"
    assert charts.trust()[1]["owners_and_renters"] == [BLEND_OWN.w_min]
    monkeypatch.setattr(charts, "SPEC_EXPECTED", replace(SPEC_EXPECTED, blend=charts.BLEND_STD))
    with pytest.raises(ValueError, match="draw one curve for each"):
        charts.trust()


class Invented(Census):
    """A census with a few cells in memory instead of the raw tables."""

    def __init__(self, cells: dict[str, dict[tuple[int, int], float]]):
        super().__init__(Path("not used"))
        self.cells = cells

    def column(self, name):
        found = self.cells.get(name, {})
        return (np.array([k[0] for k in found], dtype=np.int64), np.array([k[1] for k in found], dtype=np.int64),
                np.array(list(found.values()), dtype=float))

    def listed(self, level):
        corners = {k for name, found in self.cells.items() if name.endswith(f"_{level}-Gitter") for k in found}
        return (np.array([k[0] for k in sorted(corners)], dtype=np.int64),
                np.array([k[1] for k in sorted(corners)], dtype=np.int64), len(corners))


CORNER = (4_350_000, 3_250_000)
SQUARE_ONE, SQUARE_TWO = (4_352_000, 3_254_000), (4_356_000, 3_256_000)


def invented_region(with_hidden_cell: bool = True) -> Invented:
    """One square of 10 km with two squares of 1 km: the first has two cells with households and one with 3 residents
    and none, the second has 8 residents and no households at all."""
    spec = build_new_topic_specs("100m", names=["HH_Seniorenstatus"])[0]

    def column(name, level):
        return name.replace("_100m-Gitter", f"_{level}-Gitter").replace("_1km-Gitter", f"_{level}-Gitter")

    cells: dict[str, dict] = {}

    def put(level, name, found):
        cells.setdefault(column(name, level), {}).update(found)

    one = [(SQUARE_ONE[0] + 100 * i, SQUARE_ONE[1]) for i in range(3)]
    for level, where, people, households, classes in (
            ("100m", one, (30, 3, 20), (12, 0, 8), ((4, 3, 5), None, (2, 2, 4))),
            ("1km", [SQUARE_ONE, SQUARE_TWO], (53, 8), (20, 0), ((6, 5, 9), None)),
            ("10km", [CORNER], (61,), (40,), ((13, 9, 18),))):
        put(level, fill_columns("100m")[0], dict(zip(where, map(float, people))))
        put(level, fill_columns("100m")[1], {k: float(v) for k, v in zip(where, households) if v})
        for k, mix in zip(where, classes):
            if mix:
                put(level, spec.child_row_total_col, {k: float(sum(mix))})
                for name, value in zip(spec.child_cat_cols, mix):
                    put(level, name, {k: float(value)})
    put("100m", fill_columns("100m")[0], {(SQUARE_TWO[0], SQUARE_TWO[1]): 8.0})
    if not with_hidden_cell:
        put("100m", fill_columns("100m")[1], {one[1]: 2.0})
        put("100m", spec.child_row_total_col, {one[1]: 2.0})
        for name, value in zip(spec.child_cat_cols, (1, 0, 1)):
            put("100m", name, {one[1]: float(value)})
    return Invented(cells)


def test_hidden_cells_get_households_and_their_squares_are_still_met():
    km, cells = extract.harmonize(invented_region(), "HH_Seniorenstatus", CORNER)
    spec = build_new_topic_specs("100m", names=["HH_Seniorenstatus"])[0]
    total = f"{spec.child_row_total_col}_adj"

    def at(frame, corner):
        return frame[(frame.x == corner[0]) & (frame.y == corner[1])]

    hidden = at(cells, (SQUARE_ONE[0] + 100, SQUARE_ONE[1]))
    assert hidden[total].item() > 0
    assert hidden[spec.child_cat_cols].sum(axis=1).item() == pytest.approx(hidden[total].item())
    assert at(km, SQUARE_TWO)[total.replace("_100m-", "_1km-")].item() > 0 and at(cells, SQUARE_TWO)[total].item() > 0
    for corner in (SQUARE_ONE, SQUARE_TWO):
        inside = cells[(cells.x // 1_000 == corner[0] // 1_000) & (cells.y // 1_000 == corner[1] // 1_000)]
        np.testing.assert_allclose(inside[spec.child_cat_cols].sum().to_numpy(),
                                   at(km, corner)[spec.parent_cat_cols].iloc[0].to_numpy(), rtol=1e-4)
    # The published totals of the square stay, as in the output of the stages.
    assert at(km, SQUARE_TWO)[spec.child_row_total_col.replace("_100m-", "_1km-")].item() == 0
    assert hidden_cells.hidden_rows(cells, "100m").sum() == 2


def test_the_example_of_the_fit_refuses_a_square_with_a_hidden_cell(monkeypatch):
    monkeypatch.setattr(extract, "IPF_SQUARE", SQUARE_ONE)
    with pytest.raises(ValueError, match="without published households"):
        extract.ipf(invented_region())
    assert len(extract.ipf(invented_region(with_hidden_cell=False))["cells_harmonized"]) == 3


def test_published_and_harmonized_counts_use_matching_cells():
    rows = load("small_cells.json")
    data = load("releases.json")
    assert sum(row["cells"] for row in rows) == 2_557_261
    assert sum(row["cells"] * row["visible_mean"] for row in rows) == pytest.approx(
        load("topics.json")["Haushaltsgroesse"]["100m"], abs=15
    )
    assert rows[0]["published_mean"] == 3 and rows[0]["cells"] == 459_011
    assert data["comparable_cells"] == 2_533_099
    for five, one in zip(data["above_five"], data["above_two"], strict=True):
        assert 0 < five < one < data["comparable_cells"] < data["cells"]


def test_the_household_illustration_matches_the_solver():
    from cleancensus import ab90, households

    _, shown = figures()["household-mix"](kit.WIDE)
    pop = np.array(shown["population"])
    fixed = np.column_stack((pop, shown["households"], pop, np.zeros(2)))
    start = np.zeros((2, households._COUNT))
    start[0, 2] = start[1, 1] = 12
    start[:, [10, 16, 20]] = 12  # single parents, all members under 65
    result = ab90.solve_square("illustration", start, fixed, np.full((2, 6), np.nan))
    np.testing.assert_allclose(result[:, 1:3], [[9, 3], [3, 9]], atol=1e-6)
    np.testing.assert_allclose(start.sum(axis=0), result.sum(axis=0))
    assert np.maximum(start @ ab90._PEOPLE - pop, 0).sum() == shown["initial_shortfall"]
    assert np.maximum(result @ ab90._PEOPLE - pop, 0).sum() == pytest.approx(shown["final_shortfall"])
    assert (start @ ab90._PEOPLE).sum() - pop.sum() == shown["minimum"]


def test_the_bochum_square_and_the_national_fuel_check_are_separate():
    _, fuel = figures()["fuel-transfer"](kit.WIDE)
    assert len(fuel["coverage"]) == 10 and all(len(row) == 10 for row in fuel["coverage"])
    assert "".join(fuel["coverage"]).count("*") == fuel["children"] == 55
    assert int(fuel["national"]["squares"]) == 211_444
    assert int(fuel["national"]["changed_cells"]) == 1_289
    assert int(fuel["national"]["violations_after"]) == 0
    assert fuel["electricity"][0] - fuel["electricity"][1] == pytest.approx(
        float(fuel["national"]["maximum_before"]), abs=1e-5
    )


def test_the_national_diagram_covers_the_configured_topics():
    from cleancensus.config import load_config
    from cleancensus.residual_grid import independent_specs
    from cleancensus import households

    cfg = load_config(FIGURES.parents[2] / "config_denoise.toml")
    assert len(independent_specs(cfg)) == 7
    assert len(households._TOPICS) == 4 and households._COUNT == 21
    readme = (FIGURES.parents[2] / "README.md").read_text(encoding="utf-8")
    assert not re.search(r"\bv(?:[6-9]|1\d)(?:\.\d)?\b|_v(?:[6-9]|1\d)|previous version|this version", readme, re.I)
    for name in ("pipeline", "corrections", "small-cells", "household-mix", "household-gain", "fuel-transfer"):
        for suffix, width in [("", kit.WIDE), ("-phone", kit.PHONE)]:
            file = FIGURES / f"{name}{suffix}.svg"
            assert file.name in readme
            assert file.read_text(encoding="utf-8") == figures()[name](width)[0]


@pytest.mark.parametrize("name", ["small-cells", "corrections"])
def test_bar_lengths_always_match_the_displayed_numbers(name):
    svg, _ = figures()[name](kit.WIDE)
    assert 'class="motion sweep"' in svg
    assert "scaleX(" not in svg and "scaleY(" not in svg
