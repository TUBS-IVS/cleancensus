# CleanCensus 2022 (v12): schwächerer Haushaltsabgleich und zweite Altersmessung

Datum: 2026-12-31. Stand des Codes: `main` nach Pull Request 30 (`066a6fe`).

## Anlass

v10 gleicht die Haushalte je Zelle mit den Bewohnern ab. Im Kontrolllauf mit PopulationSim (30.12.2026) lagen die Einwohner je
Zelle danach um 20,3 % näher am Zensus, die Haushaltsgrößen aber um 5,1 % und das Durchschnittsalter um 3,2 % weiter weg. Erlaubt
waren je 3 %. Das Modell blieb deshalb bei v8. Diese Fassung soll den Nutzen ohne den Preis bringen. Sie ist die letzte für den
Stichtag 2022.

## Entscheidungen des Eigentümers (31.12.2026)

1. Die letzte Fassung wird gebaut: abgeschwächter Haushaltsabgleich, feine Altersgruppen auf 100 m.
2. Die Abnahme zählt nur fehlende Personen, die über das Rauschen einer Zelle hinausgehen.
3. Besteht sie den Kontrolllauf, wird sie die Produktionsfassung mit einem endgültigen Namen. Sonst bleibt v8.

## Der Haushaltsabgleich war zu stark

Maß: Anteil der Unterschiede im veröffentlichten Durchschnittsalter zwischen den Zellen eines Kilometerquadrats, den die
Haushaltsgrößen der Datei erklären (Regression auf die Anteile der Größen 2 bis 6, fünffach über Quadrate geprüft). Das
Durchschnittsalter ist in keinem Schritt eine Eingabe.

Deutschland ohne die Region Braunschweig, 2.444.349 Zellen, Mischung aus v8 und v10:

| Stärke des Abgleichs | Zellen, deren Haushalte über 4 Personen mehr brauchen, als dort wohnen | Abstand zu den veröffentlichten Größen | Erklärter Anteil |
|---|---:|---:|---:|
| 0 % (v8) | 257.778 | 10.353.680 | 31,4 % |
| 20 % | 193.751 | 10.409.201 | 33,1 % |
| 40 % | 135.362 | 10.522.832 | 33,6 % |
| 60 % | 92.996 | 10.680.477 | 32,7 % |
| 80 % | 70.674 | 10.871.079 | 31,0 % |
| 100 % (v10) | 58.868 | 11.087.032 | 28,9 % |

40 % ist in allen 16 Ländern besser als v8, v10 in keinem. Die Richtung stimmt also, die Stärke nicht.

Diese Tabelle und die der Region weiter unten entstanden vor dem Bau der Fassung mit Einzelskripten. Von ihnen hält
[evidence.txt](../../results/cleancensus_2022/evidence.txt) die erklärten Anteile von v8 und v10 fest und dieselbe Kurve für das
endgültige Verfahren (Abschnitte 3, 5 und 6).

Der Vorabtest vom 31.12.2026 hatte zwei Änderungen am Verfahren gebracht, die hier übernommen sind:

- **Jede veröffentlichte Größenzahl ist ein Anker**, nicht nur die 7 % in stimmigen Zellen. Ein Wert endet höchstens 4 Haushalte
  von seiner Zahl entfernt, außer er lag schon in v8 weiter weg. Der Teil eines Abstands über 2 zählt vierfach. Eine leere Klasse einer
  veröffentlichten Zeile zählt als 0, aber ohne feste Grenze.
- **Toleranz:** Fehlen einer Zelle bis zu 1,41 Personen, greift der Schritt nicht ein. Das ist die Standardabweichung des Rauschens
  einer veröffentlichten Zahl.

Region Braunschweig (43.660 Zellen) mit beiden Änderungen:

| Stärke | Widersprüchliche Zellen | Abstand zu den Größen | Erklärter Anteil | Unterschied zu v8, 95 % | Fehlende Personen über dem Rauschen |
|---|---:|---:|---:|---|---:|
| 0 % (v8) | 4.047 | 161.018 | 35,3 % | | 100 % |
| 40 % | 2.322 | 159.845 | 36,9 % | +1,4 bis +1,9 | 69 % |
| 60 % | 1.502 | 159.770 | 36,5 % | +0,9 bis +1,7 | 54 % |
| **75 %** | **1.054** | **159.869** | **35,8 %** | **+0,1 bis +1,0** | **43 %** |
| 100 % | 694 | 160.268 | 33,9 % | −1,9 bis −0,7 | 23 % |
| v10 | 1.036 | 172.064 | 30,6 % | −5,3 bis −4,0 | 30 % |

**Gewählt sind drei Viertel.** Das ist die größte geprüfte Stärke, die beim Alter noch über v8 liegt und die alte Grenze von 45 %
fehlender Personen einhält, wenn nur Lücken über dem Rauschen zählen. Die Wahl fiel nach Sicht dieser Zahlen. Den Test an der
fertigen Bevölkerung liefert der Kontrolllauf mit vorher festgelegten Bedingungen.

