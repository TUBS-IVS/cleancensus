<p align="center">
  <picture>
    <source media="(max-width: 600px)" srcset="docs/assets/readme/hero-phone.svg">
    <img src="docs/assets/readme/hero.svg" width="100%" alt="CleanCensus 2022, harmonized census grids for Germany. Animated view of Germany from the south with one column per square of 10 km. The blue part of a column shows the dwellings published in the 100 m cells, 33.9 million in total, and the orange part shows the 7.9 million dwellings restored by the harmonization.">
  </picture>
</p>

<p align="center">
  <a href="#quick-start"><kbd>&nbsp;Quick start&nbsp;</kbd></a>&nbsp;
  <a href="#national-results"><kbd>&nbsp;Results&nbsp;</kbd></a>&nbsp;
  <a href="#method"><kbd>&nbsp;Method&nbsp;</kbd></a>&nbsp;
  <a href="#checks"><kbd>&nbsp;Checks&nbsp;</kbd></a>&nbsp;
  <a href="#maps-of-the-output"><kbd>&nbsp;Maps&nbsp;</kbd></a>&nbsp;
  <a href="#data"><kbd>&nbsp;Data&nbsp;</kbd></a>&nbsp;
  <a href="#annual-estimates"><kbd>&nbsp;Annual estimates · optional&nbsp;</kbd></a>&nbsp;
  <a href="#citation"><kbd>&nbsp;Citation&nbsp;</kbd></a>
</p>

<p align="center">
  <a href="https://doi.org/10.1016/j.procs.2026.04.122"><img src="https://img.shields.io/badge/paper-10.1016%2Fj.procs.2026.04.122-orange" alt="Paper: 10.1016/j.procs.2026.04.122"></a>
  <a href="pyproject.toml"><img src="https://img.shields.io/badge/python-3.13%2B-blue" alt="Python 3.13 or newer"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-GPL--3.0-blue" alt="License: GPL-3.0"></a>
  <a href="#licenses-of-the-data"><img src="https://img.shields.io/badge/data%20license-dl--de%2Fby--2--0-blue" alt="License of the census data: dl-de/by-2-0"></a>
</p>

cleancensus harmonizes the grid tables of the German census 2022. **CleanCensus 2022** is the finished national result: one file
with 3,148,482 cells of 100 m and one with 212,758 squares of 1 km.

