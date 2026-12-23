# Gebäude nach Gebäudetyp mitharmonisieren

**Kurzentwurf · 22.12.2026 · CleanCensus `f2246cf` · eqasim-bs `55ad7eeb2`**

Der Projektverantwortliche hat am 22.12.2026 dem Weg zugestimmt: Tabelle harmonisieren, neue
Zelldatei neben der bisherigen, Messung an den archivierten Haushalten. Alles, was unten als
**Festlegung** markiert ist, hat die umsetzende Sitzung entschieden.

## 1. Worum es geht

Zwei Zensustabellen beschreiben denselben Bestand: Wohnungen nach Gebäudetyp und Gebäude nach
Gebäudetyp. CleanCensus gleicht in der Produktionsdatei nur die erste an die Kilometerquadrate an.
Die zweite steht dort roh, mit allen durch die Geheimhaltung veränderten Werten.

eqasim-bs nutzt beide. PopulationSim wählt die Haushalte nach den angeglichenen Wohnungen, die
Wohnortzuordnung bestimmt die Typen der Häuser aus den rohen Gebäuden. In vielen Zellen entstehen
so Haushalte für Mehrfamilienhäuser, obwohl die Gebäudetabelle dort keines zeigt.

Stand der Produktionsdatei, 100-m-Zellen:

| | 8 Kreise | Deutschland |
|---|---:|---:|
| Zellen | 43.598 | 3.148.482 |
| Gebäude vorhanden, aber kein Typ ausgewiesen | 4.786 | 379.443 |
| Summe der Typen / veröffentlichte Gebäudezahl | 278.324 / 299.056 | 17.524.331 / 19.116.274 |

Von den 558.195 archivierten Haushalten leben 46.650 in Zellen ganz ohne Typangabe und 192.640 in
Zellen mit lückenhafter Typangabe.

## 2. Ziel

- Beide Tabellen sind nach demselben Verfahren an die Kilometerquadrate angeglichen.
- Eine neue nationale Zelldatei liegt neben der bisherigen. Sie unterscheidet sich nur in der
  Gebäudetabelle.
- Gemessen ist, wie viele der 558.195 archivierten Haushalte ein Haus des passenden Typs bekommen,
  heute und mit der neuen Datei, beides mit dem endgültigen Code der Wohnortzuordnung.
- Fehlende Typangaben zählen nicht mehr still als null.

**Nicht-Ziele:** Umstellung der Produktion, neue PopulationSim-Läufe, Kopplung von Gebäuden und
Wohnungen, Entrauschen der Gebäudetabelle, weitere Gebäudetabellen (Baujahr, Heizung, Zahl der
Wohnungen).

**Es wäre ein Fehlschlag, wenn** sich eine andere Spalte der Zelldatei ändert, wenn die
Produktionsdatei angefasst wird oder wenn der Gewinn nur daher kommt, dass Häuser umbenannt werden.

## 3. Wege

| Weg | Bewertung |
|---|---|
| **A · Nur die Gebäudetabelle angleichen und an die vorhandene Datei anfügen** | **Gewählt.** CleanCensus kann das heute schon (nur Stufe `extend`, ein Thema). Alle anderen Spalten werden unverändert kopiert, der gemessene Unterschied gehört also allein zur Gebäudetabelle. |
| B · Nationaler Lauf aus den Rohdaten mit erweiterter Themenliste | Bis 46 GB Arbeitsspeicher. Neuere Rohdaten könnten andere Spalten verschieben und den Vergleich vermischen. Bleibt der Weg für die nächste reguläre Datei. |
| C · Gebäude und Wohnungen gekoppelt anpassen | Im Pilot 24.036 statt 23.966 passende Haushalte von 26.203, dafür mehr Wohnungen ohne Gebäude desselben Typs (6.733 statt 5.423 in der Stadt). Kaum Gewinn, neue Widersprüche. |

## 4. Umsetzung

**CleanCensus**

