# Leerstandsquote: Zellen ohne Zahl sind fast leerstandsfrei

Datum: 2026-12-23. Freigabe: Der Nutzer hat am 23.12. entschieden, dass gefundene Fehler gleich behoben werden.

## Anlass

Derselbe Fehler wie bei der [Eigentümerquote](2026-12-23-owner-quote-dash-design.md): Ein Strich heißt „Genau Null oder auf Null
geändert", die Stufe `vacancy` liest ihn als fehlenden Wert und gibt der Zelle die Quote ihres Quadrats. Bei der Eigentümerquote
genügte „Strich = 0". Hier nicht: Leere Wohnungen sind selten, deshalb verschwinden viel mehr davon hinter Strichen.

| Deutschland, 100-m-Zellen in Quadraten mit veröffentlichter Quote | |
|---|---:|
| leere Wohnungen laut Quadraten | 1.760.000 |
| davon in Zellen mit Zahl veröffentlicht | 1.254.000 |
| in keiner Zelle sichtbar | 505.000 |

Die Stufe läuft in allen nationalen Profilen. Die Hausbelegung in eqasim-bs liest daraus die bewohnten Wohnungen je Zelle.

## Woran man die verdeckten leeren Wohnungen erkennt

Der Zensus zählt je bewohnter Wohnung einen Haushalt. Gleiche Einheiten bekommen im Geheimhaltungsverfahren offenbar dieselbe
Überlagerung: In 60 bis 80 % der Strichzellen bis 14 Wohnungen ist die Zahl der Wohnungen genau gleich der Zahl der Haushalte, viel
öfter als bei unabhängigem Rauschen. Dort steht keine Wohnung leer. Leere Wohnungen je Strichzelle, geschätzt aus den Quadraten:

| Wohnungen der Zelle | Wohnungen = Haushalte | Wohnungen ≠ Haushalte |
|---|---:|---:|
| 1 bis 5 | 0,17 | 0,84 |
| 6 bis 9 | −0,01 | 0,70 |
| 10 bis 19 | −0,04 | 0,67 |
| 20 bis 49 | 0,02 | 0,61 |
| ab 50 | 0,06 | 0,60 |

Verglichen wurden Regeln, angepasst an der einen Hälfte der Quadrate, geprüft an der anderen (gewichteter Fehler der leeren
Wohnungen je Quadrat; die Regeln sehen die Quote der 10-km-Gruppe, nicht die des Quadrats):

| Regel für eine Strichzelle | Fehler |
|---|---:|
| nichts | 0,437 |
| bisher: Quote × Wohnungen, Höhe angepasst | 0,305 |
| gleicher Wert für jede Zelle | 0,267 |
| **fester Wert, nur wenn Wohnungen ≠ Haushalte** | **0,246** |
| fünf Klassen nach Wohnungen minus Haushalte | 0,236 |

Auf Quadraten ohne Quote gilt dasselbe, geprüft an den 10-km-Quoten: bisher 0,380, neu 0,131.

## Regel

- Zelle mit Quote: unverändert ihre Quote.
- Zelle ohne Quote: 0 leere Wohnungen, wenn Wohnungen und Haushalte gleich sind, sonst 0,8. Quadrat ohne Quote: 0 oder 0,5.
  Die Werte sind auf der ersten Hälfte geschätzt (0,796 und 0,525) und gerundet.
  Inzwischen gelten zwei Werte, siehe „Nachtrag: zwei Werte" am Ende.
- Ein Quadrat ohne Quote hat mindestens die leeren Wohnungen, die seine Zellen veröffentlichen. Nachgetragen nach der Prüfung: In
  631 Quadraten veröffentlichen die Zellen zusammen 2.040 leere Wohnungen, die so erhalten bleiben.
- Verglichen werden die veröffentlichten Zahlen (`Insgesamt_…` ohne `_adj`), nicht die angepassten.
- Strich und „nicht gelistet" werden nicht unterschieden. In nicht gelisteten Zellen stehen 0,14 % der Wohnungen, deshalb braucht
  die Stufe die Rohtabelle nicht.
- Gewicht der eigenen Werte wie heute, höchstens 0,999, damit jede Quadratsumme erreichbar bleibt. Zweite Fassung zum Vergleich:
  0,999 in jeder Zelle.
- Schalter `[harmonize] vacancy_gaps_from_households`, voreingestellt `true`. `false` stellt die bisherige Ausgabe her.

## Grenzen für die fertige Anpassung, festgelegt vor der Messung

