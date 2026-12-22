# Übergabe zu CleanCensus, IPF und den Zensus-Controls für PopulationSim

**Großraum Braunschweig · Ergebnisse aus den Versuchen vom November und Dezember 2026 · Stand 21.12.2026**

Für den nächsten direkten Vergleich mit dem Produktionslauf empfehle ich **Ungerundet** (`fractional`). CleanCensus gleicht die Zensustabellen weiter mit IPF ab. Beim Export bleibt die Haushaltszahl je 100-m-Zelle ganzzahlig. Haushaltsgrößen, Altersklassen nach Geschlecht und Erwerbstätigkeit werden als anteilige Ziele übergeben. PopulationSim wählt danach ganze Haushalte aus.

Im direkten Test sank der gemeinsame Fehler gegenüber den 38 ursprünglichen Zielgrößen auf 100 m von **32,47 auf 30,60 %**. Das entspricht **5,8 % relativer Verbesserung**. Der Fehler der Haushaltsgrößen sank von 19,62 auf 17,08 %, der Einwohnerfehler von 18,07 auf 17,13 %. Die Zahl der Zellen mit widersprüchlicher Haushaltsgrößensumme sank von **974 auf 0**.

| Was hat Priorität? | Bestes Ergebnis im direkten Fünfervergleich auf 100 m |
|---|---|
| Alle 38 ursprünglichen Ziele zusammen | **Ungerundet mit 30,60 %**. Erweitertes IPF liegt bei 30,64 %, im ungerundeten Ergebnis nur 0,047 Prozentpunkte dahinter. |
| Verteilung der Haushaltsgrößen | **Erweitertes IPF mit 16,66 %**. Es gewinnt 0,42 Prozentpunkte gegenüber Ungerundet. |
| Einwohnerzahl | **Lineare Optimierung mit 16,29 %**. Sie verschlechtert die räumliche Anpassung bei 10- bis 17-Jährigen gegenüber dem Ausgangslauf. |
| Genauigkeit gegenüber den bisherigen 44 gerundeten Zielen | **Größen-IPF mit 13,19 %**. Ungerundet erreicht hier 14,07 % gegenüber 13,26 % bisher. |

**Was der Test abdeckt.** Die drei untersuchten Teilrechnungen von insgesamt 60 enthalten 2.210 Zellen und 26.203 Haushalte aus acht Kreisen. Nur 193 dieser Zellen liegen in der Stadt Braunschweig. Für den gesamten Stadtbereich und die Region ist der Vorsprung von `fractional` noch offen. Die aufgeführten Tests haben den Produktionsstand unverändert gelassen.

