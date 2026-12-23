# Zensus-Rauschen in CleanCensus herausrechnen · Umsetzungsplan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking. Pass `model` and `effort` of each task on every Agent call.

**Goal:** Eine abschaltbare neue Stufe schätzt Alter, Haushaltsgrößen und Haushaltszahl je 100-m-Zelle aus allen Zensustabellen, und die vorhandenen IPF-Schritte rechnen mit diesen Werten weiter.

**Architecture:** `denoise.py` enthält die Rechnung als reine Funktionen, `denoise_stage.py` liest die Dateien der Stufe `merge` und schreibt eine kleine Datei mit 21 entrauschten Spalten. `ages_100m`, `topics8_100m` und `extend_100m` ersetzen damit nur in ihrem Arbeitsspeicher die Rohwerte und vertrauen ihnen voll. Am IPF selbst ändert sich nichts.

**Tech Stack:** Python ≥ 3.13, numpy, pandas, pyarrow, pytest. Keine neue Abhängigkeit.

**Spec:** `docs/superpowers/specs/2026-12-22-census-denoising-and-household-swap-design.md` (Bausteine 1 und 2a). Steuerung und Sitzungen: `docs/superpowers/plans/2026-12-22-denoising-and-swap-overview.md`.

## Global Constraints

- Ausgeschaltet ist jedes Ergebnis byte-gleich mit heute. Vorgabe ist aus.
- `Durchschnittsalter_Durchschnittsalter` und `DurchschnHHGroesse_Durchschn_Haushaltsgroesse` sind nie Eingang der Schätzung. Am Durchschnittsalter wird gemessen, die Haushaltsgröße dient nur der Stimmigkeitsprüfung (Entwurf, Abschnitt 2).
- Ein Zielfeld ist nie sein eigener Eingang.
- Gleiche Eingaben und gleicher Startwert ergeben dasselbe Ergebnis, unabhängig von der Prozesszahl.
- Die veröffentlichten Alterstabellen und Haushaltszahlen in den Ausgabedateien bleiben Rohwerte. Entrauschte Werte wirken über die Altersspalten und die Spalten aller Haushaltstabellen, Eigentum/Miete eingeschlossen (vollständige Liste: `docs/METHOD.md`, Abschnitt 7, Schritt 7).
- Code, Tests, Logmeldungen und Commit-Texte englisch. Keine Zwischendateien im Repo-Wurzelordner.
- Rauschmodell: Standardabweichung 1,385, höchstens ±4, Varianz `sd² + 1/12`, exakte Tabelle für veröffentlichte Werte 0 bis 8, wahre Werte 0 bis 24.
- Commits nur lokal auf dem Branch des eigenen Arbeitsbaums. Kein Push ohne Freigabe.

## Modelle und Aufwand

| Aufgabe | Model | Effort | Eigene Prüfung |
|---|---|---|---|
| 1 Maßstab | Sonnet | medium | – |
| 2 Schalter und eigener Arbeitsordner | Sonnet | medium | – |
| 3 Feldliste und Rauschtabelle | Sonnet | medium | – |
| 4 Örtliches Profil und Merkmale | Opus | high | – |
| 5 Lernen und Vorhersagen | Opus | xhigh | Opus high |
| 6 Verbinden mit dem Rohwert, Gesamtfunktion | Opus | high | – |
| 7 Stufe in der Pipeline | Sonnet | medium | – |
| 8 Einbau in die drei IPF-Schritte | Opus | xhigh | Opus high |
| 9 Abnahmewerkzeug und Dokumentation | Sonnet | high | – |
| Schlussprüfung des ganzen Branches | Fable | high | höchstens zwei Korrekturrunden |

Zwei Fehlversuche am selben Test: eine Modellstufe höher, bei Opus eine Aufwandsstufe höher.

## Review Focus

1. Zelle ohne zugehöriges Kilometerquadrat: behält ihre Rohwerte, kein Absturz (Task 6).
2. Kilometerquadrat mit nur einer bewohnten Zelle: Profil kommt aus dem Umfeld, keine Division durch null (Task 4).
3. Zelle mit Einwohnern, aber ohne eine einzige veröffentlichte Klasse: endliche Werte, Alter summiert sich zur Einwohnerzahl (Tasks 6 und 8).
4. Schalter an bei vorhandenem Arbeitsordner oder vorhandener Ausgabedatei: keine Vermischung mit alten Ergebnissen (Task 2).
5. Sehr große Zelle, zum Beispiel ein Wohnheim mit 500 Personen: endliche, nicht negative Vorhersage (Task 5).

## Ausgangslage

- Testlauf auf `main` `f2246cf` an diesem Rechner: 26 Tests schlagen schon vorher fehl. 18 in `tests/test_national_age_vector.py`, weil die Datei auf dem Netzlaufwerk `T:` gefunden wird, 6 in `tests/test_verify_root_tool.py`, weil Windows hier keine symbolischen Links erlaubt, 2 weitere.
- **Vor Task 1:** im eigenen Arbeitsbaum `.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider` laufen lassen und die Namen der fehlschlagenden Tests im Fortschrittsprotokoll festhalten. „Keine neuen Fehler" heißt: höchstens diese.
- Vorlage für alle Rechenschritte: `C:/Users/bienzeisler/Documents/GitHub/cleancensus/data/work/denoise-prototype/` (`learn_final.py`, `integ2.py`, `nat_load.py`). Nur lesen, nicht übernehmen wie sie sind.

## Dateien

