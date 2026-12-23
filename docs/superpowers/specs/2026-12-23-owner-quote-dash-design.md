# Eigentümerquote: Ein Strich heißt „kein Eigentümer"

Datum: 2026-12-23. Freigabe: Der Nutzer hat am 23.12. entschieden, dass gefundene Fehler gleich behoben werden.

## Anlass

`docs/METHOD.md`, Abschnitt 5, geht davon aus, dass die Eigentümerquote nie als 0 veröffentlicht wird und eine 0 deshalb
„Wert fehlt" bedeutet. Die amtliche Beschreibung der Tabelle sagt etwas anderes: „– = Genau Null oder auf Null geändert".
Die Rohtabelle kennt drei Fälle:

| 100-m-Zellen mit Haushalten, Deutschland | Haushalte |
|---|---:|
| mit Zahl | 32,1 Mio. |
| gelistet, aber mit Strich (392.754 Zellen) | 7,2 Mio. |
| nicht gelistet (49.233 Zellen) | 0,3 Mio. |

Nach dem Zusammenführen sind Strich und „nicht gelistet" beide leer, später beide 0. CleanCensus gibt solchen Zellen die
Quote ihres Kilometerquadrats. Belege, dass der Strich wirklich „kein Eigentümer" heißt:

- Striche häufen sich in großen Blöcken: 36 % der Haushalte in Zellen ab 100 Haushalten, 6 % bei 10 bis 19.
- Gegen die veröffentlichte Quote der Quadrate (Haushalte als Gewicht 42,5 %): Strich als 0 ergibt 42,1 % (mittlerer
  Fehler 1,3 Punkte), Strich als fehlend 49,0 % (6,7 Punkte).

Die Summe je Quadrat stimmt heute, denn sie kommt aus der eigenen Quote des Quadrats. Falsch ist die Verteilung darin:
Mietblöcke bekommen Eigentümer, die den Nachbarzellen fehlen.

## Regel

- Gelistet mit Strich: kein Eigentümer oder so wenige, dass das Zensusrauschen sie auf 0 gesetzt hat.
- Nicht gelistet: keine Angabe, weiter die Quote des Quadrats (die Quote gilt nur für bewohnte Wohnungen in Wohngebäuden).
- Gilt für 100-m-Zellen und für 1-km-Quadrate.
- Ein Quadrat ohne Zahl hat mindestens die Eigentümer, die seine Zellen veröffentlichen. Nachgetragen nach der Prüfung: In 429
  Quadraten veröffentlichen die Zellen zusammen 1.616 Eigentümer, die so erhalten bleiben.
- Strich und „nicht gelistet" unterscheidet nur die Rohtabelle. Die Stufe `tenure` liest sie deshalb selbst.
- Schalter `[harmonize] owner_quote_dash_as_zero`, voreingestellt `true`. `false` stellt die bisherige Ausgabe her.

Offen ist, wie viele Eigentümer hinter einem Strich stecken und wie stark die Zelle zum Quadrat gezogen wird.

## Kandidaten und Grenzen, festgelegt vor der Messung

| | Wert hinter dem Strich | Gewicht der eigenen Werte |
|---|---|---|
| A | 0 | wie heute, `0,40 + 0,60 · min(1, Haushalte / 10)`, höchstens 0,999 |
| B | 0 | 0,999 in jeder Zelle |
| C | geschätzte verdeckte Eigentümer: `a · Quote des Quadrats · min(b, Haushalte)` | 0,999 in jeder Zelle |

`a` und `b` für C kommen aus der Hälfte der Quadrate Deutschlands: Eigentümer des Quadrats minus Eigentümer in Zellen mit
Zahl, erklärt durch die Strichzellen. Geprüft wird an der anderen Hälfte.

Test mit bekannter Wahrheit in der Region: Zellen mit Zahl behalten ihre veröffentlichten Eigentümer als Wahrheit, Strichzellen
bekommen verdeckte Eigentümer, einmal nur nach Zellgröße (W1), einmal nach Zellgröße und Quote des Quadrats (W2). Darauf kommt das
Zensusrauschen, dann läuft der Rechenkern.

