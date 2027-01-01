# Earlier attempts

This repository holds the production version, CleanCensus 2022. What was tried before is listed here with its result and the
place of its files. All of them are in the history at commit [`aebbd31`](https://github.com/TUBS-IVS/cleancensus/tree/aebbd31), the
merge of the release. To read or run them again:

```bash
git worktree add ../cleancensus-earlier aebbd31
cd ../cleancensus-earlier
uv sync --locked
```

## Versions of the national grids

| Version | What was different | Why it was replaced | Profiles at `aebbd31` |
|---|---|---|---|
| v8 | Fit and regression, no household step | Not replaced: the base grids, first of the two production runs | `config_base_grids.toml` |
| v8.1, v9 | First household step. Residents of homes counted as room for households | It emptied published size classes | `superseded/config_v81.toml`, then `superseded/config_v9.toml` |
| v8.2, v10 | Homes excluded and published counts kept, but the step went the whole way | It missed three of ten conditions in the [test with a synthetic population](../README.md#does-it-work-in-a-synthetic-population) | `superseded/config_v82.toml`, then `superseded/config_v10.toml` |
| v11 | Number of the rejected variants between v10 and the release | [Design note](superpowers/specs/2026-12-31-cleancensus-2022-design.md) (in German) | – |

The 100 m file of v10 has 10,940,329,803 bytes and the SHA-256 digest
`5ede0f3a80d434f4b4913b6941bc31fd73e66c57350e9aa64a4653574ead6536`. The working name of CleanCensus 2022 was v12. Versions up to v7
are described in the [changelog](../CHANGELOG.md).

## Placing whole households in the cells

In December 2026, several methods were tested that place whole survey households in the 100 m cells of the city of Braunschweig
(5,132 cells). The table shows the joint error for 20 classes of age and sex and six household sizes in percent. The households come
from the travel survey MiD or from the public synthetic population SynPop-DE.

| Variant | Idea | MiD | SynPop-DE |
|---|---|---:|---:|
| A | Archived selection of PopulationSim | 22.65 | – |
| B | Exchange of whole households within a square kilometer, free or with fixed groups of employment per cell | 18.27 / 18.25 | – |
| C, C+ | Stock of the district weighted for each cell, C+ with a joint fit of households and ages | – | 22.29 / 23.25 |
| D | New targets for PopulationSim, then a free or a protected exchange | 19.16 / 19.03 | – |
| E | Iterative weights per source, from the city over 1 km to 100 m | 18.06 | 18.19 |
| F | Exchange of single households and pairs that protects the residents of a cell | 17.70 | 17.80 |
| G, H | Integer targets and a joint assignment per pair of cells, H learns which pairs to choose | 17.61 / 17.60 | 17.74 / 17.72 |
| H+ | Chains of exchanges in larger groups of cells | 16.38 | 16.44 |
| M | Graph attention chooses the groups of H+, without a stable advantage over random groups | 16.33 | 16.45 |
| N | Members without a job are assigned again and again, which changes the ages or sexes in 13.5 % of the MiD households | 13.72 | 13.93 |
| O | Complete travel diaries are linked to the households and weighted | – | – |

I to L were proposed but not computed. None of these variants became part of the method: the lowest error needs households that no
longer exist as such in the survey, and all figures measure the fit to given totals, not real homes. CleanCensus provides the tables,
and PopulationSim places the households in [eqasim-bs](https://github.com/TUBS-IVS/eqasim-bs). Two other results of the pilot are
part of the method today: [topics with two levels](METHOD.md#two-level-topics) and
[household tables that share their groups](METHOD.md#shared-household-groups).

A second test replayed three of 60 areas of PopulationSim with differently rounded targets. Largely unrounded targets lowered the
error against 38 census targets from 32.47 to 30.60 %.

Files at `aebbd31`, the reports are in German: `docs/CLEANCENSUS_2026-12-21.md` (overview), `docs/JOINT_PILOT_REPORT.md` (A to C),
`docs/VARIANT_*.md` (D to O), `docs/UEBERGABE_CLEANCENSUS_IPF_POPSIM.md` (rounding), `tools/variant_*.py`, `tools/joint_pilot.py`,
`tools/synpop_pilot.py`, `tools/mid_exchange.py`, `tools/bs_*.py` and `docs/results/braunschweig/`. The survey records are not part
of the repository.

## Notebooks, reports and plans

| What | Files at `aebbd31` |
|---|---|
| Notebooks by F. Petre, from which the stages for totals, ages, sexes and base topics were ported | `notebooks_archive/` |
| Acceptance reports of the ported stages (June 2026) | `docs/AGES_GATE_REPORT.md`, `docs/GENDER_GATE_REPORT.md` |
| Plans and notes of finished changes | `docs/superpowers/` |
| Profiles for other selections of topics | `config_tier1_2.toml`, `config_e2e.toml` |
