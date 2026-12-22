# CleanCensus · Implementierungsplan für die gemeinsame Harmonisierung

> Umsetzung auf `codex/joint-harmonization-bs`. Der Nutzer hat für klar getrennte Aufgaben frische Sitzungen mit Sol und Astra beauftragt. Kein Full Run.

## Modelle und Sitzungen

| Arbeit | Modell oder Sitzung | Abgrenzung |
|---|---|---|
| 1–2 · Prüfregeln und Hierarchien | GPT-6.2-Sol, eigener Kontext | `consistency.py`, `hierarchy.py` und Modultests |
| 3–4 · Haushalte und Altersgrenzen | GPT-6.3-Astra, eigener Kontext | `households.py`, Optimierungsmodell und Grenzfälle |
| Numerische Prüfung der Altersgrenzen | GPT-6.3-Astra, neuer Kontext | Gemeldete Unlösbarkeit prüfen und mit identischen Nebenbedingungen reproduzieren |
| 5 · Gebäude | GPT-6.2-Sol, eigener Kontext | `buildings.py` und Kapazitätstests |
| Datenzugriff, 6 und Variante C | Hauptsitzung | Quelle und Gebiet nachweisen, integrieren, rechnen, auswerten |
| Methodische Gegenprüfung | GPT-6.3-Astra, frischer Kontext | Vergleichsmaßstab, Quoten und Datenfluss unabhängig prüfen |

Die Sitzungen arbeiten nur in den jeweils aufgeführten Dateien. Keine weitere Delegation. Für reproduzierbare Rechenarbeit laufen lokale Skripte und keine Modellaufrufe je Zelle.

**Ziel** ist ein reproduzierbarer Vergleich in Braunschweig, der alle fünf Arbeitspakete prüft und den Nutzen jedes Eingriffs separat zeigt.

**Architektur** · Die vorhandene IPF-Verteilung bleibt die Referenz. Eine getrennte Pilotfunktion liest vollständige Gruppen von 100-m-Zellen, korrigiert nur die betroffenen Spalten und schreibt separate Ergebnisse für 100 m und 1 km. Alle Verfahren durchlaufen dieselben Prüfungen.

