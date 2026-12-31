# CleanCensus 2022: Germany at the census date

**CleanCensus 2022** is the finished version of the national grids, built as `v12_midctrl_dn`. They describe **15 May 2022**. They contain **3,148,482 cells of 100 m** and **212,758 squares of 1 km**.
The [national profile](../config_denoise.toml) fits twelve topics. The other ten are available separately.
The [configuration guide](CONFIG.md#configuration) lists the required inputs, commands and output tags.
Use both Parquet files from the same completed run.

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

See [Figures 9 and 10](../README.md#corrected-values) for a breakdown by cell size and the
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
size classes, which v10 had left. The table compares the finished grids with the state before the step (v8) and with v10. The full
list of measures is in [`summary.json`](results/v12/summary.json), and the comparisons with v10, with the local registers and at
other thresholds are in [`comparison.txt`](results/v12/comparison.txt).

| Published size classes | v8 | v10 | CleanCensus 2022 |
|---|---:|---:|---:|
| Absolute difference to all published size counts | 5,558,254 | 6,335,293 | 5,638,923 |
| The same with 0 for every dash of a published row | 10,615,257 | 11,365,963 | 10,536,409 |
| Published counts with an estimate of at most one household | 145,318 | 383,608 | 109,884 |
| Estimates below half the published count | 594,843 | 833,532 | 638,199 |

Whether the sizes move closer to the published table depends on the reading of its dashes. Against the published numbers alone,
the distance grows by 1.5% over v8, from 1.00 to 1.02 households per number. With 0 for every dash, it falls by 0.7%. Neither
reading proves a better or a worse fit. The [noise model](METHOD.md#noise-model) alone shifts a number by 1.08 households on
average, and a dash can also stand for a small number: in the cells with a published number of households, the size table leaves
out about 1.9 of 39.4 million households. The gain of this version is the agreement of the sizes with the residents and the mean
age of a cell.

The [paired comparison](../README.md#can-the-listed-households-fit-in-the-cell) uses the same **2,533,099 cells** with positive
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
so that the step leaves smaller gaps alone. Closing them had cost v10 the fit of the household sizes and ages.

Across the **entire grid**, 39,033 cells have a fitted shortfall above five people. Summing all positive shortfalls gives
2,484,320 person equivalents, 873,004 of them beyond 1.41 per cell. Before the step, these were 3,644,049 and 2,032,410. This
leaves 68.2% of the whole shortfall and 43.0% of the part beyond 1.41. The acceptance limit of 45% applies to the second figure
since this version. Under the former rule, which counted every missing person, this version would have failed.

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

| Measured against the published mean age | v8 | v10 | CleanCensus 2022 |
|---|---:|---:|---:|
| Differences between the cells of a square that the household sizes explain | 31.4% | 28.9% | 32.9% |
| Mean error of the ages of a cell, years | 1.448 | 1.448 | 1.373 |

The new ages are closer in all 16 states, with a squared error that is 8.9 to 11.5% lower. The household sizes explain more than in v8
in 15 states. The exception is Hamburg with 28.2 instead of 28.7%. All values by state are in
[`evidence.txt`](results/v12/evidence.txt).

Measured against the ages of its own version, the households with seniors lack 908,502 residents aged 65 and over, 3.0% more
than in v8. The households with younger people lack 715,795 residents under 65, 18.7% fewer. The increase comes from the new
ages, not from the household step: against the new ages, the households of v8 lack 946,800 residents aged 65 and over, and the
step lowers this by 4.0%. No acceptance condition covers these figures. The [consistency reports](DATA.md#consistency-report) of
two versions cannot be compared in this point, because the rule checks only cells whose tables agree
([`comparison.txt`](results/v12/comparison.txt)).

### Evidence from cities and rural areas

The regional study covered 43,532 cells in 113 municipalities. Independent household counts were available for
areas of Braunschweig and Wolfsburg. The table shows household-weighted mean absolute errors of the one-person
household share in percentage points, using area overlap.

| Register and date in 2022 | Areas | Mean absolute error, percentage points |
|---|---:|---:|
| Braunschweig, 31 December | 74 | 3.903 |
| Wolfsburg, 31 March | 41 | 2.480 |

Register dates and definitions differ from the census. The area comparisons cannot establish true household locations.
Independent evidence at the level of rural cells is lacking. The national fit does not assign households to buildings.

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
within the relative tolerance for that category. In the [per-topic results](results/v10/residuals.csv), `before` and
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

## Identifying the release

The national run took place on 31 December 2026 from commit `6372e55`. The package, the tools and both profiles of the run equal
this commit apart from line endings. The SHA-256 digests identify the two validated Parquet files.
Rewriting the same data with a different library version can change the digest.

In the household adjustment, several solutions can be equally good
([method, step 3](METHOD.md#household-reconciliation)). Tiny differences in the input, another platform or another order can therefore
give different household values in single cells with the same shortfall and total change. In a regional rerun with ages that
differed by at most 0.000003 persons, this concerned 13 of 43,660 cells.

| Grid | Bytes | SHA-256 |
|---|---:|---|
| 100 m | 12,771,307,735 | `00ee7b9cdf7fc4423ee058755be0c12bef6b3878ced6b8d045a31cc130129194` |
| 1 km | 418,407,990 | `7797abef6a2e4f8e6c0d3c0264240b340ed413955ac88d0c9db2a1ddc10aff05` |

The 1 km file has been the same since v8. In the 100 m file, only the ages and the 21 household categories differ from v10.

### Why this version replaces v10

v10 moved households until almost every cell had enough residents. This went too far. In every federal state, the household sizes of
v10 agree no better with the published mean age than those of v8, and in a test with a synthetic population the sizes and ages moved
away from the census. A weaker step keeps most of the gain without this price. In the same test, the residents per cell come
12% closer to the census than with v8, and the household sizes and ages move closer as well
([run record](https://github.com/TUBS-IVS/eqasim-bs/blob/main/docs/runs/popsim-cell-file-2022-100pct-2026-12-31.yml)). The
[design note](superpowers/specs/2026-12-31-cleancensus-2022-design.md) documents the choice, the second measurement of the ages and
what was tried without success.

Not every figure is better than in v10. 933,368 of the comparable cells are short by more than one person, compared with 342,679 then
([reason](#household-estimates)). Beyond five people, the numbers are 31,258 and 33,151.

The 100 m file of v10 has 10,940,329,803 bytes and the SHA-256 digest
`5ede0f3a80d434f4b4913b6941bc31fd73e66c57350e9aa64a4653574ead6536`. It can still be computed with
[`config_v82.toml`](../config_v82.toml) and then [`config_v10.toml`](../config_v10.toml). The release of 28 December 2026 (v9) counted
residents of homes as room for households and emptied published size classes. It can be computed with
[`config_v81.toml`](../config_v81.toml) and then [`config_v9.toml`](../config_v9.toml).

## Annual estimates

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

* `inputs/v9_100m_complete.parquet` and `inputs/v9_1km_complete.parquet` are regional extracts
  from the two production files of that release. A study on the v10 release names them `v10_100m_complete.parquet`
  and `v10_1km_complete.parquet`. A study holds the extracts of one release, and their names must agree with
  the fit metadata. The command does not accept CleanCensus 2022 yet. Preserve the Parquet fit metadata and include all children of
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
census total (`households_v9`, or `households_v10` in a study on the v10 release) combines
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
