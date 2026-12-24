# Kleine Zellen, Heime, gleiche Haushaltszahlen, Eigentümer als Erwartungswert

Datum: 2026-12-24. Stand des Codes: `main` nach Pull Request 13.

## Anlass

Der Zensus veröffentlicht keine Anzahl von 1 oder 2. Wo eine Zelle nur ein oder zwei Haushalte hat, steht meist ein Strich, und
CleanCensus rechnet dort mit 0. Dazu kommen drei Lücken, die mit derselben Ursache oder mit getrennt angepassten Tabellen zu tun haben.
Alle Zahlen gelten für Deutschland, 100-m-Zellen.

| Lücke | heute in der fertigen Datei |
|---|---|
| Bewohnte Zellen ohne veröffentlichte Haushaltszahl | 554.938 Zellen mit 2.993.185 Personen, fast alle mit 0 Haushalten. In ihnen leben in Wahrheit rund 765.000 Haushalte. Heute stehen diese in den Nachbarzellen: Zellen mit 3 veröffentlichten Haushalten haben in der Datei 3,34, gemessen sind 2,72 |
| Personen in Heimen und Wohnheimen | 1.489.205 Personen leben laut Zensus außerhalb privater Haushalte. Die Datei zeigt nicht, wo |
| Dieselbe Gruppe in mehreren Tabellen | Einpersonenhaushalte stehen in drei Tabellen, Paare, Alleinerziehende und übrige Haushalte in zwei. Jede wird für sich angepasst: Bei den Einpersonenhaushalten widersprechen sich die Tabellen um 1,55 Mio. Haushalte (mit Rauschkorrektur 2,19 Mio.) |
| Eigentümer in kleinen Zellen | Die Summe in Zellen mit Strich stimmt, aber nicht die Verteilung. In Zellen mit 100 % stehen rund 380.000 Eigentümer zu viel, in den Zellen ohne Haushaltszahl fehlen rund 640.000 |
| Prüfung von außen | Keine Prüfung gegen die Gemeindetabellen des Zensus, keine automatischen Tests |

## Ziele

1. Jede bewohnte Zelle bis 20 Einwohner bekommt die Haushalte, Wohnungen, Gebäude und Familien, die dort im Mittel stehen.
2. Die Datei weist je Zelle aus, wie viele Personen außerhalb privater Haushalte leben.
3. Haushaltsgröße, Lebensform und Familientyp zeigen in jeder Zeile dieselben Einpersonenhaushalte, Paare, Alleinerziehenden und übrigen
   Haushalte. Eigentümer sind je Zelle der Erwartungswert.
4. Ein Werkzeug vergleicht die fertige Datei mit den Gemeindetabellen, und jeder Pull Request läuft durch die Tests.

## Nicht-Ziele

- Zellen mit Haushalten, aber ohne Einwohner (24.162 Zellen, 76.286 Haushalte), und Zellen ganz ohne Zahlen (27.422, im Mittel 0,94
  Haushalte).
- Klassenwerte, die in kleinen Zellen fehlen, obwohl die Summe veröffentlicht ist. Dort füllt weiter der Mix des Quadrats auf.
- Gebäudetabellen in Zellen mit Haushaltszahl, aber ohne Gebäudezahl. Nur die Gebäude nach Typ haben dafür schon eine Regel.
- Alter und Haushaltsform der Personen in Heimen.
- Die Rauschkorrektur selbst (`denoise.py`, `denoise_stage.py`) bleibt unverändert. Sie hebt Zellen mit 3 veröffentlichten Haushalten im Mittel
  auf 3,25, gemessen sind 2,72. Das ist ein eigener Punkt.
- Keine geschätzten Originalwerte einzelner Zellen: Jede Regel gibt einer ganzen Gruppe von Zellen denselben Erwartungswert.

## Rahmen

- Vier Schalter in `[harmonize]`: `fill_hidden_cells` (Teil 1), `residents_outside_households` (Teil 2), `shared_household_groups` (Teil 3a) und
  `expected_owners` (Teil 3b), voreingestellt `true`. Ein ausgeschalteter Schalter ergibt Byte für Byte die bisherigen Spalten.
- Veröffentlichte Summen (`Insgesamt_…` ohne `_adj`) und die Markierung `hh_count_unpublished_100m-Gitter` bleiben in den Ausgaben, wie
  sie sind. Nur `_adj`-Summen und Klassenspalten ändern sich.
- Die Quadratsummen werden weiter getroffen.
- Die vier Einstellungen, die Werte ändern, stehen in den Ausgabedateien wie die bisherigen. Zwischendateien mit anderer Einstellung werden vor dem
  Lauf erkannt, mit einer Meldung, die Schalter und Startbefehl nennt.
- Kein stiller Ersatz: Fehlt eine Spalte, die eine Regel braucht, bricht der Lauf ab und nennt Datei, Spalte und Schalter. Jede Regel
  schreibt ins Protokoll, wie viele Zeilen und wie viele Haushalte oder Personen sie betrifft.

## So wurde gemessen

