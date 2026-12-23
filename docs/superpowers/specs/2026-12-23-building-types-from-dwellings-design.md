# Gebäude nach Gebäudetyp: Lücken aus den Wohnungen derselben Zelle

Datum: 2026-12-23. Freigabe: Der Nutzer hat am 23.12. entschieden, dass gefundene Fehler gleich behoben werden.

## Anlass

`Geb_Gebaeudetyp` ist seit dem [22.12.](2026-12-22-harmonize-building-types-design.md) im Rezept. Der Abgleich zieht dort noch jede
Zelle unter 50 Gebäuden zum Durchschnitt ihres Quadrats, was bei den [Wohnungen](2026-12-23-own-dwelling-types-design.md) schon
behoben ist. Dazu kommt: Keine andere Tabelle verliert auf 100 m so viel.

| Deutschland, 100-m-Zellen | Gebäude nach Typ | Wohnungen nach Typ |
|---|---:|---:|
| Summe der Typen, % der 10-km-Tabelle | 87,8 | 98,0 |
| Zeile leer, obwohl die Gesamtzahl 3 / 5 / 10 beträgt, % | 38 / 16 / 6 | 12 / 4 / 0,3 |

Der Zensus veröffentlicht nie eine 1 oder 2, und auf 100 m lässt er zusätzlich ganze Zeilen mit wenigen Fällen weg. Ein
Mehrfamilienhaus ist ein einziges Gebäude, hat aber viele Wohnungen: Das Gebäude verschwindet, die Wohnungen bleiben sichtbar.

- 1.171.174 Zellen zeigen zu mindestens einem Typ Wohnungen, aber kein Gebäude. 544.382 davon zeigen gar keinen Gebäudetyp.
- 253.405 dieser Zellen haben nicht einmal eine Gesamtzahl der Gebäude und bekommen bisher kein Gebäude. In ihnen liegen 1,74 Mio.
  Wohnungen nach Typ, 1,08 Mio. davon in Mehrfamilienhäusern.
- Auf 1 km sind es 82.926 Quadrate, 6.097 davon ohne Gesamtzahl (29.000 Wohnungen).

## Regel

1. Die eigenen Werte einer Zeile zählen voll (Gewicht 0,999 wie bei den Wohnungen).
2. Ein Typ ohne Gebäudezahl, aber mit veröffentlichten Wohnungen bekommt Gebäude: Wohnungen geteilt durch Wohnungen je Gebäude,
   bei Mehrfamilienhäusern und anderen Gebäuden mindestens 1.
3. Eine Zeile ohne Gesamtzahl der Gebäude, aber mit Wohnungen nach Typ bekommt als Gesamtzahl die Summe aus Punkt 2, mindestens 1 und
   höchstens 2. Danach wird sie wie jede Gesamtzahl an die nächstgröbere Stufe angepasst.
4. Veröffentlichte Zahlen gehen unverändert in den Abgleich. Die Spalte mit der veröffentlichten Gesamtzahl bleibt in der Ausgabe, wie
   sie ist; geschätzt ist nur die angepasste Gesamtzahl (`_adj`).
5. Auf 1 km und auf 100 m gleich, mit und ohne Entrauschen gleich.
6. Schalter `[harmonize] building_types_from_dwellings`, voreingestellt `true`. `false` stellt den bisherigen Abgleich her.

Wohnungen je Gebäude, aus der 10-km-Tabelle für Deutschland (dort ist fast nichts verdeckt): Einfamilienhäuser 1, Zweifamilienhäuser 2,
Mehrfamilienhäuser mit 3–6 / 7–12 / ab 13 Wohnungen 4,04 / 8,75 / 22,0, andere Gebäude 2,79.

## Auswahl

Test mit bekannter Wahrheit. **A:** Gebäude der Region Braunschweig mit Typ und Wohnungszahl (42.966 Zellen, 273.111 Gebäude). **B:** die
veröffentlichte Tabelle für ein Viertel Deutschlands, deren Rest mit Einsen und Zweien aufgefüllt ist (615.147 Zellen, 5,47 Mio.
Gebäude). Beide werden „veröffentlicht" wie im Zensus: Rauschen mit Varianz 2, höchstens 4, nie eine 1 oder 2, dieselbe Gruppe in beiden
Tabellen mit demselben Rauschen, dazu leere Zeilen so oft wie in den echten Tabellen. Danach läuft der Rechenkern.

Grenzen, jeweils vor der Messung festgelegt: Eine Regel mit der zweiten Tabelle muss den Anteil der Gebäude in der falschen Klasse in A
und B um 10 % unter die beste einfachere Regel drücken, und jedes Quadrat muss getroffen werden. Für die Gesamtzahl (Punkt 3) gilt das in
A; in B, wo es Zellen mit ein oder zwei Gebäuden nicht gibt, darf sie nur nichts verschlechtern. Auf 1 km darf sie nichts
verschlechtern, denn ohne sie blieben alle Zellen dieser Quadrate leer.

Gebäude in der falschen Klasse (Ein-/Zweifamilienhaus, Mehrfamilienhaus, andere), %:

| | 100 m, A | 100 m, B | 1 km, A | 1 km, B |
|---|---:|---:|---:|---:|
| bisher | 13,58 | 10,10 | 1,34 | 1,04 |
| eigene Werte voll | 8,82 | 8,47 | 1,21 | 0,92 |
| dazu Typen aus den Wohnungen | 5,72 | 5,37 | 1,03 | 0,81 |
| **dazu Gesamtzahl aus den Wohnungen** | **4,65** | **5,21** | **1,00** | **0,80** |

Weitere Zahlen für A auf 100 m, bisher → neu:

- Mehrfamilienhäuser in Zellen, in denen keines steht: 23,0 → 1,0 % aller Mehrfamilienhäuser.
- Wohnungen in Mehrfamilienhäusern, deren Zelle kein Mehrfamilienhaus bekommt: 9,0 → 2,1 %.
- Wohnungen in Zellen ohne jedes Gebäude: 5,0 → 0,7 %. In den Zellen ohne Gesamtzahl stehen in Wahrheit im Mittel 1,7 Gebäude.
- mittlerer Fehler der Gebäudezahl je Zelle: 1,13 → 1,00.
- größte Abweichung einer Quadratsumme: 0,002 Gebäude.

Geprüft und verworfen, falsche Klasse in % (A, 100 m). Die rechte Spalte ist die Regel ohne den Zusatz bei derselben Ziehung des Rauschens.

| Zusatz | mit | ohne |
|---|---:|---:|
| Wohnungen nur in ganz leeren Zeilen genutzt | 7,56 | 5,73 |
| Obergrenze für die geschätzten Gebäude je Typ (drei Fassungen) | 5,76 bis 5,80 | 5,73 |
| zusätzlich die Tabelle „Gebäude nach Anzahl der Wohnungen" | 5,71 | 5,77 |
| Rest der Gesamtzahl, den kein Typ erklärt, an die Typen ohne Zahl, nach dem Mix des Quadrats | 5,47 | 4,70 |
| halber Rest, gewichtet mit der Chance, dass ein Gebäude des Typs in beiden Tabellen verdeckt ist | 4,55 | 4,70 |
| Gebäudezahl und Wohnungen nach ihrer Genauigkeit gemittelt | 4,50 | 4,70 |
| die beiden letzten zusammen | 4,33 | 4,70 |
| trainiertes Modell, gelernt an anderen 10-km-Quadraten der Region | 3,92 | 4,65 |
| dasselbe Modell, gelernt an der veröffentlichten Tabelle (B) | 4,86 bis 4,95 | 4,68 |

Die beiden Mittelungen zusammen bringen 8 %, gefordert waren 10 %. Sie bleiben eine Option. Das trainierte Modell (Gradient Boosting auf
beiden Tabellen, den Quadraten und den Nachbarzellen) sollte die Regel in beiden Richtungen um 10 % schlagen: gelernt an A und angewendet
auf B, und umgekehrt. Von A nach B macht es 20 bis 22 % weniger Fehler, von B nach A 4 bis 6 % mehr, vor allem in Zellen mit ein bis vier
Gebäuden. Solche Zellen zeigt die veröffentlichte Tabelle nicht, ein Modell kann sie dort also nicht lernen. Weitere veröffentlichte
Tabellen (Alter, Haushalte, Wohnfläche, Baujahr und andere, 179 Spalten) verbessern es nicht.

**Grenzen des Tests.** Die Typen in A stammen aus der Hauszuordnung von eqasim-bs, die selbst die Zensustabelle und die Gebäudehöhe
benutzt. A ist also ein realistischer Bestand, keine unabhängige Messung.

## Abnahme mit der fertigen Stufe

Beide Stufen (1 km und 100 m) für ganz Deutschland, Rohdaten und übrige Einstellungen wie im Lauf davor:

- Schalter aus: Alle Spalten der Tabelle sind gleich dem Stand davor (28 auf 1 km, 35 auf 100 m).
- Schalter an: Nur die zehn Typen und die angepasste Gesamtzahl ändern sich. Die veröffentlichte Gesamtzahl bleibt.
- Deutschland behält 19,95 Mio. Gebäude und dieselben Klassen (15,71 / 3,45 / 0,80 Mio.). Jedes Quadrat wird getroffen, größte
  Abweichung 0,002 Gebäude.

| Deutschland, 100-m-Zellen | bisher | neu |
|---|---:|---:|
| Wohnungen in Zellen ohne jedes Gebäude | 1.668.383 | 2.112 |
| Wohnungen in Mehrfamilienhäusern, deren Zelle kein halbes solches Haus hat, % | 8,04 | 1,72 |
| Mehrfamilienhäuser in Zellen, die Wohnungen zeigen, aber keine in solchen Häusern, % aller | 14,87 | 0,32 |
| Abstand der Klassenanteile von den veröffentlichten, Zellen mit vollständigen Typen, % | 8,53 | 3,92 |
| Gebäude in den 253.405 Zellen ohne Gesamtzahl, aber mit Wohnungen | 30.175 | 438.499 |
| Einwohner in Zellen ohne jedes Gebäude, Mio. | 5,23 | 2,71 |

In 1,51 Mio. Zellen ändert sich eine Klasse um mehr als ein halbes Gebäude, 2,23 Mio. Gebäude stehen in einer anderen Klasse oder
Zelle. Die verbleibenden 2,71 Mio. Einwohner leben in Zellen, die weder Gebäude noch Wohnungen nach Typ zeigen. Dort hilft diese Regel
nicht.
