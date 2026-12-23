# Haushaltstausch nach PopulationSim in eqasim-bs · Umsetzungsplan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking. Pass `model` and `effort` of each task on every Agent call.

**Goal:** Direkt nach PopulationSim tauschen ganze Haushalte innerhalb jedes Kilometerquadrats ihre 100-m-Zelle, damit jede Zelle besser zu ihren ungerundeten Zensuszielen passt.

**Architecture:** Ein neues Modul `household_swap.py` baut aus den PopulationSim-Vorgaben die Beiträge je Haushalt und die Ziele je Zelle und tauscht je Quadrat. Die Stufe ruft es zwischen dem Zusammenführen der Teilrechnungen und dem Anhängen der Zellmerkmale auf. Ein eigener Auswertungsbaustein berichtet den Maßstab M1 und die Stimmigkeitsprüfung M2.

**Tech Stack:** Python, numpy, pandas 1.5.3 (Laufzeitumgebung `eqasim`), pytest über `scripts/run_tests.py`.

**Spec:** `C:/Users/bienzeisler/Documents/GitHub/cleancensus/docs/superpowers/specs/2026-12-22-census-denoising-and-household-swap-design.md` (Baustein 3 und eqasim-bs-Teil von Baustein 1).

## Global Constraints

- Repo `TUBS-IVS/eqasim-bs`. Eigener Arbeitsbaum von `origin/main`. Nichts an `eqasim-org/eqasim-bavaria`. **Kein Push, kein Issue und kein PR ohne ausdrückliches Ja des Projektverantwortlichen.**
- Ausgeschaltet ist die Stufe byte-gleich mit heute. Vorgabe ist aus, im Code und in `configs/base_bs.yml`.
- Kein Haushalt wird hinzugefügt, entfernt oder verändert. Haushaltszahl je Zelle und alle 1-km- und Kreis-Summen bleiben gleich.
- Kein Geschlecht im Tauschziel. Kein zweites Regelwerk für Vorgaben: Es gelten die Ausdrücke aus `controls_df`.
- Der Tausch zieht nicht aus `rng`, `kreis_seed_rng` oder `seed_fill_rng`, sonst verschieben sich alle späteren Zufallszahlen.
- Ergebnis unabhängig von der Prozesszahl.
- Alles im Repo englisch. Jede Tatsache steht einmal in ihrer Besitzer-Datei. Keine Zeilennummern in Dokumenten. MiD-Einzeldaten nie ausgeben oder lokal ablegen.
- Tests: `python scripts/run_tests.py tests/<file>.py -q`, nie nacktes `pytest`.

## Modelle und Aufwand

| Aufgabe | Model | Effort | Eigene Prüfung |
|---|---|---|---|
| 1 Beiträge je Haushalt | Sonnet | medium | – |
| 2 Tauschkern | Opus | xhigh | Opus high |
| 3 Ziele und Gruppen | Opus | high | – |
| 4 Einbau in die Stufe | Opus | high | – |
| 5 Maßstab M1 und Stimmigkeitsprüfung M2 in der Validierung | Sonnet | medium | – |
| 6 Dokumentation | Sonnet | medium | – |
| Schlussprüfung des ganzen Branches | Fable | high | höchstens zwei Korrekturrunden |

## Review Focus

1. Kilometerquadrat mit nur einer Zelle: bleibt unverändert (Task 2).
2. Haushalt in der Ergebnistabelle, der im Seed fehlt: Abbruch mit den IDs statt stiller Null (Task 3).
3. Fehlender Zielwert (`NaN`) einer Zelle: zählt als 0 wie beim Runden der Vorgaben (Task 3).
4. Neue, unbekannte 100-m-Vorgabe: Abbruch mit Namen statt stillem Übergehen (Task 3).
5. Quadrat über eine Kreisgrenze: getauscht wird nur zwischen Zellen desselben Kreises (Task 4).

