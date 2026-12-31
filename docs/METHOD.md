# Method

This page describes how cleancensus derives consistent tables from the published grid tables of the census 2022. The scientific
background is given in the paper:

> Petre, F., Bienzeisler, L., & Friedrich, B. (2026). A Framework for Harmonizing and Enriching Multi-Scale Census Grids:
> Application to Germany's 2022 Census Data. *Procedia Computer Science*, 280, 965–970.
> [doi:10.1016/j.procs.2026.04.122](https://doi.org/10.1016/j.procs.2026.04.122)

Several rules were added after the paper. Where such a rule can be switched off, the text names its switch in the section
[`[harmonize]`](CONFIG.md#harmonize) of the configuration.

| Section | Content |
|---|---|
| [Overview](#overview) | Order of the calculation |
| [1. Total adjustment](#1-total-adjustment-make_child_totals_adj) | Totals of the squares and cells |
| [2. Parent normalization](#2-parent-normalization-normalize_parent_categories_for_specs) | Categories of the 10 km squares |
| [3. Trust-blended downscaling](#3-trust-blended-downscaling-downscale_topic) | Fit of the categories, weights of the tables, cells without published households, topics with two levels, shared household groups |
| [4. Orphan imputation](#4-orphan-imputation-impute_orphan_rows_100m) | Cells without a square |
| [5. Tenure derivation](#5-tenure-derivation) | Owners and renters, expected owners, vacant dwellings |
| [6. Universe table](#6-universe-table) | Units of the tables and their totals |
| [7. Denoising](#7-denoising-of-the-100-m-cells-denoise) | Correction of the census noise by regression |
| [8. Residents by age and sex](#8-residents-by-age-and-sex) | Residents, residents outside private households, single ages, age by sex |
| [9. Checks from outside and constants](#9-checks-from-outside-and-constants) | Comparison with the municipal tables and a city register, measuring the constants again |

---

## Overview

The raw-data fit proceeds from coarse to fine, first from the 10 km squares to the 1 km squares and then from
the 1 km squares to the 100 m cells. In the following, the coarser area is called *parent*, and the finer areas inside it are
called *children*. The calculation consists of five steps:

```mermaid
%%{init: {"flowchart": {"rankSpacing": 28, "wrappingWidth": 340}}}%%
flowchart TD
    A["1. Adjust the totals of the children"] --> B["2. Normalize the categories of the parent"]
    B --> C["3. Fit the categories of the children"]
    C --> D["4. Fill the cells without a square"]
    D --> E["5. Check the finished files"]
```

Steps 1 and 3 are carried out for every topic at both levels. Step 2 is only needed for the 10 km squares, since the categories of
the 1 km squares already add up to their totals after their own fit. Step 4 is limited to the 100 m cells, and step 5
(`run_sanity`) follows after all topics. The national profile then performs two final adjustments on the fitted
grids. [AB90](#household-reconciliation) reconciles linked household tables. The [category adjustment](#raking-rake_to_margins)
balances remaining discrepancies in independent categories. Each adjustment has its own final checks.

### Rules for small cells and homes

Four rules for small cells and homes were added after the paper. Each has a switch in [`[harmonize]`](CONFIG.md#harmonize) that is
`true` by default. With all four switched off, the columns of the former fit result bit by bit. With denoising, this also requires
`calibrated_households = false` ([household total](#household-total)).

| Rule | Switch | Section |
|---|---|---|
| Inhabited cells without published households receive the households, dwellings, buildings and families that are expected for their residents | `fill_hidden_cells` | [Inhabited cells without published households](#inhabited-cells-without-published-households) |
| One-person households, couples, single parents and other households are the same in every household table | `shared_household_groups` | [Shared household groups](#shared-household-groups) |
| The residents outside private households are estimated per 100 m cell | `residents_outside_households` | [Residents outside private households](#residents-outside-private-households) |
| The owners of a cell are the number expected for its kind of cell | `expected_owners` | [Expected owners](#expected-owners) |

Published totals (`Insgesamt_…` without `_adj`) and the mark `hh_count_unpublished_100m-Gitter` stay as published in all outputs.
Only the `_adj` totals and the category columns change. The rules for the households and the buildings work in the stages
`topics8` and `extend`, the rule for the owners in the stage `tenure`. A stage lists its steps in this order:

| Stage | Steps |
|---|---|
| `topics8_1km`, `topics8_100m` | Complete the own values of the household tables (shared groups) → denoising (100 m) → fill the cells (hidden cells) → adjusted totals ([section 1](#1-total-adjustment-make_child_totals_adj)) → fit, with the living arrangement in a second step (shared groups) |
| `extend_1km`, `extend_100m` | Denoising (100 m) → buildings from the dwellings ([section 3](#buildings-by-type)) → fill the cells (hidden cells) → adjusted totals → fit, with the family type taken from the living arrangement (shared groups) |
| `extend_100m` | The residents outside private households are computed from the published numbers of the cell and do not depend on the fit |
| `tenure` | Expected owners, then the fit of [section 5](#100-m-downscaling) |
| `vacancy` | Unchanged |

The rules for hidden cells and shared groups act in both stages and must have the same setting there. A file that was made with
the other setting is recognized by its content and refused ([CONFIG.md](CONFIG.md#harmonize)).

---

## 1. Total adjustment (`make_child_totals_adj`)

First, the totals of the children are scaled so that they add up to the total of their parent. With the total `T_k` of the parent
`k` and the published totals `n_i` of its children, the adjusted total of a child is

```math
t_i = n_i \cdot \frac{T_k}{\sum_{j \in k} n_j}
```

For the 1 km squares, `T_k` is the published total of the 10 km square. For the 100 m cells, it is the adjusted total of the 1 km
square. The table of the 10 km squares therefore determines the level of all results, including the noise of this table. The
adjusted totals are stored in columns with the suffix `_adj`, and all following steps keep them.

If no child has a published total although the parent has one, the total of the parent is divided equally among the children.

---

## 2. Parent normalization (`normalize_parent_categories_for_specs`)

The categories of the 10 km squares are altered by the census as well and do not add up to the total of the square. Since the
raking in step 3 has no solution for contradictory sums, the published categories `c_ik` of each square `i` are scaled to its
total `T_i` beforehand:

```math
p_{ik} = c_{ik} \cdot \frac{T_i}{\sum_{m} c_{im}}
```

Squares that have a total but no category at all receive the shares of the topic in all 10 km squares.

---

## 3. Trust-blended downscaling (`downscale_topic`)

This step estimates the categories of all children of a parent together. The result `X` contains one row per child and one column
per category. Its rows add up to the adjusted totals `t_i` of the children, and its columns add up to the categories `p_k` of the
parent.

### Starting values

At the beginning, every child receives the shares `s_k` of its parent:

```math
X_{ik} = t_i \cdot s_k \qquad \text{with} \qquad s_k = \frac{p_k}{\sum_{m} p_m}
```

### Weight of the published numbers

The published categories of a small cell consist largely of census noise, whereas those of a large cell are more reliable.
Therefore, each value is fitted to a target `z_ik` that blends the published number `c_ik` of the child with the share of the
parent:

```math
z_{ik} = w_i \cdot c_{ik} + (1 - w_i) \cdot t_i \cdot s_k
```

The weight `w_i` of the published numbers increases with the total of the child and depends on the number of categories `K`:

```math
w_i = w_{\min} + (1 - w_{\min}) \cdot \min\left(1, \frac{t_i}{t_{pc} \cdot K}\right)
```

<p align="center">
  <picture>
    <source media="(max-width: 600px)" srcset="assets/readme/trust-phone.svg">
    <img src="assets/readme/trust.svg" width="100%" alt="Line chart of the weight that the numbers of a cell have in its fit. In most tables the weight rises from 40 % to 100 % at five cases per category. For dwellings and buildings by type and for owners and renters it is close to 100 % in every cell.">
  </picture>
  <br><b>Figure 1.</b> Weight of the numbers of a cell depending on the size of the cell.
</p>

With the standard parameters `w_min = 0.40` and `t_pc = 5`, the published numbers of the smallest cells count with 40 %. They count
in full if the cell has at least five cases per category (Figure 1). The following tables deviate from this standard:

| Table | Weight of a child with the total `t` | Switch |
|---|---|---|
| Standard | `0.40 + 0.60 · min(1, t / (5 · K))` | – |
| Dwellings by building type, buildings by type | `0.999` | `full_weight_dwelling_types`, `building_types_from_dwellings` |
| Rows filled by the rule for hidden cells ([below](#inhabited-cells-without-published-households)), all tables concerned | `0.999` in the filled rows, standard in all others | `fill_hidden_cells` |
| Owners and renters at 100 m, with expected owners ([section 5](#expected-owners)) | `0.999` in every row | `expected_owners` |
| Owners and renters at 100 m, without expected owners ([section 5](#100-m-downscaling)) | `0.80 + 0.20 · min(1, t / 20)`, at most `0.999` | `owner_quote_dash_as_zero` |
| Vacant dwellings at 100 m ([DATA.md](DATA.md#vacancy-columns-when-derived_vacancy--true)) | Standard, at most `0.999` | `vacancy_gaps_from_households` |
| Denoised household sizes at 100 m ([section 7](#7-denoising-of-the-100-m-cells-denoise)) | `1` | `[denoise] enabled` |

The single ages have weights of their own ([section 8](#single-ages-ages-stage)). All parameters are fixed in the code and
deliberately not part of the configuration, so that runs remain comparable across studies.

### Dwellings by building type

Building types cluster, so that the mix of a square says little about one of its cells. With `K = 10`, the standard weight would
pull every cell below 50 dwellings toward this mix and place apartments in cells that only have one-family houses.
`Whg_Gebaeudetyp` therefore uses `w = 0.999` in every cell and at both levels (`full_weight_dwelling_types`; `false` restores the
former fit). The remaining 0.1 % keeps every type possible in every cell, since the raking cannot always meet the sums of the
square with a weight of exactly 1. A cell without any published type receives what the other cells of its square leave over.

For the household tables, in contrast, the pull toward the square improves the result. Household size, living arrangement and
family type are no longer fitted independently of each other: each takes over the groups that the table before has fixed
([shared household groups](#shared-household-groups)). The test, its numbers and the rejected alternatives for the dwellings
are documented in the [design note](superpowers/specs/2026-12-23-own-dwelling-types-design.md).

### Buildings by type

`Geb_Gebaeudetyp` uses the same weight. In addition, hidden numbers are filled from the dwellings beforehand
(`building_types_from_dwellings`; `false` restores the former fit). The census never publishes a 1 or 2 and leaves out whole rows
with few cases. An apartment block is one building with many dwellings, so that the building disappears while its dwellings remain
visible. At 100 m, 1,171,174 cells show dwellings of a type but no building of it, and 253,405 of them have no building total
either. Before the fit, two gaps are filled at both levels (`building_types.py`):

1. A type without a building number receives the published dwellings of the same row, divided by the dwellings per building. This
   ratio is 1 for one-family houses, 2 for two-family houses, 4.04, 8.75 and 22.0 for multi-family houses with 3 to 6, 7 to 12
   and 13 or more dwellings, and 2.79 for other buildings (from the 10 km table for Germany). Multi-family houses and other
   buildings count at least 1.
2. A row without a published total receives the sum of these estimates over all types, at least 1 and at most 2 (the true mean is
   1.7). It is then scaled to the parent like every other total.

Published numbers enter the fit without changes, and cells without a square keep their published values. This estimate runs before
the rule for [cells without published households](#inhabited-cells-without-published-households) and takes precedence over it. In
a cell without published households and with up to 20 residents, the other four building tables receive the expected total of that
rule. In all other cells without a published building total, they receive no estimate. The adjusted total of `Geb_Gebaeudetyp`
therefore still differs from theirs wherever its estimate from the dwellings applies. This also holds for the neighbors of
a filled cell, which make room for it. The sanity check therefore only compares cells with a published total, scaled per square,
whereas the sums of the squares are checked for every table.

The estimate requires published dwellings. After a fit, nearly every cell has a trace of every type, so that the output of an
earlier run is refused as input. The test, its numbers and the rejected alternatives are documented in the
[design note](superpowers/specs/2026-12-23-building-types-from-dwellings-design.md).

### Inhabited cells without published households

The census publishes no household count below 3. A cell with residents but without a published count is missing in all household
tables, and mostly in the tables of dwellings, buildings and families as well. Without a rule, its harmonized count is 0, or an
equal share of its square if no cell of the square has a number. At 100 m, 554,938 cells with 2,993,185 residents are of this kind.
The other cells of the square make up for the difference, since the fit scales every row to the square. In the former fit, cells
with 3 published households held 3.34 households on average, whereas the squares indicate 2.72, and about 765,000 households lived
in the cells without a count. With `fill_hidden_cells` (default), each of these cells receives the contents that are expected for
its published residents. The rule gives every cell of a group the same expected value and estimates no original value of a
single cell.

**Rows concerned.** The rule applies to rows with published residents (`Einwohner_Bevoelkerungszahl`) and without a published
household count, at 100 m and at 1 km (14,968 squares with 94,843 residents). A missing count counts as 0. Rows above 20 residents
are homes and stay as they are. Cells without a square (45 cells) are not filled.

**Totals.** A row receives the following numbers by its published residents. The classes of 1 and 2 residents do not occur and
count as 3 residents.

| Published residents | 3 | 4 | 5 | 6 | 7–8 | 9–10 | 11–12 | 13–15 | 16–20 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Households | 1.160 | 1.301 | 1.452 | 1.624 | 1.914 | 2.304 | 2.677 | 2.657 | 1.594 |
| Families | 0.892 | 0.971 | 1.051 | 1.126 | 1.243 | 1.383 | 1.497 | 1.129 | 0.221 |
| Dwellings (tables by rooms and floor area) | 1.108 | 1.208 | 1.350 | 1.495 | 1.735 | 2.078 | 2.353 | 2.259 | 1.504 |
| Dwellings (tables by energy source, building type and heating system) | 1.211 | 1.312 | 1.456 | 1.640 | 1.876 | 2.204 | 2.557 | 2.462 | 1.836 |
| Buildings | 1.160 | 1.211 | 1.277 | 1.441 | 1.606 | 1.894 | 2.194 | 1.997 | 1.424 |

The standard errors of the households are 0.009 at 3 residents, 0.036 at 9 to 10 and 0.148 at 16 to 20. The 1 km squares give the
same values as the 10 km squares within their errors, so one table holds for both levels. Each table is filled only where its own
total is missing. Of the cells concerned, 46,127 to 49,889 (depending on the table) have a published number of dwellings and 38,271
a published number of buildings, and these numbers stay. Where a total is missing, no class is published either (22 tables, both
levels, without exception). The total of every table is exactly the sum of its classes, since sizes and profiles are scaled to
the total of the row.

**Cells with published families.** 70,449 of the cells concerned have a published number of families, which stays as well. It is
always above the expected households, by 95,460 in total, since a published count is at least 3 and the table ends at 2.7
households. Families and households therefore contradict each other in these cells, and a synthesis cannot meet both. As a group
of their own, they hold more households (2.21 instead of 1.16 at 3 residents, 2.50 instead of 1.91 at 7 to 8), i.e. about 35,000 in
total. The table does not separate them, since a separate table did not lower the error of squares that were left out of the fit.

**Household sizes.** The measured sizes add up to more households than the total (1.29 instead of 1.16 at 3 residents). They are
therefore shifted so that the households and the persons in private households both fit. Every size is multiplied by
`exp(θ · persons)`, with one θ per class of residents and 6.4 persons in the class "6 and more". The persons in private households
are measured on the squares as well (2.78, 4.00, 4.74, 5.61, 6.59, 8.05, 9.88, 10.80 and 8.47 for the classes above). They lie
mostly below the published residents, since the published number is too high in hidden cells on average, by 0.7 at 7 to 8
residents and by 1.1 at 9 to 10. The sizes are scaled to the households of the row.

| Published residents | 1 | 2 | 3 | 4 | 5 | 6 and more |
|---|---:|---:|---:|---:|---:|---:|
| 3 | 0.165 | 0.567 | 0.289 | 0.096 | 0.034 | 0.009 |
| 4 | 0.203 | 0.241 | 0.303 | 0.427 | 0.082 | 0.045 |
| 5 | 0.256 | 0.281 | 0.248 | 0.278 | 0.307 | 0.083 |
| 6 | 0.260 | 0.347 | 0.214 | 0.385 | 0.146 | 0.272 |
| 7–8 | 0.271 | 0.432 | 0.290 | 0.406 | 0.241 | 0.276 |
| 9–10 | 0.304 | 0.506 | 0.392 | 0.450 | 0.294 | 0.358 |
| 11–12 | 0.236 | 0.526 | 0.474 | 0.621 | 0.402 | 0.418 |
| 13–15 | 0.159 | 0.388 | 0.385 | 0.743 | 0.394 | 0.589 |
| 16–20 | 0.049 | 0.065 | 0.093 | 0.197 | 0.280 | 0.909 |

**Profiles of the other tables.** The classes of every other table follow one fixed profile, which is scaled to the total of the
row.

| Table | Profile in percent, in the order of the columns |
|---|---|
| `Lebensform`, without one-person households | 61.2 / 0.1 / 7.8 / 6.3 / 2.2 / 2.7 |
| `HH_Seniorenstatus` | 19.8 / 21.3 / 58.9 |
| `Raeume` | 0.2 / 1.4 / 6.3 / 14.5 / 20.2 / 19.6 / 37.7 |
| `Wohnflaeche` | 0 / 0 / 0 / 0 / 1.2 / 2.1 / 4.0 / 4.4 / 6.9 / 4.9 / 12.0 / 6.7 / 7.6 / 8.9 / 7.0 / 3.6 / 30.7 |
| `Energietraeger` | 31.4 / 36.4 / 18.8 / 0.2 / 5.3 / 2.8 / 0.7 / 3.3 / 1.1 |
| `Whg_Gebaeudetyp` | 72.3 / 2.7 / 0.7 / 11.5 / 0.4 / 0.1 / 0.8 / 0 / 0 / 11.5 |
| `Whg_Heizungsart` | 3.4 / 1.7 / 1.0 / 85.7 / 7.0 / 1.2 |
| `Heizungsart` | 2.7 / 1.4 / 1.0 / 85.1 / 8.2 / 1.5 |
| `Geb_Gebaeudetyp` | 78.3 / 2.9 / 0.8 / 6.2 / 0.2 / 0.1 / 0.2 / 0 / 0 / 11.3 |
| `Geb_AnzahlWohnungen` | 87.9 / 12.1 / 0 / 0 / 0 |
| `Geb_Baujahr` | 19.9 / 13.2 / 29.4 / 10.0 / 11.6 / 8.3 / 6.0 / 1.6 |
| `Geb_Energietraeger` | 30.4 / 35.7 / 18.7 / 0.3 / 6.3 / 3.5 / 1.0 / 2.6 / 1.6 |
| `Fam_Groesse` | 41.9 / 25.9 / 22.6 / 7.8 / 1.9 |
| `Fam_TypNachKindern` | 28.6 / 31.0 / 24.0 / 0.1 / 0 / 0 / 5.3 / 2.9 / 0.5 / 0.4 / 1.9 / 1.1 / 4.3 |

- **Living arrangement and family type.** The one-person households come from the table of the sizes, and the other households are
  divided by the profile. In the family type, they become couples, single parents and others. Couples without children are
  66 % of the couples at 3 residents and 30 % above.
- **Buildings by type.** The profile follows from the dwellings by type, divided by the dwellings per building: 1 in one-family
  houses, 2 in two-family houses, 4.04 in small multi-family houses and 1.1 in other buildings. Other buildings have 2.79 dwellings
  in Germany, but 1.05 to 1.12 in hidden cells. A direct measurement gives nearly the same profile (76.5 / 2.4 / 0 / 9.6 / 0 / 0 / 0
  / 0 / 0 / 11.5), but the census hides most single buildings. All five building tables receive the same total. The estimate from
  the published dwellings (`building_types_from_dwellings`) runs first and takes precedence.
- **Weight.** The filled values of a row count with the weight 0.999. With the usual weight of small cells (0.40), the profile of the
  square would return. All other rows keep their weight.
- **Order.** The rule runs after the denoising and before the adjusted totals. The rows are chosen by the published household
  count, so that a published cell that the denoising sets to 0 is not filled. The denoising sets the hidden cells to 0 and does not
  scale them to their squares, so that the two rules do not disturb each other.
- **Vacancy.** The rule for the [vacant dwellings](#vacant-dwellings) stays as it is. A filled cell starts without a vacant
  dwelling. On average, 0.02 to 0.05 vacant dwellings per cell are measured.

The values were chosen against two alternatives:

| Approach | For | Against |
|---|---|---|
| **Fixed table by residents and one fixed profile per table (chosen)** | Measured on the squares, can be recomputed, one rule for all tables | Does not know the location |
| Mix of the square for the classes | Knows the location | Wrong: hidden cells look similar nearly everywhere. Depending on the surroundings, 66 to 80 % of their dwellings are in detached one-family houses, but only 13 to 63 % of all dwellings there |
| Back-calculation from the noise model | One value per cell | The model does not fit small cells, and no original value of a single cell is to be estimated |

A correction of the visible small numbers (a published 3 stands for 2.72 households on average) was tested as well. Filling lowers
the error per square of the households from 36.6 to 20.0, and the correction on top of it only to 19.2. It is therefore left out.
Only the denoising uses this value ([household total](#household-total)).
The measurement of the error and of the constants is described in [section 9](#measuring-the-constants-again).

The following numbers hold after the scaling to the squares, before the fit of the classes:

| | Without denoising | With denoising |
|---|---:|---:|
| Error per square, households, before the rule → with the rule | 36.6 → 20.0 | 36.0 → 17.2 |
| Households in the filled cells, per class of residents, share of the table | 98.5 to 101.5 % | 98.2 to 101.8 % |
| Cells with 3 published households, before the rule → with the rule (measured 2.72) | 3.34 → 2.95 | 3.60 → 3.20 |
| Filled cells with more than twice the households of the table (largest factor) | 4,867 of 548,083 (7.8) | 4,975 of 548,083 (7.8) |

The numbers with denoising date from the time before the rule for the [household total](#household-total).

A square in which no cell has a published number passes its whole total to its filled cells. The households of cells that the census
does not list at all end up there as well, so that a filled cell can hold several times the households of the table.

The filled dwellings reach 98 to 102 % of their table and the filled buildings 102 to 110 %. In cells with households but without
a building count, buildings are still missing, and their share is spread over all other cells of the square.

The rule leaves several points open. Cells with households but without residents (24,162 cells with 76,286 households) and cells
without any number (27,422, on average 0.94 households) stay as they are. The same holds for classes that are missing in small
cells although the total is published, which the mix of the square still fills, and for the building tables of cells with a
household count but without a building count, except for the buildings by type. The ages and household forms of persons in homes
are not estimated.

### Iteration

The starting values are moved toward the targets step by step. In each pass, all values of a parent are multiplied by the factor

```math
f_{ik} = \left(\frac{z_{ik}}{X_{ik}}\right)^{\alpha}
```

and each row is scaled to its total again afterwards. The exponent dampens the steps. It is 0.90 for `Familienstand`,
`Haushaltsgroesse`, `HH_Seniorenstatus`, `HH_Familientyp`, `Pers_Staatsangehoerigkeit`, the owners and renters and the vacant
dwellings, and 0.85 for all other tables. After ten passes, the raking enforces the sums of the rows and columns. This sequence of
ten passes and one raking is computed twice.

### Raking (`rake_to_margins`)

The raking is an iterative proportional fitting of the matrix `X`. It scales the columns to the categories of the parent and then
the rows to the totals of the children, and repeats both until all sums agree within 1e-12 or 1,000 iterations are reached. If a
value is 0 although its row and its column require cases, it receives a tiny starting value, since a factor cannot change a 0.
Categories that do not occur in the parent remain 0.

<p align="center">
  <picture>
    <source media="(max-width: 600px)" srcset="assets/readme/ipf-phone.svg">
    <img src="assets/readme/ipf.svg" width="100%" alt="Animated table with three cells and three types of households. The published numbers miss the sums by up to 3.3 households. After the blend with the pattern of the square, the largest gap is 2.2. Scaling the columns and the rows in turn reduces it to 1.2, 0.5, 0.3 and 0.1, until all sums agree.">
  </picture>
  <br><b>Figure 2.</b> Fit of the households with and without seniors in a square whose households live in three cells.
</p>

Figure 2 shows the raking for a small square. For the sake of clarity, it starts directly from the targets `z_ik` and omits the
damped passes. The resulting table is the same, since the passes lead to the targets except for factors of whole rows and columns,
which the raking determines anyway.

Since the rows are scaled last, the totals of the children are met except for rounding. A category can still miss its
parent total when the final rake reaches its limit, especially when large cells each report a single category.

For the 16 independent topics, including optional ones, the 100 m fit checks these squares against the
[report tolerance](DATA.md#consistency-report). If any category exceeds it, the fit removes the surplus of each
overrepresented category in proportion to its counts across the cells. Each cell redistributes the amount removed
from it among the remaining categories in proportion to their shortfalls in the square. This moves only the excess,
preserves the cell totals and leaves categories absent from the square at zero.

The 10 km to 1 km fit uses no such adjustment. At 100 m, six topics are excluded because moving counts within a
single table could break other constraints. `Geburtsland` and `Pers_StaatsangGruppen` contain subtotals.
`Haushaltsgroesse`, `Lebensform` and `HH_Familientyp` share household groups. `HH_Seniorenstatus` depends on the
ages and sizes of households. For example, a mixed-age household needs at least two people, so it cannot be
assigned to a cell with only one-person households.

The warning for the iteration limit reports how many parents reached it, how many were adjusted and the largest
remaining deviation before storage. A run stops if a row misses its total by more than 0.02 %. It also stops if the totals
of the children and the categories of the parent differ by more than 0.01 % in sum before the fit, since the raking has
no solution in this case.

The national category adjustment starts from the saved household fit. It compares all
categories with the fitted 1 km totals using the same tolerance. It checks that the two grand totals
agree within tolerance and scales the target vector to the stored sum before applying the same
within-row transfer. This accounts for rounding of the archived fit. The final comparison uses the
original 1 km targets. No part of the transfer can cross a cell boundary. Orphan cells are unchanged.
The [national example](RELEASES.md#heating-fuels) shows a square in Bochum with 55 recorded cells.

### Two-level topics

`Geburtsland` and `Pers_StaatsangGruppen` have two levels, namely Deutschland and Ausland, and four groups inside Ausland (EU27,
other Europe, other world, other). If the six columns are fitted side by side, every foreign-born person counts twice, once in
Ausland and once in a group, and all six values shrink until they add up to the number of persons. With `two_level_topics = true`
(default), the fit is therefore computed in two steps per level (`hierarchy.downscale_topics`):

1. Deutschland and Ausland are fitted to the adjusted total.
2. The four groups are fitted to the harmonized Ausland of step 1 and to the groups of the parent. Cells with Ausland above 0 but
   without a published group receive groups from the shares of the parent.

Where the first step meets the sums of the parent only approximately, the groups of the parent are rescaled to the harmonized
foreign residents of its cells. A remainder below 1e-9 is carried proportionally. Both cases are logged.

Cells without a square are filled in the same order. Sanity check 1 tests both levels for `Pers_StaatsangGruppen` if the topic is
requested, and the consistency report tests them for `Geburtsland`. All other topics are not affected.
`two_level_topics = false` restores the former fit of the six columns side by side.

### Shared household groups

Several household tables count the same households. The one-person households appear in the tables of the household size, the
living arrangement (`Lebensform`) and the family type (`HH_Familientyp`). Couples, single parents and other households appear in
the last two. If every table is fitted on its own, each one spreads these households differently over the cells. In the former fit,
the tables contradicted each other by 1.55 million one-person households (2.19 million with denoising). With
`shared_household_groups` (default), the tables are fitted one after the other, and each takes over the groups that the table
before has fixed. Every row then shows the same one-person households, couples, single parents and other households in all three
tables. The rule applies to the tables that are part of the run: the living arrangement in `topics8` and the family type in
`extend`. It is the same at 1 km and 100 m.

1. **Own values completed**, before the fit. One-person households and other households take the value of any table that publishes
   it (where two tables publish it, they are always equal). Couples and single parents take the mean of both tables where the living
   arrangement and the family type each publish something, and otherwise the one value. The living arrangement divides the couples
   into three and the single parents into two classes. Its own classes are scaled to the completed value. If it has none, the
   shares for Germany divide the value (regional table of the households): couples 84.4 / 0.1 / 15.5 % (married, registered, unmarried),
   single parents 80.8 / 19.2 % (mothers, fathers). A run for one region therefore computes the same values as a run for Germany.
2. **One-person households of the household size**, also before the fit. They receive the mean of two shares: their share in the sum
   of the household sizes and their share in the sum of the completed living arrangement. The sum of the household sizes stays, and
   the larger households are scaled to it. A row in which one of the two tables has no one-person households, or nothing else,
   keeps its values. With denoising, the values of the noise model replace them at 100 m.
3. **Household size** is then fitted as before.
4. **Living arrangement:** the one-person households are taken from the household size, and the other six classes are fitted to the
   remaining households. A row can have more one-person households by size than households in the living arrangement, but only in
   prepared input files whose household tables have different totals. The one-person households are then limited to the total of
   the row, so that the row adds up, and its other classes are 0. The family type takes over the limited number. The log gives the
   number of these rows, and the [consistency report](DATA.md#consistency-report) shows a deviation there, since the household size
   keeps the larger number.
5. **Family type:** the one-person households, the single parents and the others are taken from the living arrangement. Only the
   couples are divided into couples without and with children.

Steps 1 and 2 are applied at all three levels, i.e. also to the 10 km squares, whose values are the margins of the fit at 1 km.
Steps 3 to 5 are the fits at 1 km and at 100 m.

In steps 4 and 5, the square (the next coarser level) only determines the shares. Its margins are always scaled to the sum of its
cells, so that the classes of every row add up to its total. If a square has none of the classes although its cells have such
households, the shares for Germany apply, and the log names the number of squares. For the living arrangement, they are 69.27 /
0.11 / 12.71 / 10.53 / 2.51 / 4.87 % without the one-person households. For the family type, couples are 54.2 % without and 45.8 %
with children. Cells without a square take over the groups in the same way
([section 4](#4-orphan-imputation-impute_orphan_rows_100m)).

The own values of the groups, before any fit, miss their square by the following error per square
([definition](#measuring-the-constants-again)):

| Group | Household size | Living arrangement | Family type | Completed |
|---|---:|---:|---:|---:|
| One-person households | 45.8 | 38.3 | 41.9 | **31.6** |
| Couples | | 121.0 | 148.9 | **62.7** |
| Single parents | | 20.2 | 18.2 | **15.0** |
| Others | | 5.06 | 5.09 | **4.99** |

For the couples, the larger of the two values instead of the mean is worse (122.9).

Step 2 exists because the household size fixes the one-person households of all three tables. The two tables lack different small
values, so that their shares of one-person households differ. If the household size alone decides, the couples of the living
arrangement take up nearly the whole difference. The comparison with the [municipal tables](#comparison-with-the-municipal-tables)
shows this (households in the wrong class in %):

| One-person households before the fit | Household size | Living arrangement | Family type |
|---|---:|---:|---:|
| Former fit, every table on its own | 0.288 | 0.295 | 0.249 |
| From the household size | 0.287 | 0.298 | 0.254 |
| From the living arrangement (only the squares computed) | 0.292 | 0.286 | 0.244 |
| **Mean of both shares (chosen)** | 0.285 | 0.288 | 0.244 |

Three ways to share the groups were compared:

| Approach | For | Against |
|---|---|---|
| **One table after the other, each takes over the fitted groups (chosen)** | The same in every row, existing kernel as for the country of birth | The table that is fitted first decides |
| Fit all tables together | No ranking | New kernel, longer run time |
| Average afterwards | Simple | Misses the sums of the squares |

---

### Household reconciliation

The national household step (AB90) starts with the fitted and denoised grids and, in CleanCensus 2022, with the
[updated ages](#second-measurement-of-the-cell-ages). It treats each intersection of a municipality
and a 1 km square separately. No household weight crosses either boundary. A cell without a municipality
key keeps its original values. The grid uses municipal boundaries as of 1 January 2022.

For cell $i$, let $h_{ik}$ be its household count in size class $k$ and $p_i$ the number of its residents in private
households. This is `POP_TOTAL_100m_adj` minus the estimated
[residents outside private households](#residents-outside-private-households), at least zero. A missing estimate counts
as zero. The shortfall is $d_i = \max(0, \sum_{k=1}^6 k h_{ik} - p_i)$. Six is the lower bound of the open class.
An excess of residents in another cell cannot cancel a positive shortfall. In particular,
the measure does not determine the size of the largest households.

A shortfall of up to 1.41 persons can come from the census noise of a single published number. The step leaves it alone: in the
following, $d_i$ stands for the part above 1.41.

The [solver](../cleancensus/ab90.py) keeps population and household totals fixed per cell. It preserves
the four household tables' shared groups, their class sums within the intersection and the existing
limits on conflicts with the numbers of residents in private households, seniors and younger people. The two age limits
still count all residents of a cell, including those outside private households.

No entry may fall below a lower bound. Where the 100 m table of the census publishes a number above zero for one of the
21 entries, the bound is the smaller of the initial value and one household. A dash, an empty field, a zero and a missing
row give no bound. The reason lies in the protection of the data: a true zero is never altered, so that a published
number above zero stands for at least one existing case. Without this bound, the optimization tends to move a whole class
away from a cell instead of changing several classes a little.

1. **B.** Minimize the sum of shortfalls. If the starting sum is $B_0$ and the attainable minimum is
   $B_*$, require the remaining steps to stay at or below $B_0 - 0.9(B_0 - B_*)$. $B_*$ is the minimum under all the
   limits above, including the lower bounds.
2. **A.** Keep the distance to the published size counts at or below its initial value when feasible. Otherwise take only
   the extra distance needed to meet the preceding constraint. The part of a distance above two households counts four times,
   so that several small distances are preferred to one large distance (ASSUMPTION, both values are set by hand).
3. **Minimum change.** Among feasible solutions minimize the sum of absolute changes to the 21 entries
   per cell for size, living arrangement, family type and senior status. Several solutions can tie.

<p align="center">
  <picture>
    <source media="(max-width: 600px)" srcset="assets/readme/household-mix-phone.svg">
    <img src="assets/readme/household-mix.svg" width="100%" alt="Animated example of two invented cells whose household sizes move away from the published numbers like weights on springs.">
  </picture>
  <br><b>Example of two invented cells,</b> computed with the solver.
</p>

Every published size count is an anchor. No result lies more than four households from its number, the largest shift of the
census noise, unless the initial value already did. A dash in a published row counts as 0 in step 2, but without this bound, since
it stands for zero or a small number changed to zero. A cell without published households provides no anchor.

The result is **three quarters of the way** from the initial values to this solution. All totals per cell, municipality and square
are the same in both states and therefore also between them. The full way would overshoot: measured against the published mean
age, the household sizes of the cells first get better and then worse with the length of the step, in Germany and in each of the
16 states. They fit best after 30 to 60 % of the way ([values by state](results/cleancensus_2022/evidence.txt), section 5). Three
quarters is longer, because the step has to close enough of the contradictions as well. The [design
note](superpowers/specs/2026-12-31-cleancensus-2022-design.md) describes how this length was chosen with figures of the
Braunschweig region.

<p align="center">
  <picture>
    <source media="(max-width: 600px)" srcset="assets/readme/strength-phone.svg">
    <img src="assets/readme/strength.svg" width="100%" alt="Two animated curves over the length of the step: the household sizes explain most of the mean age at half the way, and the missing residents beyond the census noise fall to 43 % at three quarters.">
  </picture>
  <br><b>Length of the step.</b> Germany without the Braunschweig region, whose figures had been used for the choice.
</p>

The figure uses the finished grids. The full solution is the base grid plus the difference to the finished grid divided by 0.75. Left:
regression of the published mean age of a cell on the shares of the household sizes, both relative to their square, weighted by
residents and tested five times on squares that were left out. Right: residents missing beyond 1.41 per cell, relative to the base grid.

The superseded versions v8.1 to v10 went the full way without a tolerance. Their anchors were only the rows whose sizes add to
the household total and fit the population, and a dash gave no anchor.

The implementation allows a numerical reserve of `1e-7` where needed and checks the solution at `1e-6`.
A conflict with the residents of an age group may grow by 0.0001 persons in the last step, since the tables of the base grids differ by rounding
residues. These tolerances concern the optimizer. The spatial report uses its own absolute and relative tolerances.
See the [national results](RELEASES.md) for the measured shortfalls and limits of this check.

## 4. Orphan imputation (`impute_orphan_rows_100m`)

An *orphan* is a 100 m cell whose 1 km square is missing in the table of the 1 km squares. This concerns 45 cells with 111 residents
in Germany. Since these cells have no parent, they keep their published total, and their categories are derived as follows:

| Case in the log | Published numbers of the cell | Categories |
|---|---|---|
| A | Total and categories | Published categories, scaled to the total |
| B | Total, but no category | Shares of the topic in all other 100 m cells |
| Z | No total | 0 |

The rule for [cells without published households](#inhabited-cells-without-published-households) does not fill orphans. They keep
their published totals, also if they have residents and no household count. With `shared_household_groups`, the orphans take over
the [shared groups](#shared-household-groups) like all other cells: the living arrangement takes the one-person households from the
household size, and the family type takes its groups from the living arrangement. Only the remaining classes follow the cases of
the table (`shared_groups.impute_orphans`). The completion of the own values, the first step of the shared groups, applies to
them as well.

---

## 5. Tenure derivation

The census publishes the owner-occupancy rate (`Eigentuemerquote`) of the squares and cells as a percentage. The stage `tenure`
derives the number of owner and renter households from it.

### Quote semantics

The published table contains three cases. Its description explains the dash with "= exactly zero or changed to zero" (Destatis,
data set description of the table "Eigentümerquote in Gitterzellen").

| Raw table | Meaning | 100 m cells with households (published counts) | Treatment with `expected_owners = false` |
|---|---|---|---|
| Number | Owner share of the cell | 32.1 M households | Own value |
| Listed with a dash | No owner, or so few that the census noise removed them | 392,754 cells, 7.16 M households (harmonized: 7.27 M) | Own value of 0 owners |
| Not listed | No value | 49,233 cells, 0.3 M households | Rate of the surrounding square |

By default, [expected owners](#expected-owners) replace these treatments. The three cases stay distinguished: the rule reads a
dash as a row of its own.

The last two cases look the same in the merged tables (first NaN, then 0). Therefore, `tenure` reads the raw table
`data/raw/z22/{level}/owner_occupier_0.parquet` itself and downloads it if it is missing.

`[harmonize] owner_quote_dash_as_zero = false` treats every 0 as a missing value, as earlier versions did. In this case, rental
blocks receive owners at the rate of their square, and the other cells lose them. The evidence, the test behind the rule and the
rejected alternatives are documented in the [design note](superpowers/specs/2026-12-23-owner-quote-dash-design.md).

### 1 km parent build

With `expected_owners` (default), a square receives the owners of its kind of row, from the same table as a cell
([expected owners](#expected-owners)). The following applies to `expected_owners = false`. For squares with a rate `q` (a number,
or a dash with `q = 0`) and `HH` households, the owners and renters are

```math
O = \frac{q}{100} \cdot HH \qquad \text{and} \qquad R = HH - O
```

Squares that have households but are not listed receive the mean rate of the other squares in their 10 km square, weighted by the
households. If none of these squares has a rate, the national mean is used.

A square without a number, i.e. listed with a dash or not listed, contains at least the owners that its own cells publish (rate of
the cell times its households, without supplements), since the noise can remove the few owners of a square but leave those of a
cell. This holds with and without `expected_owners`.

### Households beyond the rooms table

The rate is the share of owner-occupied dwellings in all occupied dwellings of residential buildings, without dormitories and
homes (Destatis, data set description of the table "Eigentümerquote in Gitterzellen", as recorded in
[ADR-0202 of eqasim-bs](https://github.com/TUBS-IVS/eqasim-bs/blob/main/docs/decisions/ADR-0202-owner-targets-are-limited-to-the-dwellings-the-owner-quote-covers.md)).
The rooms table (`Insgesamt_Wohnungen_Wohnungen_nach_Zahl_der_Raeume_*`) represents these dwellings here. However, some cells have
clearly more households than this table has dwellings, i.e. at least 10 more in the published and in the harmonized counts. For
these cells, the calculation consists of three steps:

1. The households beyond the rooms table are taken out of the cell and of its 1 km square.
2. The rate, the mean rates and the downscaling only use the remaining households, at both levels. If only the 100 m cells were
   capped, the owners of the square would be pushed into other cells.
3. The households that were taken out are added to the renters.

In the published tables, 13,164 cells have at least 10 more households than dwellings. These 461,943 households beyond the rooms table
correspond to 1.2 % of the 39.6 M households in the 100 m table. In 12,209 of these cells, the table of the dwellings by building
type lists at least as many dwellings as households. Most of the households therefore probably live in dwellings that the rooms table
leaves out. Dormitories are one candidate, but no table names these dwellings. In the national file `v7_midctrl`, the condition also
holds for the harmonized counts of 12,264 cells, so that 452,567 households are added to the renters.

It is assumed that all of these households rent, since no census table contains their tenure. Owner-occupiers among them are
therefore missed. In the opposite direction, the rooms table can contain dwellings that the rate does not cover, and their
households keep the rate. The net error is unknown.

The threshold of 10 excludes small counts that are altered or not published. It has to hold for the published counts as well,
since the scaling to the 1 km total can increase the difference in a single cell.

### 100 m downscaling

At 100 m, the owners and renters are derived from the rate of the cell, where a dash counts as 0. They are fitted to the owners and
renters of the square as described in [section 3](#3-trust-blended-downscaling-downscale_topic). With `expected_owners`
(default), the start values of the cells are the [expected owners](#expected-owners), and they count with the weight 0.999 in every
cell. The rest of this section applies to `expected_owners = false`. The rate of the cell then has a higher weight than the
published numbers of the other household tables:

```math
w = 0.80 + 0.20 \cdot \min\left(1, \frac{t}{20}\right) \quad \text{and at most } 0.999
```

Here, `t` denotes the households of the cell. Owners cluster, so that the square says less about a cell than in the other household
tables. However, the rate is the ratio of two small counts that are both altered, so that it does not count in full in a small
cell. The weight was chosen on the basis of an estimate of the true counts
([design note](superpowers/specs/2026-12-23-owner-quote-dash-design.md)). It remains below 1, so that a square with rental blocks
can still place its few owners.

As a consequence, cells with a dash contain fewer owners than in reality, since most of the owners that the noise removed are
assigned to other cells of the square. Cells that are not listed only receive the shares of their square. With
`owner_quote_dash_as_zero = false`, the standard weight of section 3 applies.

### Expected owners

In a small cell, the published owner rate is off in a known direction. The census publishes no 1 and no 2, so that a few owners
become a dash and a few renters become 100 %. In the former fit, about 380,000 owners too many stood in cells with 100 %, and
about 640,000 owners were missing in the cells without a household count. The sums of the squares give about 228,000 owners in
the cells with a dash, and the former file held 225,979 there: the sum was right and the cells were wrong. With `expected_owners`
(default), every row therefore receives the owners that were measured for its kind of row. The rule is the same for 1 km squares
and 100 m cells and needs `owner_quote_dash_as_zero` ([CONFIG.md](CONFIG.md#harmonize)).

In the following table, `n` is the published number of households (at least 3), `q` the published rate and `r` the rented
dwellings of the row (`Wohngebaeude_Anzahl_Wohnungen`, the census counts them in its table of the rents). The first kind that
fits counts. The owners of a row are always between 0 and `n`.

| Kind of row | Owners |
|---|---|
| No published households (with a quote or with a dash) | 0.84 × the households of the row |
| Dash, `n` < 30, no rented dwelling | 1 (3 households), 0.4 · min(`n`, 8) (from 4) |
| Dash, `n` < 30, rented dwellings with 0 < `r` < `n` − 1 | 1.5 |
| Any other dash | 0 |
| 100 % | `n` − 0.2 (3 to 4 households), `n` − 0.4 (5 to 6), `n` − 0.8 (7 to 29), `n` (from 30) |
| Quote below 100 %, `n` < 30, no rented dwelling | `q` · `n` + 1 |
| Any other quote | `q` · `n` |
| Published households, but not listed in the quote table | 0.5 · `n` |

- **Rate of 100 %** means `q ≥ 99.995`.
- **No published households:** 7,643 cells at 100 m have a rate and 4,952 a dash. Their owners are 0.84 times the harmonized
  households of the cell, which come from the rule for
  [cells without published households](#inhabited-cells-without-published-households).
- **Homes:** The share from the table applies to the harmonized households of the cell. A cell with more households than dwellings
  keeps its [former treatment](#households-beyond-the-rooms-table): `n` is then the published dwellings, and the households beyond
  them are renters. If such a cell has no published number of dwellings either (13 cells), it counts as a cell without published
  households (0.84). For a 1 km square with such cells, `n` is not a published number but the harmonized households of the square
  within the dwellings.
- **Squares:** A square without a number still contains at least the owners that its cells publish (rate times households, without
  supplements).
- **Weight:** The expected owners count with the weight 0.999 in every row. Before, the fit pulled small cells toward the rate of
  their square. After the supplements, nothing of this pull is left in cells with a mixed rate (−0.04 ± 0.04 of the former pull)
  or with 100 % (0.01 ± 0.01). In cells with a dash, a fifth remains (0.20 ± 0.02), which the scaling to the square takes over.
- **Rented dwellings** are no independent check of a single cell. Equal groups receive the same noise in the disclosure procedure,
  so that both numbers lie much closer together than independent noise would allow.

The constants were measured on one half of the squares and tested on the other (error of the owners per square,
[definition](#measuring-the-constants-again)). The supplements are rounded by hand, which costs nothing measurable:

| Approach | Constants | Error |
|---|---:|---:|
| Published owners only | 0 | 46.9 |
| The former rule | 0 | 46.6 |
| The former rule and 84 % owners in cells without a household count | 1 | 23.2 |
| **Fixed supplements by kind of row, rounded by hand (chosen)** | **9** | **18.4** |
| The same supplements, fitted | 11 | 18.3 |
| 32 supplements by kind of row and household count | 32 | 19.3 |
| 43 supplements, also with the rented dwellings | 43 | 18.2 |

More constants, building types or the surroundings bring 3 % at most and are left out. The tool of
[section 9](#measuring-the-constants-again) prints the fitted values next to the rounded ones of the rule:

| Constant | In the rule | Fitted |
|---|---:|---:|
| Dash, no rented dwelling, 3 households: owners | 1 | 0.94 |
| Dash, no rented dwelling, from 4 households: share of min(`n`, 8) | 0.4 | 0.43 |
| Dash, some rented dwellings: owners | 1.5 | 1.58 |
| 100 %, 3 to 4 households: renters | 0.2 | 0.19 |
| 100 %, 5 to 6 households: renters | 0.4 | 0.40 |
| 100 %, 7 to 29 households: renters | 0.8 | 0.80 |
| Rate below 100 %, no rented dwelling: owners on top | 1 | 0.97 |
| Not listed: share of `n` | 0.5 | 0.51 |
| No published households: share of the households | 0.84 | 0.84 |

The same rule holds for 1 km squares. Compared with the 10 km squares, most supplements lie within their errors. Three deviate:
a mixed rate at 30 to 299 households (−0.23 ± 0.04 instead of 0), 100 % at 7 to 29 households (−1.05 ± 0.10 instead of −0.80)
and a mixed rate without rented dwellings (0.66 ± 0.14 instead of 1). Together these are about 25,000 owners or 0.14 %. Own
constants for 1 km are not worth this.

### Universe and anchor

The owners and renters add up to the harmonized number of households
(`Insgesamt_Haushalte_Groesse_des_privaten_Haushalts_*_adj`). In addition, the published and harmonized totals of the rooms table are
used. The stage `topics8` writes these columns in every run from the raw data, and the prepared input files contain them as well.
Therefore, `derived_tenure = true` does not require a specific topic in `[harmonize].topics`.

`run_sanity` checks in every cell that the owners and renters add up to the harmonized households within 0.5. If
`HH_Seniorenstatus` is part of the run, they also have to agree with the total of this table within 0.5. In cells without a square, a
deviation from this second total is only reported and does not count as a violation.

### Vacant dwellings

The stage `vacancy` divides the dwellings of the rooms table into occupied and vacant ones in the same way, based on the published
vacancy rate (`Leerstandsquote`). The rule for squares and cells without a published rate is described in
[DATA.md](DATA.md#vacancy-columns-when-derived_vacancy--true).

---

## 6. Universe table

The topics count different objects, which are called *universes* here. Totals of different universes must neither be compared nor
be used as margins for each other.

| Universe | Germany, million | Topics |
|---|---:|---|
| Persons | 82.71 | `Familienstand`, `Geburtsland`, `Pers_Staatsangehoerigkeit`, `Pers_StaatsangGruppen`, `Pers_ZahlStaatsang`, `Pers_Religion` |
| Households | 40.24 | `Haushaltsgroesse`, `Lebensform`, `HH_Seniorenstatus`, `HH_Familientyp`, owners and renters |
| Families | 21.68 | `Fam_Groesse`, `Fam_TypNachKindern` |
| Buildings | 19.96 | `Heizungsart`, `Geb_Gebaeudetyp`, `Geb_AnzahlWohnungen`, `Geb_Baujahr`, `Geb_Energietraeger` |
| Dwellings A | 41.81 | `Raeume`, `Wohnflaeche`, occupied and vacant dwellings |
| Dwellings B | 43.11 | `Energietraeger`, `Whg_Gebaeudetyp`, `Whg_Heizungsart` |

The totals are the sums of the 10 km table. The census describes both groups of dwellings as dwellings in buildings with living
space and gives no reason for the difference of 1.3 million.

Within a universe, all topics have the same `*_adj` total in every cell. In cells without published households, the rule for
[hidden cells](#inhabited-cells-without-published-households) gives the tables of a universe the same expected total. The only
exception is `Geb_Gebaeudetyp`: where the dwellings are published, its hidden total is estimated from them, and the other building
tables keep their own value ([section 3](#buildings-by-type)).

---

## 7. Denoising of the 100 m cells (`[denoise]`)

The published counts of the census carry a small random shift, which protects individual persons. In a 100 m cell, the tables of
the ages, the household sizes and the number of households are therefore noisy (21 fields, called *targets* in the following), and
the fits of sections 3 and 8 would reproduce this noise. The stage `denoise` therefore follows after `merge` and replaces these
values by an estimate that uses all other published numbers of the cell. It is part of every run from the raw data unless it is
switched off. The settings are described in [CONFIG.md](CONFIG.md#denoise).

The estimate consists of two parts. First, each target is predicted from the surroundings of the cell and from its other tables.
Subsequently, the prediction is combined with the published count, and the more reliable of the two receives the higher weight.
Figure 6 of the [README](../README.md#regression-against-the-census-noise) shows both parts for one cell.

### Noise model

A published count is the true count plus a random shift, and the numbers 1 and 2 are never published (Figure 3). The model
distinguishes three cases:

- **True count of 0:** It is published as 0.
- **True count of 1 or 2:** It is published as 3 in one third or two thirds of the cases, respectively, and as 0 otherwise.
- **True count from 3 on:** It is published as 0, 3, 4 and so on, and differs from the true count by at most `noise_max_shift`.

In the third case, the mean shift is 0. With the standard deviation `sd` from the setting `noise_sd`, the variance is as follows,
where the addend of 1/12 results from the rounding to whole numbers:

```math
\sigma^2 = \mathrm{sd}^2 + \frac{1}{12}
```

<p align="center">
  <picture>
    <source media="(max-width: 600px)" srcset="assets/readme/noise-phone.svg">
    <img src="assets/readme/noise.svg" width="100%" alt="Chart of the published number for each true number from 0 to 8 under the noise model. A true 0 is always published as 0. A true 1 is published as 0 in 67 % and as 3 in 33 % of the cases, a true 2 the other way round. Larger numbers are shifted by up to four, and 1 and 2 are never published.">
  </picture>
  <br><b>Figure 3.</b> Published numbers for each true number of a cell under the noise model.
</p>

From a true count of `3 + noise_max_shift` on, i.e. from 7 on by default, no shift leads to 1 or 2. The shift is then a normally
distributed number with the standard deviation `sd`, which is rounded and limited to `noise_max_shift` in both directions. With the
default values, this limit lowers the variance by less than 1 %.

For smaller true counts, the shifts that would lead to 1 or 2 are left out. The remaining shifts `δ` receive probabilities
proportional to

```math
\exp\left(a \cdot \delta + b \cdot \delta^2\right)
```

where `a` and `b` are chosen so that the mean is 0 and the variance is `σ²`. Of all distributions that fulfill both conditions, this
one has the largest entropy and thus requires the fewest additional assumptions. By default, a true 3 is published as 0 in 14.7 %, as
3 in 51.1 % and as 4 in 25.5 % of the cases, and a true 4 is published as 0 in 4.6 % of the cases.

The mean shift of 0 is supported by the sums of the classes. In cells with a published total of 20 to 40, the published classes add
up to 0.09 less than the residents (both age tables, 732,861 cells) and to 0.18 less than the households (household sizes, 349,127
cells). Unbiased noise yields such values for cells that are selected by their published total. If a true 3 or 4 were never
published as 0, the sums would exceed the total. The probabilities for true counts from 3 on are derived from these assumptions and
are not official figures.

In the following, `P(p | t)` denotes the probability that a true count `t` is published as `p`. It is calculated exactly for published
counts from 0 to 8 and true counts from 0 to 24. From a published count of 9 on, the noise is treated as normally distributed.

### Estimate of a cell

#### Step 1: Expected count

For a cell with `n` residents, the expected count of a field `k` is `x_k = n · s_k`. The share `s_k` per resident is derived from the
surroundings of the cell, first from the 3 × 3 squares around it (`a_k`) and then from its own 1 km square:

```math
a_k = \frac{\max(A_k - p_k,\ 0) + 300 \cdot g_k}{\max(A - n,\ 0) + 300}
\qquad \text{and} \qquad
s_k = \frac{\max(Q_k - p_k,\ 0) + 60 \cdot a_k}{\max(Q - n,\ 0) + 60}
```

Here, `p_k` is the published count of the cell, `Q_k` and `Q` are the count and the residents of its 1 km square, `A_k` and `A` are the
sums of the 3 × 3 squares, and `g_k` is the share per resident in Germany. The published values of the cell itself are subtracted,
since the expected count is used to predict them. The numbers of the squares carry noise of their own, so that a difference can be
negative and is then set to 0. Due to the weights of 300 and 60 residents, sparsely populated surroundings are drawn closer to the
next larger area.

#### Step 2: Inputs

All published counts of the cell enter as the deviation from their expected count, divided by the spread that noise and chance cause:

```math
z_k = \frac{p_k - x_k}{\sqrt{\sigma^2 + x_k}}
```

Further inputs are

- six published averages of the cell minus those of its 1 km square, limited to ±60, each with a mark for missing values (share of
  foreign adults, floor area per dwelling and per resident, owner-occupancy rate, vacancy rate, rent per square meter),
- the logarithms `ln n` and `ln(1 + Q)` of the residents of the cell and of the square,
- the shares `s_k` of the targets, multiplied by 30, and
- a constant.

The published mean age and the published mean household size are never inputs, since the result is compared with them
([measurement](#measurement-and-acceptance)). A target is never an input of its own regression.

#### Step 3: Regressions

A ridge regression per target and size class predicts the deviation of the target from the inputs. The eleven size classes start at
3, 5, 7, 10, 14, 20, 30, 45, 70, 110 and 200 residents. With the inputs `z` and the coefficients `β`, the prediction is

```math
\hat{y} = \max\left(x + \sqrt{\sigma^2 + x} \cdot z^{\top} \beta,\ 0\right)
```

The ridge weight is 20 plus 0.002 per learning cell of the class. Two kinds of inputs are barred:

- Fields that count the same group as the target carry the same noise ([shared groups](#shared-groups)).
- In cells with fewer than 30 residents, the ten-year groups and the five age classes often contain the same persons. Therefore,
  neither of the two tables is used to predict the other one.

The regressions are learned from the cells of randomly selected 1 km squares, by default about 9 % of all squares (`learn_share`). Each
square receives one random number in the order of the sorted identifiers. The selection therefore depends neither on the order of the
rows nor on cells that are excluded from learning.

The number of households deviates from this step and from step 5 ([household total](#household-total)).

#### Step 4: Error of the prediction

The error variance of a prediction is `v = r · x`. The factor `r` is measured on the learning cells of each size class and target:

```math
r = \max\left(\frac{\sum \left[\left(\hat{y} - p\right)^2 - \sigma^2 \cdot \left(1 - \exp(-x)\right)\right]}{\sum x},\ 0.02\right)
```

The subtracted term is the noise of the published count itself. A true count of 0, which has the probability `exp(-x)`, is published
without noise.

#### Step 5: Combination with the published count

First, the error variance is raised to at least 0.05 plus a tenth of the prediction, i.e. `v' = max(v, 0.05 + 0.1 · ŷ)`. For published
counts from 9 on, the estimate is the mean of the prediction and the published count, weighted by the inverse of their variances:

```math
\frac{\hat{y} / v' + p / \sigma^2}{1 / v' + 1 / \sigma^2}
```

For published counts below 9, the noise is asymmetric. In this case, the estimate is the mean of all true counts `t` from 0 to 24 with
the weights

```math
P(p \mid t) \cdot \exp\left(-\frac{(t - \hat{y})^2}{2 v'}\right)
```

A count that is not published is treated as a published 0.

#### Step 6: Small cells and totals

- **Fewer than 6 residents, or no published number of households:** Both age tables are the mean of the estimate and the published
  classes, each scaled to the residents beforehand. Without any published class, the estimate is used alone.
- **No published number of households:** The number of households and all household sizes are 0. With `fill_hidden_cells`, the
  rule for [cells without published households](#inhabited-cells-without-published-households) replaces them afterwards.
- **No residents, or no 1 km square:** The published counts remain unchanged.

The household sizes do not add up to the number of households at this point. The fit of
[section 3](#3-trust-blended-downscaling-downscale_topic) enforces this sum.

### Shared groups

Two fields can count the same group, for example one family in one dwelling in one building. Such fields carry the same altered
number, so that one of them would pass its noise on to the other. The functions `shared_groups` and `same_group` therefore test for
each pair of fields how often both count the same group:

- **Compared fields:** Households, families, buildings and dwellings are compared with each other, and persons only with persons.
- **Cells:** The test uses the learning cells with at least 30 residents in which both published counts are at least 8. At least 300
  such cells are required.
- **Chance:** Equal counts also occur by chance, and more often than counts that differ by one, since the differences of two counts
  are most frequent at 0. The height of this peak is derived from the cells whose counts differ by one and by two.
- **Decision:** A field is barred if both fields count the same group in at least 5 % of the cells and if this share amounts to at
  least three standard errors.
- **Further step:** A household target also loses all fields that pass the same test with one of its barred fields, since they can
  carry the noise as well. This step is not repeated, and it does not apply to the ages.

With the smaller of both counts `m` and their absolute difference `d`, the share of cells with the same group and its standard error
are

```math
\text{share} = \frac{n_0 - c \cdot n_1}{D}
\qquad \text{and} \qquad
\text{error} = \frac{\sqrt{n_0 + c^2 \cdot n_1 / 2}}{D}
```

| Symbol | Meaning |
|---|---|
| `n_0` | Cells with `d = 0` and `m ≥ 9` |
| `n_1` | Half of the cells with `d = 1`, of which those with `m = 8` are counted half |
| `n_2` | Half of the cells with `d = 2` |
| `c` | Cube root of `n_1 / n_2`, at least 1 and at most `K_0 / K_1`. Without cells with `d = 2`, it is `K_0 / K_1` |
| `D` | All tested cells except those with `d = 0` and `m = 8` and half of those with `d = 1` and `m = 8` |

The product `c · n_1` is the number of equal counts expected by chance. It follows from the property of a peak of normal shape that
`ln(p_0 / p_1)` is a third of `ln(p_1 / p_2)`, where `p_0`, `p_1` and `p_2` are the frequencies of the differences 0, 1 and 2. `K_0` and
`K_1` are the probabilities that two independent shifts of the noise model differ by 0 and by +1, and their ratio is 1.133 by default.
The cells with `m = 8` are treated separately, since equal pairs start at a mean of 8, but pairs that differ by one only at 8.5. Where
larger counts rapidly become rarer, this alone would resemble a shared group.

The barred fields depend on the learning cells. They are stored in the model (`excluded`) and in the report (`excluded_pairs`).

### Household total

With `calibrated_households` (default), the number of households follows a rule of its own. It deviates in three points from the
other targets, which do not change:

| Point | Other targets | Number of households |
|---|---|---|
| Learning ([step 3](#step-3-regressions)) | A published 3 counts as 3 | A published 3 counts as 2.72 |
| Smallest error variance of the prediction ([step 5](#step-5-combination-with-the-published-count)) | 0.05 + 0.1 · `ŷ` | 0.05 + 0.45 · `ŷ` |
| Probabilities of the noise model ([step 5](#step-5-combination-with-the-published-count)) | For published counts below 9 | Only for a published 3. From 4 on, the weighted mean applies |

**Reason.** Step 4 measures the error of the prediction by comparing it with the published number of the cell. This requires that no
input knows this number. In small cells, two kinds of inputs do:

- **Missing averages.** The census hides the averages of a cell together with its number of households. In cells with fewer than 30
  residents, the floor area per resident is missing in 0.10 % of the cells with a published number and in 99.95 % of the others.
  The mark for the missing value therefore tells the regression that the number is at least 3. This is the larger part of the
  cause.
- **Linked tables.** In a small cell, several tables often count the same households and carry the same altered number. In cells with
  5 to 9 residents, the number of married couples equals the number of households in 60 % of the cells that show both. The test for
  [shared groups](#shared-groups) starts at 30 residents and does not detect these cases. Without these tables alone, the marks
  still raise the cells with a 3. Without both kinds of inputs, the surplus of these cells almost disappears (see **Alternatives**).

The prediction therefore resembles the published number more than the true one, and its measured error is too small. It received too
much weight. Like every regression, it pulls the cells towards the mean of similar cells: in Germany, it lies on average 0.47 above
a published 3 and 0.20 to 0.25 below a published number from 10 to 29. This raised the small cells, although a published 3 is too
high on average already, and lowered the larger ones. The scaling to the squares hardly changes this (by up to 0.04 households per
cell). Figure 4 shows the calculation for a cell with a published 3 whose other tables point to 4 households.

<p align="center">
  <picture>
    <source media="(max-width: 600px)" srcset="assets/readme/estimate-phone.svg">
    <img src="assets/readme/estimate.svg" width="100%" alt="Animated chart in three rows over the true numbers 0 to 8 of a cell. The first row shows how often each number is published as 3, the second one the prediction of 4 with its error, and the third one the product of both, which gives the estimate. With the error of 0.7 before the rule, the estimate is 3.76. With the error of 1.4 of the rule, it is 3.29.">
  </picture>
  <br><b>Figure 4.</b> Estimate for a cell with 3 published households whose other tables point to 4, before and with the rule.
</p>

**Constants.** The squares show how many households stand behind a published number on average
([section 9](#measuring-the-constants-again), standard errors of 0.007 to 0.011):

| Published households | 3 | 4 | 5–6 | 7–9 | 10–14 | 15–29 | 30 and more |
|---|---:|---:|---:|---:|---:|---:|---:|
| True minus published number | −0.28 | +0.05 | +0.01 | −0.14 | −0.05 | −0.01 | +0.03 |

A published 3 stands for clearly fewer households, since 1 and 2 are published as 3 as well. The deviation at 7 to 9 is half as
large, and the finished cells meet it without a correction (see **Effect**). For a published 4 or 5, the probabilities of the noise
model yield too many households. From 6 on, they make hardly any difference. The constants hold for the census of 2022 and the default
noise (`noise_sd`, `noise_max_shift`).

The factor 0.45 has the smallest error on 8,983 squares from which the regressions were learned, and on 37,343 other squares as
well. With 0.4 or 0.5, the error is larger by less than 0.1 %. The error is the mean squared difference between the square and the
sum of its cells after the mean deviation of each class of cells has been subtracted. It was measured on squares with 10 to 200
households, with the weights of the regression in section 9. Other forms of the smallest error variance, for example `σ²` or
1 + 0.3 · `ŷ`, change it by less than 1.5 % in either direction and leave more households in cells with 4 and 5.

**Effect.** The table shows the households per cell of the finished national files minus the expected number, i.e. the published
number plus the value above. In cells without a published number and with up to 20 residents, the expected number is that of
[their table](#inhabited-cells-without-published-households). The last column gives the households in a class of cells where they
do not belong, i.e. half the sum of the absolute deviations, of 40.2 million households.

| Published households | None | 3 | 4 | 5–6 | 7–9 | 10–14 | 15–29 | 30 and more | In a wrong class |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Without denoising (`v7_midctrl`) | +0.01 | +0.23 | −0.08 | −0.06 | +0.06 | −0.03 | −0.05 | −0.07 | 113,000 |
| With denoising, before both rules (`v6_midctrl_dn`) | −1.30 | +0.89 | +0.48 | +0.34 | +0.22 | +0.09 | +0.02 | +0.02 | 730,000 |
| With denoising, only the hidden cells corrected (`v7_midctrl_dn`) | +0.01 | +0.48 | +0.14 | +0.03 | −0.07 | −0.16 | −0.18 | −0.15 | 245,000 |
| **With denoising and both rules (`v8_midctrl_dn`)** | +0.03 | +0.18 | +0.02 | −0.03 | +0.02 | −0.05 | −0.06 | −0.06 | 95,000 |

Before both rules, 730,000 households were in a wrong class of cells. The rule for the hidden cells alone leaves 245,000: the cells
with 3 and 4 keep a surplus, and the cells from 10 on lack 0.15 to 0.18 households each. With both rules it is 95,000, i.e. less than
without denoising. The ages do not change, and the persons per household are as close to their published mean as before (error of
5.07 % in both files, without denoising 7.17 %).

**Alternatives.** They were compared on 1,447,708 cells: all squares used for learning, 40 % of the others and the area around
Braunschweig. The *surplus* is the mean deviation from the expected number in cells with 3, 4 and 5 published households. The *error
per cell* is the root of the mean squared deviation from the true number of households in cells with 3 to 19 published households.
It follows from a regression of the squared differences between the squares and their cells on the number of cells per class. The
factor 0.45 was not adjusted to the other approaches.

| Approach | Error per cell | Surplus | Assessment |
|---|---:|---:|---|
| Without denoising | 1.33 | 0.26 / −0.06 / −0.01 | For comparison |
| **The three points above (chosen)** | 1.08 | 0.21 / 0.05 / 0.03 | Among the smallest errors, and small cells are close to the expected number |
| None of them (`calibrated_households = false`) | 1.14 | 0.53 / 0.17 / 0.11 | Raises the small cells |
| A published 3 counts as 3 | 1.09 | 0.29 / 0.08 / 0.04 | One point less, but a larger surplus in cells with a 3 |
| Noise model for all counts below 9 | 1.08 | 0.20 / 0.14 / 0.11 | One point less, but a larger surplus in cells with 4 and 5 |
| No marks for missing averages, without the three points | 1.24 | 0.21 / 0.14 / 0.15 | Also removes real information: a missing average points to few households |
| No marks for missing averages, with the three points | 1.13 | 0.00 / −0.02 / 0.05 | Meets the expected numbers best, but has a larger error, and cells without a published number receive 0.05 to 0.07 households more |
| No tables of households, families, buildings and dwellings as inputs below 30 residents, without the three points | 1.13 | 0.60 / 0.22 / 0.10 | The marks still raise the cells with a 3 |
| Neither the marks nor these tables, without the three points | 1.18 | 0.05 / 0.16 / 0.11 | Shows the cause, but has a larger error than the three points |

**Limits.**

- **Cells with 5.** In the comparison of the alternatives, they are slightly further from the expected number than without denoising.
  In the finished files (**Effect**), they are closer to it.
- **Cells without a published number.** Since the cells of a square add up to its number, the households that the cells with a 3 give
  up pass to all other cells, also to these. In the national file, they hold 0.02 to 0.03 households more than without the rule,
  which was meant to add at most 0.02. The limit for [finished files](#acceptance-of-a-finished-file) is met.
- **City states.** In Berlin, Hamburg and Bremen, small cells still hold too many households, i.e. 0.1 to 0.2 more than expected with
  4 to 9 published ones. Among their cells with a published number, 3,300 households are in a wrong class, against 2,000 without
  denoising. In each of the other 13 states, there are fewer than without denoising.
- **Persons and household sizes.** The prediction follows from the residents of the cell. Since it receives less weight, the
  households agree less closely with the residents. In Germany, the persons
  [missing to the household sizes](DATA.md#contradictions-between-persons-and-household-sizes) rise from 3.10 to 3.47 million. Without
  denoising, they are 5.02 million.
- **Weight in larger cells.** The factor 0.45 also applies to large cells, although the cause lies in the small ones. Two measures
  disagree about it:
  - On the squares, a factor of 0.1 from 30 residents on has an error that is 1.3 % larger, and cells with 20 and more households
    lose 0.09 to 0.11 households each instead of 0.04 to 0.05. However, the squares show only roughly how much weight the
    prediction deserves in larger cells: they contain few of them, and the prediction also uses the number of the square
    ([step 1](#step-1-expected-count)).
  - The [hidden values](#measurement-and-acceptance) give the prediction more credit. In cells with at least 30 residents and 8
    expected households, the error variance of the estimate is 1.42 with the rule and 0.92 without it, compared with 2.0 for the
    published number. This measure is too optimistic if an input shares the noise of the number without being
    [detected](#known-limits).

  The rule errs on the side of caution: large cells stay closer to their published number and give fewer households away, but keep
  more of its noise.
- **Other targets.** The household sizes and the ages keep the steps above, although the same inputs can make their measured error
  too small as well.

### Use in the fits

The stage `ages_100m` fits the single ages to the estimated age classes, and `topics8_100m` fits the household sizes to the estimated
ones. In both cases, the numbers of the cell receive the full weight of 1. All household tables of `topics8_100m` and `extend_100m`
share the estimated number of households. The filling of
[cells without published households](#inhabited-cells-without-published-households) follows after the denoising: it chooses its
rows by the published counts, and a published cell that the denoising sets to 0 is not filled. As a result, the following columns of the 100 m file change:

- the single ages `AGE_*`, `M_AGE_*` and `F_AGE_*`, their age groups, and the sums `M_TOTAL` and `F_TOTAL`,
- the categories of all household tables, i.e. size, senior status, family type and life form,
- the adjusted totals of the households (`_adj`), and
- with `derived_tenure` the owners and renters, which add up to the adjusted households.

In the 1 km file, only the owners and renters (`EigentuemerHH_Tenure_1km-Gitter`, `MieterHH_Tenure_1km-Gitter`) can change, namely
through the [households beyond the rooms table](#households-beyond-the-rooms-table), whose number depends on the adjusted totals of the
cells. This concerns the squares that contain such households and the squares without a rate, since these households enter the mean
rate that is assigned to them.

The published age tables and the totals of the households without `_adj` remain unchanged. The same applies to all other tables, i.e.
persons by marital status or country of birth, buildings, dwellings and vacancy.

### Measurement and acceptance

**Hidden values.** The error of the estimate is measured on cells that were not used for learning. For each target, the cells with at
least 30 residents and an expected count of at least 8 are used. The noise of a published count is treated as independent of its
prediction. Therefore, the error variance `V` of the prediction and the error variance `R` of the estimate are

```math
V = \overline{(\hat{y} - p)^2} - \sigma^2
\qquad \text{and} \qquad
R = \max\left(\overline{a^2 \cdot \left[(\hat{y} - p)^2 - \sigma^2\right]},\ 0\right) + \overline{(1 - a)^2} \cdot \sigma^2
\qquad \text{with} \qquad
a = \frac{\sigma^2}{v' + \sigma^2}
```

`a` is the weight that the prediction receives in the mean of [step 5](#step-5-combination-with-the-published-count), for the number
of households according to [its own rule](#household-total). Without the prediction, `R` would be `σ²`, i.e. the noise of the
published count.

If `V` is negative for a target with at least 150 such cells, the prediction follows the noise of the hidden values, because an input
counts the same group. In this case, the stage stops with a `SharedNoiseError`.

**Mean age (M1).** The computed mean age of the cells is compared with the published one, which does not enter the calculation. M1 is
the mean absolute difference, weighted by the residents, after the mean difference of the area has been subtracted.

**Persons per household (M2).** The published mean household size is the number of residents divided by the number of households, and
the estimate uses both. M2 therefore only shows whether household sizes and residents fit together. It does not show whether the
estimate is closer to the truth, and it has no limit.

**Acceptance.** The following command applies the procedure to the raw tables, with a large area excluded from learning. Subsequently,
both fits are computed in three test areas, once with the published and once with the estimated values:

```bash
uv run python -m tools.denoise_check --raw data/raw --out data/outputs/denoise-check
```

The exit code is 0 if all limits hold. A target with too few hidden values and an area without a result count as violations. The areas
and limits are defined in `tools/denoise_check.py`. Two further results are given for information only. The first one is the chance
spread of the difference in M1 for cells without a published number of households (bootstrap). The second one is a control of the
test for shared groups with pairs that cannot share a group, i.e. ages against families, buildings and dwellings. On 22 December 2026,
no shared group was found among 965 such pairs, with a mean share of −0.2 %.

### Check in the other federal states

The procedure was selected in three areas around Braunschweig. To examine whether the effect also occurs elsewhere, the national
files without and with denoising (`v7_midctrl` and `v8_midctrl_dn`) were compared with the published mean age:

| Error of the mean age (M1) | 100 m cells | Without denoising | With denoising |
|---|---:|---:|---:|
| Germany without Lower Saxony | 2,671,801 | 2.33 years | 1.58 years |
| Lower Saxony | 416,047 | 3.28 years | 2.22 years |

The error decreases by 32 % in both parts. It also decreases in each of the other 15 federal states and in all of their 355 districts.
The comparison refers to the ages of the cells and not to a finished synthetic population. Its limits and the script are documented
in the [design note](superpowers/specs/2026-12-22-census-denoising-and-household-swap-design.md) (section 2.5, in German). Figure 8 of
the [README](../README.md#regression-against-the-census-noise) shows the distribution of the error over Germany. It originates from a
[separate calculation](../tools/readme_figures/README.md#origin-of-the-numbers) for Germany as a whole.

### Known limits

- **Trace of the noise of the cell.** The number of the 1 km square, from which the published count of the cell is subtracted in step 1,
  has noise of its own. A weak trace of the noise of the cell therefore reaches its prediction. If the other cells of the square were
  added up instead, dense squares would contain considerably more noise.
- **Undetected shared groups.** A field that counts the same group without being detected remains an input. The estimate then stays
  closer to the published count, and the measured error of the household targets is somewhat too small, whereas M1 is not affected.
  Only the number of households has a [rule](#household-total) for this. The test does not detect
  - groups that are only shared in cells with fewer than 30 residents or at counts below 8,
  - pairs with fewer than 300 cells, a share below 5 % or a share below three standard errors (for example, the dwellings in
    buildings with 13 or more dwellings and all households are the same group in about 3 % of the cells), and
  - part of the share if counts from 8 on rapidly become rarer, as for large households. In exact calculations for independent counts,
    the share amounted to values between −9 % in the steepest case and +0.1 % instead of 0.
- **Few learning cells.** The factor `r` of step 4 is measured on the learning cells themselves. With fewer than 100,000 learning cells,
  it is too optimistic, and shared groups can remain undetected. In this case, the log contains a warning. Size classes with fewer than
  300 learning cells are not learned, and their prediction is the expected count of step 1, again with a warning.

---

## 8. Residents by age and sex

### Residents of the squares and cells

Several tables publish the number of residents of a square or cell, and their numbers can differ. The stage `totals` uses the number
that occurs in most of the tables, and in the case of a tie the one closest to the median. Subsequently, the 1 km squares are
scaled to the 10 km squares and the 100 m cells to the 1 km squares, as described in
[section 1](#1-total-adjustment-make_child_totals_adj). In 413 inhabited squares, no cell has a published number of residents. Their 518
cells are only listed in other tables, for example on dwellings or households. The 1,810 residents of these squares are therefore
divided equally among the cells.

### People that do not fit between the levels

The census alters each level on its own. As a result, an inhabited 100 m cell can lie in a 1 km square with 0 residents (188 cells
with 580 persons in Germany), and an inhabited square can have no 100 m cell at all (741 squares with 2,749 persons). The totals of
the 1 km level are kept in both cases. The cells therefore receive 0 residents, and the residents of the squares are missing at
100 m. The stage `ages` logs both numbers.

### Residents outside private households

According to the census, 1,489,205 persons live outside private households, in homes, dormitories and similar institutions. No grid
table shows where. With `residents_outside_households` (default), the stage `extend` adds the column `Pers_ausserhalb_HH_100m-Gitter`
to the 100 m file. It estimates the residents of a cell who live outside private households from published numbers of the same
cell. The column exists at 100 m only. For a 1 km square, the number is the sum of its cells.

The rule uses the published residents, the published households and the published average household size. It runs on every row,
also on cells without a square, and takes the numbers as published, before any denoising:

- **Cell with households and at least 10 residents:** `d = residents − round(average size × households)`. If `d ≥ 6`, the
  value is `d`, otherwise 0. The average size is rounded to the two decimals in which it is published. If it is missing, the value is 0
  (9,151 cells with 28,311 households).
- **Cell with households and fewer than 10 residents:** 0.
- **Cell without published households:** up to 15 residents, the value is 0. With 16 to 20 residents, it is the residents minus
  8.5. Above 20 residents, all residents count.
- **Limit:** The value is at most the adjusted residents of the cell (`POP_TOTAL_100m_adj`).

The adjusted residents of the file still include these persons. The column states how many of them live outside private
households. The household tables count private households only.

The thresholds were chosen on one half of the 10,786 municipalities, against the official number of each municipality (census
table 1000A-2081, residents minus persons in private households), and tested on the other half. The estimate sums to 1,431,784 of
1,489,205 persons (96 %), and the municipalities deviate by 6.3 % in absolute terms. In cells with 3 to 12 residents and without a
household count, the municipalities confirm no person (0.1 ± 0.2 %). Above 20 residents, they confirm 92 to 96 %. Three
approaches were compared:

| Approach | For | Against |
|---|---|---|
| **Difference between residents and household size (chosen)** | Uses only published numbers of the same cell, matches the municipalities | Small homes below 6 persons stay invisible |
| Also scale to the number of the municipality | Exact sum per municipality | Needs a further input file, and the rest spreads over cells for which nothing speaks |
| Homes from a register of buildings or addresses | Exact location | New data source without the number of persons |

The values are estimates, and a 0 does not show that nobody lives outside a private household in the cell. The
[comparison with the municipal tables](#comparison-with-the-municipal-tables) checks the sum per municipality.

### Single ages (`ages` stage)

The census publishes age classes instead of single years. The stage divides them into the ages 0 to 100, first from Germany to the
10 km squares, then to the 1 km squares, and finally to the 100 m cells. Each step starts from the ages of the area above and fits
them to the classes that are published for the square or cell itself:

| Published table | Classes | Level |
|---|---|---|
| Five classes | under 18, 18–29, 30–49, 50–64, from 65 | 10 km, 1 km, 100 m |
| Ten-year groups | under 10, 10–19, …, 70–79, from 80 | 10 km, 1 km, 100 m |
| Eleven fine groups | under 3, 3–5, 6–9, 10–15, 16–18, 19–24, 25–39, 40–59, 60–66, 67–74, from 75 | 10 km, 1 km |

The fine groups (`fine_age_groups`) describe how the classes of the other two tables are divided further inside a square, for example
the persons aged 10 to 17 into the ages 10 to 15 and 16 to 17. Without them, this division would be the one of the area above.

The fit does not use them at 100 m. At this level, eleven classes represent a handful of persons, so that the table mainly consists
of census noise and would make the ages worse if it were fitted directly
([measurements](superpowers/specs/2026-12-23-fine-age-groups-design.md)). In addition, the denoising
([section 7](#7-denoising-of-the-100-m-cells-denoise)) has no corrected values for them. The cells therefore first receive the
division of their 1 km square. CleanCensus 2022 then uses the table as a [second measurement](#second-measurement-of-the-cell-ages).

The fit follows the scheme of [section 3](#3-trust-blended-downscaling-downscale_topic), but it scales whole age classes instead of
single categories. At 10 km, the published classes count with 99 %. At 1 km and 100 m, their weight depends on the number of
residents `t`:

```math
w = 0.40 + 0.60 \cdot \min\left(1, \frac{t}{100}\right)
```

With denoising, the classes of the 100 m cells count in full.

### Second measurement of the cell ages

The table of the eleven fine groups counts the persons of a cell once more, with noise of its own. The national build of
[CleanCensus 2022](CONFIG.md#national-build) combines it with the finished ages (`fine_ages.py`). For a cell, let $x$ be the
fitted persons in the sixteen age intervals between the borders of the ten-year and the fine groups, $H$ the matrix that adds them
up to the eleven groups, and $y$ the published numbers, with 0 for a dash. The new estimate is the best linear one:

```math
x' = x + V H^\top \left(H V H^\top + R\right)^{-1} (y - Hx)
```

<p align="center">
  <picture>
    <source media="(max-width: 600px)" srcset="assets/readme/second-count-phone.svg">
    <img src="assets/readme/second-count.svg" width="100%" alt="Animated ages of an invented cell that follow the numbers of the second age table group by group.">
  </picture>
  <br><b>Ages of an invented cell</b> before and after the second measurement, and the gain in Germany.
</p>

$R$ is the noise of the published numbers, $2.0 \cdot (1 - e^{-Hx})$ per group, since a true zero is published without noise.
$V$ is the error of the fitted ages. It has two parts, and this matters: the total of a ten-year group is known well, its division
into single ages is not. If every group is treated alone, the ages get worse.

| Part of the error | Variance |
|---|---|
| Total of a ten-year group with $M$ persons | $\min(0.3 M, 1.4)$ |
| Division inside a ten-year group | $0.7$ per person |
| Total of the cell | $0$, the residents are fixed |

Inside an interval, the single ages keep their proportions. No interval falls below 2 % of its former value. Afterwards the cells of
a square are scaled until every age has the persons of the square again and every cell its residents. Men and women change like the
age itself, and all age groups of the file follow. Cells without published residents and cells without a square stay as they are and
do not enter the totals of their square. Only the squares keep their persons per age. Where a square lies in two municipalities, a
few persons of an age can move from one to the other.

The published mean age is no input of any step, so that it can judge the result. The sources of the constants, the gain by cell size
and state and the tables that brought no gain are documented in the [design note](superpowers/specs/2026-12-31-cleancensus-2022-design.md).

### Age by sex (`gender` stage)

Each age of a cell is divided into men and women with the male share of this age in the municipality (table 1000A-2027). The national
share of the age is used in two cases:

- The table lists neither men nor women of this age in the municipality. A dash can mean "nobody" or "not published" and therefore
  says nothing about the share.
- The cell lies in no municipality of the table.

The number of persons concerned is logged. Inhabited cells without a square have no ages from the fit. They receive the ages of
their municipality before they are divided in the same way.

The share of men agrees with the official municipal table (Regionaltabelle Demografie) for Germany (49.2 %) but not for each small
municipality. In the national file `v7_midctrl`, it deviates by 2.1 percentage points on average in municipalities with fewer than
1,000 residents and by 0.2 percentage points in those with 2,000 residents or more.

The boundaries of the municipalities refer to 1 January 2022, whereas the tables refer to 15 May 2022. The keys that changed in
between (Schwedt/Oder, Pinnow) are converted in the stage `gemeinde`.

---

## 9. Checks from outside and constants

### Comparison with the municipal tables

The regional tables of the census (`Regionaltabelle_*.xlsx`) give the households, dwellings and ages of every municipality. They do
not enter the harmonization, so that they are a check from outside. Their household numbers come from the same census, however.
The comparison therefore tests the distribution in space and not the census itself. The tool compares a finished 100 m file with
these tables:

```bash
uv run python -m tools.check_municipalities data/outputs/zensus2022_grid_100m_de_<version_tag>.parquet \
    --tables data/raw/regionaltabellen --persons 1000A-2081_de_flat.zip --out check.csv
```

For each table, the tool sums the classes of the cells by municipality and scales them to the total of the municipality in the
table. The tables are household size, living arrangement, family type, senior status, owners and renters, rooms, energy source and
age in eleven groups. The measure is the share in the wrong class: with the shares `p_c` of the cells and `p_o` of the table, it
is the sum over all municipalities of `T · ½ · Σ |p_c − p_o|`, divided by the sum of the table totals `T`. The tool gives it for all
municipalities and for four size classes by the residents of the municipality: below 500, 500 to 2,000, 2,000 to 10,000 and above
10,000. A municipality that is in only one of the two sources is counted and named, not scored. A table or column that is
missing is named and skipped.

The tables do not give every class for every municipality. A class without a number counts as 0, and the municipality is still
scored. This concerns 8,139 of the 10,786 municipalities for the living arrangement and 9,519 for the energy source, so that leaving
them out would leave out most of the table. In small municipalities, a part of the share in the wrong class is therefore only the
missing number, and its level is too high. The missing numbers are the same for every cell file, so that the comparison of two
files is not affected. For each table, the log gives the number of these municipalities and their share in the total of the table.

With `--persons` (table 1000A-2081), the tool also compares the persons outside private households
([section 8](#residents-outside-private-households)). The official number is the residents of the municipality minus the persons in
private households. The result is the sum of both numbers and the absolute deviation, i.e. the sum of the absolute differences per
municipality divided by the sum of the official numbers. A second cell file (`--compare`) stands next to the first, and the
difference of the second minus the first is printed per table. The output is the log and a CSV file with one row per file and table.

### Comparison of the ages with a city register

The grid tables and the municipal tables come from the same census. The population register of the city of Braunschweig is a
different source. It counts the residents of 60 districts in ten age groups. The mean of the tables for 2021 and 2022 was compared
with the finished files, each cell being assigned to the district that contains its center.

| Residents in the wrong age group, 60 districts | Share |
|---|---:|
| Age structure of the whole city in every district | 10.7 % |
| Age structure of the 1 km square in each of its cells | 3.4 % |
| **`v7_midctrl`** | 2.2 % |
| **`v8_midctrl_dn`** | 2.1 % |
| Register 2021 against register 2022 | 1.6 % |

- **Whole city:** 252,862 residents against 252,028 in the register. Every age group lies within 0.9 percentage points.
- **Largest deviation:** ages 25 to 34 are too rare in five central districts with many young adults, by 3 to 4 points
  (for example 24 % instead of 28 %). Part of it is a shift to ages 35 to 44. No age table of the grid divides the ages 30 to 39,
  so that the pipeline has to estimate how they are divided. With both groups taken together, the error is 1.6 and 1.5 %.
- **Limits:** the comparison covers one city. Register and census count residents differently, and the borders of the districts
  cut cells.

Source: Stadt Braunschweig, Referat 0120.12, small-scale residents and borders of the 60 districts
([open data portal](https://opendata.braunschweig.de/), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)), own evaluation.
The tables are not an input of the pipeline and not part of this repository.

### Acceptance of a finished file

The rules of this page were accepted for a finished national file, with and without denoising, if the following limits hold. A rule
that misses its limit is examined and not accepted with a shifted limit.

| Check | Limit | Finished national file |
|---|---|---|
| Checks of the stage `sanity` | No failure | Met |
| All four switches off, with denoising also `calibrated_households` | Every column equals the file of the former fit (tested on the Braunschweig region with real data) | Met in all 343 columns at 1 km and all 578 at 100 m, with and without denoising |
| Cells without a household count and up to 12 residents | In every class of residents, 95 to 105 % of the households of the table | Met: 98.6 to 101.4 %, with denoising 100.2 to 103.5 % |
| Cells with 3 published households | At most 3.1 households on average | Met: 2.95, with denoising 2.90 |
| Comparison with the municipal tables | No table is more than 2 % (relative) worse than in the former fit, and the mean over all tables is better | Met: mean 0.3867 → 0.3843 %, with denoising 0.3877 → 0.3839 %. The largest loss is 0.5 % (owners). With denoising, no table is worse |
| Persons missing to the household sizes ([DATA.md](DATA.md#contradictions-between-persons-and-household-sizes)) | Fewer than in the former fit (6.52 million, with denoising 4.65 million) | Met: 5.02 million, with denoising 3.47 million |
| Residents outside private households | Sum 1.40 to 1.49 million, absolute deviation of the municipalities at most 7 % | Met: 1.44 million, 6.4 % |
| Consistency rules for one-person households, couples, single parents and others | No deviation at 1 km and 100 m (the report starts at 0.00001 households plus a millionth of the value) | Met |
| Expected owners | In every row of the [table](#expected-owners), the sum of the finished cells lies at most 10 % or at most 0.1 owners per cell from the rule. The share for Germany lies between 43.6 and 44.0 % | Missed in two rows, with denoising in one, see below. Share for Germany 43.8 % |

The values without denoising belong to the file `v7_midctrl`, those with denoising to `v8_midctrl_dn`.

The former file has 43.8 % owners. Before the fit, the rule gives 43.8 % at 1 km and 43.5 % at 100 m.

**Missed limit.** In cells with a dash, fewer than 30 households and no rented dwelling, the file holds 18 % more owners than
the rule, i.e. 0.22 per cell (with denoising 18 %). In cells with households that the quote table does not list, it holds 10.1 %
more (0.18 per cell, with denoising 9.7 %). The limit was not moved, and the cause was examined. The cells have to add up to the
owners of their square. About 60 % of the surplus lies in squares with fewer than 30 households, mostly with a rate of 100 %, so
that their cells with a dash receive owners as well. The rest arises because the cells with a medium share take up most of what
a square still lacks. The surplus therefore comes from the numbers of the square, whereas the rule describes the average of all
cells of a kind.

### Measuring the constants again

All constants of the rules for small cells were measured on the census tables themselves, and the tool
`tools/small_cell_constants.py` repeats the measurement. It changes nothing and prints the numbers of the tables in this page:

```bash
uv run python -m tools.small_cell_constants --merged data/work --quotes data/raw/z22 --out constants.json
```

`--merged` is the folder with `01_merge_100m.parquet`, `01_merge_1km.parquet` and `01_merge_10km.parquet`. `--quotes` holds the
raw owner rates as `<level>/owner_occupier_0.parquet`, in which a dash is a row without a number.

The census hides counts of 1 and 2, but it hides a 1 km square almost never. The difference "number of the square minus the sum of
its 100 m cells" therefore shows on average what is missing in the cells. A weighted regression of this difference on the number of
cells per group gives the expected content of one cell of the group. The measurement uses 129,747 squares with 30 to 3,000
residents and at least 10 households. For the owners, it uses 126,758 squares, since squares with cells of a home are left out. The
weight of a square is 1 / (2 + 1.6 · cells), and for the owners 1 / (4 + 3 · cells). The groups depend only on numbers of the cell
and never on the result of its square. Rules with constants were fitted on one half of the squares and tested on the other half.

The **error per square** in the tables of this page is the mean square of the difference between the number of the square and the
sum of its cells, before any fit, weighted by the number of cells. Smaller is better. Zero cannot be reached, since every published
number is perturbed.

The tool measures the totals of the hidden cells by residents, the household sizes (shifted as described in
[section 3](#inhabited-cells-without-published-households)), the profile of every table, the share of couples without
children, the buildings of another type in hidden cells, the profile of the buildings by type, and the owners by kind of row. The
totals, the sizes and the profiles have to agree with the tables of this page to the last digit. The supplements of the owners are
rounded: the tool prints the fitted value with its error next to the constant of the rule. The module `cleancensus/hidden_cells.py`
holds the totals, sizes and profiles, and `cleancensus/expected_owners.py` the constants of the owners.

For the [household total](#household-total) of the denoising, the tool measures how many households stand behind a published number.
The factor 0.45 of this rule is not measured by the tool.
