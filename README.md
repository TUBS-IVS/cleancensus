<p align="center">
  <picture>
    <source media="(max-width: 600px)" srcset="docs/assets/readme/hero-phone.svg">
    <img src="docs/assets/readme/hero.svg" width="100%" alt="CleanCensus 2022, harmonized census grids for Germany. Animated view of Germany from the south with one column per square of 10 km. It runs through four tables that our transport model uses. The blue part of a column shows what the 100 m cells publish, and the orange part shows what the harmonization restores: 2.9 million residents by age, 2.7 million households by size, 2.4 million buildings by type and 7.9 million dwellings by floor area.">
  </picture>
</p>

<h3 align="center">The census grid of Germany, with numbers that fit together.</h3>

<p align="center">
  <a href="#problem"><kbd>&nbsp;Problem&nbsp;</kbd></a>&nbsp;
  <a href="#method"><kbd>&nbsp;Method&nbsp;</kbd></a>&nbsp;
  <a href="#result"><kbd>&nbsp;Result&nbsp;</kbd></a>&nbsp;
  <a href="#annual-estimates"><kbd>&nbsp;On to 2025 · optional&nbsp;</kbd></a>&nbsp;
  <a href="#in-use"><kbd>&nbsp;In a model&nbsp;</kbd></a>&nbsp;
  <a href="#use-it"><kbd>&nbsp;Use it&nbsp;</kbd></a>&nbsp;
  <a href="#learn-more"><kbd>&nbsp;Learn more&nbsp;</kbd></a>&nbsp;
  <a href="#citation"><kbd>&nbsp;Cite&nbsp;</kbd></a>
</p>

<p align="center">
  <a href="https://doi.org/10.1016/j.procs.2026.04.122"><img src="https://img.shields.io/badge/paper-10.1016%2Fj.procs.2026.04.122-orange" alt="Paper: 10.1016/j.procs.2026.04.122"></a>
  <a href="pyproject.toml"><img src="https://img.shields.io/badge/python-3.13%2B-blue" alt="Python 3.13 or newer"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-GPL--3.0-blue" alt="License: GPL-3.0"></a>
  <a href="docs/USAGE.md#licenses-of-the-data"><img src="https://img.shields.io/badge/data%20license-dl--de%2Fby--2--0-blue" alt="License of the census data: dl-de/by-2-0"></a>
  <a href="https://github.com/TUBS-IVS/eqasim-bs"><img src="https://img.shields.io/badge/used%20by-eqasim--bs-ffab3d" alt="Used by the transport model eqasim-bs"></a>
</p>

The German census of 2022 tells for every inhabited square of 100 m how many people, households, buildings and dwellings there are.
To protect single persons, it leaves out small numbers and shifts many others a little. Its tables therefore contradict each other.