## Ausgangslage im Code (`origin/main`, geprüft am 22.12.2026)

- `execute` in `braunschweig/popsim/stage/__init__.py`: `merge_report = _run_with_consistency_report(...)`, danach die Prüfungen der Löserpfade, dann `combined = _join_cell_attributes_onto_merged_output(merge_report, cells)`. Der Tausch gehört direkt **vor** diese Zeile, weil dort ARS und RegioStaR7 aus der Zelle angehängt werden.
- `merge_report` ist die eingefrorene Datenklasse `MergeReport` (`braunschweig/popsim/merge.py`). `combined` trägt `STAAT, KREIS, ZENSUS1km, ZENSUS100m, H_ID, source_batch`.
- `cells` trägt je Zelle die ungerundeten Ziele aller Vorgaben als Gleitkommazahlen, mit Mieter-Grenze und Erwerbstätigen-Raster. Gerundet wird erst in `mid/control_cells.py::build_control_totals`.
- `mid.control_base_columns(controls_df, "ZENSUS100m")` liefert die Spaltennamen in `cells` zu den Vorgaben.
- `placement_income.donor_control_signatures` wertet die Ausdrücke schon je Haushalt aus, gibt aber nur Tupel zurück.

## Dateien

| Datei | Aufgabe |
|---|---|
| `braunschweig/popsim/household_swap.py` (neu) | Ziel aufbauen, tauschen, prüfen, Bericht |
| `braunschweig/popsim/placement_income.py` | Matrix der Beiträge herausziehen |
| `braunschweig/popsim/stage/config_keys.py`, `stage/__init__.py`, `configs/base_bs.yml` | Schlüssel und Aufruf |
| `braunschweig/analysis/popsim_validation/cell_yardstick.py` (neu), `run_popsim_control_validation.py` | Maßstab M1, Stimmigkeitsprüfung M2 und Steigung |
| `docs/decisions/ADR-<nächste freie>-…md`, `docs/registry/features/household_swap.yml`, `docs/registry/stages/data.census.filtered.yml`, `docs/codebase/notes/household-swap.md` | Entscheidung, Merkmal, Stufe, Mechanik |

---

### Task 1: Beiträge je Haushalt als Matrix

**Model:** Sonnet · **Effort:** medium · **Files:** Modify `braunschweig/popsim/placement_income.py`, Test `tests/test_placement_income.py`

**Interfaces – Produces:** `donor_control_matrix(controls, seed_households, seed_persons, *, seed="mid", donor_col="H_ID") -> tuple[np.ndarray, pd.Index, list[str]]`: Ganzzahlen `(Haushalte, Vorgaben)`, Haushalts-IDs, Namen der Vorgaben. `donor_control_signatures` benutzt sie und liefert unverändert dasselbe.

- [ ] **Step 1: Failing test**

```python
def test_matrix_rows_equal_the_signatures(seed_frames, controls):
    matrix, donors, names = donor_control_matrix(controls, *seed_frames)
    signatures = donor_control_signatures(controls, *seed_frames)
    assert names == [c.name for c in controls]
    assert [tuple(row) for row in matrix.tolist()] == signatures.loc[donors].tolist()
```

- [ ] **Step 2:** `python scripts/run_tests.py tests/test_placement_income.py -q` → neuer Test rot
- [ ] **Step 3:** Schleife herausziehen, Fehlertexte unverändert lassen
- [ ] **Step 4:** gleicher Befehl → alles grün, dazu `tests/test_placement_income_stage.py`
- [ ] **Step 5:** Commit `Extract the donor x control matrix from the placement signatures`

### Task 2: Tauschkern

**Model:** Opus · **Effort:** xhigh, eigene Prüfung · **Files:** Create `braunschweig/popsim/household_swap.py`, Test `tests/test_popsim_household_swap.py`

