# Variante F · Gemeinsame Optimierung von Haushaltsgrößen und Altersstruktur

**Entwurf.** Der Auftrag knüpft an den [E-Vergleich](../../VARIANT_E_BRAUNSCHWEIG.md) an. Bei beiden Quellen passen die Stadtsummen bereits gut. Daher verwendet F die bestehenden Haushaltsinstanzen von E je Startwert. Eine neue Ziehung würde die Effekte von Auswahl und Verteilung vermischen. Der Vergleich gilt für Braunschweig auf 100 m, Startwert 1234 und zwei Sensitivitätsläufe mit 1235 und 1236.

**Verfahren.** Innerhalb jedes Kilometerquadrats tauscht F ganze Haushalte und Paare gleich großer Gesamtbelegung. Über Kilometergrenzen dürfen einzelne Haushalte bei übereinstimmenden Erwerbsprofilen und bei MiD gleichen Pkw- und Fahrradklassen tauschen. Dabei gehen die Fehler der 100-m-Zellen und ihrer Kilometerquadrate in die Entscheidung ein. Ein Vorteil bei Haushaltsgrößen darf die stadtweit summierten absoluten Fehler der Einwohner und der 20 gekreuzten Gruppen auf beiden Ebenen gegenüber E nicht vergrößern. Die ursprünglichen Zensusziele, die Erwerbstätigenzahlen der jeweiligen Quelle, die Haushaltsplätze je Zelle und die getrennten 3.126 Personen bleiben erhalten. Lokale Restkonflikte werden ausgewiesen.

**Durchführung.** Die Hauptsitzung übernimmt Implementierung und Auswertung mit den bestehenden Python-Umgebungen und NumPy. Eine frische Astra-Sitzung prüft die fachlichen Risiken wie bei E. MiD-IDs bleiben auf dem Projektserver. Keine Änderung der Produktionskonfiguration.

**Einwohnerschutz.** Die Rechnung mit alleiniger Kontrolle der Fehlersummen bleibt als Sensitivitätslauf mit Startwert 1234 erhalten. In der Hauptvariante darf der absolute Einwohnerfehler gegenüber E zusätzlich in keiner einzelnen 100-m-Zelle steigen. Die Zensusziele bleiben in beiden Rechnungen unverändert.

- [x] In `tests/test_variant_f.py` zuerst den Tausch 1+3 gegen 2+2, ungleiche Erwerbsprofile, Fahrzeugschutz, die gemeinsame Bewertung und den Erhalt aller Instanzen prüfen. In `tools/variant_f.py` die passenden Tauschgruppen und die Fehlerprüfung implementieren. `python -m pytest -q tests/test_variant_f.py` muss die Fälle bestätigen.
- [x] In `tools/variant_f_pilot.py` die Zuordnungen beider Quellen gegen E nachrechnen. Fehlerhafte Eingaben und geänderte Zellmengen abweisen. Nach jedem Lauf gespeicherte Zuordnungen erneut einlesen und mit den Zellwerten abgleichen.
- [x] Erst das größte bewohnte Kilometerquadrat, dann die beiden Stadtläufe und die zwei weiteren Startwerte prüfen. Die archivierten Verfahren A bis E auf denselben Zielen mit und ohne die Ergänzung vergleichen. Die Fehler je Ebene, Mobilität, Extremwerte und Laufzeiten im [Bericht](../../VARIANT_F_BRAUNSCHWEIG.md) festhalten.
- [x] Unabhängigen Review auswerten, Pilottests, erneute Auswertung und `git diff --check` abschließen.

## Abschluss

Der Hauptvergleich umfasst beide Quellen mit drei Startwerten. Hinzu kommt der Vergleich mit gelockertem Einwohnerschutz bei Startwert 1234. Der Entwicklungsversuch mit Zufallspaaren motivierte die gezielte Suche nach Paaren mit passenden Größen, Erwerbsprofilen und gleicher Personensumme. Alle acht Ergebnisse wurden erneut eingelesen und die Kennzahlen reproduziert. Der unabhängige Astra-Review führte zu Prüfungen gegen veränderte Zuordnungen, fehlende Vergleichswerte und unbewohnte Testzellen. 119 gezielte Tests bestanden.
