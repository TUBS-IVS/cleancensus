# Configuration Reference

cleancensus uses a single TOML config file.
Pass it with `--config <path>` on every invocation.

```
uv run cleancensus --config config.toml
uv run cleancensus --config config.toml --dry-run   # prints the plan, no I/O
```

The config file is loaded by `cleancensus/config.py:load_config()`.
All paths in the config are resolved relative to the directory that contains the config file.

An unknown section or key is an error that names the valid ones, so a typo cannot be ignored. On/off
keys must be `true` or `false` without quotes.

---

## Sections and keys

### `[data]`

| Key | Type | Default | Validation | Effect |
|---|---|---|---|---|
| `inputs_dir` | string (path) | `"data/inputs"` | Must exist at run time | Directory containing the three canonical input files |
| `outputs_dir` | string (path) | `"data/outputs"` | Created if absent | Destination for versioned output parquet files and the run manifest |
| `version_tag` | string | `"v2"` | Any string; avoid spaces and slashes | Appended to output file names to distinguish pipeline runs |
| `destatis_raw_dir` | string (path) | *(derived)* | Optional | Override for the directory with the Destatis ZIPs that `merge` reads, including the archive of the fine age groups (default: `data/raw/destatis/`, next to `inputs_dir`). `tools/download_raw_data.sh` fills the default folder. If the key is set and the folder holds none of the topic ZIPs, `merge` stops. |
| `regiostar_ref` | string (path) | *(auto-discovered)* | Optional | Override the BBSR RegioStaR reference workbook. Default: auto-discovers the BBSR Referenz Gemeinden Gebietsstand 31.12.2022 xlsx in `data/raw/regiostar/`. Without either, the stage stops with an error. |
| `regiostar_sheet` | string | `""` | Optional | Sheet name within the `regiostar_ref` workbook. Leave empty for auto-detection. |
| `regionaltabellen_xlsx` | string (path) | *(derived)* | Optional | Path to `Regionaltabelle_Bildung_Erwerbstaetigkeit.xlsx` for `--gemeinde-controls`. Default: `data/raw/regionaltabellen/Regionaltabelle_Bildung_Erwerbstaetigkeit.xlsx`. |
| `vg250_gpkg_path` | string (path) | *(auto-discovered)* | Optional | Override for the BKG VG250 GeoPackage used by the `gemeinde` stage. Default resolution: (1) this key, (2) `data/raw/vg250/DE_VG250.gpkg`. Without either, the stage stops with an error. |
| `gemeinde_age_csv_path` | string (path) | *(auto-discovered)* | Optional | Override for the GENESIS 1000A-2027 CSV used by the `gender` stage. Default resolution: (1) this key, (2) `data/raw/genesis/1000A-2027_bevoelkerung_alter_geschlecht_gemeinden.csv`. Without either, the stage stops with an error. |

### `[harmonize]`

Exactly one of `topics` or `tiers` may be specified; specifying both raises an error.
If neither is specified, the pipeline uses the MiD-controllable default:
`["Whg_Gebaeudetyp", "HH_Seniorenstatus"]`.
MiD = Mobilität in Deutschland, the German national household travel survey (2023 edition).
The default topics are exactly those census attributes that the MiD household data can serve
as PopulationSim controls for: building type via the geocoded `haustyp` variable
(`Whg_Gebaeudetyp`) and senior status via household member ages (`HH_Seniorenstatus`).

