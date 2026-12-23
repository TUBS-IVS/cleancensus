# CleanCensus · Braunschweig auf 100 m · 21.12.2026

**Für PopulationSim schnitt die weitgehend ungerundete Übergabe am besten ab.** Der Fehler gegenüber 38 Zensuszielen sank von 32,47 auf 30,60 %. **Repeat** erreichte im Stadtversuch 13,72 % mit neu zusammengesetzten Haushalten und einem anderen Maßstab. Beide Vergleiche messen die Anpassung an Vorgaben. Reale Wohnorte und Familienbeziehungen bleiben ungeprüft.

## 1 · Warum die Zahlen nicht zusammenpassen

Im regionalen Lauf passten in 19.885 von 43.598 Zellen die Größenklassen nicht zur Haushaltszahl. In einer Stadtzelle standen 545 Einwohner acht Haushaltsplätzen gegenüber. Selbst die größten verfügbaren MiD-Haushalte hätten zusammen nur 48 Personen ergeben.

- **Wohnorte.** Einwohner und Privathaushalte können unterschiedliche Personenkreise erfassen. Für rund 8.224 Personen fehlte die räumliche Zuordnung. Ein Haushalt je freiem Gebäude half bei 6,2 % der Fälle, Umverteilung innerhalb der Gemeinde mit Ersatzpunkten bei 95,2 %. Mit dem ursprünglichen 1-km-Fehler als Obergrenze waren es 98,1 %. Adressen bleiben teils offen.
- **Gebäudetypen.** Mit ALKIS und LoD2-Höhen erkannte das Modell weitere Mehrfamilienhäuser (Typübereinstimmung 87,62 → 88,26 %). Vom restlichen umzuverteilenden Wohnungsgewicht entfielen 55,0 % auf Rohdatenkonflikte, 44,4 % auf erst nach Harmonisierung sichtbare Konflikte und 0,6 % auf Rundung.
- **Getrennte Tabellen.** CleanCensus gleicht die Summen jeder Tabelle schrittweise über 10 km, 1 km und 100 m ab (IPF). Zwischen Tabellen stiegen Widersprüche bei Einpersonenhaushalten regional von 1.823 auf 11.413 Zellen, bei Paaren sanken sie von 24.799 auf 7.909. Gezählt wurde ab einem Haushalt Differenz.

## 2 · Was CleanCensus korrigieren konnte

Der [Pilot](JOINT_PILOT_REPORT.md) prüfte 22 Themen in 7.206 Zellen, unterschied Null, Geheimhaltung und fehlende Daten und hielt Einwohnerzahl, Haushaltszahl, Alter und Geschlecht je Zelle als Ziele fest.

| Eingriff | Ergebnis in der Stadt |
|---|---|
| Geburtsland zweistufig abgleichen | Doppelzählung von „Ausland“ und Untergruppen behoben. Beide Summenregeln ohne Verstöße (vorher 4.783 bzw. 4.877 Zellen). Kein aktives PopulationSim-Ziel. |
| Singles vereinheitlichen, dann vier Haushaltstabellen gemeinsam anpassen | Widersprüche bei Singles in 4.716 Zellen → 0. Ohne, mit halber und mit voller Anpassung an die Altersstruktur fehlten zur Mindestbelegung 12.168, 7.097 und 2.035 Personen. Dafür verschoben sich die Größenklassen stärker. |
| Gebäude und Wohnungen koppeln | Kapazitätsverletzungen sanken von 32.583 auf 9.962 Wohnungsanteile. Wohnungen ohne ausgewiesenes Gebäude desselben Typs stiegen von 5.423 auf 6.733. |

In drei Teilgebieten waren mit bisherigen, harmonisierten und gekoppelten Gebäudedaten rechnerisch 85,15 %, 91,46 % und 91,73 % passende Zuordnungen möglich.

## 3 · Welche Eingaben halfen PopulationSim?

