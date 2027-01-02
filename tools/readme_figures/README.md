# Figures of the README and the documentation

This folder draws the animated figures in [`docs/assets/readme`](../../docs/assets/readme). The [README](../../README.md) shows a selection,
[How it works](../../docs/HOW_IT_WORKS.md), [Results and checks](../../docs/RESULTS.md) and [Annual estimates](../../docs/regional-estimates.md) show the rest. The maps and the four cards in the section
[What a model makes of it](../../README.md#in-use) are [drawn in eqasim-bs](https://github.com/TUBS-IVS/eqasim-bs/blob/main/braunschweig/analysis/readme_showcase/README.md) and shown from there. GitHub shows SVG files with inline
styles only. Therefore, all texts are stored as outlines of the typeface [Barlow](fonts/OFL-Barlow.txt), and the motion consists
of CSS keyframes. Each figure exists for a wide column and for a phone, and it is complete without motion if the reader has
switched off animations.

## Drawing the figures

```bash
uv run python -m tools.readme_figures draw                                # tables -> figures and facts.json, a few seconds
uv run python -m tools.readme_figures extract --raw data/raw              # raw census data -> tables, about ten minutes
uv run python -m tools.readme_figures extract-regression --raw data/raw   # tables of the regression, about an hour
```

The first command uses [`tables`](tables) and the [recorded results](../../docs/results/cleancensus_2022) of the finished grids.
Run it again if these tables, the stages or the weights of the pipeline change, which `tests/test_readme_figures.py` checks. The second command needs the
[raw data](../../docs/USAGE.md#getting-the-data) no. 1, 2 and 4. The third one also needs no. 5 and about 6 GB of memory, and it has to be
run again if the estimate of the stage `denoise` or the fit of the ages changes.

## Origin of the numbers

| Figure | Content | Source |
|---|---|---|
| `hero` | Residents by ten-year age group, households by size, buildings by type and dwellings by floor area per square of 10 km: sum of the published 100 m cells and the remainder up to the 10 km table | `tables/squares.csv` |
| `numbers` | Cells that at least one of the 160 tables of z22data lists | `tables/grid.json` |
| `visible` | Sum of all categories of a table over Germany, 100 m relative to 10 km | `tables/topics.json` |
| `square` | Buildings with 3 to 6 dwellings in the square kilometer of Braunschweig with the most residents | `tables/example.json` |
| `diagonal` | Dwellings with 120 to 129 m² in every square kilometer of 25 squares of 10 km around Braunschweig: number of the square and sum of its cells | `tables/diagonal.csv` |
| `ipf` | Households with and without seniors in a square kilometer with three inhabited cells, all with published households: published numbers and the sums to be met | `tables/ipf.json` |
| `regression` | One cell of 100 m that is not used for learning: census numbers, coefficients and estimates of the regression | `tables/regression.json` |
| `mean-age` | Residents by the error of the calculated mean age of their cell, in classes of half a year | `tables/mean_age.json` |
| `corrections` | Published and fitted sums across six 100 m breakdowns | `tables/topics.json` and `tables/corrections.json` |
| `journey` | The same invented square kilometer on its way through all steps up to 2025. The houses, their residents and the moves are invented, too. The large numbers are real | `journey.py`, cells from `stack.py`; `tables/releases.json`, `topics.json` and `annual-homes.json`, [category checks](../../docs/results/cleancensus_2022/residuals.csv), `cleancensus/denoise.py`, `cleancensus/estimation/ages.py` and the record in the trained networks |
| `method` | Invented cells of a square kilometer after each part of the method, and its rules | `stack.py`, `method.py`; counts of numbers, regressions and age groups from `cleancensus/denoise.py` and `cleancensus/fine_ages.py`; circle of numbers as in `regression` |
| `pipeline` | Dependencies of the first run and the three final steps of the second one | `REGISTRY` and the national branch of `cleancensus/pipeline.py` |
| `trust` | Weight of the numbers of a cell: standard, and the weight of dwellings, buildings by type, owners and renters | `TrustBlend` in `cleancensus/harmonization.py`, `SPEC_EXPECTED` in `cleancensus/tenure.py` |
| `noise` | Probability of each published number | `published_given_true` in `cleancensus/denoise.py` |
| `small-cells` | Share of published household totals represented by size categories in each group | `tables/small_cells.json` |
| `estimate` | Example of a cell with 3 published households whose other tables point to 4 | `combine` in `cleancensus/denoise.py` |
| `household-gain` | Minimum person shortfall above two and five on the same cells | [National household estimates](../../docs/RELEASES.md#household-estimates), `tables/releases.json` |
| `fuel-transfer` | Coverage of the Bochum square and the national check of heating fuel counts | [Heating fuels](../../docs/RELEASES.md#heating-fuels), `tables/releases.json` and [category checks](../../docs/results/cleancensus_2022/residuals.csv) |
| `contradictions` | Cells per square of 10 km whose household sizes need over five residents more than the cell has | [`contradictions.csv`](../../docs/results/cleancensus_2022/contradictions.csv) |
| `states` | The same by federal state, and the error of the mean age before and after the second count | `contradictions.csv` (map), [`evidence.json`](../../docs/results/cleancensus_2022/evidence.json) |
| `second-count` | Invented cell, corrected by `refine_ages` in `cleancensus/fine_ages.py`, and the error of the mean age by size of the cell | `second_count.TEN_YEARS` and `FINE`, `evidence.json` |
| `household-mix` | Two invented cells and the full solution of the [solver](../../cleancensus/ab90.py) with the rule of the release | `household_step.CELLS`, verified in [the figure tests](../../tests/test_readme_figures.py) |
| `strength` | Fit of the household sizes to the mean age and remaining shortfall by the length of the step | `evidence.json` |
| `population` | Conditions and errors of the test with a synthetic population | `tables/population.json`, from the [run record](https://github.com/TUBS-IVS/eqasim-bs/blob/4029b42e6ae3f01821cdb2f51b080f7af2f3716f/docs/runs/popsim-cell-file-2022-100pct-2026-12-31.yml) |
| `household-bound` | Illustrative lower bound from only two known size classes in one cell | Invented counts in `households.household_bound` |
| `card-*` | Symbols without data | – |

All numbers of the figures are listed in [`facts.json`](../../docs/assets/readme/facts.json). The harmonized numbers of `square`,
`diagonal` and `ipf` are computed with the functions of the pipeline for the surrounding squares of 10 km. Like the pipeline,
they fill inhabited cells without published households before the fit and fit each square of 10 km on its own, so that the
examples correspond to a national run. `ipf` shows a square without such cells, which `extract` checks. The steps of `ipf`
between the published numbers and the result are computed while drawing, and a test compares the last one with the result of
the pipeline.

For `regression` and `mean-age`, the regression is learned without the area around Braunschweig, as in the
[acceptance test](../../docs/METHOD.md#measurement-and-acceptance). In `regression`, the length of a bar is the deviation of a number
from its expected value in standard deviations of the cells of the same size in this area. The width of a line grows with the part of
the prediction that the number causes. The cell was selected because its numbers change as much as in the median cell of its size.

For `mean-age`, the ages of all cells are fitted twice, to the published and to the estimated age classes. The ages of the 1 km squares
are derived from their two age tables and the age profile of Germany, so that the calculation does not need a national run. The mean
error is defined as in [METHOD.md](../../docs/METHOD.md#measurement-and-acceptance) (M1). For the lights, the residents are
rounded to whole lights in such a way that the sums of all classes are kept.

The title figure shows four tables that the transport model [eqasim-bs](https://github.com/TUBS-IVS/eqasim-bs) reads from the cells:
ages, household sizes and building types as targets of its population, building types and floor areas to find a home for each
household. It also reads owners and renters. They are not in the figure, because a dash in their table means
[no owner](../../docs/METHOD.md#quote-semantics) and not a gap. The height of a column grows with the square root of its share in
Germany, so that rural squares remain visible next to Berlin and all four tables have the same scale. The two colors divide each
column in proportion to the numbers. The axes of `diagonal` also grow with the square root.

For the two tables with subgroups, country of birth and groups of citizenships, `visible` only counts Germany and abroad, because
the subgroups would count the same persons again.

## National counts used in the figures

The national results tables are recorded summaries of the [checked grids](../../docs/RELEASES.md#identifying-the-release).
Drawing uses these summaries and requires no large inputs. The raw extraction command only rebuilds the published tables.
To check the summaries, join published 100 m categories to the output by grid position and use the following definitions.

For the household figures, match the `x` and `y` cell centres in `data/raw/z22/100m/` to `x_mp_100m` and `y_mp_100m`
in the national grid. Each source file stores the published count in `value`.

| Published quantity | Source in `z22/100m/` | Column name after merging the raw inputs |
|---|---|---|
| Residents | `population_0.parquet` | `Einwohner_Bevoelkerungszahl_100m-Gitter` |
| Households | `households_0.parquet` | `Insgesamt_Haushalte_Groesse_des_privaten_Haushalts_100m-Gitter` |
| Six size classes | `household_size_group_1.parquet` through `household_size_group_6.parquet` | The six category columns of `Haushaltsgroesse` in size order |

Use the raw population file for the selection. The [population derived from several tables](../../docs/METHOD.md#residents-of-the-squares-and-cells)
can differ. Select cells once from the published totals and keep that selection on both sides of each comparison.
For the visible sum, an unreported size contributes nothing. Read the fitted sizes from the six corresponding columns
of the **finished** 100 m file. These columns contain estimates after fitting.

- For each topic in `corrections.json`, sum its fitted categories over the national 100 m grid. The published side sums the categories in `topics.json`.
- For `small_cells.json`, group by positive published household total. Store the number of cells, the mean published total and the mean of the six size classes summed per cell on each side. Both bars divide by the same published mean. Figures use ratios of group totals.
- For `above_two` and `above_five`, also require a positive published population. Weight the six size counts by 1 through 6, subtract the residents and count strict exceedances. With visible categories, subtract the published population. With fitted categories, subtract the residents in private households, which are `POP_TOTAL_100m_adj` minus `Pers_ausserhalb_HH_100m-Gitter`, at least zero and with a missing estimate counted as zero. Each pair is ordered published, then harmonized.
- In `releases.json`, the 10 lines of `coverage` run north to south, with cells west to east. An asterisk marks a row in the output square. Fuel pairs give the fitted sum just before and after the last balancing step. The national figures come from the `national` row for `Energietraeger`.

### Results of the finished grids

[`release_evidence.py`](../release_evidence.py) computes `contradictions.csv` and `evidence.json` from the finished grids. They hold sums
over at least a square of 10 km or a size class, no values of single cells. The script holds the definitions.

- **`contradictions.csv`:** For each square of 10 km, the state with most of its residents, the cells with positive published residents and households, and those of them short by more than five as in `above_five`. The sums equal `above_five` in `releases.json`.
- **`states` in `evidence.json`:** Cells by the state of their municipality key. 158 cells have no key. The figure uses the first seven numbers of a row.
- **`population.json`:** Errors of the finished populations over the whole region, entered by hand from the run record. "Households in small cells" are the households in cells of the right size class.

## Licenses

Census data: © Statistische Ämter des Bundes und der Länder, Zensus 2022, [dl-de/by-2-0](https://www.govdata.de/dl-de/by-2-0),
partly obtained from [z22data](https://github.com/JsLth/z22data), summed up and harmonized. Typeface: Barlow,
© 2017 The Barlow Project Authors, [SIL Open Font License 1.1](fonts/OFL-Barlow.txt).

## Annual estimates

The annual panels read `annual-homes.json`: totals of the grid with its SHA-256, two quarters with their
outlines on both maps, the errors of the five test rounds by kind of place in every populated cell outside the gap of the map data, the change per square kilometre,
the change of 170 districts and its average error beside two simple guesses (`change`, `unchanged` and `carried_on` in the `districts.csv` of
`cleancensus.estimation.greater_braunschweig.compare`), the ages at both dates, and the share of residents aged 18 to 24 in six districts of
Braunschweig by census, register and estimate, none of them scaled to another. The curve of the moves comes from `cleancensus/estimation/ages.py`.
The values are rounded before they enter the table,
and squares with fewer than four residents of change stay grey. The cell of the houses picture is invented,
and the method picture is schematic.

Run `python -m tools.readme_figures draw` from the repository root, then run
`python -m pytest -q tests/test_readme_figures.py tests/test_readme_regression.py`.
Inspect both layouts and the static state of each picture before updating the README.
