# Checking annual household estimates

An annual population control counts all residents, including people who live
outside private households. Assigning these people to private households
inflates demand for dwellings. A facility's capacity is not its occupancy,
and a count of residents at a facility need not match the population register.

Compare any adjustment with the same conservative cohort estimate, using the
same census cells, administrative changes and municipal controls. Keep the
2022 observations as references. Check the following quantities separately.

- Total, private, outside and unresolved residents must reconcile in each
  cell. Document any premises used to change the outside share.
- Household size corrections must preserve the number of people by age,
  sex and location. Count members before converting to households.
- Verify controls and dwelling totals after fitting. Retain shortages as
  diagnostics. Do not infer facility populations from a shortage.
- Use only earlier observations to estimate household-size trends. Compare
  the resulting counts and shares with held-out years and independent
  municipal sources. Report the geographic resolution and reference dates.
- Treat reported controls and empirical validation separately. A balanced
  estimate is not by itself evidence of predictive accuracy.

## Optional Python adjustments

The two functions in `cleancensus.estimation.trends` leave the command-line
defaults unchanged. Use them with floating point counts before any rounding.

1. Pass the census cells and the annual population cube to
   `stabilize_care(cells, projection, sites)` before estimating private
   membership. Include each municipality in full. Supply only IDs with
   independent evidence of continuing care use. The original outside share
   weights a blend of the reference and projected age profiles. The resulting
   distribution is rescaled within each municipality, sex and official age
   band. This models replacement of residents in continuing facilities.
   The proxy cannot identify actual residents or quantify new reception
   centres. Skip this step if site evidence is unavailable.
2. Derive private exposures after subtracting outside and unresolved
   residents. Use the same definition and occupancy for the reference and
   the adjusted run. Fit the trend once across the entire study area before
   splitting it into computing batches.

```python
from cleancensus.estimation.trends import membership_trend

shares, retained = membership_trend(
    prior, exposure, context, history, age_history, year=2025
)
```

In the example, `context` is indexed by the municipal ARS in array order. It
has the columns `group` (regional survey key), `dwellings` and `open_size_mean`
(people per household of six or more). The `exposure` array has 22 columns,
the eleven census age bands for men followed by the same bands for women.
The `prior` adds a third axis for six conditional size probabilities. Fill
empty rows from a documented pool before fitting. The returned `shares` use
the same layout. Pass their weights as the `persons` column of the six
S01 rows for each municipal key, sex and age band in `fit_private`.

Both history tables must contain the preceding two calendar years. For each
`year` and `age_min` in 0, 25, 30, 40, 50, 65 and 75, supply member counts
`n1`, `n2`, `n3`, `n4`, `n5plus` in `age_history`. For each `year` and regional
`id`, supply private residents (`private`) and counts of one- and two-person
households (`one`, `two`) in `history`. Use consistent units within each table.

The first adjustment uses eight proportional fitting steps with the pooled
age profile. The second weights the latest regional observations twice as
much as the preceding year. It moves the single share halfway to that
estimate and adjusts the odds of living in a pair among remaining members.
The odds multipliers are limited to 0.25 through 4. These are soft targets.
The method preserves zeros and returns the fraction of the adjustment that
fits within municipal dwelling stocks. A value of zero retains the prior.
Large existing shortages still need separate investigation.

## Checking for a private adult in every household

Pass `balance_adults=True` to `fit_private` to reduce cells with more
households than private residents aged 18 or over. The adjustment exchanges
equal membership weights across size classes within one municipality.
It preserves each cell's age and sex counts, senior membership by size and
municipal totals for every household size. It leaves the remaining deficit
in `adult_shortfall` when the available classes do not permit an exchange.
This is a screening assumption for weighted estimates. It cannot certify
that complete individual households can be constructed.
