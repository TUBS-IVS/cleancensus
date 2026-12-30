# Configuration

Every run is described by one TOML file, which is passed with `--config`:

```bash
uv run cleancensus --config config_v8.toml                  # once, if the retained reference is absent
uv run cleancensus --config config_v82.toml                 # AB90, if the v8.2 release is absent
uv run cleancensus --config config_denoise.toml --dry-run   # shows the plan without computing anything
uv run cleancensus --config config_denoise.toml
```

The files that are part of the repository are listed in the [README](../README.md#quick-start), and `config.example.toml` can be used
as a template. Relative paths refer to the folder of the configuration file. An unknown section or key stops the run with a list of
the valid ones, so that typing errors are noticed. Switches must be `true` or `false` without quotes.

The national build requires matching settings across the three profiles. See the [national results](RELEASES.md) for the checks and file digests. For other profiles,
the stages determine which features are available. For example, prepared input files cannot be [denoised](#denoise).

| Section | Content |
|---|---|
| [Command line](#command-line) | Options of the program, worker processes |
| [`[data]`](#data) | Folders, version tag, reference files |
| [`[harmonize]`](#harmonize) | Topics and rules of the fit |
| [`[scope]`](#scope) | Germany or selected districts |
| [`[run]`](#run) | Final check, reports, manifest |
| [`[stages]`](#stages) | Stages from the raw data to the prepared table |
| [`[denoise]`](#denoise) | Correction of the census noise |
| [Examples](#examples) | Selected districts, additional topic for an existing file |

---

## Command line

| Option | Effect |
|---|---|
| `--config <file>` | Configuration file (required) |
| `--dry-run` | Prints the plan and ends without computing or writing anything |
| `--from <stage>` | Skips the stages before the given one and treats them as finished. From there on, all stages without an output file are computed, and with `--force` the finished ones as well |
| `--force` | Computes finished stages again |
| `-v`, `--verbose` | Detailed log (DEBUG) |
| `-q`, `--quiet` | Only warnings and errors |
| `--gemeinde-controls` | Converts the regional tables of the census into [municipal tables](GEMEINDE_CONTROLS.md) and ends without computing any stage |
| `--fill {none,harmonize}` | Only with `--gemeinde-controls`: suppressed values remain empty (`none`, default) or are estimated (`harmonize`) |

`--from` accepts the names of all 16 stages, for example `ages_100m`. The short names `ages`, `topics8` and `extend` start with the
1 km part of the stage. `--from tenure --force` only computes the owners and renters, the vacant dwellings and the final check again.
The new values replace the former columns in the files of `extend`.

If a run with `--force` is interrupted, the files that it has not replaced yet are listed in `forced_run.json` in the folder of the
intermediate files. A later run that would treat one of them as finished stops and names the command that computes them again. Only
`--from sanity` starts, with a warning.

The environment variable `CLEANCENSUS_MAX_WORKERS` sets the number of worker processes per stage. By default, all available
processor cores except two are used. On Windows, the number is limited to 61. Since the stages run in processes of their own, a Python
script that calls `run_pipeline` directly has to place this call inside an `if __name__ == "__main__":` block.

---

## Sections and keys

### `[data]`

| Key | Default | Effect |
|---|---|---|
| `inputs_dir` | `"data/inputs"` | Folder of the [prepared input files](DATA.md#prepared-input-files) |
| `outputs_dir` | `"data/outputs"` | Folder of the results. It is created if it does not exist |
| `version_tag` | `"v2"` | Last part of the names of the output files, which distinguishes the runs. It should contain neither spaces nor slashes |
| `ab90_reference` | unset | Input tag of the [national AB90 adjustment](#national-household-adjustment) or [residual correction](#national-residual-correction). Each accepts only its direct predecessor |
| `destatis_raw_dir` | `data/raw/destatis/` | Folder of the [supplementary archives](DATA.md#supplementary-tables), which `tools/download_raw_data.sh` fills. If the key is set and the folder contains none of the archives, `merge` stops |
| `vg250_gpkg_path` | `data/raw/vg250/DE_VG250.gpkg` | Municipal boundaries for the stage `gemeinde` (VG250 of the BKG, 1 January 2022, EPSG:25832) |
| `gemeinde_age_csv_path` | `data/raw/genesis/1000A-2027_bevoelkerung_`<br>`alter_geschlecht_gemeinden.csv` | Age and sex per municipality for the stage `gender` ([table 1000A-2027](https://ergebnisse.zensus2022.de/datenbank/online/table/1000A-2027)) |
| `regiostar_ref` | `data/raw/regiostar/bbsr-referenz-gebietsstand-2022.xlsx` | RegioStaR classes of the municipalities for the stage `regiostar` (BBSR, 31 December 2022) |
| `regiostar_sheet` | `""` | Sheet of this file. If it is empty, the sheet is detected |
| `regionaltabellen_xlsx` | `data/raw/regionaltabellen/Regionaltabelle_`<br>`Bildung_Erwerbstaetigkeit.xlsx` | Regional tables for `--gemeinde-controls` |

If a key is set, only this path is used, and a stage stops with an error if its file is missing. The folders `work/`, `work_denoise/`
and `raw/` with the grid tables, the supplementary archives and the regional tables are located next to `inputs_dir`. In contrast,
the default files of `vg250_gpkg_path`, `gemeinde_age_csv_path` and `regiostar_ref` always belong to the folder of the repository.

### `[harmonize]`

The first four keys determine what is harmonized:

| Key | Default | Effect |
|---|---|---|
| `topics` | – | List of [topics](DATA.md#topics), or `"all"` for all 14 additional topics |
| `tiers` | – | List with the values 1, 2 or 3, which selects all topics of these tiers, for example `[1, 2]` |
| `derived_tenure` | `true` | Derives [owners and renters](DATA.md#tenure-columns-when-derived_tenure--true). No specific topic is required |
| `derived_vacancy` | `true` | Derives [occupied and vacant dwellings](DATA.md#vacancy-columns-when-derived_vacancy--true) |

The last two are off by default if the stage `extend` is switched off, since they add their columns to its files.

Either `topics` or `tiers` can be set, and an error is raised if both are given. If neither is set, `Whg_Gebaeudetyp` and
`HH_Seniorenstatus` are harmonized, since the German travel survey Mobilität in Deutschland (MiD) 2023 contains both attributes, i.e.
the building type of the household (`haustyp`) and the ages of its members. If dwellings by type (`Whg_Gebaeudetyp`) are used,
buildings by type (`Geb_Gebaeudetyp`) should be harmonized as well. Otherwise, a cell can contain apartments but no apartment
building.

The following switches select the rules of the fit. They are set to `true` by default, and `false` restores the fit of earlier
versions:

| Switch | Effect of `true` | Recomputed from |
|---|---|---|
| `two_level_topics` | Fits `Geburtsland` and `Pers_StaatsangGruppen` in two steps, first Deutschland and Ausland, then the four groups inside Ausland ([method](METHOD.md#two-level-topics)) | `topics8` |
| `full_weight_dwelling_types` | Fits dwellings by building type to the numbers of the cell itself instead of the average of its square ([method](METHOD.md#dwellings-by-building-type)) | `extend` |
| `building_types_from_dwellings` | Does the same for buildings by type and estimates hidden buildings from the dwellings of the cell ([method](METHOD.md#buildings-by-type)). Only with the topic `Geb_Gebaeudetyp` | `extend` |
| `owner_quote_dash_as_zero` | Reads a dash in the published owner rate as "no owner" ([method](METHOD.md#quote-semantics)). With `expected_owners = false`, it also gives the rate a higher weight. Only with `derived_tenure` | `tenure` |
| `vacancy_gaps_from_households` | Derives the vacant dwellings of cells without a rate from the published dwellings and households ([data](DATA.md#vacancy-columns-when-derived_vacancy--true)). Only with `derived_vacancy` | `vacancy` |
| `fine_age_groups` | Also fits the ages of the 10 km and 1 km squares to eleven fine age groups ([method](METHOD.md#single-ages-ages-stage)) | `merge` |
| `fill_hidden_cells` | Gives inhabited cells without a published household count the households, dwellings, buildings and families that are expected for their residents ([method](METHOD.md#inhabited-cells-without-published-households)) | `topics8` |
| `residents_outside_households` | Adds the column `Pers_ausserhalb_HH_100m-Gitter` with the estimated residents outside private households ([method](METHOD.md#residents-outside-private-households)) | `extend` |
| `shared_household_groups` | Fits household size, living arrangement and family type to the same one-person households, couples, single parents and other households ([method](METHOD.md#shared-household-groups)) | `topics8` |
| `expected_owners` | Gives every square and cell the owners that are expected for its kind of row ([method](METHOD.md#expected-owners)). Only with `derived_tenure` and `owner_quote_dash_as_zero` | `tenure` |

Existing files keep their values until they are computed again from the stage in the last column on, for example with
`--from topics8 --force`. A run is refused before it starts if it would build on intermediate files with other settings, or if
finished output files have other settings ([stored settings](DATA.md#settings-stored-in-the-output-files)). In addition, the following
applies to single switches:

- **`building_types_from_dwellings`:** The inputs at 1 km and 100 m must contain the ten columns `*_Wohnung_Gebaeudetyp_Groesse_*` as
  published, even if `Whg_Gebaeudetyp` is not a topic. The stage `extend` stops if they are missing or originate from an earlier run.
- **`owner_quote_dash_as_zero`:** The stage `tenure` reads `data/raw/z22/{1km,100m}/owner_occupier_0.parquet`, even in runs with
  prepared input files, and downloads the two files (10 MB) if they are missing. It stops if these files and the table of the run
  originate from different versions of the census table.
- **`expected_owners`:** The rule needs `owner_quote_dash_as_zero`, since it reads a dash as a kind of row of its own. If
  `owner_quote_dash_as_zero = false` and `expected_owners` is not set, `expected_owners` is `false` as well, so that the former fit
  results. If both are set explicitly as `expected_owners = true` and `owner_quote_dash_as_zero = false`, the configuration is
  refused. With `expected_owners = false` and `owner_quote_dash_as_zero = true`, the dash counts as 0 owners and the rate has the
  higher weight of the [100 m downscaling](METHOD.md#100-m-downscaling). The stage `tenure` reads the published households and the
  rented dwellings (`Wohngebaeude_Anzahl_Wohnungen`) at both levels. If a column is missing, it stops with a message that names
  the file, the column and the switch.
- **`fill_hidden_cells`:** The stages `topics8` and `extend` read the published residents, the published household count and the
  totals and categories of every table that they fill. If one of these columns is missing, they stop with a message that names
  the file, the column and the switch. They also refuse a table of a filled topic that is the output of an earlier run (it has the
  column `{total}_adj`): the rule needs the published numbers. A cached or prepared file that was made with the other setting is
  refused as well. A file counts as filled if more than half of its rows with up to 20 residents and without a published household
  count have adjusted households. If no row of this kind exists, or a column is missing, the file is accepted, with a warning in
  the second case.
- **`shared_household_groups`:** The stage `topics8` needs the published columns of the family type (`HH_Familientyp`) at all three
  levels, since they complete the household sizes and living arrangements. The stage `extend` needs the fitted living arrangement
  (with its `_adj` total) at 1 km and 100 m if `HH_Familientyp` is a topic. If a column is missing, they stop with a message that
  names the file, the column and the switch. A cached or prepared file counts as made with shared groups if its one-person
  households agree in the tables of the household size and the living arrangement in every row (within 0.001 households). If
  no row has a one-person household or a column is missing, the file is accepted, with a warning in the second case.
- **`residents_outside_households`:** The stage `extend` needs the published residents and the published average household size at
  100 m (`Einwohner_Bevoelkerungszahl_100m-Gitter`, `DurchschnHHGroesse_Durchschn_Haushaltsgroesse_100m-Gitter`). If one is missing,
  it stops with a message that names the file, the column and the switch.
- **`fine_age_groups`:** The stage `merge` stops if the archive of the table is missing. If the ages originate from prepared input
  files, their fit is not checked.

### `[scope]`

| Key | Default | Effect |
|---|---|---|
| `mode` | `"national"` | `"national"` computes all cells, and `"subset"` the squares of selected districts |
| `ars_prefixes` | `[]` | District keys with five digits (state, administrative district, district), for example `["03101"]` for Braunschweig. Required with `"subset"` and not permitted with `"national"` |

If the stages from the raw data are switched on, a subset run uses the 100 m tables that a national run has left in the folder of the
intermediate files, since it cannot compute them itself. If they are missing, the run is refused, and a national run with the same
configuration is required first. The run is also refused if `--force` covers these tables. In this case, it is started with
`--from aggs --force` or a later stage.

The districts are not part of the file name. If the finished subset file of a `version_tag` covers other districts than the
configuration, the run is refused. Either another `version_tag` is chosen, or the 100 m file is computed again with
`--from extend_100m --force` ([stored settings](DATA.md#settings-stored-in-the-output-files)).

### `[run]`

| Key | Default | Effect |
|---|---|---|
| `sanity` | `"fail"` | Final check of the results ([README](../README.md#checks)). With `"fail"`, a violated rule leads to exit code 1. With `"warn"`, it is only reported, and with `"skip"`, the check is left out |
| `consistency_report` | `true` | Writes the [consistency report](DATA.md#consistency-report) at the end of the check |
| `write_manifest` | `true` | Writes the [run manifest](DATA.md#run-manifest) |

### `[stages]`

The section switches the stages from the raw data to the prepared table on. Only `extend` is on by default, which then reads the
prepared input files. Owners and renters, vacant dwellings and the final check are controlled by the sections `[harmonize]` and
`[run]`.

| Stage | Default | Content | Requires |
|---|---|---|---|
| `merge` | `false` | Downloads the grid tables and merges them into one table per level | Internet access, supplementary archives |
| `totals` | `false` | Combines the population totals of the tables and adjusts them to the level above | `merge` |
| `ages` | `false` | Single ages 0 to 100 | `totals`, municipal table of the ages |
| `gemeinde` | `false` | Municipality of each 100 m cell | `ages`, municipal boundaries |
| `gender` | `false` | Men and women by age | `gemeinde`, municipal table of the ages |
| `topics8` | `false` | Fit of the eight base topics | `gender` |
| `aggs` | `false` | Ten-year age groups by sex | `topics8` |
| `regiostar` | `false` | RegioStaR classes | `aggs`, RegioStaR file |
| `extend` | `true` | Fit of the additional topics | `regiostar` or prepared input files |

`extend` reads the 10 km table of `ages`, the 1 km table of `topics8` and the 100 m table of `regiostar`. If one of these stages is
switched off, the prepared file is read instead. Since new and old tables must not be mixed, either all three stages or none of the
stages before `extend` have to be switched on. Finished stages are not computed again. Any other combination is refused before the
first stage, even with `--dry-run`. If only some of the first stages are needed, `extend = false` has to be set.

### `[denoise]`

The section controls the denoising of the 100 m cells. The fits of the ages and of all household tables use corrected values, as
described in [METHOD.md](METHOD.md#7-denoising-of-the-100-m-cells-denoise). The stage `denoise` follows after `merge`, and the stages
`ages_100m`, `topics8_100m` and `extend_100m` wait for it. With `enabled = false`, they use the published numbers instead, as in
[`config_mid_controls.toml`](../config_mid_controls.toml).

| Key | Default | Effect |
|---|---|---|
| `enabled` | `true` in runs from the raw data, otherwise `false` | Switches the denoising on. The `version_tag` must then end in `_dn`, and a tag with this ending is refused otherwise |
| `noise_sd` | `1.385` | Standard deviation of the shift of a published count. The value has to be above 0 and, with `noise_max_shift = 4`, below 2.81 (1.70 with 3, 3.86 with 5) |
| `noise_max_shift` | `4` | Largest shift in either direction, at least 3 |
| `learn_share` | `0.09` | Share of the 1 km squares whose cells are used for learning, above 0 and at most 1 |
| `seed` | `4` | Seed for the selection of these squares. The same inputs and the same seed give the same result for any number of processes |
| `model_path` | – | Model of an earlier run (`denoise_model_<version_tag>.npz`), which is then used without learning, also under the tag of the new run. Its noise variance and its `calibrated_households` have to agree with this section |
| `calibrated_households` | `true` | The number of households follows a [rule of its own](METHOD.md#household-total), which prevents the denoising from moving households into small cells. With `false`, the columns of the former denoising result bit by bit |

The limits of the noise values result from the fact that 1 and 2 are never published. Outside these limits, the shifts of small
counts could not have a mean of 0, and the configuration is refused.

**Required stages.** All stages from `merge` to `regiostar` have to be switched on, since prepared input files would mix corrected
and published values. This is what the default refers to as a run from the raw data. Finished stages are skipped and do not have to
be switched off.

**Older configurations.** A configuration from the raw data without this section used to run without denoising. It is refused now
if its `version_tag` does not end in `_dn`, so that existing files are not overwritten. Either the ending is added, or the former
result is kept with `enabled = false`.

**Folder.** The v8 reference isolates its original fit in `data/work_denoise/v8_reference/`.
Other denoised raw-data runs write into `data/work_denoise/` instead of `data/work/`, so that no file without denoising is
overwritten. The stage `denoise` only counts as finished if its report contains exactly the
values of the configuration. With other values, a run computes `denoise` and all stages behind it again, i.e. `ages_100m`, `gemeinde`,
`gender`, `topics8_100m`, `aggs`, `regiostar`, `extend_100m`, `tenure` and `vacancy`. Alternating between two tags with different
values therefore requires a new calculation each time.

**Outdated files.** With denoising, a finished stage is also computed again if an enabled stage before it is computed or has a newer
file. `tenure` and `vacancy` only add columns to the output files and do not change their time stamps.

**Subset runs.** They use the 100 m tables of a national run in `data/work_denoise/` and are refused if these are missing or outdated,
or if `--force` covers `topics8_100m`. The national run and the subset run of one version tag need the same values in `[denoise]`, since
a subset run with `derived_tenure` writes the owners and renters of their shared 1 km file again.

**Start with `--from`.** A start after `denoise` is refused if the corrected values are missing or were computed with other settings.
Otherwise, the files of the skipped stages are used as they are, even if they are older than the corrected values. The next run
without `--from` corrects this. Missing or outdated corrected values do not prevent `--from sanity`, which leaves the output files
unchanged and only writes the manifest and the two [reports](DATA.md#reports) again. It is still refused if the output files do not
fit the configuration ([stored settings](DATA.md#settings-stored-in-the-output-files)). A subset run takes the
[report on persons and household sizes](DATA.md#contradictions-between-persons-and-household-sizes) from the shared files and skips it
with a warning if they contain other values.

**Interrupted runs with `--force`.** After `merge` has finished, they can be continued without `--force`, even if the raw data have
changed, since all other stages follow after `merge` and count as outdated. If the run was interrupted earlier or started with
`--from`, the next run can stop and name the required command. A stage that is interrupted while it writes leaves the former file
unchanged.

**Memory.** A national run with denoising needs as much main memory as a run without it
([README](../README.md#run-time-and-memory)).

`uv run python -m tools.denoise_check` tests the procedure on the raw data.

---

## National household adjustment

AB90 reads the two finished v8 grids, their successful run manifest, consistency report, denoising report and model
from `outputs_dir`. Keep the original Destatis archives in `destatis_raw_dir`. If the v8 intermediate 10 km
table is missing, AB90 reads the four national controls from those archives before processing the grid.
The settings of the reference run must match the v8.2 profile. A missing reference stops the run before it
changes the output. Use `config_v8.toml` for the reference and `config_v82.toml` for `v8.2_midctrl_dn`.
The adjustment runs with national scope, `sanity = "fail"`, a consistency report and a manifest.

Within each municipality's part of a 1 km square, the six household sizes imply a minimum number of residents.
The open class counts as six. For each cell, only the positive part of this minimum minus the residents in private
households contributes to the deficit. AB90 finds the largest attainable reduction of the sum and requires 90% of it. It then keeps the total
absolute deviation from plausible published counts at or below its v8 value wherever possible. Otherwise it allows
only the extra deviation required to meet the quota. Finally it minimizes total absolute changes to the 21 entries
of the four linked household tables. A published row qualifies when positive household and population totals are
available, the reported counts sum to the household total and the minimum fits the population. Missing entries
remain unknown. Explicit zeros are observations.

Two rules protect homes and published counts. The estimated residents outside private households
(`Pers_ausserhalb_HH_100m-Gitter`) are no room for households, while the age limits still count every resident. No entry
for which the 100 m table publishes a number above zero falls below the smaller of its v8 value and one household
([method](METHOD.md#household-reconciliation)). The superseded release of 28 December 2026, which has neither rule, is
still computed with `config_v81.toml` and then `config_v9.toml`.

Cell population, household totals, links across tables and each class total in the municipal part of the square
are fixed. Cells with missing municipal keys remain unchanged. The solver limits pre-existing cell conflicts,
including the minimum under-65 and senior demand. The 1 km file is copied unchanged. A lower deficit measures
consistency under these assumptions. It does not establish household locations or correct for different
residence definitions.

The two steps are `ab90` and `sanity`. Restart with the same command to reuse completed blocks after an
interruption. The usual `CLEANCENSUS_MAX_WORKERS` limit applies. A completed v8.2 output requires `--force` to
rebuild, which skips the block cache and leaves the v8 reference in place. Both grids and the reports are
staged until the checks pass. The saved deficit must be lower than v8, with no loss of coverage or increase
in material discrepancies among the guaranteed consistency rules. For this deficit, the consistency report (rule
`minimum_persons_vs_population`) counts all residents of a cell, including those outside private households.

See the [household results](RELEASES.md#household-estimates) for the national checks and limitations, and check a new
household release with [`tools.household_release`](DATA.md#tools-that-check-the-output).

## National residual correction

The production file [config_denoise.toml](../config_denoise.toml) sets `ab90_reference = "v8.2_midctrl_dn"`
and `version_tag = "v10_midctrl_dn"`. As for v8.2, the settings in the reference manifest must match.
Keep both grids, the manifest, consistency report, denoising report and model from the same reference run
in `outputs_dir`. Keep the original Destatis archives available for the national checks.

1. `residuals` scans all comparable squares in each independent table of the profile. It corrects only
   squares outside the [report tolerance](DATA.md#consistency-report) and copies the 1 km file unchanged.
2. `sanity` checks the staged files, including all independent category sums. A lost comparison, a new material
   discrepancy in a guaranteed rule or an unresolved independent category residual blocks publication.

Use `--from residuals` to specify the first step explicitly. An existing v10 grid requires `--force` to
rebuild. The reference stays in place. The earlier experimental tag `v9_midctrl_dn` differs from the superseded
release `v9_ab90_midctrl_dn`.

The general raw-data profiles use the final adjustment during the 100 m fit. When upgrading an earlier
full-catalog run, recompute from `topics8_100m` with `--force` in a separate output directory or use a
fresh workspace. Older cached tables can predate the change. The archived v8 profile retains its original fit.

## Examples

### Selected districts

The following file computes the eight districts of the Braunschweig region on the basis of prepared input files:

```toml
[data]
version_tag = "v6_zgb"

[harmonize]
topics = ["Whg_Gebaeudetyp", "Geb_Gebaeudetyp", "HH_Seniorenstatus", "HH_Familientyp"]

[scope]
mode = "subset"
ars_prefixes = ["03101", "03102", "03103", "03151", "03153", "03154", "03157", "03158"]

[run]
sanity = "fail"
```

Two output files, for example of two versions, are compared cell by cell with

```bash
uv run python tools/equivalence_zgb.py --new data/outputs/zensus2022_grid_100m_de_v6_zgb_SUBSET.parquet --ref <file>
```

### Additional topic for an existing file

If a topic is to be added to existing results, the 10 km table and the existing files at 1 km and 100 m are placed in `inputs_dir`
under the names of the [prepared input files](DATA.md#prepared-input-files). No stage is switched on, and only the new topic is named:

```toml
[data]
version_tag = "v3_midctrl_geb"         # the existing files are not overwritten

[harmonize]
topics = ["Geb_Gebaeudetyp"]
derived_tenure = false                 # keeps the owners, renters and vacant dwellings of the existing file
derived_vacancy = false
building_types_from_dwellings = false  # the dwellings by type in the existing file are fitted, not published
fill_hidden_cells = false              # the existing files were made without these two rules
shared_household_groups = false
```

All other columns of the 100 m file are copied without changes, and the column `Pers_ausserhalb_HH_100m-Gitter` is added
(`residents_outside_households = false` leaves it out). The 1 km file is written again, and its empty values become 0. If
`building_types_from_dwellings` is `true`, this input is refused. The same holds for the last two switches if the existing files
come from a version before the rules for hidden cells and shared groups: their household tables are then of the other setting
([stored settings](DATA.md#settings-stored-in-the-output-files)). If the existing files were made with both rules, the last two
switches are not needed. To estimate hidden buildings from the dwellings, `extend` has to compute both topics from the tables on
which the existing files are based.
