# Results and checks

What CleanCensus 2022 corrects, how it was checked, what it looks like and what it cannot do. The [release notes](RELEASES.md) hold the
file digests and the full list of measures, the [README](../README.md) the short version.

[Contradictions](#contradictions-between-tables) ·
[Corrected values](#corrected-values) ·
[Checks](#checks) ·
[Maps](#maps-of-the-output) ·
[Limits](#limits)

<p align="center">
  <picture>
    <source media="(max-width: 600px)" srcset="assets/readme/numbers-phone.svg">
    <img src="assets/readme/numbers.svg" width="100%" alt="The census grid comprises 3,148,482 cells of 100 m, 212,758 squares of 1 km and 3,824 squares of 10 km. 22 census topics are harmonized.">
  </picture>
</p>

The software can harmonize 22 topics. CleanCensus 2022 holds twelve of them ([list](HOW_IT_WORKS.md#topics)), and the other ten are built separately.

## Contradictions between tables

Three households of four persons need twelve residents. If only six people live in the cell, two published tables contradict each
other. In **502,543 cells**, the published household sizes need over five residents more than the cell has. After the harmonization,
**31,258 cells** are left.

<p align="center">
  <picture>
    <source media="(max-width: 600px)" srcset="assets/readme/contradictions-phone.svg">
    <img src="assets/readme/contradictions.svg" width="100%" alt="Animated map of Germany with one light per square of 10 km. The area of a light grows with the number of cells whose households need over five residents more than the cell has. As published, these are 502,543 of 2,533,099 cells, with the brightest lights in the large cities. A line moves from west to east, and behind it 31,258 cells are left.">
  </picture>
  <br><b>Figure 1.</b> Cells whose household sizes need over five residents more than live there, published and harmonized.
</p>

**What is left has a reason.** In 88 % of the remaining cells, the households of the whole square kilometer need more residents
than it has ([counts](results/cleancensus_2022/evidence.txt), section 2), so that shifts between its cells cannot close every
gap there. A part also remains because the household step ends after three quarters of the way on purpose ([why](HOW_IT_WORKS.md#fitting-household-sizes-to-the-population)). The
brightest squares belong to university cities such as Würzburg, Göttingen, Regensburg and Jena. One explanation is the definition:
the census counts people with a secondary residence in the household they live in ([quality report, p.
7](https://www.destatis.de/DE/Methoden/Qualitaet/Qualitaetsberichte/Bevoelkerung/zensus-2022.pdf?__blob=publicationFile&v=4)), but
not as residents of the place ([census act, § 3](https://www.gesetze-im-internet.de/zensg_2021/BJNR185100019.html)).

| In short | Before | CleanCensus 2022 |
|---|---:|---:|
| Households in Germany by size, by family type and by senior status | 37.55, 37.95 and 38.79 million | 40.23 million in all three tables |
| Cells short by more than five residents | 502,543 | 31,258 |
| Error of the mean age of a cell, corrected by a [second count](HOW_IT_WORKS.md#a-second-count-of-the-ages) | 1.45 years | 1.38 years |
| Residents per cell in a [synthetic population](#does-it-work-in-a-synthetic-population), difference to the census | 86,477 persons | 75,781 persons |

The first two rows compare with the published tables, the other two with the base grids of the [first run](USAGE.md#build-the-grids).

The files are named `cleancensus_2022_100m.parquet` and `cleancensus_2022_1km.parquet`. Two [commands](USAGE.md#build-the-grids) build them. The
[release notes](RELEASES.md) contain their digests, all results and the limits. This is the finished version for the census
date, and no further one is planned.

## Corrected values

The census publishes both totals and breakdowns. Adding the visible entries of a breakdown often gives a smaller number.
For example, the floor area classes account for 33.89 million dwellings in the published 100 m cells.
The harmonized cells account for 41.80 million dwellings in both the floor area and room tables.

<picture><source media="(max-width: 600px)" srcset="assets/readme/corrections-phone.svg"><img src="assets/readme/corrections.svg" width="100%" alt="Six pairs of published and harmonized totals in millions for the same 100 m grid."></picture>

<p align="center"><b>Figure 2.</b> Published and harmonized sums of 100 m categories across Germany. Each pair has its own scale.</p>

The blue bars count entries visible in the published categories. The orange bars sum the estimates for those same categories.
A missing entry does not imply that a dwelling or household was absent. The harmonization uses information from other tables and larger squares.

### How much is visible in small cells?

The census reports **three households** in each of 459,011 cells. Adding the six published size classes gives just **1.44 households per cell** on average.
The harmonized classes add up to **2.90**. Both the categories and the original total can be affected by statistical disclosure control.

<picture><source media="(max-width: 600px)" srcset="assets/readme/small-cells-phone.svg"><img src="assets/readme/small-cells.svg" width="100%" alt="Visible and estimated household size counts in each group as shares of the same published household totals."></picture>

<p align="center"><b>Figure 3.</b> Household size classes relative to the published total, grouped by the published number of households.</p>

Each pair uses the same denominator, the sum of published household totals for that group.
The chart covers 2,557,261 cells with a positive published count. A value above 100% is possible because the cell total is also fitted to the larger grid.
Cells without a positive published count have no denominator and are excluded here.

<details>
<summary><b>How individual tables are harmonized</b></summary>

- **Country of birth** is fitted in two steps. The fit separates Germany from other countries before distributing residents born abroad across country groups.
- **Owners and renters** are estimated from published rates and the household and dwelling counts of the cell.
- **Vacant dwellings** are estimated from published vacancy rates and the relationship between dwellings and households.
- **Buildings by type** use information about the dwellings in buildings of the same type.
- **Household groups** share constraints across household size, living arrangement and family type.
- **Residents outside private households** are estimated separately for each cell.
- **Age and sex** use the age distribution of larger squares and the municipal breakdown by sex.

</details>

## Checks

### Do the 100 m cells add up to their 1 km square?

Across 211,444 squares with matching cells, the seven independently fitted tables meet the numerical tolerance in every category.
These tables cover marital status, building type, heating systems of buildings, and dwellings by fuel, rooms, floor area and building type.

The linked tables for country of birth and households have **986 discrepancies in 27 checks** between the two grid levels.
Another 16 discrepancies concern the sum of country-of-birth subgroups within individual 100 m cells.
All 1,002 discrepancies are smaller than one unit.
Nationwide, 45 recorded cells have no matching square and cannot enter this comparison. These are unrelated to the 45 unlisted positions in the Bochum example.

The initial pipeline checks the finished 100 m file. With `sanity = "fail"`, a run that violates one of the following rules ends with
exit code 1:

| Rule | Tolerance |
|---|---|
| The categories of a topic add up to the total of the cell, and the groups of foreign citizenships to all foreigners | 0.5 |
| Tables with the same unit have the same total in every cell | 0.5 to 1 |
| The cells of a square kilometer add up to its total, in every table | 0.1 |
| The sum over Germany agrees with the table of the 10 km squares | 2 % |
| No category is missing or negative | – |
| Owners and renters add up to the households, and the owner share of Germany lies between 40 and 50 % | 0.5 |
| Occupied and vacant dwellings add up to all dwellings, and the vacancy rate of Germany lies between 3 and 6 % | 0.5 |
| The owners and the vacant dwellings of the cells add up to their square | 5 in 99.9 % of the squares |

The rules on categories, on the sum over Germany and on missing values apply to the additional topics of the run. For the eight base
topics, this stage only checks the sums of the square kilometers and leaves the categories to the consistency report.

For buildings by type, the comparison with the other building tables is limited to cells with a published total, since missing
totals are [estimated](METHOD.md#3-trust-blended-downscaling-downscale_topic). The second run also compares
the [consistency report](DATA.md#consistency-report) with the one of the base grids before it accepts the files. A separate report lists
[contradictions between persons and household sizes](DATA.md#contradictions-between-persons-and-household-sizes).

### Can the listed households fit in the cell?

Even a partial table can reveal a contradiction. In this example the two published size classes alone
require 15 people. The other classes are unknown. Counting the 6+ class at six gives a lower bound.

<picture>
  <source media="(max-width: 600px)" srcset="assets/readme/household-bound-phone.svg">
  <img src="assets/readme/household-bound.svg" width="100%" alt="Illustrative cell with three two-person and three three-person households. The 15 people they need exceed the 14 residents listed.">
</picture>

For a like-for-like comparison, we use the same **2,533,099 cells** with positive published counts of residents and households.
We count the minimum number of residents required by the six household size classes, counting six for the open class of six or more.
We compare the published classes with the published population. The fitted classes are compared with the fitted residents
in private households, since residents of homes belong to no household.

<picture><source media="(max-width: 600px)" srcset="assets/readme/household-gain-phone.svg"><img src="assets/readme/household-gain.svg" width="100%" alt="In 2,533,099 comparable cells, the share short by more than five people is 19.84% in the published data and 1.23% after harmonization."></picture>

The published breakdown can omit households, so the blue bars show only conflicts visible in the published data.
Cells short by more than five people also count towards the threshold of more than two. The percentages describe contradictions between
tables. They do not measure how many residents were missed or how accurately individual households were located.

**Smaller gaps do not become rarer.** Up to 1.41 missing residents per cell can come from the census noise of a single number, and the
harmonization accepts them. Above one person, it therefore has more short cells than the published tables, 933,368 instead of 871,793
([all thresholds](results/cleancensus_2022/evidence.txt), section 1).

Across **all 3,148,482 cells**, including those without a positive published total, the fitted figures imply a shortfall above five people in **39,033 cells**.

The optional [household audit](../tools/check_household_feasibility.py) compares published counts,
harmonized estimates and integer controls at 100 m and 1 km. Missing observations stay blank.
In the six size classes, a dash in the source is a published zero. The census may have changed
the count for confidentiality. A missing row stays blank.
Before comparing cell sums with a full square, check `excluded_input_cells` for input cells
outside the control selection.
It writes two separate Parquet reports and leaves all targets unchanged. Run
`python -m tools.check_household_feasibility --help` for the inputs.

### Does every federal state gain?

<p align="center">
  <picture>
    <source media="(max-width: 600px)" srcset="assets/readme/states-phone.svg">
    <img src="assets/readme/states.svg" width="100%" alt="Animated map of the 16 federal states, which light up one after another together with their row in a table. The share of cells short by more than five residents falls from between 15.4 and 25.4 % as published to between 0.6 and 2.1 %. The error of the mean age falls in every state, by 4.9 to 6.5 %.">
  </picture>
  <br><b>Figure 4.</b> Results by federal state. The error of the mean age shows the effect of the second count.
</p>

Every state gains in both measures of Figure 4. One figure does not improve everywhere: in Hamburg, the household sizes explain the
mean age slightly less than in the base grids, 28.2 instead of 28.7 %. They explain more in the other 15 states
([all values](results/cleancensus_2022/evidence.txt), section 5).

### Does it work in a synthetic population?

The grids are made for synthetic populations. We therefore built the same population twice, from the base grids and from
CleanCensus 2022, for the 1.1 million people of Greater Braunschweig. PopulationSim selects survey households so that they match the
cells, and every household receives a home. Ten conditions had been written down before the run. All of them hold
([run record](https://github.com/TUBS-IVS/eqasim-bs/blob/4029b42e6ae3f01821cdb2f51b080f7af2f3716f/docs/runs/popsim-cell-file-2022-100pct-2026-12-31.yml)).

<p align="center">
  <picture>
    <source media="(max-width: 600px)" srcset="assets/readme/population-phone.svg">
    <img src="assets/readme/population.svg" width="100%" alt="Animated list of ten conditions that were fixed before the run and are ticked off one after another. Three bars show the error against the census: residents per cell from 86,477 to 75,781 persons, 12.4 % less, persons per household from 4.16 to 3.61 %, 13.3 % less, and the mean age of a cell from 2.51 to 2.46 years, 1.7 % less.">
  </picture>
  <br><b>Figure 5.</b> Test of the finished grid with a synthetic population of 1,129,427 people.
</p>

The test has limits. It is one random draw in one region and ends at the home, without trips and traffic. The household sizes show no
clear change. Two-person households, employment and building types get slightly worse, within the limits that had been set. The
household statistics of the city of Braunschweig, the only source from outside the census, show no clear difference either.

### Comparison with local registers

In Braunschweig, the estimated share of one-person households differs from the local register by **3.90 percentage points** on average across 74 areas.
In Wolfsburg the corresponding figure is **2.48 percentage points** across 41 areas.
Both figures are mean absolute errors weighted by household counts.
The registers refer to 31 December and 31 March 2022 respectively. Their dates and definitions differ from the census.
These checks provide evidence at area level. They cannot establish where individual households live.

### Comparison with official values

| Germany | CleanCensus 2022 | Census 2022 |
|---|---|---|
| Residents born in Germany | 81.2 % | 81.2 % (table of the 10 km squares) |
| Owners | 43.8 % of all households | 44.3 % of the occupied dwellings in residential buildings without dormitories ([Destatis 2026](https://www.destatis.de/DE/Methoden/WISTA-Wirtschaft-und-Statistik/2026/02/eigentumsquoten-vergleich-022026.html)) |
| Vacant dwellings | 4.3 % of 41.8 million dwellings | 4.3 % ([Destatis 2024](https://www.destatis.de/DE/Presse/Pressemitteilungen/Zensus2022-Pressemitteilungen/PM_zenus2022_46.html)) |

Since the pipeline uses the published rates itself, the agreement confirms the calculation, but it does not validate the values of
single cells.

## Maps of the output

All maps show CleanCensus 2022.

### Germany in squares of 1 km

![Two maps of Germany in squares of 1 km: residents, and the share of households that own their home](assets/hero_grids.png)

<p align="center"><b>Figure 6.</b> Residents and share of households that own their home, per square of 1 km.</p>

44 % of all households own their home.

### Braunschweig region

<table>
  <tr>
    <td width="50%"><img src="assets/gallery/01_male_share.png" width="100%" alt="Map of the share of men among all residents"></td>
    <td width="50%"><img src="assets/gallery/02_senior_only_households.png" width="100%" alt="Map of the share of households in which everybody is 65 or older"></td>
  </tr>
  <tr>
    <td width="50%"><img src="assets/gallery/03_multifamily_dwellings.png" width="100%" alt="Map of the share of dwellings in buildings with 3 or more dwellings"></td>
    <td width="50%"><img src="assets/gallery/04_home_ownership.png" width="100%" alt="Map of the share of households that own their home"></td>
  </tr>
  <tr>
    <td width="50%"><img src="assets/gallery/05_vacancy_rate.png" width="100%" alt="Map of the share of vacant dwellings"></td>
    <td width="50%"><img src="assets/gallery/06_mean_household_size.png" width="100%" alt="Map of the average number of persons per household"></td>
  </tr>
</table>

<p align="center"><b>Figure 7.</b> Six attributes of the 100 m cells in a window of 50 × 50 km around Braunschweig.</p>

The frame marks the extent of the city of Braunschweig, and the scale bar corresponds to 10 km. The vacancy map shows the
published rates of the cells, and cells without a rate remain empty. Other regions are drawn with
`uv run python tools/make_attribute_gallery.py --window-ars <district key>`.

The share of men is only a rough estimate in small municipalities
([deviation from the official table](METHOD.md#age-by-sex-gender-stage)).

### Germany in squares of 5 km

![Two maps of Germany in squares of 5 km: vacant dwellings and average household size](assets/gallery/attribute_gallery_macro.png)

<p align="center"><b>Figure 8.</b> Vacant dwellings and average household size in Germany.</p>

4.3 % of all dwellings are vacant. Vacancy is higher in the east of Germany (6.2 % including Berlin) than in the west
(3.8 %). The largest households are found in the northwest and in rural Bavaria, and the smallest ones in the large cities, on the
coast and in the east. Further attributes are selected with `--macro-attrs`, as described in the help of
`tools/make_attribute_gallery.py`.

## Limits

- **Single cells:** The true numbers of a cell are unknown. The estimates are therefore suited for models and for areas of
  several cells, but not for statements on a single small cell.
- **Cells without a household count:** Every cell of a group of such cells receives the same expected value, which is no estimate
  of its true households. Above 20 residents, the cells are probably homes and receive no households
  ([method](METHOD.md#inhabited-cells-without-published-households)).
- **Homes:** The column `Pers_ausserhalb_HH_100m-Gitter` is an estimate. Homes with fewer than 6 persons in cells that also have
  households stay invisible ([method](METHOD.md#residents-outside-private-households)).
- **Households beyond the dwelling table:** Some cells contain clearly more households than dwellings. The additional households
  count as renters, since no table contains their tenure
  ([method](METHOD.md#households-beyond-the-rooms-table)).
- **Residents between the levels:** For some inhabited squares, the census publishes no cell at all. Their 2,749 residents are
  missing at 100 m ([method](METHOD.md#people-that-do-not-fit-between-the-levels)).
