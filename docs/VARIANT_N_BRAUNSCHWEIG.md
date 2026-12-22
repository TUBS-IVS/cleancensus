# Variante N in Braunschweig auf 100 m

**Wiederholtes Neuzusammensetzen hilft am meisten.** Bei 30 Sekunden Optimierungszeit unterschreitet Repeat in allen sechs Läufen die bisherige Marke von 13 % Größenfehler. Mit MiD sinkt er von 13,97 % bei M auf 12,59 %, mit SynPop von 13,77 % auf 12,74 %. Die gemeinsame Abweichung von Haushaltsgrößen und Altersstruktur nach Geschlecht fällt von 16,33 auf 13,72 % beziehungsweise von 16,45 auf 13,93 %.

Für synthetische Zellstatistiken ist Repeat mit MiD eine gute Wahl. Wer ursprüngliche Haushaltszusammenhänge für die Wege- oder Fahrzeugmodellierung braucht, sollte die intakten Haushalte beibehalten. Unter den Zeitläufen mit intakten Haushalten liefern bei MiD die zufälligen Suchgruppen aus dem M-Vergleich den niedrigsten gemeinsamen Fehler. Bei SynPop liegt das zeitbegrenzte H+ knapp vorn.

## Vergleich bei gleichem Zeitlimit

Gezeigt sind Mittelwerte der drei Starts in Prozent. Kleine Werte sind besser. Die Kennzahl WAPE summiert alle absoluten Abweichungen über Zellen und Klassen und teilt durch die Zielsumme. Die gemeinsame Kennzahl gewichtet die sechs Haushaltsgrößen und 20 Alters- und Geschlechtsklassen nach ihren Zielsummen. Sie misst die Anpassung an Randsummen. Eine Kreuztabelle über Alter und Haushaltsgröße wird dabei nicht beobachtet.

| Verfahren | MiD Größen | MiD Alter × Geschlecht | MiD gemeinsam | SynPop Größen | SynPop Alter × Geschlecht | SynPop gemeinsam |
|---|---:|---:|---:|---:|---:|---:|
| Zufall aus M | 13,935 | 17,580 | 16,301 | 13,770 | 17,899 | 16,450 |
| Ensemble aus M | 13,958 | 17,606 | 16,326 | 13,798 | 17,902 | 16,463 |
| H+ mit Zeitlimit | 13,952 | 17,602 | 16,322 | 13,783 | 17,884 | 16,445 |
| M | 13,972 | 17,598 | 16,326 | 13,767 | 17,900 | 16,450 |
| Fixed | 14,313 | 17,611 | 16,454 | 14,063 | 17,917 | 16,565 |
| RL | 14,295 | 17,591 | 16,435 | 14,019 | 17,889 | 16,532 |
| Integer | 14,326 | 17,634 | 16,473 | 14,058 | 17,927 | 16,570 |
| Generate | 13,752 | 15,073 | 14,610 | 13,591 | 15,335 | 14,723 |
| GenIP | 13,790 | 15,092 | 14,635 | 13,384 | 15,335 | 14,651 |
| Fusion | 13,730 | 15,101 | 14,620 | 13,327 | 15,302 | 14,609 |
| Loop | 12,592 | 14,366 | 13,744 | 12,745 | 14,623 | 13,964 |
| Repeat | 12,592 | 14,326 | 13,718 | 12,743 | 14,578 | 13,935 |

**Wie viel bringt das Lernen?** Bei gleicher wiederholter Neuzusammensetzung unterscheiden sich Loop und Repeat im Größenfehler im Mittel um weniger als 0,002 Prozentpunkte. Für den gemeinsamen Fehler gewinnt Repeat in allen sechs Paaren knapp, im Mittel um 0,026 Prozentpunkte bei MiD und um 0,030 bei SynPop. Ein großer Teil der Verbesserung gegenüber M ist also schon mit fester Steuerung erreichbar. Drei Starts erlauben keine belastbare Aussage über so kleine Unterschiede außerhalb dieses Tests.

