# v10: Haushaltsabgleich korrigieren · Umsetzungsplan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking. Pass `model` and `effort` of each task on every Agent call.

**Goal:** Der nationale Haushaltsabgleich rechnet mit den Bewohnern in privaten Haushalten und leert keine veröffentlichte Haushaltsklasse mehr. Das Ergebnis wird nach bestandener bundesweiter Abnahme als v10 zum Standard.

**Architecture:** Der Löser eines Quadratteils bekommt Untergrenzen je Zelle und Spalte. Der Rasterschritt liefert ihm den Platz ohne Heimbewohner und die Untergrenzen aus den vier veröffentlichten Haushaltstabellen. Zwei neue Versionsmarken (v8.2 für den Abgleich, v10 für den Kategorienausgleich) laufen durch die bestehenden zwei Freigabeschritte. Die abgelöste Kette v8.1 → v9 bleibt über genau einen Schalter rechenbar.

**Tech Stack:** Python 3.13, numpy, pandas, pyarrow, scipy (HiGHS), pytest, uv. Keine neue Abhängigkeit.

**Spec:** `docs/superpowers/specs/2026-12-30-v10-household-reconciliation-design.md`. Regel, Zahlen und Abnahmebedingungen stehen dort und werden hier nicht wiederholt.

## Global Constraints

- Ohne die neuen Argumente (`floors`, `protect`, `private`) ist jedes Ergebnis byte-gleich mit heute. Die Marke `v8.1_midctrl_dn` rechnet als einzige weiter mit der alten Regel.
- Platz je Zelle: `max(0, POP_TOTAL_100m_adj − Pers_ausserhalb_HH_100m-Gitter)`, fehlender Schätzwert zählt als 0.
- Untergrenze je Zelle und Spalte: `min(v8-Wert, 1.0)`, wo die veröffentlichte 100-m-Tabelle eine Zahl über null nennt, sonst 0. Sie gilt für alle 21 Spalten der vier verknüpften Haushaltstabellen.
- Nur die 21 Haushaltsspalten der 100-m-Datei ändern sich. Die bestehenden Prüfungen in `ab90_grid.check` bleiben und werden nicht gelockert.
- Keine Änderung unter `cleancensus/estimation/` und an dessen Tests.
- Die README nennt keine Versionsnamen. Keine Abbildung entfällt oder wird neu gezeichnet.
- Code, Tests, Logmeldungen und Commit-Texte englisch. Das Repository ist öffentlich: kein Guthaben, keine Server- oder Rechnernamen, keine lokalen Pfade und keine privaten Repositorys in Commits, Pull-Request-Text und Doku. Welche Modelle gearbeitet haben, steht nur in diesem Plan.
- Rechner, Ordner und Vergleichsdaten stehen in `.superpowers/sdd/2026-12-30-v10/lokale-notizen.md` im Arbeitsbaum (nicht in Git). Der Plan nennt sie „lokale Notizen".
- Commits nur lokal auf `claude/v10-households`. Gepusht wird erst in Aufgabe 9, nach bestandener Abnahme.
- Tests: `uv run pytest <Datei> -q` im Arbeitsbaum. Die ganze Suite läuft in der CI des Pull Requests.

## Modelle und Aufwand

| Aufgabe | Model | Effort | Eigene Prüfung |
|---|---|---|---|
| 1 Untergrenzen im Löser | Opus | xhigh | Opus high |
| 2 Veröffentlichte Werte der vier Tabellen | Sonnet | high | – |
| 3 Platz und Untergrenzen im Rasterschritt | Opus | xhigh | Opus high |
| 4 Versionskette, Profile, Freigabeschritt | Opus | high | – |
| 5 Abnahmewerkzeug | Sonnet | high | – |
| 6 Probelauf in der Region | Opus (Leitsitzung) | high | – |
| 7 Bundesweiter Lauf und Abnahme | Opus (Leitsitzung) | high | – |
| 8 Doku, Abbildungstabellen, Changelog | Sonnet | high | – |
| 9 Schlussprüfung des ganzen Branches | Fable | high | höchstens zwei Korrekturrunden |
| 9 Push, Pull Request, Übergabe | Opus (Leitsitzung) | high | – |

Die Leitsitzung läuft auf Opus mit Aufwand high. Sie führt die Aufgaben 6, 7 und 9 selbst aus und vergibt die übrigen an Agenten.

Zwei Fehlversuche am selben Test: bei Sonnet eine Modellstufe höher, bei Opus eine Aufwandsstufe höher. Jeder Auftrag an einen Agenten nennt die erwartete Größe (Aufgaben 1 bis 5 und 8 je etwa 40 bis 70 Werkzeugaufrufe). Wer weit darüber liegt, meldet das im Bericht und arbeitet zu Ende.

## Reihenfolge und Parallelität

`1 ∥ 2 → 3 → 4 ∥ 5 → 6 → 7 → 8 → 9`

- Die Leitsitzung führt vor Aufgabe 1 einmal `uv sync --locked` im Arbeitsbaum aus.
- Die Aufgaben 1 und 2 laufen gleichzeitig, ebenso 4 und 5. Sie berühren keine gemeinsame Datei.
- Zwei gleichzeitige Agenten arbeiten im selben Arbeitsbaum, ändern nur die Dateien ihrer Aufgabe und committen nicht. Die Leitsitzung prüft beide Ergebnisse und legt je Aufgabe einen eigenen Commit an. Der Schritt „Commit" dieser vier Aufgaben geht damit an die Leitsitzung.
- Die eigene Prüfung der Aufgaben 1 und 3 ist abgeschlossen, bevor die davon abhängige Aufgabe beginnt.
- Ab Aufgabe 6 läuft alles nacheinander.

## Review Focus

1. Heimschätzung größer als die Einwohnerzahl einer Zelle: Platz 0, kein negativer Wert (Aufgabe 3, Test 1).
2. Zelle mit Heim neben einer normalen Zelle: Der große Haushalt wandert in die normale Zelle, nicht ins Heim (Aufgabe 3, Test 2).
3. Untergrenze über dem v8-Wert, negativ oder nicht endlich: Abbruch mit klarer Meldung statt unlösbarer Optimierung (Aufgabe 1, Test 3).
4. Zelle ohne Zeile in einer der vier veröffentlichten Tabellen: keine Untergrenze, kein Abbruch (Aufgabe 2, Test 2).
5. Quelldatei ohne die Spalte der Personen außerhalb privater Haushalte: Abbruch, der die Spalte nennt (Aufgabe 3, Test 4).

## Dateien

