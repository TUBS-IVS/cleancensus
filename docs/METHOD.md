# Method Reference

This document describes the cleancensus harmonization algorithm step by step.
For the scientific justification and empirical validation, see the paper:

> Petre, F., Bienzeisler, L., Friedrich, B. (2026). "A Framework for Harmonizing and
> Enriching Multi-Scale Census Grids: Application to Germany's 2022 Census Data."
> *Procedia Computer Science*, 280, 965-970.
> [doi:10.1016/j.procs.2026.04.122](https://doi.org/10.1016/j.procs.2026.04.122)

---

## Overview

The algorithm operates topic-by-topic and level-by-level (10 km → 1 km, then 1 km → 100 m).
For each (parent, child) level pair the same five-step procedure applies:

```mermaid
flowchart TD
    TA["1. Adjust child totals\nmake_child_totals_adj"] --> TB
    TB["2. Normalize parent categories\nnormalize_parent_categories_for_specs"] --> TC
    TC["3. Trust-blended downscaling\ndownscale_topic"] --> TD
    TD["4. Orphan imputation\nimpute_orphan_rows_100m"] --> TE
    TE["5. Sanity checks\nrun_sanity"]
```

Steps 1–3 run once per topic per level inside `apply_adj_for_all_topics` + `downscale_topic`.
Step 4 is a post-pass only at the 100 m level.
Step 5 runs after all topics are complete.

---

## 1. Total adjustment (`make_child_totals_adj`)

**Goal:** make the sum of child-level totals equal the parent-level adjusted total.

For each parent cell `k` with adjusted total `T_k` and children `i ∈ k`:

```
scale_k = T_k / sum_i( Insgesamt_i )
Insgesamt_i_adj = scale_k * Insgesamt_i   for all i in k
```

The scaled totals are written as a new `*_adj` column in the child frame and become
the hard row margins for the downscaling step.

**Degenerate case:** if all children in a group have `Insgesamt == 0` but `T_k > 0`,
the adjustment splits `T_k` equally across the group's children (one value per child,
proportional to the count of children, not to any signal).

**Invariant:** `sum_{i in k}( Insgesamt_i_adj ) == T_k` for every parent group `k`.

---

## 2. Parent normalization (`normalize_parent_categories_for_specs`)

**Why it is needed:** the raw 10 km category values are also perturbed — their row sum
may differ from the 10 km total. If the parent's categories do not add up to the parent
total, the column targets passed to the raking step are infeasible.

For each topic, `normalize_parent_categories_for_specs` rescales the parent category
matrix in-place so that each parent row sums to its total:

```
f_i = T_i / sum_k( cat_ik )    (scale factor, row i)
cat_ik_norm = f_i * cat_ik
```

**Prior injection:** if a parent row has `sum(cats) == 0` but `T > 0` (no category
signal at all), the global distribution of that topic computed over all parent rows
is injected as a prior:

```
cat_ik_norm = T_i * prior_k
prior_k = sum_i( cat_ik ) / sum_ik( cat_ik )    (normalized global share)
```

**Invariant:** after normalization, `sum_k( cat_ik ) == T_i` for every parent row `i`
with `T_i > 0`.

---

## 3. Trust-blended downscaling (`downscale_topic`)

This is the core of the algorithm.
Given parent category totals `p_k` (already normalized) and child row totals `t_i` (adjusted),
the algorithm estimates a child category matrix `X` with shape `(n_children, K)`.

### Initialization

```
X_ik = t_i * (p_k / sum_k p_k)    (outer product of row totals and parent shares)
```

This is the purely proportional starting point: every child gets the parent's category
distribution, scaled to its own total.

### Trust-blended update

For each category `k` and each child row `i`, a trust weight `w_i` is computed from
the child total `t_i`:

```
cutoff = t_pc * K                       (t_pc = 5.0, K = number of categories)
w_i = w_min + (1 - w_min) * min(1, t_i / cutoff)
```

TrustBlend parameters `w_min = 0.40` and `t_pc = 5.0`, and the `DOWNSCALE_KW` iteration
settings, are fixed in code (`cleancensus/stages.py` / `topics.py`) and deliberately not
config-exposed, to keep runs comparable across studies.

With these fixed parameters:
- A cell with 0 households gets `w = 0.40` (40 % local trust).
- A cell with `5 * K` or more households gets `w = 1.00` (full local trust).

**Intuition:** small cells contain too few observations to be reliable estimators of
the true category distribution, so they are partially pulled toward the parent distribution.
Large cells, on the other hand, have enough counts that their own observed distribution
is trusted more strongly.