**Interfaces – Produces:**
- `MAX_CANDIDATES = 500`, `MAX_PASSES = 14`, `STOP_SHARE = 0.002`
- `swap_group(contributions, cell, targets, weights, rng, *, max_candidates=MAX_CANDIDATES, max_passes=MAX_PASSES, stop_share=STOP_SHARE) -> np.ndarray`: neue Zellnummer je Haushalt. `contributions (N, K)`, `cell (N,)` mit Werten 0…C−1, `targets (C, K)`, `weights (K,)`.
- `group_objective(contributions, cell, targets, weights) -> float`

Der Algorithmus ist festgelegt, weil die Messungen im Entwurf an ihm hängen:

```python
def swap_group(contributions, cell, targets, weights, rng, *, max_candidates=MAX_CANDIDATES,
               max_passes=MAX_PASSES, stop_share=STOP_SHARE):
    cell = cell.copy()
    total = np.zeros_like(targets)
    np.add.at(total, cell, contributions)
    cost = lambda deviation: (np.abs(deviation) * weights).sum(-1)
    current = cost(total - targets)
    n = len(cell)
    for _ in range(max_passes):
        swaps = 0
        for i in rng.permutation(n):
            a = cell[i]
            others = np.arange(n) if n <= max_candidates else rng.integers(0, n, max_candidates)
            others = others[cell[others] != a]
            if not len(others):
                continue
            b = cell[others]
            without_i = total[a] - targets[a] - contributions[i]
            change = (cost(without_i + contributions[others])
                      + cost(total[b] - targets[b] - contributions[others] + contributions[i])
                      - current[a] - current[b])
            best = int(change.argmin())
            if change[best] < -1e-9:
                j, cj = others[best], b[best]
                total[a] += contributions[j] - contributions[i]
                total[cj] += contributions[i] - contributions[j]
                cell[i], cell[j] = cj, a
                current[a] = cost(total[a] - targets[a])
                current[cj] = cost(total[cj] - targets[cj])
                swaps += 1
        if swaps < stop_share * n:
            break
    return cell
```

- [ ] **Step 1: Failing tests**

```python
def test_swap_reaches_the_perfect_assignment():
    # columns: one-person household, four-person household, seniors, children
    contributions = np.array([[1, 0, 1, 0], [0, 1, 0, 2], [1, 0, 1, 0], [0, 1, 0, 2]], float)
    cell = np.array([0, 0, 1, 1])
    targets = np.array([[2, 0, 2, 0], [0, 2, 0, 4]], float)
    new = swap_group(contributions, cell, targets, np.ones(4), np.random.default_rng(1))
    assert group_objective(contributions, new, targets, np.ones(4)) == 0

def test_counts_per_cell_and_square_totals_are_kept():  # random group, 200 households, 12 cells
    new = swap_group(contributions, cell, targets, weights, np.random.default_rng(3))
    np.testing.assert_array_equal(np.bincount(new, minlength=12), np.bincount(cell, minlength=12))

def test_objective_never_gets_worse():
    for seed in range(20):
        c, cell, t, w = random_group(seed)
        assert group_objective(c, swap_group(c, cell, t, w, np.random.default_rng(seed)), t, w) <= group_objective(c, cell, t, w)

def test_single_cell_group_is_untouched():
    new = swap_group(np.ones((5, 2)), np.zeros(5, int), np.zeros((1, 2)), np.ones(2), np.random.default_rng(0))
    np.testing.assert_array_equal(new, np.zeros(5, int))

def test_same_seed_same_result():
    c, cell, t, w = random_group(1)
    a, b = (swap_group(c, cell, t, w, np.random.default_rng(5)) for _ in range(2))
    np.testing.assert_array_equal(a, b)
```