1. Der Anteil der Haushalte mit falschem Wohnstatus ist in W1 und W2 kleiner als heute, in Strichzellen und in Zellen mit Zahl.
2. Die Summe der Zellen trifft das Quadrat überall auf 0,01 Haushalte.
3. An den echten Quadraten der anderen Hälfte ist der mittlere Fehler der Eigentümer in Strichzellen kleiner als heute.

Es gewinnt der kleinste Anteil falscher Haushalte, Mittel aus W1 und W2. C ist aufwendiger und gewinnt nur, wenn es den besseren
von A und B in W1 und in W2 um mindestens 3 % schlägt und bei Punkt 3 vorn liegt. Liegen A und B unter 3 % auseinander, gewinnt A.

Bekannt war beim Festlegen: erster Lauf mit W1 und einem gröberen Rauschen der Strichzellen (heute 9,2 %, A ohne Obergrenze 6,8 %,
B 6,8 %) und die Schätzung der verdeckten Eigentümer über alle Quadrate (rund 2,4 bis 3,8 mal Quote je Strichzelle).

## Ergebnis: A

| | heute | A | B | C |
|---|---:|---:|---:|---:|
| falscher Wohnstatus, % der Haushalte, W1 / W2 | 9,36 / 8,63 | 6,75 / 6,89 | 6,73 / 6,87 | 6,59 / 6,55 |
| … in Strichzellen | 16,0 / 16,0 | 4,2 / 5,8 | 5,8 / 7,8 | 5,0 / 5,4 |
| … in Zellen mit Zahl | 8,0 / 7,4 | 7,1 / 6,9 | 6,8 / 6,6 | 6,7 / 6,6 |
| größte Abweichung einer Quadratsumme, Haushalte | 0,003 | 0,000 | 0,000 | 0,000 |
| echte Quadrate der anderen Hälfte, mittlerer Fehler in Eigentümern | 13,6 | 4,2 | 4,9 | 4,2 |

Mittel aus je drei Ziehungen. Geschätzt sind `a = 0,7` und `b = 5`. Alle drei halten die Grenzen. C schlägt B in W2 um 4,6 %, in
W1 aber nur um 2,0 %, verlangt waren 3 % in beiden. A und B liegen 0,3 % auseinander, also gewinnt A.

**Was A nicht kann.** Hinter den Strichen stecken in Deutschland nach der Schätzung rund 511.000 Eigentümerhaushalte. Mit A sind es
291.000, bisher waren es 1.326.000. Die fehlenden sind nicht verloren, sondern stehen in anderen Zellen desselben Quadrats. Gut die
Hälfte davon gehört in Zellen unter 10 Haushalten.

## Abnahme mit der fertigen Stufe

Ganz Deutschland, 23.12.2026, Stufe `tenure` auf der bisherigen Zelldatei. Schalter aus: jede Spalte gleich dem Stand davor. Schalter
an: Nur die vier Spalten zu Eigentümern und Mietern ändern sich.

| | bisher | neu |
|---|---:|---:|
| Eigentümer in Zellen mit Strich (7,3 Mio. Haushalte) | 1.326.000 | 291.000 |
| Eigentümeranteil in Zellen mit Zahl, veröffentlicht 52,93 % | 49,69 % | 52,72 % |
| Eigentümeranteil Deutschland | 43,90 % | 43,80 % |
| größte Abweichung einer Quadratsumme, Haushalte | 0,11 | 0,00 |

2,05 Mio. Haushalte bekommen den anderen Wohnstatus. Der Anteil für Deutschland sinkt, weil Quadrate mit Strich nicht mehr die Quote
ihrer 10-km-Gruppe bekommen.

## Nicht Teil dieser Änderung

Die Leerstandsquote (`vacancy`) hatte denselben Fehler. Sie hat eine [eigene Regel](2026-12-23-vacancy-gaps-design.md), weil leere
Wohnungen viel seltener sind als Eigentümer und deshalb mehr davon hinter Strichen stecken.
