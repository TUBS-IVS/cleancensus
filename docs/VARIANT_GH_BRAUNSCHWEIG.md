# G und H für Braunschweig auf 100 m

**Die lernende Auswahl H findet in allen sechs Vergleichen etwas bessere Haushaltsgrößen als G.** Im Mittel über drei Startwerte bringt die mathematische Optimierung G gegenüber F rund 0,19 Prozentpunkte bei MiD und 0,16 bei SynPop. H gewinnt gegenüber G weitere 0,018 bzw. 0,032 Prozentpunkte. Der größte Teil der Verbesserung kommt aus der gemeinsamen Neuzuordnung der Haushalte. Den angestrebten Größenfehler von 12–14 % erreicht keine der beiden Varianten.

**Für die Kombination aus Haushaltsgrößen und Altersstruktur liegt H mit MiD vorn.** Wer vor allem die Größenklassen vor Ort treffen will, erhält mit dem ursprünglichen A oder B mit Erwerbstätigenschutz weiterhin niedrigere Größenfehler. Bei den Größen allein schneidet unter den vier neuen Läufen H mit SynPop am besten ab. Gegenüber F verschlechtern sich der Seniorenstatus und der Gebäudeindikator leicht. Die Produktionskonfiguration bleibt unverändert.

## Hauptlauf mit Startwert 1234

Alle 5.132 Zellen, einschließlich 3.126 separat modellierter Personen wie in [F](VARIANT_F_BRAUNSCHWEIG.md). Prozentangaben sind absolute Abweichungen, summiert über Zellen und Klassen und geteilt durch die jeweilige Zielsumme (WAPE). Kleine Werte sind besser. Die gemeinsame Kennzahl enthält die 20 Alters- und Geschlechtsklassen und die sechs Größenklassen, gewichtet über die jeweiligen Personen- und Haushaltszahlen. Das ist eine Anpassung an Zensusvorgaben. Sie validiert weder die realen Haushalte noch simulierte Wege.

| Verfahren | Einwohner | Alter × Geschlecht | HH-Größen | Gemeinsam | Seniorenstatus | Gebäudeindikator |
|---|---:|---:|---:|---:|---:|---:|
| A · MiD | 9,09 | 29,74 | **9,53** | 22,65 | 19,72 | 4,58 |
| B · MiD mit Erwerbstätigenschutz | 3,39 | 21,30 | 12,62 | 18,25 | 9,90 | 7,25 |
| C · SynPop | 2,40 | 27,43 | 12,77 | 22,29 | **3,84** | 17,77 |
| C+ · SynPop | **2,12** | 27,56 | 15,26 | 23,25 | 5,16 | 17,66 |
| D · MiD mit Erwerbstätigenschutz | 3,03 | 20,93 | 15,51 | 19,03 | 10,67 | 6,91 |
| E · MiD | 2,66 | 18,91 | 16,50 | 18,06 | 9,43 | 11,30 |
| E · SynPop | 2,54 | 19,20 | 16,32 | 18,19 | 9,14 | 12,56 |
| F · MiD | 2,56 | 18,63 | 15,99 | 17,70 | 9,36 | 10,35 |
| G · MiD | 2,56 | 18,58 | 15,80 | 17,61 | 9,45 | 10,64 |
| **H · MiD** | 2,56 | **18,57** | 15,78 | **17,59** | 9,46 | 10,70 |
| F · SynPop | 2,49 | 18,93 | 15,70 | 17,80 | 9,15 | 11,40 |
| G · SynPop | 2,49 | 18,90 | 15,55 | 17,73 | 9,20 | 11,63 |
| **H · SynPop** | 2,49 | 18,89 | 15,53 | 17,71 | 9,25 | 11,58 |

Die vollständigen Tabellen enthalten auch freie Tausche und Zwischenstände. Bei H mit MiD sinkt der Größenfehler in 184 Zellen und steigt in 51. Bei H mit SynPop sind es 153 und 45 Zellen. Die Regel schützt den gemeinsamen Größen- und Altersfehler jeweils **pro Zellpaar und Merkmalsgruppe**. Innerhalb des Paars kann eine Zelle schlechter abschneiden. Bei der Einwohnerzahl gilt die strengere Regel für jede einzelne Zelle.

## Wie stabil ist der Vorteil?