Umsetzung: Der Löser rechnet die volle Lösung wie bisher und prüft sie. Das Ergebnis ist `v8 + 0,75 · (Lösung − v8)`. Die Summen je
Zelle, Gemeinde und Quadrat sind in beiden Zuständen gleich, also auch dazwischen. Konflikte können durch Rundungsreste zwischen den
Tabellen von v8 um etwa 0,000002 Personen wachsen. Die Prüfung der Mischung erlaubt dafür 0,0001 Personen.

**Ohne Gewinn geprüft:** Einwohner und Größen nach ihrer Genauigkeit gegeneinander gewichten (entropische Lösung, 24 Einstellungen).
Bestes Ergebnis 35,6 % erklärter Anteil bei größerem Abstand zu den Größen.

## Zweite Messung der Altersjahre

Die Tabelle mit elf feinen Altersgruppen zählt dieselben Personen noch einmal, mit eigenem Rauschen. Auf 100 m war sie bisher
ungenutzt. Direkt in die Anpassung gegeben, hatte sie das Alter kleiner Zellen verschlechtert
([Notiz vom 23.12.2026](2026-12-23-fine-age-groups-design.md)). Als Eingabe der Entrauschung taugt sie dort auch nicht: In kleinen Zellen sind eine Gruppe der einen
und eine Gruppe der anderen Tabelle oft dieselben Personen und tragen dieselbe veränderte Zahl.

`fine_ages.refine_ages` verrechnet sie deshalb nach der Anpassung als Messung: Erwartung sind die angepassten Altersjahre, gemessen sind
die veröffentlichten Gruppen, kombiniert wird mit dem besten linearen Schätzer. Entscheidend ist, dass der Fehler der Altersjahre zwei
Teile hat. Die Summen der Zehnjahresgruppen sind gut bekannt, ihre Aufteilung nicht. Behandelt man jede Gruppe für sich, wird das
Alter schlechter (mit den elf Gruppen −2,5 %, mit zusätzlichen Fünfjahresgruppen +25,7 % quadratischer Fehler).

| Größe | Wert | Herkunft |
|---|---:|---|
| Fehlervarianz einer Zehnjahressumme | höchstens 1,4 | Mittel der neun Gruppen im Entrauschungsbericht von v8 (1,22 bis 1,80) |
| dieselbe bei kleinen Summen | 0,3 je Person | ANNAHME |
| Fehlervarianz der Aufteilung | 0,7 je Person | Abweichung der veröffentlichten Gruppen von der Erwartung, abzüglich Rauschen (0,65 bis 0,79 ab 20 Einwohnern) |

27 Kombinationen (0,1 bis 0,3; 0,7 bis 2,1; 0,4 bis 1,0) senken den quadratischen Fehler alle um 8,0 bis 11,5 %. Die Werte sind nicht
nach diesem Maß gewählt.

Fehler gegen das veröffentlichte Durchschnittsalter je Zelle, v8 gegen den neuen Schritt. Gemessen vor dem bundesweiten Lauf. Die
fertige Datei bestätigt den mittleren Fehler ([evidence.txt](../../results/cleancensus_2022/evidence.txt), Abschnitte 3 bis 5), den
quadratischen hält sie nicht fest:

| | Zellen | Mittlerer Fehler in Jahren | Quadratischer Fehler |
|---|---:|---:|---:|
| Deutschland ohne die Region | 2.444.327 | 1,448 → 1,373 | −9,2 % |
| bis 10 Einwohner | 651.686 | 5,440 → 5,201 | −7,4 % |
| 11 bis 30 | 1.000.274 | 2,361 → 2,219 | −11,8 % |
| 31 bis 100 | 679.127 | 0,997 → 0,960 | −7,2 % |
| über 100 | 113.240 | 0,409 → 0,370 | −18,9 % |

Besser in allen 16 Ländern (quadratischer Fehler −8,9 bis −11,5 %). Je Quadrat bleiben die Personen je Altersjahr gleich, je Zelle die Einwohner. Männer
und Frauen folgen dem Altersjahr, weil ihr Anteil zur Gemeinde gehört.

**Altersgrenzen der Haushalte:** Jede Fassung an ihren eigenen Altersjahren gemessen, fehlen den Haushalten mit Senioren in der
Region 12.716 Personen ab 65 (v8: 12.149, +4,7 %), den Haushalten mit Jüngeren 10.161 Personen unter 65 (v8: 12.631, −19,6 %).
Zusammen sind es 7,7 % weniger. Der Anstieg bei den Senioren kommt von den neuen Altersjahren: Gemessen an diesen fehlen den
Haushalten von v8 13.155 Personen ab 65, und der Haushaltsabgleich senkt das um 3,3 %. Keine Bedingung der Abnahme misst das
([Zahlen der Region](../../results/cleancensus_2022/comparison.txt), Abschnitt 3).
Bundesweite Zahlen: [evidence.txt](../../results/cleancensus_2022/evidence.txt), Abschnitt 8.

**Geprüft und nicht übernommen:**