- `Geb_Gebaeudetyp` kommt in die Themenliste von `config_mid_controls.toml`. **Festlegung:** neue
  Kennung `v5_midctrl`, weil `v4_midctrl_dn` schon für die entrauschte Datei ohne Gebäude vergeben ist
  (seit 23.12. `v6_midctrl`, weil es Dateien `v5_midctrl*` mit anderen Werten schon gibt).
- Die hier gemessene Datei heißt `v3_midctrl_geb`: alle Spalten der bisherigen Datei, dazu die
  angeglichenen Gebäude. Ein voller Lauf mit dem neuen Rezept hat einen anderen Inhalt und deshalb
  einen anderen Namen.
- **Festlegung:** Die Vorgabe ohne Themenliste (`MID_CONTROLLABLE_DEFAULT`) bleibt. Sie nennt nur
  Merkmale, die MiD-Haushalte bedienen können.
- Ein Test verlangt, dass jede `config_*.toml` mit angeglichenen Wohnungen auch die Gebäude angleicht.
  Er schlägt damit auch an, sobald `config_denoise.toml` ohne die Gebäude dazukommt.
- Die Doku nennt heute die falsche Produktionskonfiguration (`config_tier1_2.toml`). Das wird berichtigt.
- Die neue Datei wird nicht nur an Summen geprüft. Vertauschte Typen oder überall dieselbe Mischung
  würden jede Summenprüfung bestehen. Deshalb kommen zwei Vergleiche mit veröffentlichten Werten dazu:
  die Typen je 10-km-Quadrat gegen die amtliche 10-km-Tabelle und der häufigste Typ in den Zellen,
  deren Typen schon vollständig veröffentlicht sind.

**eqasim-bs**

- Die Spaltennamen bleiben gleich, die neue Datei läuft ohne Codeänderung.
- Die Wohnortzuordnung zählt und meldet Haushalte in Zellen, die Gebäude, aber keine oder zu wenige
  Typen ausweisen. Zugeordnete Häuser und Punkte bleiben unverändert.

**Fehlende Werte.** Die amtliche Tabelle schreibt „–" für „Genau Null oder auf Null geändert". Echte
Nullen und veränderte Werte lassen sich also schon in der Quelle nicht trennen. Erkennbar ist nur der
Fall, dass die Typen zusammen weniger ergeben als die Gebäudezahl. Genau diese Lücke füllt das
Angleichen. Die Doku sagt das künftig ausdrücklich.

## 5. Messung

Vier Varianten, gleicher Code (`55ad7eeb2`), gleicher Startwert, gleiche Haushalte und Häuser:

1. **Heute:** Produktionsdatei. Zugleich die ausstehende Wiederholung der 88,24 %, die noch mit einem
   früheren Stand des Codes gemessen wurden.
2. **Neu:** neue Zelldatei.
3. **Neu mit Höhenregel:** wie 2, aber in Zellen ganz ohne veröffentlichte Typen entscheidet
   weiterhin die Gebäudehöhe. Dort könnte das Angleichen schaden, weil es die Höhe nicht kennt.
4. **Nur Lücken füllen:** neue Typen nur dort, wo veröffentlichte Typen fehlen oder lückenhaft sind.
   Vollständige Zellen behalten ihre veröffentlichten Werte.

Die vierte Variante kam nach der Prüfung der neuen Datei dazu, bevor mit dieser Datei gemessen wurde.
Der Anlass: Das Angleichen ändert auch die 640.407 Zellen, deren Typen schon vollständig waren. Dort
wechselt im Median 23 % der Gebäude den Typ, hin zum Mittel des Kilometerquadrats.

Berichtet werden für jede Variante: passende Haushalte gesamt, je Haustyp, für Stadt und Umland und
nach Vollständigkeit der Typangabe, bessere und schlechtere Zellen, Wohnungen ohne Haus ihres Typs,
Überbelegung, ergänzte Mehrfamilienhäuser, Umzüge und Personenfehler auf 100 m und 1 km, dazu die
Verschiebung bei den Wohnungen je Haus, die als Gewicht für private Besuche dienen.

**Zwei Maßstäbe, die nicht aus der Zelldatei stammen.** Der passende Haustyp allein beweist wenig:
Die neue Tabelle bestimmt auch die Typen der Häuser, und beide Tabellen werden zum selben Mittel des
Kilometerquadrats gezogen.

