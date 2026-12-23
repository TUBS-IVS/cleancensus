# Feine Altersgruppen: Die elf Klassen der Infrastrukturtabelle wieder einlesen

Datum: 2026-12-23. Freigabe: Der Nutzer hat am 23.12. entschieden, dass gefundene Fehler gleich behoben werden, und um weitere
Datenquellen gebeten.

## Anlass

Die Stufe `ages` kann drei veröffentlichte Alterstabellen nutzen: 5 Klassen, 10-Jahres-Gruppen und die elf „infrastrukturellen"
Altersgruppen (unter 3, 3–5, 6–9, 10–15, 16–18, 19–24, 25–39, 40–59, 60–66, 67–74, ab 75). Die dritte Tabelle fehlt, seit die
Rohdaten aus z22data kommen: z22data enthält sie nicht, und in der Liste der Destatis-Archive steht sie auch nicht. Der Code nimmt
die Spalten ohne Meldung nicht mehr, weil er nur vorhandene Tabellen verwendet. `docs/Z22_GATE_REPORT.md` nennt sie „z11-only". Das
stimmt nicht, Destatis veröffentlicht sie für den Zensus 2022.

Ohne sie weiß das Verfahren nicht, wie sich eine 10-Jahres-Gruppe innerhalb einer Zelle aufteilt, und nimmt den Verlauf des
Gebiets darüber. Betroffen sind vor allem Kinder und Jugendliche: 0–2, 3–5, 6–9, 10–15 gegen 16–18.

Quelle: Destatis, Gitterdaten zum Zensus 2022, `Alter_in_infrastrukturellen_Altersgruppen.zip`, Lizenz dl-de/by-2-0. Die CSV-Dateien
heißen `Zensus2022_Alter_INFR_{10km,1km,100m}-Gitter.csv`.

## Messung

Drei Läufe der Stufe `ages` für Niedersachsen (941 Gemeinden, 7,94 Mio. Einwohner), ohne Rauschkorrektur.

**Maßstab 1: Einwohner der Gemeinden nach Altersjahr (GENESIS 1000A-2027).** Die Stufe `ages` liest daraus nur die Summe für
Deutschland. Fehler über alle Gemeinden in % der Altersgruppe:

| Alter | ohne Tabelle | nur Quadrate (10 km, 1 km) | auch 100-m-Zellen |
|---|---:|---:|---:|
| 0–2 | 5,28 | 1,67 | 1,68 |
| 3–5 | 3,47 | 1,63 | 1,65 |
| 6–9 | 3,95 | 1,38 | 1,36 |
| 10–15 | 2,00 | 0,98 | 0,97 |
| 16–17 | 5,52 | 2,44 | 2,43 |
| 18–19 | 2,39 | 2,36 | 2,36 |
| 19–24 | 4,05 | 0,94 | 0,94 |
| 25–39 | 1,60 | 0,52 | 0,52 |
| 40–59 | 0,36 | 0,35 | 0,35 |
| 60–66 | 1,17 | 0,67 | 0,67 |
| 67–74 | 2,81 | 0,77 | 0,75 |
| ab 75 | 2,14 | 0,80 | 0,80 |

Bei 16–17 sinkt der Fehler in Gemeinden unter 2.000 Einwohnern von 17,6 auf 13,2 %, ab 50.000 von 2,29 auf 0,34 %. In der Region
Braunschweig leben mit der Tabelle 9,4 % der 16- bis 17-Jährigen und 3,4 % der 10- bis 15-Jährigen in einem anderen 1-km-Quadrat.

**Maßstab 2: veröffentlichtes Durchschnittsalter je Zelle.** Auch das liest keine Anpassung. Mittlere quadrierte Abweichung über
419.453 Zellen in Jahren²:

| Einwohner der Zelle | ohne Tabelle | nur Quadrate | auch 100-m-Zellen |
|---|---:|---:|---:|
| 3–9 | 109,44 | 109,40 | 111,37 |
| 10–19 | 33,22 | 33,20 | 33,97 |
| 20–49 | 12,86 | 12,85 | 12,96 |
| 50–99 | 5,07 | 5,04 | 4,90 |
| ab 100 | 0,86 | 0,84 | 0,79 |
| alle | 24,91 | 24,89 | 25,30 |

An den 1-km-Quadraten ab 500 Einwohnern sinkt die mittlere Abweichung von 0,110 auf 0,100 Jahre.

## Regel

- Die Tabelle wird **nur für 10 km und 1 km** gelesen. In kleinen Zellen besteht sie fast nur aus Zensusrauschen (elf Klassen für eine
  Handvoll Personen) und macht das Ergebnis schlechter. Für die Rauschkorrektur gibt es dort außerdem keine korrigierten Werte.
- Schalter `[harmonize] fine_age_groups`, voreingestellt `true`. `false` stellt die bisherige Ausgabe byte-gleich her.
- Fehlt das Archiv bei eingeschaltetem Schalter, bricht `merge` am Anfang ab und nennt Datei und Schalter. Kein stiller Rückfall: Genau
  der hat den Verlust verdeckt.
- Die Spalten stehen genau dann in den 10-km- und 1-km-Tabellen, wenn die Alter damit angepasst sind. Die 100-m-Alter gehören zu
  ihrer 1-km-Tabelle: Je Quadrat und Altersjahr stimmen die Summen überein. In der fertigen Deutschlanddatei weichen die 16- bis
  17-Jährigen in 211.444 Quadraten um höchstens 0,007 Personen ab. An beidem erkennt `plan` Dateien der anderen Anpassung und
  lehnt den Lauf ab.

## Abnahme

1. Schalter aus: Region und Tests byte-gleich zum Stand davor.
2. Schalter an: Die Werte der Tabelle oben kommen mit den fertigen Stufen wieder heraus.
3. Einwohner je Zelle und je Quadrat bleiben gleich.