**Technik** · Python ≥ 3.13, NumPy, pandas, PyArrow, pytest, bestehende `TopicSpec` und `rake_to_margins`. Für lineare Programme [SciPy mit HiGHS](https://docs.scipy.org/doc/scipy-1.16.0/reference/optimize.linprog-highs.html) nutzen. SciPy ist jetzt als direkte Abhängigkeit deklariert. Maschinelles Lernen bleibt ein separater Versuch.

**Grundlage** · [Abgestimmter Entwurf mit Rechenbeispielen](../specs/2026-12-21-joint-harmonization-design.md), Codebasis `fc19c6d`.

## Stand nach dem Versuch

[Ergebnisse, Datenpfade, Befehle und Grenzen](../../JOINT_PILOT_REPORT.md) · Alle fünf fachlichen Schritte sind als Pilot umgesetzt. Die 5.132 Stadtzellen werden gegen das MiD-Archiv und gegen einen zusätzlichen Tausch der vorhandenen Haushalte geprüft. Die 2.210 Zellen der drei historischen PopulationSim-Läufe bilden einen getrennten Versuch. Das Standardprofil bleibt unverändert.

Der reale Archivstand enthält 11 der 17 im Profil erwarteten Tabellen. Die beiden benötigten Gebäudetabellen werden regional aus den Rohdaten aufbereitet. Drei Starts für C prüfen die Stabilität bei wechselnder Auswahl. Die Prüfung mit Astra hat die Zwischenstufe ohne Altersbedingungen, die Zufallsverteilung ohne feste Größenklassen und den Vergleich auf sechs gemeinsamen Altersgruppen je Geschlecht veranlasst. Nicht verfügbare unabhängige 100-m-Kreuztabellen und fehlende Messungen des Speichermaximums für einzelne frühe Läufe sind im Bericht vermerkt. Die optionale ML-Prognose bleibt ein eigener Versuch.

## Umfang und Reihenfolge

| Schritt | Liefert | Aufwand |
|---|---|---|
| 1. Bestandsaufnahme und Audit | Vergleich für alle 22 Themen, auch bei unvollständigen Profilen | gering bis mittel |
| 2. Geburtsland | Zwei getrennte Hierarchieebenen, gleiche Prüfung für Staatsangehörigkeitsgruppen | gering bis mittel |
| 3. Haushalte | Einheitliche Kategorien in vier Tabellen | mittel |
| 4. Größe × Alter | Machbarkeit bei festen Einwohner-, Haushalts- und Alterswerten | anspruchsvoll |
| 5. Gebäude × Wohnungen | Gemeinsame räumliche Abstimmung mit getrennten Beständen | mittel |
| 6. Vergleich | Entscheidung pro Eingriff, danach höchstens drei PopulationSim-Teilrechnungen je ausgewählter Variante | abhängig von Daten |
| Option KI | Ein räumlicher Blindtest, sofern belastbare Vergleichswerte vorliegen | separat |

**Schnellster belastbarer Zwischenstand nach 1–3** · Ein echtes Quadrat und die zwei Archivzeilen reichen für den ersten Nachweis. Schritt 4 folgt vor der breiten Auswertung, weil er die größte methodische Unsicherheit enthält. Schritt 5 ist unabhängig von Schritt 4 prüfbar.

**Datenstand bei der Planung** · Im aktuellen Checkout liegen unter `data/` nur Platzhalter. Die 22 Destatis-Archive sind im separaten lokalen CleanCensus-Checkout vorhanden. Für den realen Zellvergleich sind die zueinander passenden 100-m- und 1-km-Dateien sowie die Rohwerte vor der Normalisierung erforderlich. Die archivierten Summen der früheren PopulationSim-Läufe reichen dafür allein nicht aus.

## Verbindliche Grenzen

- In jeder 100-m-Zelle bleiben `POP_TOTAL_100m_adj`, die Haushaltszahl `HH_ADJ_100` aus `cleancensus/tenure.py` und alle Alterswerte einschließlich der Aufteilung nach Geschlecht unverändert. IDs, Zeilenfolge und unbeteiligte Spalten erhalten. Keine Einzelrundung.
- Die Anzahl der Zellen mit mehr Haushalten als Einwohnern kann auf diesem Eingabestand **nicht sinken**. Das ist eine Kontrollgröße. Gemessen wird, ob die Haushaltsstruktur darüber hinaus vermeidbare Konflikte erzeugt.
- Pilotdateien ausschließlich unter `data/outputs/joint-pilot/<variant>/`. Keine Änderung des Standardprofils, kein Überschreiben des Caches, keine neue nationale Berechnung und kein PopulationSim-Full-Run.
- Je Aufgabe den genannten Test zuerst schreiben, mit `uv run pytest -q <Testdatei>` den erwarteten Fehler belegen, minimal implementieren und denselben Test bis zum Erfolg wiederholen. Änderungen je fachlichem Schritt getrennt prüfen. Bestehende Referenzkopien in `tests/reference/` bleiben unangetastet.

## Besonders wichtige Fehlerfälle

| Fall | Nachweis |
|---|---|
| Veröffentlichte Null, Geheimhaltungszeichen, fehlende Zeile oder schon zusammengeführte Null | Schritt 1 trennt den Status und meldet unbekannte Herkunft. |
| Positive Auslandssumme ohne veröffentlichte Untergruppen | Schritt 2 erhält die Summe und kennzeichnet die Ergänzung. |
| Drei verschiedene Summen für dieselben Singles im übergeordneten Quadrat | Schritt 3 weist die unvermeidbare Korrektur pro Tabelle aus. |
| Nebenwohnsitze, Einrichtung ohne Privathaushalte, offene Klasse 6+ | Schritt 4 ändert keinen festen Wert und erfindet keine Obergrenze. |
| Offene Gebäudegröße, unbekannter Typ oder fehlende Unterzellen am Gebietsrand | Schritte 1 und 5 vermeiden falsche Kapazitäten und Gebietsvergleiche. |

## 1 · Daten einmal zusammenführen und alle Tabellen prüfen

**Dateien** · Neu `cleancensus/consistency.py`, `tools/joint_pilot.py`, `tests/test_consistency.py`. Bestehende Schnittstellen in `config.py`, `destatis_csv.py`, `topics.py`, `harmonization.py` und `sanity.py` nutzen.

- [x] **Test.** `test_catalog_coverage` erwartet 8 + 14 eindeutige Namen. Für `config_tier1_2.toml` sind 8 + 9 vorgesehen. `test_missing_is_not_zero` unterscheidet `0`, `–`, fehlende Zeile und eine Null ohne Herkunft. `test_bad_group` lehnt doppelte IDs ab und erkennt eine abgeschnittene Gruppe. Einen absichtlich inkonsistenten Datensatz mit korrekten Zeilensummen einschließen.
- [x] **Eingabe.** `load_group(cells: Path, parents: Path, parent_id: str) -> tuple[pd.DataFrame, pd.DataFrame]` liest aus den vollständigen Bestandsdateien über `GITTER_ID_1km`. Kinder über `GITTER_ID_100m` eindeutig verbinden. Erst die Gebietsauswahl auf Eltern erweitern, danach alle Kinder dieser Eltern laden. Vollständigkeit mit der ID-Liste des unbeschnittenen Bestands prüfen. Zellen ohne zugeordnete 1-km-Zelle separat prüfen, nie gemeinsam als fiktives Quadrat optimieren.
- [x] **Datenherkunft.** Konfiguration, Katalog, tatsächliche Spalten und Laufmanifest abgleichen. `config_demo.toml` enthält keinen `HH_Familientyp`. `run_stage_b` schreibt im Teilgebiet nur die ausgewählten Spalten. Fehlende Basis- und Altersfelder per ID aus dem passenden vorbereiteten Stand ergänzen. Fehlende harmonisierte Tabellen aus den vorhandenen Vorstufen gezielt berechnen oder als fehlend ausweisen. Keine Rohspalte als harmonisiert deklarieren. Die Angabe „11 harmonisiert“ aus dem Chat ist vor Ort zu prüfen.
- [x] **Rohwerte.** Die insgesamt 22 ZIP-Einträge aus `DESTATIS_TABLES` und `DESTATIS_TOTALS_ONLY` bestimmen die Dateien. Für die Prüfung auch bei reinen Summenimporten die Kategorieangaben vor der Nullersetzung lesen. Pro Ebene die Zeilen der benötigten Gruppen filtern. Platzhalter und leere Zeichen vor der Zahlenumwandlung sichern. Originalwerte unverändert aufbewahren.
- [x] **Prüfung.** `audit(cells: pd.DataFrame, parents: pd.DataFrame, *, stage: str) -> pd.DataFrame` liefert je Thema und Regel Status, geprüfte und fehlende Fälle, Anzahl über Toleranz, Anzahl mit Betrag ≥ 1, Summe der Beträge, Maximum und betroffene IDs. Stufen `raw`, `baseline`, `candidate`. Abdeckung je Regel mitführen. Fehlende Pflichtspalten, NaN, unendliche oder negative Ergebniswerte sind Fehler. Inaktive Themen erhalten `inactive`, fehlende Belege `unavailable`. Niemals „0 Verstöße“ ohne geprüfte Fälle.
- [x] **Regeln.** Kategorie- gegen Zeilensumme, Kind- gegen Elternsumme, beide Hierarchieebenen, Beziehungen aus 3–5 sowie Alter gegen Einwohner, Geschlecht gegen Alter, Eigentum und Leerstand gegen ihren eigenen Anker. Nur vollständige Gruppen hochrechnen. Rohabweichung, aufgefüllte Masse und neu entstandene bzw. behobene Konflikte getrennt berichten. Bei Rohwerten nur vollständig beobachtete Vergleiche werten. `audit.csv` und `conflicts.parquet` ausgeben. Bestehende `run_sanity`-Prüfungen weiter ausführen, sofern das Profil dafür vollständig ist.

## 2 · Hierarchien vor der ersten Normalisierung korrigieren

**Dateien** · Neu `cleancensus/hierarchy.py`, `tests/test_hierarchy.py`. Im Pilot die Kataloge aus `harmonization.py` und `topics.py` sowie die Rechenfunktionen aus `topics8.py` und `stages.py` wiederverwenden.

- [x] **Test.** `test_two_level_totals` prüft die beiden Originalzeilen des Entwurfs und beide Identitäten. Für die erste gilt
  `assert (domestic, foreign, sum(parts)) == (9745, 1318, 1318)`.
  Zusätzlich fehlende Aufteilung, positive Untergruppe bei fehlender Obergruppe, Gesamtsumme null und Zelle ohne Parent abdecken.
- [x] **Umsetzung.** `split_hierarchy(spec: TopicSpec) -> tuple[TopicSpec, TopicSpec]` erzeugt disjunkte Kategorienlisten für die beiden Ebenen. Pass 1 verwendet Deutschland und Ausland/Sonstige. Pass 2 verwendet die vier Untergruppen mit der eben geschätzten Auslandssumme als Zeilenziel. Fehlende Obergruppe bei vorhandenem Teilsignal aus der Summe der gemeldeten Untergruppen als Schätzwert initialisieren und kennzeichnen. Bei insgesamt fehlendem Signal die Verteilung der übergeordneten Ebene nutzen, für 10 km einen vorab bestimmten, dokumentierten überregionalen Anteil. Fehlt auch dieser, Fall als ungelöst markieren.
- [x] **Integration.** Von den unveränderten Spalten vor `topics8_1km` bzw. `extend_1km` starten. Immer 10 km → 1 km → 100 m berechnen. Für betroffene 10-km-Gebiete alle 1-km-Geschwister einlesen, selbst wenn nur ein Quadrat im Pilot ausgewertet wird. Beide Pässe nacheinander ausführen. Die zweite Ebene darf die Auslandssumme nicht erneut skalieren. Für Zellen ohne Parent dieselbe zweistufige Logik lokal anwenden. Alle sechs Ausgabespalten erhalten. `Pers_StaatsangGruppen` nur bei aktivem Thema behandeln.
- [x] **Abnahme.** Nach Parquet-Rücklesen beide Identitäten je Zelle und passende Elternsummen testen. Den Widerspruch zur separaten einfachen Staatsangehörigkeit gegebenenfalls ausweisen. Kein Überschreiben von `Pers_Staatsangehoerigkeit`. Die Geburtslandkorrektur ist unabhängig von einem PopulationSim-Gewinn zu bewerten.


## 3 · Haushaltsmerkmale gemeinsam abstimmen

**Dateien** · Neu `cleancensus/households.py`, `tests/test_households.py`. Ändern `pyproject.toml`, `uv.lock`, `tools/joint_pilot.py`.

- [x] **Test.** `test_shared_household_counts` startet mit 10 Haushalten und 3, 4 bzw. 5 Singles in drei Tabellen. Alle drei Ausgaben müssen identisch sein. Die Summe der absoluten Änderungen dieser drei Zahlen beträgt mindestens 2. `test_no_change_if_consistent` verlangt unveränderte Werte und `test_incompatible_parent` sichtbare Abweichungen. Auch die einzelne bewohnte Zelle in einem Quadrat prüfen.
- [x] **Einfacher Vergleich.** `share_singles(cells: pd.DataFrame) -> pd.DataFrame` übernimmt den Einerwert der Größentabelle für Lebensform und Familientyp. Restliche Anteile je Tabelle auf die übrige Haushaltszahl skalieren, bei fehlendem Signal die entsprechenden Elternanteile verwenden. Elternabweichungen messen. Dieser Zwischenschritt zeigt, wie weit eine günstige Korrektur reicht.
- [x] **Gemeinsame Lösung.** `fit_households(cells: pd.DataFrame, parent: pd.Series, *, relief: float | None) -> tuple[pd.DataFrame, pd.DataFrame]` liefert angepasste Werte und Abweichungen. Für jedes vollständige Quadrat ein dünn besetztes lineares Programm mit `scipy.optimize.linprog(method="highs")` aufstellen. Reihenfolge nach Gitter-ID fixieren, am Ende zurücksortieren. Zunächst `relief=None`.
- [x] **Harte Regeln je Zelle.** Nichtnegative Kategorien aller vier Tabellen summieren sich jeweils zur festen Haushaltszahl. Deren vier angepasste Summenspalten synchron halten. Singles in drei Tabellen identisch, Haushalte ohne Kernfamilie mit mehreren Personen in zwei Tabellen identisch. Mütter plus Väter entsprechen Alleinerziehenden. Die drei Paarformen entsprechen zusammen Paaren mit und ohne Kind. Paare mit Kind ≤ Haushalte ab drei Personen. Gemischte Seniorenhaushalte ≤ Mehrpersonenhaushalte.
- [x] **Reihenfolge der Ziele.** Zuerst über alle Kategorien die absolute Änderung der 1-km-Ränder minimieren. Danach bei diesem Minimum zuzüglich `1e-7` die Summe der absoluten Änderungen gegenüber der 100-m-IPF-Ausgabe minimieren. Für jedes `|x−b|` eine Hilfsvariable mit beiden linearen Schranken verwenden. Alle Tabellen zunächst gleich gewichten. Pro Kategorie alte und neue Elternwerte sowie Differenz speichern. Bei Solverfehler, nicht endlichen Werten oder verletzten harten Regeln die Gruppe mit ID und Grund melden und die Variante nicht freigeben.

## 4 · Größe, Einwohner und Alter gemeinsam berücksichtigen

**Dateien** · `cleancensus/households.py`, `tests/test_households.py`, `cleancensus/consistency.py`.

- [x] **Test.** `test_size_swap` verwendet A und B aus dem Entwurf bei `relief=1`, alle Personen unter 65. In beiden Zellen sind alle Mehrpersonenhaushalte Paare ohne Kinder. Bei unveränderten 1-km-Summen muss der Mindestbedarf von A von 4 auf 3 sinken können. `test_fixed_conflict` verlangt für zwei Haushalte bei einer Person mindestens eine Person Fehlbedarf. `test_open_size` erlaubt acht Personen bei einem Haushalt mit 6+. `test_mixed_status` verbietet gemischte Singles. Die Altersgrenze mit 64 und 65 prüfen.
- [x] **Feste Daten.** Aus `AGE_0` bis `AGE_64` und `AGE_65` bis `AGE_100` zwei verfügbare Personensummen bilden. Keine Dekadengruppe aufteilen. Bei fehlenden Jahrgängen oder relevanter Differenz zu `POP_TOTAL_100m_adj` die betroffene Gruppe kennzeichnen und nicht im Altersvergleich werten. Identischen Zellbestand für die Vergleichsvarianten herstellen.
- [x] **Kleine gemeinsame Tabelle.** Je Größe `k = 1..6` die Haushaltszahlen `y[k]` nur unter 65, `s[k]` nur ab 65 und `m[k]` gemischt so wählen, dass beide Ränder exakt die Größen- und Seniorenstatuswerte aus Schritt 3 ergeben. `m[1] = 0`. Für gemischte Haushalte steuert `u[k]` den Anzahl der Mindestpersonen unter 65. Es gilt `m[k] ≤ u[k] ≤ (k−1) m[k]`. Damit reichen folgende zwei Untergrenzen aus.

  ```text
  required_under65 = sum(k * y[k] + u[k])
  required_65plus  = sum(k * s[k] + k * m[k] - u[k])
  shortage         = max(0, required_under65 - available_under65)
                   + max(0, required_65plus  - available_65plus)
  ```

- [x] **Korrektur ohne willkürliche Strafgewichte.** Die kleinste Elternabweichung aus 3 festhalten. Für die Haushaltslösung aus 3 mit festen Kategorien die kleinstmögliche Summe der beiden Fehlbedarfe über alle Zellen `F0` bestimmen. Mit veränderbaren Haushaltskategorien unter denselben harten Regeln die Untergrenze `Fmin` berechnen. Ist `F0 − Fmin ≤ 1e-7`, Lösung 3 unverändert lassen. Sonst die Änderungskosten aus 3 minimieren mit `sum(shortage) ≤ F0 − relief * (F0 − Fmin) + 1e-7`. Zunächst `relief=1` als Grenzfall rechnen. Nur bei einem messbaren Zielkonflikt `relief=0.5` als Kompromiss prüfen. `Fmin` bezieht sich auf dieses anteilige Modell, nicht auf die spätere Auswahl ganzer Haushalte.
- [x] **Abnahme.** Pro Zelle den unvermeidbaren Sockel `max(0, households − population)` und den darüber hinausgehenden Fehlbedarf getrennt berichten. Bei Haushaltszahl null und positiver Bevölkerung weder neue Haushalte anlegen noch Einwohner entfernen. Die feste Basis nach dem Schreiben prüfen.

  ```python
  pd.testing.assert_frame_equal(before[fixed], after[fixed], check_exact=True)
  assert (after[HH_ADJ_100] > after["POP_TOTAL_100m_adj"]).equals(
      before[HH_ADJ_100] > before["POP_TOTAL_100m_adj"]
  )
  ```

## 5 · Gebäude und Wohnungen koppeln

**Dateien** · Neu `cleancensus/buildings.py`, `tests/test_buildings.py`. Ergänzen `cleancensus/consistency.py` und `tools/joint_pilot.py`.

- [x] **Test.** `test_building_capacity` erwartet bei zwei Gebäuden mit 3–6 Wohnungen einen plausiblen Bereich von 6 bis 12. Bei 14 Wohnungen liegt die Überschreitung bei 2. Ein Gebäude mit 13+ und 30 Wohnungen löst keine Überschreitung aus. `test_separate_stocks` bewahrt unterschiedliche Bestände A und B und die Leerstandswerte.
- [x] **Regeln.** Für `Geb_Gebaeudetyp` und `Whg_Gebaeudetyp` die zusammengehörigen Typen über explizite Spaltennamen verbinden. Kapazitäten je Gebäude 1, 2, 3–6, 7–12 und mindestens 13. Für `AndererGebaeudetyp` keine erfundene Größe. Die Verteilung `Geb_AnzahlWohnungen` zusätzlich mit den bekannten Typen vergleichen. Unklassifizierte Gebäude dürfen die Differenz erklären. Wohnungen bei null ausgewiesenen Gebäuden gesondert markieren.
- [x] **Korrektur.** `fit_buildings(cells: pd.DataFrame, parent: pd.Series) -> tuple[pd.DataFrame, pd.DataFrame]` stimmt die drei Aufteilungen je 1-km-Gruppe ab. Eigene Zellensummen und bereits zusammenpassende Elternränder festhalten. Positive Abstände außerhalb der Kapazitätsgrenzen und zum IPF-Ergebnis zunächst mit Einheitskosten minimieren. Bestandsabweichungen als weiche Hinweise ausgeben. Keine Zwangszuordnung aus einer Roh-Null und keine Änderungen an Wohnungsbestand A, Eigentum oder Leerstand. Unbeteiligte Haushalts- und Personenspalten exakt vergleichen.


## 6 · Vergleich und Entscheidung

**Dateien** · `tools/joint_pilot.py`, neu `tests/test_joint_pilot.py` und nach dem Versuch `docs/JOINT_PILOT_REPORT.md`. Bei Übernahme die Methodik in `docs/METHOD.md` nachziehen.

- [x] **Test.** `test_roundtrip` enthält zwei vollständige Gruppen und eine Zelle ohne Parent. Die Reihenfolge einer Eingabetabelle vertauschen. Nach ID-Verknüpfung und Parquet-Rücklesen dieselben Resultate verlangen. Ein unverändert kopierter Input hat exakt null Änderungsbetrag. Kontrolliert fehlende Gruppen und Solverfehler dürfen keinen erfolgreichen Bericht erzeugen.
- [x] **Pilot starten.** Als neue, getrennte Schnittstelle `uv run python -m tools.joint_pilot --config config_tier1_2.toml --ars 03101 --first-group` vorsehen. Der Schalter wählt deterministisch die erste vollständige Konfliktgruppe mit mindestens zwei bewohnten Zellen. Ohne Schalter alle vollständigen Gruppen des Ausschnitts prüfen, Randzellen beim Bericht zur Stadt wieder abgrenzen. Fehlende Dateien mit ihren aufgelösten Pfaden melden. Der Pilot startet keine fehlenden nationalen Vorstufen.
- [ ] **Vergleich.** *Fachlich ausgewertet. Zeit und Speicher wurden nur für einen Teil der Schritte gemeinsam erfasst.* Bestand → korrigierte Hierarchien → gemeinsame Singles → alle Haushaltstabellen → zusätzliche Altersbedingungen. Gebäudeschritt separat auf identischer Ausgangslage isolieren. Für jedes Ergebnis identische IDs, Eingabestand, Solverstatus, Restabweichungen, Laufzeit von Einlesen bis Bericht und Spitzenbedarf an Arbeitsspeicher dokumentieren. Auch den größten Einzeleingriff, das 95. Perzentil, kleine Zellen mit 1–5 Haushalten und neu belegte Kategorien zeigen.
- [x] **Harte Abnahme.** Keine Verletzung der festen Werte. Für neu gerechnete Identitäten nach dem Speichern `atol=1e-5`, `rtol=1e-6` als Pilotvorschlag. Jede Abweichung von ursprünglichen 1-km- und vollständigen 10-km-Zielen einzeln protokollieren. Für das Alter die Entwicklung von `F0` zu `Fmin` und die Kosten in geänderten Haushaltsanteilen zeigen. Änderungen am Gebietszuschnitt ausschließen.
- [x] **Nachgelagert.** Erst die günstigste tragfähige Haushaltsvariante gegen die bestehende weitgehend ungerundete Variante prüfen. Die archivierten IDs und Parameter aus `eqasim-bs/docs/runs/popsim-joint-controls-2026-12-21.yml` aus dem Worktree `popsim-cell-controls` verwenden. Die drei Batches `001/021/043` umfassen 2.210 Zellen und 26.203 Haushalte. Sie sind ein eigener Testumfang. Auf Überschneidung mit dem Pilot prüfen und genau deren vollständige Eltern ergänzen. Gleiche Spender, Rundung, Zufallsstarts und 1.000 Iterationen. Nur veränderte Eingaben neu rechnen.
- [x] **Maßstab.** Für vergleichbare Merkmale `WAPE = sum(abs(actual − reference)) / sum(reference)` verwenden. Bei Nenner null absolute Abweichung melden. Die unveränderten Vor-Rundungs-Ziele des Archivs beibehalten. Zuerst 100-m-Einwohnerfehler der erzeugten Bevölkerung (Referenz 17,13 %), dann 38 gemeinsame Zielgrößen (30,60 %), Haushaltsgrößen, Alter × Geschlecht und 1-km-Summen. Je Batch und zusammen berichten. Ein besserer Fit zu selbst veränderten Zielen ist kein Nachweis. Bei Zielkonflikt keine automatische Umstellung. Zusätzlich `uv run pytest -q` und `git diff --check` ausführen, ausgelassene Datenprüfungen nennen.

## Gesonderte Frage · SynPop-DE auf 100 m

**Empfehlung für den ersten Test** · Die vorhandenen synthetischen Haushalte als mögliche Zusammensetzungen verwenden. Das spart das Training des Generators. [SynPop-DE](https://synpop.de/paper/) kalibriert auf Kreise. Eine örtliche Zuordnung ist ein eigener Schätzschritt, wie auch bei [anderen Verfahren zur Haushaltssynthese auf 100 m](https://www.mdpi.com/1996-1073/18/13/3530).

### Tatsächlich überprüfter Ausgangspunkt

Die [Braunschweiger Kreisdatei 03101](https://data.synpop.de/03101/synthetic_population_03101.parquet) stimmt mit der Prüfsumme im [Katalog](https://synpop.de/catalog.json) vom 03.06.2026 überein. 249.318 eindeutige Personen, 136.611 Haushalte, keine Abweichung zwischen Gruppengröße und `household_size`. Je Haushalt über `household_id` zählen. Gemischt bedeutet mindestens eine Person mit `age_group` 0–7 und mindestens eine mit 8–9 nach dem [Datenwörterbuch](https://synpop.de/data/).

| Stadt Braunschweig | SynPop-DE | Zensus 2022 | Differenz |
|---|---:|---:|---:|
| Haushalte insgesamt | 136.611 | 136.603 | +8 |
| Haushaltsgrößen 1 / 2 / 3 | 70.000 / 39.190 / 13.936 | 69.929 / 39.213 / 13.862 | +71 / −23 / +74 |
| Haushaltsgrößen 4 / 5 / 6+ | 9.551 / 2.808 / 1.126 | 9.677 / 2.790 / 1.140 | −126 / +18 / −14 |
| Nur ab 65 | 34.686 | 31.503 | +3.183 |
| Unter und ab 65 | 4.942 | 7.324 | −2.382 |
| Nur unter 65 | 96.983 | 97.773 | −790 |

Die sechs [veröffentlichten Größenklassen der Stadt, S. 10](https://www.braunschweig.de/politik_verwaltung/fb_institutionen/fachbereiche_referate/fb01/ref0120/stadtforschung/Infoline_StaFo_BS_2024-10_Braunschweig_ZENSUS_2022_Ergebnisse.pdf#page=10) summieren sich selbst auf 136.611. Die drei [amtlichen Seniorenklassen, S. 2](https://www.landtag-niedersachsen.de/Drucksachen/Drucksachen_19_10000/07501-08000/19-07640.pdf#page=2) summieren sich auf 136.600. Darum jede Abweichung zum veröffentlichten Gesamtwert sichtbar halten. Über die sechs Größenklassen beträgt die WAPE 0,24 %. Gemischte Haushalte liegen 32,5 % unter dem ausgewiesenen Wert. Das sind zwei unterschiedliche Maße für die ganze Stadt. Keines davon ist mit dem 38-Merkmale-Fehler auf 100 m vergleichbar.

### Wie eine räumliche Anpassung funktionieren kann

- [x] **Nur als Vergleich.** Optional `tools/synpop_pilot.py` und `tests/test_synpop_pilot.py` vorsehen. Zuerst die obige Auszählung reproduzieren. Jede Person genau einem Haushalt zuordnen. 7 und 8 Personen für die Größenklasse 6+ bündeln, bei der Personenbilanz die tatsächliche Zahl verwenden. Keine Zuordnung des Kreisbestands außerhalb der Stadtgrenze.
- [x] **Kreis → 1 km → 100 m.** Haushalte nach Größe, Zahl der Personen ab 65 und Gebäudetyp gruppieren. In der Datei kommen 92 Kombinationen vor. Je Typ die Verteilung der übrigen Merkmale erhalten. Erst die Gewichte der Typen an die abgestimmten Ränder anpassen, dann über vollständige 1-km-Gruppen auf Zellen verteilen. Vergleichsfall mit unveränderten relativen Typanteilen. Beide Varianten auf dieselbe Summe der festen Haushaltszahlen skalieren und den Faktor berichten. Reines Verschieben kann die fehlenden 2.382 gemischten Haushalte nicht erzeugen. Bei Neugewichtung die Änderung der Kreisstruktur und die Konzentration auf wenige Vorlagen messen.
- [x] **Zellzuordnung.** Zuerst ein vollständiges Quadrat innerhalb von 03101 wählen. Je Zelle und Typ ein nichtnegatives Gewicht bestimmen. Dessen Summe über alle Typen ergibt die feste Haushaltszahl der Zelle. Die Summe über die Zellen ergibt die zuvor vereinbarte Typzahl des Quadrats. Vor dem Lösen gleiche Gesamtsummen prüfen. Über die gewichteten Typmerkmale Abstände zu den festen Einwohner- und Alterszielen sowie zu Haushaltsgröße und Seniorenstatus minimieren. Gebäudehinweise nachrangig einbeziehen. Den Vergleich auf die Braunschweiger Stadtfläche begrenzen. Bei grenzüberschreitenden Quadraten die Ränder für die Teilflächen separat ableiten.
- [x] **Altersabgleich.** Die CleanCensus-Einzeljahre für den Test exakt zu den zehn SynPop-Altersgruppen addieren. Die einzelnen Vorlagen behalten ihre Mitglieder. Für die anteilige Rechnung die mittleren Personenzahlen pro Alter und Geschlecht innerhalb jedes Typs verwenden. Bei der späteren Auswahl ganzer Haushalte die tatsächlichen Mitglieder auswerten. Keine Einzelalter aus Altersgruppen behaupten. Die 22 Alters- und Geschlechtsziele aus `fit_by_control.csv` des alten Versuchs sind anders geschnitten. Für dessen direkten Vergleich je Geschlecht die gemeinsamen Gruppen 0–14, 15–17, 18–29, 30–39, 40–49 und 50+ bilden und beide Varianten neu bewerten.
- [x] **Prüfgrenze.** Die festen 100-m-Ziele bleiben unverändert. Eine anteilige Typverteilung und eine Auswahl ganzer Haushalte getrennt prüfen. Fehlende Kombinationen, nicht erfüllbare Ziele und neue Duplikate ausweisen. Als Gegenprobe größenklassenweise zufällige Verteilung und bisherige MiD-Haushalte bei identischen Zielen vergleichen. Falls verfügbar unabhängige Stadtteilstatistiken oder zurückgehaltene Kreuztabellen verwenden. Keine Interpretation als beobachtete 100-m-Einkommen oder tatsächliche Wohnadressen.

## Option · Eine KI-Hypothese mit kleinem Aufwand testen

**Frage** · Lassen sich die Anteile der Einpersonenhaushalte in Zellen mit schwachem lokalem Signal besser vorhersagen als aus dem Anteil der 1-km-Zelle und der bisherigen IPF-Verteilung?

- [ ] In einem isolierten Versuch `tools/household_prediction.py` und `tests/test_household_prediction.py` nur bei ausreichend beobachteten Zielwerten anlegen. Ganze 1-km-Gruppen räumlich getrennt zurückhalten. Alle lokalen Größen-, Lebensform- und Familientypangaben sowie davon abgeleiteten Werte vor dem Rechnen maskieren. Ein Test verändert die verborgenen Zielwerte und verlangt unveränderte Vorhersagen. Nur unabhängig verfügbare Elternränder verwenden.
- [ ] Auf denselben Trainingsgebieten [Random Forest](https://www.nature.com/articles/sdata20171) und [Gradient Boosting](https://www.econstor.eu/bitstream/10419/302604/1/190210417X.pdf#page=5) mit denselben verfügbaren Gebäudemerkmalen, Einwohnern, Haushaltszahlen und Altersanteilen vergleichen. Modellanteile als Startwerte einsetzen, danach dieselbe Summenabstimmung für alle Varianten. Keine ML-Abhängigkeit im Standardlauf.
- [ ] Vor und nach Abstimmung mittleren absoluten Fehler in Haushalten je Zelle, WAPE, Gebietsfehler und Laufzeit berichten. Auch getrennt nach Zellgröße. Verdeckte publizierte Werte sind ein Test der Vorhersage, keine Wahrheit für geheim gehaltene Werte. Ohne belastbaren Gewinn bei unabhängigen Gebieten bleibt die einfache Variante. Ein [Graph-Netz](https://reproducibility.worldbank.org/catalog/530) wäre erst bei räumlich strukturierten Restfehlern interessant. Ein [generatives Haushaltsmodell](https://link.springer.com/article/10.1007/s43762-025-00195-9) wäre eine eigene Weiterentwicklung der Bevölkerungssynthese.
