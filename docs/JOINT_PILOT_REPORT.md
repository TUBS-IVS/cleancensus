# Braunschweig auf 100 m · Gemeinsame Harmonisierung und Variante C

**Entscheidung vom 21.12.2026** · Für eine möglichst gute Einwohnerverteilung je Zelle gewinnt C mit Altersanpassung. Für einen breiteren Einsatz mit MiD-Merkmalen empfehle ich, den lokalen Tausch vorhandener Haushalte weiterzuverfolgen. Er erhält die Personen- und Merkmalsbestände jedes Quadratkilometers und erreicht den kleinsten gemeinsamen Fehler für Alter, Geschlecht und Haushaltsgröße. Haushaltsgrößen und der Gebäudeindikator verschlechtern sich gegenüber dem bisherigen MiD-Lauf. Die Produktionsvorgaben bleiben unverändert.

## 1 · Gesamtstadt

5.132 Zellen gemäß Regionalem Gemeindeschlüssel mit Präfix 03101, 164 ganz oder teilweise enthaltene Kilometerquadrate und 19 archivierte MiD-Teilrechnungen. In allen Spalten steht der Fehler gegenüber denselben vorbereiteten, ungerundeten CleanCensus-Zielen. Die ersten fünf Fehlerspalten beziehen sich auf 100 m. Kleinere Werte sind besser.

| Ganze Haushalte | Einwohner | Größen | Seniorenstatus | Alter × Geschlecht | Alter × Geschlecht + Größen | Einwohner je 1 km | Personen stadtweit |
|---|---:|---:|---:|---:|---:|---:|---:|
| MiD bisher | 10,32 % | **9,53 %** | 19,72 % | 30,34 % | 23,04 % | **1,87 %** | 252.494 |
| MiD mit Tausch | 4,21 % | 12,16 % | 7,77 % | **22,17 %** | **18,66 %** | **1,87 %** | 252.494 |
| SynPop mit ursprünglichen Typanteilen | 3,68 % | 12,69 % | 6,49 % | 28,20 % | 22,76 % | 2,16 % | 249.317 |
| C mit bisherigen Zensuszielen | 3,63 % | 12,77 % | **3,84 %** | 28,03 % | 22,68 % | 1,95 % | 249.075 |
| C mit gemeinsamer Haushalts- und Altersanpassung | **3,35 %** | 15,26 % | 5,16 % | 28,16 % | 23,64 % | 1,96 % | 249.012 |

Der Fehler (WAPE) summiert die Beträge der Zellabweichungen über alle Zellen und Kategorien und teilt sie durch die Summe der jeweiligen Referenzwerte. Für 1 km werden beide Seiten vor der Betragsbildung nach Kilometerquadrat zusammengefasst, jeweils nur für den Stadtanteil. Bei Nenner null zählt der absolute Fehler. Die 26 gemeinsamen Kategorien umfassen 20 Alters- und Geschlechtsklassen und sechs Haushaltsgrößen. Für den älteren Alterszuschnitt lassen sich sechs Bänder je Geschlecht exakt abgleichen (0–14, 15–17, 18–29, 30–39, 40–49, 50+). Dafür ergeben sich 19,07 % bei MiD, 17,59 % mit Tausch und 22,86 % bei C. Die Beurteilung hängt also auch vom Alterszuschnitt ab. Die historischen 38 Merkmale sind ein eigener Test in Abschnitt 4.

**Was die Stadtsumme verdeckt.** Das Einwohnerziel beträgt 252.820,36. In 411 Zellen sind null Haushalte vorgegeben, davon haben 379 zusammen 3.126,18 rechnerische Einwohner. Alle Varianten mit ganzen Privathaushalten erreichen dort null Einwohner. In den übrigen Zellen liegt MiD insgesamt 2.799,82 Personen über Ziel und C 619,18 darunter. Insgesamt fehlen so bei MiD 326,36 und bei C 3.745,36 Personen. Die Abweichung kann z. B. auf unterschiedliche Grundgesamtheiten zurückgehen. Eine Zuordnung zu Wohnheimen lässt sich daraus nicht ableiten. Vor einer produktiven Nutzung sollte man für Personen außerhalb der abbildbaren Privathaushalte eine eigene Datenbasis prüfen.

| Einwohnerfehler in Personen | Absolut summiert | 95. Perzentil je Zelle | Maximum je Zelle | WAPE in 574 kleinen Zellen¹ |
|---|---:|---:|---:|---:|
| MiD | 26.095,74 | 12,69 | 514,45 | 36,89 % |
| MiD mit Tausch | 10.648,26 | 6,85 | 504,45 | 15,30 % |
| C | 9.188,15 | 5,49 | 501,45 | 15,28 % |
| C mit Altersanpassung | 8.473,74 | 4,95 | 488,45 | 13,21 % |

