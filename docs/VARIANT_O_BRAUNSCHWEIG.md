# Variante O für Braunschweig auf 100 m

## Empfehlung für den Pilotbetrieb

Repeat bleibt die Grundlage für die Bevölkerung. Für die Verteilung der täglichen Wege reicht als erster Schritt die Gewichtung ganzer Tagebücher (Weights). Sie ändert keine Haushaltszusammensetzung von Repeat. Bei einem Schwerpunkt auf Haushalten mit Minderjährigen hat die zusätzliche Korrektur Family einen messbaren Nutzen für die Übereinstimmung mit den Zensusvorgaben. Eine korrekte Eltern-Kind-Beziehung ist damit nicht belegt.

## Bleibt die Genauigkeit von Repeat erhalten?

Ja. Für alle drei Starts (1234, 1235 und 1236) und beide Quellen wurden 5.132 Zellen einzeln geprüft. Die 20 Häufigkeiten nach Alter und Geschlecht und die sechs Größenklassen sind in jeder Zelle exakt gleich wie bei Repeat. Auch die Zahl der privaten Haushalte und der Personen bleibt erhalten. Der Abgleich erfolgt aus den gespeicherten Zuordnungen einschließlich der Personen ohne passendes Tagebuch. Bei den Zuordnungen bleiben die Erwerbstätigen je Haushalt, die Haushaltsgröße und die Zahl der Senioren geschützt.

| Quelle und Verfahren | Größen | Alter × Geschlecht | Gemeinsam |
|---|---:|---:|---:|
| MiD mit M | 13,97 % | 17,60 % | 16,33 % |
| MiD mit Repeat und allen darauf aufbauenden O-Verfahren | 12,59 % | 14,33 % | 13,72 % |
| SynPop mit M | 13,77 % | 17,90 % | 16,45 % |
| SynPop mit Repeat und allen darauf aufbauenden O-Verfahren | 12,74 % | 14,58 % | 13,93 % |

Alle Prozentwerte zur Zensusgenauigkeit sind WAPE. Die Summe der absoluten Abweichungen aller Zellen und Klassen wird durch die Zielsumme geteilt. Für diesen Vergleich kommen dieselben 3.126 separat modellierten Personen hinzu wie in [Repeat](VARIANT_N_BRAUNSCHWEIG.md). Die Tagebuchzuordnung bezieht sich ausschließlich auf die 249.694 Personen in 136.610 Privathaushalten.

## Woher kommt der Vergleich für die Mobilität?

Die Tagebücher stammen bei beiden Bevölkerungsquellen aus der **MiD 2023**. SynPop liefert keine Tageswege. Für die Prüfung nutzen wir die separate Erhebung **Mobilität in Städten – SrV 2023** der TU Dresden. Wir haben keine neue Befragung durchgeführt.