[Direkttest](UEBERGABE_CLEANCENSUS_IPF_POPSIM.md) mit gleichen MiD-Vorlagen und Startwerten in drei von 60 Teilrechnungen. Acht Kreise, 26.203 Haushalte, 2.210 Zellen, davon 193 in Braunschweig. Fehler (WAPE) = Summe absoluter Abweichungen geteilt durch die Zielsumme. 58,8 % der Zielwerte liegen zwischen null und eins. Ganze Personen und Haushalte erzwingen mindestens 17,49 % Fehler.

**Vorversuche.** Gröbere Altersziele auf 1 km hatten im November den lokalen Altersfehler erhöht. Regional erreichten im Dezember 1.918 von 2.233 Teilproblemen das Iterationslimit. Im Test blieben bei 1.000 wie 2.000 Iterationen 100 von 125 Teilproblemen am Limit. Getrenntes Runden erzeugte 974 falsche Größensummen. Minimalkorrektur, Größentausch, gemeinsame Rundung und Größen-IPF beseitigten alle 974. Der Tausch senkte den Einwohnerfehler auf 14,32 %, erhöhte den Größenfehler auf 29,86 %.

| Übergabe je 100 m | 38 ursprüngliche Ziele¹ | Einwohner | HH-Größen |
|---|---:|---:|---:|
| Bisher je Kategorie gerundet | 32,47 % | 18,07 % | 19,62 % |
| Zusätzliches IPF nur für Größen | 31,83 % | 17,15 % | 18,84 % |
| **Ungerundet** (`fractional`) | **30,60 %** | 17,13 % | 17,08 % |
| Erweitertes IPF auch für Alter und Erwerbstätigkeit | 30,64 % | 17,39 % | **16,66 %** |
| Lineare Optimierung der Belegungs- und Erwerbsgrenzen | 31,39 % | **16,29 %** | 17,67 % |
| Zusatztest mit gemeinsamen Haushaltstabellen² | 31,10 % | 16,79 % | 19,49 % |

¹ Sechs Größen-, 22 Alters- und Geschlechts- sowie zehn Erwerbsklassen vor Rundung. ² Nur Größenprofile und Kilometersummen in `fractional` ersetzt, ohne Alterskorrektur.

`fractional` hält die Haushaltszahl ganzzahlig, skaliert die Größen je Zelle und übergibt Alter und Erwerbstätigkeit anteilig mit festen Kilometersummen. Der Fehler sank in allen drei Teilgebieten, auf 1 km insgesamt nur von 5,51 auf 5,48 %. Gegen die **44 alten gerundeten Vorgaben** stieg er von 13,26 auf 14,07 %. In 45 Zellen blieben mehr Haushalte als Personen.

## 4 · Wie gut lassen sich Haushalte in der Stadt verteilen?

**5.132 Stadtzellen.** Gemeinsamer Fehler in % für 20 Alters- und Geschlechtsklassen und sechs Haushaltsgrößen. Der [Vergleich ab D](VARIANT_D_BRAUNSCHWEIG.md) ergänzt auch A bis C+ um dieselben 3.126 separat modellierten Personen ohne Mobilitätsprofil in 379 Zellen ohne Haushalte. Ab G sind drei Starts gemittelt.

