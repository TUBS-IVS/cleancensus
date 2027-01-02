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
from cleancensus.ab90_grid import RULE_2022
from cleancensus.estimation.bs2025 import TOTALS
from cleancensus.estimation.buildings import DOUBT
from cleancensus.harmonization import BLEND_OWN
from cleancensus.tenure import SPEC_EXPECTED
from cleancensus.topics import build_new_topic_specs
from tools.readme_figures import charts, extract, fit, hero, journey, method, stack, svgkit as kit
from tools.readme_figures.build import RESULTS, figures, load
from tools.readme_figures.cards import CARDS, card
from tools.readme_figures.extract import Census, fill_columns
from tools.readme_figures.germany import NORTH_TO_SOUTH
from tools.release_evidence import report

ROOT = Path(__file__).parents[1]
FIGURES = ROOT / "docs" / "assets" / "readme"
SHOWN_IN = ("README.md", "docs/HOW_IT_WORKS.md", "docs/RESULTS.md", "docs/regional-estimates.md")


def test_annual_figures_share_facts():
    """All annual figures show one grid, and the wide and the narrow layout show the same numbers."""
    panels, facts = figures(), {}
    for key in ("method", "houses", "tested", "late", "change", "districts", "ages", "students"):
        draw = panels["annual-" + key]
        facts[key] = draw(kit.WIDE)[1]
        assert facts[key] == draw(kit.PHONE)[1]
    homes = load("annual-homes.json")
    assert facts["change"]["residents"][1] == homes["totals"]["residents"] == TOTALS[2]
    assert homes["totals"]["cells"] == TOTALS[0] and homes["totals"]["dwellings"] == TOTALS[3]
    assert abs(facts["ages"]["total"][1] - homes["totals"]["private"]) <= 1
    assert homes["totals"]["municipalities"] == facts["method"]["municipalities"] == TOTALS[1]
    assert facts["districts"]["districts"] == 170
    errors = facts["districts"]["errors"]
    for width in (kit.WIDE, kit.PHONE):  # the description and the three bars, not only what the table holds
        svg = panels["annual-districts"](width)[0]
        assert re.findall(r"\d+\.\d", re.search(r"<desc[^>]*>(.*?)</desc>", svg, re.S)[1]) == [f"{errors[guess]:.1f}" for guess in ("census", "estimate", "register")]
        bars = re.findall(r'<rect class="bar" width="([\d.]+)" height="14" rx="7" fill="([^"]+)"/>', svg)
        assert [color for _, color in bars] == [kit.RESTORED, kit.MUTED, kit.PUBLISHED]
        assert [float(length) / float(bars[0][0]) for length, _ in bars] == pytest.approx([errors[guess] / errors["census"] for guess in ("census", "register", "estimate")], abs=.002)
    assert errors["register"] < errors["estimate"] < errors["census"]  # the estimate is no better than the registers that it knows, and the texts say so
    for page in ("README.md", "docs/regional-estimates.md"):
        text = " ".join((ROOT / page).read_text(encoding="utf-8").split())
        assert all(f"{error:.1f}" in text for error in errors.values()) and "What the estimate adds are the cells, ages and households inside the districts" in text, page
    germany = facts["tested"]["types"][-1]
    assert germany[0] == "Germany" and all(now < before for *_, before, now in facts["tested"]["types"])
    assert homes["tested"]["parts"] == [0, 1, 2, 3, 4]
    # Growing older in place empties the student quarters, and the estimate fills them again.
    students = facts["students"]
    assert all(aged < estimate for _, census, aged, estimate, register in students["quarters"])
    assert students["error"]["estimate"] < students["error"]["aged"] and students["districts"] == 69
    # The two quarters show what the text says: a census above the older map, and a census that agrees with it.
    late, quarter = facts["late"]["late"], facts["late"]["quarter"]
    assert late["census"] > DOUBT * late["map2022"] and quarter["census"] < DOUBT * quarter["map2022"]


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
    cells = shown["cells"]
    people = np.array([cell["residents"] for cell in cells], dtype=float)
    start = np.zeros((2, households._COUNT))
    start[:, :4] = [cell["published"] for cell in cells]
    total = start[:, :6].sum(axis=1)
    start[:, 6] = start[:, 13] = start[:, 0]  # singles in the three tables that share them
    start[:, 10] = start[:, 16] = total - start[:, 0]  # single parents
    start[:, 20] = total  # all members under 65
    assert not {1, 2} & set(start[:, :4].ravel())  # the census never publishes these numbers
    full = ab90.solve_square("illustration", start, np.column_stack((people, total, people, np.zeros(2))), start[:, :6].copy(),
                             gap_tolerance=RULE_2022.gap_tolerance)
    np.testing.assert_allclose(full[:, :4], [cell["solution"] for cell in cells], atol=1e-4)
    result = start + RULE_2022.strength * (full - start)
    np.testing.assert_allclose(result[:, :4], [cell["estimate"] for cell in cells], atol=1e-4)
    np.testing.assert_allclose(start.sum(axis=0), result.sum(axis=0))
    for column, values in enumerate((start, result, full)):
        need = values @ ab90._PEOPLE
        np.testing.assert_allclose(need, [cell["needed"][column] for cell in cells], atol=.01)
        np.testing.assert_allclose(np.maximum(need - people, 0), [cell["short"][column] for cell in cells], atol=.01)


