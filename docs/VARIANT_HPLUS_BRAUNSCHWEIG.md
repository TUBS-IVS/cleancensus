# Gemeinsame Optimierung H+ für Braunschweig auf 100 m

**H+ senkt den Fehler der Haushaltsgrößen gegenüber [H](VARIANT_GH_BRAUNSCHWEIG.md) um gut 11 % relativ.** Im Mittel über drei Starts erreicht SynPop mit 13,77 % den kleinsten Größenfehler der hier getesteten Weiterentwicklungen. Beim gemeinsamen Fehler aus Alter × Geschlecht und Haushaltsgrößen liegt MiD mit 16,38 % vorn. Die Rangfolge gilt in allen drei Durchläufen. Der Pilot belässt die Produktionskonfiguration unverändert.

## Was sich im Stadtgebiet verbessert

Die Tabellen zeigen die Summe der absoluten Abweichungen aller 100-m-Zellen und Klassen, geteilt durch die jeweilige Zielsumme (WAPE in Prozent). Kleinere Werte sind besser. Die gemeinsame Kennzahl enthält die 20 Alters- und Geschlechtsklassen und die sechs Größenklassen mit den jeweiligen Personenzahlen und Haushaltszahlen als Gewicht. Grundlage sind 5.132 Zellen, 136.610 Haushalte mit 249.694 Personen und dieselben 3.126 separat modellierten Personen wie bei H. Die harmonisierten Zielwerte können Nachkommastellen enthalten. So summieren sich die Zielwerte der Größenklassen auf 136.604,25, die ganzzahligen Haushaltsquoten auf 136.610.

| Quelle und Verfahren | Einwohner | Alter × Geschlecht | HH-Größen | Gemeinsam | Seniorenstatus | Gebäudeindikator |
|---|---:|---:|---:|---:|---:|---:|
| MiD · F | 2,55 | 18,64 | 15,96 | 17,70 | 9,34 | 10,36 |
| MiD · G | 2,55 | 18,60 | 15,77 | 17,61 | 9,42 | 10,58 |
| MiD · H | 2,55 | 18,59 | 15,75 | 17,60 | 9,45 | 10,67 |
| MiD · Zufallsgruppen | 2,55 | 17,76 | 14,07 | 16,47 | 8,84 | 9,75 |
| MiD · Modellgruppen | 2,55 | 17,77 | 14,12 | 16,49 | 8,89 | 9,75 |
| **MiD · H+** | **2,55** | **17,68** | **13,96** | **16,38** | **8,81** | **9,67** |
| SynPop · F | 2,48 | 18,96 | 15,70 | 17,81 | 9,17 | 11,58 |
| SynPop · G | 2,48 | 18,92 | 15,54 | 17,74 | 9,26 | 11,81 |
| SynPop · H | 2,48 | 18,91 | 15,51 | 17,72 | 9,28 | 11,82 |
| SynPop · Zufallsgruppen | 2,48 | 17,95 | 13,86 | 16,52 | 8,62 | 10,95 |
| SynPop · Modellgruppen | 2,48 | 17,98 | 13,86 | 16,53 | 8,68 | 10,92 |
| **SynPop · H+** | **2,48** | **17,89** | **13,77** | **16,44** | **8,63** | **10,90** |

In allen drei Vergleichen liegt H+ mit MiD beim gemeinsamen Fehler vor H+ mit SynPop. Beide schneiden besser ab als alle früheren Verfahren. Für die Haushaltsgrößen allein liegen im Hauptlauf ältere Ansätze wie A (9,53 %), B mit Erwerbstätigenschutz (12,62 %) und C (12,77 %) weiterhin tiefer. Sie haben andere Spielräume und größere gemeinsame Fehler (22,65 %, 18,25 % und 22,29 %). Die Verbesserung bezieht sich auf die Anpassung an die verwendeten Zielwerte. Die Daten erlauben keine Aussage über die tatsächliche Besetzung einzelner Haushalte oder die Güte simulierter Wege.

## Was die KI beiträgt