| Datei | Aufgabe | Zweck |
|---|---|---|
| `cleancensus/ab90.py` | 1 | Untergrenzen im Löser |
| `cleancensus/ab90_inputs.py` | 2 | veröffentlichte Werte aller vier Tabellen |
| `cleancensus/ab90_grid.py` | 3 | Platz, Untergrenzen, Prüfung |
| `cleancensus/config.py`, `cleancensus/pipeline.py`, `cleancensus/ab90_release.py` | 4 | Kette, Schrittname, Freigabe |
| `config_v82.toml`, `config_v9.toml` (neu), `config_denoise.toml` | 4 | Profile |
| `tools/household_release.py` (neu) | 5 | Kennzahlen und Abnahme |
| `tests/test_ab90.py`, `tests/test_ab90_inputs.py`, `tests/test_ab90_grid.py`, `tests/test_residual_grid.py`, `tests/test_household_release.py` (neu) | 1 bis 5 | Tests |
| `README.md`, `docs/RELEASES.md`, `docs/METHOD.md`, `docs/CONFIG.md`, `CHANGELOG.md`, `tools/readme_figures/` | 8 | Doku und Abbildungstabellen |

---

### Task 1: Untergrenzen im Löser eines Quadratteils

**Model:** Opus · **Effort:** xhigh, eigene Prüfung · **Files:** Modify `cleancensus/ab90.py` (`solve_square`), Test `tests/test_ab90.py`

**Interfaces:**
- Produces: `solve_square(key: str, x: np.ndarray, fixed: np.ndarray, targets: np.ndarray, floors: np.ndarray | None = None) -> np.ndarray`. `floors` hat die Form von `x` und erfüllt `0 <= floors <= x`. Kein Wert des Ergebnisses liegt unter `floors`. Ohne `floors` ist das Ergebnis unverändert.

- [ ] **Step 1: Write the failing tests** (ans Ende von `tests/test_ab90.py`, mit dem vorhandenen `example`)

```python
def test_floor_limits_the_move_and_the_quota_uses_what_stays_attainable():
    x, fixed, targets = example(2, 4)
    floors = np.zeros_like(x)
    floors[0, 5] = .7
    # Without a floor .5 can move and the quota takes .45. With .7 kept, .3 can move and the quota takes .27.
    expected = x.copy()
    expected[:, [1, 5]] = [[.27, .73], [.73, .27]]
    np.testing.assert_allclose(solve_square("floor", x, fixed, targets, floors), expected, rtol=0, atol=1e-8)


def test_full_floor_and_cells_without_excess_stay_unchanged():
    x, fixed, targets = example(2, 4)
    np.testing.assert_allclose(solve_square("kept", x, fixed, targets, np.minimum(x, 1.)), x, rtol=0, atol=1e-8)
    x, fixed, targets = example(6, 6)
    np.testing.assert_array_equal(solve_square("no excess", x, fixed, targets, np.minimum(x, 1.)), x)


@pytest.mark.parametrize("value", [1.5, -.1, np.nan])
def test_floor_outside_the_counts_is_rejected(value):
    x, fixed, targets = example(2, 4)
    floors = np.zeros_like(x)
    floors[0, 5] = value
    with pytest.raises(ValueError, match="floor"):
        solve_square("invalid", x, fixed, targets, floors)
    with pytest.raises(ValueError, match="floor"):
        solve_square("shape", x, fixed, targets, np.zeros((1, x.shape[1])))
```

- [ ] **Step 2: Run to verify they fail**

Run: `uv run pytest tests/test_ab90.py -q`
Expected: 5 FAIL mit `TypeError` (fünftes Argument unbekannt), die 7 vorhandenen Tests bestehen.

- [ ] **Step 3: Implement `floors` in `solve_square`**

Die untere Schranke der Änderungsvariablen wird `floors - x` statt `-x`. Sie gilt damit in allen drei Stufen, weil `bounds` weitergereicht wird. Prüfung der Eingabe vor dem Lösen mit `ValueError(f"{key}: invalid floor")` bei falscher Form, nicht endlichen Werten, Werten unter 0 oder über `x + 1e-9`. Am Ende ersetzt `np.maximum(floors, result)` das Abschneiden bei 0, und ein Ergebnis unter `floors - 1e-7` löst wie bisher `RuntimeError` aus. Die beiden frühen Rückgaben bleiben.

- [ ] **Step 4: Run to verify they pass**

Run: `uv run pytest tests/test_ab90.py -q`
Expected: 12 passed.

- [ ] **Step 5: Commit**

```bash
git add cleancensus/ab90.py tests/test_ab90.py
git commit -m "Accept lower bounds per cell and category in the household solver"
```

---

### Task 2: Veröffentlichte Werte der vier Haushaltstabellen

**Model:** Sonnet · **Effort:** high · **Files:** Modify `cleancensus/ab90_inputs.py`, Test `tests/test_ab90_inputs.py`

**Interfaces:**
- Produces: `load_sizes(cells: pd.DataFrame, destatis_dir: Path) -> np.ndarray`, float64 der Form (n, 6): jede Zahl der veröffentlichten Größentabelle in Eingabereihenfolge, NaN bei Strich, leerem Feld oder fehlender Zeile. Keine Plausibilitätsauswahl.
- Produces: `load_published(cells: pd.DataFrame, destatis_dir: Path) -> np.ndarray`, bool der Form (n, 21) in der Reihenfolge von `households._CATEGORIES`: wahr, wo die veröffentlichte 100-m-Tabelle der Spalte eine Zahl über null nennt.
- Beide brauchen von `cells` nur `GITTER_ID_100m`. `load_anchors` bleibt im Verhalten unverändert.

Festlegungen:
- Die vier Archive in der Reihenfolge von `households._TOPICS` (Größe, Lebensform, Familientyp, Seniorenstatus): `Zensus2022_Groesse_des_privaten_Haushalts_in_Gitterzellen.zip` (Name der 100-m-Datei aus `destatis_csv.DESTATIS_TOTALS_ONLY`), `Typ_des_privaren_Haushalts_Lebensform.zip`, `Typ_des_privaten_Haushalts_Familien.zip`, `Seniorenstatus_eines_privaten_Haushalts.zip` (Namen aus `destatis_csv.DESTATIS_TABLES`, ohne den Ordner vor dem Dateinamen).
- Rohspalte einer Kategorie = Kategoriename ohne die Endung `destatis_csv.build_col_name("", <Dateiname>)`. Fehlt die Endung bei einer Kategorie, bricht der Import des Moduls mit `ValueError` ab. Das schützt vor einer geänderten Reihenfolge.
- Alle vier Dateien sind UTF-8 mit dem Halbgeviertstrich als Zeichen für „nicht veröffentlicht" (am 30.12.2026 geprüft). Gelesen wird wie bisher: Strich und leeres Feld fehlen, jeder andere nicht numerische, negative oder unendliche Eintrag bricht ab, eine doppelte Zeile bricht ab.
- Eine Zelle ohne Zeile in einer Tabelle hat dort keinen veröffentlichten Wert. Das ist kein Fehler.