Ganz Deutschland, alle Zellen, nach dem Abgleich auf die Quadrate:

1. Jedes Quadrat wird auf 0,01 Wohnungen getroffen.
2. Zellen mit Quote behalten mindestens 90 % ihrer veröffentlichten leeren Wohnungen, und die mittlere Abweichung je Zelle ist
   kleiner als heute.
3. In Zellen mit Quote liegen die bewohnten Wohnungen näher an den veröffentlichten Haushalten als heute (mittlerer quadratischer
   Fehler, Zellen bis 49 Haushalte; darüber stören Wohnheime).
4. Die Summe für Deutschland liegt näher an den 10-km-Quoten als heute.

Es gewinnt die Fassung mit dem Gewicht wie heute, außer 0,999 ist bei Grenze 3 um mindestens 3 % besser.

Bekannt war beim Festlegen: alle Zahlen oben, der Regelvergleich auf beiden Hälften und erste Anpassungen mit anderen Regeln auf der
ersten Hälfte. Mit der hier festgelegten Regel ist noch keine Anpassung gerechnet.

## Ergebnis: Gewicht wie heute, höchstens 0,999

Ganz Deutschland, 23.12.2026, fertige Stufe `vacancy` auf der bisherigen Zelldatei. Schalter aus: jede Spalte gleich dem Stand
davor. Schalter an: Nur die vier Spalten zu bewohnten und leeren Wohnungen ändern sich.

| | bisher | neu |
|---|---:|---:|
| größte Abweichung eines Quadrats, Wohnungen | 0,64 | 0,00 |
| Zellen mit Quote behalten, % ihrer veröffentlichten leeren Wohnungen | 80,6 | 93,3 |
| mittlere Abweichung je Zelle mit Quote, Wohnungen | 0,93 | 0,47 |
| bewohnte Wohnungen gegen Haushalte, Zellen mit Quote | 11,46 | 10,71 |
| dasselbe in Zellen ohne Quote | 3,53 | 3,55 |
| leere Wohnungen in Deutschland (10-km-Quoten: 1.813.000) | 1.909.000 | 1.814.000 |

Alle vier Grenzen sind gehalten. In Zellen ohne Quote wird der Vergleich mit den Haushalten um 0,5 % schlechter, über alle Zellen um
1 % besser. Die zweite Fassung lag in einer Nachrechnung bei Grenze 3 hinten (10,83 gegen 10,73). 243 leere Wohnungen stehen in
Quadraten, zu denen es keine 100-m-Zelle mit Wohnungen gibt. Sie fehlen dort in der 100-m-Tabelle, wie bisher.

## Nachtrag: zwei Werte

Ein einziger Wert für alle Zellen mit Wohnungen ≠ Haushalte gibt den Zellen zu viel, in denen weniger Wohnungen als Haushalte
stehen. In der fertigen Datei hatten diese 227.102 Zellen 151.700 leere Wohnungen, je Zelle 0,67. Die Quadrate sagen 0,41, wenn 1 oder 2
Wohnungen fehlen, 0,19 bei 3 bis 10 und 0 ab 11.

Deshalb gelten jetzt zwei Werte. Bei gleichen Zahlen bleibt es bei 0:

| Zelle oder Quadrat ohne Quote | 100 m | 1 km |
|---|---:|---:|
| mehr Wohnungen als Haushalte | 0,9 | 0,6 |
| weniger Wohnungen als Haushalte | 0,4 | 0,35 |

Geschätzt an der einen Hälfte der Quadrate, geprüft an der anderen: Der gewichtete Fehler je Quadrat fällt von 2,576 auf 2,546 (100 m)
und von 6,411 auf 6,361 (1 km).

Fertige Stufe `vacancy`, ganz Deutschland:

| | ein Wert | zwei Werte |
|---|---:|---:|
| leere Wohnungen in Deutschland | 1.813.973 | 1.814.310 |
| Zellen mit Quote behalten, % ihrer veröffentlichten leeren Wohnungen | 93,3 | 94,3 |
| bewohnte Wohnungen gegen Haushalte, mittlerer quadratischer Fehler, Zellen bis 49 Haushalte, alle | 4,39 | 4,17 |
| dasselbe in Zellen mit Quote | 10,57 | 10,59 |
| dasselbe in Zellen ohne Quote | 3,83 | 3,58 |

73.974 leere Wohnungen wechseln die Zelle. Jedes Quadrat wird getroffen.
