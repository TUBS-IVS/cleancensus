# Wohnungen nach Gebäudetyp: die eigenen Werte der Zelle zählen voll

Datum: 2026-12-23. Freigabe: Der Nutzer hat am 23.12. entschieden, dass die Korrektur vor dem PopulationSim-Vergleich
hineinkommt. Das genaue Gewicht war dabei offen und wird hier nach festen Grenzen bestimmt.

## Anlass

Der Abgleich zieht Zellen mit wenigen Einheiten zum Durchschnitt ihres Kilometerquadrats
(`docs/METHOD.md`, Abschnitt 3): Eigengewicht `0,40 + 0,60 · min(1, t / (5 · K))`. Bei zehn Gebäudetypen gilt das für
jede Zelle unter 50 Wohnungen, also für die meisten. Gebäudetypen liegen aber geballt, der Durchschnitt des Quadrats
sagt wenig über die einzelne Zelle. In der Region Braunschweig landen so 19.542 von 301.155 Wohnungen in
Mehrfamilienhäusern in Zellen, für die der Zensus dort 0 zeigt. Höchstens rund 1.900 davon können echt sein: Ein
Mehrfamilienhaus hat mindestens drei Wohnungen, und nur eine wahre 3 oder 4 kann als 0 erscheinen.

## Regel

- Für `Whg_Gebaeudetyp` zählen die eigenen Werte der Zelle mehr als bisher, auf beiden Stufen (10 km → 1 km → 100 m).
- Zellen ganz ohne veröffentlichten Typ bekommen, was die anderen Zellen des Quadrats übrig lassen.
- Alle anderen Tabellen bleiben, wie sie sind.
- Schalter `[harmonize] full_weight_dwelling_types`, voreingestellt `true`. `false` stellt die bisherige Ausgabe her.
- Gilt in der Zelldatei mit und ohne Entrauschen gleich.

## Auswahl des Gewichts

Test mit bekannter Wahrheit: echte Gebäude der Region (A) und die veröffentlichte Tabelle, deren Rest mit Einsen und
Zweien aufgefüllt ist (B). Darauf kommt das Zensusrauschen (erwartungstreu, Varianz 2, höchstens 4), dann läuft der
Rechenkern. Kandidaten: volles Gewicht ab 15 Wohnungen, volles Gewicht immer, volles Gewicht mit Verteilung des Rests
auf nicht gezeigte Typen.

Grenzen, festgelegt vor der Messung je Größenklasse (Vorschlag der Planungssitzung, unverändert übernommen):

1. Ab 10 Wohnungen ist der quadratische Fehler bei Mehrfamilienhäusern höchstens halb so groß wie heute.
2. Unter 10 Wohnungen ist er weder bei Mehrfamilienhäusern noch bei Ein- und Zweifamilienhäusern größer als heute.
3. Die Summe der Zellen trifft den 1-km-Wert so genau wie heute.

Von den Kandidaten, die alle Grenzen in beiden Wahrheiten halten, gewinnt der mit dem kleinsten Anteil von Wohnungen
in der falschen Klasse (Ein-/Zweifamilienhaus, Mehrfamilienhaus, Sonstige). Liegen zwei weniger als 10 % auseinander,
gewinnt der einfachere. Bekannt war beim Festlegen schon dieser Anteil für Wahrheit A (heute 10,2 %, voll ab 15
Wohnungen 5,6 %, immer voll 3,2 %, mit Rest 3,3 %), nicht aber die Fehler je Größenklasse und nicht Wahrheit B.

### Nachtrag nach der ersten Messung

Volles Gewicht hielt die Grenzen 1 und 2, verfehlte aber Grenze 3: In einzelnen Quadraten lag die Summe der Zellen um
bis zu 0,9 Wohnungen neben dem 1-km-Wert. Ein Typ, den eine Zelle nicht zeigt, startet dann fast bei null, und der
Abgleich bleibt vor den Summen stehen. Deshalb kam nach dieser Messung, also nicht vorab festgelegt, ein Kandidat dazu:
ein Gewicht knapp unter 1 in jeder Zelle (geprüft 0,99, 0,999 und 0,9999). Die Grenzen blieben gleich.

### Ergebnis: 0,999 in jeder Zelle