- [ ] **Step 1: Write the failing tests** (in `tests/test_ab90_inputs.py`, `write_archive` ist vorhanden)

```python
LIVING = "Typ_des_privaren_Haushalts_Lebensform.zip"
FAMILY = "Typ_des_privaten_Haushalts_Familien.zip"
SENIOR = "Seniorenstatus_eines_privaten_Haushalts.zip"
HEADERS = {
    LIVING: "GITTER_ID_100m;x_mp_100m;y_mp_100m;Insgesamt_Haushalte;EinpersHH_SingleHH;Ehepaare;EingetrLebensp;"
            "NichtehelLebensg;AlleinerzMuetter;AlleinerzVaeter;MehrpersHHohneKernfam",
    FAMILY: "GITTER_ID_100m;x_mp_100m;y_mp_100m;Insgesamt_Haushalte;EinpersHH_SingleHH;Paare_ohneKind;Paare_mitKind;"
            "Alleinerziehende;MehrpersHHohneKernfam",
    SENIOR: "GITTER_ID_100m;x_mp_100m;y_mp_100m;Insgesamt_Haushalte;HH_nurSenioren;HH_mitSenioren;HH_ohneSenioren",
}


def write_table(destatis, archive, *rows):
    """Rows start with the cell ID. Coordinates are added, the member sits in its registered folder."""
    from cleancensus import destatis_csv
    member = destatis_csv.DESTATIS_TABLES[archive]["csv_names"]["100m"]
    lines = [HEADERS[archive], *(row.replace(";", ";0;0;", 1) for row in rows)]
    with ZipFile(destatis / archive, "w") as archive_file:
        archive_file.writestr(member, "\r\n".join(lines).encode("utf-8-sig"))


def test_sizes_return_every_numeric_entry_without_the_plausibility_gate(tmp_path):
    write_archive(tmp_path, "A;3;0;–;2;;–;1", "short;4;3;–;–;–;–;–")
    frame = pd.DataFrame({CELL: ["short", "none", "A"]})
    expected = np.array([[3, np.nan, np.nan, np.nan, np.nan, np.nan], [np.nan] * 6, [0, np.nan, 2, np.nan, np.nan, 1]])
    np.testing.assert_array_equal(ab90_inputs.load_sizes(frame, tmp_path), expected, strict=True)


def test_published_marks_positive_entries_of_all_four_tables(tmp_path):
    write_archive(tmp_path, "A;5;3;–;–;–;–;–", "B;4;0;4;–;;–;–")
    write_table(tmp_path, LIVING, "A;5;3;3;–;–;–;–;–")
    write_table(tmp_path, FAMILY, "A;5;3;–;3;–;–", "C;3;–;–;–;3;–")
    write_table(tmp_path, SENIOR, "B;4;–;0;4")
    frame = pd.DataFrame({CELL: ["C", "A", "B", "missing"]})
    expected = np.zeros((4, 21), dtype=bool)
    expected[1, [0, 6, 7, 13, 15]] = True   # A: one person, singles and married couples, singles and couples with children
    expected[2, [1, 20]] = True             # B: two persons, households without seniors. Its explicit zeros give nothing.
    expected[0, 16] = True                  # C: single parents, listed in the family table only
    np.testing.assert_array_equal(ab90_inputs.load_published(frame, tmp_path), expected, strict=True)


def test_published_rejects_duplicates_and_invalid_entries_in_any_table(tmp_path):
    write_archive(tmp_path)
    write_table(tmp_path, LIVING)
    write_table(tmp_path, SENIOR)
    frame = pd.DataFrame({CELL: ["A"]})
    write_table(tmp_path, FAMILY, "A;3;3;–;–;–;–", "A;3;–;3;–;–;–")
    with pytest.raises(ValueError, match=CELL):
        ab90_inputs.load_published(frame, tmp_path)
    write_table(tmp_path, FAMILY, "A;3;unknown;–;–;–;–")
    with pytest.raises(ValueError):
        ab90_inputs.load_published(frame, tmp_path)
```

- [ ] **Step 2: Run to verify they fail**

Run: `uv run pytest tests/test_ab90_inputs.py -q`
Expected: 3 FAIL mit `AttributeError` (`load_sizes`, `load_published`), die vorhandenen Tests bestehen.

- [ ] **Step 3: Implement `load_sizes` and `load_published`**

Den vorhandenen Generator `_published` auf Archiv, Dateiname und Spaltenliste verallgemeinern und für alle vier Tabellen verwenden. `load_anchors` ruft ihn mit den bisherigen Werten auf.

- [ ] **Step 4: Run to verify they pass**

Run: `uv run pytest tests/test_ab90_inputs.py -q`
Expected: alle bestanden, keine übersprungen.

- [ ] **Step 5: Commit**

```bash
git add cleancensus/ab90_inputs.py tests/test_ab90_inputs.py
git commit -m "Read the published counts of all four household tables"
```

---

### Task 3: Platz und Untergrenzen im Rasterschritt

**Model:** Opus · **Effort:** xhigh, eigene Prüfung · **Files:** Modify `cleancensus/ab90_grid.py`, Test `tests/test_ab90_grid.py`

**Interfaces:**
- Consumes: `solve_square(..., floors)` aus Aufgabe 1, `load_published` aus Aufgabe 2.
- Produces: `OUTSIDE = residents_outside.COLUMN`.
- Produces: `private_residents(population: np.ndarray, outside: np.ndarray) -> np.ndarray`.
- Produces: `check(x, y, fixed, starts, floors=None) -> None`, zusätzlich `ValueError("Emptied a published household count")`, wenn ein Wert von `y` mehr als `1e-6` unter `floors` liegt.
- Produces: `reconcile(cells, fixed, anchors, *, workers, cache=None, floors=None) -> np.ndarray`.
- Produces: `solve_grid(source, destatis_dir, workers, cache=None, *, protect=False) -> np.ndarray`. Mit `protect` ist Spalte 0 von `fixed` gleich `private_residents(POP, OUTSIDE)` und `floors = np.where(load_published(...), np.minimum(x, 1.0), 0.0)`. Ohne `protect` unverändert.

Festlegung: `_block` trägt die Untergrenzen als 21 weitere Spalten des Blocks. Der Schlüssel des Blockspeichers ändert sich damit von selbst.

