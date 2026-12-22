# Variante E · Hierarchisches IPU für Braunschweig

**Auftrag** · Den angenommenen Entwurf für MiD und SynPop-DE mit dem [bisherigen Pilot](../../VARIANT_D_BRAUNSCHWEIG.md) auf denselben 5.132 Zellen vergleichen. Ein Durchlauf mit dem bisherigen Startwert 1234 ist der direkte Vergleich. Die produktive Konfiguration bleibt unverändert.

**Eingabe und Entscheidungen.** Die ursprünglichen CleanCensus-Ziele aus dem Stadtvergleich werden als gemeinsame Ziele verwendet. D liefert die Haushaltsplätze und den Schutz der Erwerbstätigkeit. 3.126 separat modellierte Personen bleiben unverändert. Damit sind 249.694 Personen in 136.610 Privathaushalten anzustreben. Es gibt keinen erneuten PopulationSim-Lauf. Die Stadtzuordnung nutzt nur Zellen mit Haushaltsplätzen und setzt die vollständige Zellmenge für die Auswertung wieder ein.

| Tätigkeit | Ausführung | Nachweis |
|---|---|---|
| Entwurf, Algorithmen, Tests und Vergleich | Hauptsitzung | Python und NumPy lokal und auf dem Projektserver, keine Modellaufrufe je Zelle |
| Übernahme der Vorarbeiten | Vorliegende Sol- und Astra-Ergebnisse | Originalkontrollen, Auswertungsregeln, Referenzzuordnungen und Schutz aus dem vorherigen Pilot |
| Unabhängige fachliche Prüfung | GPT-6.3-Astra mit frischem Kontext | Trennung der Datenquellen, Hierarchie, Ganzzahligkeit und Vergleichbarkeit |

- [x] In `tests/test_variant_e.py` zuerst den Schutz fester Erwerbsprofile, fehlende Unterstützung, Zielkonflikte und die 20 gekreuzten Klassen prüfen. In `tools/variant_e.py` die iterative Aktualisierung der Haushaltsgewichte und die ganzzahlige Stadtauswahl implementieren.
- [x] Ganze Haushalte stufenweise in 1-km-Gebiete und dann 100-m-Zellen einpassen. Für jede Stufe die bereits gewählte Bevölkerung und die Zahl der Plätze je Erwerbsprofil erhalten. Der letzte Tausch darf die Erwerbstätigenzahlen der jeweiligen Quelle je Zelle nicht ändern.
- [x] In `tools/variant_e_pilot.py` die Quelle anbinden. Für MiD die D-Profile und die identischen Spenderdateien auf dem Projektserver verwenden. Für SynPop-DE die Zahl der Erwerbstätigen pro Haushalt aus den D-Häufigkeiten vorgeben und die gröberen Beschäftigungsgruppen getrennt ausweisen. Keine Übertragung von MiD-Spender-IDs.
- [x] Zuerst ein vollständiges Braunschweiger Kilometerquadrat, dann beide Stadtläufe und erneutes Einlesen. Berichte mit und ohne getrennt modellierte Personen. Alte Kennzahlen prüfen, absolute Stadtbilanz und Fehler auf 1 km und 100 m, Erwerbstätigkeit, Haushaltstypen, Extremwerte und Wiederverwendung dokumentieren.
- [x] Pilottests, `git diff --check` und unabhängige Prüfung. Ergebnisse unter `data/outputs/joint-pilot/variant-e/` und [Bericht](../../VARIANT_E_BRAUNSCHWEIG.md).

## Abschluss

Der Pilot wurde mit dem Hauptstartwert 1234 und zusätzlich 1235 und 1236 je Quelle durchgeführt. Alle sechs Ergebnisse wurden erneut eingelesen und einschließlich der Vergleichsmetriken geprüft. Die 106 gezielten Tests umfassen 14 neue Fälle für E. Der unabhängige Review hat vier Punkte benannt. Die Umsetzung protokolliert jetzt die Änderung der IPU-Zielwerte, verifiziert beide Spenderdateien über alle 19 Teilrechnungen, prüft die gespeicherten D-Häufigkeiten und erlaubt direkte Größenwechsel über fehlende Zwischenklassen hinweg. Die lokale Gewichtung bleibt eine Näherung. Die erste Fassung und der Einfluss der Anpassungen sind im Bericht dokumentiert.