¹ Positives Haushaltsziel bis einschließlich fünf. Im größten Ausreißer von C stehen 545,45 Einwohner nur 8,49 Haushalten gegenüber. Der Gebäudeindikator vergleicht drei grobe Klassen mit auf Haushalte skalierten Wohnungsanteilen. Sein Fehler steigt von 4,58 % über 8,57 % mit Tausch auf 17,77 % bei C. Die Quellen verwenden unterschiedliche Typisierungen und der Wohnungsbestand enthält auch unbewohnte Wohnungen. Der Indikator ist daher nur ein Hinweis.

## 2 · Was C tatsächlich testet

- Die [Braunschweiger SynPop-DE-Datei](https://data.synpop.de/03101/synthetic_population_03101.parquet) wurde gegen den [Katalog](https://synpop.de/catalog.json) geprüft. 249.318 synthetische Personen bilden 136.611 Haushalte in 92 Kombinationen von Größe, Zahl der Mitglieder ab 65 und Gebäudetyp. Mitglieder bleiben zusammen. Die zehn Altersgruppen je Geschlecht folgen dem [Datenwörterbuch](https://synpop.de/data/). Größen von sieben und acht zählen zur Klasse 6+, für die Personenzahl zählt jedes Mitglied.
- C schätzt die räumliche Verteilung. Kreisweite Typanteile dienen als Startwerte. Eine iterative Gewichtung berücksichtigt Einwohner, Größen, Seniorenstatus, Gebäude und Alter. IPF gleicht die Zeilen- und Spaltensummen erst für die Kilometerquadrate und dann für 100 m ab. Ein ganzzahliges Transportproblem rundet auf die archivierten Haushaltsquoten. Anschließend werden ganze Haushalte ausgewählt und innerhalb des jeweiligen Stadtanteils pro Quadrat getauscht. Für die Tausche zählen absolute Abweichungen mit Gewichten 2 für Einwohner, je 1 für Größe und Seniorenstatus, 0,5 für jede Alters- und Geschlechtsklasse und 0,25 für jede Gebäudeklasse. Es gibt 80 Vorschlagsrunden. Das ist eine Heuristik ohne Optimalitätsgarantie.
- Beim MiD-Tausch werden nur die bereits ausgewählten Haushalte mit derselben Tauschregel neu platziert. Der Ausgangsbestand wurde gegen den archivierten Zellbestand geprüft. Die Haushaltszahl jeder Zelle und sämtliche gemessenen Merkmalszahlen je Quadrat bleiben beim Tausch erhalten. Die archivierte Verteilung wurde auf dem Quellrechner verarbeitet. Lokal liegen nur aggregierte MiD-Zellwerte.
- Das feste anteilige Haushaltsziel ist 136.604,252. Relativ zum SynPop-Bestand ergibt das den Faktor 0,99995060. Die frühere Rundung liefert 136.610 Plätze (Faktor 0,99999268). Die archivierte MiD-Ausgabe enthält in einer Zelle von Batch 034 zehn statt acht Haushalte und insgesamt 136.612. MiD bleibt dort unverändert, C hält die acht Plätze ein. Diese Abweichung gilt auch für den Tausch.
- C nutzt 131.759 verschiedene Haushalts-IDs für die 136.610 Plätze, maximal zweimal je ID. Bei ursprünglichen Anteilen werden 136.610 verschiedene Vorlagen genutzt. Vor dem Runden erreicht C anteilig 8,79 % Einwohnerfehler und 8,33 % Größenfehler. Erst die konkrete Auswahl und die Tausche liefern die Ergebnisse aus Abschnitt 1. Die Änderung der Typanteile erhöht die Zahl gemischter Seniorenhaushalte von 4.942 im ursprünglichen Kreisbestand auf 7.176 bei C. Das lokale Vergleichsziel summiert sich auf 7.353,19.
- Eine Zufallsverteilung innerhalb der Kilometerquadrate mit denselben Haushaltsquoten ergibt 20,47 % Einwohnerfehler. Bei Zufall innerhalb bereits angepasster Größenklassen sind es 3,68 %, beim Seniorenstatus jedoch 27,25 %. Die zweite Gegenprobe übernimmt den größten Teil der Einwohnerverteilung schon durch die Größenklassen.

**Stabilität über die Starts 1234, 1235 und 1236** · Die Spannweiten beschreiben drei Realisierungen. Gleiche Startzahlen garantieren bei geänderten Typzahlen keine identische Spenderauswahl.

| Zielvariante für C | Einwohnerfehler 100 m | Größenfehler 100 m |
|---|---:|---:|
| Bisherige Werte | 3,59–3,63 % | 12,77–12,80 % |
| Gemeinsame Haushaltstabellen | 3,61–3,66 % | 13,82–13,94 % |
| Zusätzlich halbe erreichbare Alterskorrektur | 3,58–3,59 % | 13,69–13,71 % |
| Zusätzlich volle erreichbare Alterskorrektur | 3,34–3,35 % | 15,18–15,26 % |

Die Kriterien gehen teilweise schon in die Anpassung ein. Gemessen ist die Übereinstimmung mit den Zensusvorgaben. Unabhängige Beobachtungen ganzer Haushalte auf 100 m liegen für diesen Versuch nicht vor. Auch eine perfekte Summenübereinstimmung würde keine realen Wohnorte belegen.

## 3 · Die fünf Änderungen in CleanCensus

Für die Harmonisierung wurden die Stadt, die archivierten Vergleichszellen und alle benötigten Nachbarzellen auf **7.206 Zellen in 296 vollständigen 1-km-Gruppen** erweitert. Das 100-m-Gitter ist nach Zell-ID, Eltern-ID und Zeilenfolge unverändert. Im kombinierten Ergebnis sind nach Parquet-Rücklesen 338 geschützte Spalten exakt gleich, darunter Bevölkerung, Haushaltszahl, Einzelalter und Geschlecht. Diese Gleichheit bezieht sich auf die festen Vorgaben. Die aus ganzen Haushalten erzeugte Bevölkerung kann davon abweichen.

1. **Prüfung der 22 Themen.** Der Rohdatenausschnitt unterscheidet 449.892 beobachtete Zahlen, 699.196 Geheimhaltungszeichen und 126.374 Felder ohne Quellzeile auf 100 m. Leere Felder und explizite Nullen werden separat erkannt. Das Archiv enthält 11 der im Profil erwarteten 17 harmonisierten Themen. Zwei fehlende Gebäudetabellen wurden nur für den Ausschnitt aus den Rohdaten aufbereitet. Inaktive oder unbelegte Regeln erhalten einen eigenen Status. Der nationale Profiltest ist für diesen Ausschnitt nicht vollständig anwendbar.
2. **Geburtsland.** Deutschland plus Ausland ergibt die Gesamtsumme. Die vier Untergruppen ergeben die Auslandssumme. In der Stadt verletzten vorher 4.783 bzw. 4.877 Zellen diese Regeln, danach jeweils null. Im gesamten Ausschnitt sinken die Zahlen von 6.732 bzw. 6.845 auf null. Auch die 1.117 für die neu gerechneten Themen verwendeten Kilometerquadrate und 22 übergeordneten 10-km-Gruppen bestehen die Geburtslandprüfung. Für die anderen Themen liegt keine vollständige 10-km-Gruppe der 296 Quadrate vor. Im Geburtsland-Ausschnitt wurden 14.943 ursprünglich unterdrückte Kategoriefelder mit positivem Wert belegt. Staatsangehörigkeitsgruppen sind separat getestet und im Profil inaktiv.
3. **Haushalte.** Vorher stimmen Einpersonenhaushalte in mindestens einer der drei Tabellen in 4.716 Stadtzellen nicht überein. Nach der gemeinsamen Lösung gibt es keine dieser Abweichungen. Die absolute Änderung der 1-km-Kategorievorgaben über alle 296 Quadrate sinkt im Vergleich zum reinen Singles-Abgleich von 2.418,15 auf 1.453,12. Die vier Haushaltstabellen teilen dieselbe feste Haushaltszahl. Die 1-km-Ziele werden nur so weit angepasst, wie die gemeinsamen Regeln erfordern.
4. **Größe und Alter.** Die Tabelle unten zeigt rechnerisch mindestens fehlende Personen bei den jeweiligen Haushaltstypen, einschließlich der Mindestbelegung von gemischten Haushalten mit Personen unter und ab 65. In 98 Stadtzellen bleiben schon durch die festen Haushalts- und Einwohnerzahlen mindestens 216,81 Personen Fehlbedarf. Über alle 296 Gruppen sinkt der Bedarf von 16.584,21 auf 3.272,15. Die offene Größe 6+ hat keine künstliche Höchstbelegung.
5. **Gebäude und Wohnungen.** In der Stadt sinken zusammengezählte Unterschreitungen und Überschreitungen der Kapazitätsgrenzen von 32.582,82 auf 9.961,71 Wohnungsanteile. Gleichzeitig steigen Wohnungen ohne ausgewiesenes Gebäude desselben Typs von 5.423,14 auf 6.732,58 und der Fehlbetrag nach Größenklassen von 2.356,70 auf 2.653,82. Bestände, Eigentums- und Leerstandswerte bleiben getrennt. Diesen Schritt vorerst nur diagnostisch nutzen.

| Haushaltstabellen, Stadt | Mindestfehlbedarf | Davon über festem Sockel | Zellen mit Fehlbedarf | Absolute Änderung der Größenklassen¹ | P95 / Maximum je Zelle | Neu positive Größenfelder |
|---|---:|---:|---:|---:|---:|---:|
| Gemeinsam | 12.168,48 | 11.951,67 | 2.948 | 5.299,51 | 4,76 / 18,13 | 48 |
| Halbe Alterskorrektur | 7.097,22 | 6.880,41 | 2.282 | 7.676,22 | 5,47 / 16,03 | 7 |
| Volle Alterskorrektur | 2.034,84 | 1.818,02 | 856 | 15.061,88 | 8,42 / 43,42 | 1 |

¹ Summe der absoluten Veränderungen gegenüber IPF in Haushaltsanteilen. Ein Wechsel zwischen zwei Klassen wird auf beiden Seiten gezählt. In den 574 kleinen Zellen betragen P95 und Maximum bei voller Altersanpassung 4,51 und 9,19. Die Optimierung bestimmt das Minimum für jedes vollständige Kilometerquadrat. Für die Stadtanteile an der Grenze ist die Tabelle eine Auswertung dieser Lösung.

## 4 · Getrennter PopulationSim-Test

Nur 193 der 2.210 Zellen liegen in Braunschweig. Die drei archivierten Batches umfassen acht Kreise und 26.203 Haushalte. In der neuen Rechnung wurden gegenüber der ungerundeten Variante nur die sechs Größenklassen auf 100 m und ihre 1-km-Summen ersetzt. Sie stammen aus der gemeinsamen Haushaltslösung ohne Alterskorrektur. Dieselben Spender, Haushaltsquoten, Konfigurationen und 1.000 Iterationen. Alle drei Ausgaben wurden mit unveränderten Vor-Rundungs-Zielen neu bewertet.

| Stichprobe | Einwohner bisher | Ungerundet | Gemeinsam | 38 Merkmale bisher | Ungerundet | Gemeinsam |
|---|---:|---:|---:|---:|---:|---:|
| 001 · 733 Zellen | 24,70 % | 22,98 % | 21,99 % | 42,41 % | 39,79 % | 40,33 % |
| 021 · 742 Zellen | 20,82 % | 19,83 % | 19,92 % | 35,76 % | 33,74 % | 34,20 % |
| 043 · 735 Zellen | 12,87 % | 12,33 % | 11,96 % | 25,01 % | 23,61 % | 24,14 % |
| Gesamt 100 m | 18,07 % | 17,13 % | 16,79 % | 32,47 % | 30,60 % | 31,10 % |
| Gesamt 1 km | 4,20 % | 4,16 % | 4,08 % | 5,51 % | 5,48 % | 5,53 % |

Gegenüber der ungerundeten Referenz verbessern sich Alter und Geschlecht auf 100 m von 38,71 auf 38,46 %. Größen verschlechtern sich von 17,08 auf 19,49 %, Erwerbstätigkeit von 26,71 auf 26,94 %. Der gemeinsame Fehler steigt in jedem der drei Batches. Das spricht gegen eine automatische Übernahme.

## 5 · Herkunft und Reproduktion

Für die Serverbefehle steht `project-server` als Platzhalter für den eigenen konfigurierten SSH-Alias. Die [aggregierten Ergebnisse](results/braunschweig/replay_metrics.csv) lassen sich ohne Serverzugang prüfen.

- Vorbereitete Daten auf dem Projektserver unter `~/eqasim-bs/eqasim-data/data/braunschweig/popsim/cells/`. Maßgeblich sind `zensus2022_grid_100m_de_prepared.parquet` mit 3.148.482 Zeilen und `zensus2022_grid_1km_de_binned.parquet` mit 212.758 Zeilen. Der im Extraktor genutzte Archivpfad unter `~/prod100_sumo_20261219/prod-sumo/` zeigte auf dieselben Dateien.
- Die archivierte Zuordnung nach Kreis umfasst 5.139 Stadtzellen. Davon sind 5.127 auch über den regionalen Schlüssel enthalten. Fünf kommen über den Schlüssel hinzu, zwölf entfallen. Der gewählte Schlüssel bleibt für alle Stadtvarianten gleich.
- Die 22 Destatis-Archive liegen im Projektordner unter `data/raw/destatis`. Alle lokalen Versuchsdateien liegen unter `data/outputs/joint-pilot/` und sind von Git ausgenommen. Der Versuchsordner auf dem Server heißt `~/prod100_sumo_20261219/diagnostics-mid-lod2/cleancensus-pilot-pc0kg7bo`.
- Getestet mit Python 3.13.5, Projektumgebung aus dem Lockfile und einem BLAS-Thread. Für einen neuen Ausschnitt zunächst `bs_extract` und dann die Rohdatenaufbereitung ausführen. Beim ersten vollständigen Lauf `--summarize` weglassen. Mit `--summarize` werden die vorhandenen Einzelergebnisse erneut geprüft und zusammengeführt. Die folgenden Befehle schreiben ausschließlich Versuchsergebnisse. Der letzte Befehl bewertet die bestehenden PopulationSim-Läufe. Nur ein expliziter Aufruf ohne `--score` startet drei neue Teilrechnungen.

```powershell
$env:OPENBLAS_NUM_THREADS = "1"
$env:OMP_NUM_THREADS = "1"
$py = ".venv/Scripts/python.exe"
& $py -m tools.bs_extract --host project-server
& $py -m tools.joint_pilot --raw-dir "data/raw/destatis" --first-group
& $py -m tools.joint_pilot --config config_tier1_2.toml --ars 03101 --summarize
& $py -m tools.synpop_pilot --seed 1234
& $py -m tools.mid_exchange --host project-server --seed 1234
& $py -m tools.synpop_pilot --seed 1234 --sensitivity
& $py -m tools.bs_replay --host project-server --score cleancensus-pilot-pc0kg7bo
```

| Lokales Ergebnis unter `data/outputs/joint-pilot/` | Inhalt |
|---|---|
| `input/` | Regionaler Bestand, MiD-Aggregate, Rohwerte, Quellstatus und geprüfte SynPop-Datei |
| `combined/cells.parquet`, `combined/parents.parquet` | Gemeinsame Pilotfassung mit voller Altersanpassung sowie Geburtsland- und Gebäudekorrektur |
| `audit.csv`, `conflicts.parquet` | 6.258 Regelzeilen samt Abdeckung, betroffenen IDs und Differenzen |
| `changes.csv`, `signals.csv`, `margins.parquet`, `shortages.parquet` | Eingriff je Thema, Rohstatus, Elternabweichungen und Fehlbedarf je Zelle |
| `synpop-1234/metrics.csv`, `synpop-1234/sensitivity.csv` | Stadtvergleich auf drei Ebenen und weitere Zufallsstarts |
| `replay_metrics.csv` | 90 Auswertungen für die drei historischen Batches |

**Messumfang.** Der erste vollständige Beispielablauf mit 76 Zellen benötigte 7,78 s und maximal 227 MiB Prozessspeicher. Die Rechnungen auf 296 Quadraten benötigten einzeln rund 12 s für gemeinsame Haushalte, 40 s für die halbe und 66 s für die volle Alterskorrektur sowie 46 s für Gebäude. Die abschließende Prüfung mit Zusammenführung dauerte 29,15 s bei maximal 708 MiB. Der erste Stadtvergleich mit drei SynPop-Ausprägungen benötigte 33,16 s einschließlich Einlesen und Bericht ab lokalem Ausschnitt, davon 9,87 s für C. Die zusätzlichen Stabilitätsprüfungen liefen 104,72 s bei 443 MiB. Die drei PopulationSim-Läufe dauerten parallel 254,1 / 267,1 / 281,7 s. Für die ursprünglichen MiD-Läufe und mehrere frühe Teilschritte fehlen vergleichbare Zeit- oder Speichermessungen. Ein Geschwindigkeitsvorteil wurde nicht nachgewiesen.

**Prüfstand.** Die 76 Pilottests bestehen. Der Windows-Gesamtlauf hatte 929 bestandene, neun fehlgeschlagene und 14 übersprungene Tests. Nach gezielter Prüfung bestanden alle zwölf betroffenen Shell-Tests mit Git Bash einschließlich der sieben zunächst übersprungenen Download-Tests. Der Windows-Benutzer hat keine Rechte für symbolische Links. Alle 15 Tests des betroffenen Moduls bestanden in einem temporären Linux-Verzeichnis auf dem Projektserver mit Python 3.10 und dem TOML-Backport, darunter die sechs Windows-Fehler. Sieben Prüfungen benötigen separate nationale Referenzdaten oder Vorstufen, die im lokalen Checkout fehlen. Es gab keinen deutschlandweiten Produktionslauf.