- [ ] **Step 1: Write the failing tests** (in `tests/test_ab90_grid.py`; Importe um `OUTSIDE, RAW_POP, check, private_residents, solve_grid` aus `cleancensus.ab90_grid` und `HH_RAW` aus `cleancensus.plausibility` ergänzen)

```python
def three_cells():
    """A six-person household in A (two residents), a home in B (four of six residents), room in C."""
    x = np.zeros((3, 21))
    x[0, 5] = x[1:, 1] = 1.
    x[:, [7, 14, 20]] = 1.
    frame = pd.DataFrame(x, columns=h._CATEGORIES)
    frame[h._CELL] = ["A", "B", "C"]
    frame[h._GROUP] = "square"
    frame[ARS] = "031010000000"
    return frame, x, np.array([2., 6., 6.]), np.array([0., 4., 0.])


def fit(frame, residents, population, floors=None):
    fixed = np.column_stack([residents, np.ones(3), population, np.zeros(3)])
    return fixed, reconcile(frame, fixed, np.full((3, 6), np.nan), workers=1, floors=floors)


def test_private_residents_never_negative_and_missing_estimates_count_as_zero():
    result = private_residents(np.array([10., 5., 3.]), np.array([4., np.nan, 7.]))
    np.testing.assert_array_equal(result, [6., 5., 0.])


def test_residents_of_a_home_are_no_room_for_households():
    frame, x, population, outside = three_cells()
    # Counting everyone, the large household moves into the home. Counting private residents, it moves to C.
    np.testing.assert_allclose(fit(frame, population, population)[1][:, 5], [.1, .9, 0.], atol=1e-8, rtol=0)
    private = private_residents(population, outside)
    np.testing.assert_allclose(fit(frame, private, population)[1][:, 5], [.1, 0., .9], atol=1e-8, rtol=0)


def test_published_counts_survive_and_the_check_rejects_a_loss():
    frame, x, population, outside = three_cells()
    private = private_residents(population, outside)
    floors = np.zeros_like(x)
    floors[0, 5] = .7
    fixed, y = fit(frame, private, population, floors)
    np.testing.assert_allclose(y[:, 5], [.73, 0., .27], atol=1e-8, rtol=0)
    _, unprotected = fit(frame, private, population)
    with pytest.raises(ValueError, match="published"):
        check(x, unprotected, fixed, np.array([0]), floors)


def test_solve_grid_reads_the_outside_estimate_and_the_published_tables(tmp_path):
    from tests.test_ab90_inputs import FAMILY, LIVING, SENIOR, write_archive, write_table
    frame, x, population, outside = three_cells()
    ages = np.zeros((3, 101))
    ages[:, 30] = population
    frame[h._AGES] = ages
    frame[h._POP] = frame[RAW_POP] = population
    frame[h.HH_ADJ_100] = 1.
    frame[HH_RAW] = np.nan                     # no published total, so no anchors and no total to agree with
    frame[OUTSIDE] = [np.nan, 4., 0.]
    source = tmp_path / "grid.parquet"
    frame.to_parquet(source, index=False)
    for archive in (LIVING, FAMILY, SENIOR):
        write_table(tmp_path, archive)
    write_archive(tmp_path)
    np.testing.assert_allclose(solve_grid(source, tmp_path, 1)[:, 5], [.1, .9, 0.], atol=1e-8, rtol=0)
    np.testing.assert_allclose(solve_grid(source, tmp_path, 1, protect=True)[:, 5], [.1, 0., .9], atol=1e-8, rtol=0)
    write_archive(tmp_path, "A;3;–;–;–;–;–;3")     # the six-person class of A is published
    np.testing.assert_allclose(solve_grid(source, tmp_path, 1, protect=True), x, atol=1e-8, rtol=0)
    frame.drop(columns=OUTSIDE).to_parquet(source, index=False)
    with pytest.raises(ValueError, match=OUTSIDE):
        solve_grid(source, tmp_path, 1, protect=True)
```

- [ ] **Step 2: Run to verify they fail**

Run: `uv run pytest tests/test_ab90_grid.py -q`
Expected: Sammelfehler `ImportError` (`OUTSIDE`, `private_residents`). Nach dem Anlegen der Namen scheitern die vier neuen Tests, die vier vorhandenen bestehen.

- [ ] **Step 3: Implement**

`private_residents`, die Untergrenzen in `check`, `_block`, `reconcile` und `solve_grid` wie in den Interfaces. `solve_grid` liest `OUTSIDE` nur mit `protect` und meldet eine fehlende Spalte als `ValueError`, der den Spaltennamen enthält. Die Logzeile von `solve_grid` nennt mit `protect` zusätzlich die Zahl der Untergrenzen über null.

- [ ] **Step 4: Run to verify they pass**

Run: `uv run pytest tests/test_ab90_grid.py tests/test_ab90.py tests/test_ab90_inputs.py -q`
Expected: alle bestanden.

- [ ] **Step 5: Commit**

```bash
git add cleancensus/ab90_grid.py tests/test_ab90_grid.py
git commit -m "Fit households to private residents and keep published household counts"
```

---

### Task 4: Versionskette, Profile und Freigabeschritt

**Model:** Opus · **Effort:** high · **Files:** Modify `cleancensus/config.py:10-13,423-426`, `cleancensus/pipeline.py:999-1001`, `cleancensus/ab90_release.py`; Create `config_v82.toml`, `config_v9.toml`; Modify `config_denoise.toml`; Tests `tests/test_ab90_grid.py`, `tests/test_residual_grid.py`

**Interfaces:**
- Consumes: `solve_grid(..., protect)`, `private_residents`, `OUTSIDE` aus Aufgabe 3.
- Produces: `config.V82 = "v8.2_midctrl_dn"`, `config.V10 = "v10_midctrl_dn"`, `config.REFERENCES = {V81: V8, V9: V81, V82: V8, V10: V82}`.
- Produces: `config.balances_residuals(version_tag: str) -> bool`, wahr, wenn die Grundlage der Marke selbst eine abgeleitete Version ist (v9, v10).
- Produces: `ab90_release.protects(version_tag: str) -> bool`, falsch nur für `V81`.
- Produces: `ab90_release.write_grid(source, target, values, *, private=False)`. Mit `private` misst und prüft die Funktion die fehlenden Personen gegen `private_residents` und ergänzt die Metadaten um `"household_rule": "private_floors"`.
- `pipeline.plan`, `ab90_release.build` und `ab90_release.check_reports` wählen den Zweig über `balances_residuals` statt über `== V9`. `build` ruft `solve_grid(..., protect=protects(tag))` und `write_grid(..., private=protects(tag))`.
- Die Fehlermeldung in `load_config` zählt alle Paare aus `REFERENCES` auf.