| Variante | Versuch und Grenze | MiD | SynPop-DE |
|---|---|---:|---:|
| [A](JOINT_PILOT_REPORT.md) | Archivierte PopulationSim-Auswahl. Bester Größenfehler (9,53 %), hoher Alters- und Geschlechtsfehler (29,74 %). | 22,65 | – |
| [B](VARIANT_D_BRAUNSCHWEIG.md) | Ganze Haushalte innerhalb eines Kilometerquadrats tauschen, frei / mit festen Erwerbsgruppen je Zelle. | 18,27 / 18,25 | – |
| [C / C+](JOINT_PILOT_REPORT.md) | SynPop-Kreisbestand lokal gewichten und verteilen. C+ mit gemeinsamer Haushalts- und Altersanpassung minimierte den Einwohnerfehler (2,12 %), erhöhte aber den Größenfehler (15,26 %). | – | 22,29 / 23,25 |
| [D](VARIANT_D_BRAUNSCHWEIG.md) | Neue PopulationSim-Ziele in 19 Teilrechnungen, freier / geschützter Tausch. Schutz hielt den Erwerbsfehler bei 3,76 statt 24,35 %. Stadtweit 2.722 Einwohner zu viel. | 19,16 / 19,03 | – |
| [E](VARIANT_E_BRAUNSCHWEIG.md) | Haushalte je Quelle iterativ gewichten (IPU) und über Stadt → 1 km → 100 m verteilen. Stadtziel exakt erreicht, lokale Größen verfehlt. | 18,06 | 18,19 |
| [F](VARIANT_F_BRAUNSCHWEIG.md) | Einzel- und Paartausch mit Einwohnerschutz. Lockerung traf Größen besser, erhöhte aber den Einwohnerfehler in 614 bzw. 501 Zellen. | 17,70 | 17,80 |
| [G / H](VARIANT_GH_BRAUNSCHWEIG.md) | Ganzzahlige Zellziele und gemeinsame Zuordnung je Zellpaar (MILP, CP-SAT). Gelernte Paarwahl in H half wenig. | 17,61 / 17,60 | 17,74 / 17,72 |
| [H+](VARIANT_HPLUS_BRAUNSCHWEIG.md) | Tauschketten in größeren Gruppen. Zufallsgruppen erreichten bereits 94 % des Größengewinns gegenüber H. | 16,38 | 16,44 |
| [M](VARIANT_M_BRAUNSCHWEIG.md) | Graph Attention mit H+. Bei je 30 Sekunden ab H kein stabiler Vorteil gegenüber Zufall, Ensemble oder H+. Zufallsgruppen mit intakten MiD-Haushalten erreichten 16,30 %. | 16,33 | 16,45 |
| [N · Repeat](VARIANT_N_BRAUNSCHWEIG.md) | Nicht erwerbstätige Mitglieder wiederholt neu zuordnen. MiD-Größenfehler 12,59 %, Alter × Geschlecht 14,33 %. Bei 13,5 % der MiD-Haushalte änderte sich das Alters- oder Geschlechtsprofil. | **13,72** | **13,93** |

**I–L** wurden vorgeschlagen. I war GraphSAGE, J Graph Attention allein, K ein heterogenes Graphnetz und L ein Graphnetz mit bestärkendem Lernen. Für diese vier gibt es keine eigenen Vergleichsläufe.

**N.** Feste Suchregeln (Fixed), Q-Lernen (RL) und ganzzahlige Tauschauswahl (Integer) behielten ganze Haushalte (MiD über 16 % Fehler). Einmalige Neuzusammensetzung (Generate, GenIP, Fusion) erreichte rund 14,6 %. Bei Wiederholung genügten feste Regeln (Loop) für 13,74 %. Die gelernte Steuerung in Repeat brachte weitere 0,026 Prozentpunkte.

**[O · Mobilität](VARIANT_O_BRAUNSCHWEIG.md).** Ganze MiD-Tagebücher zuordnen und gewichten (Weights), Profile tauschen (Link), beides verbinden (Balance), mehr genaue Treffer (Natural) oder Haushalte mit Minderjährigen optimieren (Family). Bei MiD senkte Gewichtung allein den Abstand der Wegezahl zur SrV von 11,51 auf 5,42 Prozentpunkte. Family verbesserte den Familienindikator (47,29 → 41,62 % Fehler gegenüber den am 23.12.2026 korrigierten Zielen, Neuberechnung von Family steht aus), erreichte aber nur 90 % der Personen. Die Verkehrsmittelwahl wich um rund 15 Prozentpunkte ab. Da PopulationSim die SrV-Wegeklassen bereits als Kreisziele nutzt, fehlt eine unabhängige Bestätigung.

**Nächster Test.** CleanCensus-IPF beibehalten, Geburtsland zweistufig abgleichen und die Konsistenz vor und nach dem Export prüfen. `fractional` gegen Einzelrundung in allen 19 Teilrechnungen der Stadt testen. Bei identischen Eingaben fehlen noch 18. Die 38 ursprünglichen und 44 gerundeten Ziele getrennt auswerten. Bei Schwerpunkt Haushaltsgrößen auch `extended` prüfen. Gemeinsame Tabellen vorerst zur Diagnose und Repeat als Vergleich nutzen.
