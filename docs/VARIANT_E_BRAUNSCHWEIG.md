# Variante E in Braunschweig auf 100 m

**Für eine MiD-basierte Verkehrssimulation ist E der stärkste Kandidat bei Alter und Geschlecht.** Gegenüber [D mit Erwerbstätigenschutz](VARIANT_D_BRAUNSCHWEIG.md) sinkt der Fehler auf 100 m von 20,93 % auf 18,91 %, der Einwohnerfehler von 3,03 % auf 2,66 %. Alle zehn Erwerbstätigengruppen bleiben je Zelle gleich. E mit SynPop-DE kommt bei der Einwohnerzahl auf 2,54 %. C+ erreicht hier weiterhin den kleinsten Fehler mit 2,12 %.

**Die Haushaltsgrößen bleiben eine Schwäche.** E mit MiD trifft ihre Verteilung über die ganze Stadt bis auf 0,18 %, aber in den einzelnen 100-m-Zellen beträgt der Fehler 16,50 %. Bei D mit Schutz liegt er bei 15,51 %, bei B mit Schutz bei 12,62 % und bei A bei 9,53 %. Auch der Gebäudeindikator verschlechtert sich gegenüber D mit Schutz. Die Produktionskonfiguration bleibt unverändert.

## Vergleich auf denselben 5.132 Zellen

Alle Werte in Prozent, kleinere Werte sind besser. Die erste Tabelle verwendet die gleiche Ergänzung von 3.126 Personen für alle Verfahren. Die Spalten messen den absolut summierten Fehler geteilt durch die jeweilige Zielsumme (WAPE). Für „gemeinsam“ werden die Abweichungen aller 20 Alters- und Geschlechtsklassen und der sechs Haushaltsgrößen zusammengezählt und durch die Summe aus Einwohnern und Haushalten geteilt. Das ist kein Anteil falsch zugeordneter Menschen. Die Zahlen beziehen sich auf die Übereinstimmung mit den zur Anpassung verwendeten Zensusvorgaben. Sie erlauben keine Aussage über tatsächlich beobachtete Haushalte oder Wege.

| Verfahren | Einwohner | Alter × Geschlecht | HH-Größen | Gemeinsam | Seniorenstatus | Gebäudeindikator |
|---|---:|---:|---:|---:|---:|---:|
| A · MiD-Bestand | 9,09 | 29,74 | **9,53** | 22,65 | 19,72 | 4,58 |
| B · freier Tausch | 2,98 | 21,57 | 12,16 | 18,27 | 7,77 | 8,57 |
| B mit Schutz | 3,39 | 21,30 | 12,62 | 18,25 | 9,90 | 7,25 |
| C · SynPop | 2,40 | 27,43 | 12,77 | 22,29 | **3,84** | 17,77 |
| C+ · SynPop und harmonisierte Haushalte | **2,12** | 27,56 | 15,26 | 23,25 | 5,16 | 17,66 |
| D · MiD vor Tausch | 5,35 | 28,71 | 14,79 | 23,83 | 19,63 | **4,45** |
| D · freier Tausch | 2,74 | 21,24 | 15,31 | 19,16 | 8,88 | 8,28 |
| D mit Schutz | 3,03 | 20,93 | 15,51 | 19,03 | 10,67 | 6,91 |
| E · MiD vor lokalem Tausch | 3,72 | 21,02 | 18,87 | 20,26 | 9,56 | 12,48 |
| **E · MiD** | 2,66 | **18,91** | 16,50 | **18,06** | 9,43 | 11,30 |
| E · SynPop vor lokalem Tausch | 3,62 | 21,81 | 19,55 | 21,02 | 9,58 | 14,91 |
| **E · SynPop** | 2,54 | 19,20 | 16,32 | 18,19 | 9,14 | 12,56 |

Die Gebäudespalte vergleicht eine grobe Zuordnung von Haushaltstypen zu Gebäudeklassen mit den Anteilen des Wohnungsbestands. Die Übereinstimmung ist nur ein Anhaltspunkt. „Vor lokalem Tausch“ enthält bereits die Gewichtsberechnung, die ganzzahlige Stadtauswahl, die Verteilung auf 1 km mit Tausch und die erste Platzierung auf 100 m.

## Stadtbilanz, räumlicher Fehler und Ausreißer