Profile:
- `config_v9.toml`: der heutige Inhalt von `config_denoise.toml`, erste Kommentarzeile `# Superseded national release v9: residual correction of the complete v8.1 output.`
- `config_v82.toml`: Kopie von `config_v81.toml` mit `version_tag = "v8.2_midctrl_dn"`, `ab90_reference = "v8_midctrl_dn"`, Kopfkommentar: `# National household reconciliation of the complete v8 output. Households fit the residents in` / `# private households, and no published household count is emptied. Keep v8 and its manifest in data/outputs.`
- `config_denoise.toml`: `version_tag = "v10_midctrl_dn"`, `ab90_reference = "v8.2_midctrl_dn"`, im Kopfkommentar `v8.1 AB90 output` durch `v8.2 output` und `Keep v8.1` durch `Keep v8.2` ersetzen.

- [ ] **Step 1: Write the failing tests**

In `tests/test_ab90_grid.py`:

```python
CHAINS = [("config_v81.toml", "v8.1_midctrl_dn", "v8_midctrl_dn", "ab90"),
          ("config_v82.toml", "v8.2_midctrl_dn", "v8_midctrl_dn", "ab90"),
          ("config_v9.toml", "v9_ab90_midctrl_dn", "v8.1_midctrl_dn", "residuals"),
          ("config_denoise.toml", "v10_midctrl_dn", "v8.2_midctrl_dn", "residuals")]


@pytest.mark.parametrize("profile,tag,reference,step", CHAINS)
def test_every_profile_names_its_reference_and_step(profile, tag, reference, step, tmp_path):
    from cleancensus.config import balances_residuals
    cfg = load_config(ROOT / profile)
    assert (cfg.version_tag, cfg.ab90_reference) == (tag, reference)
    assert [s["name"] for s in plan(cfg)] == [step, "sanity"]
    assert balances_residuals(tag) == (step == "residuals")
    with pytest.raises(FileNotFoundError, match="reference"):
        release.build(replace(cfg, outputs_dir=tmp_path))


def test_only_the_superseded_release_keeps_the_old_rule():
    from cleancensus.config import V81, V82
    assert [release.protects(tag) for tag in (V81, V82)] == [False, True]


def test_private_deficit_gates_the_file_and_marks_the_rule(tmp_path):
    frame, x, population, outside = three_cells()
    frame[h._POP] = population
    frame[OUTSIDE] = outside
    src = tmp_path / "v8.parquet"
    frame.to_parquet(src, index=False)
    into_home, beside = x.copy(), x.copy()
    into_home[:2, [1, 5]] = [[.9, .1], [.1, .9]]
    beside[[0, 2]] = into_home[:2]
    release.write_grid(src, tmp_path / "all.parquet", into_home)
    assert "household_rule" not in read_fit(tmp_path / "all.parquet")
    with pytest.raises(ValueError, match="deficit"):
        release.write_grid(src, tmp_path / "home.parquet", into_home, private=True)
    release.write_grid(src, tmp_path / "private.parquet", beside, private=True)
    assert read_fit(tmp_path / "private.parquet")["household_rule"] == "private_floors"
```

In `tests/test_residual_grid.py` die beiden Tests `test_national_chain_and_reference_guard` und `test_report_requires_the_targeted_rules_to_pass` über `[("config_v9.toml", "config_v81.toml"), ("config_denoise.toml", "config_v82.toml")]` parametrisieren. Die festen Marken im ersten Test werden zu `prev.version_tag` und `cfg.version_tag in ("v9_ab90_midctrl_dn", "v10_midctrl_dn")`, das `match="v8.1"` zu `match=prev.version_tag`.

- [ ] **Step 2: Run to verify they fail**

Run: `uv run pytest tests/test_ab90_grid.py tests/test_residual_grid.py -q`
Expected: FAIL mit `FileNotFoundError` für `config_v82.toml` und `config_v9.toml`, `ImportError` für `balances_residuals`, `AttributeError` für `protects`, `TypeError` für `private`.

- [ ] **Step 3: Implement** Konstanten, `balances_residuals`, `protects`, `write_grid(private=...)`, die drei Zweige und die drei Profile.

- [ ] **Step 4: Run to verify they pass**

Run: `uv run pytest tests/test_ab90_grid.py tests/test_residual_grid.py tests/test_config.py tests/test_readme_figures.py tests/test_estimation_integration.py -q`
Expected: alle bestanden. Die Tests des Schätzmoduls bleiben unverändert grün.

- [ ] **Step 5: Commit**

```bash
git add cleancensus/config.py cleancensus/pipeline.py cleancensus/ab90_release.py config_v82.toml config_v9.toml config_denoise.toml tests/test_ab90_grid.py tests/test_residual_grid.py
git commit -m "Add the v8.2 and v10 releases and keep the superseded chain reproducible"
```

---

### Task 5: Abnahmewerkzeug

**Model:** Sonnet · **Effort:** high · **Files:** Create `tools/household_release.py`, Test `tests/test_household_release.py`

**Interfaces:**
- Consumes: `load_sizes`, `load_published` aus Aufgabe 2, `private_residents`, `OUTSIDE`, `RAW_POP` aus Aufgabe 3.
- Produces: `COLUMNS` (Zell-ID, `RAW_POP`, `HH_RAW`, `households._POP`, `households.HH_ADJ_100`, `OUTSIDE`, `DurchschnHHGroesse_Durchschn_Haushaltsgroesse_100m-Gitter`, die 21 Kategorien), `MIN_HOUSEHOLDS = 15`, `MAX_SHORTFALL_RATIO = 0.45`.
- Produces: `summarize(reference: pd.DataFrame, candidate: pd.DataFrame, sizes: np.ndarray, published: np.ndarray) -> dict`.
- Produces: `accept(summary: dict) -> list[str]`, die nicht bestandenen Bedingungen 1 bis 6 des Entwurfs als englische Sätze, leer bei bestandener Abnahme.
- Produces: `python -m tools.household_release --reference <100 m v8> --candidate <100 m> --raw <Ordner der Destatis-Archive> --out <json>`. Rückgabewert 1, wenn `accept` etwas meldet. Beide Dateien müssen dieselben Zellen in derselben Reihenfolge haben.

Schlüssel von `summarize`. Paare sind `[reference, candidate]`. „Bedarf" ist die Summe der sechs Größenklassen mal 1 bis 6, „privat" ist `private_residents`.

