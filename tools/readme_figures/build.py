"""Writes the figures of the README and ``facts.json``, the record of the numbers they show."""
from __future__ import annotations

import csv
import json
from collections.abc import Callable
from pathlib import Path

from tools.readme_figures import annual, annual_homes, charts, fit, germany, household_step, households, releases, svgkit as kit
from tools.readme_figures.cards import CARDS, card
from tools.readme_figures.extract import TABLES
from tools.readme_figures.hero import hero, numbers
from tools.readme_figures.journey import journey
from tools.readme_figures.method import method
from tools.readme_figures.pipeline import pipeline
from tools.readme_figures.population import population
from tools.readme_figures.regression import mean_age, regression
from tools.readme_figures.second_count import second_count

Figure = Callable[[int], tuple[str, dict]]  # width -> (svg, numbers shown)
RESULTS = TABLES.parents[2] / "docs/results/cleancensus_2022"


def load(name: str, folder: Path = TABLES):
    path = folder / name
    if name.endswith(".csv"):
        with open(path, encoding="utf-8", newline="") as f:
            return [tuple(map(json.loads, row)) for row in list(csv.reader(f))[1:]]
    return json.loads(path.read_text(encoding="utf-8"))


def figures() -> dict[str, Figure]:
    squares, topics, grid = load("squares.csv"), load("topics.json"), load("grid.json")
    example, entries = load("example.json"), load("corrections.json")
    region, small, classes = load("diagonal.csv"), load("ipf.json"), load("small_cells.json")
    cell, errors = load("regression.json"), load("mean_age.json")
    release = load("releases.json")
    lights, evidence = load("contradictions.csv", RESULTS), load("evidence.json", RESULTS)
    homes = load("annual-homes.json")
    with (RESULTS / "residuals.csv").open(encoding="utf-8", newline="") as stream:
        balanced = [r for r in csv.DictReader(stream) if r["profile"] == "national"]
    fuel = next(r for r in balanced if r["topic"] == "Energietraeger")
    return {
        "hero": lambda width: hero(squares, width),
        "numbers": lambda width: numbers(grid, topics, width),
        "visible": lambda width: charts.visible(topics, width),
        "square": lambda width: charts.square(example, width),
        "diagonal": lambda width: fit.diagonal(region, width),
        "journey": lambda width: journey(cell, release, topics, balanced, homes["totals"], width),
        "method": lambda width: method(cell, width),
        "pipeline": pipeline,
        "corrections": lambda width: releases.national(entries, topics, width),
        "trust": charts.trust,
        "ipf": lambda width: fit.ipf(small, width),
        "regression": lambda width: regression(cell, width),
        "mean-age": lambda width: mean_age(errors, width),
        "noise": charts.noise,
        "small-cells": lambda width: releases.small_cells(classes, width),
        "estimate": households.estimate,
        "household-bound": households.household_bound,
        "contradictions": lambda width: germany.contradictions(lights, width),
        "second-count": lambda width: second_count(evidence, width),
        "household-mix": household_step.household_mix,
        "strength": lambda width: household_step.strength(evidence, width),
        "states": lambda width: germany.states(lights, evidence, width),
        "population": lambda width: population(load("population.json"), width),
        "household-gain": lambda width: releases.household_gain(release, width),
        "annual-method": lambda width: annual.method(homes["totals"], width),
        "annual-houses": annual_homes.houses,
        "annual-tested": lambda width: annual_homes.tested(homes["tested"], width),
        "annual-late": lambda width: annual_homes.late(homes["quarters"], width),
        "annual-change": lambda width: annual_homes.change(homes["change"], width),
        "annual-districts": lambda width: annual_homes.districts(homes["districts"], width),
        "annual-ages": lambda width: annual_homes.ages(homes["ages"], width),
        "annual-students": lambda width: annual_homes.students(homes["students"], width),
        "fuel-transfer": lambda width: releases.fuel_transfer(release, fuel, width),
    }


def draw_all(output: Path) -> None:
    output.mkdir(parents=True, exist_ok=True)

    def write(name: str, content: str) -> None:
        (output / name).write_text(content, encoding="utf-8", newline="\n")
        print(f"wrote {output / name} ({len(content.encode()) / 1024:.0f} KB)")

    facts = {}
    for name, draw in figures().items():
        svg, facts[name] = draw(kit.WIDE)
        write(f"{name}.svg", svg)
        write(f"{name}-phone.svg", draw(kit.PHONE)[0])
    for name in CARDS:
        write(f"card-{name}.svg", card(name, kit.WIDE))
        write(f"card-{name}-phone.svg", card(name, kit.PHONE))
    write("facts.json", json.dumps(facts, indent=1, ensure_ascii=False) + "\n")
