# Method Reference

This document describes the cleancensus harmonization algorithm step by step.
For the scientific justification and empirical validation, see the paper:

> Petre, F., Bienzeisler, L., Friedrich, B. (2026). "A Framework for Harmonizing and
> Enriching Multi-Scale Census Grids: Application to Germany's 2022 Census Data."
> *Procedia Computer Science*, 280, 965-970.
> [doi:10.1016/j.procs.2026.04.122](https://doi.org/10.1016/j.procs.2026.04.122)

---

## Overview

The algorithm operates topic-by-topic and level-by-level (10 km → 1 km, then 1 km → 100 m).
For each (parent, child) level pair the same five-step procedure applies:

```mermaid
flowchart TD
    TA["1. Adjust child totals\nmake_child_totals_adj"] --> TB
    TB["2. Normalize parent categories\nnormalize_parent_categories_for_specs"] --> TC
    TC["3. Trust-blended downscaling\ndownscale_topic"] --> TD
    TD["4. Orphan imputation\nimpute_orphan_rows_100m"] --> TE
    TE["5. Sanity checks\nrun_sanity"]
```

Steps 1–3 run once per topic per level inside `apply_adj_for_all_topics` + `downscale_topic`.
Step 4 is a post-pass only at the 100 m level.
Step 5 runs after all topics are complete.

---

## 1. Total adjustment (`make_child_totals_adj`)

**Goal:** make the sum of child-level totals equal the parent-level adjusted total.

For each parent cell `k` with adjusted total `T_k` and children `i ∈ k`:

```
scale_k = T_k / sum_i( Insgesamt_i )
Insgesamt_i_adj = scale_k * Insgesamt_i   for all i in k
```

The scaled totals are written as a new `*_adj` column in the child frame and become
the hard row margins for the downscaling step.

**Degenerate case:** if all children in a group have `Insgesamt == 0` but `T_k > 0`,
the adjustment splits `T_k` equally across the group's children (one value per child,
proportional to the count of children, not to any signal).

**Invariant:** `sum_{i in k}( Insgesamt_i_adj ) == T_k` for every parent group `k`.

---

## 2. Parent normalization (`normalize_parent_categories_for_specs`)

**Why it is needed:** the raw 10 km category values are also perturbed — their row sum
may differ from the 10 km total. If the parent's categories do not add up to the parent
total, the column targets passed to the raking step are infeasible.

For each topic, `normalize_parent_categories_for_specs` rescales the parent category
matrix in-place so that each parent row sums to its total:

```
f_i = T_i / sum_k( cat_ik )    (scale factor, row i)
cat_ik_norm = f_i * cat_ik
```

**Prior injection:** if a parent row has `sum(cats) == 0` but `T > 0` (no category
signal at all), the global distribution of that topic computed over all parent rows
is injected as a prior:

```
cat_ik_norm = T_i * prior_k
prior_k = sum_i( cat_ik ) / sum_ik( cat_ik )    (normalized global share)
```

**Invariant:** after normalization, `sum_k( cat_ik ) == T_i` for every parent row `i`
with `T_i > 0`.

---

## 3. Trust-blended downscaling (`downscale_topic`)

This is the core of the algorithm.
Given parent category totals `p_k` (already normalized) and child row totals `t_i` (adjusted),
the algorithm estimates a child category matrix `X` with shape `(n_children, K)`.

### Initialization

```
X_ik = t_i * (p_k / sum_k p_k)    (outer product of row totals and parent shares)
```

This is the purely proportional starting point: every child gets the parent's category
distribution, scaled to its own total.

### Trust-blended update

For each category `k` and each child row `i`, a trust weight `w_i` is computed from
the child total `t_i`:

```
cutoff = t_pc * K                       (t_pc = 5.0, K = number of categories)
w_i = w_min + (1 - w_min) * min(1, t_i / cutoff)
```

TrustBlend parameters `w_min = 0.40` and `t_pc = 5.0`, and the `DOWNSCALE_KW` iteration
settings, are fixed in code (`cleancensus/stages.py` / `topics.py`) and deliberately not
config-exposed, to keep runs comparable across studies.

With these fixed parameters:
- A cell with 0 households gets `w = 0.40` (40 % local trust).
- A cell with `5 * K` or more households gets `w = 1.00` (full local trust).

**Intuition:** small cells contain too few observations to be reliable estimators of
the true category distribution, so they are partially pulled toward the parent distribution.
Large cells, on the other hand, have enough counts that their own observed distribution
is trusted more strongly.