- **Gemeindetabelle des Zensus** (113 Gemeinden, 305.936 Gebäude): Gebäude gesamt, anderer
  Gebäudetyp, Zahl der Wohnungen je Gebäude. Sie geht in das Angleichen nicht ein. Mehrfamilienhäuser
  sind dort nur als Spanne ablesbar, weil „anderer Gebäudetyp" auch Häuser mit drei und mehr
  Wohnungen enthält.
- **Gebäudehöhe und Grundfläche** der Häuser, deren Typ sich ändert.

**Regel für die Empfehlung, vor der Messung festgelegt.** Die neue Datei wird nur empfohlen, wenn
gegenüber heute alle fünf Punkte gelten:

1. Mehr Haushalte haben ein passendes Haus, in der Stadt und im Umland.
2. Kein Haushalt liegt über der Kapazität (heute keiner).
3. Der Personenfehler nach den Umzügen steigt auf 100 m und auf 1 km um höchstens 1 %.
   **Festlegung**, kein Literaturwert.
4. Die Abweichung von der Gemeindetabelle sinkt für alle Gebäude und für „anderer Gebäudetyp", bei
   Mehrfamilienhäusern gemessen am Abstand zur zulässigen Spanne.
5. Häuser, die neu als Mehrfamilienhaus gelten, liegen in der mittleren Höhe näher an den Häusern,
   die es schon waren, als an denen, die Ein- oder Zweifamilienhaus bleiben. Das ist notwendig, aber
   nicht hinreichend: Die Zuordnung wählt ohnehin immer das größte Haus der Zelle.

Variante 2 ist der Regelfall, denn 3 und 4 brauchen zusätzlich eine Kennzeichnung in der Zelldatei.
Vorgezogen wird stattdessen

- Variante 3 nur, wenn sie mehr als 0,1 Prozentpunkte besser ist (**Festlegung**),
- Variante 4 nur, wenn sie alle fünf Punkte erfüllt und an beiden Maßstäben besser ist: kleinerer
  Abstand zur Gemeindetabelle bei den Mehrfamilienhäusern und mehr Häuser mit mindestens drei
  Geschossen unter den neuen Mehrfamilienhäusern (**Festlegung**).

Erfüllt keine Variante alle fünf Punkte, bleibt es bei der heutigen Datei. Über die Umstellung
entscheidet der Projektverantwortliche.

## 6. Randbedingungen

- Der Projektserver wird geteilt. Der laufende Vergleich mit entrauschtem Zensus hat Vorrang.
- MiD-Einzeldaten bleiben auf dem Server, zurück kommen nur Summen und Anteile.
- Geschrieben wird dort nur in einen eigenen Laufordner, nie in den Ordner der Produktionsdatei.
- Kein Push, kein Pull Request und kein Issue ohne ausdrückliches Ja.

## 7. Danach offen

- Umstellung von `cells_100m_path` in der Produktion samt Entscheidungsvermerk.
- Dieselbe Ergänzung für die entrauschte Datei. Sie ist unabhängig vom Entrauschen, weil das Thema
  nur seine eigenen Spalten liest.

## 8. Nachtrag vom 23.12.: Runden je Kilometerquadrat

Festgelegt, bevor mit dieser Rundung gerechnet wurde. Bekannt waren die vier Varianten aus Abschnitt 5
und der Zwischenbericht ihrer Prüfung.

**Anlass.** Die Wohnortzuordnung rechnet je Zelle „Zahl der Häuser mal Anteil des Typs" und rundet jede
Zelle für sich. Die angeglichene Tabelle hat Bruchteile, davon gehen viele verloren: In Zellen mit
vollständigen Typangaben enthält sie 1.019 Mehrfamilienhäuser mehr als die heutige, nach der Rundung
sind es 704 weniger. Gemessen wurden also Tabelle und Rundung zusammen.

