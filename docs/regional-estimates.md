# A regional estimate for 31 December

The national census run stays at 15 May 2022. For the [annual estimate](RELEASES.md#annual-estimates),
prepare the harmonized grid, the statutory municipal changes through the target date, the municipal
population by age and sex, household membership rates and annual dwelling stocks. The national
`--region de --controls-only` command checks the official controls. The grid workflow currently
prepares Greater Braunschweig. A new region needs its own geographic extract and dated observations.

## The estimate in pictures

**How does a census grid become a year-end estimate?** Start with the people and homes in each 100 m cell on
15 May 2022. Official statistics tell us how many people live in each municipality at the end of the target
year and how the population breaks down by age and sex. We estimate where people live within the municipality
and how they form households.

Greater Braunschweig is our example for 31 December 2025. The census files stay unchanged. Local records
help us check the estimate in parts of the region. The model cannot identify who lives in a particular house.

### How the grid moves forward

<p align="center">
  <picture>
    <source media="(max-width: 600px)" srcset="assets/readme/annual-method-phone.svg">
    <img src="assets/readme/annual-method.svg" width="100%" alt="A separate year-end estimate combines the original census grid, municipal totals, building records and optional district counts.">
  </picture>
</p>

1. **Start with the census.** Match residents, ages, households and dwellings to the municipal boundaries
   of the target year. Account for mergers and check cells that straddle a boundary.
2. **Update the totals.** Move age groups forward together. Match the official counts by municipality,
   age and sex and update the dwelling stock.
3. **Estimate where people live.** Existing homes, new construction and changes in residential space
   help distribute the totals across cells. A newly mapped building may have been there for years.
4. **Update households.** Keep the local census pattern. Apply the *change* in national household
   membership by age since 2022. Separate residents of communal accommodation and check that private
   households fit the available dwellings.
5. **Use local evidence where available.** Earlier district counts can refine the distribution within a
   municipality. Its official total stays fixed.
6. **Check the result.** Add the cells back up and test whether the household sizes fit the population.
   Compare districts with records for the target year that were kept out of the calculation.

### How houses guide the estimate

**A network gives every house its residents.** It looks at the footprint, floors, kind and address of a house and at what surrounds
it. The census publishes only the sum of a 100 m cell. During the training, the houses of a cell are added up, and the difference
to the census goes back to each of them.

<p align="center">
  <picture>
    <source media="(max-width: 600px)" srcset="assets/readme/annual-houses-phone.svg">
    <img src="assets/readme/annual-houses.svg" width="100%" alt="An invented cell with five homes, garages and a shed. A light passes over it and every home gets a number of residents, garages and the shed get zero. The sum of 35 is compared with 36 in the census, and the difference returns to every home.">
  </picture>
  <br><b>Figure 1.</b> What the network learns from one cell.
</p>

**It is tested where it has never been.** Germany is cut into blocks of 10 km. In each of five rounds, a random fifth of the blocks is
estimated by a network that has not seen them. Every kind of place has its share in every round, and Greater Braunschweig takes part
like any other region. Per square kilometre, the error falls from 19.0 to 13.1 percent of the residents, in Greater Braunschweig
from 15.5 to 12.0 percent. Residents of cells in which the map shows no building count as errors.

<p align="center">
  <picture>
    <source media="(max-width: 600px)" srcset="assets/readme/annual-tested-phone.svg">
    <img src="assets/readme/annual-tested.svg" width="100%" alt="Map of Germany in blocks of 10 km. In five rounds, a different random fifth lights up as test area. Bars show the error per square kilometre for seven kinds of places. It falls everywhere, in Germany from 19.0 to 13.1 percent of the residents. A small grey area in the Harz has no map data.">
  </picture>
  <br><b>Figure 2.</b> Five rounds of the test and the error by kind of place. Before: one number per cell.
</p>

**Not every new outline is a new house.** The estimate compares the map at the start of 2023 with the map at the start of 2026. Many
outlines are drawn anew or belong to old houses that somebody added late. The census tells them apart: where it had counted far more
people than the older map explains, the houses were already there.

<p align="center">
  <picture>
    <source media="(max-width: 600px)" srcset="assets/readme/annual-late-phone.svg">
    <img src="assets/readme/annual-late.svg" width="100%" alt="Two quarters with many new outlines. In Fallersleben, the census counted 316 residents, while the homes on the map of 2023 explain 102 and those on the map of 2026 471. In Rautheim, census and older map agree with 550 and 562 residents, and the added homes lead to 1,128.">
  </picture>
  <br><b>Figure 3.</b> Old houses drawn late in Fallersleben and a new quarter in Rautheim.
</p>

New housing finally counts as much as the dwellings completed in each municipality, and lost housing at most as much as the official
losses. The map decides where. [Rules, results and weak points](#greater-braunschweig-2025-for-eqasim)

### Greater Braunschweig in 2025

<p align="center">
  <picture>
    <source media="(max-width: 600px)" srcset="assets/readme/annual-change-phone.svg">
    <img src="assets/readme/annual-change.svg" width="100%" alt="Map of Greater Braunschweig in squares of 1 km. First the residents of 2022, then 354 squares that gain and 609 squares that lose four or more residents until the end of 2025. Beside it, the municipalities with the largest official change, from Wolfsburg with +2,668 to Braunlage with −349.">
  </picture>
  <br><b>Figure 4.</b> Change of the residents per square kilometre between the census and the end of 2025.
</p>

The total of each of the 113 municipalities is official. Within five of them, the change of the districts between 2022 and 2024 is applied to
the census distribution. Two others use the district shares of 2024 directly. People grow older, move and are replaced by others of their
age, and the ages match the official counts of every municipality.

<p align="center">
  <picture>
    <source media="(max-width: 600px)" srcset="assets/readme/annual-ages-phone.svg">
    <img src="assets/readme/annual-ages.svg" width="100%" alt="Age pyramid of the residents of private households, moving from May 2022 to the end of 2025. From 65 years on there are 258,868 instead of 249,462 residents.">
  </picture>
  <br><b>Figure 5.</b> Residents of private households by age and sex at both dates.
</p>

**Students move out, students move in.** If everybody stayed in place, the students of 2022 would sit in their rooms at the age of 25, and
the grown-up children of the suburbs would be the next students. The estimate lets people move and puts others of their age in their
place. How many of each age move was learned from the registers of three towns up to the end of 2024.

<p align="center">
  <picture>
    <source media="(max-width: 600px)" srcset="assets/readme/annual-students-phone.svg">
    <img src="assets/readme/annual-students.svg" width="100%" alt="Share of residents aged 18 to 24 in six districts of Braunschweig. In Altes Hochschulviertel it is 19.6 percent in the census, 10.0 if everybody only grows older, and 17.9 with people who move. The register has 19.2. A curve shows how many of every age were replaced since the census, everybody between 19 and 27 and 18 percent of all others.">
  </picture>
  <br><b>Figure 6.</b> Young residents of six districts, and how much of every age is replaced within three and a half years.
</p>

**1,133,421 residents · 560,167 estimated private households · 617,926 dwellings.**
[Results, coverage and limitations](#greater-braunschweig-2025-for-eqasim)

**Is the change right?** The registers of 170 districts at the end of 2025 took no part in the calculation. If every district kept its share of the
census, the change since 2022 would be wrong by 60.6 residents per district on average. The estimate is wrong by 34.5. This gain comes from the
registers up to 2024, which the estimate knows: carried on unchanged, they are wrong by 31.5, which is no clear difference. What the estimate adds are
the cells, ages and households inside the districts, and the 106 municipalities without such registers. Twice the registers of 2025 spoke against a
variant: new housing in full, and moves that also change the number of residents of a cell.

<p align="center">
  <picture>
    <source media="(max-width: 600px)" srcset="assets/readme/annual-districts-phone.svg">
    <img src="assets/readme/annual-districts.svg" width="100%" alt="One dot per district with the change in the register and the estimated change. Without an estimate, all dots lie on the line of no change. With it, they move towards the diagonal of an exact result, and the average error falls from 60.6 to 34.5 residents. The registers of 2024 carried on unchanged reach 31.5.">
  </picture>
  <br><b>Figure 7.</b> Estimated and registered change of 170 districts in five municipalities.
</p>

## Greater Braunschweig 2025 for eqasim

The regional receipt applies to one private-household input for 31 December 2025.
With `--conservative` the annual command writes a draft that is blocked for
national publication. The standard regional calibration rejects that draft
because it contains modelled geography. The archived export lists only that
blocker. Its conflict status is clear for assignments and unresolved population. Zero unassigned keys and zero
unresolved cells are separate checks. The receipt also identifies the
regional cut of CleanCensus 2022 and one borrowed household profile
(`N3280500E4346800`, 3.14 estimated residents).
The population that eqasim-bs builds from this grid passed the eight rules of its control run up to the home on 1 January 2027
([ADR-0314](https://github.com/TUBS-IVS/eqasim-bs/blob/main/docs/decisions/ADR-0314-the-population-of-2025-is-production-for-the-model-year-2025.md)).
What the model makes of it is shown [in its own documentation](https://github.com/TUBS-IVS/eqasim-bs/blob/main/docs/HOW_IT_WORKS.md#the-year-2025).

**What can be reproduced.** Everything after the input tables. [`inputs.json`](../cleancensus/estimation/greater_braunschweig/inputs.json) lists
the 29 tables with their checksums (190 MB, on request). One command makes the grid in four minutes and checks it, a second one
makes the control without the national trend, and a third one compares both with registers of 2025:

```bash
uv run python -m cleancensus.estimation.greater_braunschweig INPUTS OUT
uv run python -m cleancensus.estimation.greater_braunschweig INPUTS CONTROL --without-trend
uv run python -m cleancensus.estimation.greater_braunschweig.compare OUT REGISTERS.csv CONTROL
```

The building weights among the inputs come from two map extracts and the networks of this repository, and
`cleancensus.estimation.greater_braunschweig.weights` ties them to the official dwellings ([building model](#building-model)). The
[national grids](RELEASES.md#identifying-the-release) supplied the census cells (43,660 cells and 4,202 kilometre squares). The cells are
all children of the 2,410 squares that touch the region. The squares fill a rectangle from 3,171,000 to 3,301,000 m north and 4,321,000 to
4,394,000 m east (EPSG:3035). The older annual command below accepts CleanCensus 2022 and earlier v9 and v10 extracts. Its controls-only
form does not need the grids.

**Household membership.** First, `census_anchor` adjusts the six municipal size counts
to the local census household and private population totals, using the estimated occupancy
for size six and up. It fits the census age and sex membership probabilities to these
totals by iterative proportional fitting. The regional data have support for all six sizes.
Without this step, even a replay at the census date missed household totals by over 1%
in 50 municipalities. The largest absolute discrepancy after fitting was below 0.000001 households.

Next, `membership_trend(..., anchor="change", base_year=2022, year=2025)` multiplies each
probability by the national survey share in 2025 divided by its 2022 share within the
same age group. It normalizes each row and limits growth using the dwelling stock.
The survey groups sizes five and up, so both classes receive the same multiplier. The 2022 shares come from
the edition of the microcensus revised on 19 May 2025. Like the edition of 2025 it is projected to the census of 2022.
The first edition of 2022 had another basis and must not be compared.
This assumes national changes within age groups apply locally. The default `anchor="level"`
retains the earlier survey-level method for reproduction. This regional calibration
uses the dated 2025 survey, so it is retrospective.

**Residents per building.** The input is a retrospective estimate. Two OpenStreetMap extracts of Lower Saxony show the buildings on
1 January 2023, 231 days after the census, and on 1 January 2026, one day after the target date. A small neural network gives every
building its residents ([`buildings.py`](../cleancensus/estimation/buildings.py)). It sees footprint, floors, height, use, kind, number of
flats and address of the building, the buildings of the surrounding cells, land use and address points of the cell, and how densely the
census found the homes of the 10 km block occupied. [How it was trained and tested](#building-model)

**From two maps to new housing.** The estimate needs the difference between the two maps, and most differences are not building work.

1. *A building stays the same while half of its footprint stands.* It keeps its residents in its old cell. Without this rule, 16,361 houses
   that were only drawn anew would count as partly torn down and partly built, and about 4,500 residents would move with the middle of their
   house into another cell. A known home on the ground of a hall or a shed is new, a home that stood on both maps is not.
2. *Time starts at census day.* Where the census found nobody, buildings drawn between 15 May 2022 and the first extract are new.
   OpenStreetMap identifiers grow with time and date them.
3. *Residents counted by the census are not new.* In one cell of Fallersleben the census had 85 residents, while the map of 2023 explains
   12 and the map of 2026 explains 89. Where the census counted more than 1.37 times what the first map explains, houses were missing on
   that map, and only what exceeds 1.37 times the census counts as new. The factor is one plus the average error per cell. The rule
   takes out 30 percent of the apparent growth.
4. *New housing follows the completions.* Each of the 8,866 dwellings completed since the census stands for 2.12 residents, the average in
   census cells with buildings mostly from 2020 on. The map decides where they live. New homes get at most 1.5 times what the network
   expects. In nine out of ten places in Germany, the census found no more than that. By the completions, new housing would hold
   18,795 residents, and the estimate places 15,384. The homes of the others are not on the map, so they stay spread over their
   municipality.
5. *Lost housing follows the statistics.* It counts at most at the national rate of 2022 (16,500 dwellings,
   [Destatis](https://www.destatis.de/DE/Presse/Pressemitteilungen/2023/09/PD23_N050_311.html)) or the decline of the municipal stock,
   whichever is larger.
6. *Empty cells need buildings of their own.* A cell without census residents gets at least half a resident of new housing or stays empty.
   Where the completions are too few for all new cells, the smallest gives way first. 579 cells were added this way. Five cells of the census
   stay empty although the map shows new homes there. The census lists them without residents, households and dwellings, so they have no
   household profile. About 11 residents stay spread over their municipalities instead. The manifest of a run counts them.

**Market adjustment.** Change the age-based distribution within a municipality by mixing it with the
housing-adjusted distribution. For each age group the blend is `(1 − m) × age + m × housing`.
Population growth is `g = N2025 / N2022 − 1`. Divide completed dwellings in new residential buildings
in 2023–25 by occupied census dwellings to obtain `b`. The reusable vacancy share `v` divides
potentially available dwellings by the sum of those and occupied dwellings. The potential is limited by
the recorded empty stock, vacancy rate and market-active share. The assumed weight is
`m = min(1, (max(g, 0) + b) / (v + max(−g, 0)))`. A zero denominator gives 1.
For the city of Braunschweig, growth of −0.151%, 1,704 completions per 134,901 occupied dwellings
and 1.380% reusable vacancy give about 82.5% for the housing-adjusted distribution before local fitting.
This is a model assumption. It does not measure the percentage of people who moved. The factor also
thins out new housing in towns with many vacant dwellings, in Salzgitter to about a fifth. Placing new housing
in full was tested and rejected: the change in 170 districts would fit worse, by 3.6 residents on average
(95% interval 0.6 to 7.4). Learning the weight from the registers of 2022 to 2024 did not beat it either, in
none of three forms. In a town they had not seen, their error was 42.1 to 46.9 residents per district, with the formula 41.2.

**Ages.** The residents of a cell do not only grow older. Students move out, and other students take their rooms. If everybody stayed, the
share of residents aged 18 to 24 in the Altes Hochschulviertel of Braunschweig would fall from 19.6 percent in the census to 10.0, while
the register has 19.2. Of each age, only the part that has stayed is therefore spread like the residents who have grown older. The rest lives
where people of this age lived in the census ([`ages.py`](../cleancensus/estimation/ages.py)). Three numbers say how many have stayed.
Between the ages of 18 and 28, every place is taken by others of the same age. At all other ages, 5.5 percent are replaced per
year, so 82 percent have stayed at the end of 2025. The number of residents of every cell stays as it is, and so do the official ages of
every municipality.

The three numbers come from the registers of Braunschweig, Salzgitter and Wolfsburg up to the end of 2024
([`learn_moves.py`](../tools/learn_moves.py)). One rate for everybody, separate rates for three or seven age groups and a peak for young adults in
three variants were tried as well. This form had the smallest error in a town it had not seen. Compared with residents who
only grow older, the error per district and age group falls from 21.4 to 17.6 residents in Braunschweig and from 13.3 to 12.6 in
Wolfsburg. In Salzgitter it stays at 8.0. The form was added last, when the peak turned out to be a box, and was judged by the same three
towns. Its gain is therefore somewhat optimistic. Two kinds of census cells only grow older: 204 cells with 915 residents whose census ages are
noise, with more minors than adults and fewer adults than households, and 65 cells with 508 residents that are not part of the building
weights.

The same three towns publish their residents by district and age. What the registers have shown up to the end of 2024 beyond this
model is added, in Salzgitter and Wolfsburg as the change since the end of 2022, in Braunschweig as the level, since its table of 2022 was
not at hand. Tried first on the year from 2023 to 2024, this lowered the error from 17.9 to 9.7 residents in Braunschweig, from 14.9 to 10.3 in
Wolfsburg and from 8.5 to 6.6 in Salzgitter. In the other 110 municipalities, the three numbers are all there is, and no register checks them.

| Ages at the end of 2025 against the registers, which are no input | Ages of the census kept | Grown older in place | Estimate |
| --- | ---: | ---: | ---: |
| Braunschweig, 69 districts and ten age groups, shares in percentage points | 0.85 | 0.83 | 0.36 |
| Wolfsburg, 41 districts and six age groups, change since 2022 in residents | 29.4 | 23.1 | 13.8 |
| Salzgitter, 29 districts and five age groups, change since 2022 in residents | 16.1 | 12.5 | 8.5 |

The shares of Braunschweig are those of the grid and of the register as they are. In Wolfsburg and Salzgitter, the residents of an age group
are first set to the same total of the town in the grids and the registers of both dates. These rows therefore say where people of an age
live, not how many there are.

Two further ideas did not pass. Letting the moves also change the number of residents per cell made the change of the 170 districts
worse, by 2.6 residents on average (95% interval 0.2 to 5.0). The registers of 2025 decided this, as they did for new housing in full. And in
Germany, 2.2 times as many children under ten and only about a third as many people from 70 on live in homes built from 2020 on as in their
town on average. Giving new homes these ages did not bring the nine districts with most new housing closer to their registers, so new
homes keep the ages of their town.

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
square touched only 0.15 m² of cadastral housing and 0.44 m² in OSM. The census found
nobody there and nothing was built, so it is not part of the grid. Three squares near Helmstedt remain assigned to Saxony-Anhalt in
the national ledger. Adding them locally would duplicate the reference.
Ten assignments from unincorporated areas remain uncertain. Four rely on later
parcel versions, five on buildings without a cadastral housing classification
and one on mixed coverage. Together they carry 48.14 estimated residents.
A further 54 squares from unincorporated areas (450.83 residents) were assigned to the one
municipality supported by dated parcels and buildings. They are not in the decision table. The
key table among the inputs (`cells/keys.csv`, method `dated`) lists them.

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

There are 44,176 cells in 113 municipalities and 2,440 kilometre squares, 14 of which are partial.
The grid accounts for 1,133,421 residents, 1,114,410.82 in private households and 19,010.18 outside
them, with 560,166.93 weighted households and 617,926 dwellings. The independent enumeration passed
all 43,883 household controls. The 10 pooled controls cover 303 cells within a municipality and a kilometre
square. The 2,919 soft family warnings remain visible. The largest municipal population discrepancy was
below 0.000001 residents.

| Check on the final grid | Coverage | Mean absolute difference |
| --- | --- | ---: |
| Population change from 2022 to 2025 | 170 districts in five municipalities | 34.49 residents |
| Population change without Cremlingen | 160 districts | 35.43 residents |
| Population at the end of 2025 | 189 districts in seven municipalities | 74.82 residents |
| One-person share of private households | 115 districts in Braunschweig and Wolfsburg | 3.66 percentage points |

Each district series is scaled separately to the official 2025 municipal population before comparing
shifts in shares. Keeping the 2022 distribution gives 60.60 residents of change error. Carrying the registers of 2024 on
unchanged gives 31.45 (column `carried_on` of `districts.csv`). That is 3.03 less than the estimate, with a 95% interval from −1.6 to 7.6
over the districts. In the districts, the gain over 2022 therefore comes from the registers up to 2024. The improvement over the 2022 distribution
does not extend to Cremlingen, where the 2022 observation is from 31 October. The census itself refers
to 15 May. The 2025 observations were held out of the fit. These districts have been used for earlier
experiments and do not form a new blind test.

The selection prioritised change. For absolute 2025 levels, the previous-year district shares alone
produce smaller discrepancies, 29.64 against 74.82 residents in 189 districts. Household definitions also differ across sources. In 71 Braunschweig
districts the share of residents in households of four or more has a mean absolute difference of
4.08 points. In 41 Wolfsburg districts the *share of households* of four or more differs by 1.68 points.
The denominators differ. For the change since 2022, unchanged census shares are closer than the estimate:
1.51 against 1.90 points in Braunschweig and 0.90 against 0.99 in Wolfsburg. The estimate is
no clear gain for large households. Neither series validates individual addresses.

A separate fixed-rate calculation isolates the household trend. The earlier age projection is identical.
After the final fit, half the sum of absolute population differences across cells is 108.03 residents,
with a maximum of 2.584 per cell. Dwelling differences reach 1.010 per cell. The strict cell-level
invariance check fails by design: every household needs a dwelling, and the district fit holds the household sizes
of a municipality. The exception was accepted on 31 December 2026. The municipal controls remain satisfied. An improved fit to changes in the
one-person share is also unproven. The trend reduces the level error from 4.04 to 3.66 points, while
the change error is 1.41 points against 1.38 at constant rates.

The accepted grid was computed with commit `f45df1d`. Later commits changed checks, records and texts, not the calculation: computed again with
the code of today, no cell differs by more than 0.000001 residents. Checksums of files differ all the same, as the last digits depend on
the solver, and the manifest lists the checksums of the code. Hold a grid of your own against the accepted one by its values: give the folder
of the accepted run as `CONTROL` to `python -m cleancensus.estimation.greater_braunschweig.compare OUT REGISTERS.csv CONTROL`, and `k7.csv`
holds the largest differences per cell. The command stops if the registers, the districts or the cells are not complete.

To check the archived files of the accepted run, use `python -m cleancensus.estimation.bs2025 OUT`. It accepts these files only.
The folder must contain the original `clean/` export, `decisions.csv`,
`audit/summary.json`, `enumeration.csv`, `scores.csv`, `k7.csv` and `goals.csv`. The command verifies
the reviewed files and prints a receipt. It never rewrites the manifest. Each
new fit requires a new review. Before it, run `tests/test_estimation_greater_braunschweig.py` with the folders of the run and of its inputs in
`BS2025_RUN` and `BS2025_INPUTS`. Six tests then damage a copy of the run, and the audit has to refuse it. The eqasim release record also pins the five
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

### What another region needs

| To estimate | Bring |
| --- | --- |
| Municipal totals | Dated boundaries and key changes, year-end residents by age and sex, dwelling stock and completions |
| Household sizes | Harmonized census households, residents outside private households and comparable membership rates for both years |
| Changes within a municipality | Two dated map extracts. [`read_osm_buildings.py`](../tools/read_osm_buildings.py) reads them, and the trained networks work almost everywhere in Germany |
| Finer local patterns, if available | Earlier district counts and matching boundaries, more detailed ages or local dwelling records |
| An external check | Separate target-year records with compatible dates, boundaries and definitions |

For Germany the [controls-only command](#using-the-method-elsewhere) checks official
totals. The worked example also needs regional inputs and external preparation. A new area needs its own
geographic checks and validation. The national census run does not depend on these steps.

### What can be reused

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
| Within municipalities | The earlier study's final fit uses last December's district shares for 189 districts in seven municipalities. In the 2025 input for eqasim, five of them follow the change of their registers and two their shares of 2024, each with new housing added (see [District goals](#greater-braunschweig-2025-for-eqasim)). | Match historical districts to boundaries and intersect the grid. Omit a municipality from the district table if the counts are unavailable. Keep its annual spatial allocation. The regional command needs at least one participating municipality. |
| Housing | The earlier study's final fit also uses the previous dwelling stock for 41 Wolfsburg districts. | Supply a complete stock series and a cell assignment for a participating municipality, or leave this extra constraint out. |
| Evaluation | Match each comparison to its observation date and geographic level. | Reserve target-year district counts for evaluation. Document differences between registers and official totals. If those counts are unavailable, label local accuracy as unknown. |

For the optional last fit the annual grid already contains building weights, local housing market
information and evidence on communal accommodation. It also contains older district shares for five
municipalities and a dwelling adjustment in Salzgitter. The [earlier regional comparison](#optional-regional-calibration) isolates the
additional regional step on that grid. The [building model](#building-model) has its own test.

## Building model

**What it learns.** The training uses 4,802,192 cells with 31.7 million buildings and 82.0 million residents, almost all of Germany. Greater
Braunschweig is part of it. A strip in Saxony-Anhalt with about 177,000 residents is missing, because the source of the building tables
left it out. Cells with buildings and no residents belong to the training. The census publishes cells, so the residents of all buildings
of a cell are added up, and the sum is compared with the census by the likelihood of counts. Cells in which at least half of the homes
were drawn after census day are left out, since their map is younger than the census. The network has two hidden layers of 192 and 64
units and runs through the data 14 times. The estimate averages five networks with different starting values. One of them takes about
eight minutes on 18 threads.

**What it must not see.** A first version also knew the other buildings of the cell. It fitted the cells slightly better (12.5 instead of
13.0 percent per square kilometre on the first of the five test parts, in cells with a building), but it gave the residents of blocks of flats to the
garages beside them: 1.5 % of all residents lived in garages, sheds and halls, and a new row of garages in Salzgitter brought 25 new
residents. Now a building is judged by itself and its surroundings only. Garages, sheds, halls and footprints below 40 m² get nobody.
Building sites count as residential land. Otherwise the network leaves finished blocks empty whose land is still marked as a site.

**Test in all of Germany.** Blocks of 10 km were shuffled within settlement type and federal state and dealt into five parts. Each part
was estimated by a network that had not seen it. The estimate of a block is scaled to its census sum, because the annual estimate only
uses shares within a municipality. One input uses the census of the tested part as well: how densely the homes of a 10 km block are
occupied. In an earlier round it lowered the error from 14.1 to 13.9 percent in cells with a building. Every block is scaled to its census sum
anyway. "Before" is the model of the earlier release, a network for whole cells with a residential score for buildings of unknown use.

Every populated cell counts. In 53,842 cells with 579,164 residents, 0.7 percent of Germany, the map shows no building at all. The
estimate there is zero, and the residents are an error. Only the strip in Saxony-Anhalt is left out, where the map data is missing and not the
buildings.

| Error per square kilometre, percent of the residents | Before | Now |
|---|---:|---:|
| Metropolis | 13.4 | 11.1 |
| Regional city | 15.5 | 11.6 |
| Town near a city | 17.2 | 12.5 |
| Small town near a city | 22.2 | 15.0 |
| Central city, rural region | 18.3 | 13.0 |
| Town, rural region | 20.4 | 13.3 |
| Village, rural region | 25.5 | 15.9 |
| Germany | 19.0 | 13.1 |
| Greater Braunschweig | 15.5 | 12.0 |

Per cell of 100 m, the error falls from 46.8 to 37.4 percent. Residents placed in cells where the census found nobody fall from
8.7 to 3.7 percent. In cells with a building alone, the error per square kilometre falls from 18.9 to 12.9 percent in Germany and from 15.3 to
11.7 in Greater Braunschweig. With the whole strip in Saxony-Anhalt counted as an error as well, it would be 19.2 and 13.4 percent in Germany.
In Greater Braunschweig it would be 17.4 and 14.0, because some blocks of 10 km lie on both sides of the border: scaled to their census sum,
they push the residents of the strip onto the cells with a building in Lower Saxony.

**What stays weak.** In cells with mostly new houses the network expects 13.6 percent fewer residents than the census counted. New homes
are fuller than old ones of the same size, which a map cannot show. The level of new housing therefore comes from official statistics. New
houses that nobody has drawn yet are missing. A quarter drawn before people move in is filled too early: in Nordsteimke, 35 houses appeared
on the map a few weeks before the target date. Across Germany, freshly drawn homes were not emptier on census day than homes drawn two
years earlier, so there is no general discount for them.

**Use it elsewhere.** The trained networks are in the repository. They work wherever the census density of a 10 km block is known, which
is everywhere in Germany except for the gap in Saxony-Anhalt. Two map extracts are enough:

```bash
uv run --with osmium python tools/read_osm_buildings.py niedersachsen-230101.osm.pbf old
uv run --with osmium python tools/read_osm_buildings.py niedersachsen-260101.osm.pbf new
uv run python -m cleancensus.estimation.buildings old-buildings.parquet old-cells.parquet old-residents.parquet
```

`compare_maps` and `housing_change` in the same module then apply the rules above. Training again needs
[`train_building_model.py`](../tools/train_building_model.py). The networks shipped here were trained by the version of this code in the
study folder. The tool is its tidied form with the same steps. Its gradients and a small training are tested in CI, a full run of the tool
has not been compared. Its test prints both errors, in cells with a building and in every populated cell. It recognizes missing map data only
where a whole block of 10 km has no building. To get the numbers of the table, leave the strip out of `census.parquet`: the 9,420 populated cells of
Saxony-Anhalt without a building between 4,319,000 and 4,395,400 m east and 3,170,000 and 3,304,000 m north (EPSG:3035). 5,062 of them lie in blocks
that do hold buildings.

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