100-m-Zellen, Mittel aus zwei Ziehungen des Rauschens; Fehler als mittlerer quadratischer Fehler je Zelle in Wohnungen²:

| | A: heute | voll ab 15 | immer voll | 0,999 | B: heute | voll ab 15 | immer voll | 0,999 |
|---|---|---|---|---|---|---|---|---|
| Wohnungen in der falschen Klasse, % | 10,2 | 5,6 | 3,3 | 3,3 | 8,7 | 5,2 | 4,1 | 4,1 |
| Mehrfamilienhaus, Zellen mit 1–9 Wohnungen | 0,70 | 0,41 | 0,30 | 0,30 | 0,94 | 0,57 | 0,43 | 0,42 |
| … 10–19 | 3,24 | 1,01 | 0,91 | 0,91 | 2,86 | 1,08 | 1,13 | 1,12 |
| … 20–49 | 9,77 | 3,78 | 3,12 | 3,13 | 7,93 | 3,31 | 3,06 | 3,05 |
| … ab 50 | 6,39 | 4,06 | 3,24 | 3,25 | 7,50 | 4,76 | 4,19 | 4,19 |
| Ein-/Zweifamilienhaus, 1–9 | 2,20 | 1,82 | 1,75 | 1,72 | 2,22 | 2,01 | 2,15 | 2,13 |
| größte Abweichung einer Quadratsumme, Wohnungen | 0,07 | 0,60 | 0,86 | 0,005 | 0,53 | 0,73 | 0,91 | 0,003 |

- Grenze 1: über alle Zellen ab 10 Wohnungen das 0,32-fache (A) und 0,41-fache (B) des heutigen Fehlers. In der Klasse
  ab 50 Wohnungen allein sind es 0,51 und 0,56; dort zählte die Zelle schon vorher voll.
- Grenze 2 und 3: gehalten in beiden Wahrheiten.
- 0,99 verschlechtert große Quadrate (ein Prozent sind dort viele Wohnungen), 0,9999 trifft die Summen schlechter.
- Volles Gewicht mit Verteilung des Rests auf nicht gezeigte Typen liegt weniger als 10 % entfernt und ist aufwendiger.

**Haushalte bleiben beim Zug zum Quadrat.** Derselbe Test für Haushaltsgröße, Familientyp und Seniorenstatus: heute
11,8 / 11,0 / 8,0 % der Haushalte in der falschen Kategorie, mit vollem Gewicht 14,6 / 13,4 / 9,4 %. Haushalte
unterscheiden sich zwischen Nachbarzellen wenig, das Rauschen wiegt dort schwerer.

## Abnahme an den echten Daten

- Schalter aus: Ausgabedateien bitgleich zum Stand davor. Schalter an: Es ändern sich nur die Spalten von
  `Whg_Gebaeudetyp`.
- Zellsummen und 1-km-Summen gehen auf wie heute.
- Berichtet wird die Zahl der Haushalte der Region mit Ziel Mehrfamilienhaus in Zellen ohne solche Wohnung, vorher
  und nachher.

Ergebnis (Region Braunschweig, 2.410 ganze Quadrate, 23.12.2026, Rohtabellen ohne Entrauschen):

- Schalter aus: beide Dateien bitgleich. Schalter an: nur die zehn Typspalten ändern sich, bei 1 km und bei 100 m.
- Zellsummen gehen auf. Größte Abweichung einer Quadratsumme 0,001 Wohnungen, vorher 3,7.
- Wohnungen in Mehrfamilienhäusern 301.155 → 301.219, davon in Zellen, deren Typen keine zeigen, 19.542 → 196.
- Haushalte mit Ziel Mehrfamilienhaus in solchen Zellen: 18.188 → 171. Haushalte mit Ziel in einer Klasse, die ihre
  Zelle nicht zeigt: 30.289 → 972. Von 558.195 Haushalten bekommen 46.638 eine andere Klasse als Ziel.

## Nicht Teil dieser Änderung

Die Gebäudetabelle (`Geb_Gebaeudetyp`) hat dieselbe Schwäche, geht aber nicht in den Vergleich ein. Behoben ist sie mit
[Gebäude nach Gebäudetyp: Lücken aus den Wohnungen derselben Zelle](2026-12-23-building-types-from-dwellings-design.md).