| Key | Type | Default | Validation | Effect |
|---|---|---|---|---|
| `topics` | list of strings, or the literal string `"all"` | *(omit for default)* | Each name must be in `RAW_TOPICS`; `"all"` selects all 14 catalog topics; mutually exclusive with `tiers` | Explicit list of topic names to harmonize |
| `tiers` | list of integers | *(omit for default)* | Values must be from `{1, 2, 3}`; mutually exclusive with `topics` | Selects all topics belonging to the given tiers |
| `derived_tenure` | bool | `false` | — | When `true`, runs `run_tenure` after the harmonization stages and appends tenure checks to `run_sanity`. Tenure anchors to the harmonized household total and reads the harmonized dwelling total of the rooms table; both are already present in the 100 m INPUT file. It does **not** require any specific topic in `[harmonize].topics`. |
| `derived_vacancy` | bool | `false` | — | When `true`, runs `run_vacancy` after the harmonization stages and adds `BewohntWhg_Leerstand_*` (occupied) and `LeerstehendWhg_Leerstand_*` (vacant) dwelling columns to both the 1 km and 100 m outputs. Anchored to the universe-A dwelling total (Wohnungen nach Zahl der Raeume ≈ 41.8 M). Signal: `Leerstandsquote > 0`; for the other cells see `vacancy_gaps_from_households`. National vacancy rate ≈ 4.26 % (official Zensus 2022 ≈ 4.3 %). |
| `two_level_topics` | bool | `true` | — | Fits `Geburtsland` and `Pers_StaatsangGruppen` in two steps: Deutschland/Ausland first, then the four groups inside Ausland (see `docs/METHOD.md`, "Two-level topics"). `false` restores the former single six-column fit. Existing files keep the old values until `topics8` runs again (`--from topics8 --force`). A run that would build on `topics8`, `aggs` or `regiostar` files of the other fit, or whose finished output files were fitted with the other value, is refused before it starts (see `docs/DATA.md`, "Settings stored in the output files"). |
| `full_weight_dwelling_types` | bool | `true` | — | Fits `Whg_Gebaeudetyp` to the published values of the cell itself instead of pulling cells below 50 dwellings to the mix of their square (see `docs/METHOD.md`, section 3). `false` restores the former fit. Existing files keep the old values until `extend` runs again (`--from extend --force`); until then a run with the other value is refused, as for `two_level_topics`. |
| `building_types_from_dwellings` | bool | `true` | — | Only with the topic `Geb_Gebaeudetyp`: fills hidden building numbers and totals from the published dwellings by type of the same cell, then fits to the values of the cell itself (see `docs/METHOD.md`, section 3). Needs the ten `*_Wohnung_Gebaeudetyp_Groesse_*` columns as published in the 1 km and 100 m input, also if `Whg_Gebaeudetyp` is not a topic; without them, or on the output of an earlier run, `extend` stops. `false` restores the former fit. Existing files keep the old values until `extend` runs again (`--from extend --force`); until then a run with the other value is refused, as for `two_level_topics`. |
| `owner_quote_dash_as_zero` | bool | `true` | — | Only with `derived_tenure`: a cell that the published owner quote lists with a dash has no owner, and the quote of a listed cell counts more than in the other household tables (see `docs/METHOD.md`, "Quote semantics" and "100 m downscaling"). Reads `data/raw/z22/{1km,100m}/owner_occupier_0.parquet`, also in runs on prepared inputs, and downloads the two files (10 MB) if they are missing. `false` takes every quote of 0 as a missing value and gives the quote the weight of the other household tables, as before. Existing files keep the old values until `tenure` runs again (`--from extend --force`); until then a run with the other value is refused, as for `two_level_topics`. |
| `vacancy_gaps_from_households` | bool | `true` | — | Only with `derived_vacancy`: a square or cell without a published vacancy rate has no vacant dwelling if as many households as dwellings are published, a small fixed number if there are more dwellings and a smaller one if there are fewer, and a square at least what its own cells publish (see `docs/DATA.md`, "Vacancy columns"). `false` gives it the rate of the area around it, as before. Existing files keep the old values until `vacancy` runs again (`--from extend --force`); until then a run with the other value is refused, as for `two_level_topics`. |
| `fine_age_groups` | bool | `true` | — | `merge` also reads the published table with eleven fine age groups, and `ages` fits the 10 km and 1 km squares to it (see `docs/METHOD.md`, "Single ages"). Without its archive in `destatis_raw_dir` `merge` stops at once; `tools/download_raw_data.sh` fetches it into the default folder. `false` restores the former fit without the table. Existing files keep the old ages until all stages from `merge` on run again (`--from merge --force`). A run that would build on work files of the other fit, or whose finished output files were fitted with the other value, is refused before it starts. With the stage `ages` off and no cached work file of the ages in use, the ages come from prepared inputs and are not checked. |

### `[scope]`