Quadrate sind fast nie verdeckt. Deshalb zeigt der Unterschied „Zahl des Quadrats minus Summe seiner Zellen" im Mittel, was in den
Zellen fehlt. Eine gewichtete Regression dieses Unterschieds auf die Zahl der Zellen je Gruppe ergibt den Erwartungswert je Zelle der
Gruppe. Benutzt sind 129.747 Quadrate mit 30 bis 3.000 Einwohnern und mindestens 10 Haushalten. Die Gruppen hängen nur von Angaben der Zelle
ab, nie vom Ergebnis des Quadrats. Regeln mit Konstanten wurden auf der einen Hälfte der Quadrate angepasst und auf der anderen geprüft.
Für die Eigentümer sind es 126.758 Quadrate: Solche mit Wohnheimzellen fehlen dort. Das Gewicht eines Quadrats ist 1/(2 + 1,6 · Zahl seiner Zellen), bei
den Eigentümern 1/(4 + 3 · Zahl seiner Zellen).

„Fehler je Quadrat“ heißt in allen Tabellen unten: mittleres Quadrat des Unterschieds zwischen der Zahl des Quadrats und der Summe seiner Zellen, vor jeder
Anpassung, gewichtet nach der Zahl der Zellen. Kleiner ist besser. Null ist nicht erreichbar, weil jede veröffentlichte Zahl überlagert ist.

## Teil 1: Zellen ohne Haushaltszahl

Betroffen sind Zeilen mit veröffentlichten Einwohnern (`Einwohner_Bevoelkerungszahl`) und ohne veröffentlichte Haushaltszahl, auf 100 m und auf 1 km
(14.968 Quadrate mit 94.843 Personen).

### Ansätze

| Ansatz | Für | Gegen |
|---|---|---|
| **Feste Tabelle nach Einwohnern, festes Profil je Tabelle (gewählt)** | Aus den Quadraten gemessen, nachrechenbar, ein Handgriff für alle Tabellen | Kennt die Lage nicht |
| Mix des Quadrats für die Klassen | Kennt die Lage | Falsch: Verdeckte Zellen sehen fast überall ähnlich aus. Je nach Umgebung liegen 66 bis 80 % ihrer Wohnungen in freistehenden Einfamilienhäusern, im Mix aller Wohnungen dort sind es 13 bis 63 % |
| Rückrechnung aus dem Rauschmodell | Je Zelle ein Wert | Das Modell passt in kleinen Zellen nicht, und einzelne Originalwerte sollen nicht geschätzt werden |

Eine Korrektur der sichtbaren kleinen Zahlen (eine veröffentlichte 3 steht im Mittel für 2,72 Haushalte) wurde mitgeprüft. Das Auffüllen senkt den
Fehler je Quadrat bei den Haushalten von 36,6 auf 20,0, die Korrektur danach nur noch auf 19,2. Sie bleibt weg.

### Regel

Summen je Zeile, nach veröffentlichten Einwohnern. Über 20 Einwohnern ist der Wert 0: Dort stehen Heime.

| Einwohner | 3 | 4 | 5 | 6 | 7–8 | 9–10 | 11–12 | 13–15 | 16–20 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Haushalte | 1,160 | 1,301 | 1,452 | 1,624 | 1,914 | 2,304 | 2,677 | 2,657 | 1,594 |
| Familien | 0,892 | 0,971 | 1,051 | 1,126 | 1,243 | 1,383 | 1,497 | 1,129 | 0,221 |
| Wohnungen (Tabellen nach Räumen und Fläche) | 1,108 | 1,208 | 1,350 | 1,495 | 1,735 | 2,078 | 2,353 | 2,259 | 1,504 |
| Wohnungen (Tabellen nach Energieträger, Gebäudetyp, Heizungsart) | 1,211 | 1,312 | 1,456 | 1,640 | 1,876 | 2,204 | 2,557 | 2,462 | 1,836 |
| Gebäude | 1,160 | 1,211 | 1,277 | 1,441 | 1,606 | 1,894 | 2,194 | 1,997 | 1,424 |

Standardfehler der Haushalte: 0,009 bei 3 Einwohnern, 0,036 bei 9 bis 10, 0,148 bei 16 bis 20. Die 1-km-Quadrate ergeben gegen die
10-km-Quadrate dieselben Werte innerhalb ihrer Fehler, deshalb gilt eine Tabelle für beide Ebenen.

Haushaltsgrößen je Zeile. Die gemessenen Größen ergaben mehr Haushalte als die Summe (1,29 statt 1,16 bei 3 Einwohnern). Sie sind deshalb so
verschoben, dass Haushalte und Personen in privaten Haushalten beide stimmen. Verschoben heißt: jede Größe mal exp(θ · Personen), ein θ je Einwohnerklasse,
6,4 Personen in „6 und mehr“. Die Personen in privaten Haushalten sind ebenfalls aus den Quadraten gemessen (2,78 / 4,00 / 4,74 / 5,61 / 6,59 / 8,05 / 9,88 / 10,80 / 8,47).
Sie liegen meist unter den veröffentlichten Einwohnern, weil deren Zahl in verdeckten Zellen im Mittel zu hoch ist, bei 7 bis 8 Einwohnern um 0,7 und bei 9 bis 10 um 1,1.

