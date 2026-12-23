# Figures of the README

This folder draws the animated figures in [`docs/assets/readme`](../../docs/assets/readme). GitHub shows SVG files with inline
styles only. Therefore, all texts are stored as outlines of the typeface [Barlow](fonts/OFL-Barlow.txt), and the motion consists
of CSS keyframes. Each figure exists for a wide column and for a phone, and it is complete without motion if the reader has
switched off animations.

## Drawing the figures

```bash
uv run python -m tools.readme_figures draw                     # tables -> figures and facts.json, a few seconds
uv run python -m tools.readme_figures extract --raw data/raw   # raw census data -> tables, about ten minutes
```

The first command only needs the small tables in [`tables`](tables). It has to be run again if these tables, the stages or the
weights of the pipeline change, which `tests/test_readme_figures.py` checks. The second command needs the raw data of the
[full mode](../../README.md#getting-the-data).

## Origin of the numbers

| Figure | Content | Source |
|---|---|---|
| `hero` | Dwellings by floor area per square of 10 km: sum of the published 100 m cells and the remainder up to the 10 km table | `tables/squares.csv` |
| `numbers` | Cells that at least one of the 160 tables of z22data lists | `tables/grid.json` |
| `visible` | Sum of all categories of a table over Germany, 100 m relative to 10 km | `tables/topics.json` |
| `square` | Buildings with 3 to 6 dwellings in the square kilometer of Braunschweig with the most residents | `tables/example.json` |
| `corrections` | Values before and after the corrections, copied from the design notes named in the table | `tables/corrections.json` |
| `pipeline` | Stages and dependencies | `REGISTRY` in `cleancensus/pipeline.py` |
| `trust` | Weight of the numbers of a cell | `TrustBlend` in `cleancensus/harmonization.py` |
| `noise` | Probability of each published number | `published_given_true` in `cleancensus/denoise.py` |
| `card-*` | Symbols without data | – |

All numbers of the figures are listed in [`facts.json`](../../docs/assets/readme/facts.json). The harmonized cells of the example
square are computed with the functions of the pipeline for the surrounding square of 10 km. The pipeline also fits each square
on its own, so that the example corresponds to a national run.

In the title figure, the height of a column grows with the square root of its dwellings, so that rural squares remain visible
next to Berlin. The two colors divide each column in proportion to the numbers.
For the two tables with subgroups, country of birth and groups of citizenships, `visible` only counts Germany and abroad, because
the subgroups would count the same persons again.

## Licenses

Census data: © Statistische Ämter des Bundes und der Länder, Zensus 2022, [dl-de/by-2-0](https://www.govdata.de/dl-de/by-2-0),
partly obtained from [z22data](https://github.com/JsLth/z22data), summed up and harmonized. Typeface: Barlow,
© 2017 The Barlow Project Authors, [SIL Open Font License 1.1](fonts/OFL-Barlow.txt).