| Key | Type | Default | Validation | Effect |
|---|---|---|---|---|
| `mode` | `"national"` or `"subset"` | `"national"` | Exactly one of the two values | `"national"` processes all cells; `"subset"` filters to the given ARS prefixes |
| `ars_prefixes` | list of strings | `[]` | Required and non-empty when `mode = "subset"`; must be absent (or empty) when `mode = "national"` | ARS-5 codes (2-digit Land + 1-digit Regierungsbezirk + 2-digit Kreis) used to select 1 km parent cells for subset runs |

`mode = "subset"` without `ars_prefixes` (and vice versa: `ars_prefixes` set with `mode = "national"`) raises a `ValueError` at config load, before anything runs.

With the raw stages on, a subset run uses the 100 m tables a national run has left in `data/work/`. It cannot
rebuild them: if they are missing, or `--force` covers them, the run is refused. Start it with
`--from aggs --force` or later.

### `[run]`

| Key | Type | Default | Validation | Effect |
|---|---|---|---|---|
| `sanity` | `"fail"`, `"warn"`, or `"skip"` | `"fail"` | Exactly one of the three values | `"fail"` — exit code 1 if any invariant check fails; `"warn"` — print failures but exit 0; `"skip"` — omit sanity stage entirely |
| `consistency_report` | bool | `true` | — | When `true`, the sanity stage ends by writing `consistency_<version_tag>.csv` (see `docs/DATA.md`, "Consistency report"). Findings are logged and never fail a run |
| `write_manifest` | bool | `true` | — | When `true`, writes `run_manifest_<version_tag>.json` to `outputs_dir` on completion |

### `[stages]`

Controls which data-producing stages execute.  `tenure` is controlled by
`[harmonize].derived_tenure`; `sanity` is controlled by `[run].sanity` (not listed here).

By default only `extend = true`; all raw→prepared stages default to `false` (prepared-mode
behaviour — the three canonical input files in `data/inputs/` are used directly).

| Stage | Default | Description | Prerequisite |
|---|---|---|---|
| `merge` | `false` | Download z22data Parquet files and assemble wide tables at 10 km / 1 km / 100 m | Internet access; writes to `data/raw/z22/` |
| `totals` | `false` | Consensus-collapse population total columns; proportional cross-level adjustment | `merge` output in `work/` |
| `ages` | `false` | Single-year age columns `AGE_0..AGE_100` via trust-mixed IPF | `totals` output in `work/` |
| `gemeinde` | `false` | Spatial join of BKG VG250 Gemeinde polygons → ARS/Land/Kreis on 100 m cells | `ages` output; `vg250_gpkg_path` |
| `gender` | `false` | Male/female age split using GENESIS 1000A-2027 per-Gemeinde shares + orphan backfill | `gemeinde` output; `gemeinde_age_csv_path` |
| `topics8` | `false` | Trust-blended IPF downscaling of 8 original categorical topics 10 km → 1 km → 100 m | `gender` output |
| `aggs` | `false` | Decade-binned gendered age aggregates (`M_AGE_0_9_agg` … `F_AGE_80_plus_agg`) | `topics8` output |
| `regiostar` | `false` | Join 7 BBSR RegioStaR 2022 classification columns via 8-digit AGS | `aggs` output; `regiostar_ref` |
| `extend` | **`true`** | Harmonize additional topics from the catalog (stage_a 10 km→1 km, stage_b 1 km→100 m) | Prepared input files in `data/inputs/` (or `regiostar` output) |

**Inputs of `extend`.** It reads the 10 km table of `ages`, the 1 km table of `topics8` and the 100 m
table of `regiostar`, and for each of these stages that is off the prepared file in `inputs_dir`. New
and old tables must not be mixed: with `extend` on, either all three stages are on (finished ones are
not run again) or no raw→prepared stage at all. Any other combination stops before the first stage, also
with `--dry-run`. To run only some raw stages, set `extend = false`.

**External reference file config keys** (set these under `[data]` in the TOML):