For each category `k`, a blended target is formed:

```
target_ik = w_i * local_ik + (1 - w_i) * (p_k / sum p) * t_i
```

where `local_ik` is the raw published category value for child `i`, category `k`.

The current estimate `X[:, k]` is then nudged toward `target_ik` with damping factor
`alpha`, which depends on the topic: `alpha = 0.90` is used for topics with a low category
count (HH_Seniorenstatus, HH_Familientyp, Pers_Staatsangehoerigkeit, HH_Tenure);
`alpha = 0.85` is used for all other topics.

```
f_ik = (target_ik / X_ik) ** alpha
X_ik *= f_ik
```

After each category update, rows are re-projected to exactly satisfy `sum_k X_ik = t_i`.

### Inner and outer iterations

The blended update + row re-projection is repeated `inner_passes = 10` times per outer
iteration. After each block of inner passes, a hard `rake_to_margins` (IPF) call enforces
both the row targets `t_i` and the column targets `p_k` simultaneously.
The outer loop runs `outer_iters = 2` times.

### Hard raking (`rake_to_margins`)

Standard iterative proportional fitting over the 2-D matrix `X`:

1. Scale every column so `X.sum(axis=0) == p`.
2. Scale every row so `X.sum(axis=1) == t`.
3. Repeat until `max(|residual|) < tol = 1e-11` (up to 1,000 iterations).

A small "support seed" (`seed_eps = 1e-15`) is added to zero cells where both the row
target and column target are positive, to prevent IPF from getting stuck at zero.

After raking, any column that was zero in the parent (i.e. `p_k == 0`) is forced back to
zero.

**Invariant:** after `downscale_topic`, `X.sum(axis=1) == t_i` exactly (row totals met)
and `X.sum(axis=0) ≈ p_k` (column targets met to within rounding; validated to < 0.01 abs).

### Two-level topics

`Geburtsland` and `Pers_StaatsangGruppen` have two levels: Deutschland and Ausland, and inside
Ausland four groups (EU27, other Europe, other world, other). Fitting the six columns side by
side counts every foreign-born person twice (once in Ausland, once in a group), so all six
values shrink until they sum to the person count. With `two_level_topics = true` (default) the
kernel above runs twice per topic and level (`hierarchy.downscale_topics`):

1. Deutschland and Ausland against the adjusted total.
2. The four groups against the harmonized Ausland of step 1, with the groups' own parent
   margins. Cells with Ausland above 0 but no group value get groups from the parent shares.

Where the first step meets its column margins only approximately, the group margins of a parent are
rescaled to the harmonized foreign count of its cells (a remainder below 1e-9 is carried
proportionally); both cases are logged.

Orphan 100 m cells are imputed in the same order, and sanity check 1 tests both levels
(Deutschland + Ausland = adjusted total, groups = Ausland). All other topics are untouched.
`two_level_topics = false` restores the single six-column fit; the output is then identical
to the former one.

---

## 4. Orphan imputation (`impute_orphan_rows_100m`)

A 100 m cell is an **orphan** if its `GITTER_ID_1km` does not appear in the 1 km result
frame (i.e. there is no 1 km parent to anchor against).

For each topic, orphan rows are classified into three cases:

| Case | Condition | Action |
|---|---|---|
| A | `sum(categories) > 0` and `*_adj > 0` | Scale the raw category signal to the adjusted total |
| B | `sum(categories) == 0` and `*_adj > 0` | Allocate using a prior built from non-orphan 100 m category sums |
| Z | `*_adj == 0` | Set all categories to zero |

**Prior for case B:**

```
prior_k = sum_{non-orphans}( cat_k ) / sum_{k, non-orphans}( cat_k )
X_ik = t_i * prior_k
```

**Invariant:** after imputation, `sum_k X_ik = t_i` for cases A and B; zero for case Z.

---

## 5. Tenure derivation

The `Eigentuemerquote` (owner-occupancy rate) is published as a percentage in the
100 m and 1 km grid files.

### Quote semantics

The owner-occupancy rate is **never published as 0** for inhabited cells in the Zensus
2022 release. Therefore:

```
Eigentuemerquote == 0  <=>  value is missing (disclosure suppression or no signal)
```

This is a specific exception to the general `fillna(0)` convention.

### 1 km parent build

For cells where the quote is present (`q > 0`) and households exist (`hh > 0`):

```
EigentuemerHH_1km = q / 100 * HH_adj
MieterHH_1km      = HH_adj - EigentuemerHH_1km
```