| Quelle | Ergebnis |
|---|---|
| Alter in Fünfjahresgruppen auf 100 m (Destatis 2026, `Alter_5er-Jahresgruppen_100mGitter.zip`) | Über die elf Gruppen hinaus kaum Gewinn (1,483 → 1,473 Jahre). Die Tabelle verliert kleine Zahlen: Ihre Klassen summieren sich bundesweit nur auf 89,8 % der Einwohner |
| Zensus 2011, Einwohner und Gebäude auf 100 m | Erklären 0,7 % der verbliebenen Altersunterschiede |

## Ein Schritt statt zwei

v12 entsteht direkt aus v8: Altersjahre, Haushaltsabgleich mit diesen Altersjahren, Rundungskorrektur der übrigen Tabellen. Geschrieben
wird einmal. Eine Spalte, die aus den Altersjahren folgt und nicht neu berechnet wird, bricht den Lauf ab. Die erste Fassung hatte neun
Zehnjahresgruppen ohne Geschlecht vergessen, gefunden von der Codeprüfung. Die Zwischenfassung v8.2 entfällt. Die überholten Fassungen bleiben berechenbar (`config_v81.toml` bis `config_v10.toml`).

## Abnahme

**Datei** (`tools/household_release.py`), v12 gegen v8, bundesweit. Festgelegt vor dem bundesweiten Lauf:

1. bis 5. wie bisher: geleerte Größenklassen, geleerte Werte der drei anderen Tabellen, Haushalte ab sechs Personen in Zellen mit
   Heimen, Fehler der mittleren Haushaltsgröße in Zellen mit und ohne Heim höchstens wie in v8
6. Fehlende Personen über 1,41 je Zelle höchstens 45 % von v8
7. Abstand zu den veröffentlichten Größenzeilen höchstens 3,5 % über v8, die Hälfte des Zuwachses von v10
8. Fehler gegen das veröffentlichte Durchschnittsalter höchstens wie in v8

Dazu: erklärter Anteil bundesweit ohne die Region nicht unter v8, und die Zellen der Region gleich der Datei des Kontrolllaufs.

**Modell:** Kontrolllauf mit PopulationSim für die Region, zehn Bedingungen wie am 30.12.2026, vor dem Start festgeschrieben.

## Ergebnis (31.12.2026)

- **Datei:** Alle acht Bedingungen erfüllt, bundesweit ([Zahlen](../../results/cleancensus_2022/summary.json)). Der erklärte Anteil steigt außerhalb der Region
  von 31,4 auf 32,9 %, in 15 von 16 Ländern. Hamburg fällt von 28,7 auf 28,2 % ([nach Ländern](../../results/cleancensus_2022/evidence.txt)).
- **Alte Regel zu Bedingung 6:** Bis v10 zählte jede fehlende Person. So gerechnet bleiben 68,2 % statt höchstens 45 %, v12 hätte die
  Grenze also verfehlt. Mit der Toleranz von 1,41 je Zelle (Entscheidung 2) sind es 43,0 %.
- **Haushaltsgrößen:** Ob v12 näher an der veröffentlichten Tabelle liegt, hängt von der Lesart der Striche ab. Nur an den Zahlen
  gemessen ist der Abstand 1,5 % größer als in v8, mit 0 für jeden Strich 0,7 % kleiner. Bedingung 7 (höchstens 3,5 % darüber) hält
  in beiden Lesarten. Der Gewinn liegt in der Stimmigkeit mit Einwohnern und Durchschnittsalter, nicht in den Größen selbst.
- **Modell:** Alle zehn Bedingungen des Kontrolllaufs erfüllt ([Laufbericht](https://github.com/TUBS-IVS/eqasim-bs/blob/4029b42e6ae3f01821cdb2f51b080f7af2f3716f/docs/runs/popsim-cell-file-2022-100pct-2026-12-31.yml)).
  Damit gilt Entscheidung 3: CleanCensus 2022 ist die Produktionsfassung.
- **Datei des Kontrolllaufs:** Sie hatte noch neun Alterssummen von v8, die PopulationSim nicht liest. Die Ziele aus der bundesweiten Datei
  weichen um höchstens 0,001 ab, außer in 12 von 43.598 Zellen mit einer anderen, gleich guten Lösung der Haushaltsgrößen. Die
  Zusatzbedingung, dass die Zellen der Region der Datei des Kontrolllaufs gleichen, ist dem Wortlaut nach also nicht ganz erfüllt.
  Für die Ziele des Modells macht das zusammen 2,2 Haushalte aus. Mit der Region, die der endgültige Code rechnet, stimmt die
  bundesweite Datei überein.

**Grenzen:** Eine Ziehung je Fassung, nur eine Region, keine Wege und kein MATSim. Die Stärke von drei Vierteln wurde nach Sicht der
regionalen Zahlen gewählt. Der wahre Fehler einer Zelle bleibt unbekannt, weil auch die Vergleichswerte verändert veröffentlicht sind.

**Offen:** Der Jahresbefehl (`cleancensus.estimation`) nimmt die Fassung noch nicht an.