| Datei | Aufgabe |
|---|---|
| `cleancensus/yardstick.py` (neu) | M1, M2 und Steigung für eine Zelltabelle |
| `cleancensus/denoise.py` (neu) | Feldliste, Rauschmodell, Profil, Lernen, Vorhersagen, Verbinden |
| `cleancensus/denoise_stage.py` (neu) | Dateien lesen und schreiben, Werte in Arbeitstabellen einsetzen |
| `cleancensus/config.py`, `names.py`, `pipeline.py` | Schalter, Dateiname, Stufe |
| `cleancensus/ages_stage.py`, `topics8.py`, `stages.py` | je eine Einbaustelle |
| `tools/denoise_check.py` (neu) | Abnahme an Rohdaten für drei Testgebiete |
| `config_denoise.toml` (neu) | nationales Profil mit eingeschaltetem Schalter |

---

### Task 1: Maßstab

**Model:** Sonnet · **Effort:** medium · **Files:** Create `cleancensus/yardstick.py`, Test `tests/test_yardstick.py`

**Interfaces – Produces:**
- `mean_age_error(model_age, census_age, weight) -> float`: gewichtetes Mittel von `|model + offset - census|`, `offset` ist das gewichtete Mittel von `census - model`.
- `household_size_error(persons, households, census_size, census_households) -> float`: Prozent, `100 * Σ|persons/households - census_size|·census_households / Σ census_size·census_households`.
- `calibration_slope(model_age, census_age, weight) -> float`: Steigung der gewichteten Regression von `census` auf `model`.
- `@dataclass(frozen=True) class Yardstick: m1, m1_small, m2, slope: float; n_cells: int`
- `score(cells: pd.DataFrame, *, scope: Literal["targets", "population"]) -> Yardstick`. Spalten: `mean_age, persons, households, census_age, census_size, census_persons, census_households`. Gewicht ist `census_persons`.

Regeln für `score`: gültig sind Zellen mit `census_age > 0`, `census_persons > 0`, `persons > 0`. Bei `population` zusätzlich `census_households > 0`, `households > 0`, `census_size > 0` und `census_persons - census_size * census_households <= 10`. `m1_small`: davon `0 < census_households <= 10`. `m2`: die Zusatzbedingungen von `population` und `census_households >= 15`. `slope`: `census_persons >= 30`. Leere Auswahl ergibt `nan`.

- [ ] **Step 1: Failing tests**

```python
def test_mean_age_error_ignores_a_constant_offset():
    assert mean_age_error([40, 50], [42, 52], [1, 3]) == pytest.approx(0.0)

def test_mean_age_error_is_weighted():
    assert mean_age_error([40, 50], [41, 49], [3, 1]) == pytest.approx(0.75)

def test_household_size_error_in_percent():
    assert household_size_error([30, 20], [15, 10], [2.2, 2.0], [15, 10]) == pytest.approx(5.6604, abs=1e-3)

def test_calibration_slope():
    assert calibration_slope([40, 50, 60], [38, 50, 62], [1, 1, 1]) == pytest.approx(1.2)

def test_population_scope_drops_cells_with_many_residents_outside_households():
    # second cell: 60 inhabitants, 10 households of 2.0 -> 40 residents outside
    cells = pd.DataFrame({"mean_age": [40.0, 80.0], "persons": [40, 60], "households": [20, 10],
        "census_age": [40.0, 30.0], "census_size": [2.0, 2.0],
        "census_persons": [40, 60], "census_households": [20, 10]})
    assert score(cells, scope="population").n_cells == 1
    assert score(cells, scope="targets").n_cells == 2
```

- [ ] **Step 2:** `.venv/Scripts/python.exe -m pytest tests/test_yardstick.py -q` → FAIL (Modul fehlt)
- [ ] **Step 3:** Funktionen wie oben umsetzen
- [ ] **Step 4:** gleicher Befehl → 5 passed
- [ ] **Step 5:** Commit `feat: add the mean-age yardstick and the household-size consistency check`

### Task 2: Schalter, eigener Arbeitsordner, Dateiname

**Model:** Sonnet · **Effort:** medium · **Files:** Modify `cleancensus/config.py`, `cleancensus/names.py`, Tests `tests/test_config.py`, `tests/test_names.py`

**Interfaces – Produces:**
- `@dataclass(frozen=True) class DenoiseConfig: enabled: bool = False; noise_sd: float = 1.385; noise_max_shift: int = 4; learn_share: float = 0.09; seed: int = 4; model_path: Path | None = None`
- `Config.denoise: DenoiseConfig` (Feld mit Vorgabe `DenoiseConfig()`), gelesen aus dem TOML-Abschnitt `[denoise]`. Unbekannte Schlüssel: `ValueError`.
- `Config.work_dir`: bei `denoise.enabled` der Ordner `work_denoise` statt `work`, sonst unverändert.
- `names.work("denoise", "100m") == "09_denoise_100m.parquet"`

Regel: Ist der Schalter an und endet `version_tag` nicht auf `_dn`, bricht `load_config` mit `ValueError` ab. So überschreibt ein Lauf nie eine Datei ohne Entrauschen.

- [ ] **Step 1: Failing tests**

```python
def test_denoise_is_off_by_default(tmp_path):
    cfg = load_config(_write(tmp_path, ""))
    assert cfg.denoise.enabled is False
    assert cfg.work_dir.name == "work"

def test_denoise_uses_its_own_work_dir(tmp_path):
    cfg = load_config(_write(tmp_path, '[data]\nversion_tag = "v4_dn"\n[denoise]\nenabled = true\n'))
    assert cfg.work_dir.name == "work_denoise"
    assert cfg.denoise.noise_sd == 1.385

def test_denoise_needs_a_marked_version_tag(tmp_path):
    with pytest.raises(ValueError, match="_dn"):
        load_config(_write(tmp_path, '[data]\nversion_tag = "v3"\n[denoise]\nenabled = true\n'))

def test_denoise_rejects_unknown_keys(tmp_path):
    with pytest.raises(ValueError, match="noise_std"):
        load_config(_write(tmp_path, "[denoise]\nnoise_std = 2\n"))
```