| Einwohner | 1 | 2 | 3 | 4 | 5 | 6 und mehr |
|---|---:|---:|---:|---:|---:|---:|
| 3 | 0,165 | 0,567 | 0,289 | 0,096 | 0,034 | 0,009 |
| 4 | 0,203 | 0,241 | 0,303 | 0,427 | 0,082 | 0,045 |
| 5 | 0,256 | 0,281 | 0,248 | 0,278 | 0,307 | 0,083 |
| 6 | 0,260 | 0,347 | 0,214 | 0,385 | 0,146 | 0,272 |
| 7–8 | 0,271 | 0,432 | 0,290 | 0,406 | 0,241 | 0,276 |
| 9–10 | 0,304 | 0,506 | 0,392 | 0,450 | 0,294 | 0,358 |
| 11–12 | 0,236 | 0,526 | 0,474 | 0,621 | 0,402 | 0,418 |
| 13–15 | 0,159 | 0,388 | 0,385 | 0,743 | 0,394 | 0,589 |
| 16–20 | 0,049 | 0,065 | 0,093 | 0,197 | 0,280 | 0,909 |

Profile der übrigen Tabellen, in Prozent, Reihenfolge wie im Katalog:

| Tabelle | Profil |
|---|---|
| Lebensform, ohne Einpersonenhaushalte | 61,2 / 0,1 / 7,8 / 6,3 / 2,2 / 2,7 |
| Seniorenstatus | 19,8 / 21,3 / 58,9 |
| Räume | 0,2 / 1,4 / 6,3 / 14,5 / 20,2 / 19,6 / 37,7 |
| Wohnfläche | 0 / 0 / 0 / 0 / 1,2 / 2,1 / 4,0 / 4,4 / 6,9 / 4,9 / 12,0 / 6,7 / 7,6 / 8,9 / 7,0 / 3,6 / 30,7 |
| Energieträger (Wohnungen) | 31,4 / 36,4 / 18,8 / 0,2 / 5,3 / 2,8 / 0,7 / 3,3 / 1,1 |
| Wohnungen nach Gebäudetyp | 72,3 / 2,7 / 0,7 / 11,5 / 0,4 / 0,1 / 0,8 / 0 / 0 / 11,5 |
| Wohnungen nach Heizungsart | 3,4 / 1,7 / 1,0 / 85,7 / 7,0 / 1,2 |
| Gebäude nach Heizungsart | 2,7 / 1,4 / 1,0 / 85,1 / 8,2 / 1,5 |
| Gebäude nach Typ | 78,3 / 2,9 / 0,8 / 6,2 / 0,2 / 0,1 / 0,2 / 0 / 0 / 11,3 |
| Gebäude nach Zahl der Wohnungen | 87,9 / 12,1 / 0 / 0 / 0 |
| Gebäude nach Baujahr | 19,9 / 13,2 / 29,4 / 10,0 / 11,6 / 8,3 / 6,0 / 1,6 |
| Gebäude nach Energieträger | 30,4 / 35,7 / 18,7 / 0,3 / 6,3 / 3,5 / 1,0 / 2,6 / 1,6 |
| Familien nach Größe | 41,9 / 25,9 / 22,6 / 7,8 / 1,9 |
| Familien nach Kindern | 28,6 / 31,0 / 24,0 / 0,1 / 0 / 0 / 5,3 / 2,9 / 0,5 / 0,4 / 1,9 / 1,1 / 4,3 |

- **Lebensform und Familientyp:** Die Einpersonenhaushalte kommen aus der Größentabelle. Der Rest verteilt sich nach dem Profil. Im Familientyp werden
  daraus Paare, Alleinerziehende und Übrige. Paare ohne Kinder sind 66 % der Paare bei 3 Einwohnern, sonst 30 %.
- **Gebäude nach Typ:** Das Profil folgt aus den Wohnungen nach Typ, geteilt durch die Wohnungen je Gebäude: 1 in Einfamilienhäusern, 2 in Zweifamilienhäusern, 4,04 in
  kleinen Mehrfamilienhäusern und 1,1 in anderen Gebäuden. Im ganzen Land haben andere Gebäude 2,79 Wohnungen, in verdeckten Zellen gemessen 1,05 bis 1,12. Direkt
  gemessen ergibt sich fast dasselbe Profil (76,5 / 2,4 / 0 / 9,6 / 0 / 0 / 0 / 0 / 0 / 11,5). Alle fünf Gebäudetabellen bekommen dieselbe Summe. Die Regel für veröffentlichte Wohnungen
  (`building_types_from_dwellings`) läuft vorher und geht vor.
- **Jede Tabelle füllt nur, wo ihre eigene Summe fehlt.** 46.127 bis 49.889 der Zellen haben eine veröffentlichte Wohnungszahl, 38.271 eine
  Gebäudezahl. Sie bleibt. Wo eine Summe fehlt, ist auch keine Klasse veröffentlicht (22 Tabellen, beide Ebenen, keine Ausnahme).
- **Gewicht der eigenen Werte in gefüllten Zeilen: 0,999.** Mit dem üblichen Gewicht kleiner Zellen (0,4) käme das Profil des Quadrats wieder herein. Alle anderen
  Zeilen behalten ihr Gewicht.
- **Reihenfolge:** nach der Rauschkorrektur, vor den angepassten Summen. Die Rauschkorrektur setzt diese Zellen auf 0 und gleicht nicht auf Quadrate ab, beide stören sich
  also nicht.