**Exception: dwellings by building type.** Building types cluster, so the mix of a square says
little about one of its cells. With `K = 10` the rule above would pull every cell below 50 dwellings
towards that mix and put flats into cells that have one-family houses only. `Whg_Gebaeudetyp`
therefore uses `w = 0.999` in every cell, at both levels (`[harmonize] full_weight_dwelling_types`,
default `true`; `false` restores the former fit). The remaining 0.1 % keeps every type possible in
every cell; with a weight of exactly 1 the raking cannot always meet the sums of the square. A cell
without any published type gets what the other cells of its square leave over. For the other
household tables the pull does help. Test, numbers and rejected alternatives:
[design](superpowers/specs/2026-12-23-own-dwelling-types-design.md).

**Exception: buildings by type.** `Geb_Gebaeudetyp` uses the same weight, and hidden numbers are filled from the
dwellings first (`[harmonize] building_types_from_dwellings`, default `true`; `false` restores the former fit). The
census never publishes a 1 or 2 and leaves out whole rows with few cases. A block of flats is one building with
many dwellings: the building disappears, its dwellings stay visible. At 100 m, 1,171,174 cells show dwellings of a
type but no building of it, and 253,405 of them have no building total either. Before the fit, at both levels
(`building_types.py`):

1. A type without a building number gets the published dwellings of the same row, divided by the dwellings per
   building: 1 for one-family houses, 2 for two-family houses, 4.04 / 8.75 / 22.0 for multi-family houses with
   3 to 6 / 7 to 12 / 13 and more dwellings, 2.79 for other buildings (from the 10 km table for Germany).
   Multi-family houses and other buildings count at least 1.
2. A row without a published total gets the sum of these estimates over all types, at least 1 and at most 2 (the
   true mean is 1.7). It is then scaled to the parent like every total.

Published numbers enter the fit as they are, and cells without a square keep their published values. The other
building tables get no estimated totals, so the adjusted total of `Geb_Gebaeudetyp` differs from theirs, also in
the neighbours of a filled cell, which make room for it. The sanity check therefore compares only cells with a
published total, scaled per square; the sums of the squares are checked for every table. The estimate needs
published dwellings: after a fit nearly every cell has a trace of every type, so the output of an earlier run is
refused as input. Test, numbers and rejected alternatives:
[design](superpowers/specs/2026-12-23-building-types-from-dwellings-design.md).

**Exception: owners and renters, vacant dwellings.** `HH_Tenure` at 100 m uses `w = 0.80 + 0.20 * min(1, t / 20)`, at most 0.999,
as long as `[harmonize] owner_quote_dash_as_zero` is on (section 5, "100 m downscaling"). `Whg_Leerstand` at 100 m
keeps the standard weight, but at most 0.999 as long as `[harmonize] vacancy_gaps_from_households` is on.

For each category `k`, a blended target is formed:

```
target_ik = w_i * local_ik + (1 - w_i) * (p_k / sum p) * t_i
```

where `local_ik` is the raw published category value for child `i`, category `k`.

The current estimate `X[:, k]` is then nudged toward `target_ik` with damping factor
`alpha`, which depends on the topic: `alpha = 0.90` is used for topics with a low category
count (HH_Seniorenstatus, HH_Familientyp, Pers_Staatsangehoerigkeit, HH_Tenure);
`alpha = 0.85` is used for all other topics.

```
f_ik = (target_ik / X_ik) ** alpha
X_ik *= f_ik
```

After each category update, rows are re-projected to exactly satisfy `sum_k X_ik = t_i`.

### Inner and outer iterations

The blended update + row re-projection is repeated `inner_passes = 10` times per outer
iteration. After each block of inner passes, a hard `rake_to_margins` (IPF) call enforces
both the row targets `t_i` and the column targets `p_k` simultaneously.
The outer loop runs `outer_iters = 2` times.

### Hard raking (`rake_to_margins`)

Standard iterative proportional fitting over the 2-D matrix `X`:

1. Scale every column so `X.sum(axis=0) == p`.
2. Scale every row so `X.sum(axis=1) == t`.
3. Repeat until `max(|residual|) < tol = 1e-11` (up to 1,000 iterations).

A small "support seed" (`seed_eps = 1e-15`) is added to zero cells where both the row
target and column target are positive, to prevent IPF from getting stuck at zero.