| Quelle | Startwert | F Größen | G Größen | H Größen | G gemeinsam | H gemeinsam |
|---|---:|---:|---:|---:|---:|---:|
| MiD | 1234 | 15,988 | 15,796 | 15,784 | 17,606 | 17,591 |
| MiD | 1235 | 15,884 | 15,712 | 15,695 | 17,623 | 17,606 |
| MiD | 1236 | 15,998 | 15,803 | 15,777 | 17,601 | 17,595 |
| SynPop | 1234 | 15,701 | 15,554 | 15,535 | 17,726 | 17,712 |
| SynPop | 1235 | 15,703 | 15,544 | 15,507 | 17,741 | 17,714 |
| SynPop | 1236 | 15,698 | 15,519 | 15,481 | 17,745 | 17,721 |

Beide neuen Varianten verbessern gegenüber F in jedem Durchlauf die Größen- und die Altersverteilung auf 100 m. Die Kilometerwerte bleiben identisch. Beim Altersfehler allein liegt G für MiD mit Startwert 1236 knapp vor H. Die drei Startwerte verwenden dasselbe Stadtgebiet und dieselben Zensusziele. Die Ergebnisse reichen für eine Aussage über Braunschweig. Wie gut das Modell auf andere Städte übertragbar ist, bleibt offen.

## Wie G und H arbeiten

1. **Zellziele durch ganzzahlige lineare Optimierung.** Je Zelle minimiert ein MILP die absoluten Abweichungen der Haushaltsgrößen. Haushaltszahl und tatsächliche Personenzahl aus F sind fest. Bei drei Erwerbstätigen muss der Haushalt zum Beispiel mindestens drei Personen umfassen. Für die offene Klasse 6+ gilt eine Obergrenze von sechs bei MiD und acht bei SynPop. Dieselben Eingaben werden zwischen Startwerten wiederverwendet.
2. **G priorisiert passende Zellpaare.** G nutzt das Verbesserungspotenzial beider Zellen, gegenläufige Abweichungen vom Zelloptimum und eine Vorprüfung, wie gut sich Größenkombinationen bei gleicher Personenzahl ergänzen. Die Vorprüfung behandelt 6+ vereinfachend als sechs. Sie beeinflusst nur die Rangfolge.
3. **CP-SAT ordnet ganze Haushalte neu zu.** Je ausgewähltem Paar im selben Kilometerquadrat können sämtliche Haushalte gemeinsam wechseln. Jede Vorlage behält ihre tatsächliche Größe und alle Mitglieder. Die harten Vorgaben sind die Personen- und Haushaltszahl je Zelle, die Summen je Erwerbsgruppe und die Anzahl Haushalte mit jeweils null bis sechs Erwerbstätigen. Der Solver gewichtet Größen, Alter × Geschlecht und die übrigen Merkmale mit 40, 5 und 1 pro Einzelmerkmal. Er rechnet mit vier Nachkommastellen. Für die Annahme prüfen wir die ursprünglichen ungerundeten Ziele. Ein Tausch muss den Größenfehler des Paars senken und darf dessen Alters- und Geschlechtsfehler nicht erhöhen. Andernfalls bleibt F bestehen.
4. **H lernt die Auswahl aus G.** Ein Ensemble aus 64 stark randomisierten Regressionsbäumen (Extra Trees) schätzt den Gewinn eines Versuchs. Merkmale sind unter anderem die potenzielle Größenverbesserung, die verfügbaren Haushalte, die Erwerbshäufigkeiten und gegenläufige Altersabweichungen. Die Zielgröße ist der tatsächlich angenommene Größenfehlergewinn, einschließlich der Nullgewinne. Für jede Quelle und jeden Startwert sind die Kilometerquadrate auf fünf Gruppen verteilt. Für jede Gruppe trainiert das Modell neu ausschließlich auf G-Ergebnissen der übrigen vier Gruppen. Die Paarwahl von H sieht keine G-Ergebnisse ihres Testquadrats. H startet separat vom gleichen F-Bestand.
5. **Vergleichsregeln.** G und H wählen disjunkte Paare in einem Durchgang. Pro Quadrat gilt dieselbe Zahl von Versuchen, pro Paar dieselbe deterministische CP-SAT-Grenze von 0,015 Solver-Zeiteinheiten. Eine Zelle kann in jedem Verfahren höchstens einmal teilnehmen. Ganze Kilometerquadrate ohne sinnvolle Kandidaten bleiben bei F. Identische Paaraufträge werden nach der Auswahl nur einmal gelöst. Dieser begrenzte Suchraum lässt viele andere Verteilungen offen.

