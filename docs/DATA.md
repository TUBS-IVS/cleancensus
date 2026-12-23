# Data Dictionary

This document describes the input files consumed by cleancensus, the columns it produces,
and important caveats about data quality and licensing.

---

## Raw source data — the original Zensus 2022 grid

Everything in this pipeline starts from the **publicly available original Zensus 2022
grid data** ("Gitterdaten"). The pipeline does not invent data — it takes these official
released grids and progressively makes them internally consistent.

### What are the grid cells?

Germany's 2022 census publishes its results not only per municipality but also on a
regular **geographic grid** based on the Europe-wide INSPIRE grid (ETRS89-LAEA,
EPSG:3035). Each cell is a square; the census is released at three nested resolutions:

- **100 m** cells — the finest level (~3.15 million inhabited cells nationwide)
- **1 km** cells — each contains up to 100 of the 100 m cells
- **10 km** cells — each contains up to 100 of the 1 km cells

Every cell carries a stable INSPIRE id (e.g. `CRS3035RES100mN2691900E4341100`), exposed in
the data as `GITTER_ID_100m` / `GITTER_ID_1km` / `GITTER_ID_10km`. For each cell the census
reports counts and ratios for many topics: population by age/sex/marital status/country of
birth/citizenship/religion, households by size/type/senior status, buildings by type/size/
construction year/heating, dwellings by floor area/rooms/tenure, etc. To protect privacy,
small counts are perturbed and suppressed — which is exactly why category counts do not add
up to the published totals and the three levels disagree (the problem this pipeline solves).

### Where to download it