**CleanCensus 2022** makes one grid from them, for maps, models and synthetic populations. It has 3,148,482 cells of 100 m and 212,758 squares of
1 km with twelve topics from household size to heating fuel, and also single ages, owners and renters, and vacant homes. The software can harmonize
ten [more topics](docs/HOW_IT_WORKS.md#topics). The sums agree. Cells whose households need over five people more than live there fall from 502,543 to
31,258, counted where the census publishes both.

If you need a later year, an optional second part carries the grid on to the end of 2025, with an AI model that has learned how many people
live in which house.

> [!IMPORTANT]
> The census describes 15 May 2022. The numbers of a cell are estimates. They are made for models and for areas of several cells, not
> for statements about a single small cell.

<a id="problem"></a>

## The problem: tables that cannot both be true

Two tables describe the same cell. One lists households that need at least 15 people. The other one counts 14 residents.

<p align="center">
  <picture>
    <source media="(max-width: 600px)" srcset="docs/assets/readme/household-bound-phone.svg">
    <img src="docs/assets/readme/household-bound.svg" width="100%" alt="Illustrative cell with three two-person and three three-person households. The 15 people they need exceed the 14 residents listed.">
  </picture>
</p>

In **502,543 cells** of Germany, the gap is larger than five residents. Other numbers are not there at all: the census never shows a 1 or a 2,
and it drops categories with few cases. The square kilometer below lies in Braunschweig and has 165 buildings with 3 to 6 dwellings. Its cells
show 133 of them.

<p align="center">
  <picture>
    <source media="(max-width: 600px)" srcset="docs/assets/readme/square-phone.svg">
    <img src="docs/assets/readme/square.svg" width="100%" alt="Two grids with the 100 m cells of one square kilometer. The published cells add up to 133 buildings, whereas the published square contains 165. The harmonized cells add up to 166.1 buildings, which equals the harmonized square; restored cells are marked in orange.">
  </picture>
</p>

In the same way, 7.9 of the 41.8 million dwellings in Germany are missing in the cells of the table by floor area. The statistical offices do
this [on purpose](https://www.destatis.de/DE/Themen/Gesellschaft-Umwelt/Bevoelkerung/Zensus2022/Datenbank/geheimhaltung-cell-key-methode.html),
and for good reason. But whoever builds a model on these tables has to decide which one to believe.

<a id="method"></a>

## The method: let the tables correct each other

All tables of a cell describe the same people. What one of them hides or distorts, the others reveal. Follow one square kilometer on its way:

<p align="center">
  <picture>
    <source media="(max-width: 600px)" srcset="docs/assets/readme/journey-phone.svg">
    <img src="docs/assets/readme/journey.svg" width="100%" alt="Animated journey of one square kilometer with 100 cells through ten stops. 1: the published cells have gaps and shifted numbers. 2: 132 numbers per cell and 231 regressions correct the noise. 3: hidden households, buildings, owners and vacant homes are estimated. 4: the sums of the squares come down on the cells until both agree. 5: cells trade household sizes. The first finish is CleanCensus 2022 with 3,148,482 cells. The dashed rest is optional. 6: an AI model reads the map and gives every house its residents. 7: the years pass, people move and a new quarter is built. 8: official counts set the totals. The second finish is the end of 2025.">
  </picture>
  <br><sub>One square kilometer on its way through the method. Cells and houses are invented, the large numbers are real.</sub>
</p>

1. **Published tables.** The tables of the 10 km squares are the most complete ones. They set the totals, the 100 m cells have the gaps.
2. **Correct the noise.** 231 regressions have learned from the census how the 132 numbers of a cell belong together. They correct its ages
   and households.
3. **Estimate what is hidden.** Residents tell how many households are missing, dwellings reveal the buildings that are not shown.
4. **Fit from coarse to fine.** Iterative proportional fitting brings the 1 km squares in line with the 10 km squares, then the cells with
   their square.
5. **Fine-tune and check.** A second age table corrects the ages, cells trade household sizes, and a check ends the run.

Steps 6 to 8 are optional and lead [on to 2025](#annual-estimates).

### Step 2 up close

This cell has 91 residents. The census publishes 7 of them under 10 years. Its other tables speak for more, and the estimate is 9.4. The
circle shows all 132 numbers, and the light shows which of them speak the loudest.

<p align="center">
  <picture>
    <source media="(max-width: 600px)" srcset="docs/assets/readme/regression-phone.svg">
    <img src="docs/assets/readme/regression.svg" width="100%" alt="Animated circle with the 132 census numbers of a cell with 91 residents, grouped by ages, status and origin, households, families, buildings, dwellings and averages. For each of 21 ages and households, light runs from the numbers with the strongest influence to the center and on to a list with the published number and the estimate, for example 7 and 9.4 residents under 10 years.">
  </picture>
</p>

Every other step has an animation of its own in [How it works](docs/HOW_IT_WORKS.md). The [method description](docs/METHOD.md) holds the
equations.

<a id="result"></a>
<a id="national-release"></a>
<a id="national-results"></a>

## The result: one grid that adds up

<p align="center">
  <picture>
    <source media="(max-width: 600px)" srcset="docs/assets/readme/contradictions-phone.svg">
    <img src="docs/assets/readme/contradictions.svg" width="100%" alt="Animated map of Germany with one light per square of 10 km. The area of a light grows with the number of cells whose households need over five residents more than the cell has. As published, these are 502,543 of 2,533,099 cells, with the brightest lights in the large cities. A line moves from west to east, and behind it 31,258 cells are left.">
  </picture>
  <br><sub>Cells whose households need over five residents more than live there, published and harmonized.</sub>
</p>

<a id="corrected-values"></a>

| | Published | CleanCensus 2022 |
|---|---:|---:|
| Households in Germany by size, by family type and by senior status | 37.55, 37.95 and 38.79 million | 40.23 million in all three tables |
| Cells short by more than five residents | 502,543 | 31,258 |
| Dwellings in the cells of the table by floor area | 33.9 million | 41.8 million |

The gaps are compared in the 2,533,099 cells with published residents and households. In the whole grid, 39,033 cells are short by more than five
([details](docs/RESULTS.md#can-the-listed-households-fit-in-the-cell)).

### Is it also right?

Sums that agree prove little, because the method forces them to. Two other checks say more.

**The mean age.** The census publishes it for almost every cell, and no step uses it. With the regression, the ages come closer to it. The error
falls from 2.41 to 1.64 years on average, and it falls in each of the 400 districts.

<p align="center">
  <picture>
    <source media="(max-width: 600px)" srcset="docs/assets/readme/mean-age-phone.svg">
    <img src="docs/assets/readme/mean-age.svg" width="100%" alt="Animated distribution of the residents of Germany by the error of the mean age in their cell, with one light per 100,000 residents. With the regression, the lights move from both sides toward the exact value, and the average error decreases from 2.41 to 1.64 years.">
  </picture>
</p>

**A synthetic population.** We built the 1.1 million people of Greater Braunschweig twice, from the grids before and after the final steps. Ten
conditions had been written down before the run, and all of them hold. The residents per cell come 12.4 % closer to the census.

<p align="center">
  <picture>
    <source media="(max-width: 600px)" srcset="docs/assets/readme/population-phone.svg">
    <img src="docs/assets/readme/population.svg" width="100%" alt="Animated list of ten conditions that were fixed before the run and are ticked off one after another. Three bars show the error against the census: residents per cell from 86,477 to 75,781 persons, 12.4 % less, persons per household from 4.16 to 3.61 %, 13.3 % less, and the mean age of a cell from 2.51 to 2.46 years, 1.7 % less.">
  </picture>
</p>

[All checks](docs/RESULTS.md#checks) also cover the 16 federal states, the registers of two cities and the official statistics.

### What it looks like

![Two maps of Germany in squares of 1 km: residents, and the share of households that own their home](docs/assets/hero_grids.png)

<p align="center"><sub>Residents and share of households that own their home, both per square of 1 km. <a href="docs/RESULTS.md#maps-of-the-output">More maps</a></sub></p>

### What it cannot do

- **Single cells.** Their true numbers are unknown, and several distributions can fit the same published totals.
- **Every contradiction.** In 88 % of the cells that are left, the households of the whole square kilometer need more residents than it has. No
  shift between its cells can close such a gap.
- **Small gaps.** Up to 1.4 missing residents can be census noise, so the method accepts them. In the same comparison, cells short by more than
  one resident even become more, 933,368 instead of 871,793 ([all thresholds](docs/RESULTS.md#can-the-listed-households-fit-in-the-cell)).
- **Small homes.** Care homes and dormitories with fewer than 6 residents stay invisible in cells that also have households.

[All limits](docs/RESULTS.md#limits)

<a id="annual-estimates"></a>

## Optional: on to 2025 with an AI model

A census is a snapshot. For a later year, official statistics tell how many people of which age live in a municipality, but not where in it. This
is the task of the AI model. Our example is Greater Braunschweig with 113 municipalities on 31 December 2025.

**It learns one number per house.** The census only knows the sum of a cell. A neural network looks at the size, floors, kind and surroundings of
each house and guesses its residents. The difference between the sum of its guesses and the census is its teacher, for 31.7 million buildings.

<p align="center">
  <picture>
    <source media="(max-width: 600px)" srcset="docs/assets/readme/annual-houses-phone.svg">
    <img src="docs/assets/readme/annual-houses.svg" width="100%" alt="An invented cell with five homes, garages and a shed. A light passes over it and every home gets a number of residents, garages and the shed get zero. The sum of 35 is compared with 36 in the census, and the difference returns to every home.">
  </picture>
</p>

**It is tested where it has never been.** In five rounds, a fifth of Germany is kept away from the network. There, the error per square kilometer
falls from 19.0 to 13.1 percent of the residents. The first number belongs to the earlier model, which estimated whole cells instead of houses.

<p align="center">
  <picture>
    <source media="(max-width: 600px)" srcset="docs/assets/readme/annual-tested-phone.svg">
    <img src="docs/assets/readme/annual-tested.svg" width="100%" alt="Map of Germany in blocks of 10 km. In five rounds, a different random fifth lights up as test area. Bars show the error per square kilometre for seven kinds of places. It falls everywhere, in Germany from 19.0 to 13.1 percent of the residents. A small grey area in the Harz has no map data.">
  </picture>
</p>

**People move.** If everybody only grew older, the students of 2022 would still sit in their rooms at the age of 25. In the estimate, others of the
same age take their place. How often this happens was learned from the registers of three towns up to the end of 2024.

<p align="center">
  <picture>
    <source media="(max-width: 600px)" srcset="docs/assets/readme/annual-students-phone.svg">
    <img src="docs/assets/readme/annual-students.svg" width="100%" alt="Share of residents aged 18 to 24 in six districts of Braunschweig. In Altes Hochschulviertel it is 19.6 percent in the census, 10.0 if everybody only grows older, and 17.9 with people who move. The register has 19.2. A curve shows how many of every age were replaced since the census, everybody between 19 and 27 and 18 percent of all others.">
  </picture>
</p>

**It is held against registers.** Registers show how many people lived in 170 districts at the end of 2025. If every district had kept its share of
the census, the change since 2022 would be wrong by 60.6 residents on average. The estimate is wrong by 34.5. This gain comes from the registers up to
2024, which it knows: carried on unchanged, they do as well (31.5). What the estimate adds are the cells, ages and households inside the districts,
and the 106 municipalities without such registers. The districts are no new blind test, since earlier experiments had used them
([all results](docs/regional-estimates.md#greater-braunschweig-2025-for-eqasim)).

<p align="center">
  <picture>
    <source media="(max-width: 600px)" srcset="docs/assets/readme/annual-districts-phone.svg">
    <img src="docs/assets/readme/annual-districts.svg" width="100%" alt="One dot per district with the change in the register and the estimated change. Without an estimate, all dots lie on the line of no change. With it, they move towards the diagonal of an exact result, and the average error falls from 60.6 to 34.5 residents. The registers of 2024 carried on unchanged reach 31.5.">
  </picture>
</p>

**1,133,421 residents · 560,167 estimated private households · 617,926 dwellings.** Another region needs its own inputs.
[How new homes are told from old ones, all results and the weak points](docs/regional-estimates.md)

<a id="in-use"></a>

## What a model makes of it

The transport model [eqasim-bs](https://github.com/TUBS-IVS/eqasim-bs) turns both grids into people. For every cell, PopulationSim picks households of
a travel survey that fit its residents.

<p align="center">
  <a href="https://github.com/TUBS-IVS/eqasim-bs#how-it-works"><picture>
    <source media="(max-width: 600px)" srcset="https://raw.githubusercontent.com/TUBS-IVS/eqasim-bs/main/docs/assets/readme/census-phone.svg">
    <img src="https://raw.githubusercontent.com/TUBS-IVS/eqasim-bs/main/docs/assets/readme/census.svg" width="100%" alt="Four maps of Braunschweig above each other, connected by rising light: the published census, the grid harmonized with cleancensus, the estimate for the end of 2025 with the neural network below it, and the residents of the synthetic population as columns. New quarters such as Rautheim stand out on the third map and again in the population.">
  </picture></a>
  <br><sub>The center and the east of Braunschweig, from the published census to the synthetic population. Figure of eqasim-bs.</sub>
</p>

Every person then gets a home and a plan for the day, and whoever goes to work or to class that day also a place for it. One weekday of all of them
is simulated. For the end of 2025, the households and their homes are finished. Workplaces, schools, cars, daily plans and the weekday are still to come
([how it continues](https://github.com/TUBS-IVS/eqasim-bs/blob/main/docs/HOW_IT_WORKS.md#the-year-2025)).
Four repositories share the work:

<p align="center">
  <a href="https://github.com/TUBS-IVS/cleancensus"><picture><source media="(max-width: 600px)" srcset="https://raw.githubusercontent.com/TUBS-IVS/eqasim-bs/main/docs/assets/readme/card-repo-cleancensus-phone.svg"><img src="https://raw.githubusercontent.com/TUBS-IVS/eqasim-bs/main/docs/assets/readme/card-repo-cleancensus.svg" alt="cleancensus: census cells that agree, and where people live in 2025."></picture></a>
  <a href="https://github.com/TUBS-IVS/populationsim"><picture><source media="(max-width: 600px)" srcset="https://raw.githubusercontent.com/TUBS-IVS/eqasim-bs/main/docs/assets/readme/card-repo-populationsim-phone.svg"><img src="https://raw.githubusercontent.com/TUBS-IVS/eqasim-bs/main/docs/assets/readme/card-repo-populationsim.svg" alt="PopulationSim: survey households that fit the residents of a cell."></picture></a>
  <a href="https://github.com/TUBS-IVS/eqasim-bs"><picture><source media="(max-width: 600px)" srcset="https://raw.githubusercontent.com/TUBS-IVS/eqasim-bs/main/docs/assets/readme/card-repo-eqasim-bs-phone.svg"><img src="https://raw.githubusercontent.com/TUBS-IVS/eqasim-bs/main/docs/assets/readme/card-repo-eqasim-bs.svg" alt="eqasim-bs: homes, workplaces, cars and plans of all residents."></picture></a>
  <a href="https://github.com/TUBS-IVS/eqasim-java-bs"><picture><source media="(max-width: 600px)" srcset="https://raw.githubusercontent.com/TUBS-IVS/eqasim-bs/main/docs/assets/readme/card-repo-eqasim-java-bs-phone.svg"><img src="https://raw.githubusercontent.com/TUBS-IVS/eqasim-bs/main/docs/assets/readme/card-repo-eqasim-java-bs.svg" alt="eqasim-java-bs: weekday of the region, simulated with MATSim."></picture></a>
</p>

<a id="use-it"></a>
<a id="quick-start"></a>

## Use it

**Build CleanCensus 2022.** The finished files have 13 GB and are not hosted online, so you build them yourself. You need
[uv](https://docs.astral.sh/uv/getting-started/installation/), 1.5 GB of downloads and about 35 GB for intermediate files. All input data are open.
One table has to be [exported by hand](docs/USAGE.md#getting-the-data) and put into `data/raw/genesis/`.

```bash
git clone https://github.com/TUBS-IVS/cleancensus.git && cd cleancensus
uv sync                                    # Python 3.13 and all packages
bash tools/download_raw_data.sh            # census, boundaries, RegioStaR
uv run python tools/verify_raw_data.py     # is everything there?

uv run cleancensus --config config_base_grids.toml         # steps 1 to 4
uv run cleancensus --config config_cleancensus_2022.toml   # step 5
```

On a server with 64 cores, the first run takes about two hours and the second one 47 minutes ([details](docs/USAGE.md#run-time-and-memory)).

**Read it.** The cells are one Parquet file with 579 columns, from single ages to heating fuel ([all columns](docs/DATA.md#produced-columns)).

```python
import pandas as pd

file = "data/outputs/cleancensus_2022_100m.parquet"
municipality = "RegionalSchlüssel_ARS"
residents = "POP_TOTAL_100m_adj"
households = "Insgesamt_Haushalte_Groesse_des_privaten_Haushalts_100m-Gitter_adj"
owners = "EigentuemerHH_Tenure_100m-Gitter"

cells = pd.read_parquet(file, columns=[municipality, residents, households, owners])
city = cells[cells[municipality] == "031010000000"]  # Braunschweig
print(city[[residents, households, owners]].sum().round())
# 252,820 residents and 136,598 households, 40,877 of them own their home
```

**Carry it on to 2025.** `uv run python -m cleancensus.estimation.greater_braunschweig INPUTS OUT` computes the example in four minutes. The 29
input tables are available on request ([details](docs/regional-estimates.md#greater-braunschweig-2025-for-eqasim)).

<a id="learn-more"></a>

## Learn more

| Page | What it holds |
|---|---|
| [How it works](docs/HOW_IT_WORKS.md) | Every step of the method with its own animation |
| [Results and checks](docs/RESULTS.md) | All comparisons, maps and limits |
| [Annual estimates](docs/regional-estimates.md) | The way to 2025, the AI model and its test, what another region needs |
| [Build and use the grids](docs/USAGE.md) | Runs, files, raw data, municipal tables, layout of the repository |
| [Method](docs/METHOD.md) · [Data](docs/DATA.md) · [Configuration](docs/CONFIG.md) | Equations, columns and every setting |
| [Releases](docs/RELEASES.md) · [Changelog](CHANGELOG.md) · [Earlier attempts](docs/EARLIER_ATTEMPTS.md) | File digests, history, and what was tried and dropped |
| [Figures](tools/readme_figures/README.md) | How the figures of this page are drawn and where each number comes from |

<a id="citation"></a>

## Cite and thanks

> Petre, F., Bienzeisler, L., & Friedrich, B. (2026). A Framework for Harmonizing and Enriching Multi-Scale Census Grids:
> Application to Germany's 2022 Census Data. *Procedia Computer Science*, 280, 965–970.
> [doi:10.1016/j.procs.2026.04.122](https://doi.org/10.1016/j.procs.2026.04.122) ([open access](https://www.sciencedirect.com/science/article/pii/S187705092601135X))

<details>
<summary><b>BibTeX</b></summary>
<br>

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

This project builds on open data. We thank **Jonas Lieth** for [z22data](https://github.com/JsLth/z22data) and
[z22](https://github.com/JsLth/z22), from which the grid tables are obtained, and for the quick correction of both reported errors. Further
data originate from the Statistische Ämter des Bundes und der Länder (census 2022), GeoBasis-DE / BKG (grid and municipal boundaries), the
BBSR (RegioStaR) and, for the annual estimate, © OpenStreetMap contributors. The selection of the topics is motivated by the household travel
survey Mobilität in Deutschland (MiD) 2023 of infas, DLR, IVT and infas 360. We are also grateful to
[**Moritz Vocht**](https://github.com/vochtm), whose [pull request](https://github.com/TUBS-IVS/cleancensus/pull/5) sped up the national fit and
added tools to download and check the raw data.

Questions, ideas and pull requests are always welcome. The software is licensed under the GPL-3.0 or later ([`LICENSE`](LICENSE)), the census
data have [their own license](docs/USAGE.md#licenses-of-the-data).