For cells where the quote is missing (`q == 0`) but `hh > 0`, the quote is filled
from the HH-weighted mean of the cell's 10 km parent group:

```
q_group = sum_{cells in group with q>0}( q * hh ) / sum_{cells in group with q>0}( hh )
```

As a last resort (no cells in the group have a quote), the national HH-weighted mean is used.

In the validated national run: 12,086 cells were filled from the 10 km group mean, 9 from the
national mean (run before the rule of the next section).

### Households beyond the rooms table

The quote is the share of owner-occupied dwellings among the occupied dwellings in residential
buildings, without dormitories and homes (Destatis, data set description of the table
"Eigentümerquote in Gitterzellen", as recorded in ADR-0202 of eqasim-bs). The rooms table
(`Insgesamt_Wohnungen_Wohnungen_nach_Zahl_der_Raeume_*`) stands for these dwellings here. Some cells
have clearly more households than that table has dwellings: at least 10 more, in the published and in
the harmonized counts. There the calculation has three steps:

1. The households beyond the rooms table are taken out of the cell and of its 1 km square.
2. Quote, group means and downscaling use only the remaining households, at both levels. Capping
   the 100 m cells alone would push the owners of the 1 km square into other cells.
3. The households taken out are added to the renters.

Who they are: the published tables have 13,164 such cells with 461,943 households beyond the rooms
table, 1.2 % of the 39.6 M households in the 100 m table. In 12,209 of these cells the building-type
table lists at least as many dwellings as households. So most of these households probably live in dwellings
that the rooms table leaves out. Dormitories are one candidate; no table says which dwellings they are.

ASSUMPTION: all of them rent. No census table gives their tenure, so owner-occupiers among them are
missed. In the other direction, the rooms table can hold dwellings that the quote does not cover, and
their households keep the quote. The net error is unknown.

The threshold of 10 keeps perturbed and unpublished small counts out. It must hold for the published
counts, too, because scaling to the 1 km total can inflate the difference in a single cell.

### 100 m downscaling

The two tenure columns at 100 m are derived from the 100 m `Eigentuemerquote` where
available, with 1 km parent totals used as the downscaling target via the same
`downscale_topic` mechanism.
Cells with no local quote signal receive their allocation purely from the 1 km parent shares.

In the validated national run, 471,752 cells had no local 100 m quote and were filled from
parent shares (run before the rule for households beyond the rooms table).

### Universe and anchor

Tenure is anchored to `Insgesamt_Haushalte_Groesse_des_privaten_Haushalts_*_adj`
(the harmonized household total) and reads the published and harmonized totals of the rooms table.
All are already present in the 100 m INPUT file from the original notebook harmonization.
Tenure therefore does **not** require any specific topic
to be listed in `[harmonize].topics` — it can be enabled with `derived_tenure = true`
independently of which topics are harmonized in the current run.
The equality `EigentuemerHH + MieterHH == HH_adj == Seniorenstatus_adj` is checked by
`run_sanity` when `HH_Seniorenstatus` is also in the run; otherwise only the
`EigentuemerHH + MieterHH == HH_adj` check applies.

The 4 orphan cells where `|owner + renter - HH_adj| > 0.5` are a known benign artifact
(they deviate by at most 3 households) and are reported as INFO, not as failures.

**Invariant:** for non-orphan cells, `EigentuemerHH + MieterHH == HH_adj` exactly
(max abs deviation < 0.5).

---

## 6. Universe table

Different topics count different objects.
Cross-universe comparisons or cross-universe raking are invalid.

| Universe | Sum (national) | Example topics |
|---|---|---|
| Personen (population) | ~82.7 M (`POP_TOTAL_adj`) | Familienstand, Geburtsland, Staatsangehoerigkeit, Religion |
| Haushalte | ~40.2 M | Haushaltsgroesse, Lebensform, Seniorenstatus, Familientyp, Tenure |
| Familien | own totals | Fam_Groesse, Fam_TypNachKindern |
| Gebaeude | 19.1 M | Geb_Gebaeudetyp, Geb_AnzahlWohnungen, Geb_Baujahr, Geb_Energietraeger |
| Wohnungen A (Raeume/Flaeche) | 41.2 M | Raeume, Wohnflaeche |
| Wohnungen B (Gebaeudetyp/Heizungsart) | 42.5 M | Whg_Gebaeudetyp, Whg_Heizungsart |

Note: Wohnungen A and Wohnungen B count dwellings by different attributes and have different
universes (42.5 M vs 41.2 M); they must never be mixed as anchors for each other.

**Invariant:** within each universe, all topics sharing that universe have identical
`*_adj` totals per cell.