- **Portal:** Zensus 2022 — *Gitterdaten zum Download für geografische Informationssysteme
  (GIS)*, reachable from [www.zensus2022.de](https://www.zensus2022.de) →
  *Ergebnisse → Gitterzellenbasierte Ergebnisse*
  (currently hosted under Destatis:
  `https://www.destatis.de/DE/Themen/Gesellschaft-Umwelt/Bevoelkerung/Zensus2022/Publikationen/`).
- **Format:** ZIP archives of CSV tables (one set per topic) plus Excel dataset descriptions,
  for the 100 m / 1 km / 10 km grids, covering population, households, buildings and dwellings.
- **Licence:** Open Data License Germany – Attribution 2.0 (**dl-de/by-2-0**).
- **Attribution:** census content — *© Statistische Ämter des Bundes und der Länder, Zensus
  2022*; grid geometry — *© GeoBasis-DE / BKG 2023* (https://www.bkg.bund.de).
- **Automated download:** see [docs/RAW_DOWNLOAD.md](RAW_DOWNLOAD.md) for the manifest-driven
  downloader (`tools/download_zensus_grid.py`) that fetches and unzips the ZIPs into
  `data/raw/csv/`. The merge stage does not read this folder.

## Pipeline input files and work_dir intermediates

The three files in `data/inputs/` are the **prepared inputs** for the extend/tenure/sanity
stages (prepared mode). They are produced by running stages 1–8 of the full pipeline, which
is now fully implemented in `cleancensus/`. The archived notebooks that originally produced
them are superseded by these pipeline stages — see `notebooks_archive/ARCHIVE_README.md`.

**To reproduce from scratch:** enable all stages in the config and run `uv run cleancensus`;
the pipeline downloads z22data automatically and runs the complete chain (multi-hour for the
national dataset). To obtain the prepared files directly, contact the authors (`CITATION.cff`);
publication on a data archive (e.g. Zenodo) is planned.

Place the three files in `data/inputs/` (or the directory configured as `inputs_dir`) for
prepared-mode operation.

| File | Shape | Produced by | Content |
|---|---|---|---|
| `df10_with_single_years.pickle` | 3,824 × 346 | stages `merge` + `totals` + `ages` | 10 km grid cells; merged Zensus 2022 topic tables per cell, plus single-year age columns `AGE_0`–`AGE_100`; index is `GITTER_ID_10km` |
| `cells_1km_with_binneds.parquet` | 212,758 × 256 | stages `totals` + `topics8` | 1 km cells; includes the original 8 harmonized topics (Familienstand, Energietraeger, Heizungsart, Haushaltsgroesse, Lebensform, Raeume, Wohnflaeche, Geburtsland) plus binned age/gender columns; key columns: `GITTER_ID_1km`, `GITTER_ID_10km` |
| `cells_100m_with_gender_backf_binneds_happyorphans_with_aggs_regiostar.parquet` | 3,148,482 × 570 | stages `gemeinde` + `gender` + `topics8` + `aggs` + `regiostar` | Full national 100 m cell table (~7.7 GB); includes age/gender columns, aggregated categorical topic columns for the 8 original topics, RegioStaR 2022 classification, `is_orphan` flag, and `Eigentuemerquote` ratio; key columns: `GITTER_ID_100m`, `GITTER_ID_1km` |

### work_dir intermediates (full mode only)

When running with one or more raw→prepared stages enabled, the pipeline writes intermediate
files to `data/work/` (the `work_dir` sibling of `inputs_dir`, gitignored).  Each stage reads
the previous stage's file and appends its output. File names follow a stage-numbered scheme
`NN_<stage>_<level>.parquet` (managed centrally in `cleancensus/names.py`). Pre-existing files
under the old notebook-era names are still read as legacy aliases, so older work_dir artifacts
continue to resolve.

| work_dir file | Written by | Content |
|---|---|---|
| `01_merge_10km.parquet` | `merge` | Wide table at 10 km; one column per FEATURE_MAP entry (160 columns + 3 coordinate cols) |
| `01_merge_1km.parquet` | `merge` | Same at 1 km |
| `01_merge_100m.parquet` | `merge` | Same at 100 m |
| `02_totals_10km.parquet` | `totals` | 10 km cells + `POP_TOTAL_10km` consensus column |
| `02_totals_1km.parquet` | `totals` | 1 km cells + `POP_TOTAL_1km` + `scale` (adjustment factor) |
| `02_totals_100m.parquet` | `totals` | 100 m cells + `POP_TOTAL_100m` + `scale` |
| `03_ages_10km.parquet` | `ages` | 10 km cells + `AGE_0`..`AGE_100` |
| `03_ages_1km.parquet` | `ages` | 1 km cells + `AGE_0`..`AGE_100` |
| `03_ages_100m.parquet` | `ages` | 100 m cells + `AGE_0`..`AGE_100` + `is_orphan` flag |
| `04_gemeinde_100m.parquet` | `gemeinde` | 100 m cells + ARS sub-fields (Land, Kreis, Gemeinde, …) |
| `05_gender_100m.parquet` | `gender` | + `M_AGE_0`..`M_AGE_100`, `F_AGE_0`..`F_AGE_100`, `M_TOTAL`, `F_TOTAL` |
| `06_topics8_100m.parquet` | `topics8` | + 8 harmonized categorical topics (`*_adj` totals + category columns); 1 km counterpart `06_topics8_1km.parquet` |
| `07_aggs_100m.parquet` | `aggs` | + decade-binned age aggregates (`M_AGE_0_9_agg`…`F_AGE_80_plus_agg`, `AGE_*_agg`) |
| `08_regiostar_100m.parquet` | `regiostar` | + RegioStaR columns (`RegioStaR2`, `RegioStaR4`, `RegioStaR17`, `RegioStaR7`, `RegioStaR5`, `RegioStaRGem7`, `RegioStaRGem5`) — this file is the final prepared input |

With `[denoise] enabled` the pipeline works in `data/work_denoise/` (same file names as above) and
the stage `denoise` writes three more files there. Keys: [CONFIG.md](CONFIG.md#denoise).

| work_denoise file | Written by | Content |
|---|---|---|
| `09_denoise_100m.parquet` | `denoise` | `GITTER_ID_100m` and the 21 denoised target fields under their raw column names: ten-year and five-class age tables, household sizes, household total. Fractions, not counts. Later stages read it. Which columns of the other files change: [METHOD.md](METHOD.md#7-denoising-of-the-100-m-cells-optional-denoise), step 7. |
| `09_denoise_model.npz` | `denoise` | The learned linear models (coefficients, error ratios, fields left out), reusable through `model_path` |
| `09_denoise_report.json` | `denoise` | Aggregates only: the parameters used (`parameters`), numbers of cells, error and remaining variances of the hidden values, fields left out, small cells that keep half of the published ages |

When `extend_100m` has written the 100 m output, the model and the report are copied to `outputs_dir`,
as `denoise_model_<version_tag>.npz` and `denoise_report_<version_tag>.json` (subset runs:
`..._SUBSET.npz` and `..._SUBSET.json`), also if `denoise` itself was
skipped. They describe the 100 m output of the same name, while `work_denoise` is shared by all tags;
without them `extend_100m` does not count as finished. With the
model as `model_path` a run gives the same values without learning. With a loaded model
`parameters.model_path` names its file, and `learn_share` and `seed` only choose the cells of the
hidden values.

### Column naming convention

Zensus grid columns carry the resolution suffix: `_10km-Gitter`, `_1km-Gitter`, or `_100m-Gitter`.
The total column for a topic is prefixed `Insgesamt_`; category columns are named for
their value (e.g. `Gas_Energietraeger_10km-Gitter`).
Adjusted totals produced by cleancensus carry an additional `_adj` suffix:
`Insgesamt_Haushalte_Groesse_des_privaten_Haushalts_100m-Gitter_adj`.

---

## Produced columns

### Per-topic harmonized output

The pipeline produces two new column sets per harmonized topic:

1. `Insgesamt_*_adj` — the adjusted total; equals the parent-level adjusted total distributed
   proportionally to each child's raw total. This is the row margin that the category columns sum to.
2. Category columns (same names as inputs, same suffix) — trust-blended downscaled values
   whose sum equals the adjusted total for that cell.

The table below lists all 14 topics in the catalog.
The "Default" column marks topics included when neither `topics` nor `tiers` is set in the config.

| Name | Tier | Categories | Universe | Default |
|---|---|---|---|---|
| `Geb_Gebaeudetyp` | 1 | 10 | Gebaeude | |
| `Geb_AnzahlWohnungen` | 1 | 5 | Gebaeude | |
| `Geb_Baujahr` | 1 | 8 | Gebaeude | |
| `Geb_Energietraeger` | 1 | 9 | Gebaeude | |
| `Whg_Gebaeudetyp` | 1 | 10 | Wohnungen B | yes |
| `Whg_Heizungsart` | 1 | 6 | Wohnungen B | |
| `HH_Seniorenstatus` | 2 | 3 | Haushalte | yes |
| `HH_Familientyp` | 2 | 5 | Haushalte | |
| `Pers_Staatsangehoerigkeit` | 2 | 2 | Personen | |
| `Pers_StaatsangGruppen` | 3 | 6 | Personen | |
| `Pers_ZahlStaatsang` | 3 | 4 | Personen | |
| `Pers_Religion` | 3 | 3 | Personen | |
| `Fam_Groesse` | 3 | 5 | Familien | |
| `Fam_TypNachKindern` | 3 | 13 | Familien | |

In addition, `cleancensus/harmonization.py` contains the original 8 topics
(Familienstand, Energietraeger, Heizungsart, Haushaltsgroesse, Lebensform, Raeume,
Wohnflaeche, Geburtsland) that were harmonized in the notebook era;
their adjusted columns are present in `cells_1km_with_binneds.parquet` as inputs.
In `Geb_Gebaeudetyp`, a type or a total that the census hides is estimated from the dwellings by type of the same cell (`building_types_from_dwellings = true`; [METHOD.md](METHOD.md), section 3). Only the `_adj` total and the ten type columns hold estimates; `Insgesamt_Gebaeude_Geb_Gebaeudetyp_Groesse_*` stays as published. The other building tables have no estimated totals, so their `_adj` totals differ, and the consistency report lists that under the rule `buildings`.
In `Geburtsland` and `Pers_StaatsangGruppen`, `Ausland_Sonstige_*` is the sum of the four group columns (`EU27_Land_*`, `Sonstiges_Europa_*`, `Sonstige_Welt_*`, `Sonstige_*`), and `Deutschland_*` plus `Ausland_Sonstige_*` give the adjusted total (`two_level_topics = true`).

### Destatis-CSV supplement columns (7 tables, all gated EXACT)

The `merge` stage optionally ingests 7 Destatis CSV ZIPs from `data/raw/destatis/` (or `destatis_raw_dir`)
with tables of the 2022 census that z22data does not have in full (`cleancensus/destatis_csv.py`).
All 33 + 14 produced columns gate EXACT against the notebook-era T: artifacts
(see `docs/Z22_GATE_REPORT.md`).

| ZIP name | Column group | Categories |
|---|---|---|
| `Seniorenstatus_eines_privaten_Haushalts.zip` | `*_Seniorenstatus_eines_privaten_Haushalts_*` | 4 (Insgesamt + 3 senior-status types) |
| `Typ_des_privaren_Haushalts_Lebensform.zip` | `*_Typ_priv_HH_Lebensform_*` | 8 (Insgesamt + 7 lifestyle types) |
| `Typ_des_privaten_Haushalts_Familien.zip` | `*_Typ_priv_HH_Familie_*` | 6 (Insgesamt + 5 family types) |
| `Religion.zip` | `*_Religion_*` | 4 (Insgesamt + kath. + evang. + Sonstiges/ohne) |
| `Zahl_der_Staatsangehoerigkeiten.zip` | `*_Zahl_der_Staatsangehoerigkeiten_*` | 5 (Insgesamt + 4 citizenship-count cats) |
| `Groesse_der_Kernfamilie.zip` | `*_Grosse_Kernfamilie_bis6undmehrPers_*` | 6 (Insgesamt + 5 family-size cats) |
| `Typ_der_Kernfamilie_nach_Kindern.zip` | `*_Typ_der_Kernfamilie_nach_Kindern_*` | 14 (Insgesamt + 13 family-type-by-children cats) |

### Fine age groups (when `fine_age_groups = true`)

`merge` also reads `Alter_in_infrastrukturellen_Altersgruppen.zip` for 10 km and 1 km. Its eleven groups are published
for the 2022 census, but z22data lacks them. The 10 km and 1 km work files and the 1 km output carry them as published
(`Unter3_Alter_INFR_1km-Gitter` to `a75undaelter_Alter_INFR_1km-Gitter`), the 100 m files do not. The total of the
table (`Insgesamt_Bevoelkerung`) is not taken over. Use in the age fit: [METHOD.md](METHOD.md#single-ages-ages-stage).

### Tenure columns (when `derived_tenure = true`)

Two columns are added to both the 1 km and 100 m output files:

| Column | Level | Description |
|---|---|---|
| `EigentuemerHH_Tenure_1km-Gitter` | 1 km | Estimated number of owner-occupier households |
| `MieterHH_Tenure_1km-Gitter` | 1 km | Estimated number of renter households |
| `EigentuemerHH_Tenure_100m-Gitter` | 100 m | Estimated number of owner-occupier households |
| `MieterHH_Tenure_100m-Gitter` | 100 m | Estimated number of renter households |

Values are stored as `float32`. Households beyond the dwellings of the rooms table count as renters,
see [METHOD.md](METHOD.md#households-beyond-the-rooms-table).

### Unpublished household counts

| Column | Level | Description |
|---|---|---|
| `hh_count_unpublished_100m-Gitter` | 100 m | bool; the cell has residents (`POP_TOTAL_100m_adj` > 0), but the census publishes no household count for it |

The `extend` stage writes it. See the caveat [below](#fillna0-and-disclosure-suppression).

### Contradictions between persons and household sizes

The `sanity` stage writes `person_household_conflicts_<version_tag>.parquet` (subset runs:
`..._SUBSET.parquet`) next to the outputs: the 100 m cells whose persons do not fit their households by
size, by more than 0.5 persons. It is a report and never fails a run, because the published counts are
perturbed and many small contradictions are expected.

| Column | Description |
|---|---|
| `persons`, `households` | harmonized totals of the cell |
| `households_published` | household count as published |
| `persons_needed` | persons that the household sizes need; 6 for a household of 6 and more |
| `missing_persons` | `persons_needed` above `persons` |
| `surplus_persons` | `persons` above `persons_needed`, only in cells with less than half a household of 6 and more; residents outside private households count here too |

### Consistency report

The `sanity` stage ends by writing `consistency_<version_tag>.csv` (subset runs: `..._SUBSET.csv`) next
to the outputs: one row per accounting rule of the finished files, 100 m cells against their
1 km square and 1 km against itself, without cell ids. It is a report and never fails a run
(`[run] consistency_report = false` switches it off). Rules without data or of topics the file does
not hold are left out and counted in the log. A subset run checks the topics its file holds.

| Column | Description |
|---|---|
| `level`, `topic`, `rule` | where the rule applies: `100m` or `1km`; for example `row_total` (categories add up to the adjusted total), `foreign_subgroups` (the four groups add up to `Ausland`), `child_total` and `child_category/...` (100 m cells add up to their square) |
| `guaranteed` | `true` if the rule must hold after the fitting; `false` for contradictions between separately published tables |
| `status` | `pass`, `fail`, or `error` (a column the rule needs is missing or invalid) |
| `checked`, `violations` | cells (or squares) compared, and those beyond a tolerance of 1e-5 plus 1e-6 relative |
| `at_least_one`, `absolute_sum`, `maximum` | cells with a deviation of at least 1, and the sum and maximum of the deviations |

Read it by `guaranteed` first. A guaranteed rule with `at_least_one` above 0 or status `error` is a defect and
is logged as a warning, one per topic and level. A `fail` with smaller deviations only is not: they
come from 32-bit numbers and from the fit, which meets column sums only approximately. A `fail` with
`guaranteed = false` is expected: the published tables disagree with each other (for example
dwellings in cells without buildings), and the fitting does not resolve that. With `two_level_topics = false`, `foreign_subgroups` and `row_total` of `Geburtsland`
fail by design.

### Settings stored in the output files

The 1 km and 100 m output files (also `_SUBSET`) carry the parquet metadata key `cleancensus_fit`: a JSON object
with the settings that change their values: `two_level_topics`, `full_weight_dwelling_types` and
`building_types_from_dwellings` from the extend stages, `owner_quote_dash_as_zero` from `tenure`,
`vacancy_gaps_from_households` from `vacancy`. The extend
stages also store `fine_age_groups`. It is `null` if the ages come from a prepared input, because nobody knows how
those were fitted; a run that takes the ages from its work files does not accept such an output file. A file without
the key or without one of the settings holds the former fit (`false`). Before a run starts, the
settings of every output file it does not write again are compared with the config; if they differ, the run is
refused, also when only `sanity` would run. Read them with `cleancensus.stages.read_fit(path)`.

A national and a subset run of one `version_tag` share the 1 km file, and every run of `extend`, `tenure` or
`vacancy` writes it again. If the 100 m file of the other mode already holds values of that stage from other
settings, the run is refused. With `--force` it starts, and the other mode has to run again afterwards.

### Vacancy columns (when `derived_vacancy = true`)

Two columns are added to both the 1 km and 100 m output files:

| Column | Level | Description |
|---|---|---|
| `BewohntWhg_Leerstand_1km-Gitter` | 1 km | Estimated number of occupied (inhabited) dwellings |
| `LeerstehendWhg_Leerstand_1km-Gitter` | 1 km | Estimated number of vacant dwellings |
| `BewohntWhg_Leerstand_100m-Gitter` | 100 m | Estimated number of occupied dwellings |
| `LeerstehendWhg_Leerstand_100m-Gitter` | 100 m | Estimated number of vacant dwellings |

Values are stored as `float32`. Derived from the `Leerstandsquote` ratio column and anchored
to the universe-A dwelling total (`Insgesamt_Wohnungen_Wohnungen_nach_Zahl_der_Raeume_*_adj`
≈ 41.8 M dwellings). **Universe-A approximation note:** The official Zensus 2022 vacancy rate
(4.3 %) is defined on universe B (≈ 42.5 M dwellings in residential buildings); anchoring to
universe A introduces a ~1.7 % universe difference, so `occupied + vacant` will sum to universe A
(not B). National vacancy signal rate: 4.26 % (consistent with official ≈ 4.3 %).

**Squares and cells without a published rate** are not gaps. The table lists nearly all of them with a dash,
"exactly zero or changed to zero" (Destatis, data set description). They hold few vacant dwellings, and the
published counts show where (`[harmonize] vacancy_gaps_from_households`, default `true`):

| Published counts of the square or cell | Vacant dwellings before the fit to the square |
|---|---|
| as many households as dwellings | 0 |
| more dwellings than households | 0.9 in a 100 m cell, 0.6 in a 1 km square |
| fewer dwellings than households | 0.4 in a 100 m cell, 0.35 in a 1 km square |

A square holds at least the vacant dwellings that its own cells publish.

The census counts one household per occupied dwelling, and its noise apparently shifts equal counts alike. The
values are estimates from the published rates one level up. Dwellings without a household need not be
vacant (second and holiday homes), so the difference itself is not used. `false` gives these cells the rate of
their square, as earlier versions did: cells with a rate then keep only 81 % of their published vacant
dwellings instead of 94 %. Evidence, test and limits:
[design](superpowers/specs/2026-12-23-vacancy-gaps-design.md).

### Gemeinde-level control outputs (`--gemeinde-controls`)

Running `uv run cleancensus --config config.toml --gemeinde-controls` writes three Parquet
files to `<outputs_dir>/gemeinde_controls/`:

| File | Universe | National total (Bund) | Gemeinde rows | Description |
|---|---|---|---|---|
| `erwerbsstatus.parquet` | Persons of all ages | 80,777,360 | 10,786 | Labour-force participation (Erwerbstätige, Erwerbslose, Nichterwerbspersonen) by sex |
| `schulabschluss.parquet` | Persons 15+ | 69,439,520 | 10,786 | Highest school qualification (Hauptschule, POS, Realschule, Abitur, ohne) by sex |
| `berufl_abschluss.parquet` | Persons 15+ | 69,439,520 | 10,786 | Highest vocational qualification (Lehre, Fachschule, Bachelor, Master, Diplom, Promotion, ohne) by sex |

All three tables carry 12-digit ARS keys; suppressed values are NaN. See
[`docs/GEMEINDE_CONTROLS.md`](GEMEINDE_CONTROLS.md) for the full column dictionary, MiD
crosswalks, and the geography/overspecification notes.

---

## Caveats

### `fillna(0)` and disclosure suppression

`fillna(0)` is applied to all input frames before processing.
A zero value in any harmonized category column is therefore **indistinguishable** from a
disclosure-suppressed value that was rounded to zero by the Zensus release.
Downstream models must treat zero as "missing or true zero" rather than "definitively zero".

The official table writes "–" for "exactly zero or changed to zero", so a true zero and a value
changed by the release are not distinguishable in the source. Topics that are not harmonized keep
these zeros: a cell can report buildings and no building type. Only a harmonized topic closes the gap.

For the household total the two can be told apart as far as the census allows. It publishes no
household count below 3 and leaves such cells out of the household tables (554,938 cells with
3.0 M residents in the 100 m tables). `hh_count_unpublished_100m-Gitter` marks these cells; a household
count of 0 without the mark is a cell without residents, with one exception: if a cell has a published
count but its 1 km square has none, the scaling sets the cell to 0 (734 cells with 2,236 households in
the published tables). Those with residents are in the conflict report, with `households_published`
above 0 and `households` 0. The mark is about the published count: the harmonized `_adj` count of a marked cell is
mostly 0, but above 0 where no cell of the 1 km square has a published count, because the total of
the square is then split equally over its cells. In a marked cell with many residents it is
more likely that nobody lives in a private household (institutions); the census does not tell.

A zero in the `Eigentuemerquote` column has two meanings: the published table lists the cell with a
dash (no owner), or it does not list the cell (no value). The tenure columns treat them differently,
see [METHOD.md](METHOD.md#quote-semantics).

### Orphan cell tenure deviation

In the validated national run (legacy v2+v3 artifacts), 4 orphan cells deviate by more than
0.5 households from their tenure anchor (maximum deviation: 3 households).
This is a known benign artifact of the orphan imputation order and is reported as INFO,
not as a sanity failure.

### Float32 precision

All produced category columns are cast to `float32` (~7 significant decimal digits).
The adjusted total columns are also `float32`.
The `sum(categories) == *_adj` invariant is checked with a tolerance of 0.5 (not 0),
because the round-trip through `float32` arithmetic can produce sub-integer rounding errors.

### Wohnungen A vs Wohnungen B universes

Two sets of dwelling topics exist in the Zensus 2022 release with different universes:

- **Wohnungen A** (Raeume, Wohnflaeche): 41.2 M dwellings — counted for dwellings with
  reported room count and floor area.
- **Wohnungen B** (Whg_Gebaeudetyp, Whg_Heizungsart, Geb_*): 42.5 M dwellings — counted
  for dwellings in residential buildings by building characteristics.

These two universes must never be used as anchors for each other.
The sanity check only pairs topics within the same universe.

---

## Output naming scheme

Output files follow the pattern:

```
zensus2022_grid_1km_de_<version_tag>.parquet
zensus2022_grid_100m_de_<version_tag>.parquet
```

For subset runs, the 100 m file is named:

```
zensus2022_grid_100m_de_<version_tag>_SUBSET.parquet
```

### Legacy artifact names

Earlier pipeline runs (v2/v3 era, before the canonical rename) produced files named:

| Old name (v2/v3 era) | New canonical name |
|---|---|
| `cells_1km_with_binneds_<tag>.parquet` | `zensus2022_grid_1km_de_<tag>.parquet` |
| `cells_100m_with_gender_backf_binneds_happyorphans_with_aggs_regiostar_<tag>.parquet` | `zensus2022_grid_100m_de_<tag>.parquet` |
| `cells_100m_with_gender_backf_binneds_happyorphans_with_aggs_regiostar_<tag>_SUBSET.parquet` | `zensus2022_grid_100m_de_<tag>_SUBSET.parquet` |

Note: `zensus2022_grid_100m_de_prepared.parquet` (as found in the eqasim-data repository) is the
**prepared INPUT** file — a byte-identical rename of the legacy
`cells_100m_with_gender_backf_binneds_happyorphans_with_aggs_regiostar.parquet` (3,148,482 rows × 570 cols).
It is **not** a pipeline output; it lives in `data/inputs/` as the starting point for the extend stage.

### Run manifest fields

`run_manifest_<version_tag>.json` is written on completion (when `write_manifest = true`).

| Field | Type | Content |
|---|---|---|
| `cleancensus_version` | string | Package version from `cleancensus.__version__` |
| `git_sha` | string | Commit of the checkout cleancensus runs from, or `"unknown"` (for example for an installed package) |
| `config_file` | string | Absolute path to the config TOML |
| `config_resolved` | object | Resolved config values: `version_tag`, `topics`, `derived_tenure`, `derived_vacancy`, `two_level_topics`, `full_weight_dwelling_types`, `building_types_from_dwellings`, `owner_quote_dash_as_zero`, `vacancy_gaps_from_households`, `fine_age_groups`, `consistency_report`, `mode`, `ars_prefixes`, `sanity`, `stages`. Only with `[denoise] enabled` also `denoise`: `noise_sd`, `noise_max_shift`, `learn_share`, `seed`, `model_path` (string or `null`) the output was made with, from `denoise_report_<version_tag>.json` (without that file from `09_denoise_report.json`). If the config has other values, which is possible with `--from sanity`, they follow under `config_values_not_used`. If the report is missing or names no parameters (older run), the block holds `parameters_unknown` (the reason) and `config_values` instead |
| `started_utc` | ISO-8601 string | UTC timestamp when the CLI started |
| `finished_utc` | ISO-8601 string | UTC timestamp when the CLI finished |
| `timings_seconds` | object | Per-stage wall time: `stage_a`, `stage_b`, optionally `tenure` and `sanity` |
| `sanity_failures` | integer | Count of invariant check failures (0 = pass) |
| `outputs` | object | Map from output file name to file size in bytes; the consistency report only if this run wrote it |