* Für die Anzahl der Wege verwenden wir die bereits aufbereitete Projektdatei `srv2023_trip_classes_by_kreis.csv`. Die 4.292 gültigen Angaben des Stadtgebiets Braunschweig sind die Vergleichsgruppe. Ihre gewichteten Anteile betragen gerundet 9,97 % ohne Weg, 31,44 % mit ein bis zwei, 33,58 % mit drei bis vier und 25,02 % mit mindestens fünf Wegen. Für die Rechnung werden die gerundeten Anteile auf 100 % normiert.
* Die Gewichtung wählt unter passenden ganzen Haushalten so aus, dass sich die vier Häufigkeiten den übrigen sechs Kreisen der regionalen SrV-Auswertung annähern. Die Gewichte basieren auf den gültigen Antworten. Die Braunschweiger Anteile gehen nicht in die Gewichtung ein. Wir haben die Resultate beim Entwickeln gesehen. Die Auswertung ist explorativ.
* Für die Verkehrsmittelwahl gilt der [SrV-Städtevergleich 2023 der TU Dresden, Tabelle 14(a), alle Wege](https://tu-dresden.de/bu/verkehr/ivs/srv/ressourcen/dateien/SrV2023_Staedtevergleich_v3.pdf?lang=de#page=132). Die Referenz für Braunschweig ist 28,9 % zu Fuß, 26,4 % Fahrrad, 8,8 % öffentlicher Verkehr und 35,9 % motorisierter Individualverkehr. Diese Anteile wurden für keine Auswahl verwendet.

**Beide Mobilitätsabstände** sind die halbe Summe der absoluten Differenzen der jeweiligen vier Anteile in Prozentpunkten. Ein kleinerer Wert bedeutet eine ähnlichere Verteilung. Gezählt werden bei der Wegezahl Personen und bei der Verkehrsmittelwahl einzelne Wege. Die Werte gelten für die gesamte Stadt und nur für den verknüpften Teil der Modellbevölkerung. Es liegt keine unabhängige Messung des Mobilitätsverhaltens je 100-m-Zelle vor.

## Was bringt der zusätzliche Aufwand?

Mittelwerte der drei Starts. Bei den Spalten „Personen mit Tagebuch“ und „Exakte Haushaltsprofile“ sind höhere Werte besser. Die erste bezieht sich auf alle Personen in Privathaushalten. Die zweite bezieht sich auf alle 136.610 Haushalte und verlangt eine Übereinstimmung in allen Alters- und Geschlechtsklassen sowie beim Erwerbsstatus. Die beiden Mobilitätsspalten geben Abstände in Prozentpunkten an. Beim Familienindikator ist der Fehler in Prozent angegeben. In den letzten drei Spalten sind kleine Werte besser. Der Familienindikator ist am 23.12.2026 neu berechnet (siehe [Korrektur der Familienziele](#korrektur-der-familienziele)).

| Quelle | Auswahl | Personen mit Tagebuch | Exakte Haushaltsprofile | Wegezahl | Verkehrsmittel | Familienindikator |
|---|---|---:|---:|---:|---:|---:|
| MiD | M | 92,38 % | 91,64 % | 11,37 | 15,12 | 46,34 % |
| MiD | Repeat | 88,80 % | 88,37 % | 11,51 | 15,16 | 47,29 % |
| MiD | Weights | 88,80 % | 88,37 % | 5,42 | 14,96 | 47,29 % |
| MiD | Link | 89,69 % | 91,37 % | 11,69 | 15,17 | 47,29 % |
| MiD | Balance | 89,69 % | 91,37 % | 5,37 | 15,04 | 47,29 % |
| MiD | Natural | 90,69 % | 92,52 % | 5,40 | 15,03 | 46,92 % |
| MiD | Family | 90,08 % | 91,75 % | 5,41 | 15,04 | 41,62 % |
| SynPop | M | 92,09 % | 91,81 % | 11,88 | 16,34 | 49,13 % |
| SynPop | Repeat | 89,16 % | 88,94 % | 11,90 | 16,52 | 49,28 % |
| SynPop | Weights | 89,16 % | 88,94 % | 5,34 | 16,15 | 49,28 % |
| SynPop | Link | 89,95 % | 91,83 % | 11,75 | 16,52 | 49,28 % |
| SynPop | Balance | 89,95 % | 91,83 % | 5,35 | 16,08 | 49,28 % |
| SynPop | Natural | 90,71 % | 92,76 % | 5,37 | 16,06 | 48,97 % |
| SynPop | Family | 90,23 % | 92,13 % | 5,35 | 16,12 | 42,20 % |

**Die Gewichtung allein bringt fast den gesamten Gewinn bei der Wegezahl.** Im direkten Vergleich zwischen Repeat und Weights sind genau dieselben Personen abgedeckt. Bei MiD sinkt der Abstand in jedem Start um 6,03 bis 6,14 Prozentpunkte, bei SynPop um 6,49 bis 6,65. Die mittlere Zahl der Wege je verknüpfter Person und Tag steigt von 2,77 bzw. 2,74 auf jeweils rund 3,16. Die veröffentlichte Braunschweiger Größenordnung liegt bei [3,5 Wegen pro Person und Tag](https://ratsinfo.braunschweig.de/integration/wicket/resource/org.apache.wicket.Application/doc1759168.pdf#page=4). Der Anteil ohne Wege sinkt von 21,48 auf 12,17 % bei MiD und von 21,87 auf 12,12 % bei SynPop.

**Die Verkehrsmittelwahl bleibt problematisch.** Bei MiD mit Weights liegen die Anteile bei 24,2 % zu Fuß, 16,1 % Fahrrad, 13,1 % öffentlichem Verkehr und 46,6 % motorisiertem Individualverkehr. Der Radanteil liegt rund zehn Prozentpunkte unter der Referenz, der motorisierte Individualverkehr rund elf Punkte darüber. Bei SynPop ist die Abweichung etwas größer. Für einzelne Berufswege oder Begleitwege ist aus dem Vergleich keine Verbesserung ableitbar.

**Abwägung.** Wenn die Wegezahl das Ziel ist, genügt Weights. Die zentralen Rechenschritte der Zuordnung nach Aufbau der Kandidatenlisten dauerten im Mittel etwa 0,95 s für MiD und 0,44 s für SynPop. Family benötigte dafür rund 3,96 bzw. 3,41 s. Es erreicht bei der Wegezahl fast identische Abstände. Family ist sinnvoll, wenn die Verteilung von Haushalten mit Minderjährigen selbst ein Ziel ist. Natural hilft bei der Abdeckung, vor allem bei größeren Haushalten. Eine automatische Übernahme in die Produktion ist wegen der unterschiedlichen Abdeckung und der verbleibenden Abweichungen bei der Verkehrsmittelwahl nicht gerechtfertigt.

## Sind die Familien realistischer?

Nur die beobachtbare **Zusammensetzung** lässt sich prüfen. Als Näherung stehen Haushalte mit Minderjährigen und einem Erwachsenen den Zensus-Kernfamilien mit einem Elternteil gegenüber. Haushalte mit Minderjährigen und mehreren Erwachsenen vergleichen wir mit Paaren mit minderjährigen Kindern. Mehrgenerationenhaushalte, volljährige Geschwister und andere Konstellationen können diese Näherung verletzen.

* Ohne die beiden Zensusziele sinkt der Fehler bei Natural gegenüber Repeat von 47,29 auf 46,92 % für MiD und von 49,28 auf 48,97 % für SynPop. Der Effekt ist klein.
* Family erreicht 41,62 bzw. 42,20 %. Der Gewinn gegenüber Repeat beträgt 5,7 bzw. 7,1 Prozentpunkte. Pro Start verbessert sich der Familienindikator im Mittel in 797 bzw. 779 Zellen und verschlechtert sich in 158 bzw. 160 Zellen. Es handelt sich um Anpassung an die Vorgaben, und zwar noch an die alten, zu niedrigen Ziele. Die gemessene Verbesserung ist kein unabhängiger Beleg für richtige Beziehungen.
* Die Zensusziele liegen bei 5.192 Kernfamilien mit einem Elternteil und 17.410 Paaren mit minderjährigen Kindern. Family ergibt bei MiD im Mittel 5.167 und 18.105 entsprechende Haushalte, bei SynPop 4.964 und 18.565. Die Zahl der Haushalte mit mehreren Erwachsenen und Minderjährigen liegt damit stadtweit 4,0 bzw. 6,6 % über dem Ziel. Der verbleibende Fehler entsteht überwiegend durch die Verteilung auf die Zellen. Bei MiD bleiben je Start sieben bis zehn Haushalte ohne erwachsene Person. Sie erhalten kein Tagebuch.

### Korrektur der Familienziele

Bis zum 23.12.2026 stammten die Familienziele aus den nicht harmonisierten 100-m-Spalten. Unterdrückte Zensuswerte standen dort als 0. Die Ziele lagen deshalb rund 8 % zu niedrig, bei 4.782 Kernfamilien mit einem Elternteil und 15.959 Paaren mit minderjährigen Kindern. Jetzt wird das Merkmal wie die übrigen Zensusmerkmale von 10 km über 1 km auf 100 m angepasst. Fehlen einer Zelle nur einzelne Familientypen, sind ihre Zielwerte damit Schätzungen, deren Summe zu den höheren Ebenen passt. Steht schon die Familiensumme der Zelle auf 0 (703 von 5.132 Zellen), bleibt ihr Ziel 0. Ob sie unterdrückt ist oder dort keine Familie wohnt, geben die Daten nicht her. Fehlende Familien verteilen sich dann auf die übrigen Zellen des Kilometerquadrats.

| Quelle | Ziele | Repeat | Natural | Family | Gewinn von Family gegenüber Repeat |
|---|---|---:|---:|---:|---:|
| MiD | alt, zu niedrig | 63,56 % | 62,97 % | 54,37 % | 9,2 Prozentpunkte |
| MiD | harmonisiert | 47,29 % | 46,92 % | 41,62 % | 5,7 Prozentpunkte |
| SynPop | alt, zu niedrig | 64,61 % | 64,25 % | 53,66 % | 11,0 Prozentpunkte |
| SynPop | harmonisiert | 49,28 % | 48,97 % | 42,20 % | 7,1 Prozentpunkte |

**Neu bewertet, nicht neu gerechnet.** Die gespeicherten Family-Läufe wurden noch auf die alten Ziele optimiert. Family muss mit den harmonisierten Zielen neu gerechnet werden. Bis dahin sind die Werte von Family vorläufig. Die anderen Verfahren verwenden die Familienziele nicht. Bei ihnen ändert sich nur die Bewertung. Die frühere Aussage, dass sich keine Zelle verschlechtert, galt nur gegenüber den alten Zielen.

**Große Haushalte bleiben unterrepräsentiert.** Bei Family erhalten 95,86 % der MiD- und 95,92 % der SynPop-Haushalte ein gemeinsames Tagebuch. Bei vier Personen sind es 78,6 bzw. 78,8 %, bei fünf 49,4 bzw. 52,5 %, bei sechs oder mehr 11,4 bzw. 13,4 %. Die Bibliothek enthält nur 72 vollständige Sechspersonenhaushalte und keine größeren. Häufig passende Vorlagen werden wiederverwendet. Im extremsten Family-Lauf wurde dieselbe Vorlage 265-mal zugeordnet.

Für eine Verkehrssimulation wäre der nächste Entscheidungspunkt die Behandlung der noch fehlenden Tagebücher und die Verkehrsmittelwahl. Ein weiterer Suchalgorithmus für Haushaltsgrößen würde keines dieser Probleme unmittelbar beheben.

## Was die Zuordnung schützt

1. **Ausgangslage.** M und Repeat benutzen für diesen Vergleich die gleiche Tagebuchbibliothek und dasselbe einfache Auswahlverfahren. Die Bezeichnung Repeat in den Mobilitätstabellen meint diese neue, ungewichtete Zuordnung. Repeat allein enthielt bisher lediglich Haushaltsprofile.
2. **Tatsächlich gemeinsam erfasste Tage.** Aus 218.097 vorbereiteten MiD-Haushalten bleiben 33.368 vollständig erfasste Haushalte mit 62.572 Personentagen und 170.725 direkten Wegen. Berücksichtigt werden Dienstag bis Donnerstag außerhalb von Feiertagen. Alle Mitglieder müssen im ursprünglichen Haushalt berichtet haben. Nicht belegte Tage und zusammengefasste berufliche Wege werden ausgeschlossen. Eine angegebene Null wird getrennt von einem fehlenden Tag behandelt. Nichtleere Ketten müssen zu Hause beginnen und enden und zeitlich geordnet sein. Als Fahrer eingestufte Personen müssen volljährig sein und einen passenden Führerscheineintrag haben.
3. **Vollständige Tagebücher.** Pro verknüpftem Haushalt liefert genau ein MiD-Haushalt alle Tagebücher. Niemand erhält einen fremden Einzelweg. Die Zuordnung behält Geschlecht, Erwerbstätigkeitsindikator und die drei Altersgruppen der Minderjährigen bei. Für Erwachsene gibt es neben genauen Altersklassen zwei gröbere Stufen bis hin zu 18–64 und 65+. Das Altersprofil der Zielbevölkerung bleibt erhalten. Bei den gröberen Stufen kann der Tagebuchspender eine andere Altersklasse innerhalb der Stufe haben.
4. **Ressourcen.** Für MiD wird bei gleicher Güte eine passende Pkw- und Fahrradzahl bevorzugt. Andernfalls muss die Zahl gleichzeitig beobachteter Fahrer- und Radwege mit den verfügbaren Fahrzeugen vereinbar sein. Bei SynPop fehlt die entsprechende Haushaltsvorgabe. Die Prüfung deckt keine Fahrzeugstandorte zwischen Wegen, keine durchgängige Fahrzeugbelegung bei Zwischenstopps und keine vollständige Abstimmung von Begleitwegen ab.
5. **Vergleichsvarianten.** Weights ändert nur die Auswahl der Tagebücher. Link tauscht nicht erwerbstätige Profile zwischen Haushalten derselben Zelle, wenn beide danach eine exakte Vorlage bekommen. Die Zahl der Kinder in jeder Altersgruppe bleibt dabei je Haushalt gleich. Balance ergänzt Link um die Gewichtung. Natural und Family erlauben darauf aufbauend einen zusätzlichen Tausch zwischen einem nicht erwerbstätigen Erwachsenen unter 65 und einem nicht erwerbstätigen Minderjährigen. Beide entstehenden Haushalte brauchen genaue Vorlagen. Natural verlangt dadurch mehr exakte Treffer. Family verlangt stattdessen eine kleinere Abweichung vom Familienziel in der Zelle.

Es gibt keine unabhängige Prüfung echter Verwandtschaft, gemeinsamer Betreuung oder konkreter Fahrtziele. Die Ausgabe ist eine nachvollziehbare Zuordnung von Tagesabläufen, keine fertig validierte Verkehrssimulation. Die Produktionskonfiguration bleibt unverändert.

## Reproduktion und Ablage

Benötigt werden die [Umgebung und Ergebnisarchive aus N](VARIANT_N_BRAUNSCHWEIG.md#reproduktion-und-dateien) sowie für die Neuberechnung die MiD- und SrV-Projektdaten auf dem freigegebenen Rechner. Die 189 Tests der Pilotverfahren und der zugehörigen Harmonisierung bestanden. Im abschließenden Lauf wurden die Gewichte anhand des Erzeugers der SrV-Tabelle korrigiert. Die Spalte `n_weighted` zählt bereits nur gültige Antworten. Die hier berichteten Werte verwenden diese Spalte direkt. Der Test setzt auf den vorhandenen 30-Sekunden-Zuordnungen aus M und Repeat auf. Der zusätzliche Aufwand für Tagebücher und Prüfung ist separat. Das ist kein Vergleich mit identischer Gesamtlaufzeit.

```powershell
$py = ".venv/Scripts/python.exe"
$env:PYTHONPATH = "$PWD/data/work/hp-deps;$PWD/data/work/gh-deps"
$env:OPENBLAS_NUM_THREADS = "1"
$env:OMP_NUM_THREADS = "1"
$env:MKL_NUM_THREADS = "1"
& $py -m pytest -q tests/test_variant_o.py
& $py -m tools.variant_o_pilot
```

Der letzte Befehl überprüft und bewertet die vorhandenen Tabellen lokal. Für eine vollständige Neuberechnung `--run --host project-server` ergänzen. Für einen erneuten Abgleich der gespeicherten Personenzuordnungen auf dem Projektserver `--audit --host project-server` verwenden. Der Test überträgt für SynPop Haushaltsprofile ohne Originalkennungen nach Alter, Geschlecht und Erwerbstätigkeit sowie Zellpositionen auf den Projektserver. MiD-Einzeldaten, Kennungen und Wege verbleiben dort.

Unter `data/outputs/joint-pilot/variant-o/` enthalten `mean.csv` die Mittelwerte und `paired.csv` die Einzelwerte aller 42 Kombinationen aus Quelle, Verfahren und Startwert. Maßgeblich sind `run-1234-1235-1236.json` und `audit/summary.json`. Sie verweisen auf die zugehörigen Serverordner. Die kürzeren Probeläufe werden nicht für die Auswertung verwendet. Vor dem 23.12.2026 erzeugte Fassungen von `mean.csv` und `paired.csv` enthalten in `family_wape` und `improved_cells` noch die Bewertung gegen die alten Familienziele. Der lokale Bewertungsbefehl oben schreibt beide Dateien neu.

Auf dem Projektserver enthalten die Tabellen `households.parquet` und `members.parquet` die Zuordnung je Instanz und Personenslot. Für Weights steht der Ordner unter `archive` in der Prüfdatei. Im Hauptordner steht der Name ohne Verfahrenszusatz für Balance. Die Unterordner für M, Repeat, Natural und Family tragen den jeweiligen Namen. Link ist die ungewichtete Kontrolle zu Balance. Die Spalten `H_ID` und `P_ID` verweisen gemeinsam auf die ursprünglichen MiD-Wege in `legs.parquet` der Bibliothek. Ein fehlender Verweis bedeutet „kein passendes Tagebuch“. Tage ohne Wege sind mit null Wegen in der Personentabelle erfasst.

Die SynPop-Vorlagen stammen aus [SynPop-DE von Napiontek und Pichler](https://doi.org/10.31235/osf.io/zha8v_v1), [Daten und Lizenz CC BY 4.0](https://synpop.de/data/). Räumliche Zuordnung, Korrekturen und die Verknüpfung mit MiD sind eigene Bearbeitungen.
