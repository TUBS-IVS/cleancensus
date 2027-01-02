# How it works

Every step of the method with a figure of its own, in the order of the run. The [README](../README.md) tells the short version, and
[METHOD.md](METHOD.md) holds the equations and the special cases.

[Contradictions in the published tables](#contradictions-in-the-published-tables) ·
[The five parts](#method) ·
[Regression](#regression-against-the-census-noise) ·
[Fit](#fit-of-a-table) ·
[Second count](#a-second-count-of-the-ages) ·
[Household sizes](#fitting-household-sizes-to-the-population) ·
[Categories](#balancing-categories-within-a-cell) ·
[Topics and stages](#topics)

## Contradictions in the published tables

The statistical offices protect individual persons with the
[cell key method](https://www.destatis.de/DE/Themen/Gesellschaft-Umwelt/Bevoelkerung/Zensus2022/Datenbank/geheimhaltung-cell-key-methode.html),
which alters some of the numbers by a small amount. As a result, the categories of a table do not necessarily add up to its
total, and the sum of the cells deviates from the number of their square. In addition, the numbers 1 and 2 never appear in the
grid tables, and categories with few cases are missing altogether. The smaller the cells and the more detailed the categories,
the larger this loss becomes.

The title figure of the [README](../README.md) illustrates the effect for four tables that our transport model uses: residents by age, households by
size, buildings by type and dwellings by floor area. The last one loses the most. The table of the 10 km squares contains 41.8 million
dwellings, but only 33.9 million of them appear in the 100 m cells. The height of each column grows with the square root of its
share in Germany, so that rural squares remain visible next to Berlin and all four tables have the same scale.

<p align="center">
  <picture>
    <source media="(max-width: 600px)" srcset="assets/readme/visible-phone.svg">
    <img src="assets/readme/visible.svg" width="100%" alt="One bar per census topic with the share of its cases that is published in the 100 m cells. The share ranges from 81.1 % for the floor area of dwellings and 81.4 % for families by age of the children to 99.8 % for the number of citizenships.">
  </picture>
  <br><b>Figure 1.</b> Share of each topic that is published in the 100 m cells, relative to the table of the 10 km squares.
</p>

Figure 1 compares both levels for all 22 topics. The tables of dwellings by floor area and of families by age of the children
lose almost a fifth of their cases at 100 m. In contrast, all tables of persons are nearly complete with more than 99 %.

<p align="center">
  <picture>
    <source media="(max-width: 600px)" srcset="assets/readme/square-phone.svg">
    <img src="assets/readme/square.svg" width="100%" alt="Two grids with the 100 m cells of one square kilometer. The published cells add up to 133 buildings, whereas the published square contains 165. The harmonized cells add up to 166.1 buildings, which equals the harmonized square; restored cells are marked in orange.">
  </picture>
  <br><b>Figure 2.</b> Buildings with 3 to 6 dwellings in the most populous square kilometer of Braunschweig before and after the
  harmonization.
</p>

The effect on a single square is shown in Figure 2 for the buildings with 3 to 6 dwellings. According to the table of the 1 km
squares, this square contains 165 such buildings, whereas its published cells only add up to 133. Cells with one or two of these
buildings never show their number. The harmonization recognizes them by their published dwellings of the same building type and
assigns the missing buildings to them. Subsequently, the cells add up to their square again. The square itself is adjusted to the
10 km table and therefore changes slightly from 165 to 166.1.

<p align="center">
  <picture>
    <source media="(max-width: 600px)" srcset="assets/readme/diagonal-phone.svg">
    <img src="assets/readme/diagonal.svg" width="100%" alt="Animated scatter plot for the dwellings with 120 to 129 m² around Braunschweig. Each point compares the number of a square with the sum of its 100 m cells. Only 72 of 1,062 squares equal the sum of their published cells, and most points lie below the diagonal. After the harmonization, all points lie on the diagonal.">
  </picture>
  <br><b>Figure 3.</b> Dwellings with 120 to 129 m² in each square compared with the sum of its cells.
</p>

Figure 3 extends this comparison to a region of 50 × 50 km around Braunschweig and to the dwellings with 120 to 129 m². Of the 1,062
squares with a published number, only 72 agree with the sum of their cells. In most of the other squares, the cells contain too few
dwellings, and in 141 squares, they show none at all. In total, 29 % of the dwellings are missing in the cells. After the
harmonization, every square equals the sum of its cells. This agreement is enforced by the fit and therefore does not prove that the
number of a single cell is correct.

Models that use the published tables directly work with these contradictions. For example, iterative proportional fitting has no
exact solution if the households by size and the households by type have different totals.

## Method

The harmonization proceeds from coarse to fine, since the tables of the 10 km squares are the most complete ones. They set the
totals of all topics. The 1 km squares are fitted to them first, and the 100 m cells are fitted to the 1 km squares afterwards.

<p align="center">
  <picture>
    <source media="(max-width: 600px)" srcset="assets/readme/method-phone.svg">
    <img src="assets/readme/method.svg" width="100%" alt="Animated stack of five grids. A plane of light takes one square kilometer from a square of 10 km and carries it through five parts. 1: the published cells have gaps and shifted numbers. 2: a circle of 132 census numbers surrounds the cells, and light from it corrects the shifted ones by regression. 3: hidden households, buildings, owners and vacancies are estimated, and homes are told apart. 4: the sums of the square fall onto the cells until both agree. 5: two cells with locked totals trade households. The main rules of the method stand next to the grids.">
  </picture>
  <br><b>Figure 4.</b> One square kilometer on its way through the method. Green locks mark what a step leaves unchanged.
</p>

Iterative proportional fitting makes the tables add up, but it cannot tell which published numbers are wrong or missing. The other
parts of the method take care of that. Figure 4 shows the main ones for one square kilometer, whose cells are invented:

1. **Published tables:** The census leaves out small numbers and shifts many of the others, so that the cells have gaps and noise.
2. **Correct the census noise:** A [regression](#regression-against-the-census-noise) uses the other numbers of a cell to correct its
   ages and households. The circle consists of the 132 numbers from Figure 5.
3. **Estimate what is hidden:** What one table leaves out can often be derived from another table of the same cell.
4. **Fit from coarse to fine:** The [fit](#fit-of-a-table) brings every table into agreement with the sums of the square.
5. **Fine-tune and check:** A [second count](#a-second-count-of-the-ages) corrects the ages, cells
   [trade household sizes](#fitting-household-sizes-to-the-population), and the categories of a cell are
   [balanced](#balancing-categories-within-a-cell). A check ends the run.

Special cases, such as the 45 cells without a square, are in the [method description](METHOD.md).
Select a card to explore the corresponding method.

<p align="center">
  <a href="#regression-against-the-census-noise"><picture><source media="(max-width: 600px)" srcset="assets/readme/card-noise-phone.svg"><img src="assets/readme/card-noise.svg" alt="Census noise: ages and households corrected by regression."></picture></a>
  <a href="METHOD.md#inhabited-cells-without-published-households"><picture><source media="(max-width: 600px)" srcset="assets/readme/card-missing-phone.svg"><img src="assets/readme/card-missing.svg" alt="Small cells with residents and no published household count."></picture></a>
  <a href="METHOD.md#buildings-by-type"><picture><source media="(max-width: 600px)" srcset="assets/readme/card-buildings-phone.svg"><img src="assets/readme/card-buildings.svg" alt="Buildings by type: hidden buildings estimated from their dwellings."></picture></a>
  <a href="METHOD.md#expected-owners"><picture><source media="(max-width: 600px)" srcset="assets/readme/card-owners-phone.svg"><img src="assets/readme/card-owners.svg" alt="Owners and renters: households divided with the owner-occupancy rate."></picture></a>
  <a href="DATA.md#vacancy-columns-when-derived_vacancy--true"><picture><source media="(max-width: 600px)" srcset="assets/readme/card-vacancy-phone.svg"><img src="assets/readme/card-vacancy.svg" alt="Vacant dwellings: vacancy rates compared with the households."></picture></a>
  <a href="METHOD.md#residents-outside-private-households"><picture><source media="(max-width: 600px)" srcset="assets/readme/card-homes-phone.svg"><img src="assets/readme/card-homes.svg" alt="Residents of homes: people in homes and dormitories of each cell."></picture></a>
  <a href="#fit-of-a-table"><picture><source media="(max-width: 600px)" srcset="assets/readme/card-fit-phone.svg"><img src="assets/readme/card-fit.svg" alt="Iterative fitting: rows and columns scaled until all sums agree."></picture></a>
  <a href="METHOD.md#weight-of-the-published-numbers"><picture><source media="(max-width: 600px)" srcset="assets/readme/card-weight-phone.svg"><img src="assets/readme/card-weight.svg" alt="Weight by size: in most tables, larger cells count more."></picture></a>
  <a href="METHOD.md#single-ages-ages-stage"><picture><source media="(max-width: 600px)" srcset="assets/readme/card-ages-phone.svg"><img src="assets/readme/card-ages.svg" alt="Single ages: two age tables give the ages 0 to 100."></picture></a>
  <a href="METHOD.md#age-by-sex-gender-stage"><picture><source media="(max-width: 600px)" srcset="assets/readme/card-sexes-phone.svg"><img src="assets/readme/card-sexes.svg" alt="Men and women: male share of each age in the municipality."></picture></a>
  <a href="METHOD.md#two-level-topics"><picture><source media="(max-width: 600px)" srcset="assets/readme/card-origin-phone.svg"><img src="assets/readme/card-origin.svg" alt="Country of birth: Germany and abroad first, then the groups abroad."></picture></a>
  <a href="METHOD.md#shared-household-groups"><picture><source media="(max-width: 600px)" srcset="assets/readme/card-linked-phone.svg"><img src="assets/readme/card-linked.svg" alt="Shared household groups have consistent counts across tables."></picture></a>
  <a href="#a-second-count-of-the-ages"><picture><source media="(max-width: 600px)" srcset="assets/readme/card-second-phone.svg"><img src="assets/readme/card-second.svg" alt="Second count: ages corrected with a second age table."></picture></a>
  <a href="#fitting-household-sizes-to-the-population"><picture><source media="(max-width: 600px)" srcset="assets/readme/card-local-phone.svg"><img src="assets/readme/card-local.svg" alt="Fit household sizes while keeping population and household totals fixed."></picture></a>
  <a href="#balancing-categories-within-a-cell"><picture><source media="(max-width: 600px)" srcset="assets/readme/card-totals-phone.svg"><img src="assets/readme/card-totals.svg" alt="Category balance: balance categories within each cell."></picture></a>
  <a href="RESULTS.md#checks"><picture><source media="(max-width: 600px)" srcset="assets/readme/card-checks-phone.svg"><img src="assets/readme/card-checks.svg" alt="Checks: sums, shares and gaps of the finished tables."></picture></a>
</p>

### Regression against the census noise

A fit of the tables enforces their sums, but it cannot recognize whether a published number of a cell is itself wrong. For data protection, the
census shifts the numbers by a small random amount, which changes the age structure of a cell with few residents considerably.
Therefore, cleancensus estimates the ages and the households of each 100 m cell before they are fitted. In the configuration and
in the file names, this step is called denoising.

The estimate makes use of the fact that all tables of a cell describe the same people. For example, many widowed residents and
many residents from 65 years on indicate that more residents are 80 and older than a small published number suggests. Such
relations are learned by regression from the census tables themselves.

<p align="center">
  <picture>
    <source media="(max-width: 600px)" srcset="assets/readme/regression-phone.svg">
    <img src="assets/readme/regression.svg" width="100%" alt="Animated circle with the 132 census numbers of a cell with 91 residents, grouped by ages, status and origin, households, families, buildings, dwellings and averages. For each of 21 ages and households, light runs from the numbers with the strongest influence to the center and on to a list with the published number and the estimate, for example 7 and 9.4 residents under 10 years.">
  </picture>
  <br><b>Figure 5.</b> Estimated ages and households of a cell with 91 residents.
</p>

Figure 5 shows the calculation for a cell that was not used for learning. The circle consists of 132 numbers from its census
tables, of which 43 are not published and count as 0. A bar that points outward marks a number above the value that the
surroundings suggest, and a bar that points inward marks a number below it. For each of the 21 estimated numbers, light runs from
the numbers with the strongest influence to the center and from there to the list. For example, the census publishes 7 residents
under 10 years, and the estimate is 9.4.

The calculation consists of three steps ([equations](METHOD.md#estimate-of-a-cell)):

1. **Expected number:** The shares in the square kilometer of the cell and in the adjacent squares are applied to its residents.
2. **Regression:** The deviations of all other numbers from their expected values show how the cell differs from its surroundings.
   From these deviations, a ridge regression predicts the number. There is one regression for each of the 21 numbers and each of 11
   sizes of the cells, i.e. 231 in total, and they are learned from the cells of about 9 % of all square kilometers in Germany.
3. **Combination:** The prediction is combined with the published number, and the more reliable of the two receives the higher weight.

<p align="center">
  <picture>
    <source media="(max-width: 600px)" srcset="assets/readme/mean-age-phone.svg">
    <img src="assets/readme/mean-age.svg" width="100%" alt="Animated distribution of the residents of Germany by the error of the mean age in their cell, with one light per 100,000 residents. With the regression, the lights move from both sides toward the exact value, and the average error decreases from 2.41 to 1.64 years.">
  </picture>
  <br><b>Figure 6.</b> Residents of Germany by the error of the mean age in their cell, without and with the regression.
</p>

The mean age of the residents allows a check of the result, since the census publishes it for each cell and the calculation does
not use it. In Figure 6, each light represents 100,000 residents and is placed at the error of the mean age in their cell. Without
the regression, the error amounts to 2.41 years on average. With the regression, it decreases to 1.64 years, i.e. by 32 %. It
decreases in each of the 400 districts of Germany.

This improvement applies to the average and not to every cell. For 66 % of the residents, the mean age of their cell moves closer
to the published value, and for the others, it moves away from it. The check only covers the ages. The number of households follows
a rule of its own, since the regression alone would move households from large to small cells ([method](METHOD.md#household-total)).

The regression is part of every run from the raw data. With `enabled = false` in the section
[`[denoise]`](CONFIG.md#denoise), the files are computed without it. The noise model and further results are described in the
[method description](METHOD.md#7-denoising-of-the-100-m-cells-denoise).

### Fit of a table

<p align="center">
  <picture>
    <source media="(max-width: 600px)" srcset="assets/readme/trust-phone.svg">
    <img src="assets/readme/trust.svg" width="100%" alt="Line chart of the weight that the numbers of a cell have in its fit. In most tables the weight rises from 40 % to 100 % at five cases per category. For dwellings and buildings by type and for owners and renters it is close to 100 % in every cell.">
  </picture>
  <br><b>Figure 7.</b> Weight of the numbers of a cell depending on the size of the cell.
</p>

The numbers of a small cell consist largely of census noise. Therefore, the fit blends the numbers of each cell with the pattern
of its square, and the weight of the cell increases with its size (Figure 7). In most tables, the numbers of the cell count in
full from five cases per category. Dwellings and buildings by type count almost in full in every cell, since building types
cluster and the average of a square says little about a single cell. The same holds for owners and renters, since the owners expected
for each cell already contain what the perturbation hides, and for the cells whose households are estimated from their residents.

Subsequently, iterative proportional fitting adjusts the cells of a square until they match both the total of each cell and the
sums of the square. Figure 8 shows the steps for the households of a small square. The columns are scaled to the sums of the square
and the rows to the totals of the cells in turn. Although each scaling disturbs the other sums again, the largest gap decreases from
2.2 households after the blend to 0.1 after two rounds, and further rounds remove the rest.

<p align="center">
  <picture>
    <source media="(max-width: 600px)" srcset="assets/readme/ipf-phone.svg">
    <img src="assets/readme/ipf.svg" width="100%" alt="Animated table with three cells and three types of households. The published numbers miss the sums by up to 3.3 households. After the blend with the pattern of the square, the largest gap is 2.2. Scaling the columns and the rows in turn reduces it to 1.2, 0.5, 0.3 and 0.1, until all sums agree.">
  </picture>
  <br><b>Figure 8.</b> Fit of the households with and without seniors in a square whose households live in three cells.
</p>

### A second count of the ages

The fit uses the ten-year groups and five broad age classes of a cell. The census publishes the same residents once more in eleven
other age groups, for example under 3, or from 67 to 74. In a small cell, this table is mostly noise and would spoil the fit. It
therefore enters afterwards, as a second measurement: the ages move toward its numbers, but only as far as the noise of both tables
allows ([equations](METHOD.md#second-measurement-of-the-cell-ages)).

<p align="center">
  <picture>
    <source media="(max-width: 600px)" srcset="assets/readme/second-count-phone.svg">
    <img src="assets/readme/second-count.svg" width="100%" alt="Animated ages of an invented cell with 59 residents. The ten-year groups count 13 children under 10. The second table counts 8 of them under 3 and 4 from 3 to 5. Group by group, the estimated ages follow the second table: under 3 from 4.0 to 6.5, from 6 to 9 from 5.1 to 2.1. In Germany, the error of the mean age falls from 1.45 to 1.38 years.">
  </picture>
  <br><b>Figure 9.</b> Ages of an invented cell before and after the second count, and the gain in Germany.
</p>

Figure 9 shows a new housing area. The ten-year groups count 13 children under 10, but not whether they are babies or pupils. The
second table counts 8 children under 3. The estimate for this group rises from 4.0 to 6.5, and no resident is added or lost.

In Germany, the error of the mean age falls from 1.45 to 1.38 years, i.e. by 5.2 %. It falls in cells of every size and in
[every federal state](RESULTS.md#does-every-federal-state-gain). The published mean age is no input of any step, so that it can judge the result. The
value differs from Figure 6, since it is measured on the finished file and without cells that contain homes.

### Fitting household sizes to the population

A cell with two four-person households needs at least eight residents. If six people live there in private households, the cell is
short by two. More residents in another cell cannot cancel that. The open class of six or more counts as six.

In this step, cells exchange household sizes within **one municipality and one 1 km square at a time**. Every cell keeps its
residents and its number of households, and the area keeps its number of households of each size.

<p align="center">
  <picture>
    <source media="(max-width: 600px)" srcset="assets/readme/household-mix-phone.svg">
    <img src="assets/readme/household-mix.svg" width="100%" alt="Animated example of two invented cells, computed with the solver. Cell A has 29 residents, but its published households need 38. Estimates move away from the published numbers like weights on springs until the households of cell A need 32.9 residents. The step ends after three quarters of the way to the full solution.">
  </picture>
  <br><b>Figure 10.</b> Two invented cells exchange household sizes. The springs show how the published numbers hold the estimates.
</p>

Cell A in Figure 10 has 29 residents, but its households need 38, and cell B has room. Three rules limit the exchange:

1. **Published numbers hold.** Every published number of households by size holds its estimate near itself. No estimate ends more
   than four households away, the largest shift of the [noise model](METHOD.md#noise-model), unless the base grid was already
   farther away. The part of a distance above two households counts four times.
2. **Small gaps are accepted.** Up to 1.41 missing residents per cell can come from the noise of a single number. The step only
   reduces what is missing beyond that.
3. **Three quarters of the way.** The solver removes at least 90 % of the shortfall that can be removed beyond this tolerance. The
   grid goes three quarters of the way to this solution. In the example, the shortfall falls from 9 to 3.9 instead of 2.2.

<p align="center">
  <picture>
    <source media="(max-width: 600px)" srcset="assets/readme/strength-phone.svg">
    <img src="assets/readme/strength.svg" width="100%" alt="Two animated curves over the length of the step for 2,444,349 cells. The part of the differences in the mean age that the household sizes explain rises from 31.4 % to 33.5 % at half the way, is 32.9 % at three quarters and falls to 31.5 % at the full way. The missing residents beyond the census noise fall from 100 % to 43 % at three quarters and 24 % at the full way. The limit is 45 %.">
  </picture>
  <br><b>Figure 11.</b> Fit of the household sizes to the ages and remaining shortfall, by the length of the step.
</p>

**Why not the whole way?** Families are younger than single seniors. Good household sizes should therefore explain a part of the
differences in the mean age between the cells of a square, and no step uses the published mean age.
Figure 11 shows this part. It is largest at half the way and falls back almost to the start at the full way: the solver would then
trade good sizes for small shortfalls. At three quarters, the sizes still explain more than at the start, and the remaining
shortfall is below the limit of 45 %. We chose this length with the figures of the Braunschweig region. The curves cover the rest of
Germany and were computed afterwards.

<details>
<summary><b>Which constraints apply to the household fit?</b></summary>

- **Boundaries.** An exchange cannot cross either the municipal boundary or the edge of a 1 km square. The fit uses municipal boundaries as of 1 January 2022. Cells without a municipal key keep their values.
- **Four linked tables.** Household size, living arrangement, family type and senior status share the same cell total. Singles, couples, single parents and other groups keep their shared counts consistent wherever the same groups occur.
- **Residents of homes.** People estimated to live [outside private households](METHOD.md#residents-outside-private-households) are no room for households. The two age limits still count all residents.
- **Age and size.** A mixed-age household needs at least one resident under 65 and one aged 65 or older. A couple with children needs at least three people. The fit cannot make existing conflicts with these limits worse.
- **Dashes.** A dash in a published row counts as 0 when distances are compared, but it sets no limit, since it can also stand for a small number. A cell without published households holds nothing.
- **Published households stay.** A household count that the census publishes above zero keeps at least the smaller of its initial estimate and one household. This holds in all four tables. A class can still shrink to one household.
- **Order of decisions.** First meet the 90 % target. Then avoid a larger distance to the published numbers wherever feasible. Finally choose a feasible solution with the smallest total absolute change across all 21 categories.

</details>

The gain lies in the agreement with the residents and the ages, not in the sizes themselves. Against the published size numbers, the
distance grows by 1.5 %. If every dash counts as 0, it falls by 0.7 % ([national results](RELEASES.md#household-estimates)).

### Balancing categories within a cell

**Germany.** The national fit checks seven independent tables in 211,444 comparable 1 km squares.
For dwellings by heating fuel, 43 squares needed a final adjustment. It changed 1,289 cells.
Every checked square then met the tolerance for this table.

<picture><source media="(max-width: 600px)" srcset="assets/readme/fuel-transfer-phone.svg"><img src="assets/readme/fuel-transfer.svg" width="100%" alt="One square in Bochum contains 55 recorded 100 m cells. A shift of 3.86 dwelling equivalents across fuels keeps every cell total fixed. In Germany 43 of 211,444 checked squares required a final heating fuel adjustment."></picture>

**One square in Bochum.** A 1 km square has 100 possible positions for 100 m cells.
The grid contains a row for each of the 55 blue positions shown above. The other 45 positions have no row in this square.
A missing row alone does not establish that the position is empty.

The published 100 m entries in this square add up to **221** electrically heated dwellings.
The first fit gives **221.59** and the fitted 1 km target is **217.73**.
The animation shows just the last step. Across the 55 cells, estimates for electricity fall by **3.86** dwelling equivalents.
Gas gains **3.67** and the other fuels gain **0.19**. Every adjustment stays within a cell and preserves its dwelling count.

<details>
<summary><b>Which categories can be balanced this way?</b></summary>

The seven tables cover marital status, building type, heating systems of buildings, and dwellings by fuel, number of rooms, floor area and building type.
If a category falls outside tolerance, the fit removes the excess in proportion to each cell’s share of it.
Within the same cell it distributes that amount in proportion to the shortages across the square.
Categories absent from the fitted square stay at zero. The 1 km targets stay fixed.

The four household tables share groups and age constraints. The country-of-birth table contains subtotals.
These five tables require their own rules. A transfer within just one of them could break another constraint.

</details>

The [method description](METHOD.md) contains the equations and the treatment of special cases, and the scientific background
is given in the [paper](https://doi.org/10.1016/j.procs.2026.04.122).

### Topics

The base topics are part of every output file, whereas the additional topics are selected in the configuration. Topics with
different units cannot be compared with each other. This also holds for the two groups of dwelling tables, which have different
totals.

| Unit | Published 10 km totals, millions | Base topics | Additional topics |
|---|---:|---|---|
| Persons | 82.71 | marital status, country of birth | German or foreign citizenship, groups of citizenships, number of citizenships, religion |
| Households | 40.24 | household size, type of household | households with seniors, households by family type |
| Families | 21.68 | – | family size, families by age of the children |
| Buildings | 19.96 | heating system | building type, dwellings per building, year of construction, heating fuel |
| Dwellings by rooms and floor area | 41.81 | number of rooms, floor area | – |
| Dwellings by building type and heating | 43.11 | heating fuel | building type, heating system |

CleanCensus 2022 holds twelve of these 22 topics: the eight base topics, the building type of buildings and of dwellings, households with seniors, and
households by family type. `config_full.toml` builds all 22, without the national household step.

The column names and categories of all topics are listed in [`docs/DATA.md`](DATA.md#produced-columns). Further columns
contain the single ages by sex, ten-year age groups, the owners and renters, the vacant dwellings, the residents outside private
households, the municipality and the RegioStaR classes of each cell.

<details>
<summary><b>Stages in detail</b></summary>
<br>

<picture>
  <source media="(max-width: 600px)" srcset="assets/readme/pipeline-phone.svg">
  <img src="assets/readme/pipeline.svg" width="100%" alt="The stages of both runs as dots, connected by their dependencies. The first run has one lane for the 1 km squares and one for the 100 m cells. The second run has three final steps: second count, household mix and category balance. A check ends each run.">
</picture>

The upper part is the first run, which builds the base grids. One lane contains the stages for the 1 km squares and the other one
those for the 100 m cells. The lines show which stages depend on one another. Stages that do not depend on each other run at the
same time. The violet rings mark the stages that use the numbers corrected by the regression. The lower part is the second run with
its three final steps.

**Need a later year?** [Estimate a year-end grid](regional-estimates.md) from the finished census. This optional step writes separate files.

| Stage | Task |
|---|---|
| `merge` | Downloads the grid tables and joins them to one table each for 10 km, 1 km and 100 m |
| `totals` | Unites the population totals of the tables and scales the squares and cells to the level above |
| `ages` | Splits the published age classes into the ages 0 to 100, from Germany to the 10 km squares, the 1 km squares and the 100 m cells |
| `gemeinde` | Assigns each cell to a municipality of the boundaries of 1 January 2022 |
| `gender` | Divides each age into men and women with the shares of the municipality |
| `topics8` | Harmonizes the eight base topics |
| `aggs` | Sums the single ages to ten-year groups, also by sex |
| `regiostar` | Adds the RegioStaR classes of the municipality |
| `extend` | Harmonizes the additional topics |
| `tenure` | Derives owners and renters from the owner-occupancy rate |
| `vacancy` | Derives occupied and vacant dwellings from the vacancy rate |
| `sanity` | Checks the finished files and writes the reports |
| `denoise` | Estimates the ages and households of the 100 m cells from all published tables of the cell |

The stages `ages`, `topics8` and `extend` consist of one part for 1 km and one for 100 m. Together with `denoise`, this results in the 16 stages of the first run. The second run makes the three final steps in one pass over the 100 m file and ends with a check of both grids.

</details>
