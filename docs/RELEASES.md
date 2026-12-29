# Germany at the 2022 census date

The three national profiles share a grid of 3,148,482 cells of 100 m and 212,758 squares of 1 km.
The data describe **15 May 2022**. A new data version changes how the estimates fit together.
The reference date stays the same. The version of the Python package is separate.

| Profile | Output tag | Where to start | What changes |
|---|---|---|---|
| [v8](../config_v8.toml) | `v8_midctrl_dn` | Raw census tables | Denoised national reference, including the original final rake |
| [v8.1](../config_v81.toml) | `v8.1_midctrl_dn` | Completed v8 | AB90 reconciles 21 household categories |
| [v9](../config_denoise.toml) | `v9_ab90_midctrl_dn` | Completed v8.1 | Balances independent categories within 100 m cells |

Use the [quick start](../README.md#quick-start) to build missing versions. On an existing installation,
retain the input release, including its reports, manifest and denoising files. Select **both** Parquet
files by the exact target tag. The similarly named experimental `v9_midctrl_dn` predates the national
AB90 release. It is not an input to this chain. The [full catalog](../config_full.toml) is a separate
raw-data profile with all 22 topics. The national profile fits eight base and four additional topics.

## Household estimates

The [AB90 objective](METHOD.md#household-reconciliation) measures the minimum number of people needed by
the estimated households of a cell. It sums positive differences from the cell population, including
differences below one. This simple total therefore differs from a report filtered to the largest
conflicts. The count in the last row below uses a strict threshold of five people.

| Nationwide measure | v8 | v8.1 and v9 |
|---|---:|---:|
| Minimum shortfall in people, rounded | 3,537,067 | 1,086,515 |
| Cells with a shortfall above one | 986,244 | 335,695 |
| Cells with a shortfall above five | 172,115 | 33,396 |

AB90 compared 397,129 eligible numeric entries from the original household-size table. It operated
within 229,547 intersections of municipalities and 1 km squares. Of the 10,877 distinct regional keys,
10,794 had a lower shortfall and 83 were unchanged within `1e-6`. The 258 cells without a key kept their
original values. The maximum difference in a household class total within an intersection was below
`3.3e-9`. The 1 km grid was unchanged.

The extent of the adjustment matters. Half the sum of absolute changes in the six size classes was
4.74 % of their total. Measured within the open class of six or more, it was 31.47 %. These are
changes in estimated counts. They do not represent observed moves. For studies of large households
compare the results with v8. More than one distribution can reach the same optimum.

### Evidence from cities and rural areas

The regional study compared protection of plausible published values (A), joint household fitting
(B), building-based estimates (C) and their combinations. The building-based variant did not provide
sufficient evidence to use it for household allocation. The follow-up covered 43,532 cells in 113
municipalities. Independent data were available for areas of Braunschweig and Wolfsburg.

| Area and register date in 2022 | Areas | v8 | AB90 |
|---|---:|---:|---:|
| Braunschweig, 31 December | 74 | 3.909 | 3.885 |
| Wolfsburg, 31 March | 41 | 2.480 | 2.478 |

Values are household-weighted mean absolute errors of the one-person household share in percentage
points, using area overlap. Register dates and definitions differ from the census. The small
differences support a limited conclusion. The improvements in consistency are much larger than the
observed improvements in these comparisons. Independent evidence at the level of rural cells is lacking.

## Category totals

Each category is checked in 211,444 squares with matching cells. The threshold is
`0.00001 + 0.000001 × |square value|`. One square can count more than once if several categories
miss their targets. A residual above this threshold can be less than one dwelling, building or person.

| Active independent table | Squares corrected | Category violations in v8.1 | In v9 |
|---|---:|---:|---:|
| Marital status | 3 | 8 | 0 |
| Dwellings by heating fuel | 43 | 205 | 0 |
| Buildings by heating system | 0 | 0 | 0 |
| Dwellings by number of rooms | 6 | 34 | 0 |
| Dwellings by floor area | 5 | 64 | 0 |
| Buildings by type | 224 | 449 | 0 |
| Dwellings by building type | 827 | 2,247 | 0 |
| **Total category violations** | | **3,007** | **0** |

The saved v9 file differs in 14,633 cells (0.46 %) across 1,009 distinct squares. Of 579 columns,
518 are identical, including all population and household fields. The largest change to the sum
of a cell's categories was below `1.2e-13`. The largest remaining difference between the sum of
100 m cells and its 1 km category was 0.000244, within the relative tolerance for that category.

Nine of the original discrepancies reached at least one dwelling. The others were smaller.
The [per-topic results](results/v9/residuals.csv) contain all 16 independent tables, including the
separate optional run. Each row gives the number of comparable squares and the maximum absolute
discrepancy before and after the adjustment. A relative tolerance means that the largest absolute
discrepancy need not be the one closest to failing.

### Reading the checks

The two national reports cover the same 327 rules, with the same number of comparisons for every rule.
Of the 251 rules marked `guaranteed`, 166 passed in v8.1 and 223 in v9. The 28 remaining rules outside
tolerance concern country of birth and the four linked household tables. They contain 1,002 discrepancies,
the largest about 0.5435. Across all guaranteed rules, the count fell from 4,009 to 1,002. The file of
household conflicts is byte-identical to v8.1.

The other 76 rules are comparisons between census tables that may cover different populations.
In the checks on building capacity, six rules had one additional discrepancy each and three rules
had six fewer in total. The number of discrepancies of at least one unit stayed fixed. The sum of
absolute differences decreased by about 0.14 dwelling equivalents. See the [report guide](DATA.md#consistency-report)
for the distinction between release checks and diagnostics.

### Heating fuels

In square `CRS3035RES1000mN3155000E4121000`, electricity accounted for 221.58642 dwellings summed over
55 cells, compared with 217.72583 at 1 km. Gas accounted for 980.82188 compared with 984.48896.
The adjustment reduced electricity by 3.86 and added 3.67 to gas and 0.19 to the other fuels, rounded.
Every transfer took place within one cell. The [animated figure](assets/readme/fuel-transfer.svg) combines
them to show the change for the whole square.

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

The nine independent optional tables went from 589 category discrepancies to zero. This includes
292 discrepancies in the heating system of dwellings and 222 in the two-way citizenship table. The
separate hierarchy of citizenship groups has 516 category discrepancies before and after the fit's
final correction step. Five reach one person, with a maximum of 1.91. This optional hierarchy is
absent from the production profile. The transfer used for disjoint categories cannot guarantee
its nested totals.

## Identifying the release

The national run of 28 December 2026 used the candidate profile `config_v9.toml`, now named
`config_denoise.toml`. Its settings and the numerical code are unchanged. The SHA-256 digests
identify the two validated Parquet files. Rewriting the same data with a different library version
can change the digest.

| Grid | Bytes | SHA-256 |
|---|---:|---|
| 100 m | 10,942,235,619 | `cf5a11cb41b12b1da974ad3b31c665ec6eb10d7c4a941c45002bea9b5f62cbe0` |
| 1 km | 418,407,990 | `7797abef6a2e4f8e6c0d3c0264240b340ed413955ac88d0c9db2a1ddc10aff05` |

## Annual estimates

A separate 2025 experiment in the Braunschweig region started from v8. Fixed age and sex shares and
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

We repeated the two regional estimates with the production grids identified above. Both use the
same 113 municipal populations by age group and sex. The cohort calculation ages the census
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
  from the two production files. Preserve the Parquet fit metadata and include all children of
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
blocks release even if the municipal controls match. Check `balance.csv`, `controls.csv` and
`territory_unresolved.csv` for details. Counts are fractional estimates. Fields starting with
`reference_2022_` describe the census date. National runs support only `--controls-only`.

The regional estimator allocates the municipal dwelling stock, including vacancies, using
the adjusted census total by building type. This includes dwellings in residential halls
and non-residential buildings. The original room and building-type fields refer to 2022.
Confirmed increases in residential volume guide net growth where available. Otherwise,
the estimator scales the existing stock. Confirmed demolitions remove the original stock.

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