Die beiden Einzelverfahren starten mit denselben bereits durch H ausgewählten Haushalten. Beide optimieren ganze Gruppen. Nur die Gruppenauswahl unterscheidet sich systematisch. Die Tabelle zeigt den Größenfehler für jeden Start. Die letzte Spalte enthält die gemeinsame Kennzahl.

| Quelle | Start | H | Zufallsgruppen | Modellgruppen | H+ | H+ gemeinsam |
|---|---:|---:|---:|---:|---:|---:|
| MiD | 1234 | 15,784 | 14,088 | 14,240 | 13,992 | 16,384 |
| MiD | 1235 | 15,695 | 14,029 | 13,991 | 13,913 | 16,372 |
| MiD | 1236 | 15,777 | 14,098 | 14,134 | 13,974 | 16,379 |
| SynPop | 1234 | 15,535 | 13,898 | 13,936 | 13,806 | 16,449 |
| SynPop | 1235 | 15,507 | 13,853 | 13,788 | 13,728 | 16,430 |
| SynPop | 1236 | 15,481 | 13,844 | 13,842 | 13,768 | 16,444 |

**Die größeren Tauschgruppen bringen den größten Fortschritt.** Schon die Suche mit zufälliger Gruppierung erreicht gegenüber H rund 94 % der Größenverbesserung von H+ bei MiD und 94 % bei SynPop. Bei gleicher Rundenzahl gewinnt die modellgesteuerte Gruppierung in drei der sechs direkten Größenvergleiche. Sie liegt bei MiD im Mittel um 0,050 Prozentpunkte schlechter und bei SynPop um 0,009 Punkte besser. Eine verlässliche Überlegenheit der KI lässt sich daraus nicht ableiten.

Das Ensemble kombiniert Extra Trees mit 80 Bäumen, Gradient Boosting mit 70 Schritten und ein neuronales Netz mit zwei versteckten Schichten (32 und 16 Einheiten). Jedes Verfahren schätzt aus 28 Merkmalen den Rückgang des Größenfehlers eines G-Paarversuchs. Einschließlich der Nullgewinne stehen im Hauptlauf 1.393 Versuche bei MiD und 1.385 bei SynPop zur Verfügung. Die fünf räumlichen Testgruppen stammen aus G/H. Die Trainingsdaten schließen jeweils alle Kilometerquadrate der vorherzusagenden Gruppe aus. Auch die Skalierung des Netzes wird nur auf den Trainingsdaten angepasst. Die nichtnegativen Vorhersagen gehen zu gleichen Teilen ein.

Bei MiD bringt das vom Ensemble am höchsten bewertete Fünftel der zurückgehaltenen G-Versuche im Hauptlauf im Mittel 0,644 Einheiten weniger absolute Abweichung gegenüber 0,188 bei allen Versuchen. Bei SynPop sind es 0,537 gegenüber 0,145. Das Ensemble erkennt damit ergiebige G-Paare. Seine Trainingsdaten stammen aus einer Vorauswahl bei F. Die neue Suche startet später, bei H, und kombiniert viel mehr Zellen. Diese beiden Aufgaben unterscheiden sich. Die drei Starts messen Stabilität in derselben Stadt. SynPop mit Start 1234 diente auch der Entwicklung der Suchparameter.

## Tauschregeln und Grenzen