Auch die ganzzahlige Auswahl hilft je nach Quelle unterschiedlich. Bei SynPop senkt GenIP den Größenfehler gegenüber Generate um 0,207 Prozentpunkte. Bei MiD erhöht sich der Fehler um 0,038 Punkte. Ganze Haushalte allein per Integer-Verfahren umzusetzen bringt gegenüber Fixed bei beiden Quellen weniger als 0,02 Prozentpunkte Veränderung.

Unter den historischen Verfahren erzielt A allein bei den Größen 9,525 %, kommt aber auf 29,743 % für Alter × Geschlecht und 22,651 % gemeinsam. B erreicht 12,159 % bei den Größen und 18,271 % gemeinsam. Die Verfahren haben andere Nebenbedingungen und Startpunkte. Repeat mit MiD erzielt im gemeinsamen Fehler den kleinsten Mittelwert der verglichenen Verfahren.

### Einzelne Startwerte

| Quelle | Start | M Größen | Loop Größen | Repeat Größen | M gemeinsam | Loop gemeinsam | Repeat gemeinsam |
|---|---|---:|---:|---:|---:|---:|---:|
| MiD | 1234 | 13,994 | 12,580 | 12,581 | 16,341 | 13,751 | 13,707 |
| MiD | 1235 | 13,908 | 12,576 | 12,572 | 16,309 | 13,757 | 13,724 |
| MiD | 1236 | 14,015 | 12,620 | 12,624 | 16,328 | 13,725 | 13,722 |
| SynPop | 1234 | 13,779 | 12,776 | 12,780 | 16,457 | 13,954 | 13,912 |
| SynPop | 1235 | 13,739 | 12,721 | 12,722 | 16,438 | 13,966 | 13,940 |
| SynPop | 1236 | 13,784 | 12,738 | 12,728 | 16,456 | 13,973 | 13,952 |

## Was sich durch die Neuzusammensetzung ändert

Bei MiD verändert Repeat im Mittel die Alters- oder Geschlechtszusammensetzung von 18.500 der 136.610 Haushalte (13,5 %), bei SynPop von 17.252 (12,6 %). Die Größe ändert sich bei 8.633 beziehungsweise 6.737 Haushalten. Zusätzlich können ganze Haushalte räumlich wechseln. Diese Zahlen sind keine Anzahl real umgezogener Personen.

Bei MiD steigt die Abweichung des Seniorenstatus gegenüber M von 8,773 % auf 8,793 %. Der Gebäudeindikator verbessert sich von 9,603 % auf 9,529 %. Bei SynPop verbessern sich beide von 8,612 % auf 8,514 % beziehungsweise von 10,938 % auf 10,748 %. Die Einwohnerfehler bleiben gegenüber M exakt gleich, im Mittel 2,552 % für MiD und 2,483 % für SynPop.

Die Karte zeigt je 100-m-Zelle die mittlere Änderung der Summe absoluter Fehler über die drei Starts. Sie gewichtet auch große Abweichungen in dicht besiedelten Gebieten mit ihrem tatsächlichen Umfang. Die Farben geben absolute Änderungen an, keine Prozentwerte. Die Karte wird beim Auswerten als `data/outputs/joint-pilot/variant-n/karte.png` gespeichert.

Über die drei Starts verbessert sich bei MiD der Größenfehler im Mittel in rund 1.398 Zellen und steigt in 396. Bei SynPop sind es 1.162 und 378. Der gemeinsame Fehler verbessert sich im Mittel in 3.962 Zellen bei MiD und in 3.990 bei SynPop. Er steigt in 441 beziehungsweise 409 Zellen. In den übrigen Zellen bleibt er bis auf Rundungsabweichungen gleich.

## Wo die Größenfehler herkommen

Die Tabelle zeigt den relativen Fehler in der jeweiligen Klasse. Die Spalten „Beitrag“ geben an, wie viele Prozentpunkte diese Klasse zum gesamten Größenfehler von Repeat beiträgt.

