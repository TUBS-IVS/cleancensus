# G und H · Haushaltsgrößen in Braunschweig auf 100 m

Der in der Unterhaltung ausgewählte Entwurf setzt auf [F](../../VARIANT_F_BRAUNSCHWEIG.md) auf. G kombiniert ein ganzzahliges lineares Modell je Zelle (MILP) mit der Neuzuordnung ganzer Haushalte durch OR-Tools CP-SAT. H lernt aus den Optimierungsgewinnen von G, welche Zellpaare sich lohnen. Eine neue Bevölkerungsauswahl würde den Vergleich mit F vermischen.

**Rahmen.** MiD und SynPop-DE separat, identische F-Instanzen je Quelle und Startwert. Die Einwohner und Haushalte je Zelle, die zehn bzw. acht Erwerbsgruppen und die Häufigkeiten der Erwerbstätigenzahlen je Haushalt bleiben fest. Innerhalb eines Kilometerquadrats dürfen gleichzeitig viele ganze Haushalte zwischen zwei Zellen wechseln. Die Alters- und Geschlechtsfehler sowie die Größenfehler dürfen je bearbeitetem Paar in Summe gegenüber F nicht steigen. Die 3.126 separat modellierten Personen und alle Kilometerbilanzen bleiben erhalten. Unveränderte Referenz, keine Produktionseingriffe. 12–14 % Größenfehler sind ein Ziel, keine zugesicherte Eigenschaft.

**Vergleich.** Gleiche Paarzahl pro Kilometerquadrat, identische Solvergrenzen pro Paar. Disjunkte Paare ermöglichen das Wiederverwenden identischer Lösungen. Für H bleiben die Ergebnisdaten des jeweiligen Testgebiets beim Training vollständig außen vor. Auswahl nach vorhergesagter Verbesserung gegenüber F. Die Auswertung weist Trainingsaufwand, überlappende Aufträge und tatsächlich erreichte Gewinne getrennt aus. Die Hauptsitzung übernimmt die Umsetzung. Eine frische Astra-Sitzung prüft die fachlichen Risiken.

- [x] In `tests/test_variant_gh.py` zuerst offene Größenklasse, feste Personenzahl, Erwerbsuntergrenzen und leere Zellen testen. In `tools/variant_gh.py` das Zellmodell und überprüfbare Untergrenzen implementieren.
- [x] CP-SAT mit mehreren Haushalten, ganzen Instanzen, Ausschluss unzulässiger Alters- und Erwerbsverschiebungen sowie Rückfall auf F bei fehlender Verbesserung testen. Auswahl von G und räumlich getrenntes Training von H einschließlich Budgetgleichheit prüfen.
- [x] In `tools/variant_gh_pilot.py` den F-Bestand erneut aus Zuordnungen aufbauen, feste Merkmale und Rücklesen prüfen, MiD-IDs auf dem Server belassen. Zuerst eine Teilmenge, danach A–H für die Stadt und drei Startwerte auswerten.
- [x] Pilottests, unabhängiger Review, erneute Auswertung des Zwischenspeichers, `git diff --check` und [Bericht](../../VARIANT_GH_BRAUNSCHWEIG.md).

## Abschluss

Sechs Quell- und Startwertkombinationen wurden mit beiden Varianten gerechnet und geprüft. In der Stichprobe wirkte sich die Auswahl der Zellpaare stärker aus als ein größeres Solverlimit. G berücksichtigt daher zusätzlich passende Größenwechsel im Vorfeld. Die Vorverarbeitung des MILP-Solvers ist nach einem reproduzierten Fehloptimum deaktiviert. Alle Zellziele wurden korrigiert und unabhängig gegengeprüft. Die erneute Auswertung verifiziert die Eingaben, das Budget, die Solverstatus, die Unabhängigkeit der Testgruppen und die Übereinstimmung der Vergleichswerte. 130 Pilottests bestanden. Details und Grenzen stehen im Bericht.
