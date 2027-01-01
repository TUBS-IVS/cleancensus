# CleanCensus 2022

**CleanCensus 2022** is the finished set of harmonized census grids for Germany at the census date, **15 May 2022**. It contains
**3,148,482 cells of 100 m** and **212,758 squares of 1 km**. The [profile](../config_cleancensus_2022.toml) fits twelve topics, and
the other ten are available separately. No further version for the census date is planned.

| At a glance | Before | CleanCensus 2022 |
|---|---:|---:|
| Cells whose households need over five residents more than live there, [published](#household-estimates) | 502,543 | 31,258 |
| Mean error of the ages of a cell, [base grids](#do-the-sizes-and-ages-of-a-cell-agree-with-its-mean-age) | 1.453 years | 1.378 years |
| Residents per cell in a [synthetic population](#test-in-a-synthetic-population), summed difference to the census, base grids | 86,477 | 75,781 |
| Independent tables that miss their square, [seven checked](#category-totals) | – | 0 |

[How it works](HOW_IT_WORKS.md) explains the method with animated figures, [Results and checks](RESULTS.md) shows the comparisons and maps. This page holds the files, the full
list of measures, the tests and the limits.

## Identifying the release

| File | Bytes | SHA-256 |
|---|---:|---|
| `cleancensus_2022_100m.parquet` | 12,771,307,735 | `00ee7b9cdf7fc4423ee058755be0c12bef6b3878ced6b8d045a31cc130129194` |
| `cleancensus_2022_1km.parquet` | 418,407,990 | `7797abef6a2e4f8e6c0d3c0264240b340ed413955ac88d0c9db2a1ddc10aff05` |

Use both files from the same completed run. The national run took place on 31 December 2026 from commit `6372e55`. The package, the
tools and both profiles of the run equal this commit apart from line endings. The files then carried the working name
`v12_midctrl_dn`, which is why some of the [recorded results](results/cleancensus_2022) say v12. Later commits write the
[names above](DATA.md#file-names) and change no value: a repeated build on the same day from commit `d7b4f24` gave byte-identical files. The base grids, from which the run starts, carry the name v8.

Rewriting the same data with a different library version can change the digest. In the household adjustment, several solutions can be
equally good ([method, step 3](METHOD.md#household-reconciliation)). Tiny differences in the input, another platform or another order
can therefore give different household values in single cells with the same shortfall and total change. In a regional rerun with
ages that differed by at most 0.000003 persons, this concerned 13 of 43,660 cells.

## Published and harmonized counts

Each row sums the visible categories of one 100 m table across Germany, then the fitted counts in those same categories.
A missing entry does not establish that the count was zero. The visible sum may differ from a separately published total.

| Table | Published categories, millions | Harmonized categories, millions |
|---|---:|---:|
| Dwellings by floor area | 33.89 | 41.80 |
| Dwellings by number of rooms | 39.02 | 41.80 |
| Buildings by type | 17.52 | 19.95 |
| Households by size | 37.55 | 40.23 |
| Households by family type | 37.95 | 40.23 |
| Households by senior status | 38.79 | 40.23 |

See [Figures 2 and 3](RESULTS.md#corrected-values) for a breakdown by cell size and the
[figure sources](../tools/readme_figures/README.md#origin-of-the-numbers) for the calculation.

## Household estimates

The [household adjustment](METHOD.md#household-reconciliation) measures the minimum number of residents required by the
six household size classes. The open class counts as six. A shortfall arises when this minimum exceeds the residents of a
cell in private households. A surplus elsewhere cannot cancel it. The measure detects contradictions between tables, not
missing people.

Residents of homes belong to no household. The adjustment therefore subtracts the estimated
[residents outside private households](METHOD.md#residents-outside-private-households) from the residents of each cell.
These are 1,436,613 residents in 34,545 cells. The estimate is derived from the published mean household size, so that
a good fit of this mean in these cells is partly circular and no independent check.

No published household count that was at least half a household before the reconciliation lies below one half after it.
This applies to all four household tables. Counts that were already lower can stay there. Of the 5,537,627 published size
counts, 18,860 were below one half before the reconciliation and 15,821 are afterwards. Of the 15,173,707 published counts
in the other three tables, the numbers are 52,413 and 49,609.

This follows from the rule by construction and is no evidence of a better fit. The estimates also stay close to the published
size classes, which v10 had left. The table compares the finished grids with the base grids and with v10, the superseded version before. The full
list of measures is in [`summary.json`](results/cleancensus_2022/summary.json). The comparison with v10, other thresholds and all following
figures on ages and states are in [`evidence.txt`](results/cleancensus_2022/evidence.txt), written by
[`release_evidence.py`](../tools/release_evidence.py), which also holds the definitions.

| Published size classes | Base grids | v10 | CleanCensus 2022 |
|---|---:|---:|---:|
| Absolute difference to all published size counts | 5,558,254 | 6,335,293 | 5,638,923 |
| The same with 0 for every dash of a published row | 10,615,257 | 11,365,963 | 10,536,409 |
| Published counts with an estimate of at most one household | 145,318 | 383,608 | 109,884 |
| Estimates below half the published count | 594,843 | 833,532 | 638,199 |

Whether the sizes move closer to the published table depends on the reading of its dashes. Against the published numbers alone,
the distance grows by 1.5% over the base grids, from 1.00 to 1.02 households per number. With 0 for every dash, it falls by 0.7%.
Neither reading proves a better or a worse fit. The [noise model](METHOD.md#noise-model) alone shifts true counts of seven and
more by 1.08 households on average, and a dash can also stand for a small number: in the cells with a published number of
households, the size table leaves out about 1.9 of 39.4 million households. The gain of this version is the agreement of the sizes
with the residents and the mean age of a cell.

The [paired comparison](RESULTS.md#can-the-listed-households-fit-in-the-cell) uses the same **2,533,099 cells** with positive
published totals for both households and residents. The published side compares the published size counts with the
published population, since the census publishes no number of residents outside private households per cell. The
harmonized side compares the fitted counts with the fitted residents in private households. The published side can miss
conflicts where the breakdown is incomplete. The thresholds are strict and each group is a subset of the one above.

| Cells with a shortfall | Published | Harmonized |
|---|---:|---:|
| Above one person | 871,793 (34.42%) | 933,368 (36.85%) |
| Above two people | 761,491 (30.06%) | 364,077 (14.37%) |
| Above five people | 502,543 (19.84%) | 31,258 (1.23%) |

The first row does not fall, and this is intended. The census noise of a single published number has a standard deviation of 1.41,
so that the step accepts gaps up to this size. The cells short by between 1.41 and two people even rise from 169,733 in the base
grids to 436,552, because larger gaps shrink into this range. Closing these gaps had cost v10 the fit of the household sizes and
ages.

Across the **entire grid**, 39,033 cells have a fitted shortfall above five people. Summing all positive shortfalls gives
2,484,320 person equivalents, 873,004 of them beyond 1.41 per cell. Before the step, these were 3,644,049 and 2,032,410. This
leaves 68.2% of the whole shortfall and 43.0% of the part beyond 1.41. The acceptance limit of 45% applies to the second figure
since this version. Under the former rule, which counted every missing person, this version would have failed.

**What is left.** In 27,531 of the 31,258 remaining cells (88%), the comparable cells of the whole 1 km square need more residents
than they have ([section 2](results/cleancensus_2022/evidence.txt)), so that exchanges inside the square cannot close all of its
gaps. A part also remains because the step ends at three quarters: the full way would leave 24.0 instead of 43.0% of the missing
residents beyond 1.41 per cell (section 6). In these 31,258 cells, the census publishes 1.46 residents per household, compared
with 2.03 in the others. The squares with the most of them lie in Würzburg, Hanover, Göttingen, Regensburg, Munich and Düsseldorf.
One explanation is the definition of the census. A person with a secondary residence belongs to the household in this dwelling
([quality report, p.
7](https://www.destatis.de/DE/Methoden/Qualitaet/Qualitaetsberichte/Bevoelkerung/zensus-2022.pdf?__blob=publicationFile&v=4)), but
the number of residents only counts the sole or main residence ([census act, §
3](https://www.gesetze-im-internet.de/zensg_2021/BJNR185100019.html)).

The optimization covered 229,547 intersections of municipalities and 1 km squares and used all 5,537,627 published size counts. It
left the 258 cells without a municipality key unchanged. The largest drift in a household class total within an intersection was
below `1.4e-9`. The 1 km totals stayed fixed.

For each area the optimizer requires at least 90% of the attainable reduction of the shortfall beyond 1.41, and the grid holds three
quarters of the way to this solution. Half the sum of absolute changes in the six size classes was 2.23% of their total. Within the
open class of six or more, it was 15.29%. These changes describe a fitting step, not observed moves. Results for large households
deserve particular caution. Several distributions can achieve the same objective.

### Do the sizes and ages of a cell agree with its mean age?

The published mean age is no input of any step. It can therefore judge both changes of this version. The comparison covers 2,444,349
cells in Germany outside the Braunschweig region, whose figures had been seen when the strength of the household step was chosen.

| Measured against the published mean age | Base grids | v10 | CleanCensus 2022 |
|---|---:|---:|---:|
| Differences between the cells of a square that the household sizes explain | 31.4% | 28.9% | 32.9% |
| Mean error of the ages of a cell, years | 1.448 | 1.448 | 1.373 |

The new ages are closer in all 16 states, with a mean error that is 4.9 to 6.5% lower. The household sizes explain more than in
the base grids in 15 states. The exception is Hamburg with 28.2 instead of 28.7%. All values by state are in
[`evidence.txt`](results/cleancensus_2022/evidence.txt).

Measured against the ages of its own version, the households with seniors lack 908,502 residents aged 65 and over, 3.0% more than
in the base grids. The households with younger people lack 715,795 residents under 65, 18.7% fewer. The increase comes from the
new ages, not from the household step: against the new ages, the households of the base grids lack 946,800 residents aged 65 and
over, and the step lowers this by 4.0%. No acceptance condition covers these figures. The [consistency
reports](DATA.md#consistency-report) of two versions cannot be compared in this point, because the rule checks only cells whose
tables agree, 3,033,862 cells of the base grids and 3,065,793 of the finished ones ([section
4](results/cleancensus_2022/comparison.txt)).

<p align="center">
  <picture>
    <source media="(max-width: 600px)" srcset="assets/readme/states-phone.svg">
    <img src="assets/readme/states.svg" width="100%" alt="Animated map of the 16 federal states with the share of cells short by more than five residents and the change of the error of the mean age in each state.">
  </picture>
  <br><b>Results by federal state.</b> Published in blue, harmonized in orange, change of the age error in green.
</p>

### Test in a synthetic population

The grids serve as input for synthetic populations. The [control run](https://github.com/TUBS-IVS/eqasim-bs/blob/4029b42e6ae3f01821cdb2f51b080f7af2f3716f/docs/runs/popsim-cell-file-2022-100pct-2026-12-31.yml)
in eqasim-bs builds the population of Greater Braunschweig with 1,129,427 people twice, from the base grids and from CleanCensus 2022.
Ten conditions were fixed in writing before the run, and all of them hold. A superseded version (v10) had missed three of them.

| Error against the published census | Base grids | CleanCensus 2022 | Change |
|---|---:|---:|---:|
| Residents per cell, summed difference | 86,477 | 75,781 | −12.4% |
| Persons per household | 4.16% | 3.61% | −13.3% |
| Mean age of a cell | 2.51 years | 2.46 years | −1.7% |
| Households by size, published numbers alone | 90,952 | 92,233 | +1.4% |
| Households by size, 0 for every dash | 171,495 | 170,551 | −0.6% |

Two-person households, employment and building types get slightly worse, within the limits of the conditions. The test is one random
draw in one region and ends at the home. Trips and traffic were not simulated. The length of the household step had been chosen with
figures of this region, so that it is no fully independent test.

### Evidence from cities and rural areas

The regional study covered 43,532 cells in 113 municipalities. Independent household counts were available for
areas of Braunschweig and Wolfsburg. The table shows household-weighted mean absolute errors of the one-person
household share in percentage points, using area overlap.

| Register and date in 2022 | Areas | Mean absolute error, percentage points |
|---|---:|---:|
| Braunschweig, 31 December | 74 | 3.903 |
| Wolfsburg, 31 March | 41 | 2.480 |

The base grids have errors of 3.909 and 2.480 points ([all versions](results/cleancensus_2022/comparison.txt)), so that the
registers show no difference between the two. Their dates and definitions differ from the census. The area comparisons cannot
establish true household locations. Independent evidence at the level of rural cells is lacking. The national fit does not assign
households to buildings.

## Category totals

The final check compares sums of 100 m categories with the fitted 1 km values in **211,444 squares** with matching cells.
The 3,148,437 matched cells exclude 45 recorded cells without a corresponding square.
The tolerance is `0.00001 + 0.000001 × |square value|`. For each of the following seven independent tables, every checked
category meets this tolerance after the last adjustment.

| Independent table | Squares needing adjustment | Cells adjusted | Remaining violations |
|---|---:|---:|---:|
| Marital status | 3 | 6 | 0 |
| Dwellings by heating fuel | 43 | 1,289 | 0 |
| Buildings by heating system | 0 | 0 | 0 |
| Dwellings by number of rooms | 6 | 107 | 0 |
| Dwellings by floor area | 5 | 89 | 0 |
| Buildings by type | 224 | 1,844 | 0 |
| Dwellings by building type | 827 | 11,904 | 0 |

One cell or square can appear in several rows. The final adjustment affected 14,633 distinct cells in 1,009 squares.
It left population and household counts unchanged. The largest remaining absolute category discrepancy was 0.000244,
within the relative tolerance for that category. In the [per-topic results](results/cleancensus_2022/residuals.csv), `before` and
`after` refer to the final balancing step on the fitted values. The published census is the baseline only in the
two comparisons above.

### Reading the checks

Of 327 rules, 251 are labelled `guaranteed` and 223 of these meet their tolerance. The 28 remaining rules concern
country of birth and four linked household tables. Of 1,002 discrepancies, 986 occur in 27 rules comparing the
100 m cells with their 1 km squares. The remaining 16 concern country-of-birth subgroups within 100 m cells.
The largest discrepancy is about 0.5435.
The other 76 rules are diagnostics. They can compare different populations and include the minimum household
size check above. The [report guide](DATA.md#consistency-report) explains how to interpret the flags.

### Heating fuels

The [animated example](assets/readme/fuel-transfer.svg) shows one square in Bochum,
`CRS3035RES1000mN3155000E4121000`. Its 55 recorded cells all have municipal key `059110000000`.
The other 45 positions in this particular square have no row in the grid. They are unrelated to the nationwide
count of recorded cells without a matching parent.

The published 100 m counts sum to 221 electrically heated dwellings. The initial fit gives 221.58642 and the
fitted 1 km target is 217.72583. To close the gap, the last step reallocates 3.86 dwelling equivalents from
electricity to gas (3.67) and other fuels (0.19), rounded. Each transfer stays inside one cell.
The example illustrates the largest absolute discrepancy for this table.

### Optional tables

The national extension test used the remaining ten tables separately to keep the released file layout
unchanged. It fitted the original 10 km Destatis controls to 1 km, then used the same cell inputs for
the 100 m fit. For each change it recorded the values before the transfer and checked the result after
conversion to the storage precision. The comparison covered 3,148,437 cells with a matching square.
The remaining 45 cells have no matching parent and cannot enter this check.

The nine independent optional tables describe buildings by dwelling count, age and fuel, dwellings
by heating system, persons by citizenship, number of citizenships and religion, and families by size
and age of children. The tenth table, citizenship groups, fits a subtotal and its breakdown in two
steps. A direct transfer would make these constraints compete. It stays outside the adjustment, as do
country of birth and the four household tables in the national profile.

All nine independent optional tables meet the tolerance. The separate hierarchy of citizenship groups has 516
category discrepancies. Five reach one person, with a maximum of 1.91. This optional hierarchy is
absent from the production profile. The transfer used for disjoint categories cannot guarantee
its nested totals.

## How this version came about

The base grids (v8) fit all tables and correct the census noise by regression. In many of their cells, however, the household sizes
need more residents than live there. A first solution (v10) moved households until almost every cell had enough residents. This went too
far: the household sizes explained less of the mean age than in the base grids, and in the test with a synthetic population, the sizes
and ages moved away from the census. CleanCensus 2022 goes three quarters of the way, lets every published number hold its estimate and
adds the second count of the ages. The [design note](superpowers/specs/2026-12-31-cleancensus-2022-design.md) (in German) documents the
choice, the measurements and what was tried without success.

Not every figure is better than in v10. 933,368 of the comparable cells are short by more than one person, compared with 342,679 then
([reason](#household-estimates)). Beyond five people, the numbers are 31,258 and 33,151. The 1 km file is the one of the base grids. In
the 100 m file, only the ages and the 21 household categories differ from v10.

How to compute the superseded versions again is described under [earlier attempts](EARLIER_ATTEMPTS.md#versions-of-the-national-grids).
The release of 28 December 2026 (v9) counted residents of homes as room for households and emptied published size classes.

## Annual estimates

The [optional 2025 input for Greater Braunschweig](regional-estimates.md#greater-braunschweig-2025-for-eqasim)
uses CleanCensus 2022 and dated municipal controls. The receipt is scoped to the regional input.
The national release stays at the census date. The earlier experiments below document the
development of the method.


A separate 2025 experiment in the Braunschweig region started from the initial denoised census grids. Fixed age and sex shares and
ageing cohorts both reproduced the 3,842 municipal controls across 113 municipalities after accounting
for territorial changes. A merger permits aggregation of the previous territories. A split needs
dated assignments or other evidence of the new boundaries. An unresolved assignment limits the use
of a result even when totals agree.

The city comparison reserved 39 of 74 districts in four spatial blocks. It normalized the city totals
to compare population changes between the end of 2022 and the end of 2025. The mean absolute error
fell from 59.30 persons per district with cohorts to 54.44 when mapped changes in residential use
were constrained by changes in building footprints. Excluding three districts with boundary issues
reduced the relative gain from 8.20 % to 4.39 %. Results also varied by time window.

Other trials used a local model inspired by EstIP, ExtraTrees and XGBoost. The city data cannot
establish occupancy at individual buildings. The national census release contains no annual
projections, individual household records or building assignments.

### Regional update for 31 December 2025

We repeated the two regional estimates with the production grids of the superseded release of 28 December 2026.
Both use the same 113 municipal populations by age group and sex. The cohort calculation ages the census
population before matching those totals. The fixed calculation retains the local shares within
each municipal age and sex group. Neither introduces new housing locations.

Both estimates account for 1,133,421 residents in 43,533 cells. The population by single year of age
and sex is unchanged in every cell relative to the first experiment for each method. The revised
household profiles redistribute households within municipalities. They have little effect on municipal
totals because the fit still uses the census membership rates by household size, age and sex.

The city checks reuse the same districts and are a repeat measurement. After scaling both sources
to the same city population in each year, the mean absolute error in population change is 59.30
residents per district for cohorts and 72.95 for fixed shares. The building adjustment above remains
a separate sensitivity test.

For private households, the cohort estimate for Braunschweig is 135,295 compared with 145,644 in
the city's HHGEN estimate. HHGEN includes secondary residences and applies its own rules to
institutions. The estimated share of one-person households rises by 0.07 percentage points from
year-end 2022 to 2025, compared with 0.98 points in HHGEN. Across the 39 districts the mean absolute
error in this share is 5.29 points in 2025 and 1.52 points for the change. Weighting districts by
their 2022 household count gives a 2025 error of 4.08 points.

The estimate of nuclear families with children under 18 cannot exceed the number of minors
living in private households in each cell. Where necessary the estimator reduces the five
family estimates proportionally. HHGEN counts households with minors, which can differ
from nuclear families. The individual family categories and household living arrangements
describe different units.

Both grids remain **research estimates**. The territorial audit leaves one unresolved boundary
assignment among 65 cells in unincorporated areas. These cells and 62 neighbouring cells are
accounted for separately. Of 2,394 kilometre squares, 35 contain only some of the original cells.
One more contains its only source cell but lacks a kilometre-level reference. All 36 are flagged.
The cohort estimate leaves 25.67 residents without a residential classification in 74 cells.
These weights are included in the population total.

### Running the regional estimator

Use the prepared study directory. Its input tables and regional data are external to this repository.
Replace `../study-v9` with that directory and choose an empty output directory for each run.

```sh
uv run python -m cleancensus.estimation --study ../study-v9 --year 2025 --region zgb --method cohort --out ../study-v9/results/update-2025/cohort
uv run python -m cleancensus.estimation --study ../study-v9 --year 2025 --region zgb --method fixed --out ../study-v9/results/update-2025/fixed
```

The study root contains the following files under `results/`.

* `inputs/cleancensus_2022_100m_complete.parquet` and `inputs/cleancensus_2022_1km_complete.parquet`
  are regional extracts from the two production files. For earlier studies the prefixes
  `v9` and `v10` remain available. A study holds the extracts of one release. The names must agree with
  the fit metadata. Preserve the Parquet fit metadata and include all children of
  intersected kilometre squares. When present, `inputs/extract.json` records the national filenames,
  local filenames and local SHA-256 digests under `100m` and `1km`.
* `S01/` contains the census-based municipal inventory (`geography.csv`), population definitions
  (`universe_audit.csv`), household membership counts (`private_size.parquet`) and their
  checksums (`manifest.json`).
* `update-2025/` contains `municipalities.csv`, `age_sex.csv` and `sources.json`. The
  `territory/` subdirectory holds annual change lists from `2022.xlsx` through `2025.xlsx`,
  regional amendments in `supplement.csv`, dated cell assignments in `evidence.csv` and the
  source checksums in `sources.json`. Keep **all** files listed under `sha256` in this directory.
  The regional run also checks `Goslar-26-2024.pdf`, the four annual
  `vg250_<year>_zgb.parquet` files for 2022–2025, `alkis_2026_zgb.parquet`,
  `LSN-boundaries.xlsx` and `LSN-names.xlsx`. Keep the separate `audit_sha256` evidence
  at the recorded relative paths for the boundary audit. Repeat that audit when the input
  grid changes. Without a complete regional audit the estimator leaves the results blocked.
  A transferred cell takes the receiving municipality's census RegioStaR code where available.

Read `manifest.json` before using `cells_100m.parquet` or `cells_1km.parquet`. A `draft` status
blocks release even if the municipal controls match, and the
[regional calibration](regional-estimates.md#optional-regional-calibration) rejects it.
Check `balance.csv`, `controls.csv` and `territory_unresolved.csv` for details.
Counts are fractional estimates. Fields starting with
`reference_2022_` describe the census date. National runs support only `--controls-only`.

The regional estimator allocates the municipal dwelling stock, including vacancies, using
the adjusted census total by building type. This includes dwellings in residential halls
and non-residential buildings. The original room and building-type fields refer to 2022.
In capacity mode the increase at a confirmed site is capped at its estimated additional
resident capacity, an upper bound of one dwelling per additional resident. Remaining growth
uses other existing stock. The two components are `dwelling_growth_site` and
`dwelling_growth_stock`. The 100 m field `dwelling_site_limit` carries finite limits into
regional redistribution. A blank means no site-specific limit. A target without spatial support stops the run. Confirmed
demolitions remove the original stock.

Compare `households` with `households_model_2022` in `balance.csv` to measure the annual change.
The latter applies the same model to the census ages. The raw difference from the harmonized
census total (`households_cleancensus_2022`, or `households_v9` and `households_v10` in older studies) combines
`household_method_effect` and `household_change`.
The family signal is capped locally and redistributed within a municipality where possible.
`minor_families_unallocated` records any amount with no room left.

`dwelling_prior` gives this initial allocation. `dwelling_shortfall` measures how much it
falls short of one dwelling per estimated household. For `dwellings`, the estimator first
draws on spare capacity within the same municipality and 1 km square, then elsewhere in
that municipality. This is a feasibility assumption. The allocation does not establish
which buildings are occupied. Any remaining `uncovered_households` above the numerical
tolerance block release.

### Conservative regional run

For the regional cohort model, pass `--conservative` to use the audited files under
`results/update-<year>/territory-conservative/` instead of `territory/`. This option
keeps existing municipality assignments and distinguishes a cell's mapped centre from
the estimated residential location. The directory needs the normal dated evidence,
including the checked local supplements, and a checksum for `residential.csv` in
`sources.json`. Keep the original `annual/raw/<year>/3112<year>_Auszug_GV.xlsx`
matching the annual source checksum. Use a separate output directory.

The CSV columns are `cell_id,center_ars,target_ars,kind,source`. Use one row per
decision with the full grid ID, two 12-digit keys and a non-empty source reference.
Use the reconciled centre key and the target year's register. Only cells in an
unincorporated area without a population control can receive a new
model key. Use `dated` for dated residential evidence, `later` for later parcel data,
`building` for indirect building evidence, `mixed` for split use or `outside` for a
documented destination beyond the region. Use `profile` with identical keys only
for an occupied cell with residential evidence but no private household profile.
If a transferred cell also needs a profile, add one separate `profile` row
with the receiving key in both fields. Duplicate decisions of either role fail.

The estimator records the decisions and profile assumptions separately. The profile
fallback uses other cells in the same municipality and kilometre square, then the
municipality. Residents recorded entirely outside households keep that status.
Missing support stays unresolved. Only original cells with household support
inform the occupancy estimate for households of six or more. Modelled assignments and inferred profiles keep
the export in draft, even when all annual totals match.