| Haushaltsgröße | MiD M | MiD Repeat | Beitrag MiD | SynPop M | SynPop Repeat | Beitrag SynPop |
|---|---:|---:|---:|---:|---:|---:|
| 1 | 7,93 % | 7,60 % | 3,89 | 8,02 % | 7,79 % | 3,99 |
| 2 | 6,77 % | 5,86 % | 1,68 | 6,31 % | 5,63 % | 1,62 |
| 3 | 24,92 % | 21,29 % | 2,16 | 23,30 % | 20,50 % | 2,08 |
| 4 | 37,36 % | 32,12 % | 2,28 | 37,76 % | 34,61 % | 2,45 |
| 5 | 84,19 % | 76,05 % | 1,55 | 83,73 % | 76,07 % | 1,55 |
| 6 und mehr | 130,51 % | 125,18 % | 1,03 | 133,87 % | 127,85 % | 1,05 |

**Drei- und Vierpersonenhaushalte** tragen zusammen bei MiD rund 0,74 und bei SynPop 0,51 Prozentpunkte zur Verbesserung gegenüber M bei. Damit erklären sie etwa die Hälfte des Gewinns. Einpersonenhaushalte verursachen wegen ihrer Häufigkeit weiterhin den größten absoluten Fehlerbeitrag.

In der Klasse 6+ beträgt die Zielsumme nur rund 1.125 Haushalte. Ein räumlich falsch zugeordneter Haushalt kann gleichzeitig als Überschuss am einen und als Defizit am anderen Ort zählen. Deshalb können relative Abweichungen über 100 % liegen. Schon mit festen Kilometerbeständen und einfachen Kapazitätsgrenzen beträgt die optimistische Untergrenze für diese Klasse 73,73 % bei MiD und 88,06 % bei SynPop.

## Wie weit die Rechnung noch kommen kann

Für jede Zelle liegt aus G/H bereits die kleinste theoretische Größenabweichung bei festen Personen- und Haushaltszahlen sowie den Mindestgrößen der Erwerbstätigen vor. Aus H+ kommt eine strengere Untergrenze mit festem Größenbestand pro Kilometerquadrat. Sie lässt anteilige Haushalte zu und bleibt daher optimistisch.

Für Alter und Geschlecht berechnet dieser Vergleich eine zusätzliche Untergrenze. Ein Transportproblem ordnet die vorhandenen Personen jeder Alters- und Geschlechtsklasse den Zellen ihres Quadrats mit den vorgegebenen Einwohnerzahlen zu. Dabei dürfen sich Haushalte frei auflösen. Das Modell ignoriert Erwerbsprofile, Familienbeziehungen und Gebäude. Die beiden Untergrenzen müssen nicht gleichzeitig erreichbar sein.

Bei den Größenklassen wird zusätzlich einzeln geprüft, wie weit ihr Bestand pro Kilometerquadrat reicht. Ein Haushalt mit sechs oder mehr Mitgliedern braucht zum Beispiel mindestens fünf Menschen mehr als ein Einpersonenhaushalt. Eine Zelle mit zehn Haushalten und 14 Personen kann also keinen solchen Haushalt aufnehmen. Das Klassenmodell berücksichtigt diese Obergrenzen, ohne alle Bedingungen der anderen Größenklassen gleichzeitig zu erzwingen.

| Quelle | Größen, freie Bestände | Größen, feste Kilometerbestände | Alter × Geschlecht | Gemeinsam |
|---|---:|---:|---:|---:|
| MiD | 10,75 % | 11,76 % | 11,68 % | 11,71 % |
| SynPop | 10,01 % | 11,98 % | 11,76 % | 11,84 % |

Unter den aktuellen Vorgaben verbleiben gegenüber Repeat bei den Größen höchstens 0,83 Prozentpunkte bei MiD und 0,76 bei SynPop. Bei Alter × Geschlecht beträgt der rechnerische Spielraum 2,65 beziehungsweise 2,81 Prozentpunkte.

## Was die acht neuen Varianten machen

Alle starten mit der H-Belegung desselben Startwerts. Sie verwenden die lokale H+-Suche für Tausche ganzer Haushalte. In einem ersten Durchgang laufen 32 Suchrunden, anschließend kürzere Durchgänge, bis die Zeit abläuft. Die neuen Verfahren bilden zwei Gruppen.

