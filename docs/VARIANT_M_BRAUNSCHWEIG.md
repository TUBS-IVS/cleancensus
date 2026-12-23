# Variante M mit Graph Attention für Braunschweig auf 100 m

**Bei gleichem Zeitlimit bringt M keinen stabilen Vorteil gegenüber H+.** Wer ausschließlich die Größenverteilung optimiert, erreicht im Mittel mit M und SynPop den niedrigsten Fehler. Gegenüber einer zufälligen Gruppierung mit derselben mathematischen Optimierung beträgt der Vorsprung nur 0,0026 Prozentpunkte. Für den gemeinsamen Fehler aus Haushaltsgrößen und Alter × Geschlecht schneidet MiD mit zufälliger Gruppierung am besten ab. Die Produktionskonfiguration bleibt unverändert.

## Ergebnis für alle 5.132 Zellen

Mittelwerte der prozentualen Abweichung (WAPE) aus drei gepaarten Starts mit identischem Zeitlimit von 30 Sekunden. Kleinere Werte sind besser. Die letzte Spalte zeigt, wie viel von diesem Zeitlimit vor der eigentlichen Suche für Vorbereitung, Modellanpassung und Vorhersage verbraucht wurde. Die Trainingsbeispiele sind nur bei M enthalten. Ensemble und H+ lesen sie [aus dem Archiv](#vergleich-unter-gleichem-zeitlimit).

| Quelle | Gruppenwahl | HH-Größen | Alter × Geschlecht | Gemeinsam | Seniorenstatus | Gebäudeindikator | Vorbereitung |
|---|---|---:|---:|---:|---:|---:|---:|
| MiD | Zufall | **13,9348** | **17,5799** | **16,3012** | 8,7255 | 9,5475 | 0,02 s |
| MiD | Ensemble | 13,9577 | 17,6064 | 16,3265 | 8,7708 | 9,6106 | 2,99 s |
| MiD | H+ | 13,9519 | 17,6019 | 16,3215 | 8,7518 | 9,5881 | 2,87 s |
| MiD | M | 13,9725 | 17,5981 | 16,3263 | 8,7728 | 9,6033 | 2,27 s |
| SynPop | Zufall | 13,7695 | 17,8990 | 16,4505 | 8,5977 | 10,8926 | 0,01 s |
| SynPop | Ensemble | 13,7984 | 17,9024 | 16,4628 | 8,6247 | 10,8874 | 3,78 s |
| SynPop | H+ | 13,7831 | **17,8838** | **16,4453** | 8,6099 | 10,8976 | 3,27 s |
| SynPop | M | **13,7669** | 17,9004 | 16,4504 | 8,6122 | 10,9375 | 1,15 s |

Bei MiD verschlechtert M gegenüber H+ den Größenfehler um 0,0206 Prozentpunkte, bei SynPop verbessert es ihn um 0,0162. Für den gemeinsamen Fehler liegt M bei beiden Quellen um rund 0,005 Prozentpunkte über H+. Der Einwohnerfehler bleibt bei allen vier Verfahren pro Start exakt gleich, im Mittel 2,5524 % für MiD und 2,4832 % für SynPop.

| Quelle | Start | Größen Zufall | Größen Ensemble | Größen H+ | Größen M | Gemeinsam H+ | Gemeinsam M |
|---|---:|---:|---:|---:|---:|---:|---:|
| MiD | 1234 | 13,9597 | 14,0000 | 13,9836 | 13,9941 | 16,3278 | 16,3412 |
| MiD | 1235 | 13,8891 | 13,8842 | 13,9047 | 13,9084 | 16,3071 | 16,3092 |
| MiD | 1236 | 13,9555 | 13,9889 | 13,9673 | 14,0149 | 16,3296 | 16,3285 |
| SynPop | 1234 | 13,7846 | 13,8571 | 13,8086 | 13,7786 | 16,4497 | 16,4572 |
| SynPop | 1235 | 13,7587 | 13,7389 | 13,7704 | 13,7386 | 16,4370 | 16,4384 |
| SynPop | 1236 | 13,7653 | 13,7992 | 13,7704 | 13,7835 | 16,4492 | 16,4558 |

Der Vergleich mit den archivierten Verfahren A bis H und den ursprünglichen H+-Läufen steht für jeden Start in `metrics.csv`. Diese älteren Ergebnisse haben andere Startpunkte oder Rechenbudgets. Sie sind getrennt von den vier neu gemessenen Verfahren zu interpretieren. Die H-Ausgangsstände erreichen über die drei Starts 15,752 % Größenfehler bei MiD und 15,508 % bei SynPop. Ein großer Teil der Verbesserung bis M ist dem gemeinsamen H+-Suchverfahren zuzurechnen. Ältere Verfahren wie A liegen bei den Größen allein teilweise tiefer und schneiden beim gemeinsamen Fehler deutlich schlechter ab.

## Wo das Modell an Grenzen stößt

Pro Quelle und Start liefern 129 Quadrate mit mindestens acht belegten Zellen 1.569 Trainingsversuche. Nur 278 von 9.414 Versuchen (2,95 %) senken den Größenfehler um mehr als 0,0000001 Einheiten. Bei MiD sind es je Start 46, 21 und 51, bei SynPop 48, 52 und 60. Über die sechs Läufe liegt die Rangkorrelation nach Spearman zwischen zurückgehaltenem Gewinn und Prognose bei −0,032 bis 0,124. Das Modell hat wenig Anhaltspunkte für eine verlässliche Rangfolge. Zusätzlich muss es seine auf Achtergruppen gelernte Gewichtung auf größere Gruppen übertragen. Auch der Zeitaufwand für das Modell verkürzt die verbleibende Suche.

Im Hauptlauf verbessert M gegenüber H+ die Größenverteilung bei MiD in 239 Zellen und verschlechtert sie in 256. Bei SynPop sind es 234 und 226. Für die Klasse mit mindestens sechs Personen erreicht M 131,52 % Fehler bei MiD und 134,39 % bei SynPop. Die kleinen Zielzahlen und die doppelte Zählung eines räumlich fehlplatzierten Haushalts als Überschuss und Defizit erlauben Werte über 100 %. Die seltenen großen Haushalte bleiben schwierig.

Der angestrebte Größenfehler von 13 % wurde in keinem Zeitlauf erreicht. Die drei Startwerte teilen sich dieselben Zensusziele. Sie messen die Stabilität innerhalb Braunschweigs. Die Messung erlaubt weder eine Aussage zur Übertragbarkeit auf andere Städte noch eine Validierung einzelner realer Haushalte. Für einen Folgeversuch wäre es sinnvoll, die Verfügbarkeit passender großer Haushalte und Trainingsbeispiele mit echten Verbesserungen gezielt zu untersuchen.

## Vergleich unter gleichem Zeitlimit

Alle Methoden starten mit denselben Haushaltsinstanzen aus [H](VARIANT_GH_BRAUNSCHWEIG.md) des jeweiligen Starts. Pro Quelle und Start sind es 136.610 Haushalte mit 249.694 Personen. Zur Auswertung kommen immer dieselben 3.126 separat modellierten Personen hinzu. Die Zielwerte sind die 5.132 Braunschweiger 100-m-Zellen. Wir vergleichen die Summen der absoluten Abweichungen aller Zellen und Klassen, geteilt durch die jeweilige Zielsumme (WAPE). Kleine Werte sind besser. Die gemeinsame Kennzahl enthält die 20 Alters- und Geschlechtsklassen und die sechs Größenklassen mit ihrem jeweiligen Gewicht nach Zielsumme.

| Verfahren im Zeitvergleich | Steuerung der H+-Suche |
|---|---|
| Zufall (`Random`) | Zwei unabhängig zufällig gebildete Gruppierungen, anschließend zufällige Verfeinerung |
| Bisheriges Ensemble (`Ensemble`) | Nur modellgeführte Gruppierungen. Extra Trees, Gradient Boosting und ein neuronales Netz lernen anhand der G-Paarversuche. |
| H+ (`HplusTime`) | Zufällige und ensemblegeführte Suche aus H. Der beste zulässige Stand je Quadrat wird mit dem Ensemble verfeinert. |
| M (`M`) | Wie H+ mit einer Graph-Attention-Schicht als Ersatz für die bisherige Gruppenwahl. Training anhand von Tauschversuchen zwischen jeweils acht Zellen. |

Die Uhr läuft **30 Sekunden pro Verfahren**, einschließlich Merkmalsberechnung für das Modell, Modellanpassung, Vorhersage, Gruppenauswahl und Suche.

**Nur M erzeugt seine Trainingsbeispiele innerhalb dieser Zeit.** Ensemble und H+ lesen die fertigen G-Paarversuche und die ganzzahlig optimierten Größenziele (MILP) aus dem [Archiv von G und H](VARIANT_GH_BRAUNSCHWEIG.md). Deren Rechenzeit zählt in diesem Vergleich nicht mit. Für Start 1234 waren es bei MiD 28,9 s für die G-Versuche und 25,8 s für die Ziele, bei SynPop 18,4 s und 27,2 s. Für die Starts 1235 und 1236 lagen die G-Versuche in derselben Größenordnung. Die Ziele brauchten dort nur 7 bis 11 s, weil gleiche Zellaufgaben wiederverwendet wurden. Beide Rechnungen fielen schon beim Aufbau von H an, also bei der Ausgangslage aller vier Verfahren. Das Zeitlimit ist damit für die Suche ab H gleich, der gesamte Aufwand für das jeweilige Modell nicht. Gegenüber M sind Ensemble und H+ dadurch begünstigt.

Die Zufallsvariante kann diese Zeit fast vollständig für die Suche nutzen. Modell und Datenquellen bleiben pro Start getrennt. Das gemeinsame Einlesen, der Aufbau der identischen H-Ausgangsblöcke, ein Kompilierungslauf auf künstlichen Daten sowie Speichern und unabhängige Rückprüfungen liegen außerhalb des Zeitlimits. Eine fertige Lösung für ein Quadrat zählt nur, wenn der Suchschritt mit bewerteter Zuordnung bis zum Stichtag abgeschlossen war. Bereits laufende Aufgaben dürfen danach auslaufen. Ihre verspäteten Ergebnisse werden verworfen. Laufzeiten stehen als Wandzeit in Sekunden in den Tabellen.

Die Verfahren laufen je Quelle nacheinander. Ihre Reihenfolge rotiert mit dem Startwert. MiD nutzt 16 parallele Aufgaben auf dem Projektserver, SynPop 10 auf dem lokalen Rechner. BLAS und OpenMP verwenden je einen Thread. Die Quellen sind jeweils mit dem gleichen Zeitlimit pro Verfahren ausgewertet. Ein direkter Geschwindigkeitsvergleich zwischen beiden Rechnern wäre unzulässig. Zeitgrenzen führen selbst bei festen Zufallszahlen zu kleinen Unterschieden zwischen Wiederholungen.

Die [ursprünglichen H+-Läufe](VARIANT_HPLUS_BRAUNSCHWEIG.md) hatten feste Rundenzahlen. Im Zeitvergleich sind bis zu 96 Runden je Ausgangssuche und bis zu 48 für die erste Verfeinerung vorgesehen. Bei Restzeit folgen weitere kurze Verfeinerungen. Bei knappem Zeitbudget werden die Abschnitte verkürzt. Die erste Stichprobe mit sechs Sekunden hatte alle GNN-Ergebnisse nach der Zeitgrenze geliefert. Jetzt werden kurze Abschnitte so eingeplant, dass die Modellvorschläge noch berücksichtigt werden können. Eine separate Prüfung verlangt Abdeckung aller für die Gruppierung relevanten Quadrate. Die Stichprobe fließt nicht in die Stadtkennzahlen ein.

## Was das Graphnetz lernt

Jede belegte Zelle ist ein Knoten. Für jede Kategorie werden Überschüsse und Defizite gegenüber den lokalen Zielwerten berechnet. Die gerichteten Verbindungen zwischen zwei Zellen fassen die Wege über gemeinsame Kategorien zusammen. Die vier Gruppen sind Haushaltsgrößen, Seniorenstatus, Gebäudetypen und Alter × Geschlecht. Drei weitere Verbindungsmerkmale beschreiben die Überschneidungen bei Haushaltsgrößen, Erwerbstätigen je Haushalt und Erwerbsgruppen. Damit entsteht ein Zellgraph mit elf Merkmalen pro gerichteter Verbindung. Die Mitglieder der Haushalte bleiben in den Eingangsdaten zusammen. Für das Netz werden auf Zellebene aggregierte Merkmale verwendet.

In drei zufälligen Aufteilungen je Quadrat werden Gruppen von acht Zellen gezogen. Jede Gruppe erhält einen eigenen H+-Versuch von drei Runden aus dem eingefrorenen H-Bestand. Trainingsziel ist die tatsächliche Verringerung der absoluten Größenabweichung, einschließlich Nullgewinnen. Die Modellrechnung verwendet den Logarithmus von eins plus Gewinn. Die Aufteilung in drei Testgruppen hält jeweils ganze Kilometerquadrate zurück. Alle Beispiele eines Quadrats bleiben in derselben Testgruppe. Für jedes Quadrat verwendet die Suche nur ein Modell, das auf den übrigen beiden Gruppen trainiert wurde.

Das kleine Graph Neural Network (GNN) kombiniert die Merkmale von Zielzelle, Nachbarzelle und Verbindung mit acht lernbaren Kanälen. Eine Graph-Attention-Schicht (GAT) gewichtet die Nachrichten der Nachbarn und schließt Verbindungen zur eigenen Zelle aus. Aus den Nachrichten schätzt das Netz den Gewinn für die Gruppe. Für die spätere Auswahl wird die gelernte Aufmerksamkeit in beide Richtungen zusammengeführt. Die Suche bevorzugt damit passende Partner bei der Gruppierung. Der Gruppengewinn ist ein Trainingssignal, keine Garantie für einen erfolgreichen Tausch im gesamten Quadrat.

Der bestehende [H+-Algorithmus](VARIANT_HPLUS_BRAUNSCHWEIG.md) verteilt ganze Haushalte in Paketen und über Tauschketten. Der beste zulässige Stand je Quadrat folgt derselben Gewichtung von 6 für Größen, 1 für Alter × Geschlecht und je 0,1 für Seniorenstatus und Gebäude. Die Summe der lokalen Fehler pro Merkmalsgruppe und Kilometerquadrat darf gegenüber H nicht steigen. **Einzelne Zellen können schlechter werden.** Die erreichten Personen- und Haushaltszahlen, die Erwerbsgruppen und die Zahl der Haushalte mit null bis sechs Erwerbstätigen bleiben in jeder 100-m-Zelle genau erhalten. Auch alle geprüften Kilometerbilanzen bleiben gleich, einschließlich der Fahrzeugklassen bei MiD. Das Modell erzeugt keine neuen Haushaltsvorlagen.

## Prüfungen

In allen 24 Messungen waren die 160 Kilometerquadrate mit Haushalten abgedeckt. Bei den drei lernenden Verfahren wurden in allen 99 Quadraten mit mehr als 16 belegten Zellen rechtzeitig modellgesteuerte Vorschläge bewertet. Kleinere Quadrate werden ohnehin als ganze Gruppe bearbeitet. Der späteste übernommene Vorschlag lag bei 29,9996 Sekunden. 280 zu spät abgeschlossene Vorschläge blieben unberücksichtigt. Einschließlich Auslaufen der Rechenaufgaben dauerte die jeweilige Messung 30,004 bis 30,045 Sekunden.

Alle Zuordnungen wurden nach dem Speichern aus den Einzelinstanzen erneut aggregiert. Für MiD erfolgt diese Prüfung auf dem Projektserver. Lokal liegen ausschließlich aggregierte MiD-Daten und gruppenbezogene Diagnosen vor. Die gespeicherten Tabellen wurden für alle Starts erneut eingelesen und gegen die H-Referenz und die früheren Kennzahlen geprüft. Die Klassenbeiträge stimmen mit dem Größenfehler des jeweiligen Verfahrens überein.

Die Projekttests ergaben 1.029 bestandene und sieben wegen fehlender Referenzdateien übersprungene Tests, darunter 14 bestandene neue Tests für M. Die Shell-Tests liefen mit Git Bash, die Symlink-Tests unter WSL. Die Tests der früheren Summen- und Altersverfahren meldeten numerische Warnungen und eine Pandas-Warnung. Der Produktionslauf und die alten Ergebnisdateien wurden nicht geändert.

## Reproduktion

Vorausgesetzt werden die H- und H+-Archive und die [vorhandene H+-Umgebung](VARIANT_HPLUS_BRAUNSCHWEIG.md#reproduktion-und-dateien). Für M sind keine weiteren Pakete nötig. Die Berechnung verwendet NumPy mit analytischen Ableitungen für die Aufmerksamkeitsgewichte und Nachrichten, 80 Adam-Schritte pro Modell und den mit Numba kompilierten H+-Suchkern. Der Code läuft auf CPUs.

```powershell
$py = ".venv/Scripts/python.exe"
$env:PYTHONPATH = "$PWD/data/work/hp-deps;$PWD/data/work/gh-deps"
$env:OPENBLAS_NUM_THREADS = "1"
$env:OMP_NUM_THREADS = "1"
$env:MKL_NUM_THREADS = "1"
& $py -m pytest -q tests/test_variant_m.py
& $py -m tools.variant_m_pilot --source both --sample --host project-server
& $py -m tools.variant_m_pilot --source mid --seed 1234 1235 1236 --workers 16 --host project-server
& $py -m tools.variant_m_pilot --source synpop --seed 1234 1235 1236 --workers 10
& $py -m tools.variant_m_pilot --source cached --seed 1234 1235 1236
```

Der letzte Befehl überprüft und bewertet die gespeicherten Läufe ohne erneutes Optimieren. Nach einem Abbruch können abgeschlossene Kombinationen von Quelle und Startwert weiterverwendet werden. Die Startwerte 1235 und 1236 liegen in `seed-1235/` und `seed-1236/`, Start 1234 direkt in `data/outputs/joint-pilot/variant-m/`. Die Stichprobe liegt getrennt in `sample/`.

| Dateien | Inhalt |
|---|---|
| `paired_runs.csv`, `mean.csv` | Alle Zeitvergleiche und Mittelwerte pro Quelle. Die Differenzen zu H+ sind in Prozentpunkten angegeben. Negative Differenzen bedeuten weniger Fehler. |
| Je Start `metrics.csv`, `mobility.csv`, `proxy.csv`, `city.csv` | Vollständige Tabellen mit den archivierten Vorgängern, beiden Bevölkerungsschichten und Mobilitätskontrollen |
| Je Start `timed.csv` | Nur die vier Verfahren mit gleichem Zeitlimit, einschließlich Modellzeiten, später Ergebnisse und Abdeckung |
| `M_MiD_including_residual.parquet`, `M_SynPop_including_residual.parquet` | Die 100-m-Zelltabellen von M mit der separaten Bevölkerung |
| Je Quelle `size_classes.csv`, `errors.parquet`, `groups.parquet` | Beiträge der Größenklassen, absolute Fehler je Zelle und zurückgehaltene Gruppenprognosen mit nullbasierten Zellpositionen |
| Je Quelle `run.json`, `M.parquet` und weitere Verfahren | Laufzeiten, Kontrollsummen und Aggregate für Privathaushalte |

Die SynPop-Vorlagen stammen aus [SynPop-DE von Napiontek und Pichler](https://doi.org/10.31235/osf.io/zha8v_v1), [Daten und Lizenz CC BY 4.0](https://synpop.de/data/). Gruppenauswahl und räumliche Neuzuordnung in diesem Pilot sind eigene Bearbeitungen.