def test_the_recorded_results_of_the_finished_grids_agree():
    """evidence.json of release_evidence.py against its text, its table of squares and summary.json of household_release.py."""
    results, evidence, lights = (load(name, RESULTS) for name in ("summary.json", "evidence.json", "contradictions.csv"))
    assert (RESULTS / "evidence.txt").read_text(encoding="utf-8") == report(evidence)
    comparable, published, harmonized = (sum(row[i] for row in lights) for i in (3, 4, 5))
    assert (comparable, harmonized) == (results["comparable_cells"], results["above_five"])
    shortfall = evidence["shortfall"]
    assert [published, harmonized] == load("releases.json")["above_five"] == [shortfall[name][-1] for name in ("published", "release")]
    assert shortfall["release"][0] == results["above_one"] and evidence["left"]["cells"] == harmonized
    # 158 cells lie in no federal state, 27 of them are short as published and 7 after the harmonization.
    states = evidence["states"]
    assert [row[0] for row in states] == list(range(1, 17)) == sorted({row[2] for row in lights}) == sorted(NORTH_TO_SOUTH)
    assert [sum(row[i] for row in states) for i in (2, 3, 4)] == [comparable - 158, published - 27, harmonized - 7]
    assert all(row[4] / row[2] < row[3] / row[2] and row[6] < row[5] for row in states)
    groups = evidence["mean_age"]["groups"]
    assert groups[0][1] == results["mean_age_cells"] == sum(row[1] for row in groups[1:])
    assert groups[0][2:] == [round(value, 4) for value in results["mean_age_error"]]
    curve = {row[0]: row[1:] for row in evidence["strength"]["curve"]}
    before, after = (evidence["explained"]["files"][name] for name in ("base", "release"))
    assert curve[0] == [before["share"], 1] and curve[RULE_2022.strength] == [after["share"], after["missing_beyond_noise"]]
    assert evidence["strength"]["release"] == RULE_2022.strength
    missing = [results[key][1] / results[key][0] for key in ("shortfall_private", "shortfall_beyond_noise")]
    np.testing.assert_allclose([after["missing"], after["missing_beyond_noise"]], missing, atol=.001)  # with and without the region
    # METHOD.md: in every state, the fit has one peak between 30 and 60 % of the way.
    for _, *shares in evidence["strength"]["explained_by_state"]:
        top = shares.index(max(shares))
        assert .3 <= sorted(curve)[top] <= .6
        assert shares[:top + 1] == sorted(shares[:top + 1]) and shares[top:] == sorted(shares[top:], reverse=True)
    sizes = evidence["sizes"]
    np.testing.assert_allclose([sizes["distance_to_numbers"][name][-1] for name in ("base", "release")], results["distance_sizes"], atol=1)
    np.testing.assert_allclose([sizes["distance_to_numbers"][name][-1] + sizes["households_in_dashes"][name][-1] for name in ("base", "release")],
                               results["distance_rows"], atol=2)
    assert [[sizes[key][name] for name in ("base", "release")] for key in ("at_most_one", "below_half")] == [results["at_most_one_sizes"], results["below_half_sizes"]]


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
    from cleancensus.topics import RAW_TOPICS
    from cleancensus import households

    cfg = load_config(FIGURES.parents[2] / "config_cleancensus_2022.toml")
    assert len(independent_specs(cfg)) == 7
    assert len(households._TOPICS) == 4 and households._COUNT == 21
    # Of all topics of the software, the release holds the base topics and the ones named in its profile.
    extra = [name for tier in RAW_TOPICS.values() for name, *_ in tier]
    everything, held = len(load("topics.json")), len(load("topics.json")) - len(extra) + len(cfg.topics)
    assert set(cfg.topics) < set(extra) and (everything, held) == (22, 12)
    assert "with twelve topics" in (ROOT / "README.md").read_text(encoding="utf-8")
    assert "CleanCensus 2022 holds twelve" in (ROOT / "docs/RESULTS.md").read_text(encoding="utf-8")
    for page in SHOWN_IN[:3]:
        text = (ROOT / page).read_text(encoding="utf-8")
        assert not re.search(r"\bv(?:[6-9]|1\d)(?:\.\d)?\b|_v(?:[6-9]|1\d)|previous version|this version", text, re.I), page


