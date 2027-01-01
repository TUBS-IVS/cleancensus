# A regional estimate for 31 December

The national census run stays at 15 May 2022. For the [annual estimate](RELEASES.md#annual-estimates),
prepare the harmonized grid, the statutory municipal changes through the target date, the municipal
population by age and sex, household membership rates and annual dwelling stocks. The national
`--region de --controls-only` command checks the official controls. The grid workflow currently
prepares Greater Braunschweig. A new region needs its own geographic extract and dated observations.

## Greater Braunschweig 2025 for eqasim

The regional receipt applies to one private-household input for 31 December 2025.
With `--conservative` the annual command writes a draft that is blocked for
national publication. The standard regional calibration rejects that draft
because it contains modelled geography. The archived export lists only that
blocker. Its conflict status is clear for assignments and unresolved population. Zero unassigned keys and zero
unresolved cells are separate checks. The receipt also identifies the external
preparation, a regional cut of CleanCensus 2022 and one borrowed household profile
(`N3280500E4346800`, 3.14 estimated residents).

**What can be reproduced.** With the exact archived inputs the command below
reproduces the receipt. This repository alone cannot rebuild the estimate.
The [national grids](RELEASES.md#identifying-the-release) supplied the regional extracts
(43,660 cells and 4,202 kilometre squares). The annual command accepts CleanCensus 2022
and earlier v9 and v10 extracts. Building signals, municipal assignments, rate preparation
and the district calibration below require the external study inputs. The controls-only
command does not need the grids.

**Household membership.** First, `census_anchor` adjusts the six municipal size counts
to the local census household and private population totals, using the estimated occupancy
for size six and up. It fits the census age and sex membership probabilities to these
totals by iterative proportional fitting. The regional data have support for all six sizes.
Without this step, even a replay at the census date missed household totals by over 1%
in 50 municipalities. The largest absolute discrepancy after fitting was below 0.000001 households.

Next, `membership_trend(..., anchor="change", base_year=2022, year=2025)` multiplies each
probability by the national survey share in 2025 divided by its 2022 share within the
same age group. It normalizes each row and limits growth using the dwelling stock.
The survey groups sizes five and up, so both classes receive the same multiplier.
This assumes national changes within age groups apply locally. The default `anchor="level"`
retains the earlier survey-level method for reproduction. This regional calibration
uses the dated 2025 survey, so it is retrospective.

**Local evidence and building weights.** The regional input is a retrospective estimate. The OpenStreetMap
inventory for Lower Saxony was observed on 1 January 2023 at 21:21:53 UTC, 231 calendar days after the
census date, and on 1 January 2026 at 21:21:30 UTC, one day after the year-end date. A new outline may
represent an old building mapped late. For persistent footprints we carry forward weight per square metre.
We check cadastral housing, additional floor area, addresses and earlier geometry separately. A parcel
without a housing classification can still contain a home.

The German training experiment predicts the square root of the census count in a cell. It standardises
50 inputs, fits two hidden layers of 64 and 32 units with rectified linear activations for 12 epochs,
then reverses the target scaling, clips at zero and squares the prediction. A cell without eligible
housing has zero weight on this path. The estimate uses the existing model, including its height
features. The additional regional height corrections are off.

A separate XGBoost classifier learned from 830,166 footprints with known use. The additional path
considers footprints of at least 40 m² with unknown use and no address on the building. In a cell
without a regular housing signal, the residential score multiplies the potential weight from floor
area, provided that weight reaches 0.5. We never add the same area again to a cell already carrying
a residential signal. A score measures the likelihood of residential use. It cannot establish occupancy.

**Market adjustment.** Change the age-based distribution within a municipality by mixing it with the
housing-adjusted distribution. For each age group the blend is `(1 − m) × age + m × housing`.
Population growth is `g = N2025 / N2022 − 1`. Divide completed dwellings in new residential buildings
in 2023–25 by occupied census dwellings to obtain `b`. The reusable vacancy share `v` divides
potentially available dwellings by the sum of those and occupied dwellings. The potential is limited by
the recorded empty stock, vacancy rate and market-active share. The assumed weight is
`m = min(1, (max(g, 0) + b) / (v + max(−g, 0)))`. A zero denominator gives 1.
For the city of Braunschweig, growth of −0.151%, 1,704 completions per 134,901 occupied dwellings
and 1.380% reusable vacancy give about 82.5% for the housing-adjusted distribution before local fitting.
This is a model assumption. It does not measure the percentage of people who moved.

**District goals.** The municipal population is fixed by the official count. Within Braunschweig,
Wolfsburg, Salzgitter, Peine and Cremlingen we first allocate census counts to districts by
fractional cell area. Multiply these counts by each district's 2024-to-2022 register ratio, then
normalise to the municipality. This preserves the local census baseline and carries forward relative
growth. Wolfenbüttel and Langelsheim use December 2024 shares directly. Across the other 106
municipalities there are no district goals.

In the five towns the calculation reserves an estimated 550.83 people for supported additional housing
in 16 districts. New dwellings times census residents per dwelling are weighted by the ratio of
supported buildings to reported new residential buildings, capped at one and zero without a positive
denominator. Subtract the reserved amount proportionally from the starting distribution and
redistribute it by supported floor area. The fit treats these goals as soft. The temporary 5% limit
applies to the district adjustment of existing populated sites. Subsequent corrections can change
a cell again. Wolfsburg has additional dwelling counts in 41 districts.

The regional calculation retained the statistical source keys and changed the
spatial municipality of 35 split squares before fitting the municipal controls.
Dated cadastral residential footprints, both OSM snapshots and the alternative
OSM boundary overlay all pointed to the same neighbouring municipality. A further
square touched only 0.15 m² of cadastral housing and 0.44 m² in OSM. It kept the
municipality assigned by the spatial model. Three squares near Helmstedt remain assigned to Saxony-Anhalt in
the national ledger. Adding them locally would duplicate the reference.
Ten assignments from unincorporated areas remain uncertain. Four rely on later
parcel versions, five on buildings without a cadastral housing classification
and one on mixed coverage. Together they carry 48.14 estimated residents. Including the sliver gives 48.48 in eleven cases.
A further 54 squares from unincorporated areas (450.83 residents) were assigned to the one
municipality supported by dated parcels and buildings. They are not in the decision table. The
key table of the archived run (`inputs/keys.csv`, method `dated`) lists them.

Seven earlier geometric moves are already present in addition to the 35 housing
decisions. Grid IDs omit the prefix `CRS3035RES100m`.

| Grid cell | Municipal key in this export |
|---|---|
| N3215200E4340500 | 031585402016 |
| N3221600E4338300 | 031585402011 |
| N3237900E4361500 | 031010000000 |
| N3252100E4357500 | 031515406016 |
| N3272000E4355700 | 031515407035 |
| N3277800E4353600 | 031515407033 |
| N3246500E4328600 | 031570002002 |
| N3221300E4333300 | Outside the regional grid |

There are 45,358 cells in 113 municipalities and 2,542 kilometre squares, 15 of which are partial.
The grid accounts for 1,133,421 residents, 1,114,381.34 in private households and 19,039.66 outside
them, with 560,146.59 weighted households and 617,926 dwellings. The independent enumeration passed
all 44,976 household controls. Thirteen controls pool 395 cells within a municipality and a kilometre
square. The 2,954 soft family warnings remain visible. Twenty local age conflicts use pooled controls.
The largest municipal population discrepancy was below 0.000001 residents.

| Check on the final grid | Coverage | Mean absolute difference |
| --- | --- | ---: |
| Population change from 2022 to 2025 | 170 districts in five municipalities | 34.51 residents |
| Population change without Cremlingen | 160 districts | 35.53 residents |
| Population at the end of 2025 | 189 districts in seven municipalities | 73.55 residents |
| One-person share of private households | 115 districts in Braunschweig and Wolfsburg | 3.70 percentage points |

Each district series is scaled separately to the official 2025 municipal population before comparing
shifts in shares. Keeping the 2022 distribution gives 60.60 residents of change error. The improvement
does not extend to Cremlingen, where the 2022 observation is from 31 October. The census itself refers
to 15 May. The 2025 observations were held out of the fit. These districts have been used for earlier
experiments and do not form a new blind test.

The selection prioritised change. For absolute 2025 levels, the previous-year district shares alone
produce smaller discrepancies. Household definitions also differ across sources. In 71 Braunschweig
districts the share of residents in households of four or more has a mean absolute difference of
4.09 points. In 41 Wolfsburg districts the *share of households* of four or more differs by 1.72 points.
The denominators differ. Neither series validates individual addresses.

A separate fixed-rate calculation isolates the household trend. The earlier age projection is identical.
After the final fit, half the sum of absolute population differences across cells is 103.48 residents,
with a maximum of 0.923 per cell. Dwelling differences reach 1.412 per cell. The strict cell-level
invariance check fails. The municipal controls remain satisfied. An improved fit to changes in the
one-person share is also unproven. The trend reduces the level error from 4.06 to 3.70 points, while
the change error is 1.39 points against 1.37 at constant rates.

To check the archived run, use `python -m cleancensus.estimation.bs2025 RUN`.
The folder must contain the original `clean/` export, `decisions.csv`,
`audit/summary.json`, `enumeration.csv`, `scores.csv`, `k7.csv` and `goals.csv`. The command verifies
the reviewed files and prints a receipt. It never rewrites the manifest. Each
new fit requires a new review. The eqasim release record also pins the five
prepared input tables. The calculation uses Zensus data, LSN controls, municipal
registers, LGLN cadastral data, LVermGeo Sachsen-Anhalt and © OpenStreetMap contributors.

## Earlier regional study

**Reproducibility.** The figures below document a regional study. Its `cohort_care_lagged`
population surface, `adaptive` building weights and the builders for the two household inputs
were prepared outside this repository. Running the packaged annual and regional commands alone
cannot reproduce those figures. The archived input lacks the release fields required today.
It is a comparison case, with no production clearance. A corrected census household grid requires
a new household fit and fresh controls before release.

The basic cohort method advances ages without a life table. Municipal age controls leave the
distribution inside the oldest age interval uncertain. In the regional example the basic run
estimated 40,800 residents aged 75–79, 35,259 aged 80–84 and 56,257 aged 85 or older.
The finer official targets were 48,073, 38,331 and 45,912 respectively. The regional step
imposes those counts. Matching them is a consistency check, with no independent accuracy claim.

## Using the method elsewhere

The method transfers to other regions when the inputs describe the same population, area and
date. A new area needs preparation before it can use the regional command. The national command
currently stops at the municipal controls. For example, with the study files in `study`, run

```bash
python -m cleancensus.estimation --study study --year 2025 --region de --controls-only
```

| Scale | What can be reused | What needs work for another year or area |
| --- | --- | --- |
| Germany | The 2025 extract has population and housing targets for 10,753 municipalities. | Refresh the population, age, sex, building and dwelling tables. Check municipal identifiers against dated mergers and splits. |
| Regional annual grid | The procedure for ageing cohorts, splitting off residents outside private households and balancing totals. | Prepare the census extract, a consistent building history, membership rates, household controls and local evidence for changed sites. The bundled grid command currently supports `--region zgb`. |
| Finer ages | All 113 municipalities received finer age intervals. Seven had counts by single year of age. | Provide age targets for **every** municipality in the regional step. Five of the seven places with single ages also had district data. The two sets differ. |
| Within municipalities | The earlier study's final fit uses last December's district shares for 189 districts in seven municipalities. The 2025 input for eqasim uses the projected goals E described above. | Match historical districts to boundaries and intersect the grid. Omit a municipality from the district table if the counts are unavailable. Keep its annual spatial allocation. The regional command needs at least one participating municipality. |
| Housing | The earlier study's final fit also uses the previous dwelling stock for 41 Wolfsburg districts. | Supply a complete stock series and a cell assignment for a participating municipality, or leave this extra constraint out. |
| Evaluation | Match each comparison to its observation date and geographic level. | Reserve target-year district counts for evaluation. Document differences between registers and official totals. If those counts are unavailable, label local accuracy as unknown. |

For the optional last fit the annual grid already contains building weights, local housing market
information and evidence on communal accommodation. It also contains older district shares for five
municipalities and a dwelling adjustment in Salzgitter. The [earlier regional comparison](#optional-regional-calibration) isolates the
additional regional step on that grid. It does not measure the effect of the neural network.

## Building model experiment

The [training figure](../README.md#how-much-work-does-the-building-model-add) uses a separate
experiment with **35,115,853 OpenStreetMap buildings** in the Geofabrik Germany extract dated
1 January 2023. The census labels refer to 15 May 2022. A building contributes its footprint to the
100 m cell containing its interior point. Inputs include use, area and addresses. The wider set
adds height, storeys, shape and two rings of neighbouring cells. Missing height or storey data and
late mapping can make an existing building look new.

The training target is the square root of the published cell population. Each map tile represents
a 10 km bin with at least one published label. Entire 50 km blocks were held out. The split uses
EPSG:3035 coordinates in metres. A block is in the test set when
`(floor(x / 50000) + 3 * floor(y / 50000)) % 7 == 0`. The rectangle covering Greater Braunschweig
and its buffer was excluded from both sets. Unpublished cells supplied no training targets.

| Model | Features | Fit and save | 2022 count per cell | 2022–25 change per district | 2024–25 change per district |
| --- | ---: | ---: | ---: | ---: | ---: |
| XGBoost, local buildings | 9 | 43.43 s | 12.03 | 46.00 | 31.05 |
| XGBoost, including surroundings | 50 | 94.71 s | 11.09 | 44.96 | 32.17 |
| Neural network, including surroundings | 50 | 100.93 s | 11.12 | 41.79 | 32.74 |

Errors are mean absolute differences in residents. The first column of errors uses 406,322 held-out
cells. The other two measure changes in 39 districts of **Braunschweig city**, normalizing each city
year to the same population. The district results were already known from earlier methods. The
city test and the final regional check of 189 districts answer different questions.

The two tree fits used 240 trees each. The network used two hidden layers of 64 and 32 units,
12 epochs and seed 501. On this run the fastest model used nine inputs. With the same 50 inputs
the network took 6.22 s longer than the trees. The network had the smallest three-year city error.
The trees did better for the one-year change. All three raw estimates undercounted the national
test cells in aggregate. The regional workflow uses changes in building weights alongside cohorts
and other evidence, with official municipal totals fixed.

| Timed part of the experiment | Wall time | Scope |
| --- | ---: | --- |
| Prepare features | 64.42 s | Aggregate the extracted buildings. |
| Fit the three models | 243.55 s | Includes shared setup and loading as well as the three fits above. |
| Test the models | 9.10 s | Score the held-out 2022 cells. |
| Apply all three models | 21.01 s | Compute building weights for four city snapshots from 2022 through 2025. |

These are elapsed times on the study machine. They exclude acquiring data, preparing district
boundaries and running the entire annual estimator. No staff time or monetary costs were measured.
Compatible weights can be reused without retraining. The regional command consumes an annual
grid prepared upstream. It neither downloads training data nor trains the network.
The [compact input table](../tools/readme_figures/tables/annual-study.json) records the measurements,
spatial split and errors used for the figures. It contains no fitted models.

## Optional regional calibration

Start every year from its **uncalibrated annual export**. Reapplying a 5% adjustment can otherwise
turn a 5% limit into 10.25%. The module checks the reference date and the hashes in the annual manifest,
rejects repeated calibration and writes to a new directory only. Neither the core census nor the annual
command enables this step automatically.

```bash
python -m cleancensus.estimation.regional \
  --annual annual/2025/region --inputs regional-inputs/2025 --output estimates/2025/region
```

The example paths are local. The annual directory must contain `manifest.json`, `cells_100m.parquet`,
`controls.csv` and `balance.csv` from the same run with private ages, household categories, housing
capacity and annual controls. The regional input directory supplies the following tables. They are
additional inputs to the regional command and are not downloaded or generated by the national command.
Use UTF-8 CSV with a header, comma separators and decimal points. Keep the 12-digit ARS codes as strings.
The annual producer must explicitly supply `release_status=checked`, `release_blockers=[]`,
`coverage_status=complete` and `territory_status=checked`. Any supplied `conflict_status` must be
`clear`. Missing fields, unresolved coverage and mismatched input checksums stop the run.
Resolve the cause in the source data. Editing a manifest cannot establish geographic coverage.

The packaged annual command alone does not produce an accepted input. On the study data a `--method cohort`
run stays a draft because of unresolved territory, unassigned cells and unresolved persons. A
`--conservative` run always carries modelled geography. For the illustrated run, the cells with more
households than adults were also pooled outside this repository.

| File | One row per | Fields and meaning |
| --- | --- | --- |
| `ages.csv` | municipality and age interval | `ars,year,start,male,female`. Start is the inclusive lower age. The next start closes the interval. The last is open through 100+. All 17 original boundaries must occur. |
| `prior.csv` | district of a participating municipality | `ars,district,prior_date,population,hh,one,two,stock`. Use December or 31 December of the previous year, e.g. `2024-12`. The last four fields may be empty. Stock requires full district coverage in that municipality. |
| `district_weights.parquet` | cell and intersecting district | `ars,cell_id,district,weight`. Use matching district identifiers and nonnegative fractional overlaps adding to one for every participating cell. |
| `stock_zones.csv` | cell in a municipality with a stock prior | `cell_id,district`. For the housing adjustment only. In Wolfsburg the nearest district to the cell centre determines the spare capacity pool. |
| `control_keys.parquet` | annual cell | `cell_id,ars,parent,control_id,resolution`. Use the 100 m grid ID as control ID for `100m`. Pool only within a municipality and a 1 km parent, using one distinct ID and `1km_within_ars`. |
| `with_minors_soft.parquet` | control ID as the unique index | `with_minors_soft` is the annual estimate of households with minors. `with_minors_by_size` is its size-compatible target. Record `year` and `grid_sha256` (SHA-256 of the uncalibrated `cells_100m.parquet`) when generating these targets. Supply weighted counts once per control. |

The control keys and minor targets come from the regional household preparation. The basic annual grid
alone does not supply these two tables. Check household sizes, private ages and dwellings before fitting.
Every household needs an adult. Cells with too few adults can be checked together within a shared parent.
Do not repeat a pooled count for each member. For a new geography, change the crosswalk when boundaries
change and harmonize prior districts to a common footprint. A municipality absent from `prior.csv` keeps
the annual spatial distribution unless the optional site check below applies. It still receives the age refinement. For capacity and EstIP exports,
retain the explicit `has_reference_2022` flag. Zero residents alone cannot distinguish an old empty
cell from a new site. Re-export older ambiguous grids before calibration. New sites inherit
the municipality's RegioStaR codes where available. If a successor has no known code,
supply a current municipal classification before using the eqasim ownership model.

### Checking changes of building location

A new cell can appear when a map edit shifts the point used to assign an existing building.
For example, the outline of a school in Peine crossed the 100 m grid. All the building weight
at the new location came from earlier footprints in neighbouring cells. In Reislingen a service
housing development had a residential OSM footprint despite missing local cadastral support.
The first case merits a correction. The second keeps its estimate.

To enable the check, supply `site_evidence.parquet` in the regional input directory. Without it
the calculation is unchanged. Produce one row per annual cell from the same historical snapshots
and municipal boundaries used to fit the grid. Never use observed target-year district counts.

| Columns | Meaning |
|---|---|
| `cell_id`, `ars`, `year`, `grid_sha256` | Annual keys, target year and SHA-256 of the uncalibrated 100 m Parquet file. |
| `local_housing_m2`, `osm_home` | Residential footprint area in the assigned municipality and a boolean for any intersecting OSM dwelling in that part of the cell. Include mixed residential use and clip to the municipality. |
| `weight_before`, `weight_after`, `inherited_across` | Nonnegative old and new building weights and the part of the new weight inherited from another cell. Compute the last field from intersecting footprints and the old weight per square metre. |
| `other_use`, `all_moved` | Every contributing building carries an alternative use in the municipality and every point moved from another cell with positive prior weight, respectively. Both are booleans. |

The optional helper `cleancensus.estimation.sites.building_evidence` aggregates the latter two
flags and the current and inherited weights. Supply one row per positive current building with
`cell_id`, unique `oid`, point coordinates snapped to the grid (`x,y`), previous coordinates for
the same object (`x22,y22`), current and previous weights (`prob,prob22`), inherited weight
(`from_elsewhere`), a boolean `anchor` for the point inside the municipal cell, `use` (1 residential,
0 other, −1 unspecified), and OSM `shop` and `amenity` values (empty strings if absent). For new
IDs the three prior values can be missing. The upstream spatial overlay must still account for
all intersecting old objects. Derive `osm_home` from all local residential intersections, including
unweighted ones. Unknown evidence must never be treated as a confirmed alternative use.

Only extra cells with zero earlier weight, both flags and no local residential evidence qualify.
The transferable share is the inherited fraction of current weight. The procedure moves the same
share of ages, household attributes, child targets and dwellings to occupied census cells with
cadastral housing in the same municipality. It uses remaining headroom under the original 5% limits,
preferring the same kilometre square. It skips pooled controls, institutional residents and split
district assignments, and respects stock districts and site ceilings. Any unallocated share stays
in place. Inspect `site_transfers.csv` for source and destination keys and the fraction of each
source profile transferred. The original annual release checks still apply.

## How the fit works

1. Scale each district's prior share to the target municipal population. Minimize the squared errors
   divided by the starting district count (at least one). Penalize large changes per resident with a
   weight of 0.1. Where supplied, household, single and pair counts enter with a weight of 0.25.
2. Apply one multiplier per eligible cell. Preserve the size mix, municipal household margins, broad
   age bands by sex and the dwelling limit. Exclude new sites, pools, cells with non-private residents
   and cells without household support. In Wolfsburg only the unoccupied capacity can move, within
   5% of cell stock and a fixed municipal total. This capacity is not observed vacancy.
3. Within each sex and original age interval, distribute excess weight to age classes with a deficit.
   The private and non-private populations in each cell keep their respective broad age totals.
4. Fit three household categories (only residents aged 65+, mixed ages, no residents aged 65+) with
   sizes and children fixed. Represent the open 6+ size by adjacent integers around its mean. Move
   as little status weight as possible within the same parent and municipality. Widen to the same
   municipality only when necessary. Rebuild both grids, balances and grouped controls.

`manifest.json` records the inputs, output hashes, coverage and warnings. Use `household_controls.parquet`
with `control_keys.parquet` and `with_minors_soft.parquet` for weighted constraints. Join by
`control_id` and count each pool once. Use `with_minors_by_size` as the sole size-compatible
household target. The five family categories with minors describe a separate family measure
in the grids. They are excluded from both household and pooled controls. The adjusted senior
counts are already in the grids and controls. The household size and age checks do not prove an integer
assignment to buildings or the availability of survey donors.

## Earlier study only, Greater Braunschweig 2025

The regional run used [LSN A100002G](https://www1.nls.niedersachsen.de/statistik/html/param_haupt.asp?DT=A100002G&IFR=1&LN=5)
for 113 municipalities and [LSN A100002V](https://www1.nls.niedersachsen.de/statistik/html/param_haupt.asp?DT=A100002V&IFR=1&LN=4)
for single ages in seven cities. Local priors included [Braunschweig's 2024 register](https://www.braunschweig.de/politik_verwaltung/fb_institutionen/fachbereiche_referate/fb01/ref0120/stadtforschung/Infoline_StaFo_BS_2025-04_Bevoelkerung_2024.pdf#page=13)
and [Wolfsburg's district reports](https://statistik.stadt.wolfsburg.de/Informationsportal/Upload/Veroeffentlichungen/HTML/Stadtteilreports/index.html).
The other five sources were [Salzgitter](https://www.salzgitter.de/rathaus/monatsberichte/Monatsbericht_202412.pdf),
[Peine](https://www.peine.de/de-wAssets/docs/mediadaten_stadt/eigene_daten/101/einwohnerzahlen-monatlich/2024/31.12.2024.pdf),
[Cremlingen](https://www.cremlingen.de/files/Rundschau2024/2024_Rundschau_12.pdf#page=3),
[Wolfenbüttel's archived table](https://web.archive.org/web/20250809170617id_/https://www.wolfenbuettel.de/PDF/Bev%C3%B6lkerungsfortschreibung_Wolfenb%C3%BCttel_und_Ortsteile.PDF?ObjSvrID=2672&ObjID=7166&ObjLa=1&Ext=PDF&WTR=1&_ts=1736404599)
and [Langelsheim's historical counts](https://www.langelsheim.de/loadDocument.phtml?FID=3960.942.1&Ext=PDF#page=12).

The December 2025 registers informed method selection. Their district counts did not enter
the 2025 spatial fit. All entries below are mean absolute errors in residents per district,
using the same municipal totals. The later check holds 2025 totals fixed in four recurring
municipalities. Only the refit and the later benchmark use December 2025 district shares.

| Observation | Annual grid | Calibrated 2025 grid | Unchanged previous December shares | Separate refit |
|---|---:|---:|---:|---:|
| December 2025, 189 districts | 51.64 | 33.62 | 29.64 | — |
| September–December 2026, 96 districts | — | 38.08 | 23.35 | 28.45 |

The calibrated grid improved on unchanged shares in 78 of 189 districts (RMSE 54.67 residents,
WAPE 1.03% for the grid). In Wolfenbüttel its MAE was 36.37 against 13.01. The unchanged
shares are a useful benchmark even where the joint cell constraints make them unattainable.
These comparisons cannot establish local accuracy in the other 106 municipalities or at new sites.

The illustrated run covers 45,359 cells, 617,926 estimated dwellings and about 557,134 weighted households.
Of 1,133,421 residents, about 1,114,380 live in private households. The ten pooled controls cover
296 cells. The 45,073 controls passed a separate enumeration of feasible weighted household patterns
after 271 senior conflicts were resolved. Keep detailed family types soft in the 3,180 flagged controls.
The mean absolute error in the share of one-person households is 6.40 percentage points in the
146 districts with household observations. Register and survey definitions differ.

The difference between these households and the census total is not the change since 2022. The household
fit does not return the census total even for an unchanged census-date population. Only `household_change`
in `balance.csv` measures the change. According to a [review](https://github.com/TUBS-IVS/cleancensus/pull/27#pullrequestreview-6561988163),
the household rates of this run were also shifted towards the 2023/24 microcensus. Its household change
is then not a pure effect of population and age. This repository does not record that shift.

### Sensitivity to the census household fit

A separate local study rebuilt the 2022 household profiles using private residents only and
protecting positive published categories up to one household or their starting weight,
whichever was smaller. It kept the annual population surface, municipal controls and district
priors fixed, then repeated the household fit and regional adjustment. For the same 43,044
occupied cells with a reference, 485 of 84,833 published positive size categories ended below
half a household, compared with 3,321 in the illustrated run. This measures retention of
published information. Disclosure protection limits its value as a test of the true counts.
Both counts depend on the threshold of 0.5 households. The protection is a lower bound of at most one
household, and many protected categories end at that bound. The
[review](https://github.com/TUBS-IVS/cleancensus/pull/27#pullrequestreview-6561988163) therefore finds a
much smaller gain at a higher threshold.

The mean absolute district error was 33.69 residents (RMSE 54.59, WAPE 1.03%) against 29.64
for unchanged prior shares. At the later dates the corresponding errors were 38.00 and 23.35.
Average absolute share errors were 6.37 percentage points for one-person households over 146
districts and 3.56 points for two-person households over 112 districts. These changes are small.
The corrected inputs resolved 252 senior conflicts and produced 109,149 weighted households with minors and 3,010 warnings on
the detailed family types. All 45,073 weighted controls admitted household compositions with
an adult. The study is a draft because of its local reference, external preparation and
modelled geographic assignments. The release command rejects this earlier study input.

### Seven boundary exceptions in the earlier study only

The model retains the source assignments. Two cadastral snapshots place seven cells outside the
assigned municipality. The summed model weight is 64.14 people, all still in the regional totals.
These are possible assignment differences, not confirmed errors. The rows below describe this region only.

| 100 m cell in EPSG:3035 | Model municipality | Cadastral centre | Residents, rounded |
| --- | --- | --- | ---: |
| N3221300E4333300 | Baddeckenstedt | Holle | 26.41 |
| N3272000E4355700 | Gifhorn | Wagenhoff | 13.28 |
| N3252100E4357500 | Vordorf | Meine | 10.91 |
| N3215200E4340500 | Salzgitter | Haverlah | 7.67 |
| N3221600E4338300 | Baddeckenstedt | Elbe | 5.87 |
| N3233600E4372900 | Erkerode | Evessen | <0.01 |
| N3277800E4353600 | Groß Oesingen | Ummern | 0.00 |

The [README figures](../README.md#annual-estimates) use a 1 km square with complete census references
and a classified regional grid. [The compact figure table](../tools/readme_figures/tables/annual.json)
contains the cell weights, square classes and the seven district comparisons. Regenerate all eight SVGs
with `python -m tools.readme_figures draw`.
