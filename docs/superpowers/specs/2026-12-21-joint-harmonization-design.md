# Gemeinsame Harmonisierung in CleanCensus

**Pilot Braunschweig · 21.12.2026 · Ausgangsstand `fc19c6d`**

Im ersten Pilot bleiben je 100-m-Zelle die Einwohnerzahl, die bereits harmonisierte Haushaltszahl
aus der Größentabelle und die Altersverteilung unverändert. Wir lassen auch die Aufteilung nach
Geschlecht unangetastet. Wir passen die Haushaltsstruktur an und weisen verbleibende Konflikte aus.
So lässt sich der Effekt der Haushaltskorrektur isolieren. Alle Werte bleiben anteilig.
Die Auswahl ganzer Haushalte bleibt Aufgabe von PopulationSim.

## Was zuerst zu korrigieren ist

Zwei veröffentlichte 10-km-Zeilen ergeben bereits vor der Harmonisierung exakt die richtigen Summen.
Ein Aufruf von `normalize_parent_categories_for_specs` mit den heutigen Spezifikationen ergibt dagegen
folgende Werte für die jeweilige Deutschland-Kategorie.

| Tabelle und Gitter-ID | Insgesamt | Deutschland roh | Ausland und Sonstige | Vier Untergruppen | Deutschland nach heutiger Normalisierung |
|---|---:|---:|---:|---|---:|
| Geburtsland · `CRS3035RES10000mN2740000E4300000` | 11.063 | 9.745 | 1.318 | 607 + 341 + 333 + 37 | 8.707,61 |
| Staatsangehörigkeit, Gruppen · `CRS3035RES10000mN2730000E4130000` | 8.923 | 7.530 | 1.393 | 616 + 483 + 277 + 17 | 6.513,20 |