- [ ] **Step 2:** `python scripts/run_tests.py tests/test_popsim_household_swap.py -q` → FAIL
- [ ] **Step 3:** umsetzen · **Step 4:** Tests grün
- [ ] **Step 5:** Commit `Add the household swap inside one group of cells`
- [ ] **Step 6: Eigene Prüfung** (Opus, high): Bleibt `current` nach jedem Tausch richtig, auch wenn beide Zellen mehrfach vorkommen? Kann ein Haushalt doppelt oder gar nicht mehr vorkommen?

### Task 3: Ziele und Gruppen

**Model:** Opus · **Effort:** high · **Files:** Modify `braunschweig/popsim/household_swap.py`, Test `tests/test_popsim_household_swap.py`

**Interfaces:**
- Consumes: `donor_control_matrix`, `mid.control_base_columns`
- Produces:
  - `WEIGHTS = {"size": 3.0, "age": 1.4, "persons": 1.0, "employed": 1.4, "tenure": 2.0, "building": 2.0}`
  - `@dataclass(frozen=True) class Objective: contributions: np.ndarray; targets: np.ndarray; weights: np.ndarray; columns: tuple[str, ...]; groups: tuple[str, ...]`
  - `build_objective(controls_df, cells, seed_households, seed_persons, household_ids, *, donor_col="H_ID") -> Objective`: Zeilen von `contributions` in der Reihenfolge von `household_ids`, Zeilen von `targets` in der Reihenfolge von `cells`

Zuordnung der 100-m-Vorgaben nach Spaltenname:

| Name | Gruppe | Behandlung |
|---|---|---|
| beginnt mit `M_AGE_` / `F_AGE_` | age | beide Geschlechter je Band addieren (11 Bänder) |
| – | persons | Summe aller Altersbänder, eine Spalte |
| beginnt mit `EMPLOYED_M_` / `EMPLOYED_F_` | employed | beide Geschlechter je Band addieren (5 Bänder) |
| enthält `_Groesse_des_privaten_Haushalts_`, beginnt nicht mit `Insgesamt` | size | 6 Spalten |
| enthält `_Tenure_` | tenure | 2 Spalten |
| beginnt mit `building_type_` | building | 3 Spalten |
| beginnt mit `Insgesamt_Haushalte` | – | weglassen, bleibt durch den Tausch gleich |
| alles andere auf `ZENSUS100m` | – | `ValueError` mit Name |

Fehlen `size` oder `age`: `ValueError`. Fehlen `employed`, `tenure` oder `building` (andere Stufen der Vorgaben aktiv): Gruppe weglassen und einmal protokollieren. `NaN` im Ziel zählt als 0.

- [ ] **Step 1: Failing tests**

```python
def test_sexes_are_added_and_persons_are_the_sum(objective):
    j = objective.columns.index("AGE_20_29_agg"); p = objective.columns.index("persons")
    ages = [i for i, g in enumerate(objective.groups) if g == "age"]
    assert objective.targets[0, j] == pytest.approx(cells.loc[0, "M_AGE_20_29_agg"] + cells.loc[0, "F_AGE_20_29_agg"])
    np.testing.assert_allclose(objective.targets[:, p], objective.targets[:, ages].sum(axis=1))
    np.testing.assert_allclose(objective.contributions[:, p], objective.contributions[:, ages].sum(axis=1))

def test_weights_follow_the_group(objective):
    assert {g: w for g, w in zip(objective.groups, objective.weights)} == WEIGHTS

def test_unknown_control_is_refused(inputs):
    with pytest.raises(ValueError, match="school_age_6_9"):
        build_objective(**{**inputs, "controls_df": with_control(inputs["controls_df"], "school_age_6_9_ZENSUS100m")})

def test_household_missing_in_the_seed_is_named(inputs):
    with pytest.raises(KeyError, match="987654"):
        build_objective(**{**inputs, "household_ids": np.array([987654])})

def test_missing_target_counts_as_zero(inputs):
    cells = inputs["cells"].copy(); cells.loc[0, "M_AGE_20_29_agg"] = np.nan
    out = build_objective(**{**inputs, "cells": cells})
    assert out.targets[0, out.columns.index("AGE_20_29_agg")] == pytest.approx(cells.loc[0, "F_AGE_20_29_agg"])

def test_household_total_is_not_part_of_the_objective(objective):
    assert not any(c.startswith("Insgesamt") for c in objective.columns)
```