Das vereinfachte Zellmodell ergibt für Startwert 1234 Größenfehler von **10,74 % bei MiD und 10,03 % bei SynPop**. Das sind optimistische Untergrenzen. Dabei fehlen insbesondere die Verfügbarkeit passender realer Vorlagen, die genaue Altersstruktur und die Beschränkung auf den Bestand je Kilometerquadrat. Aus der Differenz zu H lässt sich kein sicher erreichbarer Gewinn ableiten.

## Grenzen, Aufwand und Prüfung

Die Stadt umfasst weiterhin 136.610 Haushalte mit 249.694 Personen plus 3.126 separat modellierte Personen. Einschließlich der Ergänzung sind es 252.820. Die Erwerbstätigkeit bleibt für jede Zelle in zehn MiD-Gruppen bzw. acht gröberen SynPop-Gruppen identisch zu F, mit insgesamt 121.332 Erwerbstätigen je Quelle. Für MiD bleibt der Fehler gegen die archivierten Erwerbsvorgaben bei 3,76 %, für SynPop gegen die zusammengefasste geschützte D-Verteilung bei 8,09 %. Die Referenzen sind verschieden. Bei MiD bleiben auf 1 km auch die Fahrzeugklassen gleich. Der größte Konflikt aus F mit acht Haushaltsplätzen bei rund 545 Einwohnern bleibt bestehen.

| Hauptlauf | Versuche je Verfahren | Erfolgreich G / H | Haushalte mit anderer Zelle G / H | Optimale Teilprobleme G / H | Gemeinsame Aufträge |
|---|---:|---:|---:|---:|---:|
| MiD | 1.393 | 114 / 126 | 1.798 / 2.270 | 1.124 / 1.094 | 167 |
| SynPop | 1.385 | 91 / 109 | 1.644 / 2.054 | 1.205 / 1.162 | 150 |

„Optimal“ bezeichnet den Solverstatus für die gerundete gewichtete Zielfunktion eines einzelnen Paars. Die übrigen Teilprobleme des Hauptlaufs ergaben zulässige Lösungen ohne Optimalitätsnachweis. Ein optimaler Tausch kann keinen Vorteil gegenüber F bringen. Bei MiD erzielt H in 41 der 147 bearbeiteten Kilometerquadrate mehr Größengewinn als G, in 24 weniger und in 82 gleich viel. Bei SynPop lauten die Werte 35, 19 und 94.

**Laufzeiten ab F.** Im Hauptlauf benötigten die lokalen MILP-Ziele 25,8 Sekunden für MiD und 27,2 Sekunden für SynPop. Verarbeitung, Zuordnung beider Varianten und Rückprüfung dauerten zusätzlich 65,0 bzw. 43,6 Sekunden. Darin enthalten sind 28,9 bzw. 18,4 Sekunden für die G-Auswahl und -Lösungen, 1,4 bzw. 0,8 Sekunden für Training und H-Auswahl und 26,3 bzw. 17,1 Sekunden für die zusätzlichen H-Lösungen. Die gemeinsame Berichtserstellung ist separat. MiD lief auf dem Projektserver, SynPop lokal. Gleich viele Teilprobleme bedeuten unterschiedliche Rechenarbeit. Die MiD-Paare von H enthielten 105.137 Haushalte gegenüber 92.324 bei G, bei SynPop 107.119 gegenüber 90.729. Die wiederverwendeten Lösungen und das benötigte G-Training erlauben keinen Schluss auf einen eigenständigen Geschwindigkeitsvorteil von H.

**Qualitätssicherung.** Bei einem SynPop-Fall mit 31 Haushalten und 46 Personen meldete HiGHS mit aktivierter Vorverarbeitung eine schlechtere Lösung als F als optimal. Ein Regressionstest deckt diesen Fall ab. Alle Zieltabellen wurden mit deaktivierter Vorverarbeitung neu gerechnet. Eine unabhängige Kontrolle mit CP-SAT und separaten ganzzahligen Klassen bis Größe acht fand bei einer Genauigkeit von sechs Nachkommastellen keine bessere Lösung. Direkt auf den nächsten ganzzahligen Wert rundbare Optima wurden rechnerisch bestätigt. Vor dem Stadtlauf wurden die fünf größten Kilometerquadrate getestet. Der unabhängige Code-Review führte zu Prüfungen von Zuordnungsspalten, Solverstatus, Rechengrenze und Stichprobenaufruf. 130 gezielte Tests bestanden. Alle zwölf G/H-Ergebnisse wurden erneut eingelesen und die Tabellen pro Startwert identisch reproduziert.

