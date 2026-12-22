# Variante D · Umsetzung für Braunschweig auf 100 m

Der Nutzer hat den sechsstufigen Entwurf für D zur Umsetzung ausgewählt. Grundlage sind [der feste Zensusbestand](../specs/2026-12-21-joint-harmonization-design.md) und [der erste Vergleich](../../JOINT_PILOT_REPORT.md). Der Standardlauf bleibt unverändert. Alle Ausgaben liegen im isolierten Versuch.

| Paket | Zuständig | Prüfung |
|---|---|---|
| 1–3 · Harmonisierte Eingabe, IPF, gemeinsame Optimierung | Vorhandene Ergebnisse aus den Sol- und Astra-Sitzungen, Hauptsitzung für den Abgleich | Identische Zell-IDs, Einwohner-, Haushalts- und Altersziele nach dem Lesen. Alle 19 Stadtbatches sind vollständig vorhanden. |
| 4 · Neue MiD-Auswahl | Hauptsitzung, Python und archiviertes PopulationSim auf dem Projektserver | Vorhandene Spender, Quoten und Zufallsstarts. Nur betroffene Eingaben auf 100 m und ihre 1-km-Summen ändern. Erst ein echter Datenausschnitt, dann isolierte und wiederaufnehmbare Teilrechnungen. |
| 5 · Tausch | Hauptsitzung mit bisheriger Tauschregel | Vorher und nachher dieselben Haushalte und Merkmalsbestände je Stadtanteil eines Kilometerquadrats. Keine zusätzlichen Spender. |
| 6 · Personen ohne Haushaltsplätze | Hauptsitzung | Nur bei positivem Einwohnerziel und Haushaltszahl null, mit Alters- und Geschlechtsstruktur, separat gekennzeichnet. Keine Behauptung über konkrete Einrichtungen. Alle Varianten auch mit derselben Ergänzung auswerten. |
| Unabhängige Prüfung | GPT-6.3-Astra, frischer Kontext | Identische Spenderdateien, getrennte Mobilitätsreferenz, Quoten für C und C+ sowie Prüfsummen bei erneuter Auswertung. |

- [x] In `tests/test_variant_d.py` zuerst vertauschte IDs, Nullquoten, unveränderte Nachbarzellen und konsistente 1-km-Summen prüfen. In `tools/variant_d.py` aus `combined` eine separate Arbeitskopie der PopulationSim-Ziele erzeugen. Alle festen Vergleichswerte bleiben im Original erhalten.
- [x] Nur 020 bis 038 vorbereiten und berechnen. Abbruch und Wiederaufnahme mit eindeutigem Versuchsverzeichnis, Prüfung von Eingabeversion und Ergebnisdateien. Fehlende oder überzählige Haushalte je Zelle explizit behandeln.
- [x] Die Zuteilung ganzer MiD-Haushalte auf dem Quellrechner erhalten. Auf 100 m und 1 km prüfen, lokale Ergebnisse nur aggregiert. Auch den Stand vor dem Tausch erfassen.
- [x] Separaten Personenbestand ganzzahlig runden und prüfen. Verdopplung von Personen, zusätzliche Privathaushalte und unberücksichtigte Zellen verhindern.
- [x] A, B, C, C+ und D mit demselben Maßstab auf 5.132 Zellen bewerten. Einwohnerfehler zuerst, dann Alter und Geschlecht, Größen, Seniorenstatus, Gebäude, Stadtbilanz, Extremfälle und Mobilitätskontrollen soweit vergleichbar. Die 38 Merkmale der drei früheren Batches sind kein Stadtvergleich.
- [x] Mit `python -m pytest -q tests/test_variant_d.py`, den bestehenden Pilottests, Abgleich der früheren Ergebnisse, erneutem Einlesen und `git diff --check` abschließen. Bericht in `docs/VARIANT_D_BRAUNSCHWEIG.md`.

## Prüfergebnis und ergänzender Versuch

[Ergebnisbericht mit allen Varianten](../../VARIANT_D_BRAUNSCHWEIG.md) · Die 19 Teilrechnungen sind abgeschlossen. Alle 136.610 vorgesehenen Haushalte sind genau ihren Plätzen zugeordnet. Die früheren Ergebnisse sind innerhalb der Vergleichstoleranz reproduziert. Der Zusatzversuch mit geschützter Erwerbstätigkeit verwendet die unveränderten Auswahlen von B und D. Er wurde nach der Verschlechterung des lokalen Erwerbstätigenfehlers beim freien Tausch ergänzt und ist getrennt ausgewiesen. Dafür wird in `tools/synpop_pilot.py` die Paarbildung optional auf gleiche Erwerbstätigkeitsprofile beschränkt. `tools/variant_d_evaluate.py` wertet beide Varianten aus. Die Tests stehen in `tests/test_variant_d_evaluate.py`.
