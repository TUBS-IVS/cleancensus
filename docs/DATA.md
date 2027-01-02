# Data

This page describes the files that cleancensus reads and writes, the columns it adds and the limits of the data. The sources of the
raw data are listed in [Build and use the grids](USAGE.md#getting-the-data).

| Section | Content |
|---|---|
| [Grid tables of the census](#grid-tables-of-the-census) | Grid, source, license, supplementary tables |
| [Input and intermediate files](#input-and-intermediate-files) | Prepared input files, files of the stages |
| [Produced columns](#produced-columns) | Topics, owners and renters, residents outside private households, vacant dwellings, municipal tables |
| [Reports](#reports) | Contradictions, accounting rules, run manifest, stored settings, tools |
| [Limits](#limits) | Zeros, cells without a square, rounding, groups of dwellings |
| [File names](#file-names) | Names of the output files and former names |

---

## Grid tables of the census

### Grid

The census 2022 publishes its results not only for municipalities but also for the cells of the European INSPIRE grid (ETRS89-LAEA,
EPSG:3035). The tables are available at three nested levels:

| Level | Cells in at least one table | Cells with residents | Contains |
|---|---:|---:|---|
| 100 m | 3,148,482 | 3,088,037 | – |
| 1 km | 212,758 | 210,556 | up to 100 cells of 100 m |
| 10 km | 3,824 | 3,822 | up to 100 squares of 1 km |

The cells with residents are those of the population table. The remaining cells are only listed in other tables, mostly in those on
dwellings, buildings and households. Every cell has a fixed identifier (e.g. `CRS3035RES100mN2691900E4341100`), which is stored as
`GITTER_ID_100m`, `GITTER_ID_1km` and `GITTER_ID_10km`.

The tables contain counts and ratios, namely persons by age, sex, marital status, country of birth, citizenship and religion,
households by size, type and senior status, buildings by type, size, year of construction and heating, and dwellings by floor area,
rooms and vacancy. To protect single persons, the census alters small counts and leaves out others. As a result, the categories do
not add up to their totals, and the three levels contradict each other.

### Source and license

- **Portal:** *Gitterdaten zum Download für geografische Informationssysteme (GIS)*, reachable from
  [www.zensus2022.de](https://www.zensus2022.de) under *Ergebnisse → Gitterzellenbasierte Ergebnisse*
- **Format:** ZIP archives with one CSV table per topic and level, and Excel files that describe the tables
- **License:** Data licence Germany – attribution – version 2.0 ([dl-de/by-2-0](https://www.govdata.de/dl-de/by-2-0))
- **Attribution:** © Statistische Ämter des Bundes und der Länder, Zensus 2022; grid: © GeoBasis-DE / BKG 2023

The pipeline reads most tables from the mirror [z22data](https://github.com/JsLth/z22data), which it downloads itself. The original
archives and their automated download are described in [RAW_DOWNLOAD.md](RAW_DOWNLOAD.md). The folder `data/raw/csv/`, which the
tool `tools/download_zensus_grid.py` fills, is not read by the pipeline.

### Supplementary tables

z22data lacks several tables or parts of them. The stage `merge` therefore reads 23 archives of the Federal
Statistical Office (Destatis) from `data/raw/destatis/` (or `destatis_raw_dir`):

| Archives | Columns taken over | If an archive is missing |
|---:|---|---|
| 7 | All columns of the table (see below) | Warning in `merge`; the run stops later, in the stage whose topic needs the columns (`topics8` or `extend`) |
| 15 | Total of the table, for topics whose categories are part of z22data | As above |
| 1 | [Fine age groups](#fine-age-groups-when-fine_age_groups--true) | `merge` stops |

If `destatis_raw_dir` is set and its folder contains none of the archives, `merge` stops as well. The seven tables that are taken
over completely are:

| Archive | Columns | Number, including the total |
|---|---|---:|
| `Seniorenstatus_eines_privaten_Haushalts.zip` | `*_Seniorenstatus_eines_privaten_Haushalts_*` | 4 |
| `Typ_des_privaren_Haushalts_Lebensform.zip` | `*_Typ_priv_HH_Lebensform_*` | 8 |
| `Typ_des_privaten_Haushalts_Familien.zip` | `*_Typ_priv_HH_Familie_*` | 6 |
| `Religion.zip` | `*_Religion_*` | 4 |
| `Zahl_der_Staatsangehoerigkeiten.zip` | `*_Zahl_der_Staatsangehoerigkeiten_*` | 5 |
| `Groesse_der_Kernfamilie.zip` | `*_Grosse_Kernfamilie_bis6undmehrPers_*` | 6 |
| `Typ_der_Kernfamilie_nach_Kindern.zip` | `*_Typ_der_Kernfamilie_nach_Kindern_*` | 14 |

Columns that z22data contains as well are read from z22data.

---

## Input and intermediate files

### Prepared input files

If the stages from the raw data to the prepared table are switched off, the pipeline reads three prepared files from `data/inputs/`
(or `inputs_dir`). They can be computed with these stages or obtained from the authors
([details](USAGE.md#prepared-input-files)).

| File | Computed by |
|---|---|
| `zensus2022_grid_10km_de_prepared.parquet` | `merge`, `totals`, `ages` |
| `zensus2022_grid_1km_de_prepared.parquet` | The above and `topics8` |
| `zensus2022_grid_100m_de_prepared.parquet` | All stages up to `regiostar` |

The names with `_prepared` denote inputs and must not be confused with the [output files](#file-names) of the pipeline.

### Files of the stages

Every stage reads the file of the previous stage and writes its own one into `data/work/`, which is not part of the repository.
Files with the names of the former notebooks are still found (`cleancensus/names.py`).

| File in `data/work/` | Content in addition to the previous file |
|---|---|
| `01_merge_{10km,1km,100m}.parquet` | The 160 columns of z22data, the supplementary columns, identifier and midpoint of the cell |
| `02_totals_{10km,1km,100m}.parquet` | Residents `POP_TOTAL_<level>`; at 1 km and 100 m also the factor `scale` of the adjustment |
| `03_ages_{10km,1km,100m}.parquet` | Single ages `AGE_0` to `AGE_100`; at 100 m also `is_orphan` for cells without a square |
| `04_gemeinde_100m.parquet` | Municipal key ARS and its parts (state, district, municipality) |
| `05_gender_100m.parquet` | Men and women by age `M_AGE_0` to `M_AGE_100` and `F_AGE_0` to `F_AGE_100`, `M_TOTAL`, `F_TOTAL` |
| `06_topics8_{1km,100m}.parquet` | The eight base topics with their adjusted totals |
| `07_aggs_100m.parquet` | Ten-year groups `AGE_0_9_agg` to `AGE_80_plus_agg`, also for men (`M_…`) and women (`F_…`) |
| `08_regiostar_100m.parquet` | `RegioStaR2`, `RegioStaR4`, `RegioStaR7`, `RegioStaR17` and `RegioStaRGem5`. The columns `RegioStaR5` and `RegioStaRGem7` are empty, since the reference file of 2022 does not contain these classes. 258 cells have no class, since they cannot be assigned to a municipality of this file |

With `[denoise] enabled`, intermediate files go into `data/work_denoise/` (the initial national fit uses
`data/work_denoise/v8_reference/`). The stage `denoise` adds three files
([CONFIG.md](CONFIG.md#denoise)):

| File in `data/work_denoise/` | Content |
|---|---|
| `09_denoise_100m.parquet` | `GITTER_ID_100m` and the 21 corrected fields under their original names, i.e. both age tables, the household sizes and the number of households. The values are fractions and are read by later stages. The columns that change as a result are listed in [METHOD.md](METHOD.md#use-in-the-fits) |
| `09_denoise_model.npz` | The learned regressions (coefficients, error ratios, excluded fields), which can be used again through `model_path` |
| `09_denoise_report.json` | Parameters of the run, numbers of cells, error variance of the prediction (`error_variance`) and of the estimate (`remaining_variance`) from the [hidden values](METHOD.md#measurement-and-acceptance), excluded fields, small cells that keep half of the published ages; no values of single cells |

After `extend_100m` has written the 100 m file, the model and the report are copied to `outputs_dir` as
`denoise_model_<version_tag>.npz` and `denoise_report_<version_tag>.json` (with `_SUBSET` for a subset), even if the stage `denoise`
itself was skipped. They belong to the 100 m file of the same name. Several profiles share `work_denoise`. Without them,
`extend_100m` does not count as finished. If the model is passed as `model_path`, a run computes the same values without learning. In
this case, `parameters.model_path` names the file, and `learn_share` and `seed` only select the cells of the hidden values.

### Names of the columns

The columns of the census end with their level, i.e. `_10km-Gitter`, `_1km-Gitter` or `_100m-Gitter`. The total of a table begins
with `Insgesamt_`, and the categories are named after their value, e.g. `Gas_Energietraeger_10km-Gitter`. The suffix `_adj` marks a
total that was adjusted by cleancensus, e.g. `Insgesamt_Haushalte_Groesse_des_privaten_Haushalts_100m-Gitter_adj`.

---

## Produced columns

### Topics

For every harmonized topic, the output files contain two sets of columns:

1. The adjusted total `Insgesamt_*_adj`, i.e. the published total of the cell scaled to the total of the area above.
2. The categories under their original names. Their harmonized values add up to the adjusted total of the cell.

The eight base topics are harmonized in every run that starts from the raw data. The additional topics are selected with `topics` or
`tiers` ([CONFIG.md](CONFIG.md#harmonize)). The units and their totals for Germany are listed in
[METHOD.md](METHOD.md#6-universe-table).

| Topic | Group | Categories | Unit |
|---|---|---:|---|
| `Familienstand` | Base | 8 | Persons |
| `Geburtsland` | Base | 6 | Persons |
| `Haushaltsgroesse` | Base | 6 | Households |
| `Lebensform` | Base | 7 | Households |
| `Heizungsart` | Base | 6 | Buildings |
| `Energietraeger` | Base | 9 | Dwellings B |
| `Raeume` | Base | 7 | Dwellings A |
| `Wohnflaeche` | Base | 17 | Dwellings A |
| `Geb_Gebaeudetyp` | Tier 1 | 10 | Buildings |
| `Geb_AnzahlWohnungen` | Tier 1 | 5 | Buildings |
| `Geb_Baujahr` | Tier 1 | 8 | Buildings |
| `Geb_Energietraeger` | Tier 1 | 9 | Buildings |
| `Whg_Gebaeudetyp` | Tier 1, default | 10 | Dwellings B |
| `Whg_Heizungsart` | Tier 1 | 6 | Dwellings B |
| `HH_Seniorenstatus` | Tier 2, default | 3 | Households |
| `HH_Familientyp` | Tier 2 | 5 | Households |
| `Pers_Staatsangehoerigkeit` | Tier 2 | 2 | Persons |
| `Pers_StaatsangGruppen` | Tier 3 | 6 | Persons |
| `Pers_ZahlStaatsang` | Tier 3 | 4 | Persons |
| `Pers_Religion` | Tier 3 | 3 | Persons |
| `Fam_Groesse` | Tier 3 | 5 | Families |
| `Fam_TypNachKindern` | Tier 3 | 13 | Families |

The topics marked as default are harmonized if the configuration contains neither `topics` nor `tiers`.

The following topics differ from the published tables:

- **Buildings by type:** Types and totals that the census hides are estimated from the dwellings of the same cell
  (`building_types_from_dwellings`, [METHOD.md](METHOD.md#buildings-by-type)). Only the `_adj` total and the ten types contain
  estimates, whereas `Insgesamt_Gebaeude_Geb_Gebaeudetyp_Groesse_*` keeps the published number. Where this estimate applies, the
  other building tables keep their own `_adj` total, so that their totals differ. The [consistency report](#consistency-report)
  lists this under the rule `buildings`.
- **Cells without published households:** In inhabited cells with up to 20 residents and without a published household count, the
  `_adj` totals and the categories of the household, family, dwelling and building tables hold the numbers that are expected for
  the residents (`fill_hidden_cells`, [METHOD.md](METHOD.md#inhabited-cells-without-published-households)). The published totals
  (`Insgesamt_*` without `_adj`) stay as published.
- **Household groups:** The tables of household size, living arrangement and family type show the same one-person households,
  couples, single parents and other households in every row (`shared_household_groups`,
  [METHOD.md](METHOD.md#shared-household-groups)).
- **Country of birth and groups of citizenship:** In `Geburtsland` and `Pers_StaatsangGruppen`, `Ausland_Sonstige_*` is the sum of
  the four groups (`EU27_Land_*`, `Sonstiges_Europa_*`, `Sonstige_Welt_*`, `Sonstige_*`). Together with `Deutschland_*`, it adds up to
  the adjusted total (`two_level_topics`, [METHOD.md](METHOD.md#two-level-topics)).

### Fine age groups (when `fine_age_groups = true`)

The stage `merge` also reads the archive `Alter_in_infrastrukturellen_Altersgruppen.zip` for 10 km and 1 km. Its eleven groups are
used for the [single ages](METHOD.md#single-ages-ages-stage). The intermediate files at 10 km and 1 km and the output file at 1 km
contain them as published (`Unter3_Alter_INFR_1km-Gitter` to `a75undaelter_Alter_INFR_1km-Gitter`), whereas the 100 m files do not.
The total of the table (`Insgesamt_Bevoelkerung`) is not taken over.

The [national build](CONFIG.md#national-build) reads the 100 m table of the same archive as a
[second measurement of the ages](METHOD.md#second-measurement-of-the-cell-ages). It stops if the table names other residents than the
population table.

### Tenure columns (when `derived_tenure = true`)

| Column at 1 km and 100 m | Content |
|---|---|
| `EigentuemerHH_Tenure_*` | Estimated number of owner households |
| `MieterHH_Tenure_*` | Estimated number of renter households |

Both columns add up to the harmonized households of the cell. Every cell and square holds the owners that are expected for its
kind of row (`expected_owners`, [METHOD.md](METHOD.md#expected-owners)). Households beyond the dwellings of the rooms table count as
renters ([METHOD.md](METHOD.md#households-beyond-the-rooms-table)).

### Residents outside private households (when `residents_outside_households = true`)

| Column at 100 m | Content |
|---|---|
| `Pers_ausserhalb_HH_100m-Gitter` | Estimated number of residents who live outside private households, for example in homes and dormitories |

The column exists at 100 m only. For a 1 km square, the number is the sum of its cells. It is an estimate from published numbers of
the same cell and never exceeds the adjusted residents of the cell. A 0 means that no such residents were detected, and not that
there are none: homes with fewer than 6 persons beyond the households of their cell stay invisible
([METHOD.md](METHOD.md#residents-outside-private-households)). The harmonized residents (`POP_TOTAL_100m_adj`) include these persons.

### Vacancy columns (when `derived_vacancy = true`)

| Column at 1 km and 100 m | Content |
|---|---|
| `BewohntWhg_Leerstand_*` | Estimated number of occupied dwellings |
| `LeerstehendWhg_Leerstand_*` | Estimated number of vacant dwellings |

The values are derived from the published vacancy rate (`Leerstandsquote`) and add up to the harmonized dwellings of the rooms table
(`Insgesamt_Wohnungen_Wohnungen_nach_Zahl_der_Raeume_*_adj`), i.e. to 41.8 million dwellings in Germany. The census itself reports a
rate of 4.3 % and about 1.9 million vacant dwellings
([Destatis 2024](https://www.destatis.de/DE/Presse/Pressemitteilungen/Zensus2022-Pressemitteilungen/PM_zenus2022_46.html)). This
matches the larger group of 43.1 million dwellings ([METHOD.md](METHOD.md#6-universe-table)). For this reason, the columns reproduce
the rate, but contain somewhat fewer vacant dwellings (1.81 million).

Squares and cells without a published rate are not gaps. The table lists nearly all of them with a dash, "exactly zero or changed to
zero" (Destatis, data set description). They contain few vacant dwellings, and the published numbers of dwellings and households
indicate where (`[harmonize] vacancy_gaps_from_households`):

| Published numbers of the square or cell | Vacant dwellings before the fit, 100 m | 1 km |
|---|---:|---:|
| As many households as dwellings | 0 | 0 |
| More dwellings than households | 0.9 | 0.6 |
| Fewer dwellings than households | 0.4 | 0.35 |

In addition, a square contains at least the vacant dwellings that its own cells publish.

The rule rests on the observation that the census counts one household per occupied dwelling and apparently shifts equal counts by the
same amount. The values were estimated from the published rates of the level above. The difference between dwellings and households
is not used directly, since a dwelling without a household does not have to be vacant, for example if it is a second or a holiday
home. With `false`, these cells receive the rate of their square, as in earlier versions. In this case, the cells with a rate keep only
81 % of their published vacant dwellings instead of 94 %. The evidence, the test and its limits are documented in the
[design note](superpowers/specs/2026-12-23-vacancy-gaps-design.md).

### Unpublished household counts

The stage `extend` adds the column `hh_count_unpublished_100m-Gitter` to the 100 m file. It is `true` if the cell has residents
(`POP_TOTAL_100m_adj` above 0), but no published number of households. The mark always refers to the published number. The
meaning of the mark and the harmonized values of these cells are explained [below](#fillna0-and-disclosure-suppression).

### Municipal tables (`--gemeinde-controls`)

`uv run cleancensus --config config.toml --gemeinde-controls` writes six files into `<outputs_dir>/gemeinde_controls/`, i.e. the
following three for the municipalities and the same three for the districts with the prefix `kreis_`:

| File | Unit | Germany | Municipalities | Content |
|---|---|---:|---:|---|
| `erwerbsstatus.parquet` | Persons of all ages | 80,777,360 | 10,786 | Employed, unemployed and other persons by sex |
| `schulabschluss.parquet` | Persons from 15 years | 69,439,520 | 10,786 | Highest school-leaving certificate by sex |
| `berufl_abschluss.parquet` | Persons from 15 years | 69,439,520 | 10,786 | Highest vocational qualification by sex |

The municipalities have the key `ARS` with 12 digits, and the districts have the key `ARS_kreis` with five digits. Suppressed values
are empty. The source of the workbooks, all columns and the assignment to the travel survey MiD are described in
[GEMEINDE_CONTROLS.md](GEMEINDE_CONTROLS.md).

---

## Reports

### Contradictions between persons and household sizes

The stage `sanity` writes the file `person_household_conflicts_<version_tag>.parquet` (with `_SUBSET` for a subset) next to the output
files. It contains the 100 m cells whose persons and households by size differ by more than 0.5 persons. The report never stops a
run, since the published counts are altered and many small contradictions are expected.

| Column | Content |
|---|---|
| `persons`, `households` | Harmonized totals of the cell |
| `households_published` | Published number of households |
| `persons_needed` | Persons that the household sizes require, with 6 for a household of six or more |
| `missing_persons` | Persons by which `persons_needed` exceeds `persons` |
| `surplus_persons` | Persons by which `persons` exceeds `persons_needed`, only in cells with less than half a household of six or more. Residents outside private households are included (their [estimate](#residents-outside-private-households-when-residents_outside_households--true) is a column of its own) |

### Consistency report

At its end, the stage `sanity` writes `consistency_<version_tag>.csv` (with `_SUBSET` for a subset) next to the output files. The file
contains one row per accounting rule, compares the 100 m cells with their square and the 1 km squares with themselves, and names no
single cells. It never stops a run and can be switched off with `[run] consistency_report = false`. Rules without data and rules of
topics that the file does not contain are left out and counted in the log. For a subset, the topics of its file are checked.

| Column | Content |
|---|---|
| `level`, `topic`, `rule` | Level (`100m` or `1km`), topic and rule, for example `row_total` (the categories add up to the adjusted total), `foreign_subgroups` (the four groups add up to `Ausland`), `child_total` and `child_category/...` (the 100 m cells add up to their square) |
| `guaranteed` | `true` if the rule has to hold after the fit; `false` for contradictions between tables that are published separately |
| `status` | `pass`, `fail`, or `error` if a required column is missing or invalid |
| `checked`, `violations` | Number of cells or squares compared, and of those that exceed a tolerance of 1e-5 plus 1e-6 of the value |
| `at_least_one`, `absolute_sum`, `maximum` | Number of deviations of at least 1, and sum and maximum of all deviations |

For the [national grids](RELEASES.md), compare rows by `level`, `topic` and `rule`.
A single square can exceed the tolerance in several categories. The number of violations therefore
differs from both the number of squares and the number of rules affected. A deviation of one or more
is a separate reporting threshold. The national check requires **zero violations** in the independent
1 km category rules, including differences below one.

Use the column `guaranteed` to interpret a rule.

- **`true`:** A value of `at_least_one` above 0 or the status `error` causes a warning in the log, one per topic and level. It
  indicates a defect, unless the log also reports that the [raking](METHOD.md#raking-rake_to_margins) of this topic stopped at its
  limit with a deviation of the same size. After the [final adjustment](METHOD.md#raking-rake_to_margins), investigate any remaining
  warning about category sums for the 16 independent topics, including the optional topics.
  Smaller discrepancies can arise from storage precision, the iteration limit or constraints shared
  between tables. Check the magnitude and the relevant fit before attributing a discrepancy to rounding.
  The rules `singles`, `couples`, `single_parents` and `multi_person_without_nuclear_family` are
  guaranteed with `shared_household_groups`: the household tables of the run then agree in these groups
  ([METHOD.md](METHOD.md#shared-household-groups)). They only exist if the tables concerned are part of the run.
- **`false`:** A `fail` is expected, since the published tables contradict each other, for example with dwellings in cells without
  buildings. The fit does not resolve such contradictions. With `shared_household_groups = false`, the four rules above belong
  here as well, since every household table is fitted on its own.

With `two_level_topics = false`, the rules `foreign_subgroups` and `row_total` of `Geburtsland` fail by design.

### Run manifest

At the end of a run, `run_manifest_<version_tag>.json` is written if `write_manifest = true`:

| Field | Content |
|---|---|
| `cleancensus_version` | Version of the package |
| `git_sha` | Commit of the code, or `"unknown"`, for example for an installed package |
| `config_file` | Absolute path of the configuration file |
| `config_resolved` | Values of the configuration that were used, see below |
| `started_utc`, `finished_utc` | Start and end of the run in UTC (ISO 8601) |
| `timings_seconds` | Seconds of each stage that was computed, for example `merge`, `ages_100m` or `tenure`. Stages whose files already existed are missing |
| `sanity_failures` | Number of violated rules of the final check |
| `outputs` | Name and size in bytes of each output file. The consistency report is only listed if this run wrote it |

`config_resolved` contains `version_tag`, `topics`, `derived_tenure`, `derived_vacancy`, the ten switches of
[`[harmonize]`](CONFIG.md#harmonize), `consistency_report`, `mode`, `ars_prefixes`, `sanity` and `stages`. The second run of the
[national build](CONFIG.md#national-build) adds `ab90_reference`. With `[denoise] enabled`,
the block `denoise` is added. It contains the values with which the output was computed (`noise_sd`, `noise_max_shift`, `learn_share`,
`seed`, `model_path`, `calibrated_households`) and is read from `denoise_report_<version_tag>.json`, or from `09_denoise_report.json`
if this file is missing.
If the configuration contains other values, which is possible with `--from sanity`, they are added as `config_values_not_used`. If the
report is missing or contains no parameters, the block consists of `parameters_unknown` with the reason and of `config_values`.

### Settings stored in the output files

The output files at 1 km and 100 m, including those of a subset, store the settings that change their values. They are kept as a JSON
object under the key `cleancensus_fit` in the metadata of the Parquet file and are read with `cleancensus.stages.read_fit(path)`:

| Written by | Settings |
|---|---|
| `extend` | `two_level_topics`, `full_weight_dwelling_types`, `building_types_from_dwellings`, `fill_hidden_cells`, `shared_household_groups`, `fine_age_groups`, `topics`, and at 100 m `ars_prefixes` and `residents_outside_households` |
| `tenure` | `owner_quote_dash_as_zero`, `expected_owners` |
| `vacancy` | `vacancy_gaps_from_households` |
| Second run of the [national build](CONFIG.md#national-build), 100 m only | `ab90_reference`, `household_rule`, `household_strength`, `household_gap_tolerance`, `cell_ages`, `residual_reference` |

The settings describe the topics that were fitted in this run. Columns that a run copies from a prepared input file keep the fit of
that file. A file without this key or without one of the settings was computed with the former fit (`false`). `fine_age_groups` is
`null` if the ages originate from a prepared input file, since the settings of such a file are unknown. A run that uses the ages of
its own intermediate files does not accept such an output file.

The second run copies the 1 km file of the base grids, so that this file keeps their settings. In the 100 m file, `ab90_reference` and
`residual_reference` name the version whose households and whose other tables were corrected (`v8_midctrl_dn`). `household_rule` is
`noise_anchors` if the published numbers hold the estimates. `household_strength` is the length of the household step (0.75) and
`household_gap_tolerance` the number of missing residents per cell that it accepts (1.41). `cell_ages` is `fine_age_groups` if the ages
were corrected with the second census table. [METHOD.md](METHOD.md#household-reconciliation) describes the rules.

`topics` lists the harmonized topics and `ars_prefixes` the districts of a subset. The list of districts is empty if the file covers
Germany. The 1 km file always covers Germany and therefore stores no districts. In files that were written before these two entries
existed, they are missing. Such files are still accepted, with a warning in the log that topics and districts were not compared.

Before a run starts, the settings of all output files that it does not write again are compared with the configuration. If they
differ, the run is refused, even if only `sanity` would be computed. The message names the stage to start from. This is `tenure`
or `vacancy` if only the setting of this stage differs, and `topics8` for `fill_hidden_cells` and `shared_household_groups` in a
national run in which `topics8`, `aggs` or `regiostar` is switched on, since these stages hold the values of both rules as well.
Otherwise, the message names `extend`. A national run and a subset run with the same `version_tag` share the 1 km file, and every
run of `extend`, `tenure` or `vacancy` writes it again. If the 100 m file of the other mode contains values of this stage with
other settings, the run is refused as well. With `--force`, it starts, and the other mode has to be computed again afterwards.

The same two rules are checked in the intermediate files and in the prepared input files of `extend`, which store no settings. A
file is recognized by its content ([CONFIG.md](CONFIG.md#harmonize)).

### Tools that check the output

Four tools in `tools/` work on finished files. They change nothing in the output files. The first two are described in
[METHOD.md](METHOD.md#9-checks-from-outside-and-constants):

| Tool | Command | Result |
|---|---|---|
| Comparison of a 100 m file with the municipal tables of the census | `uv run python -m tools.check_municipalities <100 m file> --tables <folder> --out check.csv` | Log and CSV with one row per file and table: the share in the wrong class for all municipalities and for four size classes. With `--persons`, also the persons outside private households |
| Measurement of the constants of the small-cell rules | `uv run python -m tools.small_cell_constants --merged <folder> --quotes <folder> --out constants.json` | Log and JSON with the totals, sizes, profiles and owner supplements, measured again on the merged tables |
| Check of a new household release against its reference | `uv run python -m tools.household_release --reference <100 m file> --candidate <100 m file> --raw <folder> --out summary.json` | JSON with the measures of the reference and the candidate. The exit code is 1 if one of the eight conditions below fails |
| Evidence for a household release | `uv run python -m tools.release_evidence --base <100 m file> --release <100 m file> --raw <folder> --out <folder>` | `evidence.json`, the same figures as text in `evidence.txt`, and `contradictions.csv` with sums per square of 10 km: contradictions by threshold, fit to the published mean age by state and by length of the household step, distances to the published sizes. `--other <name>=<100 m file>` adds another version. The length of the step in the release is read from its [stored settings](#settings-stored-in-the-output-files) (`household_strength`). The definitions are in [the script](../tools/release_evidence.py), the results for CleanCensus 2022 in [this folder](results/cleancensus_2022) |

The check of a household release has eight conditions. In conditions 1 to 5 and 8, the candidate must not exceed the reference.

1. Published size classes below 0.5 households
2. Published values of the three other household tables below 0.5
3. Households of six or more persons in cells with homes
4. Error of the mean household size in cells with homes
5. Error of the mean household size in all other cells
6. Persons missing against the residents in private households, as far as they exceed 1.41 per cell, at most 45 % of those of the
   reference. A smaller gap can come from the census noise alone
7. Distance to the published rows of household sizes, with 0 for a dash, at most 3.5 % above the reference. This is half of the
   increase that the superseded version v10 had over the base grids
8. Error of the mean age against the published one, in cells with published households and without residents outside private
   households. The common shift of all cells is removed first, separately for each file

Conditions 1 and 2 hold by construction for a candidate that applies the
[lower bounds](METHOD.md#household-reconciliation) to this reference. The limits of 45 % and 3.5 % are chosen values.

---

## Limits

### `fillna(0)` and disclosure suppression

All input tables are read with 0 for missing values. A 0 in a category can therefore mean that nobody belongs to this category, or
that the census changed or withheld the number. The official tables do not distinguish the two cases either, since they mark both
with a dash, "exactly zero or changed to zero". In topics that are not harmonized, these zeros remain, so that a cell can have
buildings but no building type. The gap is only closed in harmonized topics.

For the number of households, the cases can be distinguished as far as the census permits. The census publishes no number of households
below 3 and leaves out the cells concerned, i.e. 554,938 cells with 3.0 million residents at 100 m. The column
`hh_count_unpublished_100m-Gitter` marks these cells:

- **Marked cell:** The mark refers to the published number. With `fill_hidden_cells`, the harmonized number (`_adj`) up to 20
  residents is the number of households that is expected for the residents of the cell, scaled to the square like every other number
  ([METHOD.md](METHOD.md#inhabited-cells-without-published-households)). Above 20 residents, the cell is probably a home, and the
  number is 0, or an equal share of the square if no cell of the square has a published or an expected number. With
  `fill_hidden_cells = false`, the number is mostly 0 and above 0 only in the second case. If a marked cell has many residents, it
  is more likely that nobody lives in a private household, for example in institutions. The census does not state this. The column
  [`Pers_ausserhalb_HH_100m-Gitter`](#residents-outside-private-households-when-residents_outside_households--true) estimates these
  persons.
- **Unmarked cell with 0 households:** The cell has no residents. The only exception are cells whose square has no published number,
  so that the scaling sets them to 0: 10 cells with 31 households. If they have residents, they are part of
  the [report on contradictions](#contradictions-between-persons-and-household-sizes), with `households_published` above 0 and
  `households` equal to 0.

A 0 in the column `Eigentuemerquote` has two meanings as well. Either the published table lists the cell with a dash, i.e. without an
owner, or it does not list the cell at all. The two cases are treated differently ([METHOD.md](METHOD.md#quote-semantics)).

### Cells without a square

The 100 m file contains a few cells whose square is missing in the 1 km file. They are marked in the column `is_orphan` and keep their
published totals ([METHOD.md](METHOD.md#4-orphan-imputation-impute_orphan_rows_100m)). Since they do not belong to any square, sums over
the 100 m file and the 1 km file differ slightly.

### Rounding

The harmonized categories and totals are stored as 32-bit numbers with about seven significant digits. The sums of the categories are
therefore compared with their totals with a tolerance of 0.5.

### Two groups of dwellings

The tables on dwellings cover two groups of different size, which are listed as *Dwellings A* and *Dwellings B* in
[METHOD.md](METHOD.md#6-universe-table). Rooms and floor area refer to 41.8 million dwellings, whereas building type, heating and energy
source refer to 43.1 million dwellings. Neither group must be used as the total of the other one, and the final check only compares
topics of the same unit.

---

## File names

A finished release names its files after itself. Every other run puts its `version_tag` into the names:

| Content | CleanCensus 2022 | Other runs |
|---|---|---|
| All 100 m cells | `cleancensus_2022_100m.parquet` | `zensus2022_grid_100m_de_<version_tag>.parquet` |
| All 1 km squares | `cleancensus_2022_1km.parquet` | `zensus2022_grid_1km_de_<version_tag>.parquet` |
| [Consistency report](#consistency-report) | `cleancensus_2022_consistency.csv` | `consistency_<version_tag>.csv` |
| [Persons against household sizes](#contradictions-between-persons-and-household-sizes) | `cleancensus_2022_conflicts.parquet` | `person_household_conflicts_<version_tag>.parquet` |
| [Run manifest](#run-manifest) | `cleancensus_2022_manifest.json` | `run_manifest_<version_tag>.json` |
| [Denoising](CONFIG.md#denoise) | `cleancensus_2022_denoise_model.npz`, `cleancensus_2022_denoise_report.json` | `denoise_model_<version_tag>.npz`, `denoise_report_<version_tag>.json` |

A subset run writes the 100 m file and the reports with the ending `_SUBSET`. The files that were built on 31 December 2026 carried the
working name `v12_midctrl_dn`. Their content is the one of the release.

Files of the versions v2 and v3 can still have their former names, which the pipeline accepts for the
[prepared input files](#prepared-input-files):

| File | Former name |
|---|---|
| Input, 10 km | `df10_with_single_years.pickle` |
| Input, 1 km | `cells_1km_with_binneds.parquet` |
| Input, 100 m | `cells_100m_with_gender_backf_binneds_happyorphans_with_aggs_regiostar.parquet` |
| Output, 1 km | `cells_1km_with_binneds_<version_tag>.parquet` |
| Output, 100 m | `cells_100m_with_gender_backf_binneds_happyorphans_with_aggs_regiostar_<version_tag>.parquet` |

The former name of a subset file also ends in `_SUBSET`.