@pytest.mark.parametrize("name", sorted(set(figures()) - {"noise", "estimate"}))  # these two are drawn for METHOD.md
def test_every_figure_is_current_and_shown_somewhere(name):
    pages = "".join((ROOT / page).read_text(encoding="utf-8") for page in SHOWN_IN)
    for suffix, width in [("", kit.WIDE), ("-phone", kit.PHONE)]:
        file = FIGURES / f"{name}{suffix}.svg"
        assert f"assets/readme/{file.name}" in pages
        assert file.read_text(encoding="utf-8") == figures()[name](width)[0]


def test_the_method_figure_names_what_the_code_does():
    from cleancensus.config import load_config
    from cleancensus.residual_grid import independent_specs

    balance = next(rule for part in method.PARTS for rule in part.rules if rule.title == "Category balance")
    assert f"In {len(independent_specs(load_config(FIGURES.parents[2] / 'config_cleancensus_2022.toml')))} tables" in balance.sentence
    assert len(method.PARTS) == len(stack.COLORS) == len(stack.ARRIVAL)


def test_the_journey_follows_the_method_and_shows_recorded_numbers():
    """The first five steps are the parts of the method figure, and both layouts tell the same."""
    draw = figures()["journey"]
    (wide, facts), (phone, same) = draw(kit.WIDE), draw(kit.PHONE)
    assert facts == same and len(facts["steps"]) == 8
    for step, part in zip(facts["steps"], method.PARTS):
        assert set(step.lower().split()) <= set(part.title.lower().split())
    release, homes, numbers = load("releases.json"), load("annual-homes.json")["totals"], facts["numbers"]
    assert [numbers[name].replace(",", "") for name in ("Published tables", "Fine-tune and check", "CleanCensus 2022", "31 December 2025")] == [
        str(n) for n in (*release["above_five"], release["cells"], homes["residents"])]
    assert numbers["Fit from coarse to fine"] == "211,444" and numbers["Meet the official totals"] == str(TOTALS[1])
    # The other four against the documentation and the table of the topics.
    method_page, annual_page = (" ".join((ROOT / page).read_text(encoding="utf-8").split()) for page in ("docs/HOW_IT_WORKS.md", "docs/regional-estimates.md"))
    floor_area = load("topics.json")["Wohnflaeche"]
    assert numbers["Estimate what is hidden"] == f"{(floor_area['10km'] - floor_area['100m']) / 1e6:.1f} million"
    assert f"{numbers['Correct the noise']} in total" in method_page
    assert f"cells with {numbers['An AI model reads the map']} buildings" in annual_page
    assert f"{numbers['Time passes'].replace(' %', ' percent')} have stayed" in annual_page
    # The houses follow the cells: nobody lives in 2022 where the new quarter, a garage or a tree stands.
    assert all(stack.HEIGHTS[j][i] == "0" for i, j in (*journey.NEW, *journey.SHEDS, *journey.TREES))
    assert all((stack.HEIGHTS[j][i] == "0") == (residents == 0) for i, j, residents in journey.TOLD)
    assert all(stack.HEIGHTS[j][i] != "0" or (i, j) in journey.NEW for (i, j), *_ in journey.MOVES)
    for svg in (wide, phone):
        still = re.sub(r'class="[^"]*motion"', "", svg)  # without motion, one finish is left
        assert all(f'class="{name}{k}"' not in still for name in "pe" for k in range(10) if k != journey.CENSUS)
        assert f'class="p{journey.CENSUS}"' in still