- [ ] **Step 2:** `.venv/Scripts/python.exe -m pytest tests/test_config.py tests/test_names.py -q` → die vier neuen Tests schlagen fehl
- [ ] **Step 3:** umsetzen
- [ ] **Step 4:** gleicher Befehl → alles grün
- [ ] **Step 5:** Commit `feat: add the denoise switch with its own work directory`

### Task 3: Feldliste und Rauschtabelle

**Model:** Sonnet · **Effort:** medium · **Files:** Create `cleancensus/denoise.py`, Test `tests/test_denoise.py`

**Interfaces – Produces:**
- `@dataclass(frozen=True) class Field: base: str; unit: str` mit `unit` in `persons, households, families, buildings, dwellings`
- `POPULATION = "Einwohner_Bevoelkerungszahl"`, `TEN_YEAR` (9), `FIVE_CLASS` (5), `SIZES` (6), `HOUSEHOLDS`, `TARGETS = TEN_YEAR + FIVE_CLASS + SIZES + (HOUSEHOLDS,)`, `COUNT_FIELDS` (126 Felder, enthält `TARGETS`), `AVERAGE_FIELDS` (6 Namen), `YARDSTICK_BASES` (2 Namen)
- `column(base: str, level: str) -> str`: `f"{base}_{level}-Gitter"`
- `@dataclass(frozen=True) class Noise: sd: float = 1.385; max_shift: int = 4; gauss_from: int = 9; grid_max: int = 24` mit Eigenschaft `variance = sd**2 + 1/12`
- `published_given_true(noise: Noise) -> np.ndarray`, Form `(gauss_from, grid_max + 1)`, Zeile veröffentlicht, Spalte wahr

`COUNT_FIELDS` aus `z22.FEATURE_MAP` nach (Merkmal, Kategorie):

| unit | Felder |
|---|---|
| persons (33) | `age_long` 1–9, `age_short` 1–5, `marital_status` 1–8, `citizenship` 2, `citizenship_group` 21–24, `birth_country` 1 und 21–24, `citizens` 0 |
| households (16) | `households` 0, `household_size_group` 1–6, dazu die Destatis-Spalten Seniorenstatus (`HH_nurSenioren`, `HH_mitSenioren`, `HH_ohneSenioren`), Familientyp (`Paare_ohneKind`, `Paare_mitKind`, `Alleinerziehende`, `MehrpersHHohneKernfam`), Lebensform (`Ehepaare`, `NichtehelLebensg`) |
| families (19) | `families` 0, `family_type` 1–13, dazu Größe der Kernfamilie (`a2Personen` bis `a6Pers_und_mehr`) |
| buildings (24) | `buildings` 0, `building_size` 1–10, `building_dwellings` 1–5, `building_constr_year` 1–8 |
| dwellings (34) | `dwelling_building_size` 1–10, `dwelling_rooms` 1–7, `floor_space` 1–17 |

Die Destatis-Spalten heißen im Bestand `<Name>_Seniorenstatus_eines_privaten_Haushalts`, `<Name>_Typ_priv_HH_Familie`, `<Name>_Typ_priv_HH_Lebensform` und `<Name>_Grosse_Kernfamilie_bis6undmehrPers`. Alle übrigen Namen liefert `FEATURE_MAP` (geprüft: kein Eintrag fehlt).

`AVERAGE_FIELDS`: `foreigners_from_18`, `dwelling_space`, `inhabitant_space`, `owner_occupier`, `vacancies`, `rent_avg` (Kategorie 0).

Rauschtabelle, exakt statt simuliert: wahr 0 → 0. Wahr 1 → 3 mit 1/3, sonst 0. Wahr 2 → 3 mit 2/3, sonst 0. Ab wahr 3: Verschiebung `k = round(N(0, sd))`, auf ±`max_shift` begrenzt, Ergebnis unter 3 erscheint als 3.

