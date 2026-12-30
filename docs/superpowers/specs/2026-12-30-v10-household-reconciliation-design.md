# v10: Haushaltsabgleich ohne Heimbewohner und ohne geleerte veröffentlichte Klassen

Datum: 2026-12-30. Stand des Codes: `main` nach Pull Request 23 (`2c869c4`).

## Anlass

Der nationale Haushaltsabgleich (seit v8.1, in v9 enthalten) verschiebt Haushalte innerhalb des Gemeindeteils eines
Kilometerquadrats dorthin, wo rechnerisch noch Bewohner frei sind. Eine Prüfung am 30.12.2026 hat zwei Fehler gezeigt.
Alle Zahlen gelten für Deutschland, 100-m-Zellen, v8 gegen v9.

| Fehler | Messung |
|---|---|
| **Heimbewohner zählen als Platz für Haushalte.** Als Platz dient `POP_TOTAL_100m_adj`. Die Schätzung der Personen außerhalb privater Haushalte (`Pers_ausserhalb_HH_100m-Gitter`) steht in derselben Datei und wird nicht abgezogen. | In den 34.545 Zellen mit solchen Personen (1.436.613 Personen, 644.303 Haushalte) steigen die Haushalte mit 6 und mehr Personen von 19.881 auf 38.730. Der Fehler der mittleren Haushaltsgröße steigt dort von 0,117 auf 0,302, in allen anderen Zellen sinkt er von 0,095 auf 0,051. |
| **Veröffentlichte Haushaltsklassen werden geleert.** Die lineare Optimierung verschiebt lieber eine Klasse ganz als mehrere ein wenig. | Von 5.537.627 veröffentlichten Größenklassen liegen 194.065 unter 0,5 (v8: 18.860), bei 5 Personen 16,4 %, bei 6 und mehr 19,3 %. Der Abstand zu den veröffentlichten Werten wächst von 5,56 auf 6,48 Mio. (+16,6 %). Ein veröffentlichter Wert ist nie eine echte Null, denn echte Nullen bleiben bei der Geheimhaltung unverändert. |

Gegen die Bewohner in privaten Haushalten gemessen sinkt die Summe der fehlenden Personen von 3.644.049 (v8) auf
1.356.232 (v9), in den Zellen mit Heimen steigt sie von 108.069 auf 269.793. Die veröffentlichte Zahl von 1.086.515 zählt
Heimbewohner als Platz.

## Entscheidungen des Eigentümers (30.12.2026)

1. Beide Fehler werden korrigiert.
2. Das Ergebnis erscheint als neue Version **v10**.

## Ziele

1. Haushalte passen zu den Bewohnern in privaten Haushalten. Personen in Heimen und Wohnheimen sind kein Platz für Haushalte.
2. Keine veröffentlichte Haushaltsklasse, die v8 mit mindestens einem Haushalt führt, fällt unter einen Haushalt. Kleinere
   v8-Werte sinken nicht.
3. v10 ist der neue Standard (`config_denoise.toml`), wenn die bundesweite Abnahme unten besteht.
4. README, Ergebnisseite, Methode und Konfiguration nennen die neue Regel und ihren Preis offen.

## Nicht-Ziele

- Umstellung der eqasim-Produktion. Sie bleibt auf v8, bis ein PopulationSim-Vergleich vorliegt und der Eigentümer entscheidet.
- Neuberechnung der Schätzungen für 2025. Sie bauen bis dahin auf v9.
- Alter der Personen außerhalb privater Haushalte. Die beiden Altersgrenzen des Abgleichs zählen weiter alle Bewohner.
- Eine kürzere Befehlskette. Es bleibt bei drei nationalen Befehlen.
- Sterblichkeit, Familienkappung und andere Punkte des Schätzmoduls.

## Was nicht passieren darf

- Ein Vergleich von Versionen in der README. Sie zeigt wie bisher nur veröffentlicht gegen harmonisiert.
- Eine Abbildung oder Animation entfällt oder wird neu gezeichnet.
- Werte außerhalb der 21 Haushaltsspalten ändern sich gegenüber v9.
- `config_denoise.toml` zeigt auf v10, bevor die bundesweite Abnahme bestanden ist.
- v8.1 und v9 bekommen unter ihren alten Namen andere Werte.

## Wege