**Verfahren.** eqasim-bs hat dafür schon `controlled_round` (Cox 1987). Es rundet eine Tabelle so, dass
die Zahl der Häuser je Zelle und die Zahl der Häuser je Typ im Kilometerquadrat erhalten bleiben und kein
Wert systematisch verschoben wird. Die ebenfalls vorhandene Rundung nach größten Resten
(`integerize_within_parents`) erhält nur eine der beiden Summen. Die Gebäudehöhe geht bewusst nicht in
die Rundung ein, sonst taugt sie nicht mehr als Maßstab.

**Varianten:** heutige Tabelle, neue Tabelle und „nur Lücken füllen", jeweils je Quadrat gerundet.

**Neue Regel für diese Varianten.** Punkt 5 aus Abschnitt 5 war schlecht gewählt: Je Zelle werden die
größten Häuser zuerst zu Mehrfamilienhäusern, jedes zusätzliche ist also zwangsläufig kleiner als die
bisherigen. Punkt 4 maß die Datei vor der Rundung statt der Häuser, mit denen das Modell rechnet.
Empfohlen wird eine Variante jetzt nur, wenn gegenüber heute alles gilt:

1. Mehr Haushalte haben ein passendes Haus, in der Stadt und im Umland.
2. Kein Haushalt liegt über der Kapazität, und der Personenfehler nach den Umzügen steigt auf 100 m und
   auf 1 km um höchstens 1 %.
3. Nach der Zuordnung sinkt der Abstand zur Gemeindetabelle für Mehrfamilienhäuser (Spanne) und für
   „anderer Gebäudetyp".
4. Die Gebäudehöhe trennt die Typen nicht schlechter: Wahrscheinlichkeit, dass ein zufälliges
   Mehrfamilienhaus höher ist als ein zufälliges Ein- oder Zweifamilienhaus, in Zellen mit
   veröffentlichten Typen.

Bestehen mehrere, entscheidet der kleinere Abstand bei den Mehrfamilienhäusern, bei weniger als 10 %
Unterschied die neue Tabelle ohne Mischung. Der Ausgang der alten Regel bleibt stehen: Mit der heutigen
Rundung wird keine Variante empfohlen.

## 9. Nachtrag vom 23.12.: Lücken aus der Wohnungstabelle füllen

Auf die Frage, ob sich die Haustypen mit unseren Gebäuden oder anderen Daten ergänzen lassen, wurden in
Zellen mit vollständigen Typen die Angaben verdeckt und zurückgeschätzt. Die Mischung des
Kilometerquadrats, mit der CleanCensus Lücken füllt, setzt 42 % der Mehrfamilienhäuser in die falsche
Zelle. Mit Grundfläche und Höhe unserer Gebäude sind es 24 %, mit der Zensustabelle „Wohnungen nach
Gebäudetyp" derselben Zelle 11 % und zusammen mit der Summe des Quadrats 8,5 %. Gebäudemerkmale
zusätzlich zur Wohnungstabelle bringen nichts mehr.

Der Grund: Ein oder zwei Häuser eines Typs veröffentlicht der Zensus nicht. Ihre Wohnungen erscheinen
trotzdem in der Wohnungstabelle, sobald es genug sind. In 7.257 Zellen der Region mit 100.739 Haushalten
stehen dort Wohnungen in Mehrfamilienhäusern, in der Gebäudetabelle aber kein Mehrfamilienhaus.

**Weitere Variante der Messung:** veröffentlichte Gebäudezahlen bleiben. Fehlt ein Typ, dessen Wohnungen
veröffentlicht sind, wird die Zahl der Häuser daraus geschätzt (Wohnungen durch Wohnungen je Haus,
mindestens 1, höchstens 2). Der Rest der Gebäudezahl gilt als Ein- oder Zweifamilienhaus. Danach dieselbe
Rundung je Kilometerquadrat und in der Zelle wie bisher die größten Häuser zuerst. Die Regel aus
Abschnitt 8 gilt unverändert. Ihr Punkt 1 ist hier kein unabhängiger Beleg, weil die Vorgabe für die
Haushalte aus derselben Wohnungstabelle kommt.

Besteht die Variante, gehört das Füllen in CleanCensus: Die Tabellen gelten bundesweit und liegen dort
schon vor. Bis dahin ist sie nur eine Messung.
