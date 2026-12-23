# Wohnungen nach Gebäudetyp: die eigenen Werte der Zelle zählen voll

Datum: 2026-12-23. Freigabe: Der Nutzer hat am 23.12. entschieden, dass die Korrektur vor dem PopulationSim-Vergleich
hineinkommt. Das genaue Gewicht war dabei offen und wird hier nach festen Grenzen bestimmt.

## Anlass

Der Abgleich zieht Zellen mit wenigen Einheiten zum Durchschnitt ihres Kilometerquadrats
(`docs/METHOD.md`, Abschnitt 3): Eigengewicht `0,40 + 0,60 · min(1, t / (5 · K))`. Bei zehn Gebäudetypen gilt das für
jede Zelle unter 50 Wohnungen, also für die meisten. Gebäudetypen liegen aber geballt, der Durchschnitt des Quadrats
sagt wenig über die einzelne Zelle. In der Region Braunschweig landen so 19.522 von 301.081 Wohnungen in
Mehrfamilienhäusern in Zellen, für die der Zensus dort 0 zeigt. Höchstens rund 1.900 davon können echt sein: Ein
Mehrfamilienhaus hat mindestens drei Wohnungen, und nur eine wahre 3 oder 4 kann als 0 erscheinen.

## Regel

- Für `Whg_Gebaeudetyp` zählen die eigenen Werte der Zelle mehr als bisher, auf beiden Stufen (10 km → 1 km → 100 m).
- Zellen ganz ohne veröffentlichten Typ bekommen weiter den Durchschnitt des Quadrats.
- Alle anderen Tabellen bleiben, wie sie sind.
- Schalter `[harmonize] full_weight_topics`, voreingestellt `["Whg_Gebaeudetyp"]`. `[]` stellt die bisherige Ausgabe her.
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

## Abnahme an den echten Daten

- Schalter aus: Ausgabedateien bitgleich zum Stand davor. Schalter an: Es ändern sich nur die Spalten von
  `Whg_Gebaeudetyp`.
- Zellsummen und 1-km-Summen gehen auf wie heute.
- Berichtet wird die Zahl der Haushalte der Region mit Ziel Mehrfamilienhaus in Zellen ohne solche Wohnung, vorher
  und nachher.

## Nicht Teil dieser Änderung

Die Gebäudetabelle (`Geb_Gebaeudetyp`) hat dieselbe Schwäche, geht aber nicht in den Vergleich ein.