[Controls und Kennzahlen](#controls) · [Direkte Vergleiche](#popsim) · [Fehlerursachen](#ursachen) · [CleanCensus-Prüfungen](#census) · [Empfehlung](#entscheidung) · [Quellen](#quellen) · [Einzelergebnisse](#anhang) · [Kurzfassung](CLEANCENSUS_IPF_POPSIM.md)

<a id="controls"></a>

## 1. Welche Vorgaben PopulationSim verarbeitet

Ein **Control** ist eine Zielzahl für eine Kategorie in einem Gebiet. CleanCensus nutzt **Iterative Proportional Fitting (IPF)**, um die Summe der Kategorien einer Zelle und die räumlichen Summen auf 100 m, 1 km und 10 km aufeinander abzustimmen. Das geschieht für jede Tabelle gesondert. PopulationSim erhält aufbereitete Ziele, gewichtet die verfügbaren MiD-Haushalte und wählt ganze Haushalte mit ihren Mitgliedern aus.

Zwei Arbeitsschritte heißen in den Sitzungen „IPF“. Das erste IPF steckt bereits in CleanCensus. Das **Größen-IPF** im Versuch ist eine zusätzliche Anpassung der sechs Haushaltsgrößen kurz vor PopulationSim. Bei **Ungerundet** entfällt dieser zusätzliche Abgleich. Die Bezeichnung „IPF ungerundet“ bezieht sich auf das vorgeschaltete CleanCensus-IPF und die anschließende Übergabe der Anteile.

### Wo genau das Problem entsteht

1. **CleanCensus.** Innerhalb einer Tabelle können die räumlichen Summen aufgehen, während zwei Tabellen verschiedene Zahlen von Einpersonenhaushalten liefern. Der Abgleich über mehrere Tabellen wurde separat untersucht.
2. **Übergabe an PopulationSim.** Im bisherigen Verfahren wird jede Kategorie innerhalb ihres Kilometerquadrats für sich auf ganze Zahlen gebracht. Die Verteilung kann also pro Kategorie zur 1-km-Summe passen, während die sechs Größenklassen vor Ort zusammen beispielsweise elf statt zehn Haushalte ergeben.
3. **Auswahl ganzer Haushalte.** Auch wenn alle sechs Klassen zusammen zehn Haushalte ergeben, könnten dafür mindestens 17 Personen nötig sein, während aus den Altersklassen nur 15 folgen. Dieses Rechenbeispiel zeigt, warum die reine Summenprüfung nicht genügt. Die verfügbaren Haushalte schränken zusätzlich ein, welche Kombinationen aus Alter, Größe und Erwerbstätigkeit auswählbar sind.

**Besonderheit bei null Haushalten.** Der im Dezember verwendete Aufbereitungsschritt prüft die bereits ganzzahlige Haushaltszahl. Wenn sie null ist und die Altersklassen zusammen mehr als null, aber weniger als 20 Personen ergeben, verteilt er die Personenmerkmale innerhalb desselben Kilometerquadrats proportional zu den Haushaltszahlen der übrigen Zellen. Das betrifft auch auf null gerundete positive Haushaltsanteile. Zellen mit mindestens 20 Personen oder ohne mögliche Empfänger bleiben unverändert und werden gemeldet.

Diese bestehende Regel wurde in der Vergleichsrechnung reproduziert. Die Schutzvorgabe für die 100-m-Einwohner und Altersstruktur galt für die CleanCensus-Eingabespalten. Die für den Solver aufbereiteten Arbeitswerte können sich lokal davon unterscheiden. Bewertet wurde deshalb auch der Abstand zur unveränderten Referenz **vor** dieser Umverteilung. Bei einer produktiven Übernahme ist die Umverteilung getrennt von der Rundungsfrage zu prüfen.

### Die 154 Felder im archivierten Vergleich vom 19. Dezember

| Ebene | Anzahl | Inhalt |
|---|---:|---|
| 100 m | 44 | 1 Haushaltszahl, 6 Größenklassen, 22 Altersklassen nach Geschlecht, 10 Erwerbstätigenklassen nach Alter und Geschlecht, 2 Eigentum/Miete, 3 Gebäudetypen |
| 1 km | 12 | 1 Haushaltszahl, 2 Klassen für Haushalte mit Minderjährigen und einem oder mehreren Erwachsenen, 4 Pkw- und 5 Fahrradklassen |
| Kreis | 98 | Weitere regionale Vorgaben. Ihre Definitionen wurden bei den hier ausgewerteten Änderungen der Zensus-Controls beibehalten. |
| Zusammen | **154** | Verschiedene Felder je räumlicher Ebene. Eine Person oder ein Haushalt kann zu vielen Feldern beitragen. |

Die sechs Größenklassen reichen von 1 bis 5 und 6+. Für jedes Geschlecht gelten 0–9, 10–14, 15–17, 18–19, 20–29, 30–39, 40–49, 50–59, 60–69, 70–79 und 80+. Die Erwerbstätigenklassen beginnen bei 16 Jahren. Die Größenangaben auf 1 km im Dezember-Versuch sind Summen für die Auswertung. Die zwölf aktiven Kilometer-Controls sind oben vollständig aufgeführt.

### So sind die Fehler zu lesen

- **WAPE in Prozent** ist 100 mal die Summe aller absoluten Ist-Soll-Differenzen, geteilt durch die Summe aller Sollzahlen. Die Tabellen summieren über Zellen und Kategorien. Für größere Gebiete werden die Zahlen vor der Betragsbildung zusammengefasst. Kleine Werte sind besser.
- **38 ursprüngliche Merkmale** umfassen sechs Haushaltsgrößen, 22 Alters- und Geschlechtsklassen sowie zehn abgeleitete Erwerbstätigenziele vor Zellverschiebung und Rundung. Die Erwerbstätigenziele enthalten die örtliche Zuordnung einschließlich Studierendenkorrektur. Diese Referenz ist für alle Varianten gleich.
- **44 bisherige Controls** messen den Abstand zu den alten, bereits aufbereiteten 100-m-Sollwerten einschließlich Haushaltszahl, Gebäudetyp und Eigentum/Miete. Ein Verfahren kann hier verlieren und bei den 38 ursprünglichen Merkmalen gewinnen.
- **Einwohnerfehler** vergleicht die Summe aller Alters- und Geschlechtsklassen je Zelle mit der dort vorgesehenen Personenzahl. Er fällt kleiner aus, wenn sich Abweichungen zwischen den Klassen innerhalb einer Zelle ausgleichen.
- **Prozentpunkte (Pp.)** messen den direkten Unterschied zwischen Prozentwerten. Relative Verbesserungen beziehen sich auf den jeweiligen Ausgangsfehler. Bei knappen Ergebnissen sind die Werte vor Rundung maßgeblich.
- **Kontrolltreue** zeigt, wie gut das Modell seine Vorgaben trifft. Unabhängige Validierung erfordert zusätzliche Beobachtungen, die bei der Anpassung ungenutzt blieben. WAPE gibt keinen Anteil falsch platzierter Menschen an.

<a id="popsim"></a>

## 2. Direkter Vergleich mit PopulationSim

### Welche Versuche aufeinander aufbauen

| Schritt | Frage | Ergebnis |
|---|---|---|
| 19.11. · frühere Versuchsreihe | Hilft eine gröbere räumliche Altersvorgabe oder die damalige ungerundete Variante? | Die Altersverteilung auf 100 m verschlechterte sich bei gröberer Vorgabe deutlich. Die damalige ungerundete Variante verfehlte das vorab gesetzte Ziel. Details in Abschnitt 3.4. |
| 05. bis 19.12. · Archivvergleich | Ist der große Fehler auf 100 m neu? | Die vier gespeicherten Läufe lagen bei gleicher Bewertung durchweg zwischen 32,26 und 32,48 %. |
| 21.12. · Iterationsvergleich | Hilft ein längerer Gewichtsabgleich? | Mit 2.000 Iterationen blieb dieselbe Zahl von Teilproblemen am Limit. |
| 21.12. · Größenklassen | Lässt sich die Einzelrundung reparieren? | Vier Eingriffe, zwölf neue Rechnungen. Alle korrigieren die 974 Summenkonflikte. Die Auswirkungen auf die fertigen Haushalte unterscheiden sich deutlich. |
| 21.12. · 38 Zensusziele | Was bringt eine geänderte Übergabe von Größen, Alter und Erwerbstätigkeit? | Drei neue Varianten mit je drei Rechnungen. Bisher und Größen-IPF stammen aus der vorherigen Serie. |
| 21.12. · gemeinsame CleanCensus-Haushaltstabellen | Verbessern intern konsistentere Tabellen das Ergebnis weiter? | Drei neue Rechnungen auf Basis von `fractional`. Der Einwohnerfehler sinkt, der Größenfehler steigt. |

Die drei vollständigen Teilrechnungen (Batches) `001`, `021` und `043` stammen aus dem Archiv vom 19.12.2026. Sie umfassen acht Kreise, 140 Kilometerquadrate, 2.210 Rasterzellen und 26.203 Haushalte. 193 Zellen liegen in Braunschweig. Für alle Varianten gelten dieselben MiD-Spender, Zuordnungstabellen, Solver-Einstellungen und Startwerte pro Batch. PopulationSim `0.10.0+bs.3` arbeitet mit kontrollierter Rundung und maximal 1.000 Iterationen. Pro Variante und Batch liegt eine Realisierung vor. Die Startwerte der Ganzzahlbildung waren `3705350419`, `3576137283` und `520873831` in der Reihenfolge 001, 021, 043. Im Folgenden steht HH für Haushalte. Die Kennzahlen betreffen die ausgewählten Haushalte und ihre Mitglieder vor den nachgelagerten Modellstufen.

### 2.1 Die fünf Varianten und die zusätzliche CleanCensus-Probe

| Variante | 38 zusammen | Einwohner | HH-Größen | Alter × Geschlecht | Erwerbstätige |
| --- | ---: | ---: | ---: | ---: | ---: |
| Bisher | 32,47 | 18,07 | 19,62 | 40,34 | 28,45 |
| Größen-IPF | 31,83 | 17,15 | 18,84 | 39,66 | 28,01 |
| Ungerundet | 30,60 | 17,13 | 17,08 | 38,71 | 26,71 |
| Erweitertes IPF | 30,64 | 17,39 | 16,66 | 38,93 | 26,86 |
| Linear | 31,39 | 16,29 | 17,67 | 39,78 | 27,12 |
| Gemeinsame HH-Tabellen | 31,10 | 16,79 | 19,49 | 38,46 | 26,94 |

Alle Werte sind WAPE in Prozent auf 100 m. Die ersten fünf Zeilen stammen aus dem zweiten PopSim-Versuch. Die letzte Zeile ist eine gesonderte Wiederholung mit denselben Referenzwerten. Bisher und Ungerundet wurden dafür erneut ausgewertet.

| Bezeichnung | Eingriff vor der Auswahl der Haushalte |
|---|---|
| Bisher (`base`) | Alte, je Kategorie getrennt gerundete Zielwerte aus dem Produktionsarchiv. |
| Größen-IPF (`ipf`) | Nur die sechs Größenklassen anteilig auf feste Haushaltszahlen je Zelle und abgestimmte Klassensummen je Kilometerquadrat bringen. |
| Ungerundet (`fractional`) | Größenprofil auf die ganze Haushaltszahl je Zelle skalieren. Alter und Erwerbstätigkeit proportional zu den Werten vor Rundung verteilen, ihre 1-km-Summen erhalten. Das ist die in den Sitzungen kurz „IPF ungerundet“ genannte Variante. |
| Erweitertes IPF (`extended`) | Größen-IPF sowie getrennte iterative Anpassung von Alters- und Erwerbsmatrizen an relative Zellsummen und feste Spaltensummen je Quadrat. |
| Linear (`linear`) | Zuerst Verstöße gegen die belegbare Personenzahl und das Erwerbsalter minimieren, dann die Personendifferenz aus den Größenklassen, danach die Abweichung vom Startprofil. |
| Gemeinsame HH-Tabellen | Gegenüber `fractional` nur die sechs Größenprofile und ihre 1-km-Summen aus dem gemeinsamen CleanCensus-Haushaltsabgleich **ohne Alterskorrektur** einsetzen. |

**Achtung bei der Zuordnung der Ergebnisse.** Die Bezeichnung `joint` hat in den lokalen Dateien **zwei Bedeutungen**. Im ersten Größenversuch steht sie für gemeinsames Runden. In `replay_metrics.csv` steht sie für den späteren CleanCensus-Haushaltsabgleich.

Gegenüber dem Ausgangslauf sinkt der gemeinsame Fehler bei Ungerundet um 1,88 Pp. oder 5,8 % relativ. Die lineare Optimierung hilft der Einwohnerzahl. Bei 10- bis 17-Jährigen steigt ihr lokaler Fehler dagegen von 45,37 auf 47,62 %. Gegenüber Ungerundet sinken mit der zusätzlichen gemeinsamen Haushaltstabelle der Einwohnerfehler um 0,34 Pp. und der Alters- und Geschlechtsfehler um 0,25 Pp. Der Größenfehler steigt um 2,41 Pp. Der gemeinsame Fehler steigt in allen drei Batches.

| 38 Merkmale auf 100 m | Bisher | Größen-IPF | Ungerundet | Erweitert | Linear | Gemeinsame HH-Tabellen |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 001 · 733 Zellen | 42,41 | 41,52 | 39,79 | 39,65 | 40,77 | 40,33 |
| 021 · 742 Zellen | 35,76 | 35,03 | 33,74 | 33,77 | 34,41 | 34,20 |
| 043 · 735 Zellen | 25,01 | 24,54 | 23,61 | 23,76 | 24,41 | 24,14 |

Ungerundet verbessert den Gesamtfehler gegenüber Bisher in allen drei Batches. Erweitertes IPF liegt in Batch 001 leicht vor Ungerundet, in den beiden anderen knapp dahinter. Aus einem Startwert pro Batch lässt sich kein verlässlicher Vorsprung von 0,047 Pp. für andere Gebiete ableiten.

### 2.2 Wie sich der Bewertungsmaßstab auswirkt

| Variante | 38 ursprünglich | 38 gerundet | 44 bisher, 100 m | 12 aktiv, 1 km | Kreis | 10–17 J., 100 m¹ | 10–17 J., 1 km¹ |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Bisher | 32,47 | 21,04 | 13,257 | 0,510 | 0,340 | 45,37 | 5,43 |
| Größen-IPF | 31,83 | 20,88 | 13,189 | 0,549 | 0,357 | 43,70 | 5,19 |
| Ungerundet | 30,60 | 22,81 | 14,072 | 0,556 | 0,329 | 43,99 | 4,66 |
| Erweitertes IPF | 30,64 | 22,96 | 14,143 | 0,544 | 0,357 | 44,67 | 5,51 |
| Linear | 31,39 | 23,86 | 14,669 | 0,540 | 0,357 | 47,62 | 5,32 |

¹ WAPE in Prozent. Altersgruppe 10–17 nachträglich aus vier ursprünglichen Alters- und Geschlechtsklassen je Zelle zusammengefasst. Die 12 aktiven Kilometer-Controls messen andere Merkmale als die auf 1 km aufsummierten 38 ursprünglichen Ziele in Abschnitt 3.

Wer die bisherigen 44 Vorgaben möglichst genau reproduzieren will, erhält mit `fractional` **14,07 statt 13,26 %**. Der Vorteil von `fractional` gilt für den Abstand zu den ursprünglichen Zielwerten. Deshalb beide Maßstäbe dauerhaft nebeneinander ausweisen.

### 2.3 Eingabekonflikte und Konvergenz

| Variante | HH-Summe falsch¹ | HH > Personen¹ | Fehlende Personen² | Erwerbstätige über verfügbarem Bestand² | Am Limit | Konvergiert | Personen im Ergebnis |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Bisher | 974 | 149 | 309,00 | 67,01 | 100 | 1 | 55.816 |
| Größen-IPF | 0 | 149 | 309,00 | 67,01 | 100 | 0 | 55.805 |
| Ungerundet | 0 | 45 | 79,03 | 1,69 | 90 | 9 | 55.818 |
| Erweitertes IPF | 0 | 45 | 78,71 | 3,19 | 89 | 11 | 55.805 |
| Linear | 0 | 15 | 24,00 | 1,30 | 95 | 4 | 55.805 |

¹ Anzahl 100-m-Zellen. ² Die erste Summe zählt fehlende Personen bei mindestens einer Person pro Haushalt. Die zweite summiert Erwerbstätigenziele über dem verfügbaren Personenbestand der jeweiligen Alters- und Geschlechtsgruppe. Bei den 15- bis 17-Jährigen zählen dafür nur die 16- und 17-Jährigen. Beim Vergleich mit MiD enthält der Spenderpool hier höchstens sechs Personen je Haushalt. Für die Zensuskategorie 6+ gilt diese Obergrenze allgemein nicht.

Alle fünf Varianten treffen die 26.203 vorgegebenen Haushaltsplätze zellgenau. Pro Variante gab es 125 Abgleichprobleme und 138 gemeinsame Ganzzahlbildungen. Jede Ganzzahlbildung ergab eine zulässige oder optimale Lösung ohne Zeilen- oder Gebietsfehlbestand. Ein vorzeitiges Ende des Gewichtsabgleichs kann auch Stillstand bedeuten. Die Zahl der Fälle unter dem Iterationslimit ist daher größer als die Zahl der formell konvergierten Fälle.

**Was trotz korrekter Haushaltszahl übrig bleibt.** Mit Ungerundet entfallen 763,54 Personeneinheiten auf Zellen mit null Haushaltsplätzen. In Zellen mit Haushalten liegen weitere 387,05 Personen rechnerisch über dem Maximum von sechs pro verfügbarem MiD-Haushalt. Die lineare Optimierung beseitigt letzteren Überschuss und senkt die absolute Differenz zwischen Personenziel und dem aus den Größen abgeleiteten Bestand auf 2.274,79 statt 8.699,30 bei Ungerundet. Trotzdem ist der gemeinsame Fehler der ausgewählten Haushalte bei Ungerundet niedriger. Die geringste Unstimmigkeit in den Eingaben genügt also nicht als Auswahlkriterium.

### 2.4 Vorversuch mit Änderungen allein an den Haushaltsgrößen

Zwölf neue Rechnungen verglichen vier Eingriffe mit den drei archivierten Basisergebnissen. Alter, Geschlecht und Erwerbstätigkeit blieben als Solver-Vorgaben unverändert. „Minimal“ ändert so wenige Größenangaben wie möglich. „Tausch“ verschiebt anschließend Größenklassen innerhalb des Quadrats, solange die Personendifferenz sinkt. „Gemeinsam gerundet“ erlaubt je Feld nur Abrunden oder Aufrunden. Größen-IPF behält Anteile und erhält vorhandene Nullen.

| Variante | Personenlücke im Ziel¹ | Einwohner² | HH-Größen² | Alter × Geschlecht³ | Erwerbstätige³ | 44 gesamt³ | 1 km³ | Kreis³ |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Bisher | 10.748,00 | 18,073 | 19,624 | 29,305 | 9,388 | 13,257 | 0,510 | 0,340 |
| Minimal | 8.681,00 | 17,110 | 19,973 | 28,751 | 8,870 | 13,126 | 0,504 | 0,333 |
| Tausch | 2.833,00 | 14,321 | 29,863 | 26,893 | 9,804 | 14,310 | 0,504 | 0,333 |
| Gemeinsam gerundet | 10.194,00 | 17,702 | 19,356 | 28,927 | 9,041 | 13,255 | 0,540 | 0,357 |
| Größen-IPF | 9.916,45 | 17,148 | 18,842 | 28,379 | 8,854 | 13,189 | 0,549 | 0,357 |

¹ Summe absoluter Differenzen zwischen Größenprofil und Personenziel, in Personen. ² WAPE in Prozent gegen vorbereitete ungerundete Ziele. ³ WAPE gegen bisherige Solver-Ziele. Der Größentausch erzielt hier **14,32 %** Einwohnerfehler um den Preis von **29,86 %** Größenfehler. Für diese erste Serie liegt kein vollständiger Vergleich aller Varianten gegen die 38 ursprünglichen Ziele vor.

Die sechs Größenklassen passten vor Einzelrundung in allen Zellen zur Haushaltszahl. Danach gab es 974 Konflikte mit zusammen 1.068 Haushalten absoluter Differenz. Auf 1 km waren 50 von 140 Quadraten betroffen. Alle vier Eingriffe beseitigten die 974 Konflikte und änderten die 1-km-Größensummen um insgesamt 52 absolute Einheiten. Bei `fractional` aus dem zweiten Versuch sind es 161,12. Die aktiven 1-km-Ziele blieben gleich. Eine exakte Suche für den Tausch lief in die Zeitgrenze. In der Tabelle gilt deshalb für alle drei Batches dieselbe schrittweise Tauschregel.

**Belege** · Versuch mit Größenklassen (`eqasim-bs/docs/runs/popsim-cell-controls-2026-12-21.yml`) · Gemeinsamer Vergleich (`eqasim-bs/docs/runs/popsim-joint-controls-2026-12-21.yml`) · [CleanCensus-Wiederholung](JOINT_PILOT_REPORT.md)

<a id="ursachen"></a>

## 3. Warum der Fehler auf 100 m groß ist

### 3.1 Gebietsgröße und Ganzzahligkeit

In den drei Batches hat eine typische bewohnte Zelle etwa zehn Haushalte und 21 Personen. 58,8 % der geprüften Zell- und Merkmalswerte liegen zwischen null und eins. Soll eine Kategorie 0,4 Personen und eine zweite 0,6 Personen enthalten, führt die Zuordnung 0 und 1 trotz exakt einer Person zu 80 % WAPE. Ein räumlich verschobener Haushalt kann als Fehlbestand in einer Zelle und als Überschuss in einer anderen zählen.

Für die Untergrenze hat die frühere Auswertung jeden ungerundeten Zielwert unabhängig auf die nächste ganze Zahl gerundet. Selbst diese optimistische Untergrenze beträgt **17,49 %**, entsprechend rund 57 % der gemessenen 30,60 %. Sie ignoriert bereits die Kopplung der Haushaltsmitglieder. Der verbleibende Abstand ist damit höchstens ein theoretischer Spielraum.

| Haushalte je 100-m-Zelle | 1–5 | 6–10 | 11–20 | 21–50 | 51–100 | Über 100 |
|---|---:|---:|---:|---:|---:|---:|
| WAPE der 38 Ziele, Ungerundet | 74,1 % | 44,1 % | 28,9 % | 17,4 % | 7,9 % | 4,6 % |

| Archiv oder Variante | 38 auf 100 m | 38 auf 1 km | Einwohner 100 m | Einwohner 1 km |
|---|---:|---:|---:|---:|
| 05.12. | 32,26 % | 5,41 % | – | – |
| 11.12. | 32,48 % | 5,49 % | – | – |
| 15.12. | 32,33 % | 5,44 % | – | – |
| 19.12. · Bisher | 32,47 % | 5,51 % | 18,07 % | 4,20 % |
| Ungerundet | 30,60 % | 5,48 % | 17,13 % | 4,16 % |
| Gemeinsame HH-Tabellen | 31,10 % | 5,53 % | 16,79 % | 4,08 % |

Die historischen Werte wurden auf denselben 2.210 Zellen nachbewertet. Ein konkretes Beispiel zeigt, wie stark sich lokale Fehler aufheben. Das ungerundete Einwohnerziel der drei Batches beträgt zusammen 55.965,77. Ungerundet liefert 55.818 Personen. Die Differenz der Gesamtsummen beträgt nur 147,77 Personen, während sich die absoluten Differenzen je Zelle auf 9.587,93 Personen summieren. Ein Strich kennzeichnet hier fehlende Angaben. Bei `fractional` sinkt der Fehler der 38 Ziele auf 1,13 % je Teilrechnung und 1,00 % über alle drei zusammen. Der Einwohnerfehler im zusammengefassten Gebiet beträgt 0,26 %. Für die Lage von Wohnorten bleibt die Abweichung auf 100 m relevant.

### 3.2 Wo die Widersprüche entstehen

| Prüfung | Beobachtung | Bedeutung |
|---|---|---|
| Alle 60 Batches vom 19.12. | 43.598 Rasterzellen, davon 38.483 mit Haushalten. 19.885 mit abweichender Summe der Größenklassen. Weitere 8.849 mit zu wenigen Personen für die Größenklassen. In 2.996 Zellen weniger Personen als Haushalte. | Die letzte Zahl überschneidet sich mit den anderen. Die Zahl der Rasterzeilen ist größer als die Zahl der Zellen mit Haushalten. |
| Drei Batches vor und nach Einzelrundung | Haushaltsgrößen passen in allen Zellen, danach 974 Konflikte. Mehr Haushalte als Einwohner in 81, danach 149 Zellen. | Die Aufbereitung erzeugt zusätzliche Widersprüche. |
| Nur Altersrundung vermeiden, 1-km-Summen bewahren | Zellen mit mehr Haushalten als Personen 149 → 45, Haushalte bei null Personen 53 → 8, Abweichung der Personenziele vom vorbereiteten Zensus 8,86 → 4,06 %. | Reine Eingabeprüfung. Separat gerundete Erwerbstätige können weiter unvereinbar sein. |

Verschiedene Grundgesamtheiten, Geheimhaltung, unvollständige Spenderprofile und Rundung können alle mitwirken. Eine positive Einwohnerzahl ohne Privathaushalte liefert allein keinen Nachweis für ein bestimmtes Wohnheim. Im Stadtpilot bleiben Einwohner, Haushaltszahl, Altersstruktur und Geschlecht in den geschützten Eingabespalten fest. Unerfüllbare Kombinationen werden ausgewiesen. Die Auswahl ganzer Haushalte kann anschließend von den Zielen abweichen.

### 3.3 Mehr Iterationen

| Vergleich auf denselben drei Batches | 1.000 Iterationen | 2.000 Iterationen |
|---|---:|---:|
| Teilprobleme am Limit | 100 von 125 | 100 von 125 |
| WAPE, bisherige 100-m-Controls | 13,26 % | 13,34 % |
| Alter × Geschlecht, 100 m | 29,30 % | 29,42 % |
| Aktive 1-km-Controls | 0,510 % | 0,524 % |
| Kreis-Controls | 0,340 % | 0,351 % |

Im regionalen Dezember-Lauf erreichten 1.918 von 2.233 lokalen Teilproblemen das Limit. Alle 60 Teilrechnungen wurden abgeschlossen. 558.195 Haushalte lagen 44 über dem Rasterziel von 558.151. Die Verdoppelung der Iterationen brachte in der Stichprobe keinen Vorteil. **1.000 Iterationen beibehalten.**

### 3.4 Was im November bereits getestet wurde

Der [Vier-Batch-Vergleich vom 19.11.](https://github.com/TUBS-IVS/eqasim-bs/blob/cfbf888ad0e3ed565ad56f7c3cb8b3dbd763d4c8/docs/runs/popsim-ladder-inputs-c-2026-11-19.yml) prüfte die Verlagerung der Altersziele auf 1 km und eine frühere ungerundete Variante. Diese frühere Variante änderte neben Größen und Altersklassen auch Eigentum/Miete und Gebäudetyp. Sie ließ das Erwerbstätigenraster unverändert. Im Dezember wurden bei `fractional` Größen, Alter und Erwerbstätigkeit angepasst.

| WAPE auf 100 m | November-Ausgangslauf (8) | Altersziele auf 1 km (9) | Frühere ungerundete Ziele (10) |
|---|---:|---:|---:|
| 22 Alters- und Geschlechtsklassen gegenüber gerundeten Zielen | 22,65 % | 44,03 % | 24,55 % |
| Dieselben Klassen gegenüber ungerundeten Zielen | 29,23 % | 46,18 % | 28,10 % |
| 11 Haushaltsmerkmale gegenüber gerundeten Zielen | 6,06 % | 5,07 % | 5,96 % |

Bei den elf Haushaltsmerkmalen gegenüber ungerundeten Zielwerten sank der Fehler von 7,71 auf 6,85 % im Vergleich 8 → 10. Die Haushaltsgrößen allein verbesserten sich von 12,85 auf 11,57 %. Beide Versuche verfehlten die damals geforderte Senkung um zwei Prozentpunkte über alle elf Haushaltsmerkmale. Die starke Verschlechterung der lokalen Altersstruktur in Versuch 9 spricht dafür, die 22 Klassen weiterhin auf 100 m zu führen. Die November- und Dezemberzahlen beruhen auf anderen Batches und Zieldefinitionen.

<a id="census"></a>

## 4. Welche Widersprüche schon in CleanCensus entstehen

### 4.1 Prüfung der Zensustabellen im regionalen Bestand

Von 22 verfügbaren Destatis-Kategorietabellen waren im untersuchten Produktionsbestand elf harmonisiert. Die regionale Auswertung betrifft 38.483 Zellen mit Haushalten. Die folgende Tabelle zeigt den Anteil des harmonisierten Gewichts in ursprünglich unbelegten Kategorien. Ein solcher Anteil kann eine sinnvolle Ergänzung geheim gehaltener Werte sein.

| Thema | Anteil | Thema | Anteil |
|---|---:|---|---:|
| Wohnungsfläche | 36,7 % | Heizungsart der Gebäude | 9,0 % |
| Anzahl der Räume | 13,5 % | Energieträger der Wohnungen | 7,9 % |
| Wohnungen nach Gebäudetyp | 13,0 % | Seniorenstatus | 4,3 % |
| Haushaltsgröße | 11,7 % | Familienstand | 2,4 % |
| Lebensform | 9,7 % | Geburtsland | 1,5 % |
| Familientyp | 9,7 % | | |

| Widerspruch ab einem Haushaltsäquivalent | Rohdaten | Harmonisiert |
|---|---:|---:|
| Einpersonenhaushalte in drei Tabellen verschieden | 1.823 | 11.413 |
| Alleinerziehende verschieden | 3.538 | 3.161 |
| Paarhaushalte verschieden | 24.799 | 7.909 |
| Mehr gemischte Seniorenhaushalte als Mehrpersonenhaushalte | 939 | 4 |

Bei den Einpersonenhaushalten entstanden 10.925 neue Konflikte in vorher konsistenten Zellen. Bei Geburtsland wurde „Ausland“ zusammen mit seinen vier Untergruppen als gleichrangige Kategorie behandelt. Im damaligen Ausschnitt fiel der rechnerische Anteil der in Deutschland Geborenen von 82,2 auf 70,2 %. Geburtsland war kein aktives PopSim-Control.

### 4.2 Was der CleanCensus-Pilot korrigiert hat

Die 5.132 Stadtzellen mit dem Schlüsselpräfix `03101`, die PopSim-Stichprobe und die nötigen Nachbarzellen ergeben zusammen **7.206 Zellen in 296 vollständigen Kilometerquadraten**. Die 338 geschützten Spalten blieben nach Speichern und Rücklesen exakt gleich. Die 6.258 Prüfzeilen zu 22 Themen umfassen auch inaktive und mangels Daten nicht beurteilbare Regeln. Die folgenden Stadtwerte verwenden den jeweiligen Prüfmaßstab des Piloten. Die regionale Auswertung davor zählte erst ab einem Haushaltsäquivalent Differenz.

| Arbeitspaket | Gemessener Effekt | Einordnung |
|---|---|---|
| Quellenprüfung | 449.892 beobachtete Zahlen, 699.196 Geheimhaltungszeichen, 126.374 Felder ohne Quellzeile | Nullen, fehlende Zeilen und Geheimhaltung getrennt ausweisen. 11 von 17 erwarteten harmonisierten Themen im Archiv. |
| Geburtsland | Stadtweit 4.783 und 4.877 Verletzungen der beiden Summenregeln → jeweils 0. Im erweiterten Ausschnitt 6.732 und 6.845 → jeweils 0. | Zuerst Deutschland + Ausland, dann die vier Auslandsgruppen abgleichen. |
| Haushaltstabellen | Abweichende Zahlen von Einpersonenhaushalten in 4.716 Stadtzellen → 0. Absolute Änderungen der 1-km-Kategorien 2.418,15 → 1.453,12 gegenüber reinem Einzelpersonenabgleich. | Gemeinsame Definitionen verbessern die interne Konsistenz. |
| Größe und Alter | Im erweiterten Ausschnitt rechnerischer Fehlbedarf 16.584,21 → 3.272,15 Personen. In der Stadt bleiben 216,81 Personen Mindestfehlbedarf allein aus festen Haushalts- und Einwohnerzahlen in 98 Zellen. | Keine künstliche Obergrenze für 6+. Konflikte erhalten. |
| Gebäude und Wohnungen | Stadtweit Kapazitätsverletzungen 32.582,82 → 9.961,71 Wohnungsanteile. Wohnungen ohne Gebäude desselben Typs 5.423,14 → 6.732,58 und Fehlbetrag nach Größen 2.356,70 → 2.653,82. | Mehrere Kriterien reagieren gegenläufig. Weiter diagnostisch auswerten. |

| Eingriff in der Stadt | Mindestfehlbedarf in Personen | Betroffene Zellen | Absolute Änderung der Größenklassen¹ |
|---|---:|---:|---:|
| Gemeinsame Haushalte | 12.168,48 | 2.948 | 5.299,51 |
| Halbe Alterskorrektur | 7.097,22 | 2.282 | 7.676,22 |
| Volle Alterskorrektur | 2.034,84 | 856 | 15.061,88 |

¹ Die absolute Änderung wird in Haushaltsanteilen gemessen. Eine Verschiebung zwischen zwei Klassen zählt auf beiden Seiten. Die „Alterskorrektur“ ändert die Haushaltstabellen unter festen Altersvorgaben. In der **separaten Drei-Batch-Eingabeprüfung** sanken die Widersprüche bei Einpersonenhaushalten von 542 auf 0, die Zellen mit mindestens einer fehlenden Person von 928 auf 342 und der rechnerische Fehlbedarf von 4.318 auf 1.238 Personen. Der in Abschnitt 2 gemessene Solver-Versuch hat nur die Größenprofile ohne Alterskorrektur ausgetauscht.

<a id="entscheidung"></a>

## 5. Entscheidung und nächste Schritte

### Der aktuelle Arbeitsstand

- **Weiterverwenden.** Die CleanCensus-Harmonisierung per IPF, die Prüfung vor und nach der Übergabe sowie die getrennte Behandlung von Ober- und Unterkategorien. Die Korrektur des Geburtslands ist im Pilot geprüft. Sie erklärt keinen Rückgang des PopSim-Fehlers, da dieses Merkmal dort keine Vorgabe ist.
- **Als Nächstes vergleichen.** Bisherige Einzelrundung und `fractional` mit denselben Haushalten, denselben aktiven Controls und denselben Startwerten. `extended` ist der zusätzliche Kandidat, falls die räumliche Verteilung der Haushaltsgrößen besonders wichtig ist.
- **Vorerst als Diagnose nutzen.** Gemeinsame Haushaltstabellen, weitergehende Altersanpassung und gekoppelte Gebäude- und Wohnungstabellen. Der zusätzliche PopSim-Test prüfte nur die aus den gemeinsamen Haushaltstabellen gewonnenen Größenprofile. Für die komplette kombinierte Pilotdatei gibt es keinen gleichartigen Nachweis.
- **Offen lassen.** Den Umgang mit Zellen, die Einwohner ohne Privathaushalte enthalten. Ein erzwungener Ausgleich kann Wohnorte verschieben. Weder aus einer Quelllücke noch aus dem Verhältnis von Haushalten und Einwohnern folgt, wie viele Menschen zu einer Gemeinschaftsunterkunft gehören.

### So funktioniert die empfohlene Übergabe

1. **Referenz sichern.** Den vorbereiteten Zensus vor Verschiebungen und Einzelrundung separat halten. In der archivierten Rekonstruktion heißt er `prepared.parquet`. Die umverteilten Arbeitsdaten heißen `moved.parquet`. Die 39 Felder aus Haushaltszahl, sechs Größenklassen, 22 Alters- und Geschlechtsklassen und zehn Erwerbstätigenzielen ließen sich in der ursprünglichen Aufbereitung exakt reproduzieren.
2. **Größen je Zelle skalieren.** Die sechs Größenwerte mit dem Verhältnis aus ganzer Haushaltsvorgabe und Summe der sechs Ausgangswerte multiplizieren. Bei null Zielhaushalten erhalten alle Größenklassen null. Bei positiver Zielzahl und fehlender Ausgangsverteilung bricht der Versuch mit einer Fehlermeldung ab.
3. **Personenmerkmale je Kilometerquadrat skalieren.** Jede der 32 Alters- und Erwerbsspalten proportional zu ihren Arbeitswerten auf die bisherige 1-km-Summe bringen. Eine positive Zielsumme ohne Ausgangsbestand ist ein Fehler. Die 1-km-Größenprofile aus den Zellen neu summieren. Vorhandene Nullen bleiben beim Skalieren null.
4. **Übergabe prüfen.** Jede ID und jede Zuordnung von 100 m zu 1 km prüfen. Endliche, nichtnegative Werte verlangen. Summe der sechs Größen gegen die ganze Haushaltszahl und die 32 Spaltensummen gegen die Kilometerziele mit absoluter Toleranz `1e-6` prüfen. Die übrigen 100-m-Felder, die aktiven 1-km-Vorgaben, Kreisziele, MiD-Spender, Gewichte, Zuordnungstabellen und Solver-Einstellungen unverändert lassen.
5. **Ausgabe auswerten.** Die tatsächlich ausgewählten Haushalte in `final_expanded_household_ids.csv` mit ihren Mitgliedern auszählen. Zellen ohne zugewiesene Haushalte als Nullzeilen einbeziehen. Die 38 ursprünglichen und die 44 bisherigen Vorgaben getrennt bewerten. Über Batches die absoluten Fehler und Zielzahlen addieren und erst dann dividieren.

### Welche Teilrechnungen für Braunschweig fehlen

Der Abgleich der lokalen Dateien unter `data/outputs/joint-pilot/` über `input/cells.parquet` und `input/mid.parquet` anhand von `GITTER_ID_100m` ergibt für den Gebietsschlüssel `RegionalSchlüssel_ARS` mit Präfix `03101` genau **5.132 Stadtzellen**. Diese liegen in `batch_020` bis `batch_038`. Nur `batch_021` ist bereits im Dezember-Vergleich mit `fractional` enthalten. Die 193 darin erfassten Stadtzellen decken **3,76 %** der Stadtzellen ab. Der gemeinsame Fehler von 30,60 % gilt für **alle 2.210 Testzellen** der drei Batches.

Für den Stadtvergleich die **19 vollständigen Batches** als Recheneinheiten erhalten und erst bei der Auswertung auf die Stadt begrenzen. So bleiben die übergeordneten Zielwerte und der Wettbewerb um verfügbare Haushalte vergleichbar. Bei unveränderten Eingaben und Einstellungen können die archivierte Basis und der bereits vorhandene Lauf 021 wiederverwendet werden. Es fehlen dann **18 weitere `fractional`-Teilrechnungen**. Die beiden anderen Pilot-Batches 001 und 043 enthalten keine Stadtzellen. Der reine Kreisfilter ergäbe einen abweichenden Zuschnitt mit 5.139 Zellen.

**Entscheidung nach dem Stadtvergleich.** Die Kernfrage ist, ob der Vorteil bei den 38 ursprünglichen Zielen im gesamten Stadtgebiet erhalten bleibt. Daneben die Einwohnerzahl, Haushaltsgrößen, Altersklassen einschließlich 10–17 Jahre, Erwerbstätigkeit, 1-km-Summen, bisherige 44 Controls, Restkonflikte und Laufzeiten berichten. Prüfen, ob einzelne Gruppen oder Gebiete den Gesamtgewinn tragen. Erst danach über eine Übernahme und einen Test aller 60 Batches entscheiden. Ein solcher Lauf wurde für diese Übergabe nicht gestartet.

<a id="quellen"></a>

## 6. Dateien und Reproduktion

| Fundstelle | Wofür sie gebraucht wird |
|---|---|
| [Kurzfassung](CLEANCENSUS_IPF_POPSIM.md) und [Pilotbericht, Abschnitte 3 bis 5](JOINT_PILOT_REPORT.md) | Vergleichstabelle, Abgrenzung des Piloten, Herkunft und Reproduktionsbefehle |
| [Konsistenzprüfung](../cleancensus/consistency.py), [Hierarchien](../cleancensus/hierarchy.py), [Haushalte](../cleancensus/households.py), [Gebäude](../cleancensus/buildings.py) | Getrennte Prüfungen und Korrekturen der CleanCensus-Eingabedaten |
| [Extraktion](../tools/bs_extract.py), [Pilot](../tools/joint_pilot.py), [PopSim-Zusatztest](../tools/bs_replay.py) | Auswahl von Stadt und Vergleichszellen, Harmonisierung und Wiederbewertung der archivierten Ergebnisse |
| Versuchsprotokoll der Größenklassen (`eqasim-bs/docs/runs/popsim-cell-controls-2026-12-21.yml`) und Ergebnisse (`eqasim-bs/docs/runs/artifacts/popsim-cell-controls-2026-12-21/fit_pooled.csv`) | Ausgangslauf, Minimal, Tausch, gemeinsame Rundung und Größen-IPF |
| Versuchsprotokoll der 38 Ziele (`eqasim-bs/docs/runs/popsim-joint-controls-2026-12-21.yml`) und Ergebnisse nach Batch (`eqasim-bs/docs/runs/artifacts/popsim-joint-controls-2026-12-21/fit_by_batch.csv`) | Fünfervergleich, eingefrorene Einstellungen, Startwerte und vollständige Ausführungsanleitung |
| Rekonstruktion (`eqasim-bs/docs/runs/artifacts/popsim-joint-controls-2026-12-21/recover.py`), Varianten (`eqasim-bs/docs/runs/artifacts/popsim-joint-controls-2026-12-21/variants.py`), Prüfung der Eingaben (`eqasim-bs/docs/runs/artifacts/popsim-joint-controls-2026-12-21/audit_inputs.py`), Auswertung (`eqasim-bs/docs/runs/artifacts/popsim-joint-controls-2026-12-21/assess.py`) | Referenz und Arbeitsdaten wiederherstellen, geänderte Vorgaben erstellen und bewerten |
| Einzelne Controls (`eqasim-bs/docs/runs/artifacts/popsim-joint-controls-2026-12-21/fit_by_control.csv`), Konflikte (`eqasim-bs/docs/runs/artifacts/popsim-joint-controls-2026-12-21/inputs.csv`), Solverstatus (`eqasim-bs/docs/runs/artifacts/popsim-joint-controls-2026-12-21/status.csv`), Altersgruppen (`eqasim-bs/docs/runs/artifacts/popsim-joint-controls-2026-12-21/child_ages.csv`) | Detailprüfung der Ergebnisse im Anhang und in Abschnitt 2 |
| [Ergebnisse des CleanCensus-Zusatztests](results/braunschweig/replay_metrics.csv) | 90 Datensätze aus drei Varianten, drei Batches, zwei Ebenen und fünf Kennzahlen |

**Datenstand und Verfügbarkeit.** Der CleanCensus-Pilot entstand auf `codex/joint-harmonization-bs`, geprüfter Stand `c945d61`. Das archivierte PopSim-Szenario verwendete eqasim-bs `171d00ba40e2ee86aeda840e8d81bb9f71512021`. Die zwei Dezember-Versuchsprotokolle und ihre Auswertungsdateien liegen im separaten lokalen eqasim-bs-Worktree `codex/popsim-cell-controls`. Beim Erstellen der Übergabe waren diese Versuchsdateien dort noch nicht versioniert. Die lokalen CleanCensus-Ergebnisse unter `data/outputs/joint-pilot/` sind von Git ausgenommen. Ein frischer Checkout enthält diese Daten nicht automatisch. Die aggregierte Datei `docs/results/braunschweig/replay_metrics.csv` ist für die Nachrechnung enthalten.

### Archivierte Pfade auf dem Projektserver

- Vorbereitete Raster liegen unter `~/eqasim-bs/eqasim-data/data/braunschweig/popsim/cells/`. Verwendet wurden `zensus2022_grid_100m_de_prepared.parquet` und `zensus2022_grid_1km_de_binned.parquet`.
- Die archivierten Produktionsordner liegen unter `~/prod100_sumo_20261219/prod-sumo/eqasim-bs/eqasim-data/popsim_work_allfeat_opt/`.
- Der gemeinsame Versuch liegt unter `~/prod100_sumo_20261219/diagnostics-mid-lod2/joint-controls-20261221/`. Der Zusatztest liegt daneben in `cleancensus-pilot-pc0kg7bo/`.

Die Serverpfade stammen aus dem archivierten Lauf und den Skripten. Für die Übergabe wurden die lokal vorliegenden Ergebnisse nachgerechnet. Die aktuelle Verfügbarkeit der Serverordner wurde dabei nicht geprüft.

### Vorhandene Ergebnisse nachrechnen

Für die lokale Schnellprüfung reicht die PowerShell aus dem CleanCensus-Projektordner. Der folgende Befehl liest nur die vorhandene CSV und muss für die drei Varianten auf 100 m die Werte 32,47, 30,60 und 31,10 % ergeben. Die Spalten `abs_error` und `target_sum` enthalten Dezimalpunkte.

```powershell
$rows = Import-Csv -LiteralPath 'docs/results/braunschweig/replay_metrics.csv'
$rows | Where-Object { $_.level -eq '100m' -and $_.metric -eq 'all38_raw' } |
    Group-Object -Property arm | ForEach-Object {
        $errorSum = ($_.Group | ForEach-Object { [double]$_.abs_error } | Measure-Object -Sum).Sum
        $targetSum = ($_.Group | ForEach-Object { [double]$_.target_sum } | Measure-Object -Sum).Sum
        [pscustomobject]@{ Variant = $_.Name; WAPE_pct = [math]::Round(100 * $errorSum / $targetSum, 2) }
    }
```

Eine erneute Bewertung der vorhandenen Haushaltsauswahl auf dem Server ist über `.venv/Scripts/python.exe -m tools.bs_replay --host project-server --score cleancensus-pilot-pc0kg7bo` möglich, sofern lokale Vorstufen und Serverarchiv vorhanden sind. Dieser Aufruf schreibt das lokale Auswertungsprotokoll und die Ergebnis-CSV neu. **Ohne `--score` startet das Skript drei neue PopSim-Rechnungen.** Es ist auf die 2.210 Vergleichszellen und die drei historischen Batches zugeschnitten. Für die ganze Stadt müssen die Gebietsauswahl, die Kontrollaufbereitung und die Prüfsummen entsprechend erweitert werden. Für die regionalen Erwerbstätigenziele wird das vollständige Ausgangsraster benötigt.

**Zeitaufwand im Zusatztest.** Die drei parallelen Rechnungen brauchten 254,1 s, 267,1 s und 281,7 s. Die Zeiten betreffen die einzelnen Solver-Aufrufe. Sie erlauben keine Aussage über einen Geschwindigkeitsvorteil der Varianten im gesamten Ablauf.

<a id="anhang"></a>

## Anhang · Einzelergebnisse für den Abgleich

### A. Ursprüngliche Ziele nach räumlicher Ebene

Fehler in Prozent aus dem Zusatztest. Vor der Berechnung auf 1 km wurden zuerst die realisierten und die unveränderten ursprünglichen Zielwerte jeweils aufsummiert.

| Ebene | Variante | Einwohner | Größen | Alter × Geschlecht | Erwerbstätige | 38 gesamt |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| 100 m | Bisher | 18,073 | 19,624 | 40,341 | 28,448 | 32,474 |
| 100 m | Ungerundet | 17,132 | 17,080 | 38,712 | 26,714 | 30,597 |
| 100 m | Gemeinsame HH-Tabellen | 16,788 | 19,486 | 38,459 | 26,941 | 31,105 |
| 1 km | Bisher | 4,204 | 4,858 | 6,261 | 4,537 | 5,509 |
| 1 km | Ungerundet | 4,162 | 4,782 | 6,261 | 4,501 | 5,483 |
| 1 km | Gemeinsame HH-Tabellen | 4,077 | 4,816 | 6,318 | 4,531 | 5,527 |

### B. Restkonflikte der Arbeitswerte vor PopulationSim

| Variante | Personen ohne HH-Platz¹ | Über sechs Personen je HH² | Absolute Personenlücke³ | Änderung der 1-km-Größen⁴ |
| --- | ---: | ---: | ---: | ---: |
| Bisher | 765,00 | 405,00 | 10.748,00 | 0,00 |
| Größen-IPF | 765,00 | 405,00 | 9.916,45 | 52,00 |
| Ungerundet | 763,54 | 387,05 | 8.699,30 | 161,12 |
| Erweitertes IPF | 763,71 | 387,09 | 8.681,48 | 52,00 |
| Linear | 763,54 | 0,00 | 2.274,79 | 52,00 |

¹ Personenziele in Zellen mit null Haushalten. ² Überschuss über sechs mal Haushaltszahl in Zellen mit Haushalten, passend zum MiD-Bestand im Versuch. ³ Summe der absoluten Differenzen zwischen Personenziel und der aus den Größenklassen berechneten Belegung mit sechs Personen für 6+. ⁴ Absolute Änderung der zusammengefassten Größenklassen in Haushaltsanteilen. Diese Größen beantworten verschiedene Fragen und dürfen nicht addiert werden.

### C. Alle 44 bisherigen 100-m-Controls des Fünfervergleichs

<details>
<summary>Einzelwerte je Kategorie anzeigen</summary>

Für jede Zeile gilt dieselbe alte gerundete PopSim-Vorgabe in allen fünf Varianten. „Soll gesamt“ ist die Summe der Zählwerte für die 2.210 Zellen. Die folgenden Spalten zeigen den Zellfehler in Prozent je Kategorie. F und M entsprechen den Kennungen der Ausgangsdatei. Beispielsweise bedeutet ein identischer Gesamtbestand zweier Kategorien noch keine identische Verteilung auf die Zellen. Diese Tabelle erklärt die 44er-Kennzahl aus Abschnitt 2.2. Für den Zusatztest mit den gemeinsamen Haushaltstabellen liegen nur die separat berechneten Kennzahlen vor.

| 100-m-Vorgabe | Soll gesamt | Bisher | Größen-IPF | Ungerundet | Erweitertes IPF | Linear |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Haushaltsgröße 1 | 10.465 | 10,90 | 11,45 | 9,38 | 9,02 | 10,34 |
| Haushaltsgröße 2 | 8.437 | 9,08 | 9,29 | 6,98 | 7,16 | 7,85 |
| Haushaltsgröße 3 | 3.529 | 17,99 | 22,22 | 19,50 | 18,42 | 18,99 |
| Haushaltsgröße 4 | 2.543 | 25,95 | 31,77 | 30,04 | 28,23 | 29,65 |
| Haushaltsgröße 5 | 813 | 55,23 | 63,71 | 62,85 | 56,83 | 73,31 |
| Haushaltsgröße 6+ | 412 | 57,04 | 67,96 | 68,45 | 64,56 | 80,10 |
| Erwerbstätige F 16–29 | 1.891 | 12,80 | 12,37 | 17,72 | 16,18 | 15,97 |
| Erwerbstätige F 30–39 | 2.267 | 9,35 | 9,26 | 12,53 | 13,94 | 14,56 |
| Erwerbstätige F 40–49 | 2.673 | 8,64 | 6,62 | 10,77 | 10,96 | 10,51 |
| Erwerbstätige F 50–59 | 3.440 | 7,50 | 7,47 | 8,63 | 9,45 | 9,80 |
| Erwerbstätige F 60+ | 1.528 | 12,43 | 14,01 | 17,15 | 17,93 | 20,16 |
| Erwerbstätige M 16–29 | 2.327 | 12,76 | 11,47 | 14,61 | 16,03 | 15,94 |
| Erwerbstätige M 30–39 | 2.850 | 8,35 | 7,44 | 11,37 | 11,79 | 12,49 |
| Erwerbstätige M 40–49 | 3.006 | 7,85 | 7,12 | 9,78 | 9,91 | 9,71 |
| Erwerbstätige M 50–59 | 3.932 | 7,60 | 7,17 | 8,60 | 9,51 | 8,80 |
| Erwerbstätige M 60+ | 1.758 | 11,77 | 11,72 | 16,38 | 17,52 | 18,43 |
| Eigentum | 14.238 | 3,74 | 3,76 | 2,97 | 2,80 | 2,96 |
| Alter F 0–9 | 2.479 | 37,84 | 35,58 | 41,31 | 41,31 | 43,65 |
| Alter F 10–14 | 1.342 | 50,97 | 45,98 | 56,93 | 55,51 | 55,81 |
| Alter F 15–17 | 775 | 63,48 | 66,97 | 76,77 | 75,74 | 87,61 |
| Alter F 18–19 | 578 | 74,57 | 74,39 | 87,54 | 83,04 | 94,81 |
| Alter F 20–29 | 2.586 | 27,96 | 26,72 | 31,67 | 31,59 | 31,83 |
| Alter F 30–39 | 3.061 | 22,38 | 21,66 | 24,08 | 24,14 | 24,53 |
| Alter F 40–49 | 3.396 | 21,76 | 18,79 | 21,14 | 21,38 | 21,44 |
| Alter F 50–59 | 4.477 | 19,72 | 18,87 | 19,32 | 19,81 | 18,87 |
| Alter F 60–69 | 3.891 | 26,34 | 25,42 | 25,98 | 26,34 | 26,75 |
| Alter F 70–79 | 2.805 | 31,23 | 30,84 | 35,08 | 35,19 | 36,83 |
| Alter F 80+ | 2.464 | 40,38 | 40,34 | 45,29 | 45,70 | 46,43 |
| Haushalte insgesamt | 26.203 | 0,00 | 0,00 | 0,00 | 0,00 | 0,00 |
| Alter M 0–9 | 2.753 | 37,38 | 35,89 | 37,67 | 39,38 | 39,38 |
| Alter M 10–14 | 1.492 | 47,86 | 47,59 | 55,63 | 54,02 | 57,37 |
| Alter M 15–17 | 931 | 62,51 | 59,18 | 70,57 | 76,58 | 86,47 |
| Alter M 18–19 | 549 | 82,15 | 91,80 | 93,08 | 95,81 | 100,91 |
| Alter M 20–29 | 3.010 | 25,68 | 24,85 | 28,50 | 28,44 | 27,77 |
| Alter M 30–39 | 3.462 | 18,78 | 17,50 | 20,28 | 20,80 | 20,74 |
| Alter M 40–49 | 3.477 | 17,63 | 17,40 | 17,92 | 18,49 | 17,00 |
| Alter M 50–59 | 4.584 | 16,78 | 16,75 | 16,30 | 17,32 | 16,67 |
| Alter M 60–69 | 3.776 | 24,26 | 23,38 | 24,31 | 24,66 | 26,03 |
| Alter M 70–79 | 2.385 | 31,11 | 29,90 | 37,06 | 36,77 | 39,20 |
| Alter M 80+ | 1.578 | 41,63 | 40,62 | 50,76 | 50,25 | 51,77 |
| Miete | 11.972 | 3,37 | 3,42 | 2,46 | 2,42 | 2,39 |
| Ein-/Zweifamilienhaus | 12.756 | 4,66 | 4,77 | 4,01 | 4,01 | 4,02 |
| Mehrfamilienhaus | 12.062 | 3,35 | 3,42 | 2,71 | 2,81 | 2,71 |
| Sonstige Gebäude | 1.380 | 7,68 | 8,19 | 6,67 | 5,87 | 5,72 |

</details>