| Variante | Was sie zusätzlich ausprobiert |
|---|---|
| Fixed | Kontrolllauf mit fester Gewichtung und zufällig zusammengestellten Zellgruppen |
| RL | Die Suche lernt durch Belohnungen, welche von vier Einstellungen für das jeweilige Gebiet günstiger ist |
| Integer | Eine ganzzahlige Optimierung wählt gleichzeitig ausführbare Tausche ganzer Haushalte aus |
| Generate | Neu zusammengesetzte Haushalte mit paarweise ausgeglichenen Größenänderungen und einem Durchgang für Alter und Geschlecht |
| GenIP | Wie Generate, mit einer gemeinsamen ganzzahligen Auswahl der Größenänderungen im Kilometerquadrat |
| Fusion | Erst ganze Haushalte per Optimierung tauschen, dann GenIP und gelernte Suchsteuerung |
| Loop | Start mit GenIP, danach wiederholt lokale Suche und Neuzusammensetzung mit festen Suchregeln |
| Repeat | Wie Loop mit gelernter Suchsteuerung |

Die letzten beiden Verfahren sind Folgeversuche zur ersten Serie. Für die Wirkung des Lernens sind RL gegen Fixed sowie Repeat gegen Loop die direkten Vergleiche. Jeder Lauf lernt unabhängig von den anderen. Das tabellarische Q-Learning unterscheidet kleine und große Gebiete sowie den Erfolg des letzten Schritts. Die vier Aktionen verändern die Gewichtung der Größenfehler und die Gruppierung der Zellen. Die Belohnung berücksichtigt die Verbesserung bei Größen, Alter × Geschlecht, Seniorenstatus und Gebäudeindikator.

Die ganzzahlige Optimierung entscheidet für ein ganzes Kilometerquadrat über eine begrenzte Menge von Vorschlägen. Sie darf nur gleichzeitig verträgliche Änderungen übernehmen. Sie erhält die Einwohnerzahl je Zelle und die Größensummen je Kilometerquadrat. Für ganze Vorlagen sind höchstens drei ausgehende Tauschvorschläge pro Zelle zugelassen. Mehrere Änderungen können sich gegenseitig ausgleichen. Ein Zeit- oder Knotenlimit kann die Lösung eines Teilproblems vorzeitig beenden. Ohne zulässige Verbesserung bleibt der bisherige Stand bestehen. Das Verfahren liefert kein Zertifikat für das globale Optimum.

## Was die Haushaltsprofile aussagen

Die Grundlage sind Häufigkeiten aus den tatsächlich zugeordneten Vorlagen derselben Quelle, getrennt nach Zahl der Erwerbstätigen und Haushaltszusammensetzung in fünf Altersgruppen (0–17, 18–29, 30–49, 50–64, ab 65). Die Ziehung bevorzugt häufige Kombinationen. Ein verändertes Profil braucht in dieser Einteilung ein beobachtetes Vorbild mit mindestens einer erwachsenen Person. Die Bewertung erfolgt feiner, in zehn Altersklassen je Geschlecht. Das ist ein empirisches generatives Modell.

* Zur Größenkorrektur kann das Verfahren innerhalb einer Zelle eine nicht erwerbstätige Person einem anderen Haushalt zurechnen. Wie viele Personen und welche Alters- und Geschlechtsklassen die Zelle enthält, bleibt dabei gleich.
* Für die Alterskorrektur können zwei Haushalte aus unterschiedlichen Zellen desselben Kilometerquadrats Profile nicht erwerbstätiger Personen austauschen. Dieser Schritt darf den Altersfehler in keiner der beiden Zellen vergrößern. Die anschließende Suche mit ganzen Haushalten darf einzelne Zellen wieder verschlechtern.
* Die ursprünglich als erwerbstätig eingestuften Personen bleiben ihren Haushalten zugeordnet. MiD verwendet die bisherigen Erwerbscodes, SynPop den bisherigen Näherungswert. Der Seniorenstatus und die Gebäudegruppe eines Haushalts bleiben erhalten. Die Obergrenze beträgt sechs Personen bei MiD und acht bei SynPop.