| Schlüssel | Inhalt |
|---|---|
| `cells`, `households` | Zahl der Zeilen, Summe von `HH_ADJ_100` |
| `home_cells`, `outside_residents` | Zellen mit `OUTSIDE > 0` und deren Summe |
| `comparable_cells` | Zellen mit `RAW_POP > 0` und `HH_RAW > 0` |
| `above_one`, `above_five` | vergleichbare Zellen des Kandidaten mit Bedarf minus privat über 1 und über 5 |
| `above_one_all`, `above_five_all` | dasselbe gegen `POP_TOTAL_100m_adj` |
| `shortfall_private`, `shortfall_all` | Paar: Summe des positiven Teils von Bedarf minus privat und minus alle Bewohner |
| `short_cells_gt1`, `short_cells_gt5` | Paar: Zellen des ganzen Rasters mit Bedarf minus privat über 1 und über 5 |
| `short_cells_gt1_all`, `short_cells_gt5_all` | Paar: dasselbe gegen alle Bewohner |
| `six_plus_in_home_cells` | Paar: Summe der sechsten Größenklasse in Zellen mit `OUTSIDE > 0` |
| `size_error_home`, `size_error_other` | Paar: nach Haushalten gewichteter Mittelwert von \|Bedarf / Haushalte − veröffentlichte mittlere Größe\| in Zellen mit mindestens `MIN_HOUSEHOLDS` Haushalten und veröffentlichter mittlerer Größe über 0, getrennt nach `OUTSIDE > 0` |
| `published_sizes`, `emptied_sizes`, `distance_sizes` | Zahl der Einträge von `sizes` über 0; Paar: davon unter 0,5; Paar: Summe von \|Wert − `sizes`\| |
| `published_other`, `emptied_other` | dasselbe für die Spalten 6 bis 20 mit `published` |
| `moved_share`, `moved_share_six` | halbe Summe der absoluten Änderung der sechs Größenklassen geteilt durch ihre Summe in der Grundlage; dasselbe für die sechste Klasse |

- [ ] **Step 1: Write the failing test**

```python
"""Definitions of the household release summary on three hand-computed cells."""
import numpy as np
import pandas as pd

from cleancensus import households as h
from cleancensus.ab90_grid import OUTSIDE, RAW_POP
from cleancensus.plausibility import HH_RAW
from tools import household_release as tool

AVG = "DurchschnHHGroesse_Durchschn_Haushaltsgroesse_100m-Gitter"


def frames():
    """a: short of people. b: a home with 14 of 20 residents outside households. c: unpublished."""
    ref = pd.DataFrame(0., index=range(3), columns=h._CATEGORIES)
    ref[h._CELL] = list("abc")
    ref[h._POP] = [4., 20., 12.]
    ref[OUTSIDE] = [0., 14., np.nan]
    ref[RAW_POP] = [4., 20., np.nan]
    ref[HH_RAW] = [3., 3., np.nan]
    ref[h.HH_ADJ_100] = 2.
    ref[AVG] = [2., 1.5, np.nan]
    sizes = h._CATEGORIES[:6]
    ref.loc[:, sizes] = [[0, 1, 0, 0, 0, 1], [1, 1, 0, 0, 0, 0], [0, 2, 0, 0, 0, 0]]
    ref.loc[0, h._CATEGORIES[7]] = 1.
    cand = ref.copy()                                   # the six-person household moves from a into the home
    cand.loc[:, sizes] = [[1, 1, 0, 0, 0, 0], [0, 1, 0, 0, 0, 1], [0, 2, 0, 0, 0, 0]]
    cand.loc[0, h._CATEGORIES[7]] = .2
    published_sizes = np.full((3, 6), np.nan)
    published_sizes[0, [1, 5]] = published_sizes[1, [0, 1]] = 3.
    published = np.zeros((3, 21), dtype=bool)
    published[:, :6] = published_sizes > 0
    published[0, 7] = True
    return ref, cand, published_sizes, published


def test_every_key_follows_its_definition(monkeypatch):
    monkeypatch.setattr(tool, "MIN_HOUSEHOLDS", 2)
    s = tool.summarize(*frames())
    assert (s["cells"], s["households"], s["home_cells"], s["outside_residents"]) == (3, 6., 1, 14.)
    assert (s["comparable_cells"], s["above_one"], s["above_five"]) == (2, 1, 0)
    assert (s["above_one_all"], s["above_five_all"]) == (0, 0)
    assert s["shortfall_private"] == [4., 2.] and s["shortfall_all"] == [4., 0.]
    assert s["short_cells_gt1"] == [1, 1] and s["short_cells_gt5"] == [0, 0]
    assert s["short_cells_gt1_all"] == [1, 0] and s["short_cells_gt5_all"] == [0, 0]
    assert s["six_plus_in_home_cells"] == [0., 1.]
    assert s["size_error_home"] == [0., 2.5] and s["size_error_other"] == [2., .5]
    assert (s["published_sizes"], s["emptied_sizes"], s["distance_sizes"]) == (4, [0, 2], [8., 10.])
    assert (s["published_other"], s["emptied_other"]) == (1, [0, 1])
    assert s["moved_share"] == 2 / 6 and s["moved_share_six"] == 1.
    failed = tool.accept(s)
    assert len(failed) == 5 and not any("other cells" in text for text in failed)


def test_a_candidate_within_all_limits_is_accepted():
    ref, cand, sizes, published = frames()
    s = tool.summarize(ref, cand, sizes, published)
    s.update(emptied_sizes=[2, 2], emptied_other=[1, 1], six_plus_in_home_cells=[1., 1.],
             size_error_home=[.3, .3], size_error_other=[.3, .2], shortfall_private=[100., 44.])
    assert tool.accept(s) == []
    s["shortfall_private"] = [100., 46.]
    assert len(tool.accept(s)) == 1
```

- [ ] **Step 2: Run to verify it fails**

Run: `uv run pytest tests/test_household_release.py -q`
Expected: Sammelfehler `ImportError` für `tools.household_release`.

- [ ] **Step 3: Implement** `summarize`, `accept` und `main`. `main` liest nur `COLUMNS` aus beiden Dateien, ruft `load_sizes` und `load_published` einmal auf, schreibt das JSON mit zwei Leerzeichen Einzug und gibt jede nicht bestandene Bedingung auf einer Zeile aus. Nur der Satz zur Bedingung 5 enthält die Worte `other cells`.

- [ ] **Step 4: Run to verify it passes**

Run: `uv run pytest tests/test_household_release.py -q`
Expected: 2 passed.

- [ ] **Step 5: Commit**

```bash
git add tools/household_release.py tests/test_household_release.py
git commit -m "Add the summary and acceptance check of a household release"
```

---

### Task 6: Probelauf in der Region

