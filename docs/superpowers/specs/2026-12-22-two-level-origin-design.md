# Geburtsland ohne Doppelzählung, Konsistenzbericht im Lauf

**Kurzentwurf · 22.12.2026 · CleanCensus `ba9c4de`**

Der Projektverantwortliche hat am 22.12.2026 zugestimmt, beides auf einem eigenen Branch einzubauen.
Alles, was unten als **Festlegung** markiert ist, hat die umsetzende Sitzung entschieden.

## 1. Worum es geht

**Geburtsland.** Die Zensustabelle hat zwei Ebenen: Deutschland und Ausland, und innerhalb von
Ausland vier Gruppen (EU, sonstiges Europa, sonstige Welt, Sonstige). CleanCensus gleicht alle sechs
Spalten so an, als stünden sie nebeneinander. Im Ausland Geborene zählen dadurch doppelt, und alle
Werte schrumpfen auf die Personenzahl:

| Anteil in Deutschland Geborener | veröffentlicht | in der Zelldatei |
|---|---:|---:|
| Deutschland | 81,2 % | 69,0 % |
| acht Kreise um Braunschweig | 82,2 % | 70,3 % |

Die Tabelle „Staatsangehörigkeit nach Gruppen" ist genauso aufgebaut und hat denselben Fehler. Sie
wird nur mitgerechnet, wenn ein Lauf alle 14 Zusatzthemen anfordert.

**Konsistenzprüfung.** `cleancensus/consistency.py` prüft rund 550 Regeln: Summen je Zelle, Summen
je Kilometerquadrat, Widersprüche zwischen Tabellen. Kein Lauf ruft sie auf. Auf der heutigen
Zelldatei findet sie die Doppelzählung sofort.

## 2. Ziel

- Deutschland und Ausland ergeben die Personenzahl, die vier Gruppen ergeben Ausland, auf 1 km und
  100 m. Die Anteile entsprechen den veröffentlichten.
- Alle anderen Spalten bleiben bitgleich.
- Jeder Lauf mit eingebauter Prüfung schreibt den Konsistenzbericht neben die Zelldatei.
- Beides lässt sich abschalten. Abgeschaltet sind alle Ergebnisse bitgleich zu vorher.

**Nicht-Ziele:** andere Themen neu rechnen, Widersprüche zwischen Tabellen beheben, einzelne Zellen
im Bericht aufführen, vorhandene Zelldateien nachträglich ändern.

**Es wäre ein Fehlschlag, wenn** sich ein anderes Thema ändert oder ein Befund im Bericht einen Lauf
abbricht.

## 3. Wege

| | Weg | Urteil |
|---|---|---|
| A | Vorhandener Rechenkern zweimal: erst Deutschland gegen Ausland, dann die Gruppen innerhalb von Ausland | **gewählt**: gleiche Behandlung fehlender Werte wie bei allen Themen, parallel, wenig Code |
| B | `harmonize_hierarchy` aus dem Pilot in den Lauf hängen | rechnet mit einem Prozess und schreibt je Zelle ein Protokoll, braucht außerdem ungefüllte Rohwerte |
| C | Nur fünf Spalten anpassen und Ausland als Summe der Gruppen bilden | verschenkt Information: Jede veröffentlichte Zahl ist einzeln verändert, die Summe der vier Gruppen schwankt deshalb stärker als die eine Zahl „Ausland". In 72.351 Zellen mit 249.094 im Ausland Geborenen fehlen alle vier Gruppen |

## 4. Festlegungen

- **Schalter** `[harmonize] two_level_topics`, voreingestellt **an**, weil die bisherigen Werte falsch
  sind. `false` rechnet wie bisher.
- **Beide Themen** (Geburtsland, Staatsangehörigkeit nach Gruppen) bekommen denselben Weg.
- Auch Zellen ohne Kilometerquadrat werden in zwei Schritten ergänzt.
- Die eingebaute Prüfung kontrolliert beide Ebenen.
- **Schalter** `[run] consistency_report`, voreingestellt **an**. Der Bericht läuft am Ende der
  eingebauten Prüfung. Seine Befunde zählen nicht als Fehler des Laufs.
- Der Bericht ist eine CSV mit einer Zeile je Regel, ohne Zellkennungen. Die Spalte `guaranteed`
  trennt Regeln, die nach dem Angleichen gelten müssen, von Widersprüchen zwischen getrennt
  veröffentlichten Tabellen. Nur die erste Art erzeugt eine Warnung im Protokoll.
- Verglichen werden 100 m und 1 km, nicht 10 km: Die 10-km-Datei bleibt roh.
- Der Bericht rechnet in Blöcken ganzer Kilometerquadrate. Am Stück belegte die Prüfung bundesweit
  über 45 GB.

## 5. Wie die Korrektur in die Zelldatei kommt

Mit dem nächsten Lauf ab den Rohdaten, denn das Geburtsland entsteht im Schritt `topics8`. Läufe,
die nur Zusatzthemen auf eine fertige Datei rechnen, übernehmen die alten Werte. eqasim-bs liest das
Geburtsland nicht, ein Neubau allein dafür lohnt also nicht.

## 6. Prüfung

- Tests an kleinen Daten: beide Ebenen, Zellen ohne Gruppenangaben, Zellen ohne Kilometerquadrat,
  andere Spalten bitgleich, Schalter aus gleich dem alten Verfahren.
- Bundesweit nur dieses Thema aus der amtlichen Tabelle gerechnet: Anteile vorher und nachher.
- Der Bericht einmal auf der bundesweiten Zelldatei: Laufzeit, Speicher, Inhalt.