1. **Gruppen bilden.** Innerhalb jedes Kilometerquadrats wechseln die maximalen Gruppengrößen zwischen 16, 32, 64 und allen belegten Zellen (bis zu 92). Beide Einzelverfahren nutzen je 96 Runden mit identischen Gruppengrößen und je zwölf Suchschritten. Die Modellvariante wählt zufällige Ausgangszellen und ergänzt bevorzugt Partner mit hoher Vorhersage. Eine Zufallskomponente variiert die Wahl. Gleiche Rundenzahl garantiert keine identische Rechenzeit.
2. **Ganze Haushalte zuordnen.** Der ungarische Algorithmus verteilt Pakete mit einem, zwei oder drei Haushalten auf passende Zellen. Die Pakete stimmen in Personenzahl, Erwerbsgruppen und der Verteilung der Erwerbstätigen je Haushalt überein. Zusätzlich können Tauschketten eine Differenz von ein bis drei Personen über mehrere Nachbarn ausgleichen. Vor der Annahme wird die gemeinsame Fehleränderung des gesamten Kreises überprüft.
3. **Beste Zwischenstände speichern.** Die Suche gewichtet Größen zunächst hoch und lockert diese Gewichtung gegen Ende. Die Auswahl der gespeicherten Lösung gewichtet absolute Größenfehler mit 6, Alters- und Geschlechtsfehler mit 1 sowie Seniorenstatus und Gebäudeindikator mit je 0,1. Für jede dieser vier Gruppen darf die Summe der 100-m-Fehler im Kilometerquadrat gegenüber dem Start des Suchlaufs höchstens gleich bleiben. Die Kennzahl „Gemeinsam“ im Bericht verwendet die bisherigen ungewichteten Klassensummen.
4. **Kombinieren.** H+ nimmt je Quadrat den besten Zwischenstand aus H und beiden Suchen und verbessert ihn in 48 zusätzlichen modellgestützten Runden. Im Hauptlauf stammen die Starts bei MiD aus 83 Zufallsgruppen-Lösungen, 44 Modellgruppen-Lösungen und 33 unveränderten H-Lösungen. Bei SynPop sind es 75, 46 und 39. In vier weiteren Quadraten gibt es keine zu verteilenden Haushalte. H+ nutzt insgesamt 240 Runden. Sein Mehrgewinn umfasst die Auswahl und die zusätzliche Rechenzeit.
5. **Harte Vorgaben prüfen.** Je 100-m-Zelle bleiben die erreichten Einwohnerzahlen aus H, die Haushaltsquoten, die zehn Erwerbsgruppen bei MiD beziehungsweise acht bei SynPop und die Anzahl der Haushalte mit jeweils null bis sechs Erwerbstätigen exakt erhalten. Die beiden Quellen bleiben getrennt. Jede verwendete Haushaltsinstanz behält alle Mitglieder und ihr Kilometerquadrat. Sämtliche geprüften 1-km-Summen bleiben identisch, einschließlich der MiD-Fahrzeugklassen. Die bereits bestehenden Einwohnerabweichungen bleiben damit ebenfalls erhalten.

## Lokale Abweichungen und große Haushalte

Eine bessere Stadtbilanz kann mit Verschlechterungen in einzelnen Zellen einhergehen. Im Hauptlauf wechseln gegenüber H bei MiD 72.299 und bei SynPop 73.300 Haushaltsinstanzen innerhalb ihres Kilometerquadrats die Zelle. Das sind Änderungen der synthetischen Zuordnung.

| Änderung gegenüber H bei Start 1234 | MiD | SynPop |
|---|---:|---:|
| Zellen mit besserer Größenverteilung | 1.173 | 1.156 |
| Zellen mit schlechterer Größenverteilung | 301 | 247 |
| Zellen mit besserem Alter × Geschlecht | 2.561 | 2.609 |
| Zellen mit schlechterem Alter × Geschlecht | 1.342 | 1.222 |
| Zellen mit Verschlechterung in beiden Merkmalen | 83 | 72 |

Besonders deutlich ist der Zielkonflikt in einer MiD-Zelle mit 184 Personen und 92 Haushalten. Dort sinkt die Summe der absoluten Größenfehler um 38, gleichzeitig steigt die Summe der Alters- und Geschlechtsfehler um 55,6. Über alle Starts beträgt der stärkste lokale Anstieg beim Alter 71,3 bei MiD und 86,3 bei SynPop. Ein Wechsel zwischen zwei Klassen kann zweimal in die Fehlersumme eingehen. Bei einer Anwendung, die einzelne Adressen oder kleine Teilgebiete stark gewichtet, sollten die lokalen Abweichungen vorab geprüft werden.

| Personen im Haushalt | MiD H | MiD H+ | SynPop H | SynPop H+ |
|---|---:|---:|---:|---:|
| 1 | 8,53 | 7,90 | 8,59 | 8,05 |
| 2 | 8,66 | 6,79 | 8,19 | 6,37 |
| 3 | 29,04 | 25,03 | 27,82 | 23,25 |
| 4 | 42,67 | 37,30 | 41,66 | 37,75 |
| 5 | 90,94 | 85,34 | 91,45 | 84,00 |
| 6 oder mehr | 134,48 | 130,62 | 139,12 | 134,80 |