**Model:** Opus · **Effort:** high · **Ausführung:** Leitsitzung. Keine Datei im Repository. Ergebnisse nach `.superpowers/sdd/2026-12-30-v10/region/`.

- [ ] **Step 1: Alte Regel unverändert.** `solve_grid(<v8-Regionalauszug>, <Destatis-Ordner>, 6)` rechnen und mit den 21 Haushaltsspalten des v9-Regionalauszugs vergleichen. Expected: größte Abweichung unter `1e-4` in allen 43.660 Zellen. Sonst Stopp: Die alte Regel hat sich geändert.
- [ ] **Step 2: Neue Regel.** `solve_grid(..., 6, protect=True)`, dann `write_grid(<v8-Regionalauszug>, region/v10.parquet, values, private=True)`. Expected: läuft in etwa zwei Minuten ohne Fehler durch.
- [ ] **Step 3: Kennzahlen.** `uv run python -m tools.household_release --reference <v8-Regionalauszug> --candidate region/v10.parquet --raw <Destatis-Ordner> --out region/summary.json`. Expected: Rückgabewert 0 und die Werte der Spalte „v10-Regel" der Tabelle „Gemessene Wirkung in der Region" im Entwurf: fehlende Personen und Abstand auf 1 %, Zählwerte auf 3 % genau, veröffentlichte Werte unter 0,5 höchstens wie v8. Bei größerer Abweichung Stopp und Ursachensuche mit superpowers:systematic-debugging.
- [ ] **Step 4: Registervergleich.** Mit den Vergleichsdaten aus den lokalen Notizen den nach Haushalten gewichteten mittleren Fehler des Anteils der Einpersonenhaushalte rechnen, Braunschweig 74 Gebiete (Register 31.12.2022) und Wolfsburg 41 Gebiete (31.03.2022), Zuordnung nach Flächenanteil. Zuerst v8 und v9 nachrechnen. Expected: 3,909 und 2,480 für v8, 3,885 und 2,478 für v9, je auf 0,002 genau. Dann v10 rechnen und beide Werte nach `region/register.json` schreiben. Treffen die Kontrollwerte nach etwa 40 Werkzeugaufrufen nicht, Stopp und Meldung an den Eigentümer. Aufgabe 8 lässt den Abschnitt dann unverändert und nennt das in der Schlussmeldung.

---

### Task 7: Bundesweiter Lauf und Abnahme

**Model:** Opus · **Effort:** high · **Ausführung:** Leitsitzung, auf dem Rechenserver (lokale Notizen). Der Server wird geteilt: vor dem Start die Auslastung ansehen und die Zahl der Prozesse über `CLEANCENSUS_MAX_WORKERS` wählen, 8 bei laufenden fremden Rechnungen, sonst 20. Lange Befehle laufen dort abgekoppelt mit Logdatei. Der Stand wird mit der festen Statusabfrage aus den lokalen Notizen geprüft, nicht mit einzelnen Abfragen von Hand.

- [ ] **Step 1: Code übertragen.** Den Commit des Branches als Archiv in einen neuen Laufordner entpacken und die Commit-Nummer in `national/commit.txt` notieren.
- [ ] **Step 2: Eingaben verknüpfen.** Rohdatenordner und die sechs v8-Dateien (zwei Raster, Manifest, Konsistenzbericht, Entrauschungsbericht und -modell, Konfliktdatei) als Verknüpfungen in `data/raw` und `data/outputs` des Laufordners legen. Nichts kopieren, nichts im v8-Ordner ändern.
- [ ] **Step 3: Werkzeug an den veröffentlichten Zahlen prüfen.** `python -m tools.household_release --reference <v8> --candidate <v9> --raw <Destatis> --out national/v9.json`. Expected: die Kontrollwerte aus dem Abschnitt „Abnahme" des Entwurfs exakt, dazu die v9-Spalte seiner Tabelle. Der Rückgabewert ist hier 1, weil v9 mehrere Bedingungen verfehlt, darunter 1, 3 und 4. Stimmen die Kontrollwerte nicht, Stopp.
- [ ] **Step 4: Abgleich.** `python -m cleancensus.cli --config config_v82.toml`. Expected im Log: `229547 square parts, 258 cells without ARS`, 450 geprüfte Blöcke, eine Zeile `Minimum population deficit … -> …`, danach die bestandene Prüfung. Laufzeit etwa 30 Minuten mit 20 Prozessen, etwa 75 Minuten mit 8.
- [ ] **Step 5: Kategorienausgleich.** `python -m cleancensus.cli --config config_denoise.toml`. Expected: Schritte `residuals` und `sanity`, zusammen etwa 25 Minuten, Ausgabe `zensus2022_grid_100m_de_v10_midctrl_dn.parquet`.
- [ ] **Step 6: Abnahme.** `python -m tools.household_release --reference <v8> --candidate <v10> --raw <Destatis> --out national/summary.json`. Expected: Rückgabewert 0.
- [ ] **Step 7: Unveränderte Spalten.** Alle Spalten außer den 21 Haushaltsspalten zwischen der v9- und der v10-Datei vergleichen, spaltenweise und mit einem Prozess. Expected: gleich, fehlende Werte an denselben Stellen. Die 1-km-Datei hat dieselbe Prüfsumme wie die von v9.
- [ ] **Step 8: Region stimmt mit dem Probelauf überein.** Die 21 Haushaltsspalten der 43.660 Zellen aus `region/v10.parquet` mit der bundesweiten v10-Datei vergleichen. Expected: größte Abweichung unter `1e-6`.
- [ ] **Step 9: Belege sichern.** Größe und SHA-256 beider v10-Raster, das Manifest, den Konsistenzbericht und beide JSON-Dateien nach `national/` im Arbeitsbaum holen.

Besteht Schritt 6, 7 oder 8 nicht: Stopp. Der Standard bleibt bei v9, der Eigentümer entscheidet. Aufgabe 8 beginnt erst nach bestandener Abnahme.

---

### Task 8: Dokumentation, Abbildungstabellen, Changelog

**Model:** Sonnet · **Effort:** high · **Files:** Modify `README.md`, `docs/RELEASES.md`, `docs/METHOD.md`, `docs/CONFIG.md`, `CHANGELOG.md`, `tools/readme_figures/README.md`, `tools/readme_figures/build.py:33`, `tools/readme_figures/tables/releases.json`, `tests/test_readme_figures.py:219`; Move `docs/results/v9/residuals.csv` → `docs/results/v10/residuals.csv`; neu erzeugt `docs/assets/readme/*`

