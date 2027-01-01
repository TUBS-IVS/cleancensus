# Build and use the grids

Everything beyond the commands of the [README](../README.md#use-it): the two national runs, their files, the raw data, further tables
and the layout of the repository.

[Build](#build-the-grids) ·
[Run time](#run-time-and-memory) ·
[Output files](#output-files) ·
[Raw data](#data) ·
[Further tables](#further-tables-and-experiments) ·
[Repository](#repository-layout)

## Build the grids

```bash
git clone https://github.com/TUBS-IVS/cleancensus.git
cd cleancensus
uv sync                                                          # Python 3.13 and all packages
bash tools/download_raw_data.sh                                  # census archives, municipal boundaries, RegioStaR
```

Export [GENESIS table 1000A-2027 at the municipal level](#getting-the-data) and put the CSV in `data/raw/genesis/`.
Then verify the downloaded archives, municipal boundaries, RegioStaR workbook and CSV.

```bash
uv run python tools/verify_raw_data.py
```

Two runs build CleanCensus 2022. The first one makes the base grids, the second one adds the three final steps and checks both files:

```bash
uv run cleancensus --config config_base_grids.toml           # about two hours
uv run cleancensus --config config_cleancensus_2022.toml     # about 47 minutes
```

`--dry-run` shows the plan without computing anything. Keep the base grids, their reports and the original Destatis archives for the
second run ([details](CONFIG.md#national-build)).

1. **Installation:** The environment is managed with [uv](https://docs.astral.sh/uv/getting-started/installation/).
2. **Data:** All input data are openly available. One table has to be exported by hand from the census database before the first
   run (see [Getting the data](#getting-the-data), no. 5), and the 480 grid files are downloaded by the first stage.
3. **Configuration.** Each TOML file selects one profile. The two national runs need matching settings
   ([configuration guide](CONFIG.md)). The full catalog is available separately.

| File | Content |
|---|---|
| [`config_cleancensus_2022.toml`](../config_cleancensus_2022.toml) | **CleanCensus 2022**, built on the finished base grids |
| [`config_base_grids.toml`](../config_base_grids.toml) | Base grids, the first of the two national runs |
| `config_mid_controls.toml` | National fit without the [regression against census noise](HOW_IT_WORKS.md#regression-against-the-census-noise) |
| `config_full.toml` | All 22 topics with independent category balancing, without the national household adjustment |
| `config_demo.toml` | Braunschweig subset using national intermediates from e.g. `config_full.toml` |
| `config.example.toml` | Template for [prepared input files](#prepared-input-files) |

### Run time and memory

The second national run took 47 minutes with 12 processes on a 64-core Linux server that was also used by other jobs: 40 minutes for
the ages, households and residuals and 6 minutes for the checks. The first run, which builds the base grids, took about two hours
under the same conditions.

About 1.5 GB of raw data are downloaded once, and the intermediate files of a national run take up about 35 GB.

By default, the stages use all available processor cores except two. `CLEANCENSUS_MAX_WORKERS=N` sets the number of worker
processes per stage. Since several stages can run at the same time, the total number can be higher. The results do not depend on
the number of processes.

### Repeated and interrupted runs

Keep the output of each completed step. Use `--force` only to replace the selected target.
After an interruption, the second national run reuses the finished blocks of the household step.

In the raw-data pipeline, finished stages are skipped. For caches created before the final category
correction, follow the [upgrade instructions](CONFIG.md#national-build).
`--from <stage>` skips the stages
before the given one, and `--force` computes finished stages again. Before the first stage starts, the pipeline compares the
settings stored in existing files with the configuration. It refuses to build on files with other settings and names the command
that computes them again. All settings and options are described in [`docs/CONFIG.md`](CONFIG.md).

## Output files

The files are written to `data/outputs/`. The [file digests](RELEASES.md#identifying-the-release) identify the checked national
files.

| CleanCensus 2022 | Content |
|---|---|
| `cleancensus_2022_100m.parquet` | 3,148,482 cells of 100 m with 579 columns (12.8 GB) |
| `cleancensus_2022_1km.parquet` | 212,758 squares of 1 km (0.4 GB) |
| `cleancensus_2022_consistency.csv` | Accounting rules and the number of cells that violate them |
| `cleancensus_2022_conflicts.parquet` | Cells whose residents do not fit their households by size |
| `cleancensus_2022_manifest.json` | Configuration, version, run times and file sizes |
| `cleancensus_2022_denoise_model.npz`, `cleancensus_2022_denoise_report.json` | Learned regressions and their report |

Every other profile puts its `version_tag` into the names, for example `zensus2022_grid_100m_de_<tag>.parquet` and
`consistency_<tag>.csv` ([all names](DATA.md#file-names)).

A run for selected districts writes the 100 m file and the reports with the suffix `_SUBSET`. The columns are described in
[`docs/DATA.md`](DATA.md).

## Data

The pipeline is based on the [grid tables of the census 2022](https://www.zensus2022.de), which are published for the European
INSPIRE grid (EPSG:3035) with cells of 100 m, 1 km and 10 km. No restricted data are required.

### Getting the data

| No. | Data | Source | File in `data/raw/` |
|---:|---|---|---|
| 1 | Grid tables of the census, 480 files | [z22data](https://github.com/JsLth/z22data) | `z22/{10km,1km,100m}/` |
| 2 | Supplementary grid tables, 23 archives | [Destatis](https://www.destatis.de/static/DE/zensus/gitterdaten/) | `destatis/<name>.zip` |
| 3 | RegioStaR classes, 31 December 2022 | [BBSR](https://www.bbsr.bund.de/BBSR/DE/forschung/raumbeobachtung/Raumabgrenzungen/downloads/raumgliederungen-referenzen-2022.xlsx?__blob=publicationFile&v=2) | `regiostar/bbsr-referenz-gebietsstand-2022.xlsx` |
| 4 | Municipal boundaries VG250, 1 January 2022 | [BKG](https://daten.gdz.bkg.bund.de/produkte/vg/vg250_ebenen_0101/2022/vg250_01-01.utm32s.gpkg.ebenen.zip) | `vg250/DE_VG250.gpkg` |
| 5 | Age and sex per municipality, table 1000A-2027 | [Census database](https://ergebnisse.zensus2022.de/datenbank/online/table/1000A-2027), by hand | `genesis/1000A-2027_bevoelkerung_`<br>`alter_geschlecht_gemeinden.csv` |
| 6 | Residents of Germany by single age, optional | Derived from no. 5 | `national_age_vector.csv` |

The pipeline downloads the grid tables (no. 1) itself, and `tools/download_raw_data.sh` downloads no. 2 to 4 (about 620 MB). The
names of the archives must not be changed. Table no. 5 is exported by hand, since the interface of the census database requires a
login. Before the CSV file is downloaded, the regional level has to be set to *Gemeinden* under *Anpassen*, because the default
export only contains the federal states.

`tools/verify_raw_data.py` checks inputs 2 through 5 before a run. A stage stops if its file is missing. Of the archives of no. 2, only the
one with the fine age groups stops the first stage. Any other missing archive causes a warning there, and the run stops later when
a topic needs its columns. Further details are given in [`docs/RAW_DOWNLOAD.md`](RAW_DOWNLOAD.md).

<details>
<summary><b>Format of the table of single ages (no. 6)</b></summary>
<br>

If `national_age_vector.csv` exists, it is used without changes. Otherwise, the values are derived from the column "Deutschland"
of table no. 5, and a warning is logged. This requires exactly one column with this name and one valid number for each age from 0
to 100. A missing age or a cell such as `X`, `-` or an empty one stops the run, whereas a `0` is a valid number. The derived
values agree with table [1000A-1008](https://ergebnisse.zensus2022.de/datenbank/online/table/1000A-1008) for all 101 ages
(verified on 15 December 2026).

A file of one's own has to be separated by semicolons and to contain the columns `Alter` and `Zahl` with the labels `0 Jahre` to
`100 Jahre`. The labels of the census database, `Unter 1 Jahr` and `100 Jahre und älter`, are not recognized. They would set
both ages to 0, so that 760,912 persons would be missing.

</details>

<details>
<summary><b>Files of z22data from before 13 June 2026</b></summary>
<br>

Files that were downloaded before 13 June 2026 have to be deleted from `data/raw/z22/`, since two errors of z22data have been
corrected since. First, the names `building_size` and `dwelling_building_size` were
[swapped](https://github.com/JsLth/z22data/issues/4). Second, the totals of the households were missing in most of the 1 km and
100 m cells. The investigation is documented in [`docs/Z22_GATE_REPORT.md`](Z22_GATE_REPORT.md).

</details>

### Prepared input files

Alternatively, the additional topics can be harmonized without the raw data of the first stages. For this purpose, three prepared
files are placed in `data/inputs/`, and the pipeline is started with a copy of `config.example.toml`.

| File | Rows × columns | Content |
|---|---:|---|
| `zensus2022_grid_10km_de_prepared.parquet` | 3,824 × 346 | Merged tables and single ages of the 10 km squares |
| `zensus2022_grid_1km_de_prepared.parquet` | 212,758 × 256 | Base topics and age groups of the 1 km squares |
| `zensus2022_grid_100m_de_prepared.parquet` | 3,148,482 × 570 | Base topics, ages by sex, municipality and RegioStaR classes of the 100 m cells (7.7 GB) |

The files are available from the authors on request (see [`CITATION.cff`](../CITATION.cff)). They keep the values with which they were
computed. Rebuild from the raw inputs to apply all age and base topic adjustments.

### Licenses of the data

- Census: © Statistische Ämter des Bundes und der Länder, Zensus 2022, [dl-de/by-2-0](https://www.govdata.de/dl-de/by-2-0)
- Grid and municipal boundaries: © GeoBasis-DE / BKG 2023, dl-de/by-2-0
- z22data: Jonas Lieth, dl-de/by-2-0

## Further tables and experiments

### Municipal tables

`uv run cleancensus --config <file> --gemeinde-controls` converts the regional tables of the census on employment, school-leaving
certificates and vocational qualifications into one file each for the municipalities and districts. Many values of small
municipalities are suppressed. With `--fill harmonize`, only these gaps are estimated, and the estimated values are marked. The
workbooks with the regional tables are downloaded by hand. Their sources, the categories and the comparison with the travel survey
MiD are described in [`docs/GEMEINDE_CONTROLS.md`](GEMEINDE_CONTROLS.md).

### Earlier attempts

Former versions of the grids and the methods that were tried and not adopted, for example to place whole survey households in the
cells, are listed in [`docs/EARLIER_ATTEMPTS.md`](EARLIER_ATTEMPTS.md) with their results and the place of their files in the
history.

## Repository layout

<details>
<summary><b>Folders and modules</b></summary>
<br>

| Path | Content |
|---|---|
| `cleancensus/pipeline.py`, `cli.py`, `config.py`, `names.py` | Stages and their order, command line, configuration, file names |
| `cleancensus/z22.py`, `destatis_csv.py`, `ingest_totals.py` | Reading and merging of the raw tables, population totals |
| `cleancensus/denoise.py`, `denoise_stage.py`, `yardstick.py` | Regression against the census noise and its measures |
| `cleancensus/ages_stage.py`, `national_age.py`, `gemeinde_stage.py`, `gender_stage.py` | Single ages, municipalities, age by sex |
| `cleancensus/harmonization.py`, `hierarchy.py`, `building_types.py` | Fit of a table, topics with two levels, hidden buildings |
| `cleancensus/topics.py`, `topics8.py`, `stages.py` | Additional topics, base topics and their calculation at 1 km and 100 m |
| `cleancensus/fine_ages.py` | Second count of the ages |
| `cleancensus/ab90.py`, `ab90_inputs.py`, `ab90_grid.py` | Exchange of household sizes, published numbers and municipal boundaries |
| `cleancensus/ab90_release.py`, `residual_grid.py` | Validation of reference files, sparse category corrections and release checks |
| `cleancensus/enrich.py` | Age groups and RegioStaR classes |
| `cleancensus/tenure.py`, `vacancy.py` | Owners and renters, vacant dwellings |
| `cleancensus/sanity.py`, `consistency.py`, `plausibility.py` | Checks and reports |
| `cleancensus/gemeinde_controls.py` | Municipal tables |
| `cleancensus/parallel.py`, `atomic.py`, `logsetup.py`, `progress.py`, `report.py`, `theme.py` | Worker processes, writing of files, terminal output |
| `cleancensus/households.py` | Linked household tables, their shared groups and limits |
| `cleancensus/estimation/` | [Annual estimates](regional-estimates.md): totals, ages, households, residents per building and the trained networks |
| `tools/download_raw_data.sh`, `verify_raw_data.py`, `download_zensus_grid.py` | Download and check of the raw data |
| `tools/denoise_check.py` | Acceptance test of the regression |
| `tools/read_osm_buildings.py`, `train_building_model.py` | Buildings of a map extract, training and test of the networks |
| `tools/household_release.py`, `release_evidence.py` | Acceptance test of the finished grids and the [figures](results/cleancensus_2022) quoted here |
| `tools/equivalence_zgb.py`, `golden_manifest.py`, `compare_golden.py`, `verify_root.py`, `run_branch.py` | Comparison of the output files of two runs |
| `tools/make_hero_figure.py`, `make_attribute_gallery.py`, [`readme_figures/`](../tools/readme_figures/README.md) | Maps and animated figures of the README and the documentation |
| `docs/` | [How it works](HOW_IT_WORKS.md), [results](RESULTS.md), [method](METHOD.md), [data](DATA.md), [configuration](CONFIG.md), [raw data](RAW_DOWNLOAD.md), [municipal tables](GEMEINDE_CONTROLS.md), [earlier attempts](EARLIER_ATTEMPTS.md) and [design notes](superpowers/specs) |
| `tests/` | Tests with synthetic data and optional reference data |
| `data/` | Not in Git: raw data (`raw/`), intermediate files (`work/`, `work_denoise/`), prepared input files (`inputs/`) and results (`outputs/`) |

</details>

The tests are started with `uv run python -m pytest -q -rs tests`, which also lists the skipped ones and their reasons. On Windows,
the download tests need the folder `usr/bin` of Git for Windows at the beginning of the PATH, and the tests of
`tools/verify_root.py` need the permission to create symbolic links.
