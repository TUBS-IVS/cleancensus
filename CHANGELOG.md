# Changelog

**Note on versioning:** versions below refer to **data harmonization snapshots** (the results
of specific pipeline runs); the software itself is versioned independently — see
`CITATION.cff` / `pyproject.toml`. In the new pipeline a single run with `derived_tenure = true`
produces what previously required two separate runs (v2 topic harmonization + v3 tenure),
all in one `version_tag`.

All notable changes to cleancensus are documented here.
Dates are the date the run was validated or the version was released.

---

## README — 2027-01-02

- **What a model makes of it:** a new section shows the way from both grids to the synthetic population of the transport model
  [eqasim-bs](https://github.com/TUBS-IVS/eqasim-bs), and the four repositories that share the work. Its figure and the cards are drawn in eqasim-bs
  and shown from there, so both pages always show the same version.

## Title figure — 2027-01-02

The grids and their computation do not change.

- **Four tables instead of one:** the title figure of the README now runs through residents by age, households by size, buildings by type and
  dwellings by floor area. Our transport model reads all four from the cells. Before, it only showed the dwellings.
- **One scale:** the height of a column now grows with the square root of its share in Germany, so that the tables can be compared.

## README — 2027-01-01

The grids and their computation do not change.

- **Order:** the README now tells the problem, the method, the result and, as an option, the way to the end of 2025. Its text has about 1,600 words
  instead of 8,800.
- **New animation:** one square kilometer passes all steps, from the published tables to CleanCensus 2022 and on to the end of 2025.
- **Moved, not removed:** [How it works](docs/HOW_IT_WORKS.md) holds the details of every step, [Results and checks](docs/RESULTS.md) the comparisons,
  maps and limits, [Build and use the grids](docs/USAGE.md) the runs, files and raw data. The figures on 2025 that left the README are in
  [A regional estimate for 31 December](docs/regional-estimates.md#the-estimate-in-pictures).
- **Check of 2025:** text and figure now name a second yardstick. For the change of 170 districts, the registers of 2024 carried on unchanged are off by
  31.5 residents, which is no clear difference to the 34.5 of the estimate. `compare` writes them into the column `carried_on` of `districts.csv`.
- **Map of Germany:** its title now says that residents are shown per square of 1 km.

## Annual estimate 2025 — 2027-01-01

The census grids do not change. The [estimate for Greater Braunschweig at the end of 2025](docs/regional-estimates.md#greater-braunschweig-2025-for-eqasim)
was computed again.

- **Residents per building:** `cleancensus/estimation/buildings.py` gives every building on a map its residents. The networks learned on
  almost all of Germany, Greater Braunschweig included. In a test with networks that had not seen the tested part of the country, the error per
  square kilometre falls from 19.0 to 13.1 percent of the residents, counted in every populated cell. The [trained networks](docs/regional-estimates.md#building-model) ship with the package.
- **New housing:** follows the official completions, and lost housing the official losses. Houses that were only drawn anew, or added to the map
  long after they were built, no longer count as new. 579 cells join those of the census, before it were 1,761.
- **Ages:** people no longer only grow older where they lived. They move, and others of their age take their place
  ([method](docs/regional-estimates.md#greater-braunschweig-2025-for-eqasim)). Before, the student quarters of Braunschweig had lost half of their students. In three towns, the
  registers by district and age up to the end of 2024 are part of the estimate. The error of the age shares in Braunschweig falls from 0.83 to 0.36 points.
- **Result:** the change of 170 districts is off by 34.49 residents on average, before 34.51. Unchanged census shares are off by 60.60.
- **Recompute it:** `python -m cleancensus.estimation.greater_braunschweig` makes the grid from 29 input tables in four minutes and checks it. Before, the steps lay in study
  folders outside this repository.
- **Tools:** `tools/read_osm_buildings.py` reads the buildings of a map extract, `tools/train_building_model.py` trains and tests the networks.
- **README:** seven new animated figures on the method, the test, new housing, the change, the ages, the student quarters and the check against registers.

## Repository — 2027-01-01

The grids do not change. The repository now holds the production version only.

- **Code:** The household step knows one rule, the one of CleanCensus 2022. The profiles and branches for v8.1 to v10 are gone, and so are
  the joint fits of the pilot. The size table of the census is read once instead of twice.
- **Removed:** the household variants A to O with their tools, tests and reports, the original notebooks, two acceptance reports, finished
  plans, unused images, the profiles `config_tier1_2.toml` and `config_e2e.toml`, and the dependency `notebook`.
- **Record:** [Earlier attempts](docs/EARLIER_ATTEMPTS.md) says what was tried, what came out and how to run it again.

## CleanCensus 2022 — 2026-12-31

The finished national grids for the census date (working name v12). The [production profile](config_cleancensus_2022.toml) builds them
from the complete base grids (v8) in one step ([build](docs/CONFIG.md#national-build)). Against v10:

- **Names:** The files are called `cleancensus_2022_100m.parquet` and `cleancensus_2022_1km.parquet`, and the reports carry the same name
  ([all names](docs/DATA.md#file-names)). `config_denoise.toml` is now `config_cleancensus_2022.toml`, `config_v8.toml` is now
  `config_base_grids.toml`, and the profiles of v8.1 to v10 are in [`superseded/`](https://github.com/TUBS-IVS/cleancensus/tree/aebbd31/superseded).

- **Ages of the 100 m cells:** The census table of eleven age groups enters as a
  [second measurement](docs/METHOD.md#second-measurement-of-the-cell-ages). The archive needs its 100 m table.
- **Households:** The [reconciliation](docs/METHOD.md#household-reconciliation) holds every published size near itself, accepts gaps
  within the census noise and goes three quarters of the way.
- **Acceptance:** `tools/household_release.py` counts only missing persons beyond the noise and also checks the distance to the
  published sizes and the mean age ([conditions](docs/DATA.md#tools-that-check-the-output)). `tools/release_evidence.py` computes the
  other figures of the documentation from the finished files, and `tools/verify_raw_data.py` also looks for the 100 m table of the ages.
- **README:** New animated figures show the contradictions on a map, the second count of the ages, the household step, the results by
  federal state and the test with a synthetic population. All maps are drawn from the finished file. Figure 5 shows the whole method
  with the main rules around the fit, and 16 cards lead to their sections.
- **Profiles:** [`superseded/config_v10.toml`](https://github.com/TUBS-IVS/cleancensus/blob/aebbd31/superseded/config_v10.toml) holds the former standard. The number 11 was used for rejected variants.
- **Not included:** The [annual command](docs/RELEASES.md#running-the-regional-estimator) still reads extracts of v9 and v10 only.

[Results and digests](docs/RELEASES.md) · [Reasons and measurements](docs/superpowers/specs/2026-12-31-cleancensus-2022-design.md)

## [v10] — National category reconciliation on v8.2, 2026-12-30, superseded by CleanCensus 2022

[`config_v10.toml`](https://github.com/TUBS-IVS/cleancensus/blob/aebbd31/superseded/config_v10.toml) creates `v10_midctrl_dn` from the complete v8.2
release with the same category correction as v9. The 1 km grid is the same file as before.
[Results, digests and the reasons for the replacement](docs/RELEASES.md)

## [v8.2] — National household reconciliation, 2026-12-30, superseded by CleanCensus 2022

`config_v82.toml` builds `v8.2_midctrl_dn` from the v8 release with
[AB90](docs/CONFIG.md#national-build) and two new rules. Residents outside private households are no
room for households, and a household count that the census publishes above zero is no longer emptied. As in v8.1,
only the 21 household categories at 100 m can change. `tools/household_release.py` measures a household release
against its reference and checks the acceptance conditions. `config_v81.toml` and `config_v9.toml` keep the former
rules, so that the superseded releases can still be computed ([at `aebbd31`](docs/EARLIER_ATTEMPTS.md)).

## [v9] — National category reconciliation, 2026-12-28, superseded by v10

[`config_v9.toml`](https://github.com/TUBS-IVS/cleancensus/blob/aebbd31/superseded/config_v9.toml), the national production profile of this release, creates `v9_ab90_midctrl_dn`
from the complete v8.1 release. It preserves the 1 km grid and all AB90 household estimates. At 100 m, independent category
tables are checked against each 1 km square. Any excess is reassigned within each cell. The same correction
is available after the final rake in fresh fits of all 16 independent tables, including the nine optional ones.
Six linked tables stay outside this step. [Results and migration](docs/RELEASES.md)

The separate household feasibility audit now distinguishes released zeros from missing observations,
tracks partial bounds and distinguishes the selected cells of a square from the coverage of the source.
It writes separate reports and leaves all estimates unchanged.

## [v8.1] — National household reconciliation, 2026-12-28, superseded by v8.2

`config_v81.toml` builds `v8.1_midctrl_dn` using [AB90](docs/CONFIG.md#national-build).
Keep the completed `v8_midctrl_dn` files, reports and manifest. On a fresh installation first build that reference
with `config_v8.toml` (now `config_base_grids.toml`), which retains the previous national profile. The v8.1 data release leaves population and
household totals per cell and the entire 1 km file unchanged. Only the 21 household categories at 100 m can change.

## Changes through v8 — Gemeinde controls, Destatis supplement, RegioStaR BBSR 2022, vacancy topic

The following entries describe the profiles at the time of each change. The former denoised reference
is now available as `config_base_grids.toml`. See [Quick start](README.md#quick-start) for the current commands.

To get all new values at once, fetch the new raw archive (`bash tools/download_raw_data.sh`) and run a config with all
`[stages]` on, such as `config_base_grids.toml`, with `--from merge --force` in a separate output directory. The sections below name the shorter way
for single changes.

### Every feature is on by default

- **Defaults:** `[denoise] enabled` is on in every run from the raw data (all raw→prepared `[stages]` on), and
  `[harmonize] derived_tenure` and `derived_vacancy` are on unless `extend` is off. Before, all three were off if a config
  did not name them. Every feature keeps its own switch ([docs/CONFIG.md](docs/CONFIG.md)).
- **Configs without a `[denoise]` section** are refused in a run from the raw data if their `version_tag` does not end in
  `_dn`. Add the ending, or keep the former result with `[denoise] enabled = false`.
- **Configs without `derived_tenure` or `derived_vacancy`** now get these columns. The next run also adds them to the finished
  files of the same `version_tag`. With `false`, the files stay as they are.
- **Shipped configs:** `config_full.toml`, `config_tier1_2.toml`, `config_demo.toml` and `config_e2e.toml` run with denoising
  and have tags ending in `_dn`. Their intermediate files are in `data/work_denoise/`. The first national run computes all
  stages, unless another run with denoising has already filled this folder. `config_demo.toml` now requires such a national
  run with denoising, for example of `config_full.toml`. `config_mid_controls.toml` remains the run without denoising, for
  comparisons. `config.example.toml` derives the vacant dwellings, too.

### Building counts harmonized together with dwellings in the MiD control configuration

- `config_mid_controls.toml` and `config_denoise.toml` now harmonize
  `Geb_Gebaeudetyp` together with `Whg_Gebaeudetyp`. Before, only the dwellings were matched to the 1 km cells, so a
  cell could have apartments but no apartment building in the building table.
- `config.example.toml` names both topics, too. New test: no `config*.toml` may harmonize `Whg_Gebaeudetyp` without
  `Geb_Gebaeudetyp`.
- Docs: `config_tier1_2.toml` is a wider scope (9 topics), not the basis of the eqasim-bs file;
  example "Additional topic for an existing file" in `docs/CONFIG.md`; `docs/DATA.md` explains why zeros in
  non-harmonized topics stay ambiguous.

### Corrected values

These fixes change output values. Files of earlier runs still have the errors. The fixes have no switch: the
switches of the next sections restore the former fit of their own tables, not a whole former file.

- **Age by sex:** where the municipal table lists neither men nor women of an age, that age gets the
  national male share. Before, everybody of that age became female, mostly in small municipalities.
- **Backfilled cells:** one cell without a municipality no longer sends all other backfilled cells to
  the national age and sex shares. A missing municipal key stays missing instead of the text `<NA>`.
- **Schwedt/Oder and Pinnow:** their cells carry the municipal keys of the census date and find their
  rows in the municipal and RegioStaR tables. Work files made before have to be made again from `gemeinde`
  on (`--from gemeinde --force`); a run that would build on them is refused before it starts.
- **`--fill harmonize`:** published municipal values stay, and only the gaps are filled from what the
  published values leave of the Kreis. Before, the labour force and the vocational qualifications of
  published municipalities were overwritten. `erwerbsstatus` covers persons of all ages, not 15+.
- **`ages`:** the log says how many residents are lost between the 1 km and the 100 m level.

### Census denoising

- **`[denoise]` switch (byte-identical when off):** the new stage `denoise` estimates
  the age, household-size and household-total values of every 100 m cell from all other published
  tables of the cell and a local profile, and combines the estimate with the published value
  under the noise model of the Zensus 2022 grid. `ages_100m`, `topics8_100m` and `extend_100m` fit to
  the denoised values; the published age tables and household totals in the output files stay
  raw. The run works in `data/work_denoise/`, needs a `version_tag` ending in `_dn` (refused
  without the switch) and all raw→prepared stages. Method and changed columns:
  [docs/METHOD.md](docs/METHOD.md#7-denoising-of-the-100-m-cells-denoise), keys:
  [docs/CONFIG.md](docs/CONFIG.md#denoise), files: [docs/DATA.md](docs/DATA.md).
- **`config_denoise.toml`:** national MiD control profile with denoising.
- **`tools/denoise_check.py`:** acceptance check on the raw tables (exit code 0 if all limits hold).
  It measures the average age and hidden values; persons per household is a consistency check only.
- **Traceable runs:** a denoised run keeps its model and report next to the output files, and the run
  manifest names the parameters the output was made with, and the config's values where they
  differ. Without the switch the manifest is unchanged.
- **Several denoised tags:** `denoise` and the stages behind it are redone when the `[denoise]` values
  differ from those of the shared work files; `--from` refuses to build on foreign values.

### Country of birth values change

- `Geburtsland` (and `Pers_StaatsangGruppen` when requested) are now fitted in two steps:
  Deutschland/Ausland against the adjusted total, then the four groups inside Ausland
  (`[harmonize] two_level_topics`, default `true`; method in `docs/METHOD.md`). Before, all six
  columns were fitted side by side, so persons born abroad counted twice and every value shrank.
- Share born in Germany, national run of this topic alone from the official table: published
  81.15 % (10 km); before 69.04 % at 1 km and at 100 m; now 81.15 % at both levels. Deutschland +
  Ausland equal the adjusted total and the four groups equal Ausland in every cell, and cells with
  foreign-born persons but no published group get groups.
- All other columns are unchanged. `two_level_topics = false` restores the former fit of these two tables.
- Existing files keep the old values until `topics8` runs again (`--from topics8 --force`). Runs that
  only compute the additional topics on top of a finished file carry the old values over.
- A run that would build on `topics8`, `aggs` or `regiostar` files of the other fit is refused before it starts,
  also if the stage that wrote them is switched off.
- The built-in sanity check tests both levels of `Pers_StaatsangGruppen` when it is requested;
  `Geburtsland` is covered by the consistency report.
- The `sanity` stage writes a consistency report, `consistency_<version_tag>.csv`: which accounting rules
  hold in the finished cell files, computed in blocks of whole 1 km squares. Findings never fail a run
  (`[run] consistency_report`, default `true`).
- **New file names:** the values change, so the national profiles `config_mid_controls.toml` and `config_denoise.toml` write new
  names, and the old names stay with the old files: `v6_midctrl` and `v6_midctrl_dn` with this change, `v7_midctrl` and
  `v7_midctrl_dn` since the [rules for small cells](#small-cells-homes-shared-household-groups-and-expected-owners-change), and
  `v8_midctrl_dn` since the [rule for the number of households](#number-of-households-changes-with-denoising). Files without
  denoising do not change with the last one.

### Ages change

- `ages` fits the 10 km and 1 km squares again to the published table with eleven fine age groups (under 3, 3–5,
  6–9, 10–15, 16–18, ...; `[harmonize] fine_age_groups`, default `true`;
  [docs/METHOD.md](docs/METHOD.md#single-ages-ages-stage)). The table got lost without a message when the raw data
  came from z22data, which lacks it. Since then the ages 0–2, 3–5 and 6–9, for example, were split as in the area above.
- Lower Saxony, persons per municipality against the official table by single year: the error falls from 5.3 % to
  1.7 % for the ages 0–2 and from 5.5 % to 2.4 % for the ages 16–17.
- All age columns change, and with them age by sex and the age aggregates. The number of persons of every square and
  cell stays. The 1 km output has eleven more columns ([docs/DATA.md](docs/DATA.md#fine-age-groups-when-fine_age_groups--true)).
  `fine_age_groups = false` restores the former fit of the ages.
- **New archive needed:** `Alter_in_infrastrukturellen_Altersgruppen.zip`. `bash tools/download_raw_data.sh` fetches it;
  without it `merge` stops before it downloads anything.
- All work and output files from `merge` on have to be made again (`--from merge --force`). A run that would build on
  work files of the other fit, or combine 100 m ages with other 1 km ages, is refused before it starts.

### Dwellings by building type change

- `Whg_Gebaeudetyp` is now fitted to the published values of the cell itself
  (`[harmonize] full_weight_dwelling_types`, default `true`; method in `docs/METHOD.md`, section 3).
  Before, every cell below 50 dwellings was pulled towards the mix of its 1 km square, which put
  dwellings in multi-family houses into cells that publish none.
- Eight districts around Braunschweig: of 301,155 dwellings in multi-family houses 19,542 were in cells
  whose published types show none, now 196. The cells meet the sums of every 1 km square; before, one of
  2,410 squares missed by 3.7 dwellings.
- Only the ten dwelling-type columns change, at 1 km and at 100 m. `full_weight_dwelling_types = false`
  restores the former fit of these columns.
- Existing files keep the old values until `extend` runs again (`--from extend --force`).

### Buildings by type change

- `Geb_Gebaeudetyp` is now fitted to the published values of the cell itself, and hidden numbers come from the
  dwellings by type of the same cell (`[harmonize] building_types_from_dwellings`, default `true`; method in
  `docs/METHOD.md`, section 3). A block of flats is one building, which the census hides, but its dwellings stay visible.
- Germany at 100 m: 1,171,174 cells publish dwellings of a type but no building of it. 253,405 of them, with 1.74 M
  dwellings by type, have no published building total either and got no building at all; now they get one or two
  before the scaling.
- Test with known buildings around Braunschweig: the share of buildings in the wrong class (one- and two-family,
  multi-family, other) falls from 13.6 % to 4.7 %.
- Only the ten type columns and the adjusted total of `Geb_Gebaeudetyp` change, at 1 km and at 100 m. The published
  total stays. `building_types_from_dwellings = false` restores the former fit of these columns.
- `sanity` compares the adjusted building totals with those of the other building tables in the cells with a published
  total only, scaled per square, because the other tables have no estimated totals. New for all tables: `sanity`
  fails if the cells of a square miss its adjusted total by more than 0.1.
- `extend` stops if the 1 km or 100 m input lacks the dwellings by type or is the output of an earlier run.
- Existing files keep the old values until `extend` runs again (`--from extend --force`).

### Owner and renter households change

- A dash in the published owner quote is now read as "no owner" (`[harmonize] owner_quote_dash_as_zero`,
  default `true`; [docs/METHOD.md](docs/METHOD.md#quote-semantics)). Before, it counted as a missing value and
  the cell got the quote of its square: rental blocks got owners that the cells around them lost.
- The quote of a listed cell counts more: with a weight of at least 0.8, and fully (0.999) from 20 households.
  Before, the weight rose from 0.4 to 1 at 10 households ([docs/METHOD.md](docs/METHOD.md#100-m-downscaling)).
- Germany, with `expected_owners = false` (the default `true` changes the owners of small cells again, see
  [below](#small-cells-homes-shared-household-groups-and-expected-owners-change)): 7.27 M harmonized households
  (published: 7.16 M) live in cells with a dash. They held 1.33 M owner households, now 0.23 M. In the
  cells with a published quote the owner share rises from 49.7 % to 52.9 % (published 52.9 %). Cells below
  10 households are 4.8 points away from their published quote on average. The cells meet the owners of every
  square within 0.01 households.
- A 1 km square with a dash no longer gets the quote of its 10 km group. It holds the owners that its cells
  publish, mostly none. The owner share of Germany falls from 43.9 % to 43.8 %.
- Only the `EigentuemerHH_Tenure` and `MieterHH_Tenure` columns change, at 1 km and at 100 m.
  `owner_quote_dash_as_zero = false` restores the former fit of these columns.
- `tenure` reads the two raw quote files itself ([docs/CONFIG.md](docs/CONFIG.md)).
- Existing files keep the old values until `tenure` runs again (`--from tenure --force`, or from `extend` on if its
  settings change, too).

### Vacant dwellings change

- Squares and cells without a published vacancy rate no longer get the rate of the area around them
  (`[harmonize] vacancy_gaps_from_households`, default `true`;
  [docs/DATA.md](docs/DATA.md#vacancy-columns-when-derived_vacancy--true)). They have no vacant dwelling where as
  many households as dwellings are published, a small fixed number where there are more dwellings and a
  smaller one where there are fewer. A square holds at least what its own cells publish.
- Germany: cells with a rate keep 94 % of their published vacant dwellings, before 81 %. The
  total falls from 1.91 M to 1.81 M, as the published 10 km rates say.
- Only the `BewohntWhg_Leerstand` and `LeerstehendWhg_Leerstand` columns change, at 1 km and at 100 m.
  `vacancy_gaps_from_households = false` restores the former fit of these columns.
- Existing files keep the old values until `vacancy` runs again (`--from vacancy --force`, or from `tenure` or `extend`
  on if their settings change, too).

### Small cells, homes, shared household groups and expected owners change

Four new switches in `[harmonize]`, each `true` by default. With `false`, the columns of the former fit result bit by bit. Rules,
reasons and numbers: [docs/METHOD.md](docs/METHOD.md#rules-for-small-cells-and-homes). Published totals and the mark
`hh_count_unpublished_100m-Gitter` stay as published.

- **Cells without a published household count** (`fill_hidden_cells`): inhabited cells with up to 20 residents receive the
  households, dwellings, buildings and families that are expected for their residents. Before, they held 0 or an equal share of
  their square, and their neighbors took the households. Cells with 3 published households hold 2.95 households on average
  (before 3.34).
- **Residents outside private households** (`residents_outside_households`): the new column `Pers_ausserhalb_HH_100m-Gitter` at
  100 m estimates them per cell. Germany: 1.44 million residents in 34,545 cells.
- **Shared household groups** (`shared_household_groups`): household size, living arrangement and family type show the same
  one-person households, couples, single parents and other households in every row. Household size and living arrangement
  decide about the one-person households together, with the mean of their shares. The four consistency rules hold in every row of
  the national files.
- **Expected owners** (`expected_owners`): every square and cell receives the owners that are expected for its kind of row. It
  needs `owner_quote_dash_as_zero` and is `false` if that switch is `false` and `expected_owners` is not set. Germany:
  0.28 million owners in cells with a dash (before 0.23 million) and an owner share of 43.8 %. Cells with a published
  quote hold 51.9 % owners (published 52.5 %), since a quote of 100 % also occurs in cells with a rented dwelling.
- **Existing files:** finished output files, cached work files and prepared input files of the former fit are refused before a run
  starts. Compute them again with `--from topics8 --force`, or with `--from tenure --force` if only the owners differ, or set the
  switches `fill_hidden_cells` and `shared_household_groups` (and `expected_owners`) to `false`. The message names the file, the
  setting and the way out ([docs/CONFIG.md](docs/CONFIG.md#harmonize)).
- **Ages against a city register:** in 60 districts of Braunschweig, 2.2 % of the residents are in the wrong age group (2.1 % with
  denoising), against 10.7 % with the age structure of the whole city. Section "Comparison of the ages with a city register" in
  `docs/METHOD.md`.
- **Tools:** `tools/check_municipalities.py` compares a finished 100 m file with the municipal tables of the census, and
  `tools/small_cell_constants.py` measures the constants of the new rules again
  ([docs/METHOD.md](docs/METHOD.md#9-checks-from-outside-and-constants)).

### Number of households changes with denoising

- **New switch** `[denoise] calibrated_households`, `true` by default. The denoising moved households into small cells: a published 3,
  which is too high on average, was raised further. The number of households now follows a rule of its own. Rule, reason and
  numbers: [docs/METHOD.md](docs/METHOD.md#household-total).
- Only the household tables, the owners and the renters of files with denoising change. The ages and all files without denoising
  stay. With `false`, the columns of the former denoising result bit by bit.
- **Existing files:** `config_denoise.toml` writes `v8_midctrl_dn`. Work files of the former denoising count as computed with other
  settings and are computed again. A stored model (`model_path`) of the former denoising needs `calibrated_households = false`.
- **Report of the denoising:** the remaining variance in `denoise_report_<tag>.json` and in `tools/denoise_check.py` now follows
  from the weights that the estimate uses in each cell, so that it also shows this rule. Before, it assumed one common, best weight
  for all cells. The values of all fields change, most of them become smaller. The estimates stay. Reports written before this change
  hold the former definition, also the one of the first build of `v8_midctrl_dn` on 25 December 2026.
- `tools/small_cell_constants.py` also measures how many households stand behind a published number.

### `tenure` and `vacancy` can run again

- Running one of them again on a finished national file (`--from tenure --force`) stopped with an error,
  because the 100 m file already had its columns. They are now replaced; the values are those of the first run.

### Output files name the settings they were fitted with

- The 1 km and 100 m output files store `two_level_topics`, `full_weight_dwelling_types`,
  `building_types_from_dwellings`, `owner_quote_dash_as_zero`, `vacancy_gaps_from_households` and
  `fine_age_groups` in their parquet metadata
  ([docs/DATA.md](docs/DATA.md#settings-stored-in-the-output-files)). A run whose config differs from
  the files it would build on or check is refused before it starts, and so is one that would change the
  1 km file under a finished 100 m file of the other mode (national or subset). Files from before this
  change count as the former fit, so they need all these switches `false` or a new `extend` run.
- They also store the harmonized `topics` and, at 100 m, the districts of a subset (`ars_prefixes`). Before, a run with
  the same `version_tag` but other districts or topics took over the finished files without a word. Now it is refused.
  Files without these two entries are still accepted, with a warning.
- Values, columns and row groups are unchanged, but the hash of the output files is not: compare
  them with older files by content.

### Run safety

- **No half-written files:** stage outputs, the conflict report and z22 downloads get their final name
  only when they are complete. An interrupted run can be resumed without deleting files.
- **Interrupted `--force` runs:** a run on files that the interrupted run was still to replace stops and
  names the command that computes them again. Before, it took the old files as finished.
- **Other rule for owners or vacancy:** if only `owner_quote_dash_as_zero` or `vacancy_gaps_from_households` differs from
  the finished files, the message names `--from tenure --force` or `--from vacancy --force`. Before, it named `extend`,
  which computes all additional topics again.
- **Subset runs with `--force`:** a subset run cannot write the national 100 m tables of `topics8`. It is
  now refused without denoising, too, instead of building the next stages on the old tables.
- **Strict config:** unknown sections and keys and on/off values in quotes are errors. Before, they were
  ignored or read as `true`. `destatis_raw_dir` and `regionaltabellen_xlsx` now have an effect;
  a `destatis_raw_dir` without any of the ZIPs stops `merge`.
- **`extend` no longer mixes new and old tables:** with raw stages on, `ages`, `topics8` and `regiostar`
  must be on as well, or `extend = false`; otherwise the run stops before the first stage.
- **Checks notice missing values:** `sanity` fails if a harmonized total or category is missing and names
  the column. With `sanity = "skip"` the run summary says that the checks were skipped.
- **IPF at its iteration limit:** a warning per topic and level names the number of parents and the largest
  margin error left. Results are unchanged.
- **Tolerance of the topic fit:** the parameter `rake_tol` of `downscale_topic` is removed, since it had no effect
  ([when the raking ends](docs/METHOD.md#raking-rake_to_margins)). Results are unchanged.
- **More than 61 cores on Windows** no longer stop the ages and topic stages.
- **Run manifest:** records `derived_vacancy`, and the commit of cleancensus instead of that of the
  folder the run was started from.
- **CLI:** `--fill` without `--gemeinde-controls` is an error. Help and docs of `--from` say that finished
  stages are only recomputed with `--force`.
- **Tools:** `download_zensus_grid.py` ends with exit code 1 if a download failed; `verify_raw_data.py`
  accepts GENESIS exports whose flag columns are labelled, too; `verify_root.py` works with Windows paths.

### Documentation

- **README:** revised for the current state of the pipeline, with the effect of the corrections, the limits, the sources of all
  input files and all configurations that are part of the repository.
- **Figures:** the README and the method contain animated figures. `python -m tools.readme_figures draw` draws them from small
  tables of the census data and from the constants of the code ([tools/readme_figures](tools/readme_figures/README.md)). They replace
  the former flow chart of the stages. Among others, they show the sums of the cells before and after the harmonization and the
  single steps of the fit.
- **Method:** [docs/METHOD.md](docs/METHOD.md) now contains all equations, the weights of all tables and the fit of the
  single ages. Three statements are corrected. The exponent of 0.90 applies to seven topics instead of four. The raking ends at a
  deviation of 1e-12 instead of 1e-11 or after 1,000 iterations. A run stops if the total of a cell is missed by more than
  0.02 %, or if the totals and categories of a square differ by more than 0.01 % before the fit, whereas the sums of the
  categories are met approximately without a fixed limit. The section on the denoising is structured by its six steps.
- **Totals of the units:** 41.8 M dwellings by rooms and floor area (before: 41.2 M) and 43.1 M dwellings by building type and
  heating (before: 42.5 M), as in the 10 km table. The buildings by type, size and year belong to the buildings, not to
  the dwellings.
- **Official owner share:** the comparison now uses 44.3 % of the occupied dwellings in residential buildings without dormitories
  ([Destatis 2026](https://www.destatis.de/DE/Methoden/WISTA-Wirtschaft-und-Statistik/2026/02/eigentumsquoten-vergleich-022026.html)).
  No source was found for the former value of 43.6 %.
- **Municipal tables:** the documentation names the sources of both workbooks and all six files that are written.
- **Citation file:** `CITATION.cff` names the address of this repository.
- **Tests:** `tests/test_docs_links.py` checks the links, anchors and figures of the main pages, and `tests/test_readme_figures.py`
  compares the figures with their tables and with the code.

### Parallel execution, 100 m OOM fix, and raw-data tools

- **Parallel execution and vectorization (byte-identical outputs):**
  - Topic downscales run as (topic × parent-chunk) tasks on a shared worker pool using
    available cores minus 2 (`CLEANCENSUS_MAX_WORKERS` sets an upper bound).
  - The `ages` 1 km → 100 m downscale, `tenure`, and `vacancy` run in parallel.
  - `merge` and `totals` use vectorized operations.
  - A dependency scheduler starts each stage when its input stages complete.
  - All 18 work and output files of a full national run match the baseline SHA-256 hashes.
  - Frozen reference copies, bitwise equivalence tests, and mutant tests verify this
    invariant (`tests/reference/`, `tests/test_*_equivalence.py`).
- **Measured performance** (2026-12-15, Intel i9-14900K, 32 threads, `config_full.toml`):
  a full national run completes in 14.7 min (mean of 3 runs, range 13.9–15.2 min) vs.
  504 min on baseline `main`. Total CPU time drops from 512 to 160 CPU-minutes (3.2×
  less), and peak RAM drops from 58.7 to 45.5 GB mean (max 47.1 GB). Downloading the 480
  z22data files takes 13 s vs. 177 s. All 18 work and output files matched the baseline
  SHA-256 hashes in all 3 runs.
- **Fixed 100 m out-of-memory failure in `merge`:** `build_merged_table` now uses int64
  cell codes in two streaming passes (previously > 70 GB peak RAM). The 480 z22data files
  download with 8 parallel requests.
- **Raw-data download and verification tools:** `tools/download_raw_data.sh` downloads the
  23 Destatis ZIPs, BKG VG250, and the BBSR RegioStaR workbook. `tools/verify_raw_data.py`
  validates all raw inputs before a run. The GENESIS 1000A-2027 Gemeinde CSV remains a
  manual browser export.
- **`config_full.toml`:** full national configuration (all 14 topics, `tenure`, and
  `vacancy`).
- **National age vector fallback:** if `data/raw/national_age_vector.csv` is absent, the
  `ages` stage derives the vector from the "Deutschland" column of table 1000A-2027. If
  the file exists, the stage uses it unchanged. The fallback requires exactly one
  "Deutschland" count column and one valid count per age 0–100. Otherwise it stops with
  an error that names the age. `tools/verify_raw_data.py` runs the same check. The stage
  looks for the file only in `data/raw/`.
- **No network drive:** the `ages`, `gemeinde` and `gender` stages no longer fall back to
  files on `T:`. Without `data/raw/vg250/DE_VG250.gpkg` or the GENESIS 1000A-2027 CSV (or
  their config keys), the stage that needs the file stops with an error.
- **RegioStaR reference:** the `regiostar` stage no longer falls back to a workbook with the
  municipal boundaries of 2020. Without the BBSR workbook of 2022 it stops with an error. The
  older workbook can still be named with `regiostar_ref`.
- **Review round 1 fixes (PR #5):** `--from` windows match `main` again; worker pools
  honour cgroup CPU quotas, and `CLEANCENSUS_MAX_WORKERS` is a per-pool limit; a stage
  that fails with a large exception no longer blocks the scheduler; `merge` keeps the
  dtype of features that cover every cell; split stages read legacy caches;
  `tools/download_raw_data.sh` exits with status 1 on archive or extraction errors;
  `tools/verify_root.py` keeps candidate runs out of the reference root.
- **Download URL updates:** corrected Destatis, VG250, and BBSR download URLs in
  `README.md` and `docs/RAW_DOWNLOAD.md`.

### Corrected figures and pilot scores

- **Family targets of variant O:** the Braunschweig pilot read the raw 100 m family topic, in
  which suppressed values were stored as 0, so the targets were about 8 % too low.
  `tools/variant_o_pilot.py` now harmonises the topic from 10 km over 1 km to 100 m and stops
  if a topic is not harmonised. The stored results are rescored: the gain of the Family arm
  over Repeat is 5.7 (MiD) and 7.1 (SynPop) percentage points instead of 9.2 and 11.0, and
  about 160 cells per start get worse. The Family arm itself still has to be rerun.
- **Hero figure:** home ownership is now owner households over all households from the tenure
  stage. The old formula dropped cells with a suppressed rate and weighted by residents (56 %
  nationally instead of 44 %). The tool reads the harmonized output (`--parquet`) and no longer
  multiplies percentages by 100 when it saves a large file again. The image in the README is
  drawn again from the national file `v7_midctrl`.
- **National vacancy map:** `tools/make_attribute_gallery.py --macro` now uses the dwelling
  counts of the vacancy stage and stops if the file has none. The old formula counted suppressed
  rates as 0 (3.1 % nationally instead of 4.3 %). `--parquet` selects the output file. The
  images are drawn again from the national file `v7_midctrl`.
- **Equivalence gate:** `tools/equivalence_zgb.py` now fails when values are missing in only one
  file, when a reference column is absent or no longer numeric, when there is nothing to compare,
  and when the 100 m IDs differ by row. Before, these cases ended with PASS. The documented flag
  `--cols-from-ref` never existed and is removed from the usage text.
- **`tools/run_branch.py` on Windows:** the tool starts there now and leaves out the peak memory.

### Household tables (issue #4)

- **Tenure values change:** the owner quote no longer applies to households beyond the dwellings
  of the rooms table (dormitories and other dwellings that table leaves out). They count as renters,
  at 1 km and 100 m ([docs/METHOD.md](docs/METHOD.md#households-beyond-the-rooms-table)). `sanity`
  checks it.
- **New column `hh_count_unpublished_100m-Gitter`:** tells unpublished household counts from true zeros.
- **New report `person_household_conflicts_<version_tag>.parquet`:** the cells whose persons and
  household sizes contradict each other. Columns of both: [docs/DATA.md](docs/DATA.md).
- Existing output files keep the old values until `extend` and `tenure` run again
  (`--from extend --force`).

### Pipeline polish: unified logging, file-name registry, banner

- Central `cleancensus/logsetup.py`: stdlib logging with a colorized formatter
  (`HH:MM:SS │ LEVEL │ stage │ message`) that auto-falls back to plain output when stdout
  is redirected to a file; per-stage loggers throughout.
- All ad-hoc `print("[tag] …")` calls removed in favour of the per-stage loggers.
- New CLI flags `--verbose`/`-v` (DEBUG) and `--quiet`/`-q` (WARNING); default level INFO.
- `cleancensus/report.py`: an elegant startup banner (resolved config + enabled stages) and a
  closing run-summary box (per-stage timings, output row counts, sanity result).
- `cleancensus/names.py`: single source of truth for file names. work_dir intermediates use a
  stage-numbered scheme `NN_<stage>_<level>.parquet` (`01_merge_…` … `08_regiostar_100m`);
  every renamed file keeps a legacy read-alias so pre-existing artifacts still resolve.
- Public INPUT (`*_de_prepared.parquet`) and OUTPUT (`*_de_{tag}.parquet`) schemas are unchanged.

### z22data `households` totals were sparse at 1km/100m — reported & fixed upstream

- We found z22data's `households` feature (`Insgesamt_Haushalte_Groesse_des_privaten_
  Haushalts`) was severely under-populated at fine resolutions: national Σ z22 100m = 2.68M
  (6.7%), 1km = 34.8M (87%) vs the complete official 39.6M / ~40.2M — the cells existed but
  ~93% of 100m values were zeroed (10km was fine). Root cause (per the maintainer): the
  early census-grid CSV lacked an `Insgesamt_Haushalte` column, so totals were inferred from
  the sum of household-size categories, and that SQL dropped cells without all size classes.
- Effect on us: the topics8 1km→100m household downscale collapsed the whole km² household
  mass onto the single non-zeroed child per dense block (`make_child_totals_adj` scales it
  up), giving `|HH_Seniorenstatus_adj − HH_Groesse_adj|` up to 7936 in 2,480 dense cells and
  failing two e2e sanity checks (first full raw→final run, 2026-06-13).
- **Fixed upstream (2026-06-13):** JsLth/z22data re-published `households_0.parquet` taking
  the totals directly from the official census totals — now dense at every level (national
  40.24M / 40.22M / 39.62M, every cell populated) and matching the official Destatis
  `Insgesamt_Haushalte` exactly (e.g. cell `…N3387200E4324200` = 161). We verified all three
  levels against the maintainer's reported figures.
- `cleancensus/z22.py` `run_merge_z22`: z22 is the primary source for the HH total again
  (the interim "prefer Destatis supplement" override was removed). **Cache note:** delete
  pre-2026-06-13 cached `data/raw/z22/**/households_0.parquet` so the corrected dense files
  are re-downloaded before re-running `merge`.
- `cleancensus/topics8.py` `run_topics8`: removed the internal skip-if-exists guard that
  ignored `--force` and reused stale outputs (it masked this regression on the first run).

### z22data feature-name swap fixed upstream (building_size / dwelling_building_size)

- We [reported](https://github.com/JsLth/z22data/issues/4) that z22data's `building_size`
  and `dwelling_building_size` feature names were swapped relative to their contents; the
  upstream **"re-process 2022 data"** commit (2026-06-12) corrected it.
- `cleancensus/z22.py` `FEATURE_MAP`: `building_size` → `Geb_*` and `dwelling_building_size`
  → `Wohnung_*` (previously the reverse, which compensated for the upstream swap). Output
  column names and gated values are unchanged — only the upstream source feature is re-routed.
  Verified 2026-06-13 vs official Destatis Insgesamt totals (`building_size` grand total
  19,957,238 ≈ GEBAEUDE; `dwelling_building_size` 43,107,077 ≈ WOHNUNGEN).
- Regression test `TestGebaeudetypSemanticDirection` and `docs/Z22_GATE_REPORT.md` updated.
- **Cache note:** z22data parquets cached before 2026-06-12 hold the old swapped contents —
  delete `data/raw/z22/` so the corrected files are re-downloaded before re-running `merge`.

### Gemeinde-level control tables (T4)

- `cleancensus/gemeinde_controls.py`: `build_gemeinde_controls()` and `run_gemeinde_controls()` —
  parse Zensus Regionaltabellen P2 (Bildung+Erwerbstätigkeit) into Gemeinde-level parquets:
  `erwerbsstatus.parquet`, `schulabschluss.parquet`, `berufl_abschluss.parquet`.
- 10,786 Gemeinden per table; suppressed values ('/' marker) → NaN; ARS zero-padded to 12 digits.
- National totals (Bund): Erwerbsstatus 80,777,360 (Erwerbstätige 41,043,450);
  Schulabschluss + Berufl. Abschluss 69,439,520 each.
- Suppression share ~85–89 % of cell values; unsuppressed Gemeinden (1,578 with total data)
  cover 74 % of the national Erwerbsstatus total.
- `--gemeinde-controls` flag added to `cleancensus/cli.py`: runs `run_gemeinde_controls`
  immediately after config load and exits; skips all pipeline stages.
- `docs/GEMEINDE_CONTROLS.md`: table contents, category lists, MiD crosswalk proposals
  (Erwerbsstatus ↔ MiD `taet`, Schulabschluss ↔ `bildung1`, berufl. Abschluss ↔ `bildung2`),
  multi-geography note, overspecification warning.
- `tests/test_gemeinde_controls.py`: 26 unit tests — parser, Gemeinde-row filtering,
  suppression→NaN, multi-sheet, `run_gemeinde_controls` smoke, category-code constants.

### Destatis-CSV supplement (7 tables, T1 continuation)

- All 33 + 14 columns from the 7 Destatis ZIPs gate **EXACT** against T: artifacts at both
  10 km and 1 km (national sum diff = 0, n_diff = 0 per cell on inner join).
- 7th table (`Typ_der_Kernfamilie_nach_Kindern.zip`, 14 data columns) resolves the 14
  previously out-of-scope T: columns.
- `docs/DATA.md`: Destatis supplement column group table added.

### RegioStaR BBSR Gebietsstand 31.12.2022 (T2/T3)

- `enrich.py` (`run_regiostar`) now auto-discovers the BBSR Referenz Gemeinden
  Gebietsstand 31.12.2022 workbook in `data/raw/regiostar/`.
- Null-rim improvement: 5,188 → 633 unmatched cells (−4,555); match rate ≥ 99.97 % vs BMDV2020.
- `docs/Z22_GATE_REPORT.md`: RegioStaR gate section added with column mapping, match rates,
  and null-rim comparison.

### Vacancy derived topic (`derived_vacancy`) (T3)

- `cleancensus/vacancy.py`: `run_vacancy()` derives `BewohntWhg_Leerstand_*` and
  `LeerstehendWhg_Leerstand_*` columns at 1 km and 100 m from `Leerstandsquote`.
- Anchored to universe A (Wohnungen nach Zahl der Raeume ≈ 41.8 M).
- National signal rate 4.26 % (official Zensus 2022 ≈ 4.3 %).
- ZGB sanity: 0 failures; `occupied + vacant == DWG_adj` per cell (max |d| < 0.5).
- `[harmonize] derived_vacancy = true` wires the stage in `pipeline.py`.
- `docs/DATA.md`: vacancy column table + universe-A approximation note.

---

## [Unreleased] — full raw→final pipeline + documentation

### Full raw→final pipeline (stages 1–11)

- Implemented all 8 raw→prepared stages, completing the full pipeline from z22data
  ingest to the final harmonized cell tables:
  - **merge** (`cleancensus/z22.py`): `FEATURE_MAP` (160 entries, all 36 z22data features),
    `download_z22()`, `build_merged_table()` — ingest from Jonas Lieth's z22data GitHub mirror.
  - **totals** (`cleancensus/ingest_totals.py`): consensus collapse of population total columns
    + proportional cross-level adjustment (10 km → 1 km → 100 m).
  - **ages** (`cleancensus/ages_stage.py`): single-year age columns `AGE_0..AGE_100` via
    trust-mixed multiplicative IPF; hierarchical downscaling.
  - **gemeinde** (`cleancensus/gemeinde_stage.py`): streaming spatial join of BKG VG250
    Gemeinde polygons onto 100 m cell centroids; ARS sub-fields attached.
  - **gender** (`cleancensus/gender_stage.py`): M/F age split from GENESIS 1000A-2027
    per-Gemeinde shares + orphan backfill (36 cells).
  - **topics8** (`cleancensus/topics8.py`): trust-blended IPF downscaling of the 8 original
    categorical topics (Familienstand, Energietraeger, Heizungsart, Haushaltsgroesse,
    Lebensform, Raeume, Wohnflaeche, Geburtsland) 10 km → 1 km → 100 m.
  - **aggs** (`cleancensus/enrich.py`): decade-binned gendered age aggregates.
  - **regiostar** (`cleancensus/enrich.py`): BBSR RegioStaR 2022 join via 8-digit AGS.
- Stage orchestration: `cleancensus/pipeline.py` registers all 11 stages with full
  `plan()` / `run_pipeline()` / `--force` / `--from` support.
- `[stages]` TOML block: 9 producer switches (default: only `extend = true`).

### z22data ingest and FEATURE_MAP completion

- `FEATURE_MAP` now covers all 36 z22data feature names (160 entries, fully spot-gated).
- **Corrected z22data feature-name inversion**: `building_size` and `dwelling_building_size`
  feature names in z22data are swapped relative to their literal meaning (translation
  mix-up in the upstream z22 project). The `FEATURE_MAP` maps them semantically correctly
  (`building_size` → `Wohnung_*`, `dwelling_building_size` → `Geb_*`); verified by the
  MFH_13+ discriminator (buildings with 13+ dwellings are FEW, dwellings in such buildings
  are MANY). See `docs/Z22_GATE_REPORT.md` for the full investigation.
- Vacancy/market-vacancy/owner-occupier ratio features mapped:
  `Leerstandsquote_Leerstandsquote`, `marktaktive_Leerstandsquote_Marktaktive_Leerstandsquote`,
  `Eigentuemerquote_Eigentuemerquote`.
- `tools/download_zensus_grid.py` downloader added for the Destatis portal alternative.

### Gate reports

- `docs/Z22_GATE_REPORT.md`: 10 km gate (157/158 exact + 1 near-exact); 1 km gate
  (158/159 exact + 1 systematic disclosure suppression); Coverage completion section.
- `docs/AGES_GATE_REPORT.md`: totals 10 km exact, 1 km max|d|=3.6e-12; ages all levels
  exact (full national 10 km/1 km; 100 m subset).
- `docs/GENDER_GATE_REPORT.md`: gender backfill 36/36 exact; Bavaria column sums rel.
  diff < 2.4e-6 (float32 noise).

### Documentation

- README.md: eleven-stage flowchart, dual quickstart (prepared/full mode), stage gate
  summary table, updated repository layout and data section.
- `docs/CONFIG.md`: `[stages]` block with 9 producer switches, external file config keys
  (`gemeinde_age_csv_path`, `vg250_gpkg_path`, `regiostar_ref`), CLI flags, full-mode
  example config.
- `docs/DATA.md`: work_dir intermediates table (12 chained files); updated derivation chain.
- `notebooks_archive/ARCHIVE_README.md`: provenance table "Superseded by" column updated.

### Tests

- pytest suite expanded from 23 to 125+ tests covering all new stages.
- `test_z22.py`: `test_minimum_size` now asserts `>= 160`; new
  `test_all_36_z22data_features_present` and `test_vacancies_features_present` guards.

---

## [Unreleased] — pipeline refactor (earlier)

- Extracted the entire pipeline into the `cleancensus/` Python package
  (`config.py`, `harmonization.py`, `topics.py`, `stages.py`, `tenure.py`,
  `sanity.py`, `cli.py`).
- Single TOML config contract (`Config` dataclass, `load_config`); all paths,
  topic selection, scope, and run behaviour controlled from one file.
- CLI entry point: `uv run cleancensus --config config.toml [--dry-run]`.
- Equivalence gate (`tools/equivalence_zgb.py`): new package output == legacy
  script output; worst `max|d| = 3.05e-05` (float32 noise), raw totals bit-exact,
  over 43,660 ZGB cells.
- Comprehensive pytest suite: 23 tests covering config validation, topic catalog,
  harmonization numerics, stage orchestration, and CLI.
- Complete documentation set: `README.md`, `docs/METHOD.md`, `docs/DATA.md`,
  `docs/CONFIG.md`, `CHANGELOG.md`, `CITATION.cff`, `LICENSE` (GPL-3.0).

---

## v3 — 2026-06-10 (legacy two-step: v2 topic harmonization + tenure)

- Derived tenure topic: owner-occupier and renter household counts at 1 km and 100 m,
  derived from the published `Eigentuemerquote` ratio.
- Fill strategy: missing 1 km quotes filled from the HH-weighted 10 km group mean
  (12,086 cells) or the national mean (9 cells).
- 100 m downscaling via the same trust-blended IPF mechanism as categorical topics.
- Validated national owner share: 0.4419 (official Zensus 2022 benchmark ≈ 0.436).
- 4 orphan cells deviate by > 0.5 and at most 3 households from the tenure anchor (benign,
  reported as INFO).
- *New pipeline note:* `derived_tenure = true` in a single config run reproduces the
  combined v2+v3 result without two separate runs.

---

## v2 — 2026-06-10 (topic harmonization run; v3 adds tenure on top)

- Extended topic harmonization: `Whg_Gebaeudetyp` (10 categories, Wohnungen B universe)
  and `HH_Seniorenstatus` (3 categories, Haushalte universe) harmonized nationally at
  100 m.
- 3,148,482 cells processed; 0 sanity failures; `sum(categories) == *_adj` exact per cell.
- `Seniorenstatus_adj == HH-Groesse_adj` per cell exact.
- National mass relative deviation: 0.0001.
- Raw-to-harmonized ratio range: 1.00 – 1.07.

---

## v1 — 2026-01 (notebooks era)

Original 8-topic harmonization + ages/gender pipeline implemented in
`notebooks_archive/` by F. Petre.

- 8 categorical topics harmonized using trust-blended IPF:
  Familienstand, Energietraeger, Heizungsart, Haushaltsgroesse, Lebensform,
  Raeume, Wohnflaeche, Geburtsland.
- Single-year ages `AGE_0` – `AGE_100` per cell.
- Gender split `M_AGE_*` / `F_AGE_*` per cell.
- Orphan 100 m cells handled ("happyorphans" pass).
- Results described in: Petre, F., Bienzeisler, L., Friedrich, B. (2026).
  *Procedia Computer Science*, 280, 965-970.
  [doi:10.1016/j.procs.2026.04.122](https://doi.org/10.1016/j.procs.2026.04.122)