| Config key | Stage | Default resolution | Description |
|---|---|---|---|
| `vg250_gpkg_path` | `gemeinde` | `data/raw/vg250/DE_VG250.gpkg` | Path to BKG VG250 GeoPackage (`DE_VG250.gpkg`, reference date 2022-01-01, EPSG:25832). Download with `tools/download_raw_data.sh`. |
| `gemeinde_age_csv_path` | `gender` | `data/raw/genesis/1000A-2027_bevoelkerung_alter_geschlecht_gemeinden.csv` | Path to the GENESIS 1000A-2027 CSV export (population by age and sex at Gemeinde level). Download from [ergebnisse.zensus2022.de/datenbank/online/table/1000A-2027](https://ergebnisse.zensus2022.de/datenbank/online/table/1000A-2027). |
| `regiostar_ref` | `regiostar` | `data/raw/regiostar/bbsr-referenz-gebietsstand-2022.xlsx` | Path to BBSR RegioStaR reference workbook. Default: auto-discovered in `data/raw/regiostar/`. |

**CLI flags:**

| Flag | Description |
|---|---|
| `--dry-run` | Print the resolved execution plan and exit; no I/O |
| `--force` | Re-run stages even if their outputs already exist (bypass cache). If the run breaks off, the files it had not replaced yet stay listed in `data/work/forced_run.json`. A later run that would take one of them as finished stops and names the command that computes them again; only `--from sanity` starts, with a warning |
| `--from <stage>` | Skip all stages before `<stage>` (treat them as already complete). From there on, stages whose output is missing run; add `--force` to recompute finished ones. `--from tenure --force` recomputes only `tenure` and `vacancy`: they replace their own columns in the files of `extend` |
| `--gemeinde-controls` | Parse Regionaltabellen P2/P4 into Gemeinde-level parquets and exit. Does not run any pipeline stage. Source: `data/raw/regionaltabellen/Regionaltabelle_Bildung_Erwerbstaetigkeit.xlsx` (or `regionaltabellen_xlsx` in config). Writes `outputs_dir/gemeinde_controls/{erwerbsstatus,schulabschluss,berufl_abschluss}.parquet`. See [`docs/GEMEINDE_CONTROLS.md`](GEMEINDE_CONTROLS.md). |
| `--fill {none,harmonize}` | Suppressed cells of the Gemeinde tables: keep them empty (`none`, default) or estimate them. Only with `--gemeinde-controls`, otherwise an error |

### `[denoise]`

Census denoising (optional): the IPF steps for ages and for all household tables use denoised 100 m
cell values.
Procedure: [METHOD.md](METHOD.md#7-denoising-of-the-100-m-cells-optional-denoise). Off by default;
off, every result is byte-identical with a run without the section. It is a switch of its own,
not a `[stages]` entry; the stage `denoise` runs after `merge` and `ages_100m`, `topics8_100m` and
`extend_100m` wait for it.

| Key | Type | Default | Validation | Effect |
|---|---|---|---|---|
| `enabled` | bool | `false` | With `true`, `[data] version_tag` must end in `_dn` and the stages named below must be on; a tag ending in `_dn` is refused without the switch | Switches denoising on. All intermediates go to `data/work_denoise/` instead of `data/work/`, so a run never overwrites a file without denoising. |
| `noise_sd` | float | `1.385` | `> 0`, and below 2.81 with `noise_max_shift = 4` (1.70 with 3, 3.86 with 5) | Standard deviation of the shift of a published count (noise model) |
| `noise_max_shift` | int | `4` | `>= 3` | Largest shift in either direction |
| `learn_share` | float | `0.09` | in `(0, 1]` | Share of the 1 km squares whose cells the regressions learn from |
| `seed` | int | `4` | — | Seed of the draw of the learning squares; same inputs and seed give the same result for any number of processes |
| `model_path` | string (path, relative to the config file) | *(none)* | Optional | A learned model of an earlier run (`denoise_model_<version_tag>.npz` in `outputs_dir`, also under the tag of the new run). Nothing is learned then; the model's noise variance must equal the one of `noise_sd`. |

An unknown key raises a `ValueError` at config load, and so do noise values outside the limits above: 1
and 2 are never published, so the shifts of small counts could not average 0.

**Stages it needs.** The switch acts only where the raw→prepared chain runs: `merge`, `totals`,
`ages`, `gemeinde`, `gender`, `topics8`, `aggs` and `regiostar` must be `true` in `[stages]`,
otherwise the config is refused. With prepared files from `data/inputs/` the outputs would mix
denoised and raw values. Finished stages are skipped anyway, so they need not be switched off.

**Several tags, changed values.** All `_dn` tags share `data/work_denoise/`. The stage `denoise` counts as
finished only if its report names exactly the `[denoise]` values of the config. With other values a
plain run redoes `denoise` and every stage behind it (`ages_100m`, `gemeinde`, `gender`, `topics8_100m`,
`aggs`, `regiostar`, `extend_100m`, `tenure`, `vacancy`); switching between two tags with different
values therefore costs a new calculation each time. With the switch on, every finished stage is also
redone when an enabled stage before it runs or has a newer file. `tenure` and `vacancy` only add columns
to the output files and leave the file times as they are.

**Subset runs** (`[scope] mode = "subset"`) use the 100 m tables a national run has left in
`data/work_denoise/` and cannot rebuild them: if these are missing or outdated, or `--force` covers
`topics8_100m`, the run is refused. National and subset runs of one version tag need equal
`[denoise]` values, because with `derived_tenure` a subset run rewrites the owner and renter columns of
their shared 1 km file.

**`--from`.** A start after `denoise` is refused with an error if the denoised files are missing or were
made with other values. `--from sanity` is always allowed: it leaves the output files alone and writes
the run manifest and the report on [persons and household sizes](DATA.md#contradictions-between-persons-and-household-sizes)
again. A subset run takes that report from the shared files and skips it with a warning if these hold other
values. Otherwise `--from` takes the files of the skipped stages as they are, even if they are older than
the denoised values. The next run without `--from` puts that right.

**Interrupted `--force` runs.** They can be resumed without `--force` once `merge` has finished, also after
changed raw data: all other stages come after `merge`, so those not yet redone count as outdated. If the run
broke off before that, or was started with `--from`, the next one can stop and name the `--force` command to use. A stage that breaks off while it writes
leaves the former file as it was.

A national run needs about 46 GB of main
memory (planning estimate, not yet measured); [`config_denoise.toml`](../config_denoise.toml) is
the national profile. `python -m tools.denoise_check` checks the method on the raw data.

---

## Example configurations

### (a) National default — two MiD-controllable topics + tenure

This is the configuration used for the validated national v2 run.

```toml
# config.toml — national default
[data]
inputs_dir  = "data/inputs"
outputs_dir = "data/outputs"
version_tag = "v2"

[harmonize]
topics = ["Whg_Gebaeudetyp", "HH_Seniorenstatus"]
derived_tenure = true

[scope]
mode = "national"

[run]
sanity = "fail"
write_manifest = true
```

### (b) ZGB subset validation — equivalence gate before national run

Use this pattern to test on the ZGB (Zweckverband Großraum Braunschweig — the regional
association of Braunschweig, covering 8 Kreise in Lower Saxony: Braunschweig 03101,
Salzgitter 03102, Wolfsburg 03103, Gifhorn 03151, Goslar 03153, Helmstedt 03154,
Peine 03157, Wolfenbüttel 03158) region subset.

```toml
# config_zgb_subset.toml — ZGB subset validation
[data]
inputs_dir  = "data/inputs"
outputs_dir = "data/outputs"
version_tag = "v2_zgb"

[harmonize]
topics = ["Whg_Gebaeudetyp", "HH_Seniorenstatus"]
derived_tenure = true

[scope]
mode = "subset"
ars_prefixes = ["03101", "03102", "03151", "03153", "03154", "03157", "03158", "03103"]

[run]
sanity = "fail"
write_manifest = true
```

Then compare against the reference output using:
```
uv run python tools/equivalence_zgb.py --new data/outputs/cells_100m_..._v2_zgb_SUBSET.parquet \
    --ref <reference.parquet>
```

### (c) Full catalog — all three tiers + tenure

Run the complete 14-topic catalog plus tenure.
Expect longer runtime (~2–3 h at 100 m) and larger output files.

```toml
# config_full.toml — all tiers 1-3 + tenure
[data]
inputs_dir  = "data/inputs"
outputs_dir = "data/outputs"
version_tag = "v3_full"

[harmonize]
tiers = [1, 2, 3]
derived_tenure = true

[scope]
mode = "national"

[run]
sanity = "warn"       # downgrade to warn so the run always completes
write_manifest = true
```

### (d) Tier 1+2 — 9 topics

A wider scope than the eqasim-bs cell file, which is built with `config_mid_controls.toml`.
It harmonizes all 9 Tier-1+2 topics (building/dwelling characteristics + household
composition + citizenship) and auto-validates `sum(cats) == *_adj` for all 9 via `run_sanity`.
Outputs are named with `v3_tier1_2` so they do not overwrite the v2 two-topic reference run.

```toml
# config_tier1_2.toml — national: Tier 1+2 (9 topics)
[data]
version_tag = "v3_tier1_2"

[harmonize]
tiers = [1, 2]          # resolves to 9 topics: 6 Tier-1 (Geb/Whg) + 3 Tier-2 (HH/Pers)
derived_tenure = true
derived_vacancy = true

[scope]
mode = "national"

[run]
sanity = "fail"
write_manifest = true

[stages]
merge     = true
totals    = true
ages      = true
gemeinde  = true
gender    = true
topics8   = true
aggs      = true
regiostar = true
extend    = true
```

The 9 resolved topic names are:
- **Tier 1** (building/dwelling): `Geb_Gebaeudetyp`, `Geb_AnzahlWohnungen`, `Geb_Baujahr`,
  `Geb_Energietraeger`, `Whg_Gebaeudetyp`, `Whg_Heizungsart`
- **Tier 2** (household/citizenship): `HH_Seniorenstatus`, `HH_Familientyp`,
  `Pers_Staatsangehoerigkeit`

`sanity = "fail"` ensures all 9 `sum(cats) == *_adj` invariants hold before the run exits.

### (e) Full mode — raw→final pipeline (all 11 stages)

Run the complete pipeline from the raw z22data Parquet files through to the final output.
Requires internet access (merge stage) and the two external reference files (gemeinde/gender).

```toml
# config_fullmode.toml — complete raw->final pipeline
[data]
inputs_dir  = "data/inputs"
outputs_dir = "data/outputs"
version_tag = "v2_full"

[harmonize]
topics = ["Whg_Gebaeudetyp", "HH_Seniorenstatus"]
derived_tenure = true

[scope]
mode = "national"

[run]
sanity = "fail"
write_manifest = true

[stages]
merge     = true
totals    = true
ages      = true
gemeinde  = true
gender    = true
topics8   = true
aggs      = true
regiostar = true
extend    = true

# Paths to external reference files (auto-discovered under data/raw/ by default):
# vg250_gpkg_path         = "data/raw/vg250/DE_VG250.gpkg"
# gemeinde_age_csv_path   = "data/raw/genesis/1000A-2027_bevoelkerung_alter_geschlecht_gemeinden.csv"
# regiostar_ref           = "data/raw/regiostar/bbsr-referenz-gebietsstand-2022.xlsx"
```

### (f) Add one topic to an existing output

To add a topic to an existing output, put the 10 km table plus the existing 1 km and 100 m files
under their canonical names in `inputs_dir`, enable no `[stages]`, and name the new topic. All
other columns of the 100 m file are copied unchanged. The 1 km file is rewritten, and empty values
in it become 0 (`run_stage_a` replaces infinities and NaN with 0 in the 10 km and 1 km frames).

```toml
[data]
inputs_dir  = "data/inputs"
outputs_dir = "data/outputs"
version_tag = "v3_midctrl_geb"  # existing file plus buildings; the old output is not overwritten

[harmonize]
topics = ["Geb_Gebaeudetyp"]
building_types_from_dwellings = false  # the dwellings by type in the existing file are fitted, not published
```

With the switch on this input is refused. To have hidden buildings filled from the dwellings, run `extend` on the
tables from before the first run, with both topics.

---

## Topic catalog

For reference, the following topic names are valid in `topics = [...]`:

**Tier 1** (building and dwelling characteristics):
`Geb_Gebaeudetyp`, `Geb_AnzahlWohnungen`, `Geb_Baujahr`, `Geb_Energietraeger`,
`Whg_Gebaeudetyp`, `Whg_Heizungsart`

**Tier 2** (household composition and citizenship):
`HH_Seniorenstatus`, `HH_Familientyp`, `Pers_Staatsangehoerigkeit`

**Tier 3** (detailed citizenship, religion, family structure):
`Pers_StaatsangGruppen`, `Pers_ZahlStaatsang`, `Pers_Religion`,
`Fam_Groesse`, `Fam_TypNachKindern`

Use `topics = "all"` to select all 14 topics at once.
