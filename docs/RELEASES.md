# Germany at the 2022 census date

The national grids describe **15 May 2022**. They contain **3,148,482 cells of 100 m** and **212,758 squares of 1 km**.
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
counts, 18,860 were below one half before the reconciliation and 15,508 are afterwards. Of the 15,173,707 published counts
in the other three tables, the numbers are 52,413 and 47,535.

This follows from the rule by construction and is no evidence of a better fit. A published class can still shrink to one
household, although the smallest published count is 3. The number of published size counts with an estimate of at most one
household grew from 145,318 before the reconciliation to 383,608 after it. The number with an estimate below half the
published count grew from 594,843 to 833,532.

The reconciliation moves the estimates further from the published size classes. Summed over all published size counts,
the absolute difference between estimate and published number grows from 5,558,254 to 6,335,293, i.e. by 14.0 %. This is
the price of the adjustment.

The [paired comparison](../README.md#can-the-listed-households-fit-in-the-cell) uses the same **2,533,099 cells** with positive
published totals for both households and residents. The published side compares the published size counts with the
published population, since the census publishes no number of residents outside private households per cell. The
harmonized side compares the fitted counts with the fitted residents in private households. The published side can miss
conflicts where the breakdown is incomplete. Both thresholds are strict and the second group is a subset of the first.

| Cells with a shortfall | Published | Harmonized |
|---|---:|---:|
| Above one person | 871,793 (34.42%) | 342,679 (13.53%) |
| Above five people | 502,543 (19.84%) | 33,151 (1.31%) |

Across the **entire grid**, 386,926 cells have a fitted shortfall above one and 39,321 above five. Summing all positive
shortfalls, including fractions below one, gives 1,251,934 person equivalents after rounding.

The optimization covered 229,547 intersections of municipalities and 1 km squares and used 397,129 eligible published
size counts. It left the 258 cells without a municipality key unchanged. The largest drift in a household class total
within an intersection was below `2.8e-9`. The 1 km totals stayed fixed.

For each area the optimizer requires at least 90% of the attainable reduction. It can change the mix of households
substantially. Half the sum of absolute changes in the six size classes was 4.66% of their total. Within the open class
of six or more, it was 28.84%. These changes describe a fitting step, not observed moves. Results for large households
deserve particular caution. Several distributions can achieve the same objective.

### Evidence from cities and rural areas

The regional study covered 43,532 cells in 113 municipalities. Independent household counts were available for
areas of Braunschweig and Wolfsburg. The table shows household-weighted mean absolute errors of the one-person
household share in percentage points, using area overlap.

| Register and date in 2022 | Areas | Mean absolute error, percentage points |
|---|---:|---:|
| Braunschweig, 31 December | 74 | 3.895 |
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

The national run took place on 30 December 2026. The SHA-256 digests
identify the two validated Parquet files. Rewriting the same data with a different library version
can change the digest.

In the household adjustment, several solutions can be equally good
([method, step 3](METHOD.md#household-reconciliation)). Another platform can therefore give different household values in
single cells with the same shortfall and total change. In a regional rerun of the former rule on a second platform, 3 of
43,660 cells differed.

| Grid | Bytes | SHA-256 |
|---|---:|---|
| 100 m | 10,940,329,803 | `5ede0f3a80d434f4b4913b6941bc31fd73e66c57350e9aa64a4653574ead6536` |
| 1 km | 418,407,990 | `7797abef6a2e4f8e6c0d3c0264240b340ed413955ac88d0c9db2a1ddc10aff05` |

This release replaces the one of 28 December 2026 for two reasons. First, that release counted residents of homes as room
for households. This raised the households of six or more persons in cells with homes from 19,881 before the
reconciliation to 38,730, compared with 10,174 now. Second, its optimization emptied published size classes, so that
194,065 of them lay below one half ([current counts](#household-estimates)). Its 100 m file has 10,942,235,619 bytes and
the SHA-256 digest `cf5a11cb41b12b1da974ad3b31c665ec6eb10d7c4a941c45002bea9b5f62cbe0`, and its 1 km file is the one above.
It can still be computed with [`config_v81.toml`](../config_v81.toml) and then [`config_v9.toml`](../config_v9.toml).

Not every figure is better than before. Measured against the residents in private households, 342,679 of the 2,533,099
comparable cells are now short by more than one person, compared with 315,621 then, which is less favourable. The number
of cells short by more than five fell from 47,086 to 33,151. On the two measures of
[shrunken size classes](#household-estimates), this release is also no better than the superseded one, which had 382,514
estimates of at most one household and 810,930 below half the published count.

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