Für beide E-Läufe ergeben 136.610 vollständige Privathaushalte genau 249.694 Personen. Die 3.126 zusätzlich modellierten Personen stammen aus [D](VARIANT_D_BRAUNSCHWEIG.md) und verteilen sich auf 379 Zellen mit positivem Einwohnerziel und ohne Haushalte. Sie haben keine eigenen Mobilitätsprofile. Einschließlich dieser Personen trifft E das gerundete Stadtziel von 252.820. Der ungerundete Wert beträgt 252.820,36. Dieser Treffer ist vorgegeben. Die 136.610 Haushaltsplätze entsprechen den ganzzahligen D-Quoten, das ungerundete Haushaltsziel beträgt 136.604,25.

| Verfahren | Einwohner 100 m ohne Ergänzung | Mit Ergänzung | Mit Ergänzung 1 km | 1–5 Haushalte auf 100 m | Einwohner mit Ergänzung |
|---|---:|---:|---:|---:|---:|
| B mit Schutz | 4,62 % | 3,39 % | 2,16 % | 18,16 % | 255.620 |
| C+ | 3,35 % | 2,12 % | 1,67 % | 13,21 % | 252.138 |
| D mit Schutz | 4,26 % | 3,03 % | 2,10 % | 14,89 % | 255.542 |
| E · MiD | 3,89 % | 2,66 % | 0,25 % | 18,26 % | 252.820 |
| E · SynPop | 3,77 % | 2,54 % | 0,18 % | 16,21 % | 252.820 |

Auf 1 km fällt der Fehler bei Alter und Geschlecht von 5,07 % bei D mit Schutz auf 2,01 % bei E mit MiD und 2,27 % bei E mit SynPop. Bei Haushaltsgrößen steigt er von 2,31 % auf 4,04 % bzw. 4,00 %. Kleine Zellen bleiben schwierig. In den 574 Zellen mit einem positiven Ziel bis fünf Haushalte sind beide E-Läufe beim Einwohnerfehler schwächer als D mit Schutz.

Mit Ergänzung beträgt die Summe absoluter Einwohnerabweichungen 6.714 bei E mit MiD, 6.428 bei E mit SynPop und 7.652 bei geschütztem D. In 95 % der Zellen liegt die Abweichung bei E höchstens bei rund 4,09 bzw. 4,00 Personen. Besonders auffällig ist `CRS3035RES100mN3244300E4358300` mit einem Ziel von 545,45 Personen und acht Haushaltsplätzen. Selbst mit den größten verfügbaren Haushalten wären nur 48 Personen bei MiD und 64 bei SynPop möglich. Die Zuordnung liefert 43 bzw. 49. Die Zensusziele bleiben überall unverändert. Die realisierten Haushalte können diese Ziele lokal verfehlen. Ein Teil der Differenz könnte auf Bewohner außerhalb von Privathaushalten entfallen. Dafür fehlt hier ein unabhängiger Nachweis.

## Erwerbstätigkeit und Mobilität

E mit MiD übernimmt die zehn Erwerbstätigenzahlen je 100-m-Zelle von D mit Schutz. Gegen die archivierten ganzzahligen PopulationSim-Vorgaben bleibt damit ein Fehler von **3,76 %**. Bei Pkw und Fahrrädern liegen die Vorgaben auf 1 km. Dort sinkt der Fehler von 0,35 % auf 0,23 % bzw. von 0,67 % auf 0,27 %. Die Fahrzeugmerkmale werden auf 100 m nicht optimiert.