After raking, any column that was zero in the parent (i.e. `p_k == 0`) is forced back to
zero.

**Invariant:** after `downscale_topic`, `X.sum(axis=1) == t_i` exactly (row totals met)
and `X.sum(axis=0) ≈ p_k` (column targets met to within rounding; validated to < 0.01 abs).

### Two-level topics

`Geburtsland` and `Pers_StaatsangGruppen` have two levels: Deutschland and Ausland, and inside
Ausland four groups (EU27, other Europe, other world, other). Fitting the six columns side by
side counts every foreign-born person twice (once in Ausland, once in a group), so all six
values shrink until they sum to the person count. With `two_level_topics = true` (default) the
kernel above runs twice per topic and level (`hierarchy.downscale_topics`):

1. Deutschland and Ausland against the adjusted total.
2. The four groups against the harmonized Ausland of step 1, with the groups' own parent
   margins. Cells with Ausland above 0 but no group value get groups from the parent shares.

Where the first step meets its column margins only approximately, the group margins of a parent are
rescaled to the harmonized foreign count of its cells (a remainder below 1e-9 is carried
proportionally); both cases are logged.

Orphan 100 m cells are imputed in the same order. Both levels (Deutschland + Ausland = adjusted
total, groups = Ausland) are tested by sanity check 1 for `Pers_StaatsangGruppen` when it is requested, and
by the consistency report for `Geburtsland`. All other topics are untouched.
`two_level_topics = false` restores the former single six-column fit of these two tables.

---

## 4. Orphan imputation (`impute_orphan_rows_100m`)

A 100 m cell is an **orphan** if its `GITTER_ID_1km` does not appear in the 1 km result
frame (i.e. there is no 1 km parent to anchor against).

For each topic, orphan rows are classified into three cases:

| Case | Condition | Action |
|---|---|---|
| A | `sum(categories) > 0` and `*_adj > 0` | Scale the raw category signal to the adjusted total |
| B | `sum(categories) == 0` and `*_adj > 0` | Allocate using a prior built from non-orphan 100 m category sums |
| Z | `*_adj == 0` | Set all categories to zero |

**Prior for case B:**

```
prior_k = sum_{non-orphans}( cat_k ) / sum_{k, non-orphans}( cat_k )
X_ik = t_i * prior_k
```

**Invariant:** after imputation, `sum_k X_ik = t_i` for cases A and B; zero for case Z.

---

### People that do not fit between the levels

The census perturbs each level on its own, so an inhabited 100 m cell can lie in a 1 km square with
0 residents (188 cells, 580 persons nationally), and an inhabited square can have no 100 m cell at
all (741 squares, 2,749 persons). The totals of the 1 km level stay in both cases: the cells get
0 residents, and the residents of the squares are missing at 100 m. The `ages` stage logs both counts.

### Single ages (`ages` stage)

The census publishes age classes, not single years. The stage splits them into the ages 0 to 100, from Germany
to the 10 km squares, then to the 1 km squares, then to the 100 m cells. Each step starts from the ages of the area
above and fits them to the classes published for the square or cell itself:

| Published table | 10 km and 1 km | 100 m |
|---|---|---|
| 5 classes (under 18, 18–29, 30–49, 50–64, from 65) | yes | yes |
| ten-year groups | yes | yes |
| 11 fine groups (under 3, 3–5, 6–9, 10–15, 16–18, 19–24, 25–39, 40–59, 60–66, 67–74, from 75) | yes (`[harmonize] fine_age_groups`) | no |

The fine groups say how a ten-year group splits inside a square, for example the persons of 10–17 years into 10–15
and 16–17. Without them that split is the one of the area above.

They are not used at 100 m. There, eleven classes stand for a handful of persons, so the table is mostly census
noise and makes the ages worse. The denoising (section 7) has no corrected values for it either. The cells take the
split from their 1 km square. The measurements are in the
[design](superpowers/specs/2026-12-23-fine-age-groups-design.md).

### Age by sex (`gender` stage)

Each age of a cell is split with the male share of that age in its municipality (table 1000A-2027).
The national male share of the age is used where

- the table lists neither men nor women of that age in the municipality (a dash can mean "nobody" or
  "not published", so it says nothing about the share),
- the cell lies in no municipality of the table.

The log gives the persons concerned. The municipal polygons are those of 1 January 2022, the tables
those of 15 May 2022: the keys that changed in between (Schwedt/Oder, Pinnow) are mapped in the
`gemeinde` stage.