The published tables contradict each other, since the numbers are slightly altered for data protection and small numbers are left
out. The software removes most of these contradictions. It fits categories to the total of each cell and cells to the totals of
their square kilometer. Beforehand, a [regression](#regression-against-the-census-noise) corrects the ages and households of each
cell with the help of its other tables. CleanCensus 2022 contains 12 of the 22 [topics](#topics) that the software can harmonize,
and single years of age, age by sex, owners and renters, and vacant dwellings for each cell. The tables serve as input for
synthetic populations, for example in the transport model [eqasim-bs](https://github.com/TUBS-IVS/eqasim-bs).

> [!IMPORTANT]
> The census describes 15 May 2022. A harmonized cell contains estimates. Several spatial distributions can fit the same published totals.

<p align="center">
  <picture>
    <source media="(max-width: 600px)" srcset="docs/assets/readme/numbers-phone.svg">
    <img src="docs/assets/readme/numbers.svg" width="100%" alt="The census grid comprises 3,148,482 cells of 100 m, 212,758 squares of 1 km and 3,824 squares of 10 km. 22 census topics are harmonized.">
  </picture>
</p>

<a id="national-release"></a>
<a id="national-results"></a>

## CleanCensus 2022

Three households of four persons need twelve residents. If only six people live in the cell, two published tables contradict each
other. In **502,543 cells**, the published household sizes need over five residents more than the cell has. After the harmonization,
**31,258 cells** are left.

<p align="center">
  <picture>
    <source media="(max-width: 600px)" srcset="docs/assets/readme/contradictions-phone.svg">
    <img src="docs/assets/readme/contradictions.svg" width="100%" alt="Animated map of Germany with one light per square of 10 km. The area of a light grows with the number of cells whose households need over five residents more than the cell has. As published, these are 502,543 of 2,533,099 cells, with the brightest lights in the large cities. A line moves from west to east, and behind it 31,258 cells are left.">
  </picture>
  <br><b>Figure 1.</b> Cells whose household sizes need over five residents more than live there, published and harmonized.
</p>

**What is left has a reason.** In 88 % of the remaining cells, the households of the whole square kilometer need more residents
than it has ([counts](docs/results/cleancensus_2022/evidence.txt), section 2), so that shifts between its cells cannot close every
gap there. A part also remains because the household step ends after three quarters of the way on purpose (Figure 12). The
brightest squares belong to university cities such as Würzburg, Göttingen, Regensburg and Jena. One explanation is the definition:
the census counts people with a secondary residence in the household they live in ([quality report, p.
7](https://www.destatis.de/DE/Methoden/Qualitaet/Qualitaetsberichte/Bevoelkerung/zensus-2022.pdf?__blob=publicationFile&v=4)), but
not as residents of the place ([census act, § 3](https://www.gesetze-im-internet.de/zensg_2021/BJNR185100019.html)).

| In short | Before | CleanCensus 2022 |
|---|---:|---:|
| Households in Germany by size, by family type and by senior status | 37.55, 37.95 and 38.79 million | 40.23 million in all three tables |
| Cells short by more than five residents | 502,543 | 31,258 |
| Error of the mean age of a cell, corrected by a [second count](#a-second-count-of-the-ages) | 1.45 years | 1.38 years |
| Residents per cell in a [synthetic population](#does-it-work-in-a-synthetic-population), difference to the census | 86,477 persons | 75,781 persons |

The first two rows compare with the published tables, the other two with the base grids of the [first run](#quick-start).

The files are named `cleancensus_2022_100m.parquet` and `cleancensus_2022_1km.parquet`. Two [commands](#quick-start) build them. The
[release notes](docs/RELEASES.md) contain their digests, all results and the limits. This is the finished version for the census
date, and no further one is planned.

## Contradictions in the published tables

The statistical offices protect individual persons with the
[cell key method](https://www.destatis.de/DE/Themen/Gesellschaft-Umwelt/Bevoelkerung/Zensus2022/Datenbank/geheimhaltung-cell-key-methode.html),
which alters some of the numbers by a small amount. As a result, the categories of a table do not necessarily add up to its
total, and the sum of the cells deviates from the number of their square. In addition, the numbers 1 and 2 never appear in the
grid tables, and categories with few cases are missing altogether. The smaller the cells and the more detailed the categories,
the larger this loss becomes.

The title figure illustrates the effect for the dwellings by floor area. The table of the 10 km squares contains 41.8 million
dwellings, but only 33.9 million of them appear in the 100 m cells. The height of each column grows with the square root of its
dwellings, so that rural squares remain visible next to Berlin.

<p align="center">
  <picture>
    <source media="(max-width: 600px)" srcset="docs/assets/readme/visible-phone.svg">
    <img src="docs/assets/readme/visible.svg" width="100%" alt="One bar per census topic with the share of its cases that is published in the 100 m cells. The share ranges from 81.1 % for the floor area of dwellings and 81.4 % for families by age of the children to 99.8 % for the number of citizenships.">
  </picture>
  <br><b>Figure 2.</b> Share of each topic that is published in the 100 m cells, relative to the table of the 10 km squares.
</p>

Figure 2 compares both levels for all 22 topics. The tables of dwellings by floor area and of families by age of the children
lose almost a fifth of their cases at 100 m. In contrast, all tables of persons are nearly complete with more than 99 %.

<p align="center">
  <picture>
    <source media="(max-width: 600px)" srcset="docs/assets/readme/square-phone.svg">
    <img src="docs/assets/readme/square.svg" width="100%" alt="Two grids with the 100 m cells of one square kilometer. The published cells add up to 133 buildings, whereas the published square contains 165. The harmonized cells add up to 166.1 buildings, which equals the harmonized square; restored cells are marked in orange.">
  </picture>
  <br><b>Figure 3.</b> Buildings with 3 to 6 dwellings in the most populous square kilometer of Braunschweig before and after the
  harmonization.
</p>

The effect on a single square is shown in Figure 3 for the buildings with 3 to 6 dwellings. According to the table of the 1 km
squares, this square contains 165 such buildings, whereas its published cells only add up to 133. Cells with one or two of these
buildings never show their number. The harmonization recognizes them by their published dwellings of the same building type and
assigns the missing buildings to them. Subsequently, the cells add up to their square again. The square itself is adjusted to the
10 km table and therefore changes slightly from 165 to 166.1.

<p align="center">
  <picture>
    <source media="(max-width: 600px)" srcset="docs/assets/readme/diagonal-phone.svg">
    <img src="docs/assets/readme/diagonal.svg" width="100%" alt="Animated scatter plot for the dwellings with 120 to 129 m² around Braunschweig. Each point compares the number of a square with the sum of its 100 m cells. Only 72 of 1,062 squares equal the sum of their published cells, and most points lie below the diagonal. After the harmonization, all points lie on the diagonal.">
  </picture>
  <br><b>Figure 4.</b> Dwellings with 120 to 129 m² in each square compared with the sum of its cells.
</p>

Figure 4 extends this comparison to a region of 50 × 50 km around Braunschweig and to the dwellings with 120 to 129 m². Of the 1,062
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
    <source media="(max-width: 600px)" srcset="docs/assets/readme/method-phone.svg">
    <img src="docs/assets/readme/method.svg" width="100%" alt="Animated stack of five grids. A plane of light takes one square kilometer from a square of 10 km and carries it through five parts. 1: the published cells have gaps and shifted numbers. 2: a circle of 132 census numbers surrounds the cells, and light from it corrects the shifted ones by regression. 3: hidden households, buildings, owners and vacancies are estimated, and homes are told apart. 4: the sums of the square fall onto the cells until both agree. 5: two cells with locked totals trade households. The main rules of the method stand next to the grids.">
  </picture>
  <br><b>Figure 5.</b> One square kilometer on its way through the method. Green locks mark what a step leaves unchanged.
</p>

Iterative proportional fitting makes the tables add up, but it cannot tell which published numbers are wrong or missing. The other
parts of the method take care of that. Figure 5 shows the main ones for one square kilometer, whose cells are invented:

1. **Published tables:** The census leaves out small numbers and shifts many of the others, so that the cells have gaps and noise.
2. **Correct the census noise:** A [regression](#regression-against-the-census-noise) uses the other numbers of a cell to correct its
   ages and households. The circle consists of the 132 numbers from Figure 6.
3. **Estimate what is hidden:** What one table leaves out can often be derived from another table of the same cell.
4. **Fit from coarse to fine:** The [fit](#fit-of-a-table) brings every table into agreement with the sums of the square.
5. **Fine-tune and check:** A [second count](#a-second-count-of-the-ages) corrects the ages, cells
   [trade household sizes](#fitting-household-sizes-to-the-population), and the categories of a cell are
   [balanced](#balancing-categories-within-a-cell). A check ends the run.

Special cases, such as the 45 cells without a square, are in the [method description](docs/METHOD.md).
Select a card to explore the corresponding method.

<p align="center">
  <a href="#regression-against-the-census-noise"><picture><source media="(max-width: 600px)" srcset="docs/assets/readme/card-noise-phone.svg"><img src="docs/assets/readme/card-noise.svg" alt="Census noise: ages and households corrected by regression."></picture></a>
  <a href="docs/METHOD.md#inhabited-cells-without-published-households"><picture><source media="(max-width: 600px)" srcset="docs/assets/readme/card-missing-phone.svg"><img src="docs/assets/readme/card-missing.svg" alt="Small cells with residents and no published household count."></picture></a>
  <a href="docs/METHOD.md#buildings-by-type"><picture><source media="(max-width: 600px)" srcset="docs/assets/readme/card-buildings-phone.svg"><img src="docs/assets/readme/card-buildings.svg" alt="Buildings by type: hidden buildings estimated from their dwellings."></picture></a>
  <a href="docs/METHOD.md#expected-owners"><picture><source media="(max-width: 600px)" srcset="docs/assets/readme/card-owners-phone.svg"><img src="docs/assets/readme/card-owners.svg" alt="Owners and renters: households divided with the owner-occupancy rate."></picture></a>
  <a href="docs/DATA.md#vacancy-columns-when-derived_vacancy--true"><picture><source media="(max-width: 600px)" srcset="docs/assets/readme/card-vacancy-phone.svg"><img src="docs/assets/readme/card-vacancy.svg" alt="Vacant dwellings: vacancy rates compared with the households."></picture></a>
  <a href="docs/METHOD.md#residents-outside-private-households"><picture><source media="(max-width: 600px)" srcset="docs/assets/readme/card-homes-phone.svg"><img src="docs/assets/readme/card-homes.svg" alt="Residents of homes: people in homes and dormitories of each cell."></picture></a>
  <a href="#fit-of-a-table"><picture><source media="(max-width: 600px)" srcset="docs/assets/readme/card-fit-phone.svg"><img src="docs/assets/readme/card-fit.svg" alt="Iterative fitting: rows and columns scaled until all sums agree."></picture></a>
  <a href="docs/METHOD.md#weight-of-the-published-numbers"><picture><source media="(max-width: 600px)" srcset="docs/assets/readme/card-weight-phone.svg"><img src="docs/assets/readme/card-weight.svg" alt="Weight by size: in most tables, larger cells count more."></picture></a>
  <a href="docs/METHOD.md#single-ages-ages-stage"><picture><source media="(max-width: 600px)" srcset="docs/assets/readme/card-ages-phone.svg"><img src="docs/assets/readme/card-ages.svg" alt="Single ages: two age tables give the ages 0 to 100."></picture></a>
  <a href="docs/METHOD.md#age-by-sex-gender-stage"><picture><source media="(max-width: 600px)" srcset="docs/assets/readme/card-sexes-phone.svg"><img src="docs/assets/readme/card-sexes.svg" alt="Men and women: male share of each age in the municipality."></picture></a>
  <a href="docs/METHOD.md#two-level-topics"><picture><source media="(max-width: 600px)" srcset="docs/assets/readme/card-origin-phone.svg"><img src="docs/assets/readme/card-origin.svg" alt="Country of birth: Germany and abroad first, then the groups abroad."></picture></a>
  <a href="docs/METHOD.md#shared-household-groups"><picture><source media="(max-width: 600px)" srcset="docs/assets/readme/card-linked-phone.svg"><img src="docs/assets/readme/card-linked.svg" alt="Shared household groups have consistent counts across tables."></picture></a>
  <a href="#a-second-count-of-the-ages"><picture><source media="(max-width: 600px)" srcset="docs/assets/readme/card-second-phone.svg"><img src="docs/assets/readme/card-second.svg" alt="Second count: ages corrected with a second age table."></picture></a>
  <a href="#fitting-household-sizes-to-the-population"><picture><source media="(max-width: 600px)" srcset="docs/assets/readme/card-local-phone.svg"><img src="docs/assets/readme/card-local.svg" alt="Fit household sizes while keeping population and household totals fixed."></picture></a>
  <a href="#balancing-categories-within-a-cell"><picture><source media="(max-width: 600px)" srcset="docs/assets/readme/card-totals-phone.svg"><img src="docs/assets/readme/card-totals.svg" alt="Category balance: balance categories within each cell."></picture></a>
  <a href="#checks"><picture><source media="(max-width: 600px)" srcset="docs/assets/readme/card-checks-phone.svg"><img src="docs/assets/readme/card-checks.svg" alt="Checks: sums, shares and gaps of the finished tables."></picture></a>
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
    <source media="(max-width: 600px)" srcset="docs/assets/readme/regression-phone.svg">
    <img src="docs/assets/readme/regression.svg" width="100%" alt="Animated circle with the 132 census numbers of a cell with 91 residents, grouped by ages, status and origin, households, families, buildings, dwellings and averages. For each of 21 ages and households, light runs from the numbers with the strongest influence to the center and on to a list with the published number and the estimate, for example 7 and 9.4 residents under 10 years.">
  </picture>
  <br><b>Figure 6.</b> Estimated ages and households of a cell with 91 residents.
</p>

Figure 6 shows the calculation for a cell that was not used for learning. The circle consists of 132 numbers from its census
tables, of which 43 are not published and count as 0. A bar that points outward marks a number above the value that the
surroundings suggest, and a bar that points inward marks a number below it. For each of the 21 estimated numbers, light runs from
the numbers with the strongest influence to the center and from there to the list. For example, the census publishes 7 residents
under 10 years, and the estimate is 9.4.

The calculation consists of three steps ([equations](docs/METHOD.md#estimate-of-a-cell)):

1. **Expected number:** The shares in the square kilometer of the cell and in the adjacent squares are applied to its residents.
2. **Regression:** The deviations of all other numbers from their expected values show how the cell differs from its surroundings.
   From these deviations, a ridge regression predicts the number. There is one regression for each of the 21 numbers and each of 11
   sizes of the cells, i.e. 231 in total, and they are learned from the cells of about 9 % of all square kilometers in Germany.
3. **Combination:** The prediction is combined with the published number, and the more reliable of the two receives the higher weight.

<p align="center">
  <picture>
    <source media="(max-width: 600px)" srcset="docs/assets/readme/mean-age-phone.svg">
    <img src="docs/assets/readme/mean-age.svg" width="100%" alt="Animated distribution of the residents of Germany by the error of the mean age in their cell, with one light per 100,000 residents. With the regression, the lights move from both sides toward the exact value, and the average error decreases from 2.41 to 1.64 years.">
  </picture>
  <br><b>Figure 7.</b> Residents of Germany by the error of the mean age in their cell, without and with the regression.
</p>

The mean age of the residents allows a check of the result, since the census publishes it for each cell and the calculation does
not use it. In Figure 7, each light represents 100,000 residents and is placed at the error of the mean age in their cell. Without
the regression, the error amounts to 2.41 years on average. With the regression, it decreases to 1.64 years, i.e. by 32 %. It
decreases in each of the 400 districts of Germany.

This improvement applies to the average and not to every cell. For 66 % of the residents, the mean age of their cell moves closer
to the published value, and for the others, it moves away from it. The check only covers the ages. The number of households follows
a rule of its own, since the regression alone would move households from large to small cells ([method](docs/METHOD.md#household-total)).

The regression is part of every run from the raw data. With `enabled = false` in the section
[`[denoise]`](docs/CONFIG.md#denoise), the files are computed without it. The noise model and further results are described in the
[method description](docs/METHOD.md#7-denoising-of-the-100-m-cells-denoise).

### Fit of a table

<p align="center">
  <picture>
    <source media="(max-width: 600px)" srcset="docs/assets/readme/trust-phone.svg">
    <img src="docs/assets/readme/trust.svg" width="100%" alt="Line chart of the weight that the numbers of a cell have in its fit. In most tables the weight rises from 40 % to 100 % at five cases per category. For dwellings and buildings by type and for owners and renters it is close to 100 % in every cell.">
  </picture>
  <br><b>Figure 8.</b> Weight of the numbers of a cell depending on the size of the cell.
</p>

The numbers of a small cell consist largely of census noise. Therefore, the fit blends the numbers of each cell with the pattern
of its square, and the weight of the cell increases with its size (Figure 8). In most tables, the numbers of the cell count in
full from five cases per category. Dwellings and buildings by type count almost in full in every cell, since building types
cluster and the average of a square says little about a single cell. The same holds for owners and renters, since the owners expected
for each cell already contain what the perturbation hides, and for the cells whose households are estimated from their residents.

Subsequently, iterative proportional fitting adjusts the cells of a square until they match both the total of each cell and the
sums of the square. Figure 9 shows the steps for the households of a small square. The columns are scaled to the sums of the square
and the rows to the totals of the cells in turn. Although each scaling disturbs the other sums again, the largest gap decreases from
2.2 households after the blend to 0.1 after two rounds, and further rounds remove the rest.

<p align="center">
  <picture>
    <source media="(max-width: 600px)" srcset="docs/assets/readme/ipf-phone.svg">
    <img src="docs/assets/readme/ipf.svg" width="100%" alt="Animated table with three cells and three types of households. The published numbers miss the sums by up to 3.3 households. After the blend with the pattern of the square, the largest gap is 2.2. Scaling the columns and the rows in turn reduces it to 1.2, 0.5, 0.3 and 0.1, until all sums agree.">
  </picture>
  <br><b>Figure 9.</b> Fit of the households with and without seniors in a square whose households live in three cells.
</p>

### A second count of the ages

The fit uses the ten-year groups and five broad age classes of a cell. The census publishes the same residents once more in eleven
other age groups, for example under 3, or from 67 to 74. In a small cell, this table is mostly noise and would spoil the fit. It
therefore enters afterwards, as a second measurement: the ages move toward its numbers, but only as far as the noise of both tables
allows ([equations](docs/METHOD.md#second-measurement-of-the-cell-ages)).

<p align="center">
  <picture>
    <source media="(max-width: 600px)" srcset="docs/assets/readme/second-count-phone.svg">
    <img src="docs/assets/readme/second-count.svg" width="100%" alt="Animated ages of an invented cell with 59 residents. The ten-year groups count 13 children under 10. The second table counts 8 of them under 3 and 4 from 3 to 5. Group by group, the estimated ages follow the second table: under 3 from 4.0 to 6.5, from 6 to 9 from 5.1 to 2.1. In Germany, the error of the mean age falls from 1.45 to 1.38 years.">
  </picture>
  <br><b>Figure 10.</b> Ages of an invented cell before and after the second count, and the gain in Germany.
</p>

Figure 10 shows a new housing area. The ten-year groups count 13 children under 10, but not whether they are babies or pupils. The
second table counts 8 children under 3. The estimate for this group rises from 4.0 to 6.5, and no resident is added or lost.

In Germany, the error of the mean age falls from 1.45 to 1.38 years, i.e. by 5.2 %. It falls in cells of every size and in
[every federal state](#does-every-federal-state-gain). The published mean age is no input of any step, so that it can judge the result. The
value differs from Figure 7, since it is measured on the finished file and without cells that contain homes.

### Fitting household sizes to the population

A cell with two four-person households needs at least eight residents. If six people live there in private households, the cell is
short by two. More residents in another cell cannot cancel that. The open class of six or more counts as six.

In this step, cells exchange household sizes within **one municipality and one 1 km square at a time**. Every cell keeps its
residents and its number of households, and the area keeps its number of households of each size.

<p align="center">
  <picture>
    <source media="(max-width: 600px)" srcset="docs/assets/readme/household-mix-phone.svg">
    <img src="docs/assets/readme/household-mix.svg" width="100%" alt="Animated example of two invented cells, computed with the solver. Cell A has 29 residents, but its published households need 38. Estimates move away from the published numbers like weights on springs until the households of cell A need 32.9 residents. The step ends after three quarters of the way to the full solution.">
  </picture>
  <br><b>Figure 11.</b> Two invented cells exchange household sizes. The springs show how the published numbers hold the estimates.
</p>

Cell A in Figure 11 has 29 residents, but its households need 38, and cell B has room. Three rules limit the exchange:

1. **Published numbers hold.** Every published number of households by size holds its estimate near itself. No estimate ends more
   than four households away, the largest shift of the [noise model](docs/METHOD.md#noise-model), unless the base grid was already
   farther away. The part of a distance above two households counts four times.
2. **Small gaps are accepted.** Up to 1.41 missing residents per cell can come from the noise of a single number. The step only
   reduces what is missing beyond that.
3. **Three quarters of the way.** The solver removes at least 90 % of the shortfall that can be removed beyond this tolerance. The
   grid goes three quarters of the way to this solution. In the example, the shortfall falls from 9 to 3.9 instead of 2.2.

<p align="center">
  <picture>
    <source media="(max-width: 600px)" srcset="docs/assets/readme/strength-phone.svg">
    <img src="docs/assets/readme/strength.svg" width="100%" alt="Two animated curves over the length of the step for 2,444,349 cells. The part of the differences in the mean age that the household sizes explain rises from 31.4 % to 33.5 % at half the way, is 32.9 % at three quarters and falls to 31.5 % at the full way. The missing residents beyond the census noise fall from 100 % to 43 % at three quarters and 24 % at the full way. The limit is 45 %.">
  </picture>
  <br><b>Figure 12.</b> Fit of the household sizes to the ages and remaining shortfall, by the length of the step.
</p>

**Why not the whole way?** Families are younger than single seniors. Good household sizes should therefore explain a part of the
differences in the mean age between the cells of a square, and no step uses the published mean age.
Figure 12 shows this part. It is largest at half the way and falls back almost to the start at the full way: the solver would then
trade good sizes for small shortfalls. At three quarters, the sizes still explain more than at the start, and the remaining
shortfall is below the limit of 45 %. We chose this length with the figures of the Braunschweig region. The curves cover the rest of
Germany and were computed afterwards.

<details>
<summary><b>Which constraints apply to the household fit?</b></summary>

- **Boundaries.** An exchange cannot cross either the municipal boundary or the edge of a 1 km square. The fit uses municipal boundaries as of 1 January 2022. Cells without a municipal key keep their values.
- **Four linked tables.** Household size, living arrangement, family type and senior status share the same cell total. Singles, couples, single parents and other groups keep their shared counts consistent wherever the same groups occur.
- **Residents of homes.** People estimated to live [outside private households](docs/METHOD.md#residents-outside-private-households) are no room for households. The two age limits still count all residents.
- **Age and size.** A mixed-age household needs at least one resident under 65 and one aged 65 or older. A couple with children needs at least three people. The fit cannot make existing conflicts with these limits worse.
- **Dashes.** A dash in a published row counts as 0 when distances are compared, but it sets no limit, since it can also stand for a small number. A cell without published households holds nothing.
- **Published households stay.** A household count that the census publishes above zero keeps at least the smaller of its initial estimate and one household. This holds in all four tables. A class can still shrink to one household.
- **Order of decisions.** First meet the 90 % target. Then avoid a larger distance to the published numbers wherever feasible. Finally choose a feasible solution with the smallest total absolute change across all 21 categories.

</details>

The gain lies in the agreement with the residents and the ages, not in the sizes themselves. Against the published size numbers, the
distance grows by 1.5 %. If every dash counts as 0, it falls by 0.7 % ([national results](docs/RELEASES.md#household-estimates)).

### Balancing categories within a cell

**Germany.** The national fit checks seven independent tables in 211,444 comparable 1 km squares.
For dwellings by heating fuel, 43 squares needed a final adjustment. It changed 1,289 cells.
Every checked square then met the tolerance for this table.

<picture><source media="(max-width: 600px)" srcset="docs/assets/readme/fuel-transfer-phone.svg"><img src="docs/assets/readme/fuel-transfer.svg" width="100%" alt="One square in Bochum contains 55 recorded 100 m cells. A shift of 3.86 dwelling equivalents across fuels keeps every cell total fixed. In Germany 43 of 211,444 checked squares required a final heating fuel adjustment."></picture>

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

The [method description](docs/METHOD.md) contains the equations and the treatment of special cases, and the scientific background
is given in the [paper](#citation).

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

The column names and categories of all topics are listed in [`docs/DATA.md`](docs/DATA.md#produced-columns). Further columns
contain the single ages by sex, ten-year age groups, the owners and renters, the vacant dwellings, the residents outside private
households, the municipality and the RegioStaR classes of each cell.

<details>
<summary><b>Stages in detail</b></summary>
<br>

<picture>
  <source media="(max-width: 600px)" srcset="docs/assets/readme/pipeline-phone.svg">
  <img src="docs/assets/readme/pipeline.svg" width="100%" alt="The stages of both runs as dots, connected by their dependencies. The first run has one lane for the 1 km squares and one for the 100 m cells. The second run has three final steps: second count, household mix and category balance. A check ends each run.">
</picture>

The upper part is the first run, which builds the base grids. One lane contains the stages for the 1 km squares and the other one
those for the 100 m cells. The lines show which stages depend on one another. Stages that do not depend on each other run at the
same time. The violet rings mark the stages that use the numbers corrected by the regression. The lower part is the second run with
its three final steps.

**Need a later year?** [Estimate a year-end grid](#annual-estimates) from the finished census. This optional step writes separate files.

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

## Corrected values

The census publishes both totals and breakdowns. Adding the visible entries of a breakdown often gives a smaller number.
For example, the floor area classes account for 33.89 million dwellings in the published 100 m cells.
The harmonized cells account for 41.80 million dwellings in both the floor area and room tables.

<picture><source media="(max-width: 600px)" srcset="docs/assets/readme/corrections-phone.svg"><img src="docs/assets/readme/corrections.svg" width="100%" alt="Six pairs of published and harmonized totals in millions for the same 100 m grid."></picture>

<p align="center"><b>Figure 13.</b> Published and harmonized sums of 100 m categories across Germany. Each pair has its own scale.</p>

The blue bars count entries visible in the published categories. The orange bars sum the estimates for those same categories.
A missing entry does not imply that a dwelling or household was absent. The harmonization uses information from other tables and larger squares.

### How much is visible in small cells?

The census reports **three households** in each of 459,011 cells. Adding the six published size classes gives just **1.44 households per cell** on average.
The harmonized classes add up to **2.90**. Both the categories and the original total can be affected by statistical disclosure control.

<picture><source media="(max-width: 600px)" srcset="docs/assets/readme/small-cells-phone.svg"><img src="docs/assets/readme/small-cells.svg" width="100%" alt="Visible and estimated household size counts in each group as shares of the same published household totals."></picture>

<p align="center"><b>Figure 14.</b> Household size classes relative to the published total, grouped by the published number of households.</p>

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

### Limits

- **Single cells:** The true numbers of a cell are unknown. The estimates are therefore suited for models and for areas of
  several cells, but not for statements on a single small cell.
- **Cells without a household count:** Every cell of a group of such cells receives the same expected value, which is no estimate
  of its true households. Above 20 residents, the cells are probably homes and receive no households
  ([method](docs/METHOD.md#inhabited-cells-without-published-households)).
- **Homes:** The column `Pers_ausserhalb_HH_100m-Gitter` is an estimate. Homes with fewer than 6 persons in cells that also have
  households stay invisible ([method](docs/METHOD.md#residents-outside-private-households)).
- **Households beyond the dwelling table:** Some cells contain clearly more households than dwellings. The additional households
  count as renters, since no table contains their tenure
  ([method](docs/METHOD.md#households-beyond-the-rooms-table)).
- **Residents between the levels:** For some inhabited squares, the census publishes no cell at all. Their 2,749 residents are
  missing at 100 m ([method](docs/METHOD.md#people-that-do-not-fit-between-the-levels)).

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
totals are [estimated](docs/METHOD.md#3-trust-blended-downscaling-downscale_topic). The second run also compares
the [consistency report](docs/DATA.md#consistency-report) with the one of the base grids before it accepts the files. A separate report lists
[contradictions between persons and household sizes](docs/DATA.md#contradictions-between-persons-and-household-sizes).

### Can the listed households fit in the cell?

Even a partial table can reveal a contradiction. In this example the two published size classes alone
require 15 people. The other classes are unknown. Counting the 6+ class at six gives a lower bound.

<picture>
  <source media="(max-width: 600px)" srcset="docs/assets/readme/household-bound-phone.svg">
  <img src="docs/assets/readme/household-bound.svg" width="100%" alt="Illustrative cell with three two-person and three three-person households. The 15 people they need exceed the 14 residents listed.">
</picture>

For a like-for-like comparison, we use the same **2,533,099 cells** with positive published counts of residents and households.
We count the minimum number of residents required by the six household size classes, counting six for the open class of six or more.
We compare the published classes with the published population. The fitted classes are compared with the fitted residents
in private households, since residents of homes belong to no household.

<picture><source media="(max-width: 600px)" srcset="docs/assets/readme/household-gain-phone.svg"><img src="docs/assets/readme/household-gain.svg" width="100%" alt="In 2,533,099 comparable cells, the share short by more than five people is 19.84% in the published data and 1.23% after harmonization."></picture>

The published breakdown can omit households, so the blue bars show only conflicts visible in the published data.
Cells short by more than five people also count towards the threshold of more than two. The percentages describe contradictions between
tables. They do not measure how many residents were missed or how accurately individual households were located.

**Smaller gaps do not become rarer.** Up to 1.41 missing residents per cell can come from the census noise of a single number, and the
harmonization accepts them. Above one person, it therefore has more short cells than the published tables, 933,368 instead of 871,793
([all thresholds](docs/results/cleancensus_2022/evidence.txt), section 1).

Across **all 3,148,482 cells**, including those without a positive published total, the fitted figures imply a shortfall above five people in **39,033 cells**.

The optional [household audit](tools/check_household_feasibility.py) compares published counts,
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
    <source media="(max-width: 600px)" srcset="docs/assets/readme/states-phone.svg">
    <img src="docs/assets/readme/states.svg" width="100%" alt="Animated map of the 16 federal states, which light up one after another together with their row in a table. The share of cells short by more than five residents falls from between 15.4 and 25.4 % as published to between 0.6 and 2.1 %. The error of the mean age falls in every state, by 4.9 to 6.5 %.">
  </picture>
  <br><b>Figure 15.</b> Results by federal state. The error of the mean age shows the effect of the second count.
</p>

Every state gains in both measures of Figure 15. One figure does not improve everywhere: in Hamburg, the household sizes explain the
mean age slightly less than in the base grids, 28.2 instead of 28.7 %. They explain more in the other 15 states
([all values](docs/results/cleancensus_2022/evidence.txt), section 5).

### Does it work in a synthetic population?

The grids are made for synthetic populations. We therefore built the same population twice, from the base grids and from
CleanCensus 2022, for the 1.1 million people of Greater Braunschweig. PopulationSim selects survey households so that they match the
cells, and every household receives a home. Ten conditions had been written down before the run. All of them hold
([run record](https://github.com/TUBS-IVS/eqasim-bs/blob/4029b42e6ae3f01821cdb2f51b080f7af2f3716f/docs/runs/popsim-cell-file-2022-100pct-2026-12-31.yml)).

<p align="center">
  <picture>
    <source media="(max-width: 600px)" srcset="docs/assets/readme/population-phone.svg">
    <img src="docs/assets/readme/population.svg" width="100%" alt="Animated list of ten conditions that were fixed before the run and are ticked off one after another. Three bars show the error against the census: residents per cell from 86,477 to 75,781 persons, 12.4 % less, persons per household from 4.16 to 3.61 %, 13.3 % less, and the mean age of a cell from 2.51 to 2.46 years, 1.7 % less.">
  </picture>
  <br><b>Figure 16.</b> Test of the finished grid with a synthetic population of 1,129,427 people.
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

### Germany in cells of 100 m

![Two maps of Germany at 100 m: population density and share of households that own their home](docs/assets/hero_grids.png)

<p align="center"><b>Figure 17.</b> Population density and home ownership in Germany.</p>

44 % of all households own their home.

### Braunschweig region

<table>
  <tr>
    <td width="50%"><img src="docs/assets/gallery/01_male_share.png" width="100%" alt="Map of the share of men among all residents"></td>
    <td width="50%"><img src="docs/assets/gallery/02_senior_only_households.png" width="100%" alt="Map of the share of households in which everybody is 65 or older"></td>
  </tr>
  <tr>
    <td width="50%"><img src="docs/assets/gallery/03_multifamily_dwellings.png" width="100%" alt="Map of the share of dwellings in buildings with 3 or more dwellings"></td>
    <td width="50%"><img src="docs/assets/gallery/04_home_ownership.png" width="100%" alt="Map of the share of households that own their home"></td>
  </tr>
  <tr>
    <td width="50%"><img src="docs/assets/gallery/05_vacancy_rate.png" width="100%" alt="Map of the share of vacant dwellings"></td>
    <td width="50%"><img src="docs/assets/gallery/06_mean_household_size.png" width="100%" alt="Map of the average number of persons per household"></td>
  </tr>
</table>

<p align="center"><b>Figure 18.</b> Six attributes of the 100 m cells in a window of 50 × 50 km around Braunschweig.</p>

The frame marks the extent of the city of Braunschweig, and the scale bar corresponds to 10 km. The vacancy map shows the
published rates of the cells, and cells without a rate remain empty. Other regions are drawn with
`uv run python tools/make_attribute_gallery.py --window-ars <district key>`.

The share of men is only a rough estimate in small municipalities
([deviation from the official table](docs/METHOD.md#age-by-sex-gender-stage)).

### Germany in squares of 5 km

![Two maps of Germany in squares of 5 km: vacant dwellings and average household size](docs/assets/gallery/attribute_gallery_macro.png)

<p align="center"><b>Figure 19.</b> Vacant dwellings and average household size in Germany.</p>

4.3 % of all dwellings are vacant. Vacancy is higher in the east of Germany (6.2 % including Berlin) than in the west
(3.8 %). The largest households are found in the northwest and in rural Bavaria, and the smallest ones in the large cities, on the
coast and in the east. Further attributes are selected with `--macro-attrs`, as described in the help of
`tools/make_attribute_gallery.py`.

## Quick start

```bash
git clone https://github.com/TUBS-IVS/cleancensus.git
cd cleancensus
uv sync                                                          # Python 3.13 and all packages
bash tools/download_raw_data.sh                                  # census archives, municipal boundaries, RegioStaR
```

Export [GENESIS table 1000A-2027 at the municipal level](#getting-the-data) and put the CSV in `data/raw/genesis/`.
Then verify the downloaded archives, municipal boundaries, RegioStaR workbook and CSV.

```bash
uv run python tools/verify_raw_data.py
```

Two runs build CleanCensus 2022. The first one makes the base grids, the second one adds the three final steps and checks both files:

```bash
uv run cleancensus --config config_base_grids.toml           # about two hours
uv run cleancensus --config config_cleancensus_2022.toml     # about 47 minutes
```

`--dry-run` shows the plan without computing anything. Keep the base grids, their reports and the original Destatis archives for the
second run ([details](docs/CONFIG.md#national-build)).

1. **Installation:** The environment is managed with [uv](https://docs.astral.sh/uv/getting-started/installation/).
2. **Data:** All input data are openly available. One table has to be exported by hand from the census database before the first
   run (see [Getting the data](#getting-the-data), no. 5), and the 480 grid files are downloaded by the first stage.
3. **Configuration.** Each TOML file selects one profile. The two national runs need matching settings
   ([configuration guide](docs/CONFIG.md)). The full catalog is available separately.

| File | Content |
|---|---|
| [`config_cleancensus_2022.toml`](config_cleancensus_2022.toml) | **CleanCensus 2022**, built on the finished base grids |
| [`config_base_grids.toml`](config_base_grids.toml) | Base grids, the first of the two national runs |
| `config_mid_controls.toml` | National fit without the [regression against census noise](#regression-against-the-census-noise) |
| `config_full.toml` | All 22 topics with independent category balancing, without the national household adjustment |
| `config_demo.toml` | Braunschweig subset using national intermediates from e.g. `config_full.toml` |
| `config.example.toml` | Template for [prepared input files](#prepared-input-files) |

### Run time and memory

The second national run took 47 minutes with 12 processes on a 64-core Linux server that was also used by other jobs: 40 minutes for
the ages, households and residuals and 6 minutes for the checks. The first run, which builds the base grids, took about two hours
under the same conditions.

About 1.5 GB of raw data are downloaded once, and the intermediate files of a national run take up about 35 GB.

By default, the stages use all available processor cores except two. `CLEANCENSUS_MAX_WORKERS=N` sets the number of worker
processes per stage. Since several stages can run at the same time, the total number can be higher. The results do not depend on
the number of processes.

### Repeated and interrupted runs

Keep the output of each completed step. Use `--force` only to replace the selected target.
After an interruption, the second national run reuses the finished blocks of the household step.

In the raw-data pipeline, finished stages are skipped. For caches created before the final category
correction, follow the [upgrade instructions](docs/CONFIG.md#national-build).
`--from <stage>` skips the stages
before the given one, and `--force` computes finished stages again. Before the first stage starts, the pipeline compares the
settings stored in existing files with the configuration. It refuses to build on files with other settings and names the command
that computes them again. All settings and options are described in [`docs/CONFIG.md`](docs/CONFIG.md).

## Output files

The files are written to `data/outputs/`. The [file digests](docs/RELEASES.md#identifying-the-release) identify the checked national
files.

| CleanCensus 2022 | Content |
|---|---|
| `cleancensus_2022_100m.parquet` | 3,148,482 cells of 100 m with 579 columns (12.8 GB) |
| `cleancensus_2022_1km.parquet` | 212,758 squares of 1 km (0.4 GB) |
| `cleancensus_2022_consistency.csv` | Accounting rules and the number of cells that violate them |
| `cleancensus_2022_conflicts.parquet` | Cells whose residents do not fit their households by size |
| `cleancensus_2022_manifest.json` | Configuration, version, run times and file sizes |
| `cleancensus_2022_denoise_model.npz`, `cleancensus_2022_denoise_report.json` | Learned regressions and their report |

Every other profile puts its `version_tag` into the names, for example `zensus2022_grid_100m_de_<tag>.parquet` and
`consistency_<tag>.csv` ([all names](docs/DATA.md#file-names)).

A run for selected districts writes the 100 m file and the reports with the suffix `_SUBSET`. The columns are described in
[`docs/DATA.md`](docs/DATA.md).

## Data

The pipeline is based on the [grid tables of the census 2022](https://www.zensus2022.de), which are published for the European
INSPIRE grid (EPSG:3035) with cells of 100 m, 1 km and 10 km. No restricted data are required.

### Getting the data

| No. | Data | Source | File in `data/raw/` |
|---:|---|---|---|
| 1 | Grid tables of the census, 480 files | [z22data](https://github.com/JsLth/z22data) | `z22/{10km,1km,100m}/` |
| 2 | Supplementary grid tables, 23 archives | [Destatis](https://www.destatis.de/static/DE/zensus/gitterdaten/) | `destatis/<name>.zip` |
| 3 | RegioStaR classes, 31 December 2022 | [BBSR](https://www.bbsr.bund.de/BBSR/DE/forschung/raumbeobachtung/Raumabgrenzungen/downloads/raumgliederungen-referenzen-2022.xlsx?__blob=publicationFile&v=2) | `regiostar/bbsr-referenz-gebietsstand-2022.xlsx` |
| 4 | Municipal boundaries VG250, 1 January 2022 | [BKG](https://daten.gdz.bkg.bund.de/produkte/vg/vg250_ebenen_0101/2022/vg250_01-01.utm32s.gpkg.ebenen.zip) | `vg250/DE_VG250.gpkg` |
| 5 | Age and sex per municipality, table 1000A-2027 | [Census database](https://ergebnisse.zensus2022.de/datenbank/online/table/1000A-2027), by hand | `genesis/1000A-2027_bevoelkerung_`<br>`alter_geschlecht_gemeinden.csv` |
| 6 | Residents of Germany by single age, optional | Derived from no. 5 | `national_age_vector.csv` |

The pipeline downloads the grid tables (no. 1) itself, and `tools/download_raw_data.sh` downloads no. 2 to 4 (about 620 MB). The
names of the archives must not be changed. Table no. 5 is exported by hand, since the interface of the census database requires a
login. Before the CSV file is downloaded, the regional level has to be set to *Gemeinden* under *Anpassen*, because the default
export only contains the federal states.

`tools/verify_raw_data.py` checks inputs 2 through 5 before a run. A stage stops if its file is missing. Of the archives of no. 2, only the
one with the fine age groups stops the first stage. Any other missing archive causes a warning there, and the run stops later when
a topic needs its columns. Further details are given in [`docs/RAW_DOWNLOAD.md`](docs/RAW_DOWNLOAD.md).

<details>
<summary><b>Format of the table of single ages (no. 6)</b></summary>
<br>

If `national_age_vector.csv` exists, it is used without changes. Otherwise, the values are derived from the column "Deutschland"
of table no. 5, and a warning is logged. This requires exactly one column with this name and one valid number for each age from 0
to 100. A missing age or a cell such as `X`, `-` or an empty one stops the run, whereas a `0` is a valid number. The derived
values agree with table [1000A-1008](https://ergebnisse.zensus2022.de/datenbank/online/table/1000A-1008) for all 101 ages
(verified on 15 December 2026).

A file of one's own has to be separated by semicolons and to contain the columns `Alter` and `Zahl` with the labels `0 Jahre` to
`100 Jahre`. The labels of the census database, `Unter 1 Jahr` and `100 Jahre und älter`, are not recognized. They would set
both ages to 0, so that 760,912 persons would be missing.

</details>

<details>
<summary><b>Files of z22data from before 13 June 2026</b></summary>
<br>

Files that were downloaded before 13 June 2026 have to be deleted from `data/raw/z22/`, since two errors of z22data have been
corrected since. First, the names `building_size` and `dwelling_building_size` were
[swapped](https://github.com/JsLth/z22data/issues/4). Second, the totals of the households were missing in most of the 1 km and
100 m cells. The investigation is documented in [`docs/Z22_GATE_REPORT.md`](docs/Z22_GATE_REPORT.md).

</details>

### Prepared input files

Alternatively, the additional topics can be harmonized without the raw data of the first stages. For this purpose, three prepared
files are placed in `data/inputs/`, and the pipeline is started with a copy of `config.example.toml`.

| File | Rows × columns | Content |
|---|---:|---|
| `zensus2022_grid_10km_de_prepared.parquet` | 3,824 × 346 | Merged tables and single ages of the 10 km squares |
| `zensus2022_grid_1km_de_prepared.parquet` | 212,758 × 256 | Base topics and age groups of the 1 km squares |
| `zensus2022_grid_100m_de_prepared.parquet` | 3,148,482 × 570 | Base topics, ages by sex, municipality and RegioStaR classes of the 100 m cells (7.7 GB) |

The files are available from the authors on request (see [`CITATION.cff`](CITATION.cff)). They keep the values with which they were
computed. Rebuild from the raw inputs to apply all age and base topic adjustments.

### Licenses of the data

- Census: © Statistische Ämter des Bundes und der Länder, Zensus 2022, [dl-de/by-2-0](https://www.govdata.de/dl-de/by-2-0)
- Grid and municipal boundaries: © GeoBasis-DE / BKG 2023, dl-de/by-2-0
- z22data: Jonas Lieth, dl-de/by-2-0

## Further tables and experiments

### Municipal tables

`uv run cleancensus --config <file> --gemeinde-controls` converts the regional tables of the census on employment, school-leaving
certificates and vocational qualifications into one file each for the municipalities and districts. Many values of small
municipalities are suppressed. With `--fill harmonize`, only these gaps are estimated, and the estimated values are marked. The
workbooks with the regional tables are downloaded by hand. Their sources, the categories and the comparison with the travel survey
MiD are described in [`docs/GEMEINDE_CONTROLS.md`](docs/GEMEINDE_CONTROLS.md).

### Earlier attempts

Former versions of the grids and the methods that were tried and not adopted, for example to place whole survey households in the
cells, are listed in [`docs/EARLIER_ATTEMPTS.md`](docs/EARLIER_ATTEMPTS.md) with their results and the place of their files in the
history.

## Annual estimates

**How does a census grid become a year-end estimate?** Start with the people and homes in each 100 m cell on
15 May 2022. Official statistics tell us how many people live in each municipality at the end of the target
year and how the population breaks down by age and sex. We estimate where people live within the municipality
and how they form households.

Greater Braunschweig is our example for 31 December 2025. The census files stay unchanged. Local records
help us check the estimate in parts of the region. The model cannot identify who lives in a particular house.

### How the grid moves forward

<p align="center">
  <picture>
    <source media="(max-width: 600px)" srcset="docs/assets/readme/annual-method-phone.svg">
    <img src="docs/assets/readme/annual-method.svg" width="100%" alt="A separate year-end estimate combines the original census grid, municipal totals, building records and optional district counts.">
  </picture>
</p>

1. **Start with the census.** Match residents, ages, households and dwellings to the municipal boundaries
   of the target year. Account for mergers and check cells that straddle a boundary.
2. **Update the totals.** Move age groups forward together. Match the official counts by municipality,
   age and sex and update the dwelling stock.
3. **Estimate where people live.** Existing homes, new construction and changes in residential space
   help distribute the totals across cells. A newly mapped building may have been there for years.
4. **Update households.** Keep the local census pattern. Apply the *change* in national household
   membership by age since 2022. Separate residents of communal accommodation and check that private
   households fit the available dwellings.
5. **Use local evidence where available.** Earlier district counts can refine the distribution within a
   municipality. Its official total stays fixed.
6. **Check the result.** Add the cells back up and test whether the household sizes fit the population.
   Compare districts with records for the target year that were kept out of the calculation.

### How houses guide the estimate

**A network gives every house its residents.** It looks at the footprint, floors, kind and address of a house and at what surrounds
it. The census publishes only the sum of a 100 m cell. During the training, the houses of a cell are added up, and the difference
to the census goes back to each of them.

<p align="center">
  <picture>
    <source media="(max-width: 600px)" srcset="docs/assets/readme/annual-houses-phone.svg">
    <img src="docs/assets/readme/annual-houses.svg" width="100%" alt="An invented cell with five homes, garages and a shed. A light passes over it and every home gets a number of residents, garages and the shed get zero. The sum of 35 is compared with 36 in the census, and the difference returns to every home.">
  </picture>
  <br><b>Figure 20.</b> What the network learns from one cell.
</p>

**It is tested where it has never been.** Germany is cut into blocks of 10 km. In each of five rounds, a random fifth of the blocks is
estimated by a network that has not seen them. Every kind of place has its share in every round, and Greater Braunschweig takes part
like any other region. Per square kilometre, the error falls from 19.0 to 13.1 percent of the residents, in Greater Braunschweig
from 15.5 to 12.0 percent. Residents of cells in which the map shows no building count as errors.

<p align="center">
  <picture>
    <source media="(max-width: 600px)" srcset="docs/assets/readme/annual-tested-phone.svg">
    <img src="docs/assets/readme/annual-tested.svg" width="100%" alt="Map of Germany in blocks of 10 km. In five rounds, a different random fifth lights up as test area. Bars show the error per square kilometre for seven kinds of places. It falls everywhere, in Germany from 19.0 to 13.1 percent of the residents. A small grey area in the Harz has no map data.">
  </picture>
  <br><b>Figure 21.</b> Five rounds of the test and the error by kind of place. Before: one number per cell.
</p>

**Not every new outline is a new house.** The estimate compares the map at the start of 2023 with the map at the start of 2026. Many
outlines are drawn anew or belong to old houses that somebody added late. The census tells them apart: where it had counted far more
people than the older map explains, the houses were already there.

<p align="center">
  <picture>
    <source media="(max-width: 600px)" srcset="docs/assets/readme/annual-late-phone.svg">
    <img src="docs/assets/readme/annual-late.svg" width="100%" alt="Two quarters with many new outlines. In Fallersleben, the census counted 316 residents, while the homes on the map of 2023 explain 102 and those on the map of 2026 471. In Rautheim, census and older map agree with 550 and 562 residents, and the added homes lead to 1,128.">
  </picture>
  <br><b>Figure 22.</b> Old houses drawn late in Fallersleben and a new quarter in Rautheim.
</p>

New housing finally counts as much as the dwellings completed in each municipality, and lost housing at most as much as the official
losses. The map decides where. [Rules, results and weak points](docs/regional-estimates.md#greater-braunschweig-2025-for-eqasim)

### Greater Braunschweig in 2025

<p align="center">
  <picture>
    <source media="(max-width: 600px)" srcset="docs/assets/readme/annual-change-phone.svg">
    <img src="docs/assets/readme/annual-change.svg" width="100%" alt="Map of Greater Braunschweig in squares of 1 km. First the residents of 2022, then 354 squares that gain and 609 squares that lose four or more residents until the end of 2025. Beside it, the municipalities with the largest official change, from Wolfsburg with +2,668 to Braunlage with −349.">
  </picture>
  <br><b>Figure 23.</b> Change of the residents per square kilometre between the census and the end of 2025.
</p>

The total of each of the 113 municipalities is official. Within five of them, the change of the districts between 2022 and 2024 is applied to
the census distribution. Two others use the district shares of 2024 directly. People grow older, move and are replaced by others of their
age, and the ages match the official counts of every municipality.

<p align="center">
  <picture>
    <source media="(max-width: 600px)" srcset="docs/assets/readme/annual-ages-phone.svg">
    <img src="docs/assets/readme/annual-ages.svg" width="100%" alt="Age pyramid of the residents of private households, moving from May 2022 to the end of 2025. From 65 years on there are 258,868 instead of 249,462 residents.">
  </picture>
  <br><b>Figure 24.</b> Residents of private households by age and sex at both dates.
</p>

**Students move out, students move in.** If everybody stayed in place, the students of 2022 would sit in their rooms at the age of 25, and
the grown-up children of the suburbs would be the next students. The estimate lets people move and puts others of their age in their
place. How many of each age move was learned from the registers of three towns up to the end of 2024.

<p align="center">
  <picture>
    <source media="(max-width: 600px)" srcset="docs/assets/readme/annual-students-phone.svg">
    <img src="docs/assets/readme/annual-students.svg" width="100%" alt="Share of residents aged 18 to 24 in six districts of Braunschweig. In Altes Hochschulviertel it is 19.6 percent in the census, 10.0 if everybody only grows older, and 17.9 with people who move. The register has 19.2. A curve shows how many of every age were replaced since the census, everybody between 19 and 27 and 18 percent of all others.">
  </picture>
  <br><b>Figure 25.</b> Young residents of six districts, and how much of every age is replaced within three and a half years.
</p>

**1,133,421 residents · 560,167 estimated private households · 617,926 dwellings.**
[Results, coverage and limitations](docs/regional-estimates.md#greater-braunschweig-2025-for-eqasim)

**Is the change right?** The registers of 170 districts at the end of 2025 took no part in the calculation. They served as a check, and twice
they spoke against a variant: new housing in full, and moves that also change the number of residents of a cell. If every district kept its
share of the census, the change since 2022 would be wrong by 60.6 residents per district on average. The estimate is wrong by 34.5.

<p align="center">
  <picture>
    <source media="(max-width: 600px)" srcset="docs/assets/readme/annual-districts-phone.svg">
    <img src="docs/assets/readme/annual-districts.svg" width="100%" alt="One dot per district with the change in the register and the estimated change. Without an estimate, all dots lie on the line of no change. With it, they move towards the diagonal of an exact result, and the average error falls from 60.6 to 34.5 residents.">
  </picture>
  <br><b>Figure 26.</b> Estimated and registered change of 170 districts in five municipalities.
</p>

### What another region needs

| To estimate | Bring |
| --- | --- |
| Municipal totals | Dated boundaries and key changes, year-end residents by age and sex, dwelling stock and completions |
| Household sizes | Harmonized census households, residents outside private households and comparable membership rates for both years |
| Changes within a municipality | Two dated map extracts. [`read_osm_buildings.py`](tools/read_osm_buildings.py) reads them, and the trained networks work almost everywhere in Germany |
| Finer local patterns, if available | Earlier district counts and matching boundaries, more detailed ages or local dwelling records |
| An external check | Separate target-year records with compatible dates, boundaries and definitions |

For Germany the [controls-only command](docs/regional-estimates.md#using-the-method-elsewhere) checks official
totals. The worked example also needs regional inputs and external preparation. A new area needs its own
geographic checks and validation. The national census run does not depend on these steps.

## Repository layout

<details>
<summary><b>Folders and modules</b></summary>
<br>

| Path | Content |
|---|---|
| `cleancensus/pipeline.py`, `cli.py`, `config.py`, `names.py` | Stages and their order, command line, configuration, file names |
| `cleancensus/z22.py`, `destatis_csv.py`, `ingest_totals.py` | Reading and merging of the raw tables, population totals |
| `cleancensus/denoise.py`, `denoise_stage.py`, `yardstick.py` | Regression against the census noise and its measures |
| `cleancensus/ages_stage.py`, `national_age.py`, `gemeinde_stage.py`, `gender_stage.py` | Single ages, municipalities, age by sex |
| `cleancensus/harmonization.py`, `hierarchy.py`, `building_types.py` | Fit of a table, topics with two levels, hidden buildings |
| `cleancensus/topics.py`, `topics8.py`, `stages.py` | Additional topics, base topics and their calculation at 1 km and 100 m |
| `cleancensus/fine_ages.py` | Second count of the ages |
| `cleancensus/ab90.py`, `ab90_inputs.py`, `ab90_grid.py` | Exchange of household sizes, published numbers and municipal boundaries |
| `cleancensus/ab90_release.py`, `residual_grid.py` | Validation of reference files, sparse category corrections and release checks |
| `cleancensus/enrich.py` | Age groups and RegioStaR classes |
| `cleancensus/tenure.py`, `vacancy.py` | Owners and renters, vacant dwellings |
| `cleancensus/sanity.py`, `consistency.py`, `plausibility.py` | Checks and reports |
| `cleancensus/gemeinde_controls.py` | Municipal tables |
| `cleancensus/parallel.py`, `atomic.py`, `logsetup.py`, `progress.py`, `report.py`, `theme.py` | Worker processes, writing of files, terminal output |
| `cleancensus/households.py` | Linked household tables, their shared groups and limits |
| `cleancensus/estimation/` | [Annual estimates](#annual-estimates): totals, ages, households, residents per building and the trained networks |
| `tools/download_raw_data.sh`, `verify_raw_data.py`, `download_zensus_grid.py` | Download and check of the raw data |
| `tools/denoise_check.py` | Acceptance test of the regression |
| `tools/read_osm_buildings.py`, `train_building_model.py` | Buildings of a map extract, training and test of the networks |
| `tools/household_release.py`, `release_evidence.py` | Acceptance test of the finished grids and the [figures](docs/results/cleancensus_2022) quoted here |
| `tools/equivalence_zgb.py`, `golden_manifest.py`, `compare_golden.py`, `verify_root.py`, `run_branch.py` | Comparison of the output files of two runs |
| `tools/make_hero_figure.py`, `make_attribute_gallery.py`, [`readme_figures/`](tools/readme_figures/README.md) | Maps and animated figures of this page |
| `docs/` | [Method](docs/METHOD.md), [data](docs/DATA.md), [configuration](docs/CONFIG.md), [raw data](docs/RAW_DOWNLOAD.md), [municipal tables](docs/GEMEINDE_CONTROLS.md), [earlier attempts](docs/EARLIER_ATTEMPTS.md) and [design notes](docs/superpowers/specs) |
| `tests/` | Tests with synthetic data and optional reference data |
| `data/` | Not in Git: raw data (`raw/`), intermediate files (`work/`, `work_denoise/`), prepared input files (`inputs/`) and results (`outputs/`) |

</details>

The tests are started with `uv run python -m pytest -q -rs tests`, which also lists the skipped ones and their reasons. On Windows,
the download tests need the folder `usr/bin` of Git for Windows at the beginning of the PATH, and the tests of
`tools/verify_root.py` need the permission to create symbolic links.

## Citation

If cleancensus or its method is used in a publication, please cite the paper, which is available in
[open access](https://www.sciencedirect.com/science/article/pii/S187705092601135X):

> Petre, F., Bienzeisler, L., & Friedrich, B. (2026). A Framework for Harmonizing and Enriching Multi-Scale Census Grids:
> Application to Germany's 2022 Census Data. *Procedia Computer Science*, 280, 965–970.
> [doi:10.1016/j.procs.2026.04.122](https://doi.org/10.1016/j.procs.2026.04.122)

<details>
<summary><b>BibTeX</b></summary>
<br>

```bibtex
@article{PETRE2026965,
  title   = {A Framework for Harmonizing and Enriching Multi-Scale Census Grids: Application to Germany's 2022 Census Data},
  author  = {Petre, Felix and Bienzeisler, Lasse and Friedrich, Bernhard},
  journal = {Procedia Computer Science},
  volume  = {280},
  pages   = {965--970},
  year    = {2026},
  doi     = {10.1016/j.procs.2026.04.122},
  issn    = {1877-0509},
  url     = {https://www.sciencedirect.com/science/article/pii/S187705092601135X},
  note    = {17th Int. Conf. on Ambient Systems, Networks and Technologies (ANT) / 9th Int. Conf. on Emerging Data and Industry 4.0 (EDI40)},
  keywords = {census, iterative proportional fitting, trust blending, synthetic population, grid statistics}
}
```

</details>

## Acknowledgments

This project builds on open data. We thank **Jonas Lieth** for [z22data](https://github.com/JsLth/z22data) and
[z22](https://github.com/JsLth/z22), from which the grid tables are obtained, and for the quick correction of both reported errors.
Further data originate from the Statistische Ämter des Bundes und der Länder (census 2022), GeoBasis-DE / BKG (grid and municipal
boundaries) and the BBSR (RegioStaR). The selection of the topics is motivated by the household travel survey Mobilität in
Deutschland (MiD) 2023 of infas, DLR, IVT and infas 360.

We are also grateful to [**Moritz Vocht**](https://github.com/vochtm), whose
[pull request](https://github.com/TUBS-IVS/cleancensus/pull/5) sped up the national fit and added tools to download and check the raw data. We look
forward to further input from Moritz Vocht and from everyone who works with the data. Questions, ideas and pull requests are always
welcome.

The figures of this page are drawn from the census tables by [`tools/readme_figures`](tools/readme_figures/README.md), which also
documents the origin of each number.

## License

The software is licensed under the GPL-3.0 or later (see [`LICENSE`](LICENSE)). The census data have
[their own license](#licenses-of-the-data).