Die Ergebnisse sind **synthetische Häufigkeiten je Haushaltsinstanz**. Die Kontrolle stellt keine Verwandtschaft, Betreuung, Fahrerlaubnis, Tageswege oder gemeinsam genutzten Fahrzeuge der neu zusammengesetzten Mitglieder sicher. Die gespeicherten Zuordnungen benötigen bei diesen Verfahren immer auch die Profiländerungen. Für eine Verkehrssimulation wäre eine gesonderte Zuordnung kompletter Personen samt Wegen und eine Überprüfung der Haushaltsbeziehungen nötig. Der Produktionsstand bleibt unverändert.

## Vergleich und Kontrollen

* 5.132 Braunschweiger 100-m-Zellen, 160 Kilometerquadrate mit Haushalten, 136.610 Haushalte und 249.694 Personen in Haushalten. Für die ausgewiesenen Fehler kommen 3.126 unveränderte separat modellierte Personen hinzu.
* Alle Vergleiche beziehen sich auf die festen H-Belegungen der Startwerte 1234, 1235 und 1236 je Quelle. Einwohner- und Haushaltszahl bleiben je 100-m-Zelle genau auf diesem Ausgangsstand. Ein bereits vorhandener Abstand zum Zensus bleibt damit bestehen. Alter und Geschlecht sind Zielgrößen wie in [M](VARIANT_M_BRAUNSCHWEIG.md).
* Je Zelle sind die Erwerbstätigen nach Altersgruppe und Geschlecht sowie die Häufigkeiten der Haushalte nach Erwerbstätigenzahl geschützt. Die Summen aller kontrollierten Merkmale je Kilometerquadrat bleiben erhalten. Die vier Fehlergruppen Größen, Alter × Geschlecht, Seniorenstatus und Gebäude dürfen sich pro Quadrat gegenüber H nicht verschlechtern.
* Für jedes Verfahren zählen 30 Sekunden ab H einschließlich Modellanpassung, Vorschlägen und eigentlicher Optimierung. Das Einlesen, gemeinsame Aufbereiten und Kompilieren an künstlichen Daten sowie Speichern und Kontrollieren liegen außerhalb. Später fertig gewordene Vorschläge werden verworfen. Die vier Zeitvergleiche aus M stammen aus den überprüften Archiven mit gleichen Eingaben und Zeitlimits. A bis H und das ursprüngliche H+ stehen mit ihren abweichenden Budgets separat in den vollständigen Tabellen.
* Pro Quelle wurde derselbe Rechner wie bei M verwendet. MiD lief mit 16 parallelen Aufgaben auf dem Projektserver, SynPop lokal mit zehn. Der Vergleich innerhalb einer Quelle ist aussagekräftiger als ein direkter Geschwindigkeitsvergleich der Quellen. Die drei Starts messen Stabilität am selben Ort. Die Optimierung und Auswertung verwenden dieselben Zensusziele. Für andere Städte und tatsächliche Familien lässt sich daraus keine Treffergenauigkeit ableiten.
* Im ersten MiD-Versuch hat Fusion das Zeitlimit für die Abdeckung aller Gebiete überschritten. Der Versuch wurde komplett verworfen. Bei MiD wurde die Zeit je ganzzahligem Teilproblem auf 0,05 s begrenzt, bei SynPop auf 0,22 s. Die Grenze für das Gesamtverfahren bleibt gleich. Meldet der Löser Unzulässigkeit, prüft das Programm die unveränderte Belegung gegen die Gleichungen und wiederholt bei gültigem Ausgangsstand den Versuch ohne Vorvereinfachung.
* Jede Änderung wird aus der gespeicherten Zuordnung und den Differenzen der Alters- und Geschlechtsklassen rekonstruiert. MiD-Einzelangaben bleiben auf dem Projektserver. Lokal landen bei MiD ausschließlich Zellaggregate und Laufstatistiken. Die ursprünglichen Vorlagen beider Quellen bleiben unverändert.