| Weg | Inhalt | Urteil |
|---|---|---|
| **A. Regel in der bestehenden Kette korrigieren** | v8 → v8.2 (Abgleich mit beiden Korrekturen) → v10 (Kategorienausgleich wie in v9). Die alte Kette v8 → v8.1 → v9 bleibt über einen Schalter rechenbar. | **Gewählt.** README-Abbildung 4, die zwei Abschnitte der Konfigurationsanleitung und die Prüfungen sind auf zwei Schritte mit je einer Prüfung gebaut und bleiben gültig. |
| B. Ein Lauf ab v8 für beide Schritte | Ein Befehl und eine Datei weniger. | Verworfen. Abbildung 4, zwei Doku-Abschnitte und die Freigabeprüfung müssten umgebaut werden. Als späterer Schritt möglich. |
| C. Regel ersetzen, v8.1 und v9 streichen | Am wenigsten Code. | Verworfen. Das Schätzmodul auf `main` und die offenen Pull Requests dazu prüfen ihre Grundlage über den Namen v9 und die Dateimetadaten. Die veröffentlichten v9-Zahlen wären von `main` aus nicht mehr nachrechenbar. |

Zwei Varianten innerhalb von Weg A, beide gemessen (Region, 43.660 Zellen):

- **Untergrenze nur für die Größentabelle oder für alle vier Haushaltstabellen.** Mit der Größentabelle allein bleiben in
  den drei anderen Tabellen 845 von 232.980 veröffentlichten Werten unter 0,5 (v8: 637, v9: 1.212). Mit allen vier Tabellen
  sind es 599. Der Preis sind 0,3 % mehr fehlende Personen. Gewählt: alle vier Tabellen.
- **Zellen mit Heimen ganz vom Abgleich ausnehmen.** Verworfen. Gemischte Zellen behielten ihre Widersprüche, und die
  Schätzung der Heimbewohner bliebe ungenutzt.

## Die Regel

Für jede Zelle gilt im Abgleich:

1. **Platz.** `Platz = max(0, POP_TOTAL_100m_adj − Pers_ausserhalb_HH_100m-Gitter)`. Ein fehlender Schätzwert zählt als 0.
   Dieser Platz ersetzt die Bewohnerzahl in der Messung der fehlenden Personen und in der harten Grenze, die einen Zuwachs
   über den Platz hinaus verbietet. Die Grenzen für Bewohner unter 65 und ab 65 bleiben unverändert.
2. **Untergrenze.** Für jede der 21 Spalten der vier verknüpften Haushaltstabellen: Steht in der veröffentlichten
   100-m-Tabelle eine Zahl über null, darf der Wert nicht unter `min(v8-Wert, 1)` fallen. Strich, leeres Feld, Null und
   fehlende Zeile geben keine Untergrenze.
3. Alles andere bleibt: Summen je Zelle und je Gemeindeteil des Quadrats, die Verknüpfung der Tabellen, die Mindestquote
   von 90 % des erreichbaren Abbaus, der Abstand zu den plausiblen veröffentlichten Werten, die kleinste Gesamtänderung.

Die Quote bezieht sich auf den Abbau, der unter beiden neuen Grenzen erreichbar ist. Die Regel ist deshalb immer erfüllbar.

## Gemessene Wirkung in der Region

Lauf mit dem Originalcode und beiden Korrekturen, 43.660 Zellen, 113 Gemeinden.

| | v8 | v9 | v10-Regel |
|---|---:|---:|---:|
| Fehlende Personen gegen Bewohner in privaten Haushalten | 53.509 | 19.680 | 18.848 |
| Fehlende Personen gegen alle Bewohner | 52.287 | 16.148 | 18.545 |
| Zellen mit mehr als fünf fehlenden Personen | 2.651 | 764 | 625 |
| Fehler der mittleren Haushaltsgröße, alle Zellen ab 15 Haushalten | 0,095 | 0,057 | 0,050 |
| Fehler der mittleren Haushaltsgröße, Zellen mit Heimen | 0,113 | 0,398 | 0,030 |
| Haushalte mit 6 und mehr Personen in Zellen mit Heimen | 170 | 457 | 73 |
| Veröffentlichte Größenklassen unter 0,5 (von 85.050) | 216 | 3.205 | 189 |
| Veröffentlichte Werte der drei anderen Tabellen unter 0,5 (von 232.980) | 637 | 1.212 | 599 |
| Abstand zu den veröffentlichten Größenklassen | 86.258 | 100.599 | 97.772 |
| Verschobener Anteil der Größenklassen | – | 5,11 % | 4,96 % |

Der Abstand zu den veröffentlichten Größenklassen bleibt größer als in v8. Das ist der Preis des Abgleichs und gehört in
die Ergebnisseite.

Vorbehalt: Die Zahl der Personen außerhalb privater Haushalte ist selbst aus der veröffentlichten mittleren Haushaltsgröße
geschätzt. Der gute Wert in den Zellen mit Heimen ist deshalb zum Teil ein Zirkelschluss.

## Kette, Namen und Dateien