Fixture aus `tests/popsim_control_build_fixture.py` ableiten.

- [ ] **Step 2:** Tests → FAIL · **Step 3:** umsetzen. Für `donor_control_matrix` genügt ein kleiner Träger mit `name`, `seed_table` und `expression_for(seed)`, gebaut aus `target`, `seed_table` und `expression` der Zeilen von `controls_df`. · **Step 4:** Tests grün
- [ ] **Step 5:** Commit `Build the swap objective from the PopulationSim controls`

### Task 4: Einbau in die Stufe

**Model:** Opus · **Effort:** high · **Files:** Modify `braunschweig/popsim/household_swap.py`, `braunschweig/popsim/stage/config_keys.py`, `braunschweig/popsim/stage/__init__.py`, `configs/base_bs.yml`, Tests `tests/test_popsim_household_swap.py`, `tests/test_popsim_stage_fork_wiring.py`

**Interfaces – Produces:**
- `swap_households(combined, cells, controls_df, seed_households, seed_persons, *, random_seed, num_workers) -> tuple[pd.DataFrame, dict]`: gleiche Zeilen und Reihenfolge, nur `ZENSUS100m` geändert. Bericht: `households`, `moved`, `groups`, `objective_before`/`objective_after` gesamt und je Gruppe aus `WEIGHTS`.
- `KEY_HOUSEHOLD_SWAP = "braunschweig.population.popsim.household_swap"`, Vorgabe `False`

Regeln:
- Tauschgruppe: gleicher `source_batch`, gleiches `ZENSUS1km`, gleiche fünfstellige ARS der heutigen Zelle. So bleiben auch Kreis-Summen nach der wirklichen Lage erhalten.
- Zufall je Gruppe: `np.random.default_rng([random_seed, source_batch, nord_km, ost_km])`, Kilometerwerte aus der ID (`…N3234000E4356000` → 3234, 4356). Gleiche Quadrate mit zwei Kreisen bekommen zusätzlich die ARS als letzte Zahl.
- Prozesse: `num_workers`, größte Gruppen zuerst.
- Selbstprüfung nach dem Tausch, `RuntimeError` bei Verstoß: je Gruppe dieselben `H_ID` mit gleicher Häufigkeit, je Zelle gleiche Haushaltszahl, je `ZENSUS1km` unveränderte Summe aller 100-m-Vorgaben.
- Aufruf nur, wenn der Schlüssel an ist, direkt vor `_join_cell_attributes_onto_merged_output`, mit `dataclasses.replace(merge_report, combined=…)`. Eine andere Quelle als `mid` bricht mit klarer Meldung ab.
- Bericht über `_update_stage_report(context, "household_swap", report)` und `context.set_info("popsim_household_swap", report)`.
- Der Schlüssel gehört **nicht** in die Signatur der Teilrechnungen: PopulationSim muss für den Tausch nicht neu laufen.

- [ ] **Step 1: Failing tests** (Fixture `region`: zwei Teilrechnungen, drei Quadrate, eines davon über eine Kreisgrenze)