Jede Zeile verwendet die städtische Zielsumme **dieser Klasse** als Nenner. Bei einem Haushalt in der falschen Zelle entstehen ein Überschuss und ein Defizit. Dadurch kann der Wert über 100 % liegen. Im Hauptlauf liegt die Zielsumme für 6+ bei rund 1.125 Haushalten. Die Klasse trägt trotz des hohen relativen Fehlers nur 1,08 bzw. 1,11 Prozentpunkte zum gesamten Größenfehler bei. Den größten absoluten Rückgang bringen Zweipersonenhaushalte mit 734 bzw. 714 weniger Einheiten der absoluten Abweichung. Für Fragen zu großen Familien bleibt die räumliche Passung eingeschränkt.

## Wie viel Spielraum bleibt?

| Optimistische Untergrenzen für den Größenfehler, Start 1234 | MiD | SynPop |
|---|---:|---:|
| Jede Zelle einzeln, frei verfügbare Größen | 10,74 % | 10,03 % |
| Zusätzlich mit festen Summen der Größenklassen pro Kilometerquadrat | 11,76 % | 11,98 % |
| Erreicht mit H+ | 13,99 % | 13,81 % |

Die zweite Rechnung begrenzt, was eine weitere Suche unter den aktuellen Vorgaben noch gewinnen könnte. Für jedes Quadrat löst sie ein lineares Optimierungsproblem mit Haushaltsanzahl, Personenanzahl, Mindestgrößen für Erwerbstätige und den tatsächlichen Summen der sechs Größenklassen. Die Untergrenze der ganzzahligen Zellrechnung aus G bleibt aktiv. Durch Geraden zwischen benachbarten ganzzahligen Klassenbesetzungen wird der Betrag der Abweichung bei gebrochenen Zielwerten enger begrenzt. Die offene Klasse reicht bei MiD bis sechs, bei SynPop bis acht Personen.

Das Modell erlaubt noch anteilige Haushalte und ignoriert unter anderem Alter, genaue Erwerbsprofile und die Verfügbarkeit passender Mitgliederkombinationen. Damit sind **höchstens rund 2,23 Prozentpunkte bei MiD und 1,82 Punkte bei SynPop** zusätzlicher Größenverbesserung im Hauptlauf denkbar. Der tatsächlich erreichbare Gewinn kann deutlich kleiner ausfallen. Die Optimierung garantiert kein globales Optimum.

## Reproduktion und Dateien

Voraussetzung sind die zugehörigen [G/H-Archive](VARIANT_GH_BRAUNSCHWEIG.md) einschließlich der Zuordnungen für alle drei Starts und die vorhandene Projektumgebung. Die zusätzlichen Pakete liegen getrennt vom Standardprofil. Im Projektstamm unter PowerShell wird der Lauf so vorbereitet und ausgeführt.

```powershell
$py = ".venv/Scripts/python.exe"
uv pip install --target data/work/gh-deps --python $py --no-deps -r tools/requirements-gh.txt
uv pip install --target data/work/hp-deps --python $py --no-deps -r tools/requirements-hplus.txt
$env:PYTHONPATH = "$PWD/data/work/hp-deps;$PWD/data/work/gh-deps"
$env:OPENBLAS_NUM_THREADS = "1"
$env:OMP_NUM_THREADS = "1"
$env:MKL_NUM_THREADS = "1"
& $py -m tools.variant_hplus_pilot --source both --sample --host project-server
& $py -m tools.variant_hplus_pilot --source mid --seed 1234 1235 1236 --workers 16 --host project-server
& $py -m tools.variant_hplus_pilot --source synpop --seed 1234 1235 1236 --workers 8
& $py -m tools.variant_hplus_pilot --source cached --seed 1234 1235 1236
& $py -m pytest -q tests/test_variant_hplus.py
```