- Zeilen ohne Quadrat (45 Zellen) werden nicht gefüllt.
- **Leerstand:** Die Regel bleibt, wie sie ist. Gefüllte Zellen beginnen damit ohne leere Wohnung. Gemessen sind 0,02 bis 0,05 leere Wohnungen je Zelle.
- Die Summe jeder Tabelle ist genau die Summe ihrer Klassen: Größen und Profile werden auf die Zeile der Summentabelle normiert.

Nach der Skalierung auf die Quadrate, noch ohne Anpassung der Klassen gerechnet:

| | ohne Rauschkorrektur | mit Rauschkorrektur |
|---|---:|---:|
| Fehler je Quadrat, Haushalte, heute → gefüllt | 36,6 → 20,0 | 36,0 → 17,2 |
| Haushalte in den gefüllten Zellen, je Einwohnerklasse, Anteil an der Tabelle | 98,5–101,5 % | 98,2–101,8 % |
| Zellen mit 3 veröffentlichten Haushalten, heute → gefüllt (gemessen 2,72) | 3,34 → 2,95 | 3,60 → 3,20 |

Wohnungen erreichen 98 bis 102 % der Tabelle, Gebäude 102 bis 110 %: In Zellen mit Haushalts-, aber ohne Gebäudezahl fehlen weiter Gebäude (siehe Nicht-Ziele), und
ihr Anteil verteilt sich auf alle übrigen Zellen des Quadrats.

## Teil 2: Personen außerhalb privater Haushalte

### Ansätze

| Ansatz | Für | Gegen |
|---|---|---|
| **Unterschied aus Einwohnern und Haushaltsgröße (gewählt)** | Nur veröffentlichte Zahlen derselben Zelle, trifft die Gemeinden | Kleine Heime unter 6 Personen bleiben unsichtbar |
| Zusätzlich auf die Gemeindezahl skalieren | Summe je Gemeinde genau | Weitere Eingabedatei, und der Rest verteilt sich auf Zellen, in denen nichts dafür spricht |
| Heime aus einem Gebäude- oder Adressverzeichnis | Genaue Lage | Neue Datenquelle ohne Personenzahl |

### Regel

Neue Spalte `Pers_ausserhalb_HH_100m-Gitter`:

- Zelle mit Haushaltszahl und mindestens 10 Einwohnern: `d = Einwohner − gerundet(Durchschnittsgröße × Haushalte)`, wenn `d ≥ 6`, sonst 0.
- Zelle ohne Haushaltszahl: bis 15 Einwohner 0, bei 16 bis 20 Einwohnern `Einwohner − 8,5`, darüber alle.
- Fehlt die Durchschnittsgröße (9.151 Zellen mit 28.311 Haushalten), ist der Wert 0.
- Höchstens die angepasste Einwohnerzahl der Zelle (`POP_TOTAL_100m_adj`).

Es gibt nur die Spalte auf 100 m. Für ein 1-km-Quadrat ist die Zahl die Summe seiner Zellen.

Die Schwelle ist auf der einen Hälfte der 10.786 Gemeinden gewählt, gegen die amtliche Zahl je Gemeinde (Zensustabelle 1000A-2081), und auf der anderen
geprüft: Summe 1.431.784 von 1.489.205 Personen (96 %), absolute Abweichung der Gemeinden 6,3 %. Bei 3 bis 12 Einwohnern ohne Haushaltszahl bestätigen die Gemeinden
keine einzige Person (0,1 ± 0,2 %), über 20 Einwohnern 92 bis 96 %.

## Teil 3a: Dieselben Haushalte in allen Haushaltstabellen

### Ansätze

| Ansatz | Für | Gegen |
|---|---|---|
| **Eine Tabelle nach der anderen, jede übernimmt die schon angepassten Gruppen (gewählt)** | Gleich in jeder Zeile, vorhandener Rechenweg wie beim Geburtsland | Die zuerst angepasste Tabelle bestimmt |
| Alle Tabellen gemeinsam anpassen | Keine Rangfolge | Neuer Rechenkern, Laufzeit |
| Nachträglich mitteln | Einfach | Verfehlt die Quadratsummen |

### Regel

Schalter `shared_household_groups`, auf 1 km und 100 m gleich:

1. **Eigene Werte ergänzen**, vor der Anpassung. Einpersonenhaushalte und übrige Haushalte: der Wert irgendeiner Tabelle, die ihn veröffentlicht (wo es zwei tun, sind sie
   immer gleich). Paare und Alleinerziehende: der Mittelwert, wo Lebensform und Familientyp beide etwas veröffentlichen, sonst der eine
   Wert. Die Lebensform teilt Paare in drei und Alleinerziehende in zwei Klassen: Ihre eigenen Klassen werden auf den ergänzten Wert skaliert. Hat sie keine, teilen die
   Anteile für Deutschland (Regionaltabelle Haushalte): Paare 84,4 / 0,1 / 15,5 %, Alleinerziehende 80,8 / 19,2 %. So rechnet ein Lauf für eine Region genauso wie der für Deutschland.