```python
def test_only_the_cell_column_changes(region):
    out, report = swap_households(**region, random_seed=1, num_workers=1)
    before = region["combined"]
    pd.testing.assert_frame_equal(out.drop(columns="ZENSUS100m"), before.drop(columns="ZENSUS100m"))
    assert report["moved"] == int((out["ZENSUS100m"] != before["ZENSUS100m"]).sum()) > 0
    assert report["objective_after"] < report["objective_before"]

def test_result_does_not_depend_on_the_number_of_workers(region):
    a, _ = swap_households(**region, random_seed=1, num_workers=1)
    b, _ = swap_households(**region, random_seed=1, num_workers=3)
    pd.testing.assert_frame_equal(a, b)

def test_swaps_stay_inside_square_batch_and_kreis(region):
    out, _ = swap_households(**region, random_seed=1, num_workers=1)
    where = region["cells"].set_index("ZENSUS100m")
    kreis = where[ARS_COLUMN].str[:5]
    assert (out["ZENSUS100m"].map(where["ZENSUS1km"]) == region["combined"]["ZENSUS1km"]).all()
    assert (out["ZENSUS100m"].map(kreis) == region["combined"]["ZENSUS100m"].map(kreis)).all()

def test_a_lost_household_stops_the_run(region, monkeypatch):
    monkeypatch.setattr(household_swap, "swap_group", lambda c, cell, *a, **k: np.zeros_like(cell))
    with pytest.raises(RuntimeError, match="household count"):
        swap_households(**region, random_seed=1, num_workers=1)
```

In `test_popsim_stage_fork_wiring.py`, mit `_stub_execute_up_to_the_batches`: `test_execute_skips_the_swap_when_the_key_is_off` (Attrappe für `swap_households` wird nicht gerufen, die Verknüpfung der Zellmerkmale bekommt dasselbe `merge_report`-Objekt) und `test_execute_swaps_before_the_cell_attributes_are_joined` (Schlüssel an, die Verknüpfung bekommt die Tabelle der Attrappe).
- [ ] **Step 2:** `python scripts/run_tests.py tests/test_popsim_household_swap.py tests/test_popsim_stage_fork_wiring.py -q` → neue Tests rot
- [ ] **Step 3:** umsetzen
- [ ] **Step 4:** gleicher Befehl grün, dazu `tests/test_execute_context_config_contract.py tests/test_config_key_literal_parity.py tests/test_configs_composed.py tests/test_popsim_household_universe_keys.py tests/test_placement_income_stage.py`
- [ ] **Step 5:** Commit `Swap whole households between 100 m cells after PopulationSim (key off by default)`

### Task 5: Maßstab M1 und Stimmigkeitsprüfung M2 in der Validierung

**Model:** Sonnet · **Effort:** medium · **Files:** Create `braunschweig/analysis/popsim_validation/cell_yardstick.py`, Modify `run_popsim_control_validation.py`, Test `tests/test_popsim_validation_cell_yardstick.py`

**Interfaces – Produces:** `cell_yardstick(persons: pd.DataFrame, cells: pd.DataFrame) -> pd.DataFrame` mit den Zeilen `all`, `city` (ARS beginnt mit 03101) und `outside` und den Spalten `m1_years, m1_small_years, m2_percent, slope, size_wape_percent, size_noise_floor_percent, cells`. `persons`: `cell, household_id, age`.

Definitionen wörtlich aus Abschnitt 2 des Entwurfs, Bedingung „höchstens 10 Personen außerhalb von Privathaushalten" eingeschlossen, Alter mit +0,5. Zensusspalten: `Durchschnittsalter_Durchschnittsalter_100m-Gitter`, `DurchschnHHGroesse_Durchschn_Haushaltsgroesse_100m-Gitter`, `POP_TOTAL_100m`, `Insgesamt_Haushalte_Groesse_des_privaten_Haushalts_100m-Gitter`. Fehlt eine davon im Datensatz: Zeile „not available" mit Namen der Spalte in `summary.md`, kein Abbruch. Ausgabe als `cell_yardstick.csv` und Abschnitt in `summary.md`.

