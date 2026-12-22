# Variante F in Braunschweig auf 100 m

**F mit MiD erzielt im Hauptvergleich den kleinsten gemeinsamen Fehler für Alter, Geschlecht und Haushaltsgrößen.** Er fällt gegenüber E von 18,06 % auf 17,70 %. F mit SynPop folgt mit 17,80 % und liegt bei den Haushaltsgrößen und der Einwohnerzahl leicht vorn. Die Zielwerte stammen aus dem gleichen Stadtgebiet wie die Optimierung. Das Ergebnis misst die Anpassung an die Vorgaben, keine Übereinstimmung mit unabhängig beobachteten Haushalten oder Verkehrswegen.

**Der Schutz der Einwohnerzahl gilt für jede einzelne Zelle.** Gegenüber dem jeweiligen E-Lauf sinkt der absolute Einwohnerfehler in 218 Zellen bei MiD und 149 Zellen bei SynPop. In allen übrigen Zellen bleibt er gleich. Restfehler aus E sind weiterhin möglich. Die Produktionskonfiguration bleibt unverändert.

## Hauptvergleich

Startwert 1234, alle 5.132 Zellen, gemeinsame Ergänzung von 3.126 Personen. Angegeben ist die Summe der absoluten Abweichungen geteilt durch die jeweilige Zielsumme (WAPE) in Prozent. Kleine Werte sind besser. Die gemeinsame Kennzahl addiert die Fehler aller 20 Alters- und Geschlechtsklassen und der sechs Haushaltsgrößen und teilt durch die Summe der Personen- und Haushaltsziele. Sie enthält keinen zusätzlichen Term für die Einwohnerzahl. Der Gebäudeindikator vergleicht grobe Klassen mit Anteilen am Wohnungsbestand.

| Verfahren | Einwohner | Alter × Geschlecht | HH-Größen | Gemeinsam | Seniorenstatus | Gebäudeindikator |
|---|---:|---:|---:|---:|---:|---:|
| A · MiD-Bestand | 9,09 | 29,74 | **9,53** | 22,65 | 19,72 | 4,58 |
| B · freier Tausch | 2,98 | 21,57 | 12,16 | 18,27 | 7,77 | 8,57 |
| B mit Schutz der Erwerbstätigkeit | 3,39 | 21,30 | 12,62 | 18,25 | 9,90 | 7,25 |
| C · SynPop | 2,40 | 27,43 | 12,77 | 22,29 | **3,84** | 17,77 |
| C+ · SynPop und harmonisierte Haushalte | **2,12** | 27,56 | 15,26 | 23,25 | 5,16 | 17,66 |
| D · MiD vor Tausch | 5,35 | 28,71 | 14,79 | 23,83 | 19,63 | **4,45** |
| D · freier Tausch | 2,74 | 21,24 | 15,31 | 19,16 | 8,88 | 8,28 |
| D mit Schutz der Erwerbstätigkeit | 3,03 | 20,93 | 15,51 | 19,03 | 10,67 | 6,91 |
| E · MiD | 2,66 | 18,91 | 16,50 | 18,06 | 9,43 | 11,30 |
| E · SynPop | 2,54 | 19,20 | 16,32 | 18,19 | 9,14 | 12,56 |
| **F · MiD** | 2,56 | **18,63** | 15,99 | **17,70** | 9,36 | 10,35 |
| **F · SynPop** | 2,49 | 18,93 | 15,70 | 17,80 | 9,15 | 11,40 |

**Einordnung.** Gegenüber E verbessert F den lokalen Fehler der Haushaltsgrößen um 0,51 Prozentpunkte bei MiD und 0,61 Prozentpunkte bei SynPop, gerechnet mit ungerundeten Werten. Bei der Haushaltsgröße allein bleiben A und B deutlich stärker. Bei der Einwohnerzahl allein liegt C+ vorn. Für ein MiD-basiertes Verkehrsmodell spricht für F die Kombination aus besserer Demografie und unveränderten Erwerbs- und Fahrzeugvorgaben gegenüber E.

## Was sich räumlich verändert

F verteilt die in [E](VARIANT_E_BRAUNSCHWEIG.md) gezogenen 136.610 Haushalte mit 249.694 Personen neu. In allen Varianten wird dieselbe separate Bevölkerung aus [D](VARIANT_D_BRAUNSCHWEIG.md) in den 379 Zellen mit Einwohnerziel und ohne Privathaushalte hinzugerechnet. Sie besitzt keine eigenen Mobilitätsprofile. Die Stadtbilanz von 252.820 Personen gegenüber einem Ziel von 252.820,36 ist durch E vorgegeben. Alle Stadtsummen je Klasse bleiben gleich.

