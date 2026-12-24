"""Figures of the README: complete, self-contained and drawn from the committed tables and the current code."""
import json
import re
from pathlib import Path
from xml.etree import ElementTree

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from cleancensus import z22
from tools.readme_figures import fit, svgkit as kit
from tools.readme_figures.build import figures, load
from tools.readme_figures.cards import CARDS, card
from tools.readme_figures.extract import Census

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