SECTIONS = {"noise": "#regression-against-the-census-noise", "missing": "METHOD.md#inhabited-cells-without-published-households",
            "buildings": "METHOD.md#buildings-by-type", "owners": "METHOD.md#expected-owners",
            "vacancy": "DATA.md#vacancy-columns-when-derived_vacancy--true", "homes": "METHOD.md#residents-outside-private-households",
            "fit": "#fit-of-a-table", "weight": "METHOD.md#weight-of-the-published-numbers", "ages": "METHOD.md#single-ages-ages-stage",
            "sexes": "METHOD.md#age-by-sex-gender-stage", "origin": "METHOD.md#two-level-topics",
            "linked": "METHOD.md#shared-household-groups", "second": "#a-second-count-of-the-ages",
            "local": "#fitting-household-sizes-to-the-population", "totals": "#balancing-categories-within-a-cell", "checks": "RESULTS.md#checks"}


def test_every_card_is_current_and_leads_to_its_section():
    page = (ROOT / "docs/HOW_IT_WORKS.md").read_text(encoding="utf-8")
    found = re.findall(r'<a href="([^"]+)"><picture><source [^>]*srcset="assets/readme/card-(\w+)-phone\.svg">'
                       r'<img src="assets/readme/card-(\w+)\.svg"', page)
    assert all(phone == wide for _, phone, wide in found)
    assert {name: link for link, name, _ in found} == SECTIONS and len(found) == len(CARDS)
    for name in CARDS:
        for suffix, width in (("", kit.WIDE), ("-phone", kit.PHONE)):
            assert (FIGURES / f"card-{name}{suffix}.svg").read_text(encoding="utf-8") == card(name, width), name