| Verfahren | Einwohner 100 m ohne Ergänzung | Einwohner 100 m mit Ergänzung | 1–5 Haushalte¹ | Einwohner 1 km | Alter × Geschlecht 1 km | HH-Größen 1 km |
|---|---:|---:|---:|---:|---:|---:|
| E · MiD | 3,89 % | 2,66 % | 18,26 % | 0,249 % | 2,01 % | 4,04 % |
| F · MiD | 3,79 % | 2,56 % | 17,98 % | 0,248 % | 1,85 % | 3,92 % |
| E · SynPop | 3,77 % | 2,54 % | 16,21 % | 0,183 % | 2,27 % | 4,00 % |
| F · SynPop | 3,72 % | 2,49 % | 15,96 % | 0,183 % | 2,09 % | 3,98 % |

¹ Einwohnerfehler in den 574 Zellen mit positivem Haushaltsziel bis fünf. Die 1-km-Spalten enthalten die Ergänzung und umfassen 164 Kilometerquadrate.

Für Haushaltsgrößen verbessern sich bei MiD 399 Zellen, 106 verschlechtern sich. Bei SynPop sind es 472 und 107. Die größten absoluten Verbesserungen liegen bei den Zwei- und Dreipersonenhaushalten. Die gemeinsame Alters- und Geschlechtsverteilung verbessert sich in 1.610 bzw. 1.646 Zellen, während sie in 1.029 bzw. 1.038 Zellen schlechter passt. Die Garantie je Zelle betrifft die Einwohnerzahl. Bei den übrigen Zielgrößen schützen wir die summierten Fehler der jeweiligen Ebene.

In 95 % der Zellen weicht die Einwohnerzahl bei F mit MiD um höchstens 4,03 Personen und bei F mit SynPop um höchstens 4,00 Personen ab. Die größte Abweichung bleibt in der Zelle `CRS3035RES100mN3244300E4358300` mit einem Ziel von 545,45 Einwohnern und acht Haushaltsplätzen. Dort erreichen die beiden Rechnungen 43 bzw. 49 Einwohner. Selbst mit acht der größten Vorlagen wären nur 48 bzw. 64 möglich. Ein reiner Tausch kann diesen Konflikt nicht auflösen.

## Methode und Mobilität

- Die Spender beider Quellen bleiben getrennt. Jede Instanz aus E kommt genau einmal vor. Mitglieder, Merkmale und die Zahl der Haushaltsplätze pro Zelle bleiben erhalten.
- F tauscht innerhalb eines Kilometerquadrats einzelne Haushalte oder je zwei Haushalte gleicher Gesamtbelegung. So können ein Ein- und ein Dreipersonenhaushalt mit zwei Zweipersonenhaushalten tauschen. Die Suche kombiniert Zufallspaare und gezielte Gegenstücke nach Größe, Personensumme und Erwerbsprofilen.
- Über Kilometergrenzen tauscht F einzelne Haushalte bei gleichem Erwerbsprofil und bei MiD zusätzlich identischen Pkw- und Fahrradklassen. Die Bewertung berücksichtigt dann beide Ebenen. Gewichtet werden absolute Fehler der Einwohnerzahl mit 3, jeder Größenklasse mit 4, jeder Alters- und Geschlechtsklasse mit 1,5 und der Senioren- sowie Gebäudeklassen mit 1. Pro Runde darf jede beteiligte Zelle und bei gebietsübergreifenden Tauschen auch jedes Kilometerquadrat nur einmal vorkommen.
- Für Einwohner, Größenklassen sowie Alter × Geschlecht darf der jeweilige Gesamtfehler weder auf 100 m noch auf 1 km über den E-Ausgangswert steigen. Die Hauptrechnung schützt zusätzlich jede 100-m-Zelle beim Einwohnerfehler. 32 Zyklen mit je fünf Tauschrunden begrenzen die Rechenzeit. Diese lokale Suche liefert keine Garantie für das globale Optimum.

| Quelle | Einzeltausch im Quadrat | Paartausch im Quadrat | Tausch über Quadratgrenzen | Haushalte mit neuer Zelle | Davon in anderem Quadrat |
|---|---:|---:|---:|---:|---:|
| MiD | 3.587 | 892 | 1.783 | 11.967 | 3.352 |
| SynPop | 3.676 | 1.210 | 1.640 | 12.821 | 3.108 |