Quelle sind die 10-km-CSV und Datensatzbeschreibungen der Destatis-Archive
`Zensus2022_Geburtsland_Gruppen_in_Gitterzellen.zip` und
`Zensus2022_Staatsangehoerigkeit_Gruppen_in_Gitterzellen.zip`. Siehe auch die
[amtliche Geburtslandtabelle 1000A-1014](https://ergebnisse.zensus2022.de/datenbank/online/statistic/1000A/table/1000A-1014/).
Der Defekt liegt in der Liste der gemeinsam normierten Kategorien. Weitere IPF-Iterationen können
ihn nicht beheben. Die zweite Tabelle ist nur bei entsprechend gewähltem Zusatzthema aktiv.

**Korrektur.** Zuerst Deutschland und Ausland/Sonstige auf die Gesamtzahl abstimmen, dann die vier
Untergruppen auf die angepasste Auslandssumme. Das gilt auf allen drei Ebenen und für Zellen ohne
zugeordnete übergeordnete Zelle. Im Ergebnis bleiben alle Spalten erhalten. Das Audit prüft die beiden Identitäten
getrennt. Eine fehlende Aufteilung darf eine positive Auslandssumme nicht löschen.

## Welche Verfahren wir vergleichen

| Verfahren | Nutzen | Grenze und Entscheidung |
|---|---|---|
| Bestehendes IPF mit korrekten Hierarchien | Schnell für passende Zeilen- und Spaltensummen. Gemeinsame Größen wie Singles lassen sich einmal berechnen und in mehreren Tabellen fixieren. | Günstiger Vergleichsfall. Unvereinbare Ränder und Altersgrenzen brauchen zusätzliche Regeln. |
| IPF plus lokales lineares Programm (LP) | Hält Identitäten exakt ein, begrenzt Größen und misst, welche Ziele um wie viel verfehlt werden. | Empfehlung für Konfliktgruppen. Absolute Abweichungen können sich auf einzelne Zellen konzentrieren. Größte Korrektur und räumliche Verteilung prüfen. |
| Quadratische Optimierung oder lernende Startwerte | Quadratische Kosten verteilen starke Korrekturen breiter. Ein Random Forest könnte aus unabhängigen Gebäudedaten lokale Anteile schätzen. | Nur gezielt weiterverfolgen, wenn Ausreißer bzw. fehlende lokale Information empirisch das Problem sind. Beide brauchen weiter die Konsistenzregeln. |

Das entspricht dem Grundprinzip der [Abstimmung amtlicher Tabellen bei CBS](https://www.cbs.nl/en-gb/background/2025/04/pushing-the-boundaries-for-automated-data-reconciliation-in-official-statistics).
[Studien zur räumlichen Verteilung mit Zusatzdaten](https://www.nature.com/articles/s41598-022-24495-w)
motivieren den letzten Versuch. Ein Vorteil für Haushaltsmerkmale in Braunschweig ist damit offen.
Ein ganzzahliges Modell würde die Rundung vorziehen. Es entfällt im Pilot.

## Gemeinsames Haushaltsmodell

**Exakt innerhalb derselben Haushaltsdefinition.** Die vier Tabellen Haushaltsgröße, Lebensform,
Familientyp und Seniorenstatus summieren sich je Zelle zur selben Haushaltszahl. Singles und
Mehrpersonenhaushalte ohne Kernfamilie stimmen in den jeweils einschlägigen Tabellen überein.
Paare sind in beiden Aufteilungen in Summe gleich, ebenso Alleinerziehende. Paare mit Kindern
brauchen mindestens drei Personen. Kinder dieser Statistik können volljährig sein.

**Brücke zur Altersstruktur.** Pro Zelle genügt eine interne Tabelle aus sechs Größenklassen
und drei Seniorenstatus. Ein Einpersonenhaushalt mit gemischtem Status ist ausgeschlossen.
Jeder gemischte Haushalt braucht mindestens eine Person unter 65 und eine ab 65. Bei Haushalten
mit nur einer der beiden Altersgruppen zählt die ganze Mindestgröße in dieser Gruppe. Für
`6+` ist sechs eine Untergrenze. Die Zuordnung ist eine mögliche Belegung der Ränder, keine
beobachtete gemeinsame Verteilung. Sie wird nicht als Mikrodaten veröffentlicht.

**Abweichungen zwischen Grundgesamtheiten.** In Privathaushalten zählen Nebenwohnsitze mit,
Gemeinschaftsunterkünfte sind ausgeschlossen. Darum sind weder eine Gleichheit mit der
Einwohnerzahl noch eine starre Obergrenze durch diese Zahl allgemein gerechtfertigt.
Siehe [Zensus 2022, Definitionen S. 30–31](https://www.zensus2022.bayern.de/Daten/09564.pdf#page=30).
Das Modell bewertet den fehlenden Spielraum in beiden Altersgruppen als weiche Abweichung.
Ein positiver Rest ist kein Nachweis einer Gemeinschaftsunterkunft.

**Kleinster aussagekräftiger Versuch.** Zwei Zellen im gleichen Quadrat haben je zwei Haushalte.
A hat drei Einwohner und zwei Zweierhaushalte, B vier Einwohner und einen Einer- und einen
Zweierhaushalt. Tauscht man einen Zweier gegen einen Einer, passen beide Zellen bei unveränderten
Gebietssummen. Hat A dagegen nur einen Einwohner, bleiben bei zwei Haushalten mindestens
eine Person Differenz. Der Bericht muss diese Grenze zeigen. Keine Person wird verschoben.

## Räumliche Abstimmung und Gebäude

- Nur vollständige Gruppen von 100-m-Zellen je 1 km lösen. Bei widersprüchlichen Kategoriesummen
  auf 1 km zunächst die kleinste nötige Abweichung bestimmen. Der Abstand zur ursprünglichen
  Vorgabe bleibt je Kategorie sichtbar. Die neuen 1-km-Summen sind die Summe der Kinder.
  Abweichungen gegenüber 10 km nur für vollständige 10-km-Gruppen bewerten.
- Gebäude nach Größe und Wohnungen nach Gebäudetyp gemeinsam prüfen. Die Klassen 1, 2, 3–6,
  7–12 und 13+ liefern Kapazitätshinweise. Die offene Klasse hat keine willkürliche Obergrenze.
  „Anderer Gebäudetyp“ bleibt separat. Die gemeinsame Optimierung passt die Aufteilungen
  der Gebäude und Wohnungen an. Hinweise zwischen Grundgesamtheiten sind weich.
  Wohnungsbestände A und B, Haushalte und Gebäude behalten jeweils ihre eigenen Summen.
- Alle 22 Kategorietabellen bekommen einen Prüfstatus. Die Kataloge enthalten acht Basisthemen
  und 14 Zusatzthemen, davon neun im Profil `config_tier1_2.toml`. Der konkrete Dateiinhalt entscheidet,
  welche Themen tatsächlich harmonisiert wurden. Abgeleitete Werte, Alter und Geschlecht separat
  nachprüfen. Fehlende Werte, veröffentlichte Nullen und Geheimhaltungszeichen soweit erkennbar trennen.

## Entscheidungsmaßstab

Zuerst eine vollständige 1-km-Gruppe, dann die Braunschweiger Stichprobe. Eingabestand,
Gebiet, Bezugswerte und Zufallszahlen je Vergleich fixieren. Harte Regeln müssen nach erneutem
Einlesen gelten. Abweichungen von publizierten Werten, veränderte Gebietssummen, neu belegte
Kategorien, Extremfälle, Rechenzeit und Speicher getrennt berichten. Ein Rückgang der
Widersprüche allein belegt keine höhere Genauigkeit.

Für den nachgelagerten Test nur die vorhandenen Teilrechnungen `001`, `021`, `043` nutzen.
Die bisherige lineare Variante in eqasim-bs durfte Altersziele verändern und hatte eine
Obergrenze von sechs Personen aus der Spenderstichprobe. Sie testete ein anderes Modell.
Primär zählt die Einwohnerabweichung der erzeugten Bevölkerung pro 100 m. Die 38 gemeinsamen
Zielgrößen und 1-km-Ergebnisse schützen vor Verschlechterungen an anderer Stelle.
Bei Zielkonflikten Ergebnisse nebeneinander vorlegen. Weder Produktionsumstellung noch
Deutschlandlauf oder PopulationSim-Full-Run sind Teil des Piloten.