---

## 5. Tenure derivation

The `Eigentuemerquote` (owner-occupancy rate) is published as a percentage in the
100 m and 1 km grid files.

### Quote semantics

The published table knows three cases. Its description says "– = exactly zero or changed to zero"
(Destatis, data set description of the table "Eigentümerquote in Gitterzellen").

| Raw table | Meaning | 100 m cells with households (published counts) | Treatment |
|---|---|---|---|
| number | owner share of the cell | 32.1 M households | own value |
| listed with a dash | no owner, or so few that the census noise removed them | 392,754 cells, 7.16 M households (harmonized: 7.27 M) | own value: 0 owners |
| not listed | no value | 49,233 cells, 0.3 M households | quote of the surrounding square |

In the merged tables the last two look the same (first NaN, then 0). `tenure` therefore reads the raw
table `data/raw/z22/{level}/owner_occupier_0.parquet` itself and downloads it if it is not there.

`[harmonize] owner_quote_dash_as_zero = false` takes every 0 as a missing value, as earlier versions did.
Rental blocks then get owners at the rate of their square, and the other cells lose them. Evidence, the
test behind the rule and the rejected alternatives:
[design](superpowers/specs/2026-12-23-owner-quote-dash-design.md).

### 1 km parent build

For squares with a quote (a number, or a dash with `q = 0`) and households (`hh > 0`):

```
EigentuemerHH_1km = q / 100 * HH_adj
MieterHH_1km      = HH_adj - EigentuemerHH_1km
```

For squares that are not listed but have households, the quote is filled from the HH-weighted
mean of their 10 km parent group:

```
q_group = sum_{squares in group with a quote}( q * hh ) / sum_{squares in group with a quote}( hh )
```

As a last resort (no cells in the group have a quote), the national HH-weighted mean is used.

A square without a number, listed with a dash or not listed, holds at least the owners that its own cells
publish. The noise can remove the few owners of a square and leave those of a cell.

In the validated national run: 12,086 cells were filled from the 10 km group mean, 9 from the
national mean (run before the rule for dashes and the rule of the next section).

### Households beyond the rooms table

The quote is the share of owner-occupied dwellings among the occupied dwellings in residential
buildings, without dormitories and homes (Destatis, data set description of the table
"Eigentümerquote in Gitterzellen", as recorded in ADR-0202 of eqasim-bs). The rooms table
(`Insgesamt_Wohnungen_Wohnungen_nach_Zahl_der_Raeume_*`) stands for these dwellings here. Some cells
have clearly more households than that table has dwellings: at least 10 more, in the published and in
the harmonized counts. There the calculation has three steps:

1. The households beyond the rooms table are taken out of the cell and of its 1 km square.
2. Quote, group means and downscaling use only the remaining households, at both levels. Capping
   the 100 m cells alone would push the owners of the 1 km square into other cells.
3. The households taken out are added to the renters.

Who they are: the published tables have 13,164 such cells with 461,943 households beyond the rooms
table, 1.2 % of the 39.6 M households in the 100 m table. In 12,209 of these cells the building-type
table lists at least as many dwellings as households. So most of these households probably live in dwellings
that the rooms table leaves out. Dormitories are one candidate; no table says which dwellings they are.

ASSUMPTION: all of them rent. No census table gives their tenure, so owner-occupiers among them are
missed. In the other direction, the rooms table can hold dwellings that the quote does not cover, and
their households keep the quote. The net error is unknown.

The threshold of 10 keeps perturbed and unpublished small counts out. It must hold for the published
counts, too, because scaling to the 1 km total can inflate the difference in a single cell.

### 100 m downscaling

The two tenure columns at 100 m are derived from the 100 m `Eigentuemerquote` where
available (a dash counts as 0), with 1 km parent totals used as the downscaling target via the same
`downscale_topic` mechanism. The quote of the cell itself counts more than the own values in section 3:
`w = 0.80 + 0.20 * min(1, t / 20)`, at most 0.999, with `t` the households of the cell. Owners cluster, so the
square says less about a cell than in the other household tables. But the quote is the ratio of two small counts
that are both perturbed, so in a small cell it does not count in full. The weight was chosen against an estimate of
the true counts ([design](superpowers/specs/2026-12-23-owner-quote-dash-design.md)). It stays below 1, so that a
square of rental blocks can still place its few owners. The price: cells with a dash hold fewer owners than in
reality, because most of those that the noise removed go to other cells of the square.
Cells that are not listed receive their allocation purely from the 1 km parent shares.
With `owner_quote_dash_as_zero = false` the usual weight of section 3 applies.