**Interfaces:**
- Consumes: `national/summary.json`, `national/v9.json`, `region/register.json`, Größe und SHA-256 aus Aufgabe 7. Jede Zahl im Text kommt aus diesen Dateien.

Stil: englisch, ganze Sätze, vorsichtige Verben, Grenzen offen genannt, keine Werbesprache. Die README vergleicht veröffentlicht mit harmonisiert und nennt keine Version.

- [ ] **Step 1: Test anpassen.** In `tests/test_readme_figures.py` das Muster zu `r"\bv(?:[6-9]|1\d)(?:\.\d)?\b|_v(?:[6-9]|1\d)|previous version|this version"` erweitern. Run: `uv run pytest tests/test_readme_figures.py -q`, Expected: bestanden (die README nennt heute keine Version).
- [ ] **Step 2: Tabelle der Abbildungen.** In `tables/releases.json` die zweiten Werte von `above_one` und `above_five` durch `above_one` und `above_five` aus `summary.json` ersetzen. In `tools/readme_figures/README.md` den Punkt zu `above_one` und `above_five` ändern: Die harmonisierte Seite zieht von `POP_TOTAL_100m_adj` die Spalte `Pers_ausserhalb_HH_100m-Gitter` ab. Datei der Kategorienprüfungen verschieben und die drei Verweise darauf anpassen (`build.py:33`, `tools/readme_figures/README.md`, `docs/RELEASES.md`).
- [ ] **Step 3: Abbildungen neu erzeugen.** Run: `uv run python -m tools.readme_figures draw`. Expected: geändert sind nur `household-gain.svg`, `household-gain-phone.svg` und `facts.json`.
- [ ] **Step 4: README.** Im Abschnitt „Can the listed households fit in the cell?": den Satz zum Vergleich so fassen, dass die angepassten Klassen mit den Bewohnern in privaten Haushalten verglichen werden, weil Personen in Heimen keinem Haushalt angehören; den Prozentwert im Alternativtext der Abbildung und die Zahl der Zellen über fünf im ganzen Raster (`short_cells_gt5`, zweiter Wert) ersetzen. Im Abschnitt „Comparison with local registers" beide Werte aus `register.json` einsetzen. Sonst nichts ändern.
- [ ] **Step 5: `docs/RELEASES.md`.** Abschnitt „Household estimates": alle Zahlen aus `summary.json`. Neu sind drei Aussagen mit Zahl: Die Anpassung rechnet mit den Bewohnern in privaten Haushalten; keine veröffentlichte Haushaltszahl, die vor dem Abgleich mindestens einen halben Haushalt hatte, liegt danach darunter; der Abstand zu den veröffentlichten Größenklassen wächst durch den Abgleich (`distance_sizes`, beide Werte). Abschnitt „Identifying the release": Datum, Bytes, SHA-256. Ein kurzer Absatz nennt die abgelöste Ausgabe vom 28.12.2026, die beiden Gründe und die Profile, mit denen sie nachrechenbar bleibt.
- [ ] **Step 6: `docs/METHOD.md`, Abschnitt „Household reconciliation".** `p_i` ist die Zahl der Bewohner in privaten Haushalten, mit Verweis auf „Residents outside private households". Ein Absatz zur Untergrenze mit der Begründung aus der Geheimhaltung (eine veröffentlichte Zahl ist nie eine echte Null). Ein Satz zur Grenze: Die beiden Altersgrenzen zählen weiter alle Bewohner.
- [ ] **Step 7: `docs/CONFIG.md`.** Befehlsblock am Anfang: `config_v82.toml` statt `config_v81.toml`. Abschnitt „National household adjustment": Profil und Marke v8.2, die beiden neuen Regeln in je einem Satz, ein Satz zur abgelösten Kette (`config_v81.toml`, `config_v9.toml`). Abschnitt „National residual correction": Marken v8.2 und v10.
- [ ] **Step 8: `CHANGELOG.md`.** Einträge `[v10]` und `[v8.2]` über `[v9]`, beide mit Datum des bundesweiten Laufs. `[v9]` und `[v8.1]` bekommen den Zusatz `superseded by v10` und `superseded by v8.2`.
- [ ] **Step 9: Tests.** Run: `uv run pytest tests/test_readme_figures.py tests/test_docs_links.py -q`. Expected: alle bestanden.
- [ ] **Step 10: Commit**

```bash
git add README.md CHANGELOG.md docs tools/readme_figures tests/test_readme_figures.py
git commit -m "Document the v10 household reconciliation and its national results"
```

---

### Task 9: Schlussprüfung, Pull Request, Übergabe

**Model:** Opus · **Effort:** high · **Ausführung:** Leitsitzung. **Schlussprüfung:** Fable · high, höchstens zwei Korrekturrunden.

- [ ] **Step 1: Schlussprüfung des Branches** gegen die Ziele, die Liste „Was nicht passieren darf" und die Abnahme des Entwurfs. Befunde gehen an den Bearbeiter der betroffenen Aufgabe zurück. Kleine Befunde werden im selben Durchgang behoben.
- [ ] **Step 2: Push und Pull Request.** `git push -u origin claude/v10-households`, danach `gh pr create --base main`. Der Eigentümer hat Branch und Pull Request am 30.12.2026 freigegeben. Der Text nennt die zwei Korrekturen, die Abnahmewerte, den Preis (Abstand zu den veröffentlichten Größenklassen) und die vier Folgearbeiten aus dem Entwurf. Die erste Zeile folgt der Vorgabe der Merge-Prüfung.
- [ ] **Step 3: Nach dem Öffnen** die Überwachung des Pull Requests einschalten und die lokale Review-Pflicht erfüllen, sobald die Merge-Prüfung sie nennt. Korrekturen daraus gehen ohne Rückfrage auf den Branch.
- [ ] **Step 4: Übergabe.** Dem Eigentümer in einfachem Deutsch berichten: was gebaut wurde, die Abnahmewerte, was offen bleibt, und der fertige Merge-Befehl. Gemergt wird vom Eigentümer.

## Abschlusskriterien

1. Alle Tests der Aufgaben 1 bis 5 und 8 bestehen, die CI des Pull Requests ist grün.
2. Die alte Regel ist unverändert (Aufgabe 6, Schritt 1).
3. Die bundesweite Abnahme ist bestanden (Aufgabe 7, Schritte 6 bis 8) und in `national/` belegt.
4. README, Ergebnisseite, Methode, Konfiguration und Changelog nennen die neue Regel, ihre Zahlen und ihren Preis. Die README nennt keine Version.
5. Die Schlussprüfung hat keinen offenen Befund.

## Nicht Teil dieses Plans

Siehe „Folgearbeiten außerhalb dieses Entwurfs" im Entwurf.