Die 48 neuen und 24 archivierten Zeitläufe decken alle 160 belegten Quadrate ab. Einschließlich Auslaufen der Rechenaufgaben lagen die gemessenen Zeiten zwischen 30,003 und 30,172 Sekunden. Keine später fertig gewordene Änderung wurde verwendet. Von 5.760 geplanten ganzzahligen Teilproblemen hatten 202 keine wirksamen Kandidaten. In 205 Fällen fehlte nach dem Zeit- oder Knotenlimit eine Lösung, davon 201 bei MiD. In 1.969 Fällen stand beim Erreichen eines Limits eine verwendbare Lösung zur Prüfung bereit. Vier Versuche lieferten nach Abschalten der Vorvereinfachung eine Lösung. Die 174 Tests der Pilotverfahren und der zugehörigen Harmonisierung bestanden.

## Reproduktion und Dateien

Vorausgesetzt werden die H-, H+- und M-Archive, die [Umgebung von M](VARIANT_M_BRAUNSCHWEIG.md#reproduktion) und der Zugang zum MiD-Projektserver. Die folgenden Befehle starten die Hauptserie und die beiden Folgeversuche. Für eine erneute Auswertung vorhandener Ergebnisse genügt der letzte Aufruf nach dem Einrichten der Umgebung. Die Vergleiche sind nach Quelle, Versuch und Startwert getrennt wiederaufnehmbar. Bei einem Zeitlimit kann die Zahl abgeschlossener Schritte zwischen Läufen schwanken.

```powershell
$py = ".venv/Scripts/python.exe"
$env:PYTHONPATH = "$PWD/data/work/hp-deps;$PWD/data/work/gh-deps"
$env:OPENBLAS_NUM_THREADS = "1"
$env:OMP_NUM_THREADS = "1"
$env:MKL_NUM_THREADS = "1"
& $py -m pytest -q tests/test_variant_m.py tests/test_variant_n.py
& $py -m tools.variant_n_pilot --source both --sample --host project-server
& $py -m tools.variant_n_pilot --source mid --seed 1234 1235 1236 --workers 16 --host project-server
& $py -m tools.variant_n_pilot --source synpop --seed 1234 1235 1236 --workers 10
foreach ($arm in "Repeat", "Loop") {
    & $py -m tools.variant_n_pilot --source mid --seed 1234 1235 1236 --workers 16 --host project-server --followup $arm
    & $py -m tools.variant_n_pilot --source synpop --seed 1234 1235 1236 --workers 10 --followup $arm
}
& $py -m tools.variant_n_pilot --source cached --seed 1234 1235 1236
```

Die lokalen Ergebnisse liegen unter `data/outputs/joint-pilot/variant-n/`. Start 1234 liegt direkt dort, 1235 und 1236 in den jeweiligen `seed-…`-Ordnern. `repeat/` und `loop/` enthalten die getrennt berechneten Folgeversuche. `sample/` gehört ausschließlich zum Probelauf.

| Datei | Inhalt |
|---|---|
| `paired_runs.csv`, `mean.csv` | Alle zwölf Verfahren mit gleichem Zeitlimit und ihre Mittelwerte |
| `floors.csv`, je Quelle `bounds.csv` | Optimistische Fehleruntergrenzen für die Stadt und je Kilometerquadrat |
| `karte.png` | Änderung der mittleren Zellfehler von M zu Repeat |
| Je Start `metrics.csv`, `mobility.csv`, `proxy.csv`, `city.csv` | Historische und neue Kennzahlen einschließlich separater Bevölkerung und Mobilitätskontrollen |
| Je Quelle `size_classes.csv`, `errors.parquet`, `vs_m.csv` | Größenklassen, absolute Zellfehler und Zahl der verbesserten bzw. verschlechterten Zellen |
| `Repeat_MiD_including_residual.parquet`, `Repeat_SynPop_including_residual.parquet` | Vollständige 100-m-Zelltabellen von Repeat mit der separat modellierten Bevölkerung |
| Je Lauf `run.json` | Zeiten, Zahl und Art der Änderungen, Modellaktivität, Solverstatus und Prüfsummen |

Die SynPop-Vorlagen stammen aus [SynPop-DE von Napiontek und Pichler](https://doi.org/10.31235/osf.io/zha8v_v1), [Daten und Lizenz CC BY 4.0](https://synpop.de/data/). Räumliche Zuordnung und Neuzusammensetzung sind eigene Bearbeitungen.