Rauschboden: `size_wape_percent` ist die Abweichung der sechs Haushaltsgrößen von den **veröffentlichten** Zellwerten. `size_noise_floor_percent` ist die Abweichung, die dieselbe Bevölkerung gegen ihren eigenen verrauschten Zensus erwarten ließe: `100·Σ E|veröffentlicht(n) − n| / Σ n` über alle Zellen und Größen, mit `n` aus der Bevölkerung. Rauschregel wie im [Entwurf, Abschnitt 6.2, Schritt 3](../specs/2026-12-22-census-denoising-and-household-swap-design.md#62-baustein-2--entrauschen-in-cleancensus), dort am 23.12.2026 berichtigt: 1 → 3 mit 1/3, 2 → 3 mit 2/3, sonst 0. Ab 3 Rauschen ohne mittlere Verschiebung, eine 3 oder 4 kann zur 0 werden.

- [ ] **Step 1: Failing tests** mit denselben Zahlenbeispielen wie in CleanCensus, damit beide Umsetzungen gleich bleiben: Alter `[40, 50]` gegen `[41, 49]` mit Gewichten `[3, 1]` → 0,75. Haushalte `[30/15, 20/10]` gegen `[2.2, 2.0]` mit `[15, 10]` → 5,6604. Steigung `[40, 50, 60]` gegen `[38, 50, 62]` → 1,2. Dazu `test_missing_census_column_is_reported` (Spalte fehlt → Name steht in `summary.md`, kein Abbruch) und `test_noise_floor_of_single_households` (nur Zellen mit genau einem Haushalt → 133,33 %).
- [ ] **Step 2:** `python scripts/run_tests.py tests/test_popsim_validation_cell_yardstick.py -q` → FAIL · **Step 3:** umsetzen · **Step 4:** grün, dazu `tests/test_popsim_validation_controls.py`
- [ ] **Step 5:** Commit `Report mean age error and household-size consistency per cell`

### Task 6: Dokumentation

**Model:** Sonnet · **Effort:** medium · **Files:** ADR, Feature-Eintrag, Stufen-Eintrag, Notiz (siehe Dateitabelle)

- [ ] **Step 1:** Nächste freie ADR-Nummer über alle Branches bestimmen (`git ls-remote`, lokale Branches). ADR-0278 war am 22.12.2026 die höchste.
- [ ] **Step 2:** ADR schreiben: Entscheidung, Gründe, verworfene Wege (Alter × Geschlecht auf 1 km aus ADR-0204, größere Tauschgruppen, Neuzusammensetzen von Haushalten), offene Punkte (Reihenfolge mit PR 856 und 857). Zahlen nur als Verweis auf das spätere Laufprotokoll.
- [ ] **Step 3:** `docs/registry/features/household_swap.yml` nach dem Muster `minor_child_family_controls.yml`, `production.enabled: false`
- [ ] **Step 4:** Mechanik in `docs/codebase/notes/household-swap.md`, Stufen-Eintrag ergänzen, Kommentar am Schlüssel in `configs/base_bs.yml`
- [ ] **Step 5:** `python -m braunschweig.documentation check` → 0 FAIL, dazu `python scripts/run_tests.py tests/test_documentation_checks.py tests/test_documentation_registry.py tests/test_documentation_schema.py -q`
- [ ] **Step 6:** Commit `Document the household swap`

## Fertig, wenn

- alle genannten Tests grün sind und `python scripts/run_tests.py -q` keine neuen Fehler gegenüber `origin/main` zeigt,
- das Maßstabsmodul für den archivierten Lauf 2,30 Jahre und 6,1 % (Stadt) sowie 4,61 Jahre und 9,7 % (beide Umland-Rechtecke) liefert,
- der Tausch mit diesem Modul auf dem archivierten Lauf wiederholt ist (Ablauf: Abschnitt „Abnahme an echten Daten" der Steuerung): Stadt M1 höchstens 1,70 Jahre und M2 höchstens 3,5 %, Umland höchstens 3,40 Jahre und 6,0 %, Gebäudetyp und Eigentum/Miete höchstens das 1,25-Fache von heute,
- die Schlussprüfung keine offenen wichtigen Punkte hat.