def rolled(svg: str, wheels: str, second: float | None) -> str:
    """The digits that a number of the title figure shows at a second of its loop, or without motion."""
    out = ""
    for wheel in re.findall(rf'<g class="({wheels}\d)">', svg):
        high = int(re.search(rf'<g class="{wheel}"><use href="#n0" y="0"/><use href="#n1" y="(\d+)"/>', svg)[1])
        if second is None:
            shift = re.search(rf"\.{wheel}{{transform:translateY\((-?\d+)px\)", svg)[1]
        else:
            frames = re.search(rf"@keyframes {wheel}{{((?:[\d.]+%{{[^}}]*}})+)}}", svg)[1]
            steps = [(float(at), shift) for at, shift in re.findall(r"([\d.]+)%{transform:translateY\((-?\d+)px\)", frames)]
            shift = [shift for at, shift in steps if at <= 100 * second / hero.LOOP][-1]
        out += str(-int(shift) // high)
    return out


def test_the_title_figure_runs_through_four_tables_of_the_transport_model():
    draw = figures()["hero"]
    (wide, facts), (phone, same) = draw(kit.WIDE), draw(kit.PHONE)
    tables = facts["tables"]
    assert facts == same and list(tables) == list(hero.TABLES) == list(extract.HERO_TABLES)
    header = (extract.TABLES / "squares.csv").read_text(encoding="utf-8").splitlines()[0].split(",")
    assert header[2:] == [f"{table}_in_{place}" for table in hero.TABLES for place in ("10km_table", "100m_cells")]
    # Restored means that the finished cells hold the whole number again. The sums of the ages are not recorded.
    topics, finished = load("topics.json"), {entry["topic"]: entry["harmonized"] for entry in load("corrections.json")}
    for table, topic in list(extract.HERO_TABLES.items())[1:]:
        assert tables[table]["in_10km_table"] == topics[topic]["10km"] == pytest.approx(finished[topic], rel=1e-3)
    page = " ".join((ROOT / "README.md").read_text(encoding="utf-8").split())
    for k, (table, label) in enumerate(hero.TABLES.items()):
        restored = f"{tables[table]['restored'] / 1e6:.1f}"
        assert f"{restored} million {label.lower()}" in page
        for svg in (wide, phone):  # while a table is shown, its own numbers stand below its name
            assert rolled(svg, "p", k * hero.EACH + 3.5) == f"{tables[table]['published_in_100m_cells'] / 1e6:.1f}".replace(".", "")
            assert rolled(svg, "r", k * hero.EACH + 3.5) == restored.replace(".", "")
    still = tables[list(hero.TABLES)[hero.STILL]]
    for svg in (wide, phone):  # without motion, one table is left with its numbers
        assert re.findall(r'class="[tq] c(\d)"', svg) == [str(hero.STILL)] * 2
        assert rolled(svg, "p", None) + rolled(svg, "r", None) == f"{still['published_in_100m_cells'] / 1e6:.1f}{still['restored'] / 1e6:.1f}".replace(".", "")
        assert len(re.findall(r'class="', svg)) < 500, "too many moving elements for a phone"


def test_the_squares_of_the_title_figure_hold_all_tables_of_both_grids():
    sizes, ages = (extract.hero_columns()[table] for table in ("households", "residents"))
    census = Invented({sizes[0]: {(4_350_000, 3_250_000): 40}, sizes[1]: {(4_350_000, 3_250_000): 20}, extract.at("100m", sizes[1]): {(4_351_200, 3_259_900): 7, (4_358_000, 3_250_000): 9},
                       ages[8]: {(4_360_000, 3_250_000): 5}})
    assert len(ages) == 9 and len(sizes) == 6
    assert extract.squares(census) == [(435, 325, 0, 0, 60, 16, 0, 0, 0, 0), (436, 325, 5, 0, 0, 0, 0, 0, 0, 0)]


def test_the_drawn_cells_keep_what_the_figure_calls_fixed():
    heights = [[sum(height for _, height in state) for state in stack.states(i, j)] for i, j in stack.CELLS]
    assert sum(cell[stack.FITTED] for cell in heights) > sum(cell[stack.FILLED] for cell in heights)  # the fit adds what is missing
    assert all(cell[stack.FITTED] >= cell[stack.FILLED] for cell in heights)
    assert all(cell[stack.FITTED] == cell[stack.FINAL] for cell in heights)  # locks: a step moves parts inside a column
    assert all(all(cell[stack.FILLED:]) for cell in heights), "a gap is left after the estimate"
    changed = sum(stack.states(i, j)[stack.FITTED] != stack.states(i, j)[stack.FINAL] for i, j in stack.CELLS)
    assert changed >= 5 and all(stack.states(i, j)[stack.FITTED] != stack.states(i, j)[stack.FINAL] for i, j in stack.TRADE)


@pytest.mark.parametrize("name", ["small-cells", "corrections"])
def test_bar_lengths_always_match_the_displayed_numbers(name):
    svg, _ = figures()[name](kit.WIDE)
    assert 'class="motion sweep"' in svg
    assert "scaleX(" not in svg and "scaleY(" not in svg