| Version | Marke | Profil | Grundlage | Schritt |
|---|---|---|---|---|
| v8 | `v8_midctrl_dn` | `config_v8.toml` | Rohdaten | Anpassung |
| v8.1 (abgelöst) | `v8.1_midctrl_dn` | `config_v81.toml` | v8 | Abgleich, alte Regel |
| v9 (abgelöst) | `v9_ab90_midctrl_dn` | `config_v9.toml` (bisher `config_denoise.toml`) | v8.1 | Kategorienausgleich |
| **v8.2** | `v8.2_midctrl_dn` | `config_v82.toml` (neu) | v8 | Abgleich, neue Regel |
| **v10** | `v10_midctrl_dn` | `config_denoise.toml` | v8.2 | Kategorienausgleich |

Nur die Marke v8.1 rechnet mit der alten Regel. Die 100-m-Datei von v8.2 und v10 trägt in den Metadaten zusätzlich
`"household_rule": "private_floors"`. v10 unterscheidet sich von v9 nur in den 21 Haushaltsspalten und den Metadaten. Die
1-km-Datei ist in v8, v8.1, v8.2, v9 und v10 dieselbe.

## Abnahme vor der Umstellung des Standards

Bundesweit, v10 gegen v8, gemessen mit einem neuen Werkzeug im Repository. Jede Zeile muss bestehen.

| Nr. | Bedingung | v8 | v9 zum Vergleich |
|---|---|---:|---:|
| 1 | Veröffentlichte Größenklassen unter 0,5: höchstens wie v8 | 18.860 | 194.065 |
| 2 | Veröffentlichte Werte der drei anderen Tabellen unter 0,5: höchstens wie v8 | wird gemessen | wird gemessen |
| 3 | Haushalte mit 6 und mehr Personen in Zellen mit Heimen: höchstens wie v8 | 19.881 | 38.730 |
| 4 | Fehler der mittleren Haushaltsgröße in Zellen mit Heimen: höchstens wie v8 | 0,1169 | 0,3016 |
| 5 | Fehler der mittleren Haushaltsgröße in allen anderen Zellen: höchstens wie v8 | 0,0952 | 0,0514 |
| 6 | Fehlende Personen gegen Bewohner in privaten Haushalten: höchstens 45 % von v8 | 3.644.049 | 1.356.232 |
| 7 | Alle bisherigen Prüfungen der beiden Schritte bestehen | | |
| 8 | Alle Spalten außer den 21 Haushaltsspalten sind gleich v9 | | |

Das Werkzeug muss vorher die veröffentlichten v9-Zahlen treffen: 2.533.099 vergleichbare Zellen, 291.681 und 27.317 Zellen
über einer und über fünf fehlenden Personen, 335.695 und 33.396 im ganzen Raster, Summe 1.086.515, verschobener Anteil
4,74 % und 31,47 %.

Besteht eine Zeile nicht, bleibt der Standard bei v9 und der Eigentümer entscheidet.

## Darstellung in README und Ergebnisseite

- Die harmonisierte Seite des Vergleichs „Passen die Haushalte in die Zelle?" misst gegen die Bewohner in privaten
  Haushalten. Für v9 wären das 315.621 und 47.086 Zellen statt 291.681 und 27.317. Die veröffentlichte Seite bleibt bei der
  veröffentlichten Einwohnerzahl, weil es je Zelle keine veröffentlichte Heimzahl gibt.
- Die Ergebnisseite nennt den gewachsenen Abstand zu den veröffentlichten Größenklassen mit Zahl.
- Der Vergleich mit den Registern von Braunschweig und Wolfsburg wird für v10 neu gerechnet.
- Die nationalen Kategorienprüfungen ändern sich nicht. Ihre Tabelle zieht nach `docs/results/v10/`, wenn Bedingung 8 besteht.

## Entscheidungen der Sitzung (nicht des Eigentümers)

1. Zwischenstand heißt v8.2.
2. Untergrenze für alle vier Haushaltstabellen.
3. Die alte Kette bleibt rechenbar.
4. Harmonisierte Seite der README gegen Bewohner in privaten Haushalten.
5. Die Abnahmebedingungen oben.

## Offen für die Umsetzung

- Laufzeit bundesweit. Erwartet werden etwa eine Stunde für den Abgleich und 25 Minuten für den Kategorienausgleich.
- Die Zahlen der Abnahme, der Register und der Abbildungen stehen erst nach dem bundesweiten Lauf fest.

## Folgearbeiten außerhalb dieses Entwurfs

- PopulationSim-Vergleich v8 gegen v10, danach Entscheidung über die eqasim-Produktion.
- Schätzungen für 2025 auf v10 neu rechnen.
- Hinweis in eqasim-bs berichtigen: `config_denoise.toml` baut nicht mehr die dortigen v8-Dateien.
- v8.1 und v9 streichen, sobald das Schätzmodul auf v10 steht.
