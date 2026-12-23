# cleancensus

**Analysis-ready German Zensus 2022 grid data at 100 m / 1 km / 10 km** — a reproducible
pipeline of 12 stages and an optional denoising stage that resolves disclosure perturbation, harmonizes categorical topics across
resolutions, and derives tenure and vacancy — producing consistent, zero-sanity-failure cell
tables for synthetic-population generation.

[![Tests](https://img.shields.io/badge/tests-pytest-blue)](tests)
[![License](https://img.shields.io/badge/license-GPL--3.0-blue)](LICENSE)
[![Python](https://img.shields.io/badge/python-3.13%2B-blue)](pyproject.toml)
[![Paper](https://img.shields.io/badge/paper-doi%3A10.1016%2Fj.procs.2026.04.122-orange)](https://doi.org/10.1016/j.procs.2026.04.122)
[![Data](https://img.shields.io/badge/data%20licence-dl--de%2Fby--2--0-blue)](#data)

![Germany at 100 m: population density and home-ownership rate, computed by this pipeline](docs/assets/hero_grids.png)

*3.15 million 100 m cells, harmonized by cleancensus*

> **Known error in the right-hand map:** home ownership is drawn too high. The old formula left out cells with a suppressed ownership rate and weighted by residents, which gives 56 % nationally instead of the official 44 %. `tools/make_hero_figure.py` is corrected; the image will be redrawn with the next national run.

```mermaid
flowchart LR
    subgraph RI["raw ingest"]
        M["merge<br/>z22data parquets<br/>→ wide tables<br/>10 km / 1 km / 100 m"]
        T["totals<br/>collapse POP_TOTAL<br/>cross-level adjust"]
        A["ages<br/>AGE_0..100<br/>trust-mixed IPF"]
    end
    subgraph H["harmonize"]
        G4["gemeinde<br/>VG250 spatial join<br/>ARS / Land / Kreis"]
        G5["gender<br/>M-F split<br/>36-row backfill"]
        T8["topics8<br/>8 original topics<br/>10 km → 1 km → 100 m"]
        AG["aggs<br/>decade-binned<br/>gendered ages"]
        RS["regiostar<br/>BBSR RegioStaR 2022<br/>null-rim 5 188 → 633"]
        EX["extend<br/>additional topics<br/>stage_a 10 km→1 km<br/>stage_b 1 km→100 m"]
    end
    subgraph DV["derive & validate"]
        TEN["tenure<br/>owner / renter HH<br/>from Eigentuemerquote"]
        VAC["vacancy<br/>occupied / vacant Whg<br/>from Leerstandsquote"]
        SAN["sanity<br/>0 failures<br/>5 invariants"]
    end
    M --> T --> A --> G4 --> G5 --> T8 --> AG --> RS --> EX
    A -.->|1 km part runs in parallel<br/>with the 100 m chain| T8
    T8 -.->|1 km| EX
    EX --> TEN --> VAC --> SAN
    SAN --> O1["zensus2022_grid_1km_de_v2.parquet<br/>212 758 cells"]
    SAN --> O100["zensus2022_grid_100m_de_v2.parquet<br/>3 148 482 cells"]
```

---

## Braunschweig 100 m pilot

The [pilot overview](docs/CLEANCENSUS_2026-12-21.md) compares household assignment
and mobility experiments through variant O. The [IPF and PopulationSim summary](docs/CLEANCENSUS_IPF_POPSIM.md)
and [detailed handover](docs/UEBERGABE_CLEANCENSUS_IPF_POPSIM.md) explain the control
rounding trials, their limits and how to reproduce the [aggregate comparison](docs/results/braunschweig/replay_metrics.csv).
These reports are in German. The five-way comparison covers 2,210 cells across
eight districts, including 193 in Braunschweig. The experiments leave the default
national pipeline unchanged.

The [pilot instructions](docs/JOINT_PILOT_REPORT.md) describe the additional
inputs. In command examples, replace `project-server` with your own SSH alias.
Restricted survey records, intermediate files and local environments stay outside Git.

Run `uv run python -m pytest -q -rs tests` to see which optional checks are available.
For the learning and optimization experiments, follow the [additional package setup](docs/VARIANT_HPLUS_BRAUNSCHWEIG.md).
The download tests use Bash and unzip. On Windows, put the Git for Windows
`usr/bin` directory first on the test process's PATH. The verification-root tests
require permission to create symbolic links and can also run under Linux.

## 📋 The problem

The Zensus 2022 grid release applies cell-level **disclosure control**: each cell's category
counts are independently perturbed before publication. As a result, the sum of categories
within a cell does not equal the published cell total, and the same universe measured at
100 m, 1 km, and 10 km gives three inconsistent values for the same spatial extent.

Any downstream model that ingests these tables raw will work with contradictory marginals,
produce IPF infeasibilities, or silently accumulate rounding errors.

The following toy example illustrates the problem for a single cell:

| Column | Raw published value |
|---|---|
| Total households (`Insgesamt`) | 25 |
| 1-person households | 8 |
| 2-person households | 5 |
| 3-person households | 4 |
| 4-person households | 3 |
| 5-person households | 2 |
| **Sum of categories** | **22** |

`sum(categories) = 22 ≠ 25 = Insgesamt` — the discrepancy is the disclosure perturbation.
cleancensus resolves this with trust-blended IPF: the 10 km totals serve as trusted anchors;
fine-resolution cell distributions are adjusted so categories sum exactly to the corrected
total at every resolution.

---

## 🧭 What the output looks like

Six attributes computed end-to-end by the pipeline, shown for the **Braunschweig region** (50 × 50 km window, 100 m cells; the city Kreis is outlined in cyan, with a 10 km scale bar):

<table>
  <tr>
    <td width="50%"><img src="docs/assets/gallery/01_male_share.png" width="100%" alt="Share of men — men as a fraction of all residents"></td>
    <td width="50%"><img src="docs/assets/gallery/02_senior_only_households.png" width="100%" alt="Senior-only households — households where everyone is 65 or older"></td>
  </tr>
  <tr>
    <td width="50%"><img src="docs/assets/gallery/03_multifamily_dwellings.png" width="100%" alt="Homes in apartment buildings — dwellings in buildings with 3 or more units"></td>
    <td width="50%"><img src="docs/assets/gallery/04_home_ownership.png" width="100%" alt="Home ownership — households that own their home"></td>
  </tr>
  <tr>
    <td width="50%"><img src="docs/assets/gallery/05_vacancy_rate.png" width="100%" alt="Vacant homes — share of dwellings standing empty"></td>
    <td width="50%"><img src="docs/assets/gallery/06_mean_household_size.png" width="100%" alt="Average household size — people per private household"></td>
  </tr>
</table>

*Every panel is derived or harmonized end-to-end: gender split from GENESIS per-Gemeinde shares, senior-household status (Seniorenstatus), dwelling-type distribution (Wohnung_Gebaeudetyp_Groesse), tenure (Eigentuemerquote), vacancy (Leerstandsquote) and mean household size — all from the harmonized 100 m grid, on fixed reproducible colour scales. The vacancy panel shows the published rates of the single cells; cells whose rate is suppressed stay empty, like cells without dwellings. Any region: `python tools/make_attribute_gallery.py --window-ars <ARS5>` (default: 03101 = Braunschweig).*

### Regional variation across Germany

Zoomed out to all of Germany (5 km bins), the same harmonized attributes reveal clear regional structure — a sharp east/west divide in vacancy and a south/north, rural/urban gradient in household size:

![Regional variation across Germany — vacant homes and average household size](docs/assets/gallery/attribute_gallery_macro.png)

> **Known error in the left-hand map:** vacancy is drawn too low and the regional contrast is distorted. The old formula counted suppressed vacancy rates as 0, which gives 3.1 % nationally instead of the official 4.3 %. `tools/make_attribute_gallery.py` is corrected; the image will be redrawn with the next national run.

*Regenerate via `python tools/make_attribute_gallery.py --macro --parquet <100 m output file>` (the vacancy map needs `derived_vacancy = true`); pick other attributes with `--macro-attrs vacancy,home_ownership,senior_only,mfh,male_share,mean_hh_size` or focus on the north with `--macro-region north`.*

---

## ⚡ Quickstart

```bash
# 0. Install uv (https://docs.astral.sh/uv/getting-started/installation/) and clone this repo.

# 1. Install dependencies (Python 3.13+ required)
uv sync

# 2. Copy and edit the example config
cp config.example.toml config.toml

# 3. Preview the resolved plan without running anything
uv run cleancensus --config config.toml --dry-run

# 4. Run
uv run cleancensus --config config.toml
```

There are two entry modes depending on what data you have:

### (a) Prepared mode — fastest, default

Place the three pre-processed input files in `data/inputs/` (see [**Data**](#data) below for
file names). Only **extend**, **tenure**, **vacancy** (optional), and **sanity** run — the
raw→prepared chain is skipped. This is what `config.example.toml` enables by default.

**Hardware:** the 100 m stage streams the 7.7 GB input in 1 M-row batches; peak RAM ~4–6 GB;
a national run with 2 topics + tenure takes approximately 2–4 h on a desktop CPU.

### (b) Full mode — raw→final (all 12 stages)

Runs all 12 stages from raw census data. `config_full.toml` enables every producer stage,
all 14 catalog topics, `tenure`, and `vacancy` (`version_tag = "v3_full"`):

```bash
bash tools/download_raw_data.sh       # Destatis ZIPs, BKG VG250, BBSR RegioStaR (once)
# + GENESIS 1000A-2027 Gemeinde CSV: manual browser export (see "Getting the data", #5)
python tools/verify_raw_data.py       # verify all raw inputs before starting a full run
uv run cleancensus --config config_full.toml --dry-run
uv run cleancensus --config config_full.toml
```

The `merge` stage downloads the 480 z22data Parquet files automatically. See
[**Getting the data**](#getting-the-data) for all source details, including the manual
GENESIS export. To run a smaller scope, copy `config_full.toml` and restrict `[harmonize]`
(for example, `tiers = [1, 2]` as in `config_tier1_2.toml`). To run only some of the raw stages, disable
the others in `[stages]` and set `extend = false`.

**Workers.** Parallel stages use available CPU cores minus 2, respecting CPU affinity and
cgroup CPU quotas. Set `CLEANCENSUS_MAX_WORKERS=N` to limit worker processes on a shared
machine. `N` is a per-pool limit, not a total budget: stages that run at the same time
can each use up to `N` workers. Output does not depend on the worker count.

**Runtime.** Measured on 2026-12-15 on an Intel i9-14900K (32 threads, 30 workers, 188 GB
RAM) with `config_full.toml`: a full national run completes in 14.7 min (mean of 3 runs,
13.9–15.2 min) with 45.5 GB mean peak RAM (max 47.1 GB), down from 8 h 24 min before the
parallel speedup. One-time raw-data downloads add approximately 31 s for
`download_raw_data.sh` and 13 s for the 480 z22data files on a fast connection.

> **Per-stage E2E status:** all 12 stage gates passed (see [Validated reference results](#-validated-reference-results)). Full-chain national runs with `config_full.toml` (all 12 stages, `sanity = "fail"`) completed on 2026-12-15 before and after the parallel speedup with byte-identical work and output files.

### Logging & CLI output

Every run opens with a startup banner (resolved config, enabled stages) and closes with a
run-summary box (per-stage timings, output row counts, sanity result). Log lines use a
unified format `HH:MM:SS │ LEVEL │ stage │ message` — colorized on a terminal, auto-plain
when redirected to a file. Verbosity defaults to **INFO**; pass `--verbose`/`-v` for DEBUG
or `--quiet`/`-q` for WARNING-and-above. The banner and summary box live in
`cleancensus/report.py`; logging is configured centrally in `cleancensus/logsetup.py`.

---

## 🗂️ Data universes

The Zensus 2022 grid distributes attributes across **six distinct universes**. Topics from
different universes cannot be anchored against each other — the pipeline enforces this rule.

| Universe | National total | Example topics |
|---|---|---|
| Personen | ~82.7 M (`POP_TOTAL_adj`) | Familienstand, Geburtsland, Staatsangehoerigkeit, Religion |
| Haushalte | ~40.2 M | Haushaltsgroesse, Lebensform, HH_Seniorenstatus, HH_Familientyp, Tenure |
| Familien | 21.7 M | Fam_Groesse, Fam_TypNachKindern |
| Gebäude | 19.96 M | Geb_Gebaeudetyp, Geb_AnzahlWohnungen, Geb_Baujahr, Geb_Energietraeger |
| Wohnungen A (Räume / Fläche) | 41.2 M | Raeume, Wohnflaeche |
| Wohnungen B (Gebäudetyp / Heizung) | 42.5 M | Whg_Gebaeudetyp, Whg_Heizungsart |

> Wohnungen A and B are separate cross-tabulations of the same dwelling stock and must not be
> mixed in the same IPF run.

---

## 📊 Validated reference results

All raw→prepared stages are **equivalence-gated** against the reference implementation
(archived in `notebooks_archive/` for provenance).
Per-stage gates all passed; the full-chain national E2E run is in final validation.

### Gate scoreboard

| Stage | Gate metric | Result |
|---|---|---|
| **merge** — z22 10 km | 157 / 158 shared columns EXACT; 1 near-exact (households total −0.018%, disclosure revision) | ✅ PASS |
| **merge** — z22 1 km | 158 / 159 shared columns EXACT; 1 systematic (cell-level suppression, not a port bug) | ✅ PASS |
| **merge** — Destatis supplement | 33 / 33 columns EXACT at 10 km and 1 km; +14 / 14 columns for Typ_der_Kernfamilie_nach_Kindern | ✅ PASS |
| **merge** — Destatis totals | 15 / 15 new Insgesamt columns EXACT at 10 km and 1 km | ✅ PASS |
| **totals** | 10 km: exact; 1 km: max\|d\| = 3.6e-12 | ✅ PASS |
| **ages** | 10 km exact; 1 km exact (212 758 cells); 100 m exact (54-cell subset) | ✅ PASS |
| **gemeinde** | ARS sub-field transform verified on 100 unique ARS; T: artifact row count confirmed (3 148 224) | ✅ PASS |
| **gender** | Bavaria subset (575 875 rows): column sums rel diff < 2.4e-6 (float32 noise); backfill 36 / 36 rows exact | ✅ PASS |
| **topics8** | 1 km max\|d\| = 0; ZGB 78 / 82 exact + 1 benign orphan cell | ✅ PASS |
| **aggs** | Gendered bins exact zero diff; AGE_\* float noise ~1e-7 (M+F summation) | ✅ PASS |
| **regiostar** | Null-rim cells: 5 188 → 633 (−4 555); match rate ≥ 99.97% vs BMDV 2020 | ✅ PASS |
| **extend** | ZGB equivalence gate max\|d\| = 3.05e-05 (float32 noise); raw totals bit-exact | ✅ PASS |
| **tenure** | National owner share 0.4419 (official Zensus 2022 ≈ 0.436); 4 orphan cells deviate ≤ 3 HH (benign) | ✅ PASS |
| **vacancy** | National signal rate 4.26% (official Zensus 2022 ≈ 4.3%); anchored to universe A; 0 sanity failures | ✅ PASS |
| **sanity** | 0 failures across all 5 invariants; 3 148 482 cells | ✅ PASS |

### End-to-end output numbers

Topics = `["Whg_Gebaeudetyp", "HH_Seniorenstatus"]`, `derived_tenure = true`.

| Metric | Value |
|---|---|
| 100 m output rows | 3 148 482 |
| 1 km output rows | 212 758 |
| Sanity failures | 0 |
| `sum(categories) == *_adj` per cell | exact (max \|d\| < 0.5) |
| `Seniorenstatus_adj == HH-Groesse_adj` per cell | exact |
| National mass relative deviation | 0.0001 |
| National owner share (Eigentuemerquote) | 0.4419 (official ≈ 0.436) |
| National vacancy signal rate (Leerstandsquote) | 4.26% (official ≈ 4.3%) |
| ZGB equivalence gate worst max\|d\| | 3.05e-05 (float32 noise) |
| ZGB raw totals vs legacy | bit-exact |
| 1 km cells filled from 10 km group mean (tenure) | 12 086 |
| 100 m no-signal cells filled from parent share (tenure) | 471 752 |

The tenure figures (also in the table above) come from the run before the rules for
[dashes in the owner quote](docs/METHOD.md#quote-semantics) and for
[households beyond the rooms table](docs/METHOD.md#households-beyond-the-rooms-table). They will change
with the next national run.

<details>
<summary>Full stage descriptions</summary>

| # | Stage | Description |
|---|---|---|
| 1 | **merge** | Downloads z22data Parquet files (Jonas Lieth's GitHub mirror, 160 files) and assembles wide per-level tables at 10 km, 1 km, and 100 m; all 36 feature families mapped (160 FEATURE_MAP entries); ingests Destatis-CSV supplement (7 tables). |
| 2 | **totals** | Consensus-collapses population total columns and proportionally adjusts child sums to match parent totals across 10 km → 1 km → 100 m. |
| 3 | **ages** (`ages_1km`, `ages_100m`) | Fits single-year age columns AGE_0..AGE_100 via trust-mixed multiplicative IPF on the 10 km grid (trust_local = 0.99, outer_iters = 10, inner_passes = 30), then hierarchically downscales to 1 km (`ages_1km`) and 100 m (`ages_100m`). |
| 4 | **gemeinde** | Spatial join of BKG VG250 Gemeinde polygons (EPSG:25832 → 3035) onto 100 m cell centroids; attaches ARS-derived sub-fields (Land, Kreis, Gemeinde). |
| 5 | **gender** | Male/female age split at 100 m using GENESIS 1000A-2027 per-Gemeinde shares; orphan-cell backfill for 36 cells with population but no age breakdown. |
| 6 | **topics8** (`topics8_1km`, `topics8_100m`) | Trust-blended IPF downscaling of the 8 original categorical topics (Familienstand, Energietraeger, Heizungsart, HH-Groesse, Lebensform, Raeume, Wohnflaeche, Geburtsland) from 10 km → 1 km → 100 m; orphan pass inline. |
| 7 | **aggs** | Decade-binned gendered age aggregates (M_AGE_0_9_agg … F_AGE_80_plus_agg) and undifferentiated AGE_*_agg columns. |
| 8 | **regiostar** | Joins 7 BBSR RegioStaR 2022 classification columns onto 100 m cells via 8-digit AGS derived from the ARS key. Uses BBSR Gebietsstand 31.12.2022 (10 990 Gemeinden). |
| 9 | **extend** (`extend_1km`, `extend_100m`) | Harmonizes additional topics from the catalog (see Topic catalog below) at 10 km → 1 km (stage_a, `extend_1km`) and 1 km → 100 m streamed (stage_b, `extend_100m`); controlled by `[harmonize].topics`. |
| 10 | **tenure** *(optional)* | Derives owner/renter household counts from `Eigentuemerquote`, anchored to the harmonized household total chain; a dash in the published quote counts as no owner, and 1 km squares that are not listed get the mean of their 10 km group or of Germany. |
| 11 | **vacancy** *(optional)* | Derives occupied/vacant dwelling counts from `Leerstandsquote`; adds `BewohntWhg_*` + `LeerstehendWhg_*`; anchored to universe A (~41.8 M dwellings). |
| 12 | **sanity** | Invariant checks: `sum(categories) == *_adj` per cell; universe equality; national mass within 2% of 10 km raw total; no NaN / negatives. |

**Optional stage `denoise`** (switch `[denoise]`, not counted in the 12 stages above): estimates the age and household
values of each 100 m cell from all published tables of the cell, so that the IPF steps do not fit the
disclosure noise. It runs after `merge`. See [`docs/METHOD.md`](docs/METHOD.md#7-denoising-of-the-100-m-cells-optional-denoise).

**Scheduling.** Each stage declares its input dependencies, and the runner starts a stage
as soon as those dependencies complete. `ages`, `topics8`, and `extend` split into 1 km
and 100 m sub-stages so 1 km work (`topics8_1km`, `extend_1km`) runs concurrently with
`ages_100m` and the 100 m chain. Concurrent stages run in separate `forkserver` processes;
log lines interleave and progress prints as plain lines. Config keys remain `ages`,
`topics8`, and `extend`, and `--from ages|topics8|extend` starts at the first sub-stage.
`--from <stage>` skips the stages before it in the table order. From there on, stages whose
output is missing run; add `--force` to recompute finished ones.
Scripts that call `run_pipeline` directly must place the call inside an
`if __name__ == "__main__":` block.

</details>

<details>
<summary>Gate report links</summary>

| Report | Content |
|---|---|
| [`docs/Z22_GATE_REPORT.md`](docs/Z22_GATE_REPORT.md) | z22data ingest validation: GITTER_ID formula, 10 km / 1 km gates, Destatis supplement, vacancy |
| [`docs/AGES_GATE_REPORT.md`](docs/AGES_GATE_REPORT.md) | Totals and ages stage gates |
| [`docs/GENDER_GATE_REPORT.md`](docs/GENDER_GATE_REPORT.md) | Gemeinde and gender stage gates, RegioStaR gate |

</details>

---

## 🗂️ Attribute roles and topic catalog

Census attributes produced by this pipeline serve three roles in downstream population
synthesis: **controls** (IPF margin variables seeding PopulationSim — age × sex bins,
HH size, building type, tenure, senior status, Gemeinde-level employment share),
**handoff** (structural counts for building-stock models — Geb_Gebaeudetyp,
Geb_AnzahlWohnungen, vacancy), and **enrichment** (housing-attribute imputation —
Raeume, Wohnflaeche, Whg_Heizungsart, Geb_Baujahr).

The full **14-topic catalog** (3 tiers, 6 data universes) and the complete attribute-role
diagram live in [`docs/DATA.md`](docs/DATA.md). Gemeinde-level control attributes
(employment status, education) are documented in [`docs/GEMEINDE_CONTROLS.md`](docs/GEMEINDE_CONTROLS.md).

---

## ⚙️ Config quick-reference

Full documentation: [`docs/CONFIG.md`](docs/CONFIG.md).

| Section | Key | Type | Default | Effect |
|---|---|---|---|---|
| `[data]` | `inputs_dir` | path | `"data/inputs"` | Three canonical input files or work_dir artifacts |
| `[data]` | `outputs_dir` | path | `"data/outputs"` | Destination for versioned output parquets and run manifest |
| `[data]` | `version_tag` | string | `"v2"` | Suffix on output file names |
| `[data]` | `vg250_gpkg_path` | path | auto-discovered | BKG VG250 GeoPackage (required for gemeinde stage) |
| `[data]` | `gemeinde_age_csv_path` | path | auto-discovered | GENESIS 1000A-2027 CSV (required for gender stage) |
| `[data]` | `regiostar_ref` | path | auto-discovered | BBSR RegioStaR referenzdatei (required for regiostar stage) |
| `[data]` | `regiostar_sheet` | string | `""` | Sheet name override if auto-detection fails |
| `[harmonize]` | `topics` | list or `"all"` | MiD default | Explicit topic names; mutually exclusive with `tiers` |
| `[harmonize]` | `tiers` | list of int | — | Include all topics in tiers 1, 2, or 3; mutually exclusive with `topics` |
| `[harmonize]` | `derived_tenure` | bool | `false` | Derive owner / renter HH counts from `Eigentuemerquote` |
| `[harmonize]` | `derived_vacancy` | bool | `false` | Derive occupied / vacant Whg from `Leerstandsquote`; anchored to universe A |
| `[harmonize]` | `fine_age_groups` | bool | `true` | Also fit the ages to the eleven fine age groups at 10 km and 1 km |
| `[scope]` | `mode` | `"national"` or `"subset"` | `"national"` | Subset filters 100 m cells by ARS prefix |
| `[scope]` | `ars_prefixes` | list of strings | `[]` | Required when `mode = "subset"` |
| `[run]` | `sanity` | `"fail"` / `"warn"` / `"skip"` | `"fail"` | Invariant-check behaviour: fail aborts (exit 1), warn prints, skip omits |
| `[run]` | `write_manifest` | bool | `true` | Write `run_manifest_<version_tag>.json` on completion |
| `[stages]` | `merge` … `extend` | bool | `false` (extend: `true`) | Enable / disable individual producer stages |
| `[denoise]` | `enabled`, `noise_sd`, … | see [`docs/CONFIG.md`](docs/CONFIG.md#denoise) | off | Census denoising; needs a `version_tag` ending in `_dn` |
| env | `CLEANCENSUS_MAX_WORKERS` | int | usable cores − 2 | Maximum worker processes per pool (concurrent stages each get up to N); never more than 61 on Windows |

### CLI flags

| Flag | Description |
|---|---|
| `--config PATH` | Path to the TOML config (required) |
| `--dry-run` | Print the resolved plan and exit without writing any files |
| `--force` | Re-run enabled stages even if their output already exists. If the run breaks off, the next one names the command that computes the rest |
| `--from STAGE` | Skip the stages before this one; from here on, stages whose output is missing run (with `--force`: all of them) |
| `--gemeinde-controls` | Parse Regionaltabellen P2/P4 into Gemeinde-level control parquets; skips all pipeline stages |
| `--fill {none,harmonize}` | Suppression handling for Gemeinde tables (an error without `--gemeinde-controls`) |
| `--verbose`, `-v` | Increase log verbosity to DEBUG (default: INFO) |
| `--quiet`, `-q` | Reduce log verbosity to WARNING and above |

---

## 🏗️ Repository layout

| Path | Description |
|---|---|
| `cleancensus/pipeline.py` | Stage registry (`REGISTRY`), `plan()`, `run_pipeline()` — orchestrates the stages: 16 registry entries, which are the 12 stages above (`ages`, `topics8` and `extend` have two entries each) and the optional `denoise` |
| `cleancensus/config.py` | `Config` dataclass and `load_config()` — single contract for all pipeline parameters |
| `cleancensus/cli.py` | CLI entry point (`uv run cleancensus`) |
| `cleancensus/z22.py` | `FEATURE_MAP` (160 entries, all 36 z22data features), `download_z22()`, `build_merged_table()` |
| `cleancensus/ingest_totals.py` | Totals stage: consensus collapse + proportional cross-level adjustment |
| `cleancensus/ages_stage.py` | Ages stage: `fit_single_years_10km()`, `downscale_single_years()` |
| `cleancensus/gemeinde_stage.py` | Gemeinde stage: spatial join of BKG VG250 polygons → ARS/Land/Kreis on 100 m cells |
| `cleancensus/gender_stage.py` | Gender stage: M/F split from GENESIS per-Gemeinde shares + orphan backfill |
| `cleancensus/topics8.py` | Topics8 stage: trust-blended IPF downscaling of 8 original categorical topics |
| `cleancensus/enrich.py` | Aggs stage (`run_aggs`) and RegioStaR stage (`run_regiostar`) |
| `cleancensus/harmonization.py` | Core machinery: `TrustBlend`, `rake_to_margins`, `downscale_topic`, `impute_orphan_rows_100m` |
| `cleancensus/topics.py` | Topic catalog: `RAW_TOPICS` (14 topics, 3 tiers) and `MID_CONTROLLABLE_DEFAULT` |
| `cleancensus/stages.py` | `run_stage_a` (10 km → 1 km) and `run_stage_b` (1 km → 100 m, streamed) |
| `cleancensus/tenure.py` | `run_tenure` and `check_tenure` |
| `cleancensus/vacancy.py` | `run_vacancy` and `check_vacancy` |
| `cleancensus/gemeinde_controls.py` | Parse Regionaltabellen P2/P4 → Gemeinde-level control parquets |
| `cleancensus/sanity.py` | `run_sanity` — post-run invariant checks |
| `cleancensus/progress.py` | Progress reporting utilities |
| `cleancensus/destatis_csv.py` | Destatis CSV supplement ingest |
| `tools/equivalence_zgb.py` | Cell-exact equivalence gate comparing two output parquets |
| `notebooks_archive/` | Original notebook pipeline (preserved for provenance; fully superseded) |
| `docs/` | CONFIG.md, DATA.md, METHOD.md, GEMEINDE_CONTROLS.md, RAW_DOWNLOAD.md, gate reports |
| `tests/` | pytest suite with synthetic fixtures and optional reference data |
| `config.example.toml` | Annotated example configuration |
| `data/` | Gitignored — `inputs/`, `outputs/`, `work/` (stage intermediates), `raw/` |

---

## 📥 Data

### Raw source

The pipeline starts from the **publicly available original Zensus 2022 grid data**
("Gitterdaten") and adds no proprietary data.

The 2022 German census publishes results on the Europe-wide **INSPIRE grid**
(ETRS89-LAEA, EPSG:3035) at three nested resolutions — **100 m**, **1 km**, and **10 km**
square cells, each with a stable ID (e.g. `CRS3035RES100mN2691900E4341100`).

- **Default ingest:** the `merge` stage downloads directly from the
  [z22data GitHub mirror](https://github.com/JsLth/z22data) by Jonas Lieth — stable Parquet
  URLs, same dl-de/by-2-0 licence, no portal navigation required. The merge stage also
  ingests a **Destatis-CSV supplement** (7 tables: Seniorenstatus, Lebensform, Familien-Typ,
  Religion, Zahl der Staatsangehörigkeiten, Größe der Kernfamilie, Typ der Kernfamilie nach
  Kindern) from `data/raw/destatis/`; all 33 + 14 columns gate EXACT.
- **RegioStaR reference:** the `regiostar` stage uses the **BBSR Referenz Gemeinden
  Gebietsstand 31.12.2022** workbook (auto-discovered in `data/raw/regiostar/`), reducing
  null-rim cells from 5 188 (BMDV 2020) to 633 (−4 555 cells gained).
- **Manual alternative:** [www.zensus2022.de](https://www.zensus2022.de) → Ergebnisse →
  Gitterzellenbasierte Ergebnisse — ZIP archives of CSV tables at all three resolutions.

**Note on the z22data feature-name swap (fixed upstream 2026-06-12):** z22data's
`building_size` and `dwelling_building_size` feature names used to be swapped relative to
their contents — we [reported this](https://github.com/JsLth/z22data/issues/4) and the
upstream *re-process 2022 data* commit corrected it, so the names now match their contents
(`building_size` = Gebäude, `dwelling_building_size` = Wohnungen). The `FEATURE_MAP` maps
them accordingly (verified against the official Destatis Insgesamt totals; a regression
test guards the direction). A second fix (2026-06-13) made the `households` totals dense at
1 km/100 m (they were previously inferred from category sums and dropped most cells). **If you
have z22data parquets cached from before 2026-06-13, delete `data/raw/z22/` so the corrected
files are re-downloaded.**
See [`docs/Z22_GATE_REPORT.md`](docs/Z22_GATE_REPORT.md) for the full investigation.
Credit: Jonas Lieth / z22data.

### Getting the data

| # | What | Where from | Save as (exact path) | Needed for |
|---|---|---|---|---|
| 1 | **z22data parquets** | Automatic — merge stage downloads from [github.com/JsLth/z22data](https://github.com/JsLth/z22data) | `data/raw/z22/{level}/` | `stages.merge = true` |
| 2 | **Destatis grid ZIPs** (23 files) | Automatic — `tools/download_raw_data.sh`, from `https://www.destatis.de/static/DE/zensus/gitterdaten/` | `data/raw/destatis/<filename>.zip` (unchanged, not unzipped) | `stages.merge = true` |
| 3 | **BBSR RegioStaR reference** | Automatic — `tools/download_raw_data.sh`; BBSR Referenztabellen → "Referenz Gebietsstand 31.12.2022" workbook ([bbsr.bund.de](https://www.bbsr.bund.de/BBSR/DE/forschung/raumbeobachtung/Raumabgrenzungen/downloads/raumgliederungen-referenzen-2022.xlsx?__blob=publicationFile&v=2)) | `data/raw/regiostar/bbsr-referenz-gebietsstand-2022.xlsx` | `stages.regiostar = true` |
| 4 | **BKG VG250 GeoPackage** (full mode only) | Automatic — `tools/download_raw_data.sh`; plain VG250 (not VG250-EW), Gebietsstand 01.01.2022, UTM32s / EPSG:25832, dl-de/by-2-0 ([daten.gdz.bkg.bund.de](https://daten.gdz.bkg.bund.de/produkte/vg/vg250_ebenen_0101/2022/vg250_01-01.utm32s.gpkg.ebenen.zip)) | `data/raw/vg250/DE_VG250.gpkg` | `stages.gemeinde = true` |
| 5 | **GENESIS 1000A-2027** (full mode only) | **Manual** (the API rejects anonymous requests): [ergebnisse.zensus2022.de → table 1000A-2027](https://ergebnisse.zensus2022.de/datenbank/online/table/1000A-2027) → Anpassen → regional level *Gemeinden* → CSV download. The default export is Bundesland level and does not work. | `data/raw/genesis/1000A-2027_bevoelkerung_alter_geschlecht_gemeinden.csv` | `stages.gender = true`, `stages.ages = true` |
| 6 | **National age vector** (optional) | Derived automatically from #5 when absent (see below) | `data/raw/national_age_vector.csv` | `stages.ages = true` |

`bash tools/download_raw_data.sh` downloads sources #2–#4 (about 620 MB on disk) and prints
instructions for #5. The script skips valid cached files and exits with status 1 if a
download or an archive check fails; pass `--force` to download again.
Keep the original Destatis ZIP filenames unchanged. The `merge` stage looks up archives by
exact filename and logs only a warning when a ZIP is missing, which causes `extend` to fail
later (without the ZIP with the fine age groups it stops at once). Run `python tools/verify_raw_data.py` (standard library only) before a full run to
check filenames, ZIP members, the VG250 layer, the RegioStaR sheet, and the GENESIS
regional level and national column.

**National age vector (#6).** The `ages` stage requires the national population by single
year of age. If `data/raw/national_age_vector.csv` exists, the stage uses it unchanged.
Otherwise, the stage derives the vector from the "Deutschland" column of GENESIS table
1000A-2027 (#5) and logs a warning. It needs exactly one column labelled `Deutschland`
and one valid count per age 0–100. A missing or duplicate column, a missing age row, or a
cell such as `X`, `-` or empty stops the run with an error that names the age. A literal
`0` is a valid count. The derived vector is bitwise identical to a correctly
formatted CSV of the same values, and all 101 single-year values match table
[1000A-1008](https://ergebnisse.zensus2022.de/datenbank/online/table/1000A-1008) (verified
2026-12-15).

To supply `national_age_vector.csv` manually, create a `;`-separated CSV with columns
`Alter` and `Zahl` and age labels `0 Jahre` through `100 Jahre`. **Caution:** do not keep
the raw GENESIS labels `Unter 1 Jahr` or `100 Jahre und älter`. The parser does not match
those labels and sets ages 0 and 100+ to 0 (760 912 persons omitted in Zensus 2022).

See [`docs/RAW_DOWNLOAD.md`](docs/RAW_DOWNLOAD.md) for detailed download instructions.

### Pipeline inputs (prepared mode)

Place these three canonical input files in `data/inputs/` and run `uv run cleancensus --config config.example.toml`.
Only the **extend**, **tenure** (optional), **vacancy** (optional), and **sanity** stages run — the raw→prepared chain is skipped.
A national run with 2 topics + tenure takes approximately **2–4 hours** on a desktop CPU; peak RAM ~4–6 GB.
The cell file for eqasim-bs is built with `config_mid_controls.toml`. `config_tier1_2.toml` is a wider scope: `tiers = [1, 2]` resolves to 9 topics (6 building/dwelling + 3 household/citizenship), and sanity auto-validates all 9.

| File | Shape | Content |
|---|---|---|
| `zensus2022_grid_10km_de_prepared.parquet` | 3 824 × 346 | 10 km grid with merged topic tables + single-year age columns AGE_0..100 |
| `zensus2022_grid_1km_de_prepared.parquet` | 212 758 × 256 | 1 km cells with harmonized 8-topic result and binned age/gender columns |
| `zensus2022_grid_100m_de_prepared.parquet` | 3 148 482 × 570 | Full national 100 m table (~7.7 GB); age/gender, topic columns, RegioStaR classification, `is_orphan` flag |

> Legacy notebook-era file names (`df10_with_single_years.pickle`, `cells_1km_with_binneds.parquet`,
> `cells_100m_with_gender_backf_binneds_happyorphans_with_aggs_regiostar.parquet`) are still
> accepted as fallback when the canonical names are not present.

To obtain the prepared files directly, contact the authors (see [`CITATION.cff`](CITATION.cff));
publication on a data archive (e.g. Zenodo) is planned. To reproduce from scratch, enable all stages (see Quickstart (b) above).

**Suppression:** `fillna(0)` is applied to all frames — a zero in a category column is
indistinguishable from a disclosure-suppressed zero. For the `Eigentuemerquote` the `tenure` stage
tells a published dash (no owner) from a cell without a value, see
[docs/METHOD.md](docs/METHOD.md#quote-semantics). Cells without a `Leerstandsquote` hold almost no vacant
dwelling, see [docs/DATA.md](docs/DATA.md#vacancy-columns-when-derived_vacancy--true).

### Outputs

| File | Rows | Description |
|---|---|---|
| `zensus2022_grid_1km_de_<version_tag>.parquet` | 212 758 | 1 km harmonized cell table |
| `zensus2022_grid_100m_de_<version_tag>.parquet` | 3 148 482 | 100 m harmonized cell table |
| `person_household_conflicts_<version_tag>.parquet` | varies | Cells whose persons and household sizes contradict each other (written by `sanity`) |
| `consistency_<version_tag>.csv` | varies | Which accounting rules hold in the finished files (written by `sanity`) |
| `run_manifest_<version_tag>.json` | — | Provenance: resolved config, package version and commit, stage timings, output file sizes |
| `denoise_model_<version_tag>.npz`, `denoise_report_<version_tag>.json` | — | Only with `[denoise]`: the learned model and the report of the denoising, see [`docs/DATA.md`](docs/DATA.md) |

### Licence and attribution

- Census content: © Statistische Ämter des Bundes und der Länder, Zensus 2022 — **dl-de/by-2-0**
- Grid geometry: © GeoBasis-DE / BKG 2023
- z22data mirror: Jonas Lieth / z22data — dl-de/by-2-0

---

## 🔬 Method invariants

The following properties hold for every cell in the produced output (verified by `run_sanity`):

1. `sum(categories) == Insgesamt_*_adj` per cell, per topic (max abs deviation < 0.5)
2. Topics sharing a universe have identical `_adj` totals per cell (except `Geb_Gebaeudetyp`:
   [hidden totals are estimated](docs/METHOD.md#3-trust-blended-downscaling-downscale_topic))
3. National mass per topic is within 2% of the corresponding 10 km raw total
4. No NaN values and no negative values in produced category columns
5. Owner + renter household counts equal the harmonized household total per cell
6. The cells of every 1 km square add up to its `_adj` total, in every table (max abs deviation 0.1)

Algorithm parameters (fixed, not config-exposed): TrustBlend `w_min = 0.40`, `t_pc = 5.0`
(dwellings by building type, switch `full_weight_dwelling_types`, and buildings by type, switch
`building_types_from_dwellings`: 0.999 in every cell; owners and renters at 100 m, switch
`owner_quote_dash_as_zero`: `w_min = 0.80`, `t_pc = 10.0`, at most 0.999; vacant dwellings at 100 m, switch
`vacancy_gaps_from_households`: at most 0.999);
IPF `inner_passes = 10`, `outer_iters = 2`; ages 10 km: `trust_local = 0.99`,
`outer_iters = 10`, `inner_passes = 30`; raking tolerance 1e-11.

See [`docs/METHOD.md`](docs/METHOD.md) for the full mathematical description.

---

## 🏛️ Gemeinde controls

`--gemeinde-controls` builds Gemeinde-level and Kreis-level control parquets from the
Regionaltabellen P2/P4 (`Regionaltabelle_Bildung_Erwerbstaetigkeit.xlsx`):

- **Erwerbsstatus** (employment status): national total 80 777 360 persons of all ages;
  41 043 450 Erwerbstätige
- **Schulabschluss** and **Berufl. Abschluss**: 69 439 520 persons 15+ each

`--fill harmonize` fills only the suppressed values, from what the published values leave of the
Kreis (population shares and IPF), and adds an `is_estimated` bool column.

See [`docs/GEMEINDE_CONTROLS.md`](docs/GEMEINDE_CONTROLS.md) for category lists, MiD
crosswalks, geography notes, and the overspecification warning.

---

## 📝 Validation & provenance

The pipeline applies two quality-assurance methods:

**Equivalence gates:** every pipeline stage is gated against a reference implementation
(see [Validated reference results](#-validated-reference-results)). Each gate records exact
match counts, max absolute differences, and any documented systematic deviations
(disclosure suppression, not port bugs). The reference implementation is archived in
`notebooks_archive/` for provenance; the pipeline fully supersedes it.

**Sanity invariants:** the five invariants in [`run_sanity`](#-method-invariants) are checked
after every run. A run that violates any invariant exits with code 1 by default.

The `run_manifest_<version_tag>.json` records the resolved config, package version and
commit, stage timings, and output file sizes for provenance tracking.

---

## 📖 Citation

If you use this software or the method it implements, please cite the paper:

> **Petre, F., Bienzeisler, L., & Friedrich, B. (2026).**
> *A Framework for Harmonizing and Enriching Multi-Scale Census Grids: Application to Germany's 2022 Census Data.*
> Procedia Computer Science, **280**, 965–970. (ANT 2026 / EDI40)

[![DOI](https://img.shields.io/badge/DOI-10.1016%2Fj.procs.2026.04.122-orange)](https://doi.org/10.1016/j.procs.2026.04.122)
[![Open Access](https://img.shields.io/badge/access-open-brightgreen)](https://www.sciencedirect.com/science/article/pii/S187705092601135X)

The paper is **open access** — read it on [ScienceDirect](https://www.sciencedirect.com/science/article/pii/S187705092601135X).

> 💡 On GitHub, use the **“Cite this repository”** button (top-right sidebar) — it is generated automatically from [`CITATION.cff`](CITATION.cff) and exports APA / BibTeX in one click.

<details>
<summary>📋 BibTeX</summary>

```bibtex
@article{PETRE2026965,
  title   = {A Framework for Harmonizing and Enriching Multi-Scale Census Grids: Application to Germany's 2022 Census Data},
  author  = {Petre, Felix and Bienzeisler, Lasse and Friedrich, Bernhard},
  journal = {Procedia Computer Science},
  volume  = {280},
  pages   = {965--970},
  year    = {2026},
  doi     = {10.1016/j.procs.2026.04.122},
  issn    = {1877-0509},
  url     = {https://www.sciencedirect.com/science/article/pii/S187705092601135X},
  note    = {17th Int. Conf. on Ambient Systems, Networks and Technologies (ANT) / 9th Int. Conf. on Emerging Data and Industry 4.0 (EDI40)},
  keywords = {census, iterative proportional fitting, trust blending, synthetic population, grid statistics}
}
```

</details>

---

## 🙏 Acknowledgements & data sources

This project builds on open data and open infrastructure — credit where it is due:

- **[z22data](https://github.com/JsLth/z22data) / [z22](https://github.com/JsLth/z22)** by
  **Jonas Lieth** — the `merge` stage ingests the Zensus 2022 grid directly from this
  GitHub Parquet mirror (stable URLs, no portal scraping). Thank you for maintaining it.
  *(We reported two upstream issues, both fixed promptly: (1) the `building_size` /
  `dwelling_building_size` feature names were swapped relative to their contents
  ([issue #4](https://github.com/JsLth/z22data/issues/4)), corrected in the 2026-06-12
  re-process — our `FEATURE_MAP` now follows the corrected names; (2) the `households`
  totals were sparse at 1 km/100 m (inferred from category sums in the early CSV), fixed
  2026-06-13 by sourcing the totals directly from the official census totals — now dense
  and matching Destatis exactly. Thanks for the fast turnaround! See
  [`docs/Z22_GATE_REPORT.md`](docs/Z22_GATE_REPORT.md).)*
- **Statistische Ämter des Bundes und der Länder — Zensus 2022.** Census grid content;
  © Statistische Ämter des Bundes und der Länder, 2024. Licence: dl-de/by-2-0.
- **GeoBasis-DE / BKG** — INSPIRE grid geometry and VG250 municipality boundaries
  (© GeoBasis-DE / BKG 2023, dl-de/by-2-0).
- **BBSR** — RegioStaR regional typology (Referenz Gebietsstand 31.12.2022).
- **infas / DLR / IVT / infas 360** — MiD 2023 (Mobilität in Deutschland), the household
  travel survey that motivates the control selection.

---

## ⚖️ License

GPL-3.0-or-later — see [`LICENSE`](LICENSE).
