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
| [3. Trust-blended downscaling](#3-trust-blended-downscaling-downscale_topic) | Fit of the categories, weights of the tables, topics with two levels |
| [4. Orphan imputation](#4-orphan-imputation-impute_orphan_rows_100m) | Cells without a square |
| [5. Tenure derivation](#5-tenure-derivation) | Owners and renters, vacant dwellings |
| [6. Universe table](#6-universe-table) | Units of the tables and their totals |
| [7. Denoising](#7-denoising-of-the-100-m-cells-optional-denoise) | Optional correction of the census noise |
| [8. Residents by age and sex](#8-residents-by-age-and-sex) | Residents, single ages, age by sex |

---

## Overview

Each topic is harmonized on its own and from coarse to fine, i.e. first from the 10 km squares to the 1 km squares and then from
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
(`run_sanity`) follows after all topics.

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
    <img src="assets/readme/trust.svg" width="100%" alt="Line chart of the weight that the numbers of a cell have in its fit. In most tables the weight rises from 40 % to 100 % at five cases per category. For owners and renters it rises from 80 % to 100 % at ten cases, and for dwellings and buildings by type it is close to 100 % in every cell.">
  </picture>
  <br><b>Figure 1.</b> Weight of the numbers of a cell depending on the size of the cell.
</p>

With the standard parameters `w_min = 0.40` and `t_pc = 5`, the published numbers of the smallest cells count with 40 %. They count
in full if the cell has at least five cases per category (Figure 1). The following tables deviate from this standard:

| Table | Weight of a child with the total `t` | Switch |
|---|---|---|
| Standard | `0.40 + 0.60 · min(1, t / (5 · K))` | – |
| Dwellings by building type, buildings by type | `0.999` | `full_weight_dwelling_types`, `building_types_from_dwellings` |
| Owners and renters at 100 m ([section 5](#100-m-downscaling)) | `0.80 + 0.20 · min(1, t / 20)`, at most `0.999` | `owner_quote_dash_as_zero` |
| Vacant dwellings at 100 m ([DATA.md](DATA.md#vacancy-columns-when-derived_vacancy--true)) | Standard, at most `0.999` | `vacancy_gaps_from_households` |
| Denoised household sizes at 100 m ([section 7](#7-denoising-of-the-100-m-cells-optional-denoise)) | `1` | `[denoise] enabled` |

The single ages have weights of their own ([section 8](#single-ages-ages-stage)). All parameters are fixed in the code and
deliberately not part of the configuration, so that runs remain comparable across studies.

### Dwellings by building type

Building types cluster, so that the mix of a square says little about one of its cells. With `K = 10`, the standard weight would
pull every cell below 50 dwellings toward this mix and place apartments in cells that only have one-family houses.
`Whg_Gebaeudetyp` therefore uses `w = 0.999` in every cell and at both levels (`full_weight_dwelling_types`; `false` restores the
former fit). The remaining 0.1 % keeps every type possible in every cell, since the raking cannot always meet the sums of the
square with a weight of exactly 1. A cell without any published type receives what the other cells of its square leave over.

For the household tables, in contrast, the pull toward the square improves the result. The test, its numbers and the rejected
alternatives are documented in the [design note](superpowers/specs/2026-12-23-own-dwelling-types-design.md).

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

Published numbers enter the fit without changes, and cells without a square keep their published values. Since the other building
tables have no estimated totals, the adjusted total of `Geb_Gebaeudetyp` differs from theirs. This also holds for the neighbors of
a filled cell, which make room for it. The sanity check therefore only compares cells with a published total, scaled per square,
whereas the sums of the squares are checked for every table.

The estimate requires published dwellings. After a fit, nearly every cell has a trace of every type, so that the output of an
earlier run is refused as input. The test, its numbers and the rejected alternatives are documented in the
[design note](superpowers/specs/2026-12-23-building-types-from-dwellings-design.md).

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

Since the rows are scaled last, the totals of the children are met exactly except for rounding, whereas the sums of the categories
are met approximately. If the raking stops at its limit, a warning in the log names the number of parents and the largest
remaining deviation. A row that misses its total by more than 0.02 % stops the run.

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

---

## 4. Orphan imputation (`impute_orphan_rows_100m`)

An *orphan* is a 100 m cell whose 1 km square is missing in the table of the 1 km squares. Since these cells have no parent, they
keep their published total, and their categories are derived as follows:

| Case in the log | Published numbers of the cell | Categories |
|---|---|---|
| A | Total and categories | Published categories, scaled to the total |
| B | Total, but no category | Shares of the topic in all other 100 m cells |
| Z | No total | 0 |

---

## 5. Tenure derivation

The census publishes the owner-occupancy rate (`Eigentuemerquote`) of the squares and cells as a percentage. The stage `tenure`
derives the number of owner and renter households from it.

### Quote semantics

The published table contains three cases. Its description explains the dash with "= exactly zero or changed to zero" (Destatis,
data set description of the table "Eigentümerquote in Gitterzellen").

| Raw table | Meaning | 100 m cells with households (published counts) | Treatment |
|---|---|---|---|
| Number | Owner share of the cell | 32.1 M households | Own value |
| Listed with a dash | No owner, or so few that the census noise removed them | 392,754 cells, 7.16 M households (harmonized: 7.27 M) | Own value of 0 owners |
| Not listed | No value | 49,233 cells, 0.3 M households | Rate of the surrounding square |

The last two cases look the same in the merged tables (first NaN, then 0). Therefore, `tenure` reads the raw table
`data/raw/z22/{level}/owner_occupier_0.parquet` itself and downloads it if it is missing.

`[harmonize] owner_quote_dash_as_zero = false` treats every 0 as a missing value, as earlier versions did. In this case, rental
blocks receive owners at the rate of their square, and the other cells lose them. The evidence, the test behind the rule and the
rejected alternatives are documented in the [design note](superpowers/specs/2026-12-23-owner-quote-dash-design.md).

### 1 km parent build

For squares with a rate `q` (a number, or a dash with `q = 0`) and `HH` households, the owners and renters are

```math
O = \frac{q}{100} \cdot HH \qquad \text{and} \qquad R = HH - O
```

Squares that have households but are not listed receive the mean rate of the other squares in their 10 km square, weighted by the
households. If none of these squares has a rate, the national mean is used.

A square without a number, i.e. listed with a dash or not listed, contains at least the owners that its own cells publish, since
the noise can remove the few owners of a square but leave those of a cell.

### Households beyond the rooms table

The rate is the share of owner-occupied dwellings in all occupied dwellings of residential buildings, without dormitories and
homes (Destatis, data set description of the table "Eigentümerquote in Gitterzellen", as recorded in ADR-0202 of eqasim-bs). The
rooms table (`Insgesamt_Wohnungen_Wohnungen_nach_Zahl_der_Raeume_*`) represents these dwellings here. However, some cells have
clearly more households than this table has dwellings, i.e. at least 10 more in the published and in the harmonized counts. For
these cells, the calculation consists of three steps:

1. The households beyond the rooms table are taken out of the cell and of its 1 km square.
2. The rate, the mean rates and the downscaling only use the remaining households, at both levels. If only the 100 m cells were
   capped, the owners of the square would be pushed into other cells.
3. The households that were taken out are added to the renters.

The published tables contain 13,164 such cells with 461,943 households beyond the rooms table, i.e. 1.2 % of the 39.6 M households
in the 100 m table. In 12,209 of these cells, the table of the dwellings by building type lists at least as many dwellings as
households. Most of these households therefore probably live in dwellings that the rooms table leaves out. Dormitories are one
candidate, but no table names these dwellings.

It is assumed that all of these households rent, since no census table contains their tenure. Owner-occupiers among them are
therefore missed. In the opposite direction, the rooms table can contain dwellings that the rate does not cover, and their
households keep the rate. The net error is unknown.

The threshold of 10 excludes small counts that are altered or not published. It has to hold for the published counts as well,
since the scaling to the 1 km total can increase the difference in a single cell.

### 100 m downscaling

At 100 m, the owners and renters are derived from the rate of the cell, where a dash counts as 0. They are fitted to the owners and
renters of the square as described in [section 3](#3-trust-blended-downscaling-downscale_topic). The rate of the cell has a higher
weight than the published numbers of the other household tables:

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

### Universe and anchor

The owners and renters add up to the harmonized number of households
(`Insgesamt_Haushalte_Groesse_des_privaten_Haushalts_*_adj`). In addition, the published and harmonized totals of the rooms table are
used. The stage `topics8` writes these columns in every run from the raw data, and the prepared input files contain them as well.
Therefore, `derived_tenure = true` does not require a specific topic in `[harmonize].topics`.

`run_sanity` checks that the owners and renters add up to the households within 0.5 in every cell, and compares them with the
households with seniors if `HH_Seniorenstatus` is part of the run. Deviations from the latter table are
only reported for cells without a square.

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

Within a universe, all topics have the same `*_adj` total in every cell. The only exception is `Geb_Gebaeudetyp`, whose hidden
totals are estimated ([section 3](#buildings-by-type)).

---

## 7. Denoising of the 100 m cells (optional, `[denoise]`)

The published counts of the census carry a small random shift, which protects individual persons. In a 100 m cell, the tables of
the ages, the household sizes and the number of households are therefore noisy (21 fields, called *targets* in the following), and
the fits of sections 3 and 8 would reproduce this noise. With `[denoise] enabled`, the stage `denoise` follows after `merge` and
replaces these values by an estimate that uses all other published numbers of the cell. If it is switched off, all results remain
unchanged. The settings are described in [CONFIG.md](CONFIG.md#denoise).

**Noise model.** A published count is the true count plus a shift, and 1 and 2 are never published.
A true 0 stays 0; a true 1 or 2 is published as 3 (probability 1/3 and 2/3) or as 0. From a true 3 on
the published values are 0, 3, 4, … at most `max_shift` away (Figure 2). The mean shift is 0 and the noise
variance is `σ² = sd² + 1/12`:

<p align="center">
  <picture>
    <source media="(max-width: 600px)" srcset="assets/readme/noise-phone.svg">
    <img src="assets/readme/noise.svg" width="100%" alt="Chart of the published number for each true number from 0 to 8 under the noise model. A true 0 is always published as 0. A true 1 is published as 0 in 67 % and as 3 in 33 % of the cases, a true 2 the other way round. Larger numbers are shifted by up to four, and 1 and 2 are never published.">
  </picture>
  <br><b>Figure 2.</b> Published numbers for each true number of a cell under the noise model.
</p>

- From a true `3 + max_shift` on (7 with the defaults) no shift leads to 1 or 2. The shift is
  `round(N(0, sd))`, clipped to `±max_shift`; with the defaults the clipping lowers the variance by
  less than 1 %.
- Below that, the shifts `k` that lead to 1 or 2 are left out. The others have probabilities
  proportional to `exp(a·k + b·k²)`, with `a` and `b` such that the mean is 0 and the variance `σ²`.
  Of all distributions that meet these two conditions, this one assumes the least (largest entropy).
  With the defaults a true 3 is published as 0 in 14.7 %, as 3 in 51.1 % and as 4 in 25.5 % of the
  cases, a true 4 as 0 in 4.6 %.

The evidence for the mean shift of 0 is the sum of the classes: in cells with a published total of 20
to 40 the published classes add up to 0.09 less than the population (both age tables, 732,861 cells)
and 0.18 less than the household total (household sizes, 349,127 cells), as unbiased noise gives
for cells chosen by their published total, while the sums would be above the total if a true 3 or 4
never became 0. The shares for true counts from 3 on are calculated from these assumptions; they are not
official figures.

For published values 0..8 the table `P(published | true)` is exact (true values 0..24); from 9 on the
noise is taken as normal. `sd` and `max_shift` are config keys; which values are possible is in
[CONFIG.md](CONFIG.md#denoise).

**1. Local profile.** For a cell with population `n` and a count field `k`, the expected count is
`n · s_k`, where `s_k` is the share per inhabitant in the *rest* of the cell's km square (the km
value minus the cell's own published value), shrunk toward the rest of the 3×3 km area
(weight 60 inhabitants) and that toward the national share (weight 300 inhabitants). The
rest is floored at 0, because the km values carry noise of their own.

**2. Features.** All count fields enter as `z = (own − expected) / sqrt(σ² + expected)`.
Further inputs: the published averages minus those of the km square (clipped at ±60) with
a missing flag, `log n`, `log(1 + population of the km square)`, 30 × the profile of the
targets, and a constant. The published mean age and mean household size are never inputs,
because the result is compared with them (see *Acceptance*). A target is never an input of its own regression.

**3. Regressions.** One ridge regression per target and per size class of the cell's
population (lower edges 3, 5, 7, 10, 14, 20, 30, 45, 70, 110, 200), ridge weight
`20 + 0.002 · cells`. Fields that count the same group as the target are barred as inputs (see
*Shared groups* below), and in small classes the ten-year and the five-class age table bar each
other. The prediction is
`ŷ = max(expected + sqrt(σ² + expected) · z·β, 0)`. The regressions are learned on the cells
of a random share `learn_share` of the km squares (one random number per square, in the
order of the sorted IDs, so the draw does not depend on row order or on excluded cells).

**Shared groups** (`shared_groups`, `same_group`). Two fields that count the same group carry the
same altered number, so one would hand the other its noise.

- *What is compared.* Households, families, buildings and dwellings can be the same group (one
  family in one dwelling in one building) and are compared with each other. Persons are compared
  only with persons.
- *Which cells.* Learning cells with at least 30 inhabitants in which both published values are at
  least 8. At least 300 of them are needed.
- *Chance.* Equal values also occur by chance, and more often than values that differ by one,
  because the differences of two counts peak at 0. The height of this peak is derived from how often
  the values differ by one and by two.
- *Decision.* A field is barred if the share of cells with the same group is at least 5 % and at
  least three standard errors.
- *One further step.* A household target also loses every field that passes the same test with one
  of its barred fields, because that field can carry the noise too. This is not repeated, and it
  does not apply to age targets.

The share, with `m` the smaller of both values and `d` their absolute difference:

| Symbol | Meaning |
|---|---|
| `n0` | cells with `d = 0` and `m ≥ 9` |
| `n1` | half of the cells with `d = 1`, those with `m = 8` counted half |
| `n2` | half of the cells with `d = 2` |
| `c` | `(n1 / n2)^(1/3)`, at least 1 and at most `K0 / K1`; without cells with `d = 2` it is `K0 / K1` |
| `D` | all cells, without those with `d = 0` and `m = 8` and half of those with `d = 1` and `m = 8` |

`share = (n0 − c · n1) / D`, standard error `sqrt(n0 + c² · n1 / 2) / D`.

`c · n1` is the number of equal values to expect by chance: for a peak of normal shape `ln(p0 / p1)`
is a third of `ln(p1 / p2)`. `K0` and `K1` are the probabilities that two independent shifts of the
noise model differ by 0 and by +1; with the default noise `K0 / K1` is 1.133. The cells with `m = 8`
are treated separately because equal pairs start at the mean 8, but pairs that differ by one only at
8.5. Where counts get rare quickly, this alone would look like a shared group.

Which fields are barred depends on the learning sample. The list is stored in the model (`excluded`)
and in the report (`excluded_pairs`).

**4. Error variance.** Per size class and target, `e = max(Σ((ŷ − p)² − σ²(1 − exp(−expected))) / Σ expected, 0.02)`
over the learning cells (`p` the published value); the prediction's error variance is
`v = e · expected`.

**5. Combination.** `v' = max(v, 0.05 + 0.1·ŷ)`. For a published value `p ≥ 9`:
`estimate = (ŷ/v' + p/σ²) / (1/v' + 1/σ²)`. For `p < 9` and for unpublished values the estimate
is the posterior mean over the true values `t = 0..24`, with weights
`P(p | t) · exp(−(t − ŷ)² / (2v'))`.

**6. Small cells and totals.** In cells with fewer than 6 inhabitants or without published
households, the age tables are the mean of the estimate and the published values (both scaled to
the population, the published ones with weight 0.5). Cells without published households get
0 household sizes and total. Cells without inhabitants or without a km square keep the
published values. Household sizes and total are not made to add up here; the fit does that.

**7. Use in the fits.** `ages_100m` fits to the denoised age classes and `topics8_100m` to the
denoised household sizes, both with the full weight 1 for the cell values (a trust threshold of
0 resp. `TrustBlend(w_min=1.0)`). All household tables of `topics8_100m` and `extend_100m` share the
denoised household total. These columns change in the 100 m files:

- `AGE_*`, `M_AGE_*`, `F_AGE_*`, their aggregates and the sums `M_TOTAL` and `F_TOTAL`,
- the category columns of all household tables: sizes, senior status, family type and life form,
- the `_adj` household totals,
- with `derived_tenure` the owner and renter households, which are fitted to the `_adj` household total.

In the 1 km file only the owner and renter households (`EigentuemerHH_Tenure_1km-Gitter`,
`MieterHH_Tenure_1km-Gitter`) change, and only through
[households beyond the rooms table](#households-beyond-the-rooms-table), whose number depends on the 100 m
`_adj` totals: in the squares that have them, and in squares without a quote where they enter the mean quote
that is filled in (of the 10 km group, else of the country).

The published ten-year and five-class age tables and the household totals without `_adj` stay raw.
All other tables (persons by marital status or country of birth, buildings, dwellings, vacancy) do not
change.

**Measuring the result.** The remaining variance of an estimate is measured on *hidden values*:
cells that were not learned from, in cells with at least 30 inhabitants and an expected count of
at least 8. With `ê² = mean((ŷ − p)²) − σ²` (the published value's noise is taken as independent of the
prediction) the remaining variance is `max(ê², 0) · σ² / (max(ê², 0) + σ²)`. If `ê²` is negative
for 150 cells or more, the prediction follows the hidden value's noise, because an input counts
the same group, and the stage stops with `SharedNoiseError`.

**Acceptance.** `uv run python -m tools.denoise_check --raw data/raw --out data/outputs/denoise-check`
runs the whole procedure on the raw tables with a large area left out of learning, then both
fits in three test areas once with the published and once with the denoised values, and
scores them with `cleancensus/yardstick.py`. M1, the error of the mean age, is independent of the
estimate. The hidden values are measured on cells that were not learned from; for the household fields
their error can be somewhat too small (see *Known limits*). M2, the difference in persons per household, is a consistency
check without a limit: the published mean household size is inhabitants divided by households, and
the estimate uses both. M2 shows whether sizes and inhabitants fit together, not whether the estimate
is closer to the truth. A field with too few hidden values and an area without a score count as
broken limits. For the cells without published households the tool also gives the chance spread
of the difference between denoised and published values (bootstrap, information only). As a control
of the shared-group test it applies the test to pairs that cannot share a group, the age groups against
families, buildings and dwellings, and prints the number of pairs and hits and the mean share
(information only; on 22 December 2026 no hit in 965 pairs, mean share −0.2 %).
Its exit code is 0 if all limits hold. The limits and areas are in `tools/denoise_check.py`.

**Check in the other federal states.** The procedure was selected in three areas around Braunschweig. Therefore, two national
files with and without denoising were compared with the published mean age, which does not enter the calculation:

| Error of the mean age (M1) | 100 m cells | Without denoising | With denoising |
|---|---:|---:|---:|
| Germany without Lower Saxony | 2,671,801 | 2.33 years | 1.58 years |
| Lower Saxony | 416,047 | 3.29 years | 2.23 years |

The error decreases by about a third in both parts, and in each of the other 15 federal states and their 355 districts. The check
refers to the ages of the cells and not to a finished synthetic population. It was computed before the
[fine age groups](#single-ages-ages-stage) were added. The limits and the script are documented in the
[design note](superpowers/specs/2026-12-22-census-denoising-and-household-swap-design.md) (section 2.5, in German).

### Known limits

- **A weak trace of a cell's own noise.** The profile is the km value minus the cell's own published
  value, and the km value has its own noise, so a weak trace of the cell's own noise reaches its
  prediction. Adding up the other cells of the square instead would bring in far more noise in
  dense squares.
- **Tables that count the same group.** What the test for shared groups does not find stays an input.
  The estimate then stays closer to the published value, and the hidden-value error of the household
  fields comes out somewhat too small. The mean-age error M1 does not depend on this. Not found are:
  - Shared groups that occur only below 30 inhabitants or at values below 8.
  - Pairs with fewer than 300 cells, a share below 5 % or below three standard errors. Example:
    dwellings in buildings with 13 or more dwellings are the same group as the household total in
    about 3 % of the cells.
  - Part of the share where values from 8 on get rare quickly, as for large households. The test
    errs on this side: in exact calculations for independent counts the share came out between
    −9 % (steepest case) and +0.1 % instead of 0.
- **Small learning samples.** The error ratios are measured on the learning cells themselves. With
  fewer than 100,000 learning cells they come out too optimistic, and shared groups may stay
  undetected (a warning is logged). Size classes with fewer than 300 learning cells are not
  learned: they fall back to the local profile, with a warning.

---

## 8. Residents by age and sex

### Residents of the squares and cells

Several tables publish the number of residents of a square or cell, and their numbers can differ. The stage `totals` uses the number
that occurs in most of the tables, and in the case of a tie the one closest to the median. Subsequently, the 1 km squares are
scaled to the 10 km squares and the 100 m cells to the 1 km squares, as described in
[section 1](#1-total-adjustment-make_child_totals_adj). In contrast to the other totals, residents are never divided equally among
cells without a published number.

### People that do not fit between the levels

The census alters each level on its own. As a result, an inhabited 100 m cell can lie in a 1 km square with 0 residents (188 cells
with 580 persons in Germany), and an inhabited square can have no 100 m cell at all (741 squares with 2,749 persons). The totals of
the 1 km level are kept in both cases. The cells therefore receive 0 residents, and the residents of the squares are missing at
100 m. The stage `ages` logs both numbers.

### Single ages (`ages` stage)

The census publishes age classes instead of single years. The stage divides them into the ages 0 to 100, first from Germany to the
10 km squares, then to the 1 km squares, and finally to the 100 m cells. Each step starts from the ages of the area above and fits
them to the classes that are published for the square or cell itself:

| Published table | Classes | Level |
|---|---|---|
| Five classes | under 18, 18–29, 30–49, 50–64, from 65 | 10 km, 1 km, 100 m |
| Ten-year groups | under 10, 10–19, …, 70–79, from 80 | 10 km, 1 km, 100 m |
| Eleven fine groups | under 3, 3–5, 6–9, 10–15, 16–18, 19–24, 25–39, 40–59, 60–66, 67–74, from 75 | 10 km, 1 km |

The fine groups (`fine_age_groups`) describe how a ten-year group is divided inside a square, for example the persons of 10 to 17 years into the ages
10 to 15 and 16 to 17. Without them, this division would be the one of the area above.

They are not used at 100 m. At this level, eleven classes represent a handful of persons, so that the table mainly consists of
census noise and would make the ages worse. In addition, the denoising ([section 7](#7-denoising-of-the-100-m-cells-optional-denoise))
has no corrected values for them. The cells therefore receive the division of their 1 km square. The measurements are documented in
the [design note](superpowers/specs/2026-12-23-fine-age-groups-design.md).

The fit follows the scheme of [section 3](#3-trust-blended-downscaling-downscale_topic), but it scales whole age classes instead of
single categories. At 10 km, the published classes count with 99 %. At 1 km and 100 m, their weight depends on the number of
residents `t`:

```math
w = 0.40 + 0.60 \cdot \min\left(1, \frac{t}{100}\right)
```

With denoising, the classes of the 100 m cells count in full.

### Age by sex (`gender` stage)

Each age of a cell is divided into men and women with the male share of this age in the municipality (table 1000A-2027). The national
share of the age is used in two cases:

- The table lists neither men nor women of this age in the municipality. A dash can mean "nobody" or "not published" and therefore
  says nothing about the share.
- The cell lies in no municipality of the table.

The number of persons concerned is logged. Inhabited cells without a square have no ages from the fit. They receive the ages of
their municipality before they are divided in the same way.

The share of men agrees with the official municipal table (Regionaltabelle Demografie) for Germany (49.2 %) but not for each small
municipality. In the national file `v6_midctrl`, it deviates by 2.1 percentage points on average in municipalities with fewer than
1,000 residents and by 0.2 percentage points in those with 2,000 residents or more.

The boundaries of the municipalities refer to 1 January 2022, whereas the tables refer to 15 May 2022. The keys that changed in
between (Schwedt/Oder, Pinnow) are converted in the stage `gemeinde`.