**Berichtigt am 23.12.2026:** Eine wahre 3 oder 4 kann zur 0 werden. Die Regel ab wahr 3, der Wert 0,6410 im Test unten und `test_unpublished_never_exceeds_two` in Task 6 gelten nicht mehr. Maßgeblich ist der [Entwurf, Abschnitt 6.2, Schritt 3](../specs/2026-12-22-census-denoising-and-household-swap-design.md#62-baustein-2--entrauschen-in-cleancensus).

- [ ] **Step 1: Failing tests**

```python
def test_field_registry():
    assert len(COUNT_FIELDS) == 126 and len(TARGETS) == 21 and len(AVERAGE_FIELDS) == 6
    assert len({f.base for f in COUNT_FIELDS}) == 126
    assert set(TARGETS) <= set(COUNT_FIELDS)

def test_yardsticks_are_never_inputs():
    used = {f.base for f in COUNT_FIELDS} | set(AVERAGE_FIELDS)
    assert not used & set(YARDSTICK_BASES)
    assert not any(b.startswith(("AnteilUnter18", "AnteilUeber65")) for b in used)

def test_small_true_values_become_zero_or_three():
    t = published_given_true(Noise())
    assert t[0, 0] == 1.0
    assert t[[0, 3], 1] == pytest.approx([2 / 3, 1 / 3])
    assert t[[0, 3], 2] == pytest.approx([1 / 3, 2 / 3])
    assert t[1].sum() == 0 and t[2].sum() == 0
    assert t[3, 3] == pytest.approx(0.6410, abs=1e-4)
    assert t[8, 8] == pytest.approx(0.2819, abs=1e-4)

def test_noise_variance_is_two():
    assert Noise().variance == pytest.approx(2.0, abs=0.01)
```

- [ ] **Step 2:** `.venv/Scripts/python.exe -m pytest tests/test_denoise.py -q` → FAIL
- [ ] **Step 3:** umsetzen
- [ ] **Step 4:** gleicher Befehl → 4 passed
- [ ] **Step 5:** Commit `feat: add the census field registry and the noise table`

### Task 4: Örtliches Profil und Merkmale

**Model:** Opus · **Effort:** high · **Files:** Modify `cleancensus/denoise.py`, Test `tests/test_denoise.py`

**Interfaces – Produces:**
- `local_profile(own, pop, parent, parent_counts, parent_pop, parent_km, national, *, weight_km=60.0, weight_area=300.0) -> np.ndarray` mit Form `(n, K)`: erwarteter Anteil je Einwohner ohne die Zelle selbst. `parent` ist die Zeile des Kilometerquadrats, `parent_km` dessen ganzzahlige Lage `(ost, nord)` in km, `national` der Anteil je Einwohner im Bund.
- `@dataclass(frozen=True) class Features: names: tuple[str, ...]; z: np.ndarray; expected: np.ndarray; scale: np.ndarray; pop: np.ndarray; target_columns: np.ndarray`. `z` enthält zuerst die 126 Zählfelder in der Reihenfolge von `COUNT_FIELDS`, dann Durchschnittswerte, Fehlkennzeichen, Größenmerkmale und eine Eins-Spalte. `target_columns` sind die Spalten der 21 Zielfelder in `z`.
- `build_features(own, averages, parent_averages, pop, profile, parent_pop_of_cell, noise) -> Features`

Rechenregeln:
- Umfeld: `area = (max(Σ 3×3 km − own, 0) + 300·national) / (max(Σ 3×3 km Einwohner − pop, 0) + 300)`
- Profil: `(max(Quadrat − own, 0) + 60·area) / (max(Quadrat-Einwohner − pop, 0) + 60)`
- `expected = pop·profile`, `scale = sqrt(noise.variance + expected)`, `z = (own − expected) / scale`. Nicht veröffentlichte Zählwerte sind 0.
- Durchschnittswerte: Zelle minus Kilometerquadrat, auf ±60 begrenzt, fehlend → 0 plus Kennzeichen 1.
- Größenmerkmale: `log(pop)`, `log1p(Einwohner im Quadrat)`, und `30·profile` der 21 Zielfelder.

- [ ] **Step 1: Failing tests** (kleine Welt aus 3 Quadraten mit je 4 Zellen und 2 Feldern als Fixture `world`)

```python
def test_profile_never_sees_the_cells_own_value(world):
    before = local_profile(**world)
    changed = {**world, "own": world["own"].copy(), "parent_counts": world["parent_counts"].copy()}
    changed["own"][0, 0] += 5
    changed["parent_counts"][world["parent"][0], 0] += 5
    after = local_profile(**changed)
    np.testing.assert_allclose(after[0], before[0], rtol=1e-12)

def test_single_cell_square_uses_its_surroundings(world):
    # the only populated cell of its square: rest of the square is empty
    p = local_profile(**{**world, "own": world["parent_counts"][:1].copy(), "pop": world["parent_pop"][:1].copy(), "parent": np.array([0])})
    assert np.isfinite(p).all() and (p > 0).all()

def test_features_are_standardised(world):
    f = build_features(own=np.array([[14.0]]), averages=np.array([[np.nan]]), parent_averages=np.array([[5.0]]),
                       pop=np.array([40.0]), profile=np.array([[0.25]]), parent_pop_of_cell=np.array([900.0]), noise=Noise())
    assert f.expected[0, 0] == pytest.approx(10.0)
    assert f.z[0, 0] == pytest.approx(4 / np.sqrt(Noise().variance + 10))
    assert np.isfinite(f.z).all()
```

Für den letzten Test darf `build_features` mit weniger als 126 Feldern umgehen: Die Zahl der Zählfelder folgt aus `own`, `target_columns` aus einem optionalen Argument `targets` (Vorgabe: Positionen von `TARGETS`, sofern `own` 126 Spalten hat, sonst alle Spalten).

- [ ] **Step 2:** Tests laufen lassen → FAIL
- [ ] **Step 3:** umsetzen, `float32` für `z`, `float64` in den Zwischenschritten
- [ ] **Step 4:** Tests → grün
- [ ] **Step 5:** Commit `feat: add the leave-one-out profile and standardised features`

### Task 5: Lernen und Vorhersagen

**Model:** Opus · **Effort:** xhigh, eigene Prüfung · **Files:** Modify `cleancensus/denoise.py`, Test `tests/test_denoise.py`

**Interfaces:**
- Consumes: `Features`, `Noise`, `COUNT_FIELDS`, `TARGETS`
- Produces:
  - `SIZE_CLASS_EDGES = (3, 5, 7, 10, 14, 20, 30, 45, 70, 110, 200)`, `size_class(pop) -> np.ndarray` (0 bis 10, unter 3 zählt zur Klasse 0)
  - `shared_groups(own, pop, units, targets, *, min_pop=30, min_value=8, min_cells=300, min_share=0.05) -> dict[int, tuple[int, ...]]`: je Zielfeld die Felder, die zu oft dieselbe Gruppe zählen
  - `@dataclass(frozen=True) class LinearModel: names: tuple[str, ...]; targets: tuple[str, ...]; coefficients: np.ndarray; error_ratio: np.ndarray; excluded: dict[str, tuple[str, ...]]`, Koeffizienten mit Form `(11, T, F)`, `save(path)` und `load(path)` als `.npz`
  - `fit(features, own, learn, units, noise) -> LinearModel`, `learn` ist eine Bool-Maske
  - `predict(model, features) -> tuple[np.ndarray, np.ndarray]`: Vorhersage und Fehlervarianz, beide `(n, T)`
  - `hidden_value_error(prediction, own, expected, pop, noise) -> pd.DataFrame` mit Spalten `field, n, error_variance, remaining_variance`
  - `class SharedNoiseError(ValueError)`

Rechenregeln:
- `shared_groups` vergleicht nur Felder derselben `unit`. Mit `d = Ziel − Feld` in Zellen mit beiden Werten ≥ 8: `share = P(d=0) − 1,05·(P(d=1) + P(d=−1))/2`. Ausgeschlossen ab 0,05 und mindestens 300 Zellen. Erwartet an den Rohdaten: genau 20–29 ↔ 18–29 (0,25) und 2-Personen-Haushalte ← `Paare_ohneKind` (0,12).
  - **Berichtigt am 22.12.2026:** Der Vergleich nur innerhalb derselben `unit`, die Formel für `share` und die Erwartung „genau“ zwei Paare gelten nicht mehr, ebenso die Signatur von `shared_groups` oben und der Test `test_shared_groups_needs_the_same_unit` unten. Maßgeblich ist der [Entwurf, Abschnitt 6.2, Schritt 2](../specs/2026-12-22-census-denoising-and-household-swap-design.md#62-baustein-2--entrauschen-in-cleancensus).
- Je Klasse und Zielfeld Ridge-Regression von `z[:, Ziel]` auf alle übrigen Spalten außer den ausgeschlossenen. In Klassen unter 30 Einwohnern sind zusätzlich alle Felder der anderen Alterstabelle ausgeschlossen. Regularisierung `20 + 0,002·Lernzellen der Klasse` auf der Diagonalen. Eine Gram-Matrix je Klasse, daraus je Zielfeld der passende Ausschnitt.
- Vorhersage: `max(expected + scale·(z·β), 0)`.
- `error_ratio`: je Klasse und Zielfeld `max(Σ((Vorhersage − Wert)² − 2·(1 − exp(−expected))) / Σ expected, 0,02)` auf den Lernzellen, mit `noise.variance` statt der 2. Fehlervarianz einer Zelle: `error_ratio·expected`.
- `hidden_value_error`: Zellen ab 30 Einwohnern und `expected ≥ 8`. `error_variance = mean((Vorhersage − Wert)²) − noise.variance`, `remaining_variance = v·nv/(v + nv)`. Bei mindestens 150 Zellen und `error_variance < 0` wird `SharedNoiseError` mit Feldnamen ausgelöst.

- [ ] **Step 1: Failing tests**

```python
def test_own_value_has_no_weight(fitted):
    model, features = fitted
    for j, col in enumerate(features.target_columns):
        assert np.all(model.coefficients[:, j, col] == 0.0)

def test_prediction_ignores_the_own_value(fitted):
    model, features = fitted
    z = features.z.copy(); z[:, features.target_columns[0]] += 10
    a, _ = predict(model, features)
    b, _ = predict(model, replace(features, z=z))
    np.testing.assert_array_equal(a[:, 0], b[:, 0])

def test_shared_groups_needs_the_same_unit():
    rng = np.random.default_rng(0); n = 4000
    a = rng.integers(8, 30, n).astype(float); b = a + rng.integers(-5, 6, n); same = rng.random(n) < 0.2
    b[same] = a[same]; own = np.column_stack([a, np.maximum(b, 8)]); pop = np.full(n, 60.0)
    assert shared_groups(own, pop, ("households", "households"), (0,)) == {0: (1,)}
    assert shared_groups(own, pop, ("households", "families"), (0,)) == {}

def test_negative_error_variance_is_an_alarm():
    own = np.full((200, 1), 20.0); exp = np.full((200, 1), 20.0); pop = np.full(200, 60.0)
    with pytest.raises(SharedNoiseError, match="Unter10"):
        hidden_value_error(own.copy(), own, exp, pop, Noise(), fields=("Unter10_Alter_in_10er-Jahresgruppen",))

def test_very_large_cell_gets_a_finite_prediction(fitted):
    model, f = fitted
    big = replace(f, pop=np.full_like(f.pop, 500.0))
    value, variance = predict(model, big)
    assert size_class(np.array([500.0]))[0] == 10
    assert np.isfinite(value).all() and (value >= 0).all() and (variance > 0).all()

def test_model_round_trip(fitted, tmp_path):
    model, f = fitted
    model.save(tmp_path / "m.npz")
    np.testing.assert_array_equal(predict(LinearModel.load(tmp_path / "m.npz"), f)[0], predict(model, f)[0])
```

`hidden_value_error` bekommt dafür das Schlüsselwort `fields: Sequence[str] = Namen von TARGETS`. Die Fixture `fitted` baut 6.000 künstliche Zellen, deren Felder gemeinsam von zwei verborgenen Größen abhängen, plus unabhängiges Rauschen.

- [ ] **Step 2:** Tests → FAIL · **Step 3:** umsetzen · **Step 4:** Tests → grün
- [ ] **Step 5:** Commit `feat: predict each census value from all other tables`
- [ ] **Step 6: Eigene Prüfung** (Opus, high): Fließt der eigene Wert irgendwo ein, auch über Profil, Größenmerkmale oder `error_ratio`? Stimmen Vorzeichen und Rauschabzug?

### Task 6: Verbinden mit dem Rohwert, Gesamtfunktion

**Model:** Opus · **Effort:** high · **Files:** Modify `cleancensus/denoise.py`, Create `tests/_synthetic_census.py`, Test `tests/test_denoise.py`

**Interfaces – Produces:**
- `combine(prediction, variance, published, noise) -> np.ndarray`: mit `v = max(variance, 0,05 + 0,1·prediction)`. Ab 9: `(prediction/v + y/nv)/(1/v + 1/nv)`. Darunter Erwartungswert über `published_given_true` mit Vorwissen `exp(−(n − prediction)²/(2v))`, n = 0…24.
- `mix_small_cells(estimate, published, pop, households, *, below=6, raw_weight=0.5) -> np.ndarray` je Alterstabelle: in Zellen unter 6 Einwohnern oder ohne veröffentlichte Haushalte halb Schätzung, halb Rohwert, beide vorher auf `pop` skaliert. Ohne veröffentlichte Klasse bleibt die Schätzung.
- `@dataclass(frozen=True) class DenoiseResult: values: pd.DataFrame; model: LinearModel; report: dict`
- `denoise_cells(cells, parents, noise, *, learn_share, seed, model=None, exclude_from_learning=None) -> DenoiseResult`. `cells` und `parents` tragen die Spalten der Stufe `merge` und die ID-Spalten, `exclude_from_learning` ist eine Bool-Maske über die Zeilen von `cells`. `values` hat die Zeilen von `cells`, die Spalten `GITTER_ID_100m` und die 21 Rohnamen auf 100 m.

Regeln: Haushaltszahl und Größen bleiben 0, wo keine Haushalte veröffentlicht sind. Zellen ohne Kilometerquadrat behalten Rohwerte. Gelernt wird auf Quadraten, deren Zufallszahl aus `default_rng(seed)` in sortierter ID-Reihenfolge unter `learn_share` liegt. Vorhersage in Blöcken von 250.000 Zellen. `report` enthält die Tabelle aus `hidden_value_error`, die ausgeschlossenen Paare, Zellzahlen und die Zahl der Zellen mit halbem Rohwert.

`tests/_synthetic_census.py`: `make_census(seed, n_squares=300, cells_per_square=12) -> tuple[truth, cells, parents]`. Haushalte aus wenigen Typen mit Alter und Größe, Mischung je Zelle verschieden, daraus alle 126 Felder (nicht sinnvoll ableitbare Felder dürfen 0 sein). **Rauschen je Gruppe:** Die Abweichung hängt nur von der Menge der gezählten Personen, Haushalte, Familien, Gebäude oder Wohnungen ab. Gleiche Menge, gleiche Zahl.

- [ ] **Step 1: Failing tests**

```python
def test_combine_weights_by_precision():
    out = combine(np.array([[12.0]]), np.array([[3.4]]), np.array([[14.0]]), Noise())
    assert out[0, 0] == pytest.approx(13.26, abs=0.01)

def test_combine_small_values_stay_possible():
    out = combine(np.array([[0.2, 1.0]]), np.array([[0.3, 0.5]]), np.array([[0.0, 3.0]]), Noise())
    assert 0 <= out[0, 0] < 1 and 1 < out[0, 1] < 3

def test_unpublished_never_exceeds_two():
    assert combine(np.array([[9.0]]), np.array([[4.0]]), np.array([[0.0]]), Noise())[0, 0] <= 2

def test_same_group_gets_the_same_number():
    truth, cells, _ = make_census(1)   # cells where nobody is 10-17: "under 18" equals "under 10"
    q = truth["none_10_to_17"]
    assert (cells.loc[q, U18] == cells.loc[q, U10]).all()

def test_denoising_moves_towards_the_truth():
    truth, cells, parents = make_census(2)
    out = denoise_cells(cells, parents, Noise(), learn_share=0.5, seed=4).values
    for cols in (SIZE_COLUMNS, TEN_YEAR_COLUMNS):
        raw = rmse(cells[cols].fillna(0), truth[cols]); new = rmse(out[cols], truth[cols])
        assert new < 0.9 * raw

def test_cell_without_square_keeps_its_raw_values():
    _, cells, parents = make_census(3)
    gone = cells["GITTER_ID_1km"].iloc[0]
    out = denoise_cells(cells, parents[parents["GITTER_ID_1km"] != gone], Noise(), learn_share=0.5, seed=4).values
    q = (cells["GITTER_ID_1km"] == gone).to_numpy()
    np.testing.assert_array_equal(out.loc[q, TEN_YEAR_COLUMNS], cells.loc[q, TEN_YEAR_COLUMNS].fillna(0))

def test_cell_without_any_published_class_gets_finite_ages():
    _, cells, parents = make_census(3)
    cells.loc[5, TEN_YEAR_COLUMNS + FIVE_CLASS_COLUMNS] = np.nan
    out = denoise_cells(cells, parents, Noise(), learn_share=0.5, seed=4).values
    row = out.loc[5, TEN_YEAR_COLUMNS].to_numpy(float)
    assert np.isfinite(row).all() and row.sum() > 0

def test_result_does_not_depend_on_row_order():
    _, cells, parents = make_census(4)
    a = denoise_cells(cells, parents, Noise(), learn_share=0.5, seed=4).values.set_index("GITTER_ID_100m")
    b = denoise_cells(cells.sample(frac=1, random_state=1), parents, Noise(), learn_share=0.5, seed=4).values.set_index("GITTER_ID_100m")
    pd.testing.assert_frame_equal(a.sort_index(), b.sort_index(), rtol=1e-9)
```

- [ ] **Step 2:** Tests → FAIL · **Step 3:** umsetzen · **Step 4:** Tests → grün, Laufzeit der Datei unter 60 Sekunden
- [ ] **Step 5:** Commit `feat: combine prediction and published value`

### Task 7: Stufe in der Pipeline

**Model:** Sonnet · **Effort:** medium · **Files:** Create `cleancensus/denoise_stage.py`, Modify `cleancensus/pipeline.py`, Tests `tests/test_denoise_stage.py`, `tests/test_pipeline.py`

**Interfaces – Produces:**
- `run_denoise(cfg) -> None`: liest `01_merge_100m` und `01_merge_1km` (nur benötigte Spalten), ergänzt die Eltern-ID mit `ingest_totals.add_parent_ids_for_level`, ruft `denoise_cells` und schreibt `09_denoise_100m.parquet`, `09_denoise_model.npz`, `09_denoise_report.json` nach `cfg.work_dir`. Mit `cfg.denoise.model_path` wird das Modell geladen statt gelernt.
- `denoise_complete(cfg) -> bool`: alle drei Dateien vorhanden
- `apply_denoised(frame, cfg, columns) -> pd.DataFrame`: Kopie von `frame`, in der `columns` durch die entrauschten Werte ersetzt sind, zugeordnet über `GITTER_ID_100m`. Spalten, die mit `Insgesamt_Haushalte_` beginnen, bekommen immer die entrauschte Haushaltszahl. Fehlt eine ID: `KeyError` mit Anzahl und erster ID.
- Stufe `denoise` in `REGISTRY` direkt nach `merge`, `deps=("merge",)`, aktiv bei `cfg.denoise.enabled`. `ages_100m`, `topics8_100m` und `extend_100m` bekommen `denoise` als zusätzliche Abhängigkeit.

- [ ] **Step 1: Failing tests** (Fixture `stage_cfg`: `make_census` als `01_merge_*`-Dateien in `tmp_path`, Schalter an)

```python
def test_stage_writes_its_three_files(stage_cfg):
    assert not denoise_complete(stage_cfg)
    run_denoise(stage_cfg)
    assert denoise_complete(stage_cfg)
    report = json.loads((stage_cfg.work_dir / "09_denoise_report.json").read_text(encoding="utf-8"))
    assert {"hidden_values", "excluded_pairs", "cells", "mixed_cells"} <= set(report)

def test_saved_model_gives_the_same_values(stage_cfg):
    run_denoise(stage_cfg); first = pd.read_parquet(stage_cfg.work_dir / "09_denoise_100m.parquet")
    again = replace(stage_cfg, denoise=replace(stage_cfg.denoise, model_path=stage_cfg.work_dir / "09_denoise_model.npz"))
    run_denoise(again)
    pd.testing.assert_frame_equal(first, pd.read_parquet(again.work_dir / "09_denoise_100m.parquet"))

def test_values_are_matched_by_id(stage_cfg):
    run_denoise(stage_cfg); values = pd.read_parquet(stage_cfg.work_dir / "09_denoise_100m.parquet")
    frame = values.sample(frac=1, random_state=2).reset_index(drop=True)
    out = apply_denoised(frame.assign(**{SIZE_COLUMNS[0]: -1.0}), stage_cfg, SIZE_COLUMNS[:1])
    np.testing.assert_allclose(out[SIZE_COLUMNS[0]], frame[SIZE_COLUMNS[0]])

def test_missing_ids_are_named(stage_cfg):
    run_denoise(stage_cfg)
    with pytest.raises(KeyError, match="nope"):
        apply_denoised(pd.DataFrame({"GITTER_ID_100m": ["nope"], SIZE_COLUMNS[0]: [1.0]}), stage_cfg, SIZE_COLUMNS[:1])
```

In `test_pipeline.py`: `"denoise"` steht in `STAGE_NAMES` direkt nach `"merge"`, und `plan(load_config(...))` ohne Schalter liefert dafür `skip-disabled`.
- [ ] **Step 2:** `.venv/Scripts/python.exe -m pytest tests/test_denoise_stage.py tests/test_pipeline.py tests/test_stage_scheduler.py -q` → neue Tests rot
- [ ] **Step 3:** umsetzen · **Step 4:** gleicher Befehl → grün
- [ ] **Step 5:** Commit `feat: add the denoise stage`

### Task 8: Einbau in die drei IPF-Schritte

**Model:** Opus · **Effort:** xhigh, eigene Prüfung · **Files:** Modify `cleancensus/ages_stage.py` (`run_ages_100m`), `cleancensus/topics8.py` (`run_topics8_100m`, `run_topics8_100m_stage`), `cleancensus/stages.py` (`run_stage_b`), Test `tests/test_denoise_integration.py`

**Interfaces – Consumes:** `apply_denoised(frame, cfg, columns)`

Änderungen, jeweils nur bei `getattr(cfg, "denoise", DenoiseConfig()).enabled`:
- `run_ages_100m`: Vor `downscale_single_years` die 14 Altersspalten in `df100_child_ok` ersetzen und `trust_threshold=0.0` übergeben (Gewicht 1 für den Zellwert). Die geschriebene Tabelle entsteht weiter aus `df100` mit Rohspalten.
- `run_topics8_100m` bekommt `cfg=None`, `run_topics8_100m_stage` reicht seine Konfiguration durch. Ist der Schalter an: sechs Größenspalten und alle Spalten, die mit `Insgesamt_Haushalte_` beginnen, in `df100_min` ersetzen (letztere mit der entrauschten Haushaltszahl), und die Vorgabe `Haushaltsgroesse` mit `TrustBlend(w_min=1.0)` rechnen (`dataclasses.replace`). Andere Themen behalten ihr Vertrauen.
- `run_stage_b`: `GITTER_ID_100m` mitladen und alle geladenen Spalten mit `Insgesamt_Haushalte_` durch die entrauschte Haushaltszahl ersetzen.
- Verwaiste Zellen laufen durch die vorhandene Ersatzrechnung wie heute.

- [ ] **Step 1: Failing tests**

```python
def test_switched_off_is_bitwise_identical(small_pipeline):        # ages, topics8, extend on a small fixture
    assert_bitwise_equal(small_pipeline(denoise=None), small_pipeline(denoise=DenoiseConfig()))

def test_margins_still_hold(small_pipeline):
    out, parents = small_pipeline(denoise=DenoiseConfig(enabled=True))
    assert_close(out[AGE_COLS].sum(axis=1), out["POP_TOTAL_100m_adj"], rel=2e-4)
    assert_close(out[SIZE_COLUMNS].sum(axis=1), out[HH_TOTAL_ADJ], rel=2e-4)
    assert_close(out.groupby("GITTER_ID_1km")[SIZE_COLUMNS].sum(), parents[SIZE_COLUMNS_1KM], abs=1e-2)

def test_all_household_tables_share_one_household_total(small_pipeline):
    out, _ = small_pipeline(denoise=DenoiseConfig(enabled=True))
    totals = out[[c for c in out if c.startswith("Insgesamt_Haushalte_") and c.endswith("_adj")]]
    assert totals.shape[1] >= 4
    assert_close(totals.max(axis=1), totals.min(axis=1), rel=1e-3)

def test_published_age_columns_stay_raw(small_pipeline):
    out, _ = small_pipeline(denoise=DenoiseConfig(enabled=True))
    pd.testing.assert_frame_equal(out[AGE_TABLE_COLUMNS], small_pipeline.merged[AGE_TABLE_COLUMNS])

def test_ages_sum_to_the_population_without_any_published_class(small_pipeline):
    out, _ = small_pipeline(denoise=DenoiseConfig(enabled=True), blank_cell=5)
    assert out[AGE_COLS].iloc[5].sum() == pytest.approx(out["POP_TOTAL_100m_adj"].iloc[5], rel=2e-4)
```

- [ ] **Step 2:** `.venv/Scripts/python.exe -m pytest tests/test_denoise_integration.py -q` → FAIL
- [ ] **Step 3:** umsetzen
- [ ] **Step 4:** neue Tests grün, dazu unverändert grün: `tests/test_ages_parallel_equivalence.py tests/test_ages_split_equivalence.py tests/test_topic_chunk_equivalence.py tests/test_harmonization.py tests/test_topics8.py tests/test_stages.py`
- [ ] **Step 5:** Commit `feat: let the IPF steps use the denoised cell values`
- [ ] **Step 6: Eigene Prüfung** (Opus, high): Ist der ausgeschaltete Weg wirklich unverändert? Kann eine Zeile den Wert einer anderen Zelle bekommen?

### Task 9: Abnahmewerkzeug, Profil, Dokumentation

**Model:** Sonnet · **Effort:** high · **Files:** Create `tools/denoise_check.py`, `config_denoise.toml`, Modify `docs/METHOD.md`, `docs/CONFIG.md`, `docs/DATA.md`, `CHANGELOG.md`, Test `tests/test_denoise_check.py`

**Interfaces – Produces:** `python -m tools.denoise_check --raw data/raw --out data/outputs/denoise-check`. Rückgabewert 0, wenn alle Grenzen eingehalten sind, sonst 1.

Ablauf: Rohtabellen spaltenweise aus `data/raw/z22/{100m,1km}` und den vier Destatis-ZIPs lesen (Muster `nat_load.py`), `denoise_cells` mit `exclude_from_learning` für das Untersuchungsgebiet, danach `downscale_single_years` und der Größenschritt einmal mit Rohwerten wie heute und einmal mit entrauschten Werten. Kilometerwerte sind die veröffentlichten 1-km-Tabellen, das Einzelaltersprofil kommt aus `national_age_vector.csv`. Bewertung mit `yardstick.score(scope="targets")`.

| Gebiet (EPSG:3035, Meter) | x | y | M1 höchstens |
|---|---|---|---:|
| Stadt | 4348000–4368000 | 3234000–3254000 | 1,25 |
| Raum Gifhorn | 4330000–4372000 | 3262000–3300000 | 2,80 |
| Südosten | 4366000–4400000 | 3205000–3240000 | 2,55 |
| vom Lernen ausgeschlossen | 4320000–4410000 | 3180000–3310000 | – |

Weitere Grenzen: verbleibende Varianz höchstens 1,5 für unter 18, 30–49, 50–64, ab 65, 1- bis 3-Personen-Haushalte und Haushaltszahl, höchstens 2,0 für 18–29. In Zellen ohne veröffentlichte Haushalte mit mindestens einer veröffentlichten Klasse: M1 höchstens wie beim Rohwert, über die Zellen aller drei Gebiete zusammen gerechnet (Einzelwerte nur als Hinweis; siehe [Abschnitt 7 des Entwurfs](../specs/2026-12-22-census-denoising-and-household-swap-design.md#7-abnahme-je-baustein)). Prototyp zum Vergleich: 1,16 / 2,58 / 2,37.

- [ ] **Step 1: Failing tests**

```python
def test_check_fails_when_a_limit_is_broken():
    assert verdict({"city": 1.16, "gifhorn": 2.58, "south_east": 2.37}, remaining={"Unter18": 1.07}) == []
    assert verdict({"city": 1.40, "gifhorn": 2.58, "south_east": 2.37}, remaining={"Unter18": 1.07}) == ["city: M1 1.40 > 1.25"]

def test_box_selection_uses_cell_centres():
    assert in_box(x=4348050, y=3234050, box=BOXES["city"]) and not in_box(x=4347950, y=3234050, box=BOXES["city"])
```
- [ ] **Step 2:** Test → FAIL · **Step 3:** Werkzeug umsetzen · **Step 4:** Test → grün
- [ ] **Step 5:** `config_denoise.toml`: Kopie von `config_mid_controls.toml` mit `version_tag = "v4_midctrl_dn"` und `[denoise] enabled = true`
- [ ] **Step 6:** Dokumentation: Verfahren in Worten und Formeln (METHOD), Schalter (CONFIG), neue Dateien (DATA), Eintrag unter `[Unreleased]` (CHANGELOG). Jede Zahl nur an einer Stelle.
- [ ] **Step 7:** Commit `feat: add the raw-data acceptance check and document denoising`

## Fertig, wenn

- alle Tests der Tasks 1 bis 9 grün sind und keine neuen Fehler gegenüber der Ausgangslage auftreten,
- `tools/denoise_check.py` auf den Rohdaten Rückgabewert 0 liefert,
- die Schlussprüfung keine offenen wichtigen Punkte hat.

Der nationale Lauf mit `config_denoise.toml` gehört nicht zu diesem Plan. Er braucht rund 46 GB Arbeitsspeicher und wird in der Steuerung freigegeben.