In the validated national run, 471,752 cells had no local 100 m quote and were filled from
parent shares (run before the rule for dashes and the rule for households beyond the rooms table).

### Universe and anchor

Tenure is anchored to `Insgesamt_Haushalte_Groesse_des_privaten_Haushalts_*_adj`
(the harmonized household total) and reads the published and harmonized totals of the rooms table.
All are already present in the 100 m INPUT file from the original notebook harmonization.
Tenure therefore does **not** require any specific topic
to be listed in `[harmonize].topics` — it can be enabled with `derived_tenure = true`
independently of which topics are harmonized in the current run.
The equality `EigentuemerHH + MieterHH == HH_adj == Seniorenstatus_adj` is checked by
`run_sanity` when `HH_Seniorenstatus` is also in the run; otherwise only the
`EigentuemerHH + MieterHH == HH_adj` check applies.

The 4 orphan cells where `|owner + renter - HH_adj| > 0.5` are a known benign artifact
(they deviate by at most 3 households) and are reported as INFO, not as failures.

**Invariant:** for non-orphan cells, `EigentuemerHH + MieterHH == HH_adj` exactly
(max abs deviation < 0.5).

---

## 6. Universe table

Different topics count different objects.
Cross-universe comparisons or cross-universe raking are invalid.

| Universe | Sum (national) | Example topics |
|---|---|---|
| Personen (population) | ~82.7 M (`POP_TOTAL_adj`) | Familienstand, Geburtsland, Staatsangehoerigkeit, Religion |
| Haushalte | ~40.2 M | Haushaltsgroesse, Lebensform, Seniorenstatus, Familientyp, Tenure |
| Familien | own totals | Fam_Groesse, Fam_TypNachKindern |
| Gebaeude | 19.1 M | Geb_Gebaeudetyp, Geb_AnzahlWohnungen, Geb_Baujahr, Geb_Energietraeger |
| Wohnungen A (Raeume/Flaeche) | 41.2 M | Raeume, Wohnflaeche |
| Wohnungen B (Gebaeudetyp/Heizungsart) | 42.5 M | Whg_Gebaeudetyp, Whg_Heizungsart |

Note: Wohnungen A and Wohnungen B count dwellings by different attributes and have different
universes (42.5 M vs 41.2 M); they must never be mixed as anchors for each other.

**Invariant:** within each universe, all topics sharing that universe have identical
`*_adj` totals per cell. Exception: `Geb_Gebaeudetyp`, whose hidden totals are estimated
([section 3](#3-trust-blended-downscaling-downscale_topic), "buildings by type").

---

## 7. Denoising of the 100 m cells (optional, `[denoise]`)

**Goal:** the published Zensus 2022 grid counts carry a small random shift (statistical
disclosure control). In a 100 m cell the age, household-size and household-total tables
(21 fields in all, the *targets*) are therefore noisy, and the IPF steps above would fit the
noise. With `[denoise] enabled` the stage `denoise` (after `merge`) replaces these values by
an estimate that uses everything else the cells publish. Switched off, nothing changes.
Keys: [CONFIG.md](CONFIG.md#denoise).

**Noise model.** A published count is the true count plus a shift, and 1 and 2 are never published.
A true 0 stays 0; a true 1 or 2 is published as 3 (probability 1/3 and 2/3) or as 0. From a true 3 on
the published values are 0, 3, 4, … at most `max_shift` away. The mean shift is 0 and the noise
variance is `σ² = sd² + 1/12`:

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
value minus the cell's own published value), shrunk towards the rest of the 3×3 km area
(weight 60 inhabitants) and that towards the national share (weight 300 inhabitants). The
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
published values. Household sizes and total are not made to add up here; the IPF does that.

**7. Use in the IPF steps.** `ages_100m` fits to the denoised age classes and `topics8_100m` to the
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

**Acceptance.** `python -m tools.denoise_check --raw data/raw --out data/outputs/denoise-check`
runs the whole procedure on the raw tables with a large area left out of learning, then both
IPF steps in three test areas once with the published and once with the denoised values, and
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
(information only; on 22.12.2026 no hit in 965 pairs, mean share −0.2 %).
Its exit code is 0 if all limits hold. The limits and areas are in `tools/denoise_check.py`.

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