## Reproduktion

Vorausgesetzt sind die [vorbereiteten F-Läufe](VARIANT_F_BRAUNSCHWEIG.md). Die Analyse verwendet die vorhandene Projektumgebung. Zum Lesen und erneuten Auswerten der gespeicherten Tabellen sind keine Serververbindung und keine zusätzlichen Solverpakete erforderlich.

```powershell
$py = ".venv/Scripts/python.exe"
& $py -m tools.variant_gh_pilot --source cached --seed 1234 1235 1236
```

Die Zusatzpakete liegen lokal isoliert unter `data/work/gh-deps`. Für eine neue Installation in diesem Verzeichnis und einen vollständigen Lauf einschließlich Tests dienen folgende Befehle. Die Stadtziele werden vor der Stichprobe für alle drei Startwerte berechnet.

```powershell
uv pip install --target data/work/gh-deps --python $py --no-deps -r tools/requirements-gh.txt
$env:PYTHONPATH = "$PWD/data/work/gh-deps"
$env:OPENBLAS_NUM_THREADS = "1"
$env:OMP_NUM_THREADS = "1"
$env:MKL_NUM_THREADS = "1"
& $py -m pytest -q tests/test_variant_gh.py
& $py -m tools.variant_gh_pilot --source prepare --seed 1234 1235 1236
& $py -m tools.variant_gh_pilot --source both --sample --host project-server
& $py -m tools.variant_gh_pilot --source both --seed 1234 1235 1236 --host project-server
```

Auf dem Projektserver läuft die MiD-Auswahl im bestehenden Python 3.10 mit dem isolierten Paketverzeichnis `~/prod100_sumo_20261219/diagnostics-mid-lod2/cleancensus-gh-deps`. Darin liegen OR-Tools 9.12.4544, protobuf 5.29.6, scikit-learn 1.6.1, pandas 2.2.3, NumPy 1.26.4, SciPy 1.13.1 und PyArrow 18.1.0. Die MiD-Zuordnungen des Hauptlaufs bleiben auf dem Server unter `~/prod100_sumo_20261219/diagnostics-mid-lod2/cleancensus-gh-47hrqbnw/`. Die Quelldaten und die produktive Konfiguration wurden nicht verändert.

Die lokalen Ergebnisse stehen in `data/outputs/joint-pilot/variant-gh/` und den Unterverzeichnissen `seed-1235/` und `seed-1236/`.

| Datei | Inhalt |
|---|---|
| `metrics.csv` | 1.044 Kennzahlen für A–H einschließlich Zwischenständen und beiden Bevölkerungsabgrenzungen |
| `mobility.csv`, `proxy.csv`, `city.csv` | MiD-Mobilitätsmerkmale, getrennte SynPop-Erwerbsmerkmale und Stadtsummen |
| `G_MiD_including_residual.parquet`, `H_MiD_including_residual.parquet` und entsprechende SynPop-Dateien | Alle Zellwerte mit Ergänzung |
| `mid/` und `synpop/` | Je Quelle die Zielgrößen, G- und H-Zellwerte für Privathaushalte, Laufdaten und `trials.parquet` mit Paaren, Testgruppen, Vorhersagen, Status und Gewinn. Die Zellpositionen sind nullbasiert und beziehen sich auf die Zeilenfolge der jeweiligen G- und H-Zelltabellen. |
| `synpop/G_assignment.parquet`, `synpop/H_assignment.parquet` | Je Instanz die Vorlage und die 100-m-Zelle vor und nach der Anpassung |

Datenquelle der SynPop-Vorlagen ist [SynPop-DE von Napiontek und Pichler (2026)](https://doi.org/10.31235/osf.io/zha8v_v1), [Daten und Lizenz CC BY 4.0](https://synpop.de/data/). Die hier getestete Zuordnung und die lernende Auswahl sind eigene Bearbeitungen.