2. **Einpersonenhaushalte der Haushaltsgröße**, auch vor der Anpassung: Sie bekommen den Mittelwert aus zwei Anteilen, dem Anteil an der Summe der Haushaltsgrößen und dem
   Anteil an der Summe der ergänzten Lebensform. Die Summe der Haushaltsgrößen bleibt, die größeren Haushalte werden darauf skaliert. Zeilen, in denen eine der beiden
   Tabellen keine Einpersonenhaushalte oder nichts anderes hat, bleiben. Mit Rauschkorrektur ersetzen auf 100 m die Werte des Rauschmodells diese Werte.
   (Ergänzt nach der ersten Deutschlanddatei, siehe [Änderungen nach der ersten Messung](#änderungen-nach-der-ersten-messung).)
3. **Haushaltsgröße** wie bisher anpassen.
4. **Lebensform:** Einpersonenhaushalte aus der Haushaltsgröße übernehmen, die anderen sechs Klassen in den verbleibenden Haushalten anpassen.
5. **Familientyp:** Einpersonenhaushalte, Alleinerziehende und Übrige aus der Lebensform übernehmen, nur die Paare in „ohne Kind" und „mit Kind" teilen.

Die Schritte 1 und 2 gelten auf allen drei Ebenen, also auch für die 10-km-Quadrate, deren Werte die Randsummen der Anpassung auf 1 km sind.

In Schritt 4 und 5 bestimmt die nächstgröbere Ebene nur die Anteile. Ihre Randsummen werden immer genau auf die Summe der Zellen skaliert, damit in jeder Zeile die
Klassen die Summe ergeben. Hat ein Quadrat keine dieser Klassen, seine Zellen aber solche Haushalte, gelten die Anteile für Deutschland, und das Protokoll nennt die Zahl
der Quadrate: Lebensform 69,27 / 0,11 / 12,71 / 10,53 / 2,51 / 4,87 % ohne Einpersonenhaushalte, Paare 54,2 % ohne und 45,8 % mit Kind. Dieselben Übernahmen gelten für Zeilen
ohne Quadrat.

Fehler der eigenen Werte je Quadrat, ohne jede Anpassung:

| Gruppe | Größe | Lebensform | Familientyp | ergänzt |
|---|---:|---:|---:|---:|
| Einpersonenhaushalte | 45,8 | 38,3 | 41,9 | **31,6** |
| Paare | | 121,0 | 148,9 | **62,7** |
| Alleinerziehende | | 20,2 | 18,2 | **15,0** |
| Übrige | | 5,06 | 5,09 | **4,99** |

Der größere der beiden Werte statt des Mittels ist bei Paaren schlechter (122,9).

## Teil 3b: Eigentümer als Erwartungswert

### Ansätze

Fehler der Eigentümer je Quadrat, angepasst auf der einen Hälfte, geprüft auf der anderen:

| Ansatz | Konstanten | Fehler |
|---|---:|---:|
| nur veröffentlichte Eigentümer | 0 | 46,9 |
| heute | 0 | 46,6 |
| heute und 84 % Eigentümer in Zellen ohne Haushaltszahl | 1 | 23,2 |
| **feste Zuschläge je Art der Zelle, von Hand gerundet (gewählt)** | **9** | **18,4** |
| dieselben Zuschläge, angepasst | 11 | 18,3 |
| 32 Zuschläge nach Art und Haushaltszahl | 32 | 19,3 |
| 43 Zuschläge, dazu vermietete Wohnungen | 43 | 18,2 |

Mehr Konstanten, die Gebäudetypen oder die Umgebung bringen höchstens 3 % und bleiben weg.

### Regel

Schalter `expected_owners`. `n` sind die veröffentlichten Haushalte, `q` die veröffentlichte Quote, `r` die vermieteten Wohnungen der Zelle
(`Wohngebaeude_Anzahl_Wohnungen`). Eigentümer der Zelle, immer zwischen 0 und `n`:

| Zelle | Eigentümer |
|---|---|
| Strich, `n` < 30, keine vermieteten Wohnungen | 1 (3 Haushalte), 0,4 · min(`n`, 8) (ab 4) |
| Strich, `n` < 30, 0 < `r` < `n` − 1 | 1,5 |
| jeder andere Strich | 0 |
| 100 % | `n` − 0,2 (3 bis 4 Haushalte), − 0,4 (5 bis 6), − 0,8 (7 bis 29), − 0 (ab 30) |
| Quote dazwischen, `n` < 30, keine vermieteten Wohnungen | `q·n` + 1 |
| jede andere Quote | `q·n` |
| Haushalte veröffentlicht, Zelle in der Quotentabelle nicht gelistet | 0,5 · `n` |
| keine Haushaltszahl, auch mit Quote (7.643 Zellen) oder Strich (4.952) | 0,84 × Haushalte der Zelle |

- 100 % heißt `q ≥ 99,995`.
- Der Anteil aus dieser Tabelle gilt für die angepassten Haushalte der Zelle. Zellen mit Haushalten über die Wohnungen hinaus (Wohnheime) behalten ihre bisherige
  Behandlung: `n` sind dann die veröffentlichten Wohnungen, und die Haushalte darüber sind Mieter.
- Dieselbe Regel gilt für 1-km-Quadrate. Gegen die 10-km-Quadrate liegen die meisten Zuschläge innerhalb ihrer Fehler. Drei weichen ab: gemischte Quote bei 30 bis 299
  Haushalten (−0,23 ± 0,04 statt 0), 100 % bei 7 bis 29 (−1,05 ± 0,10 statt −0,8) und gemischte Quote ohne vermietete Wohnungen (0,66 ± 0,14 statt 1). Zusammen sind das
  rund 25.000 Eigentümer oder 0,14 %. Eigene Konstanten für 1 km lohnen dafür nicht.
- Quadrate ohne Zahl haben weiter mindestens die Eigentümer, die ihre Zellen veröffentlichen (Quote × Haushalte, ohne Zuschläge).
- **Gewicht der eigenen Werte: 0,999 in jeder Zeile.** Bisher zieht die Anpassung kleine Zellen zur Quote des Quadrats. Nach den Zuschlägen bleibt davon in Zellen mit
  gemischter Quote nichts übrig (−0,04 ± 0,04 des bisherigen Zugs) und in Zellen mit 100 % auch nicht (0,01 ± 0,01). In Strichzellen bleibt ein
  Fünftel (0,20 ± 0,02), das der Abgleich auf das Quadrat übernimmt.
- Die Regel braucht `owner_quote_dash_as_zero = true`. Steht dieser Schalter auf `false` und `expected_owners` nicht in der Konfiguration, ist auch `expected_owners` aus:
  Wer den früheren Stand verlangt, bekommt ihn. Ausdrücklich `true` neben `false` bricht das Laden mit einer Meldung ab.

Die vermieteten Wohnungen taugen nicht als unabhängige Prüfung je Zelle: Gleiche Gruppen bekommen im Geheimhaltungsverfahren
dieselbe Überlagerung, beide Zahlen liegen deshalb viel näher beieinander, als unabhängiges Rauschen erlaubt.

**Richtigstellung.** Der Entwurf zur [Eigentümerquote](2026-12-23-owner-quote-dash-design.md) nannte 420.000 bis 460.000 Eigentümer in Strichzellen. Diese Schätzung beruhte
auf dem Rauschmodell, das für Klassenwerte in kleinen Zellen nicht gilt. Die Quadratsummen ergeben rund 228.000. Die Datei hatte mit 225.979 also die richtige Summe,
aber in den falschen Zellen.

## Teil 4: Prüfung von außen und automatische Tests

- **`tools/check_municipalities.py`** vergleicht eine fertige 100-m-Datei mit den Regionaltabellen des Zensus: je Tabelle der Anteil in der falschen Klasse, für alle Gemeinden und
  nach vier Größenklassen (unter 500, 500 bis 2.000, 2.000 bis 10.000, über 10.000 Einwohner). Tabellen: Haushaltsgröße, Lebensform, Familientyp, Seniorenstatus, Eigentümer, Räume,
  Energieträger, Alter in elf Gruppen. Dazu, wenn die Datei der Tabelle 1000A-2081 angegeben ist, die Personen außerhalb privater Haushalte. Ausgabe: Protokoll und CSV. Mit einer zweiten Zelldatei steht der Vergleich daneben.
- **`.github/workflows/tests.yml`** führt die Tests bei jedem Pull Request und bei jedem Push auf `main` aus, mit den Versionen aus `uv.lock`. Tests, die Rohdaten brauchen, überspringen sich dort selbst.
- **Werkzeug für die Konstanten** (`tools/small_cell_constants.py`): rechnet die Tabellen aus Teil 1 und die Zuschläge aus Teil 3b aus den zusammengeführten Tabellen nach. Summen, Größen
  und Profile müssen auf die letzte hier genannte Stelle stimmen. Die Zuschläge der Eigentümer sind gerundet: Das Werkzeug nennt die angepassten Werte mit Fehler daneben (0,94 / 0,43 / 1,58 /
  −0,19 / −0,40 / −0,80 / 0,97 / 0,51 / 0,84).
- **Altersprüfung mit dem Einwohnerregister** (Stadt Braunschweig, 60 Bezirke, zehn Altersgruppen): einmalige Auswertung, Ergebnis im Abschnitt zur Abnahme.

Der Vergleich mit den Gemeinden ist unabhängig: Die Regionaltabellen gehen nicht in die Anpassung ein. Ihre Haushaltszahlen stammen aber aus demselben Zensus, sie prüfen also
die Verteilung im Raum, nicht den Zensus.

## Einbau

| Stufe | heute | neu |
|---|---|---|
| `topics8_1km`, `topics8_100m` | (Rauschkorrektur) → angepasste Summen → Anpassung | eigene Werte ergänzen (3a) → (Rauschkorrektur) → Zellen füllen (1) → angepasste Summen → Anpassung, Lebensform im zweiten Schritt (3a) |
| `extend_1km`, `extend_100m` | (Rauschkorrektur) → Gebäude aus Wohnungen → angepasste Summen → Anpassung | (Rauschkorrektur) → Gebäude aus Wohnungen → Zellen füllen (1) → angepasste Summen → Anpassung, Familientyp aus der Lebensform (3a) → Personen außerhalb von Haushalten (2) |
| `tenure` | Quote mit Gewicht nach Größe | Erwartungswert (3b) |
| `vacancy` | Leerstand aus Quote, Wohnungen und Haushalten | unverändert |

Teil 1 und Teil 3a wirken in beiden Stufen und müssen dort dieselbe Einstellung haben. Ob eine Zwischendatei passt, zeigt ihr Inhalt. Gefüllt ist sie, wenn mehr als die Hälfte der
Zellen mit höchstens 20 Einwohnern und ohne veröffentlichte Haushaltszahl angepasste Haushalte hat. Heute sind es 28.799 von 548.116, weil ein Quadrat ganz ohne veröffentlichte Zellen
seine Haushalte gleichmäßig verteilt. Gleiche Gruppen hat sie, wenn die Einpersonenhaushalte in Größe und Lebensform übereinstimmen. Beides gilt auch für vorbereitete
Eingabedateien, die nur die Stufe `extend` lesen.

## Grenzen für die fertige Datei

Geprüft an ganz Deutschland, mit und ohne Rauschkorrektur, gegen die Dateien von `main`.

1. Alle bisherigen Prüfungen der Stufe `sanity` sind ohne Fehler.
2. Alle vier Schalter aus: jede Spalte gleich dem Stand davor (Region Braunschweig, echte Daten).
3. Zellen ohne Haushaltszahl bis 12 Einwohner erreichen in jeder Einwohnerklasse 95 bis 105 % der Haushalte aus der Tabelle.
4. Zellen mit 3 veröffentlichten Haushalten stehen im Mittel bei höchstens 3,1 Haushalten, mit Rauschkorrektur bei höchstens 3,3.
5. Gemeindetabellen: keine Tabelle ist um mehr als 2 % (relativ) schlechter als heute, das Mittel über alle ist besser.
6. Es fehlen weniger Personen zu den Haushaltsgrößen als heute (6,52 Mio., mit Rauschkorrektur 4,65 Mio.).
7. Personen außerhalb privater Haushalte: Summe 1,40 bis 1,49 Mio., absolute Abweichung der Gemeinden höchstens 7 %.
8. Die vier Regeln des Konsistenzberichts zu Einpersonenhaushalten, Paaren, Alleinerziehenden und Übrigen melden auf 1 km und 100 m keine Abweichung. Der Bericht meldet ab
   0,00001 Haushalten plus einem Millionstel des Werts.
9. Eigentümer: In jeder Zeile der Regeltabelle liegt die Summe der fertigen Zellen höchstens 10 % oder höchstens 0,1 Eigentümer je Zelle neben der Regel. Der Anteil für Deutschland
   liegt zwischen 43,6 und 44,0 %. Heute sind es 43,8 %. Die Regel ergibt vor der Anpassung 43,9 % auf 1 km und 43,6 % auf 100 m.

Verfehlt eine Regel ihre Grenze, wird sie untersucht und nicht mit verschobener Grenze übernommen.

Bekannt waren beim Festlegen alle Zahlen dieses Entwurfs, damit auch die Haushaltssummen nach der Skalierung (Grenzen 3 und 4), die Summe zu Grenze 7 und der Eigentümeranteil vor der
Anpassung (Grenze 9). Die Grenzen 1, 2, 5, 6 und 8 und die Zeilen zu Grenze 9 hängen an der Anpassung, die mit den neuen Regeln noch nicht gerechnet ist.

## Offen für die Umsetzung

Namen von Hilfsfunktionen und Zwischenspalten, Aufteilung der Tests, Wortlaut der Protokollzeilen und Meldungen, Form der CSV.

## Änderungen nach der ersten Messung

Die erste Deutschlanddatei mit allen vier Regeln hat zwei der neun Grenzen verfehlt. Beide wurden untersucht, die Grenzen sind geblieben.

- **Grenze 5, Gemeindetabellen:** Lebensform und Familientyp waren um 1,0 und 1,8 % schlechter als vorher, das Mittel über alle Tabellen damit auch. Ursache: Die
  Einpersonenhaushalte kamen allein aus der Haushaltsgröße. In beiden Tabellen fehlen verschiedene kleine Werte, und den Unterschied nahmen fast ganz die Paare auf. Seitdem
  gilt Schritt 2 in Teil 3a. Haushalte in der falschen Klasse (Größe / Lebensform / Familientyp, in %): vorher 0,288 / 0,295 / 0,249, erste Fassung 0,287 / 0,298 / 0,254,
  mit Schritt 2 0,285 / 0,288 / 0,244. Die Lebensform allein bestimmen zu lassen (0,292 / 0,286 / 0,244), verschlechtert die Haushaltsgröße. Der gewichtete Ausgleich aller Werte einer Zeile
  bringt weniger (0,289 / 0,291 / 0,248).
- **Grenze 9, Eigentümer hinter einem Strich ohne vermietete Wohnungen:** Die Zellen lagen 13,5 % über der Regel. Zwei Ursachen:
  - Rundung der Regel: Bei genau drei Haushalten sind es gemessen 0,94 ± 0,02 Eigentümer, die Regel gab 1,2. Seitdem gibt sie 1.
  - Angaben des Quadrats: Rund 60 % des Überschusses liegen in Quadraten mit weniger als 30 Haushalten. Deren eigene Quote ist meist 100 %, und ihre Zellen müssen ihr folgen. Der Rest entsteht,
    weil Zellen mit einem mittleren Anteil das meiste von dem aufnehmen, was einem Quadrat noch fehlt. Die Regel nennt dagegen den Durchschnitt aller Zellen. Das ist kein Fehler der Regel.

  Diese Zeile verfehlt die Grenze deshalb weiter. Gegen die Messung wird die Datei besser (Zellen mit drei Haushalten: 1,34 → 1,19 Eigentümer), gegen die Regel gerechnet wächst der
  Abstand, weil der Regelwert stärker sinkt als die Summe der Zellen.
- **Nicht übernommen:** die Eigentümer nach den veröffentlichten statt nach den angepassten Haushalten zu rechnen. Ohne Rauschkorrektur liegt das näher an der Messung, mit
  Rauschkorrektur macht es Eigentümer in Zellen mit 100 % zu Mietern. Die Gemeindetabellen werden dadurch in keiner der beiden Dateien besser.

## Abnahme mit der fertigen Datei

Ganz Deutschland mit vier zusätzlichen Themen, gerechnet am 24.12.2026. Vorher sind die Dateien von `main` (`v6_midctrl`, `v6_midctrl_dn`), nachher `v7_midctrl` und `v7_midctrl_dn`.

| Grenze | ohne Rauschkorrektur | mit Rauschkorrektur |
|---|---|---|
| 1 Prüfungen der Stufe `sanity` | kein Fehler | kein Fehler |
| 2 Alle vier Schalter aus | alle 343 und 578 Spalten gleich (Region Braunschweig) | alle 343 und 578 Spalten gleich (Region Braunschweig) |
| 3 Zellen ohne Haushaltszahl bis 12 Einwohner, Haushalte zur Tabelle | 98,6 bis 101,4 % | 98,9 bis 101,8 % |
| 4 Zellen mit 3 veröffentlichten Haushalten | 3,34 → 2,95 | 3,60 → 3,19 |
| 5 Gemeindetabellen, Mittel der falschen Klasse über acht Tabellen | 0,3867 → 0,3843 %, am schlechtesten Eigentümer mit +0,5 % | 0,3877 → 0,3847 %, am schlechtesten Eigentümer mit +0,4 % |
| 6 Personen, die zu den Haushaltsgrößen fehlen | 6,52 → 5,02 Mio. | 4,65 → 3,10 Mio. |
| 7 Personen außerhalb privater Haushalte | 1.436.613, Gemeinden 6,4 % | dieselbe Spalte |
| 8 Vier Regeln des Konsistenzberichts | keine Abweichung | keine Abweichung |
| 9 Eigentümer je Zeile der Regeltabelle | **verfehlt** (Strich, unter 30 Haushalte, keine vermietet +17,9 %, +0,22 je Zelle; nicht gelistet +10,1 %, +0,18 je Zelle), Anteil 43,8 % | **verfehlt** (Strich, unter 30 Haushalte, keine vermietet +18,0 %, +0,22 je Zelle), Anteil 43,8 % |

- **Eigentümer hinter einem Strich:** In den 392.754 Strichzellen mit Haushaltszahl stehen 276.643 Eigentümer, vorher 225.979
  (mit Rauschkorrektur 268.143). Die Quadratsummen ergeben rund 228.000. Der Überschuss ist die verfehlte Zeile zu Grenze 9, die Ursachen stehen im Abschnitt davor.
- **Zellen mit veröffentlichter Quote:** 51,9 % Eigentümer, veröffentlicht 52,5 %. Vor der [Regel für den Strich](2026-12-23-owner-quote-dash-design.md) waren es
  49,7 % bei veröffentlicht 52,9 %. Der veröffentlichte Wert ist mit den Haushalten der jeweiligen Datei gewichtet, mit den veröffentlichten Haushalten sind es 52,6 %. Der Abstand ist gewollt: Eine Quote von 100 % kommt auch in Zellen mit einem vermieteten Haushalt vor.
- **Leere Wohnungen:** 1,813 Mio., veröffentlicht 1,813 Mio.
- **Mehr Haushalte als Einwohner** (um mehr als 0,5): 29.322 bewohnte Zellen, vorher 58.642. Haushalte in leeren Zellen: 74.234, vorher 87.185.

### Alter gegen das Einwohnerregister

Grenzen vor der Messung festgelegt; Vergleich mit dem Mittel der Registertabellen 2021 und 2022.

| Grenze | ohne Rauschkorrektur | mit Rauschkorrektur |
|---|---|---|
| Jede Altersgruppe der Stadt höchstens 1 Prozentpunkt neben dem Register | höchstens 0,84 | höchstens 0,84 |
| Falsche Altersgruppe höchstens halb so oft wie mit dem Stadtdurchschnitt überall (10,67 %) | 2,18 % | 2,12 % |
| Rauschkorrektur höchstens 2 % (relativ) schlechter | | 3 % besser |
| Bezirke über 1.000 Einwohner mit mehr als 3 Punkten einzeln ansehen | 7 Fälle | 6 Fälle |

Von den Einzelfällen betreffen fünf (ohne und mit Rauschkorrektur) die 25- bis 34-Jährigen in innenstadtnahen Bezirken, einer die
35- bis 44-Jährigen (nur ohne Rauschkorrektur) und einer die über 74-Jährigen in Alt-Lehndorf (16,6 statt 13,6 %, Ursache offen).
Die ersten beiden Gruppen hängen zusammen: Keine Gittertabelle teilt die 30- bis 39-Jährigen.
Zusammengefasst sinkt der Fehler auf 1,55 und 1,49 %.