Die ersten drei Spalten zählen akzeptierte Vorgänge, die letzten beiden den Endstand gegenüber E. Ein Haushalt kann mehrfach beteiligt sein. Die Zusatzrechnung ab dem vorhandenen E-Bestand einschließlich Einlesen und Rückprüfung dauerte im Hauptlauf 21,6 Sekunden für MiD auf dem Server und 23,3 Sekunden für SynPop lokal. Der jeweilige Tausch beanspruchte davon 13,6 und 17,7 Sekunden. Diese Zeiten schließen die ursprüngliche Erstellung von E und die gemeinsame Auswertung aus.

**MiD.** Alle zehn Erwerbsgruppen pro Zelle stimmen exakt mit E überein. Der Fehler gegenüber den ganzzahligen PopulationSim-Vorgaben bleibt auf 100 m bei 3,76 %. Die Pkw- und Fahrradklassen je Kilometerquadrat bleiben unverändert, mit 0,23 % bzw. 0,27 % Fehler.

**SynPop.** Alle acht gröberen Erwerbsgruppen pro Zelle bleiben wie in E. Gegenüber dem entsprechend zusammengefassten geschützten D beträgt der Fehler 8,09 %. Die Abgrenzung und die Referenz unterscheiden sich vom MiD-Wert. Beide Quellen haben 121.332 Erwerbstätige. SynPop erhält die Erwerbsvorgaben mittelbar über die MiD-Auswahl in D. Datenquelle ist [SynPop-DE von Napiontek und Pichler (2026)](https://doi.org/10.31235/osf.io/zha8v_v1), [Daten und Lizenz CC BY 4.0](https://synpop.de/data/). Die räumliche Verteilung ist eine eigene Bearbeitung.

## Vergleich mit einer gelockerten Regel

Als Sensitivitätslauf gilt derselbe Algorithmus mit Startwert 1234 und Schutz der Fehlersummen auf 100 m und 1 km. Nur die Einschränkung je Einzelzelle entfällt.

| Verfahren | Einwohner | Alter × Geschlecht | HH-Größen | Gemeinsam | Zellen mit höherem Einwohnerfehler als E |
|---|---:|---:|---:|---:|---:|
| F · MiD, Zellschutz | 2,56 % | 18,63 % | 15,99 % | 17,70 % | **0** |
| F · MiD, gelockert | 2,65 % | 18,71 % | 14,88 % | 17,37 % | 614 |
| F · SynPop, Zellschutz | 2,49 % | 18,93 % | 15,70 % | 17,80 % | **0** |
| F · SynPop, gelockert | 2,54 % | 18,99 % | 14,99 % | 17,59 % | 501 |

Die gelockerte Regel trifft mehr Größenklassen. Sie lässt zu, dass geringere Einwohnerfehler in manchen Zellen höhere Fehler in anderen ausgleichen. Wegen der Vorgabe zum lokalen Einwohnerschutz ist die strengere Regel die Hauptvariante.

Die Voruntersuchung mit ausschließlich zufällig gebildeten Paaren ergab bei gleichem Zellschutz Größenfehler von 16,06 % und 15,88 %. Die gezielte Suche bringt hier einen kleinen Zusatzgewinn. Bei Alter × Geschlecht lag der Vorversuch mit 18,58 % und 18,88 % geringfügig besser. Alle endgültigen Vergleiche verwenden dieselbe Mischung aus gezielten und zufälligen Paaren.

## Stabilität über drei Startwerte

Jede Rechnung verwendet die E-Haushalte ihres eigenen Startwerts. Gegenüber dem jeweiligen E-Ausgangswert sinken die Fehler der Haushaltsgrößen, von Alter × Geschlecht und der Einwohnerzahl in allen sechs Hauptläufen. Der absolute Einwohnerfehler steigt in keiner einzigen Zelle. Die drei Startwerte prüfen die Stabilität innerhalb Braunschweigs. Die Übertragbarkeit auf andere Regionen bleibt offen.

| Quelle und Startwert | Einwohner | Alter × Geschlecht | HH-Größen | Gemeinsam |
|---|---:|---:|---:|---:|
| MiD 1234 | 2,564 % | 18,625 % | 15,988 % | 17,700 % |
| MiD 1235 | 2,532 % | 18,678 % | 15,884 % | 17,698 % |
| MiD 1236 | 2,561 % | 18,617 % | 15,998 % | 17,699 % |
| SynPop 1234 | 2,488 % | 18,929 % | 15,701 % | 17,796 % |
| SynPop 1235 | 2,476 % | 18,959 % | 15,703 % | 17,817 % |
| SynPop 1236 | 2,486 % | 18,981 % | 15,698 % | 17,830 % |

## Prüfung und Reproduktion

Die Eingaben kommen aus den vorhandenen [E-Läufen](VARIANT_E_BRAUNSCHWEIG.md) einschließlich der dort beschriebenen MiD- und SynPop-DE-Dateien. Die erste Prüfung verwendete das Kilometerquadrat mit 93 Zellen und 5.138 Haushalten, darunter 92 Zellen mit Haushaltsplätzen. E wurde dabei auf dieses Quadrat zugeschnitten. Die Platzierung der ganzen Stadt verwendet den vollständigen Bestand.

Für den Hauptlauf wurden alle 696 demografischen Kennzahlen von A bis E sowie die Mobilitäts- und Vergleichstabellen aus den gespeicherten Zellergebnissen rekonstruiert. Jede neue Rechnung prüft den E-Ausgangszustand direkt gegen die über die Haushalts-IDs neu gebildeten Zellwerte. Die Zuordnungen werden nach dem Speichern erneut eingelesen und aggregiert. Auch die erzeugten CSV-Tabellen wurden für alle Startwerte aus dem Zwischenspeicher erneut erzeugt und auf identische Werte geprüft. 119 gezielte Tests bestanden, davon 13 für F. Der unabhängige Review führte zu zusätzlichen Prüfungen der SynPop-Zuordnung, der Vergleichswerte von A bis D und der Auswahl des Testgebiets.

```powershell
$py = ".venv/Scripts/python.exe"
& $py -m pytest -q tests/test_variant_f.py
& $py -m tools.variant_f_pilot --source cached
& $py -m tools.variant_f_pilot --source cached --aggregate-only
```

Für neue Läufe ab den vorhandenen E-Zuordnungen dienen die folgenden Befehle. MiD benötigt den Projektserver. Das erneute Auswerten der gespeicherten Zellwerte erfolgt lokal.

```powershell
& $py -m tools.variant_f_pilot --host project-server --source both --first-group
foreach ($seed in 1234,1235,1236) {
    & $py -m tools.variant_f_pilot --host project-server --source both --seed $seed
}
& $py -m tools.variant_f_pilot --host project-server --source both --aggregate-only
```

Unter `data/outputs/joint-pilot/variant-f/` stehen die Ergebnisse des Hauptlaufs. Die Unterordner `seed-1235/`, `seed-1236/` und `aggregate-only/` enthalten die jeweiligen Zusatzläufe, `random-pairs/` den Entwicklungsstand vor Einführung der gezielten Paarsuche.

| Datei | Inhalt |
|---|---|
| `metrics.csv` | 812 Zeilen für A bis F mit und ohne die separate Bevölkerung, einschließlich der Zwischenstände von D und E |
| `mobility.csv`, `proxy.csv` | 81 MiD-Kennzahlen und neun gesonderte Kennzahlen der gröberen SynPop-Erwerbsgruppen |
| `city.csv` | Stadtwerte je Merkmal und Verfahren |
| `F_MiD_including_residual.parquet`, `F_SynPop_including_residual.parquet` | Vollständige 100-m-Zellwerte mit Ergänzung |
| `mid/after.parquet`, `synpop/after.parquet` | Private Haushalte mit Mobilitäts- bzw. Erwerbsmerkmalen als Zellwerte |
| `mid/run.json`, `synpop/run.json` | Laufzeiten, Prüfsummen, Zählungen der Tauschvorgänge und Speicherorte |
| `synpop/assignment.parquet` | SynPop-Haushaltsinstanzen mit ihrer Zelle vor und nach F |

Die MiD-Zuordnung des Hauptlaufs bleibt auf dem Projektserver unter `~/prod100_sumo_20261219/diagnostics-mid-lod2/cleancensus-f-yk1l2h8c/assignment.parquet`. Die lokale Neuauswertung arbeitet mit den geprüften Aggregaten und liest die MiD-IDs nicht erneut vom Server. Sämtliche Eingaben von E und die Produktionsdaten bleiben unverändert.