E mit SynPop übernimmt aus D je Zelle die Anzahl der Haushalte mit null bis sechs Erwerbstätigen. Der Erwerbsstatus jedes ausgewählten Mitglieds stammt aus dem [SynPop-Datenwörterbuch](https://synpop.de/data/) mit den Codes 3 bis 5 für Erwerbstätige. Die Auswahl verändert die ursprüngliche Zahl von 131.997 auf 121.332, ebenso viele wie bei D mit Schutz. Die Gesamtzahl stimmt auch für jede einzelne Zelle. Die ursprünglichen MiD-Grenzen bei 16 und 60 Jahren lassen sich aus SynPop-Altersgruppen nur näherungsweise abbilden. Für den Vergleich werden je Geschlecht die Gruppen unter 30, 30–39, 40–49 und ab 50 verwendet. Die jüngste Gruppe kann bei SynPop auch 15-Jährige umfassen. 42 der 165 gröberen Erwerbsprofile aus D fehlten im SynPop-Bestand. Der letzte lokale Tausch hält die acht erreichten SynPop-Gruppen je Zelle fest.

Bei diesen acht Gruppen beträgt der Fehler gegenüber dem zusammengefassten geschützten D auf 100 m **8,09 %**, auf 1 km 1,43 % und stadtweit 0,28 %. Die 3,76 % für MiD verwenden andere Zielwerte und Klassen. Ein direkter Vergleich dieser Prozentzahlen wäre irreführend. Es gibt hier keine gleichwertige Prüfung der SynPop-Fahrzeugausstattung oder simulierter Wege.

## Wie stabil ist der knappe Vorsprung?

Der direkte Vergleich oben verwendet wie bisher Startwert 1234. Zwei weitere Startwerte für E bestätigen die Reihenfolge. Die Bandbreiten beziehen sich auf die drei Läufe mit unveränderten Kontrollen und der gleichen Ergänzung. A bis D bleiben die archivierten Vergleichsläufe. Das ist eine Empfindlichkeitsprüfung gegenüber der Zufallsauswahl im selben Gebiet.

| Verfahren | Einwohner 100 m | Alter × Geschlecht | HH-Größen | Gemeinsam |
|---|---:|---:|---:|---:|
| E · MiD | 2,66–2,69 % | 18,85–18,92 % | 16,49–16,63 % | 18,06–18,07 % |
| E · SynPop | 2,53–2,54 % | 19,20–19,24 % | 16,31–16,37 % | 18,19–18,24 % |

Der Zugewinn im gemeinsamen Maß gegenüber B mit Schutz (18,25 %) ist klein. Wer die Haushaltsgrößen vor Ort höher gewichtet, kann B mit Schutz bevorzugen. Für den nächsten MiD-Versuch sollten die Größenklassen bereits bei der Verteilung auf 1 km enger gesteuert und die Auswirkungen auf Alter und Geschlecht erneut gemessen werden.

## Vorgehen und Grenzen

1. **Getrennte Spenderbestände.** MiD verwendet das Haushaltsgewicht `H_GEW` aus den vorliegenden Spenderdateien. Ein SHA-256-Abgleich umfasst alle 19 Teilrechnungen von D. SynPop startet mit gleichem Gewicht je Haushalt aus der Stadtdatei 03101. Beide behalten vollständige Haushalte einschließlich ihrer Mitglieder. Die Modellrechnung verwendet die ursprünglichen Zensusziele aus dem Stadtvergleich sowie die ganzzahligen Haushaltsplätze und den Erwerbstätigenschutz von D. Beide E-Läufe hängen damit vom bisherigen MiD-Lauf ab.
2. **Stadt.** Eine gedämpfte Variante des iterativen Haushaltsgewichtens (IPU) berücksichtigt die 20 gekreuzten Gruppen aus Alter und Geschlecht, Einwohner, Haushaltsgrößen, Seniorenstatus, die angenäherten Gebäudeklassen und die Zusatzmerkmale. Erwerbsprofile bekommen feste Platzzahlen. Die übrigen Merkmale dürfen abweichen. Nach der Gewichtung werden ganze Haushalte je Profil und Größe gezogen. Eine Korrektur innerhalb der Profile trifft das Personenziel. Sie verwendet unterstützte Größenwechsel und meldet einen Fehler, wenn kein direkter Schritt möglich ist. Sie garantiert keine Lösung für beliebige Spenderbestände.
3. **1 km und 100 m.** Das Verfahren erhält den Bestand je übergeordneter Ebene. Die ganzzahlige Verteilung berücksichtigt, welche Personen und Merkmale die noch freien Plätze voraussichtlich beisteuern. Ein Tausch verbessert die gewichtete Abweichung nur innerhalb der zulässigen Erwerbsprofile. Auf 100 m bleiben alle 164 Kilometerbilanzen unverändert, darunter 160 Gebiete mit Haushalten. Der letzte Tausch verschiebt bei MiD 25.945 und bei SynPop 30.653 Haushaltsinstanzen.
4. **Prüfung.** Die gespeicherten Zuordnungen werden erneut eingelesen und je Zelle für beide Stände unabhängig aufsummiert. Die Prüfung umfasst die Haushaltsplätze, Altersgruppen, Erwerbszahlen, das private Personenziel und die Kilometerbilanzen. Die Auswertung rekonstruiert alle acht früheren Vergleichsstände und prüft sämtliche Kennzahlen gegen die D-Berichte.

| Quelle | Vorlagen | Davon verwendet, verschieden | Höchste Zahl gleicher Vorlagen | Lauf mit Einlesen und Prüfung |
|---|---:|---:|---:|---:|
| MiD | 218.097 | 68.212 | 174 | 61,9 s |
| SynPop | 136.611 | 120.681 | 7 | 35,7 s |

Die Zeiten beziehen sich auf den Hauptlauf, einschließlich der Eingabedaten und Rückprüfung pro Quelle, ohne die vorangegangene Erstellung von D und die gemeinsame Auswertung. MiD lief auf dem Projektserver, SynPop lokal. Die Wiederverwendung ist bei MiD ausgeprägter. Diese Abhängigkeit ist insbesondere vor der Übernahme von Wegeprofilen zu beachten.

**Anpassung am Pilotgebiet.** Im ersten Versuch lag der MiD-Fehler beim Gebäudeindikator schon stadtweit bei 42,24 %. Die Gewichtung war nach 32 Schritten unzureichend. Die Stadt verwendet jetzt 256 Aktualisierungen, das lokale Verfahren je 18. Die Gewichte je Einzelmerkmal sind 3 für Einwohner, 2 für jede Haushaltsgröße, 1 für Senioren- und Gebäudegruppen sowie 1,5 für jede Alters- und Geschlechtsklasse und die jeweiligen Zusatzmerkmale. Zusätzlich berücksichtigt die Verteilung jetzt die noch zu besetzenden Plätze. Der städtische Gebäudefehler fällt auf 0,13 %, der 100-m-Einwohnerfehler von 4,04 % auf 2,66 % bei MiD und von 4,30 % auf 2,54 % bei SynPop. Die Eingriffe wurden gemeinsam getestet. Das erlaubt keine isolierte Zuschreibung des Gewinns.

Die gewichteten Zielwerte ändern sich in den letzten acht Schritten über die Stadt relativ zur gesamten Zielsumme um 0,005 % bzw. 0,010 %. Auf 1 km sind es inklusive der abschließenden Angleichung 2,09 % bzw. 2,34 %, bei den lokalen Rechnungen im Median 2,55 % bzw. 3,04 %. Der feste Rechenumfang ist ein Pilotkompromiss. Für die weichen Ziele ist keine vollständige Konvergenz belegt.

## Reproduktion

Die Eingaben sind der Pilot `synpop-1234`, die archivierten MiD-Kontrollen und `variant-d/cleancensus-d-7b3v88nj` einschließlich des Unterordners `protected`. Aus dem Projektverzeichnis in PowerShell lässt sich die Auswertung ohne erneute Auswahl reproduzieren.

```powershell
$py = ".venv/Scripts/python.exe"
& $py -m tools.variant_e_pilot --source cached
& $py -m pytest -q tests/test_variant_e.py
```

Für eine neue Rechnung auf den vorbereiteten Daten dienen diese Befehle. Der erste prüft das größte Kilometerquadrat mit 93 Zellen, 5.138 Haushalten und 7.804 Personen. Der zweite führt beide Stadtläufe aus. Weitere Startwerte werden separat gespeichert.

```powershell
& $py -m tools.variant_e_pilot --host project-server --source both --first-group
& $py -m tools.variant_e_pilot --host project-server --source both
& $py -m tools.variant_e_pilot --host project-server --source both --seed 1235
& $py -m tools.variant_e_pilot --host project-server --source both --seed 1236
```

Unter `data/outputs/joint-pilot/variant-e/` liegen die lokalen Ergebnisse. `metrics.csv` enthält 696 Kennzahlen mit und ohne die Ergänzung, `mobility.csv` die MiD-Vergleiche, `proxy.csv` die getrennte SynPop-Auswertung und `city.csv` die Stadtsummen. Die Dateien `E_MiD_including_residual.parquet` und `E_SynPop_including_residual.parquet` enthalten die 100-m-Zellwerte mit Ergänzung. Unter `mid/` und `synpop/` stehen die jeweiligen privaten Zellwerte vor und nach dem lokalen Tausch sowie die Laufdaten mit Anpassungsdiagnose. Die separaten Startwerte stehen in `seed-1235/` und `seed-1236/`, der erste Entwicklungsstand unter `initial/`.

Die MiD-Zuordnung bleibt auf dem Projektserver in `~/prod100_sumo_20261219/diagnostics-mid-lod2/cleancensus-e-340eqndc/assignment.parquet`. Die SynPop-Zuordnung liegt lokal in `synpop/assignment.parquet`. Beide enthalten pro Haushaltsinstanz die Vorlage und die Zelle vor und nach dem letzten Tausch. Nur aggregierte Zellwerte und Laufstatistiken werden aus der MiD-Rechnung übertragen.

**Datenquelle.** Napiontek, J. und Pichler, P.-P. (2026), [SynPop-DE](https://doi.org/10.31235/osf.io/zha8v_v1), [Daten und Lizenz CC BY 4.0](https://synpop.de/data/). Die hier gezeigten E-Ergebnisse stammen aus der eigenen Neugewichtung und räumlichen Verteilung für Braunschweig.