Der letzte Auswertungsschritt läuft vollständig lokal. Die Stichprobe nutzt vier Runden in den fünf größten Quadraten und wird separat gespeichert. Die Vorhersagen dafür kommen aus dem räumlich getrennten Training der Gesamtstadt. Der MiD-Lauf verwendet auf dem Projektserver das bisherige Python 3.10 mit `cleancensus-gh-deps` und dem zusätzlichen Verzeichnis `cleancensus-hp-deps` mit Numba 0.62.1 und llvmlite 0.45.1. Die MiD-Einzelzuordnungen bleiben unter `~/prod100_sumo_20261219/diagnostics-mid-lod2/` in `cleancensus-hp-6rc1l7fm`, `cleancensus-hp-wok4ttd0` und `cleancensus-hp-yesb56mn` in Reihenfolge der Startwerte. Zurück kommen aggregierte Ergebnisse und Laufstatistiken.

Ab dem vorhandenen H-Archiv dauert der Hauptlauf einschließlich Eingangskontrolle, Training, beider Suchen, Verfeinerung und Rückprüfung 43,3 Sekunden für MiD und 38,6 Sekunden für SynPop. Auf das Training mit Merkmalserstellung entfallen 4,0 bzw. 4,1 Sekunden. Die gemeinsame Suche beansprucht 27,9 bzw. 27,0 Sekunden einschließlich einer etwaigen Kompilierung. Die Quellen verwenden unterschiedliche Rechner. Die nachgelagerte Berichterstellung und die Berechnung der Untergrenzen sind separat.

Unter `data/outputs/joint-pilot/variant-hplus/` liegen der Hauptlauf und die Ordner `seed-1235/` und `seed-1236/`.

| Dateien | Inhalt |
|---|---|
| `metrics.csv`, `mobility.csv`, `proxy.csv`, `city.csv` | Kennzahlen aller Ansätze, getrennte Mobilitätskontrollen und Stadtsummen. Pro Start enthält die Metriktabelle 1.392 Zeilen. |
| `Hplus_MiD_including_residual.parquet`, `Hplus_SynPop_including_residual.parquet` | Stadtweite 100-m-Zelltabellen einschließlich separater Bevölkerung |
| Je Quelle `size_classes.csv`, `bounds.csv`, `errors.parquet` | Fehler je Größenklasse und Beitrag zum Gesamtfehler, Untergrenzen pro Quadrat, lokale absolute Fehler |
| Je Quelle `Control.parquet`, `ML.parquet`, `Hplus.parquet` | Privathaushalte mit den jeweiligen Erwerbsmerkmalen |
| Je Quelle `validation.parquet`, `squares.parquet`, `run.json` | Zurückgehaltene G-Versuche und Modellprognosen, Auswahl und Zählungen bis zum jeweiligen gespeicherten Stand, Laufdaten. Mehrere gleichzeitig bewegte Zellen können auch mehrere getrennte Tauschpaare bilden. |
| `synpop/Hplus_assignment.parquet` und die zwei Vergleichszuordnungen | Je Haushaltsinstanz die Vorlage sowie die Zelle vor und nach dem Tausch |

Die gespeicherten Zuordnungen wurden beim Lauf erneut aggregiert und mit den Ergebnisdateien abgeglichen. Die lokale Neuauswertung aller sechs Läufe reproduzierte die vier Vergleichstabellen je Start bytegleich. Die Beiträge aller sechs Größenklassen ergeben für jedes Verfahren den ausgewiesenen Gesamtfehler.

Alle 14 H+-Tests bestanden. Von 1.022 Projekttests bestanden 999 direkt unter Windows, zehn weitere mit Git Bash und sechs weitere mit WSL wegen der dort verfügbaren Rechte für symbolische Links. Sieben optionale Tests erfordern zusätzliche Referenzdaten und wurden übersprungen. Die Testsuche schließt das Arbeitsverzeichnis `data/work` aus, da dort auch die Tests der separat installierten Pakete liegen.

Die SynPop-Vorlagen stammen aus [SynPop-DE von Napiontek und Pichler (2026)](https://doi.org/10.31235/osf.io/zha8v_v1), [Daten und Lizenz CC BY 4.0](https://synpop.de/data/). Die hier getesteten Zuordnungen und Modelle sind eigene Bearbeitungen.
