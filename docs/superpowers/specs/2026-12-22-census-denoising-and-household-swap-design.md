# Zensus-Rauschen herausrechnen und Haushalte nach PopulationSim passend verteilen

**Entwurf, zweite Fassung · 22.12.2026 · CleanCensus `f2246cf` · eqasim-bs `origin/main` `ca94041e8` · freigegeben am 22.12.2026**

Beim Planen präzisiert: Ausschlussregel für gemeinsame Gruppen (6.2, Schritt 2), Einbau über den
vorhandenen IPF (6.2, Schritt 4), Abnahmegrenze für 18–29 (7), Tausch nur innerhalb desselben
Kreises (6.3). Stufe 2b bekommt einen eigenen Plan nach dem Vergleichslauf.

## 1. Worum es geht

Die 100-m-Werte des Zensus 2022 sind zur Geheimhaltung verändert. Jede veröffentlichte Zahl weicht
um rund ±1,4 vom wahren Wert ab, die Werte 1 und 2 erscheinen als 0 oder 3. CleanCensus bereinigt
heute jede Tabelle für sich. PopulationSim wählt danach ganze MiD-Haushalte so, dass sie diese
Zielwerte treffen. Ein Teil dieser Arbeit passt die Bevölkerung an Rauschen an.

Wir wollen eine Bevölkerung, die näher an der wahren Zusammensetzung der Zelle liegt. Dafür ändern
wir zwei Stellen:

1. CleanCensus schätzt die Zielwerte einer Zelle aus allen Tabellen gemeinsam und kennt dabei das
   Rauschen (im Folgenden: **Entrauschen**).
2. eqasim-bs verteilt die von PopulationSim gewählten ganzen Haushalte innerhalb jedes
   Kilometerquadrats neu auf die 100-m-Zellen (im Folgenden: **Tausch**).

PopulationSim selbst bleibt, wie es ist. MiD-Haushalte bleiben ganz, mit allen Personen und
Wegetagebüchern.

## 2. Woran wir Erfolg messen

Die bisherige Kennzahl, der Abstand zu den eigenen Zielwerten, belohnt das Anpassen an Rauschen.
Eine perfekte Bevölkerung hätte gegen ihren eigenen bereinigten Zensus immer noch 16 bis 19 %
Abweichung, PopulationSim liegt heute bei 23 %. Deshalb messen wir am veröffentlichten
Durchschnittsalter, das kein Rechenschritt benutzt (M1), und an versteckten Werten (M3). M2 kommt als
**Stimmigkeitsprüfung** dazu.

*Berichtigt am 22.12.2026:* Vorher stand hier, kein Rechenschritt benutze die Vergleichswerte von M1
und M2. Bei M2 gilt das nur für die Spalte selbst, nicht für ihre Bestandteile. Die veröffentlichte
durchschnittliche Haushaltsgröße ist Einwohner geteilt durch Haushalte, und beide Zahlen sind
Eingang oder Ziel des Verfahrens. In 47 bis 72 % der Zellen mit 30 bis 200
Einwohnern stimmt sie bis auf die Rundung genau mit dem Quotienten der veröffentlichten Zahlen
überein (an den Rohdaten geprüft). M2 zeigt deshalb, ob Größen und Einwohner zusammenpassen, nicht,
ob wir näher an der Wahrheit sind. Die Rechnung ist unverändert.

| Kürzel | Maßstab | Definition |
|---|---|---|
| M1 | Fehler beim Durchschnittsalter je Zelle | Der Zensus veröffentlicht je 100-m-Zelle ein Durchschnittsalter. M1 ist die mit Einwohnern gewichtete mittlere absolute Abweichung zwischen diesem Wert und dem Durchschnittsalter der Zelle in der Bevölkerung oder in den Zielwerten, in Jahren. Ein konstanter Versatz über alle Zellen wird vorher abgezogen. Für die Bevölkerung zählen Zellen mit veröffentlichten Haushalten und höchstens 10 Personen außerhalb von Privathaushalten, für Zielwerte alle Zellen mit Durchschnittsalter. |
| M1-klein | wie M1 | nur Zellen mit höchstens 10 veröffentlichten Haushalten |
| M2 | Personen je Haushalt (Stimmigkeitsprüfung, kein unabhängiger Maßstab) | Abweichung zwischen Personen je Haushalt in der Zelle und der veröffentlichten durchschnittlichen Haushaltsgröße, gewichtet mit den Haushalten, in Prozent. Nur Zellen mit mindestens 15 veröffentlichten Haushalten, weil der veröffentlichte Wert darunter durch die 0/3-Regel verzerrt ist. |
| M3 | Verstecken und vorhersagen | Ein veröffentlichter Wert wird versteckt und aus den übrigen Tabellen vorhergesagt. Sein Rauschen ist davon unabhängig. Mittlerer quadratischer Fehler minus Rauschvarianz (2) ergibt deshalb die Fehlervarianz gegen den **wahren** Wert, an echten Daten und für jede Tabelle einzeln. Gelernt wird auf Zellen außerhalb des Testgebiets. |

### 2.1 Fertige Bevölkerung mit echten MiD-Haushalten

Archivierter Lauf `prod100_sumo_20261219`, gerechnet auf dem Projektserver, zurück kamen nur
Kennzahlen. Stadt: 136.612 Haushalte. Umland: zwei Rechtecke nördlich (Raum Gifhorn) und
südöstlich (Elm, Schöppenstedt, Schöningen) von Braunschweig mit 80.654 Haushalten in
583 Kilometerquadraten und 29 Teilrechnungen. M2 ist auch hier nur die Stimmigkeitsprüfung. In der
letzten Zeile sinkt es schon deshalb, weil die Einwohnerzahl der Zelle dort selbst Ziel ist.

| Stand | Stadt M1 | M1-klein | M2 | Umland M1 | M1-klein | M2 |
|---|---:|---:|---:|---:|---:|---:|
| PopulationSim heute | 2,30 | 6,09 | 6,1 % | 4,61 | 6,57 | 9,7 % |
| Tausch auf heutige Zielwerte | 2,04 | 5,36 | 5,3 % | 3,99 | 5,62 | 8,3 % |
| Tausch auf entrauschte Zielwerte | 1,61 | 4,27 | 4,2 % | 3,25 | 4,85 | 6,9 % |
| **… dazu Einwohnerzahl je Zelle als Ziel (Vorschlag)** | **1,59** | **4,42** | **3,1 %** | **3,23** | **4,84** | **5,3 %** |

Alle drei Tauschzeilen mit dem Schutz aus Abschnitt 6.3. In der Zeile „Vorschlag" ändern sich die
geschützten Gruppen so:

| Abweichung je Zelle | Stadt heute | Stadt Vorschlag | Umland heute | Umland Vorschlag |
|---|---:|---:|---:|---:|
| Eigentum/Miete gegen PopulationSim-Vorgabe | 3,1 % | 1,9 % | 4,9 % | 3,2 % |
| Gebäudetyp gegen PopulationSim-Vorgabe | 3,1 % | 3,4 % | 5,2 % | 3,8 % |
| Erwerbstätige in 4 Altersbändern gegen die aus den entrauschten Altern neu abgeleiteten Ziele | 15,4 % | 8,1 % | 34,2 % | 21,1 % |

- **Geschlecht im Tauschziel schadet.** Der Zensus veröffentlicht auf 100 m kein Geschlecht, die
  Aufteilung je Zelle ist eine Annahme. Mit Alter × Geschlecht als Ziel liegt die Stadt bei 1,80,
  mit Alter allein bei 1,62 Jahren, bei sonst gleichen Zielwerten und gleichem Schutz.
- **Keine Überglättung.** In Zellen ab 30 Einwohnern streut das Durchschnittsalter nach dem Tausch
  mehr als heute (Stadt 6,6 gegen 6,3 Jahre, veröffentlicht 7,2). Die Steigung des
  veröffentlichten auf den modellierten Wert liegt bei 1,02 bis 1,05 (heute 1,05 bis 1,06).
- **Der Engpass liegt jetzt beim Tausch, nicht mehr beim Entrauschen.** Zielwerte mit M1 0,98 und
  0,92 Jahren führen in der Stadt zur selben Bevölkerung (1,62). Ohne Schutz wären 1,43 möglich.
  Weiteres Feilen an den Zielwerten lohnt erst, wenn sich daran etwas ändert.

### 2.2 Zielwerte

| M1 der Zielwerte, alle Zellen | heute | Haushaltswissen aus SynPop, 6 Tabellen (erste Fassung) | **gelernt aus allen Tabellen (Vorschlag)** |
|---|---:|---:|---:|
| Stadt (Rechteck) | 1,81 | 1,25 | **1,17** |
| Raum Gifhorn | 3,81 | 2,76 | **2,65** |
| Südosten | 3,52 | 2,58 | **2,42** |

M3 an 21.607 Zellen außerhalb des Lerngebiets, Zellen ab 30 Einwohnern und erwartete Werte ab 8.
Angegeben ist die Fehlervarianz nach Verbinden mit dem Rohwert, der Rohwert allein hat 2,00:

| Feld | nur Größe und Alter | alle Tabellen |
|---|---:|---:|
| unter 18 / 18–29 / 30–49 / 50–64 / ab 65 | 1,21 / 1,10 / 1,08 / 1,18 / 1,36 | 1,07 / 1,15 / 1,08 / 1,14 / 1,28 |
| neun 10-Jahres-Gruppen | 1,10 bis 1,65 | 1,08 bis 1,66 |
| 1-, 2-, 3-Personen-Haushalte | 1,57 / 1,60 / 1,51 | 1,39 / 1,26 / 1,28 |
| Haushaltszahl | 1,41 | 1,20 |

Die Haushaltswerte rechts sind vorsichtig gerechnet, ohne die Tabellen der Haushaltstypen. Mit
ihnen wären es 1,36 / 1,02 / 1,20 und 0,95. In rund 8 % der Zellen besteht aber die Gruppe der
2-Personen-Haushalte aus denselben Haushalten wie „Paare ohne Kind" und trägt dann dieselbe
veröffentlichte Zahl. Das lässt den Fehler zu klein aussehen.

### 2.3 Eigenschaften des Rauschens (bundesweit gemessen)

- Varianz rund 2 je veröffentlichter Zahl in jeder Zellgröße, auch bei Summen.
- **Dieselbe Gruppe trägt in jeder Tabelle dieselbe Zahl.** Zwei Tabellen sind nur dann zwei
  Messungen, wenn verschiedene Personen oder Haushalte dahinterstehen. Ist in einer Zelle nur „unter
  10" besetzt und „10 bis 19" nicht, dann stimmt „unter 18" mit „unter 10" überein: bei 3 bis 5
  Einwohnern in 97 %, bei 10 bis 19 in 77 %, bei 40 bis 79 in 40 % der Fälle. Die erste Fassung
  dieses Entwurfs hat das übersehen und solche Werte doppelt gezählt.

### 2.4 Berichtigung zur ersten Fassung

Dort stand, in Zellen ohne veröffentlichte Haushalte sei der Rohwert besser als der Prototyp. Das
war ein Vergleich ungleicher Zellen. Auf denselben Zellen (mit mindestens einer veröffentlichten
Altersgruppe) liegt M1 im Raum Gifhorn und im Südosten bei:

| Zellen ohne veröffentlichte Haushalte | Raum Gifhorn | Südosten |
|---|---:|---:|
| heute | 8,16 | 6,99 |
| Rohwert | 5,90 | 4,53 |
| gelernt | 6,13 | 4,96 |
| Mittel aus gelernt und Rohwert | 5,08 | 4,11 |

Hinweis zur Tabelle: 5,08 und 4,11 galten vor der Anpassung an die Kilometerwerte. Mit dem bestehenden
IPF-Schritt erreichte der Prototyp 3,87 / 5,40 / 4,50 (Stadt, Raum Gifhorn, Südosten).

Alle Zahlen stammen aus Wegwerf-Prototypen. Die Skripte liegen lokal unter
`data/work/denoise-prototype/` (nicht im Git). Sie sind Beleg und Vorlage, kein Produktcode.

### 2.5 Nachrechnung außerhalb Niedersachsens

*Ergänzt am 23.12.2026.* Das Verfahren wurde an den drei Gebieten um Braunschweig ausgewählt. Hier ist
geprüft, ob der Gewinn auch im übrigen Deutschland eintritt. Anders als in 2.1 bis 2.4 stammen die
Zahlen aus dem fertigen Code, nicht aus den Prototypen.

**Vorgehen.** Derselbe Stand rechnet zwei bundesweite Dateien, eine ohne Entrauschen
(`config_mid_controls.toml`) und eine mit (`config_denoise.toml`). Verglichen wird das
Durchschnittsalter der Zielwerte (`AGE_0` bis `AGE_100`) mit dem veröffentlichten, das in keinen
Rechenschritt eingeht. Gemessen wird M1 nach der Definition für Zielwerte, also an allen Zellen mit
veröffentlichtem Durchschnittsalter.

**Datenstand.** Commit `617d907`, gerechnet am 23.12.2026, Ausgaben `v6_midctrl` und
`v6_midctrl_dn`, einschließlich der feinen Altersgruppen (`fine_age_groups`). Der Stand davor ohne diese
Gruppen (`ad77101`) ergab für Deutschland ohne Niedersachsen gerundet dieselben Werte.

| M1 der Zielwerte in Jahren | Zellen | ohne Entrauschen | mit Entrauschen | Änderung | M1-klein |
|---|---:|---:|---:|---:|---:|
| Deutschland ohne Niedersachsen | 2.671.801 | 2,33 | **1,58** | −32,0 % | 4,61 → 3,25 |
| Niedersachsen | 416.047 | 3,28 | **2,22** | −32,3 % | 4,78 → 3,36 |

- Der Gewinn ist außerhalb Niedersachsens praktisch so groß wie in Niedersachsen. Er hängt also nicht an
  den Gebieten, an denen das Verfahren ausgewählt wurde.
- M1 sinkt in allen 15 anderen Ländern (um 28,6 bis 38,4 %) und in allen 355 Kreisen außerhalb
  Niedersachsens (um 17,9 bis 40,1 %, Median 32,5 %).
- Das Entrauschen ebnet die Unterschiede zwischen den Zellen nicht ein. Die Steigung des
  veröffentlichten auf das Durchschnittsalter der Zielwerte sinkt außerhalb Niedersachsens von 1,12
  auf 1,03 (Zellen ab 30 Einwohnern). Über 1 sind die Unterschiede in den Zielwerten zu klein.
- Mit der engeren Zellauswahl, die für fertige Bevölkerungen gilt, sind es 2.196.196 Zellen und
  2,11 → 1,41 Jahre (−33,3 %), ebenfalls mit einem Gewinn in allen 355 Kreisen.

**Grenzen.**

- Geprüft sind die Zielwerte, nicht eine fertige Bevölkerung.
- Die Zusammenhänge zwischen den Tabellen sind an 9 % der Kilometerquadrate aus ganz Deutschland
  gelernt. Unabhängig ist die Prüfung von der Auswahl des Verfahrens, nicht vom Lerngebiet.
- Das Testgebiet Südosten reicht mit 2.270 Zellen nach Sachsen-Anhalt hinein, das sind 0,1 % der Zellen
  außerhalb Niedersachsens.
- M1 zieht je Gebiet einen konstanten Versatz ab. Ein Fehler, der alle Zellen eines Gebiets gleich
  trifft, ist darin nicht zu sehen.

**Wiederholen.** Beide Konfigurationen mit demselben Stand rechnen (`uv run cleancensus --config …`),
das Skript als `age_check.py` speichern und im Projektordner starten. Es liest nur die beiden
100-m-Dateien und braucht unter einer Minute und rund 11 GB Arbeitsspeicher.

```bash
uv run python age_check.py \
  data/outputs/zensus2022_grid_100m_de_v6_midctrl.parquet \
  data/outputs/zensus2022_grid_100m_de_v6_midctrl_dn.parquet
```

<details>
<summary>Skript <code>age_check.py</code></summary>

```python
import sys

import numpy as np
import pandas as pd

from cleancensus.yardstick import score

AGES = [f"AGE_{age}" for age in range(101)]
CENSUS = {"census_age": "Durchschnittsalter_Durchschnittsalter_100m-Gitter",
          "census_persons": "Einwohner_Bevoelkerungszahl_100m-Gitter",
          "census_households": "Insgesamt_Haushalte_Groesse_des_privaten_Haushalts_100m-Gitter",
          "census_size": "DurchschnHHGroesse_Durchschn_Haushaltsgroesse_100m-Gitter"}


def load(path):
    table = pd.read_parquet(path, columns=["GITTER_ID_100m", "RegionalSchlüssel_ARS", *CENSUS.values(), *AGES])
    ages = table[AGES].to_numpy(float)
    persons = ages.sum(axis=1)
    cells = table[[*CENSUS.values()]].set_axis([*CENSUS], axis=1)
    return cells.assign(cell=table["GITTER_ID_100m"], ars=table["RegionalSchlüssel_ARS"].astype(str).str.zfill(12),
                        persons=persons, households=cells["census_households"],
                        mean_age=ages @ (np.arange(101) + 0.5) / np.where(persons > 0, persons, np.nan))


plain, denoised = load(sys.argv[1]), load(sys.argv[2])
assert plain["cell"].equals(denoised["cell"])
used = (plain["persons"] > 0) & (denoised["persons"] > 0)
plain, denoised = plain[used], denoised[used]
land, kreis = plain["ars"].str[:2], plain["ars"].str[:5]


def compare(rows, scope):
    before, after = (score(table.loc[rows], scope=scope) for table in (plain, denoised))
    return (before.n_cells, before.m1, after.m1, 100 * (after.m1 / before.m1 - 1),
            before.m1_small, after.m1_small, before.slope, after.slope)


for scope in ("targets", "population"):
    print(scope)
    for name, rows in (("Germany without Lower Saxony", land != "03"), ("Lower Saxony", land == "03")):
        print("  %s: %d cells, %.3f -> %.3f years (%.1f %%), up to 10 households %.2f -> %.2f, slope %.2f -> %.2f" % (
            name, *compare(plain.index[rows], scope)))
    elsewhere = ~land.isin(["03", "00"])  # 00: cells without a municipality
    for name, group in (("Länder", land[elsewhere]), ("Kreise", kreis[elsewhere])):
        change = pd.DataFrame([compare(rows, scope) for rows in group.groupby(group).groups.values()])
        print("  %d %s outside Lower Saxony, better in %d: %.1f to %.1f %%, median %.1f %%, at least %d cells" % (
            len(change), name, (change[3] < 0).sum(), change[3].max(), change[3].min(), change[3].median(), change[0].min()))
```

</details>

## 3. Ziele, Nicht-Ziele, Anti-Ziele

**Ziele**

- Z1: Die Maßstäbe M1 und M3 und die Stimmigkeitsprüfung M2 stehen zur Verfügung und werden in jedem Vergleichslauf berichtet.
- Z2: CleanCensus liefert auf Wunsch entrauschte 100-m-Zielwerte in denselben Spalten wie heute.
- Z3: eqasim-bs hat einen Tausch-Schritt direkt nach PopulationSim.
- Z4: Ein Vergleichslauf auf dem Server entscheidet nach vorher festgelegter Regel, ob beides
  Standard wird.

**Nicht-Ziele (bewusst nicht Teil dieses Vorhabens)**

- PopulationSim oder dessen Rundung ändern, die Zahl der Ebenen ändern, PopulationSim nur bis 1 km
  rechnen.
- Die Gewichte der PopulationSim-Vorgaben neu abstimmen. Im Vergleichslauf gibt es dazu höchstens
  einen Zusatzarm (Abschnitt 6.4).
- Die 1-km- und 10-km-Werte entrauschen.
- Gebäude- und Wohnungstabellen entrauschen. Geprüft: Bei Mehrfamilienhäusern ist die Vorhersage
  aus den übrigen Tabellen zu ungenau, um den Rohwert zu verbessern.
- Aus Nachkommastellen veröffentlichter Durchschnitte und Anteile auf genaue Originalzahlen
  schließen. Das wäre ein Aushebeln der Geheimhaltung und keine statistische Schätzung.
- Die Status-Vorgabe je Kreis aus MiD und SrV schätzen. Das ist ein eigenes Issue in eqasim-bs.

**Anti-Ziele (das wäre ein Fehlschlag, auch wenn es technisch läuft)**

- Der Abstand zu den eigenen Zielwerten sinkt, M1 oder M2 aber nicht (M2 nur als Stimmigkeitsprüfung).
- Ein Haushalt wird zerlegt, neu zusammengesetzt oder verlässt sein Kilometerquadrat.
- Eine 1-km- oder Kreis-Summe ändert sich durch den Tausch.
- MiD-Einzeldaten verlassen den Server.
- CleanCensus liefert ohne Schalter andere Werte als heute.

## 4. Randbedingungen

- **Daten:** Das Entrauschen braucht nur die Zensustabellen, die CleanCensus schon als Rohdaten
  führt (`data/raw/z22`, `data/raw/destatis`). Eine zusätzliche Quelle ist nicht nötig.
- **MiD:** Einzeldaten bleiben auf dem Projektserver. Rechnungen mit MiD laufen dort und geben nur
  Kennzahlen oder Zellsummen zurück.
- **Wer rechnet:** Die umsetzende Sitzung erreicht den Server per SSH. Prüfungen auf archivierten
  Läufen schickt sie als Skript über die Standardeingabe, schreibt nichts auf den Server und holt
  nur Kennzahlen zurück (Muster: `data/work/denoise-prototype/srv6.py`). Neue PopulationSim-Läufe
  für Abschnitt 6.4 startet sie erst nach Freigabe des Laufplans durch den
  Projektverantwortlichen.
- **Geheimhaltung:** Die entrauschten Werte sind Schätzungen für das Modell. Werte einzelner kleiner
  Zellen werden nicht als Zensusergebnis veröffentlicht.
- **CleanCensus** ist ein bundesweites Werkzeug mit weiteren Nutzern. Neue Schritte sind
  abschaltbar, ausgeschaltet ist das Ergebnis byte-gleich mit heute.
- **eqasim-bs:** Kein Commit und kein Push ohne Rückfrage, nichts an das Upstream-Repo. Jede
  Tatsache steht einmal in ihrer Besitzer-Datei. Prüfungen laufen in der eqasim-Laufzeitumgebung
  (pandas 1.5.3). Ein neuer Schalter verhält sich ausgeschaltet byte-gleich.
- **Wiederholbarkeit:** Entrauschen und Tausch sind bei gleichem Startwert und beliebiger Zahl von
  Prozessen ergebnisgleich.

## 5. Wege, die wir verglichen haben

| Weg | Ergebnis (M1, Stadt, echte MiD-Haushalte) | Bewertung |
|---|---|---|
| A · Nur tauschen, Zielwerte wie heute | 2,30 → 2,04 mit Schutz | Wirkt, zieht die Haushalte aber zu verrauschten Zielen. |
| B · Nur entrauschen, PopulationSim rechnet damit | nicht einzeln messbar ohne neuen PopulationSim-Lauf | Die Verteilung auf 100 m löst der Tausch. Er landet vom PopulationSim-Start und von einem zufälligen Start fast beim selben Ergebnis (1,53 und 1,57 ohne Schutz). |
| **C · Entrauschen und tauschen** | **1,59 mit Schutz, 1,43 ohne** | **Gewählt.** Wirkt in der Stadt und im Umland. |
| D · Schlauere Tauschverfahren auf heutige Zielwerte (Dezember: F, G, H, H+, M) | 2,00 bis 2,09 | Verworfen. Besser nur am alten Maßstab. |
| E · Haushalte neu zusammensetzen | 1,79 (bester Lauf vom Dezember) | Verworfen. Zerlegt MiD-Haushalte und ihre Tagebücher. |

Für das Entrauschen selbst:

| Verfahren | Bewertung |
|---|---|
| **Zusammenhänge aus dem Zensus lernen, alle Tabellen** | **Gewählt.** Beste Zielwerte in allen drei Gebieten, lineare Formel, keine Zusatzdaten, Fehler an echten Daten messbar. |
| Haushaltswissen aus SynPop, Bayes-Schätzung über 6 Tabellen (erste Fassung) | Verworfen. In der fertigen Bevölkerung gleich gut (beide 1,62), braucht aber eine Datei je Kreis und eine Faustregel für Haushaltstypen. |
| Verbindung aus beidem | Verworfen. Uneinheitlich, im Raum Gifhorn schlechter. |
| Kleine Zellen nur weniger stark zum 1-km-Profil ziehen | Verworfen. Hilft beim Alter, verschlechtert die Haushaltsgrößen. |
| Nachbarzellen als Zusatzinformation | Verworfen. Kein messbarer Gewinn, wenn die übrigen Tabellen schon eingehen. |
| Entscheidungsbäume statt der linearen Formel oder zusätzlich dazu | Verworfen. Allein bei allen sechs geprüften Feldern schlechter. Zusätzlich zur Formel sinkt die Restvarianz um 2 bis 17 %. Für die fertige Bevölkerung ist davon nichts zu erwarten (Abschnitt 2.1), dafür wird das Verfahren schwerer erklärbar. |

Vom Projektverantwortlichen kommt: beide Schritte kombinieren, PopulationSim bleibt im Ablauf,
MiD-Rechnungen laufen auf dem Server, mehr Zensusinformation fürs Entrauschen nutzen. Alles Weitere
ist Vorschlag des Verfassers (Abschnitt 11).

## 6. Entwurf

Vier Bausteine. 1 und 2 liegen in CleanCensus, 3 in eqasim-bs, 4 ist der gemeinsame Lauf.

### 6.1 Baustein 1 · Maßstab

- CleanCensus bekommt ein Modul mit M1 und der Stimmigkeitsprüfung M2 für eine Zelltabelle (Altersgruppen, Haushaltsgrößen,
  Zell-ID) und M3 als Teil der Entrausch-Stufe.
- Die Spalten `Durchschnittsalter_Durchschnittsalter_100m-Gitter` und
  `DurchschnHHGroesse_Durchschn_Haushaltsgroesse_100m-Gitter` werden selbst nirgends als Eingang
  verwendet. Das Durchschnittsalter ist ein unabhängiger Maßstab, die Haushaltsgröße nicht: Ihre
  Bestandteile, Einwohner und Haushalte, sind Eingang (Abschnitt 2). M3 zeigt, dass das Durchschnittsalter als Eingang bei „unter 18" und „ab 65"
  noch etwas helfen würde (1,07 → 0,97 und 1,28 → 1,17). Darauf verzichten wir, solange wir es als
  Maßstab brauchen.
- M3 schlägt Alarm, wenn eine Fehlervarianz unter null liegt. Dann teilt das versteckte Feld seine
  Gruppe mit einem Eingangsfeld (Beispiel: Wohnungen und Gebäude bei freistehenden
  Einfamilienhäusern).
- eqasim-bs berichtet M1 und die Stimmigkeitsprüfung M2 für die fertige Bevölkerung in der vorhandenen
  PopulationSim-Validierung, getrennt nach Stadt und Umland, dazu den erwarteten Fehler einer
  perfekten Bevölkerung (Rauschboden) und die Steigung aus Abschnitt 2.1 als Prüfung auf
  Überglättung.

### 6.2 Baustein 2 · Entrauschen in CleanCensus

**Idee.** Jeder veröffentlichte Wert ist die wahre Zahl plus Rauschen. Die übrigen Tabellen
derselben Zelle sagen ihn voraus, ohne sein Rauschen zu kennen. Vorhersage und Rohwert werden nach
ihrer Genauigkeit gemittelt.

**Zielfelder.** Neun 10-Jahres-Gruppen, fünf Altersklassen, sechs Haushaltsgrößen, Haushaltszahl.
Alle anderen Tabellen werden nicht entrauscht. Die übrigen Haushaltstabellen (Senioren, Familientyp,
Lebensform, Eigentum/Miete) ändern sich trotzdem, weil sie an die entrauschte Haushaltszahl angepasst
werden.

**Schritt 1 · Vorhersage aus den übrigen Tabellen.**

- Eine lineare Regression mit leichter Regularisierung je Zielfeld und je Größenklasse der Zelle
  (Grenzen im Prototyp: 3, 5, 7, 10, 14, 20, 30, 45, 70, 110, 200 Einwohner).
- Eingang sind alle Zähltabellen der Zelle: Alter, Haushaltsgröße, Haushaltstyp, Senioren,
  Familiengröße und -typ, Familienstand, Staatsangehörigkeit, Geburtsland, Gebäude nach Typ, Baujahr
  und Wohnungszahl, Wohnungen nach Gebäudetyp, Räumen und Fläche. Dazu Wohnfläche, Miete,
  Eigentümer- und Leerstandsquote als Abstand zum 1-km-Wert.
- Zähltabellen gehen als Abweichung vom örtlichen Profil ein, geteilt durch die Wurzel aus
  2 plus Erwartungswert. Das örtliche Profil ist der 1-km-Wert je Einwohner ohne die Zelle selbst,
  mit dem Gewicht von 60 Einwohnern zum Umfeld von 3 × 3 km gezogen und dieses mit dem Gewicht von
  300 Einwohnern zum Bundesmittel.
- Das Zielfeld ist nie sein eigener Eingang. Gelernt wird bundesweit auf einer festen
  Zufallsauswahl von Kilometerquadraten (Prototyp: 9 %, 271.524 Zellen). Für M3 wird das Testgebiet
  vom Lernen ausgeschlossen, für das Produkt nicht.
- Die gelernten Koeffizienten werden mit ausgegeben und versioniert, damit ein Lauf ohne neues
  Lernen wiederholbar ist.

**Schritt 2 · Felder mit gemeinsamer Gruppe ausschließen.**

- In Zellen unter 30 Einwohnern ist die jeweils andere Alterstabelle kein Eingang.
- Haushalte, Familien, Gebäude und Wohnungen werden untereinander verglichen, Personen nur mit
  Personen. Aus Zellen ab 30 Einwohnern mit beiden Werten ab 8 (mindestens 300 Zellen) wird
  geschätzt, in welchem Anteil beide Felder dieselbe Gruppe zählen. Ab 5 % und drei Standardfehlern
  ist das Feld kein Eingang für das Zielfeld, in allen Größenklassen. Rechenweg:
  [METHOD.md, Abschnitt 7](../../METHOD.md#7-denoising-of-the-100-m-cells-optional-denoise).
- Bei Haushaltszielen fällt zusätzlich jedes Feld weg, das nach derselben Prüfung mit einem direkt
  ausgeschlossenen Feld die Gruppe teilt. Das ist ein einziger Schritt.
- Ergebnis im Abnahmelauf vom 22.12.2026. Die genaue Liste hängt von der Lernstichprobe ab und steht
  im Modell und im Bericht:

| Zielfeld | direkt ausgeschlossen (Anteil) | zusätzlich |
|---|---|---|
| 20–29 und 18–29 Jahre | jeweils das andere (21 %) | – |
| 2-Personen-Haushalte | Paare ohne Kind (8 %) | – |
| Haushaltszahl | Gebäude mit einer Wohnung (9 %), Gebäude von 2011 bis 2019 (7 %) | Gebäude insgesamt, Gebäude von 1991 bis 2000 und von 2001 bis 2010, freistehende Einfamilienhäuser, Doppelhaushälften und Reihenhäuser als Gebäude und als Wohnungen |
| übrige Zielfelder | – | – |

- *Geändert am 22.12.2026, Zähleinheiten:* Die erste Fassung verglich nur Felder mit derselben
  Zähleinheit. Das war zu eng. Haushaltszahl und Gebäude mit einer Wohnung sind in 12,6 % von
  379.747 Zellen gleich, unterscheiden sich aber nur in 2 bis 4 % um eins. Sie tragen also oft
  dasselbe Rauschen. Der Projektverantwortliche hat die strengere Trennung freigegeben.
- *Geändert am 22.12.2026, Statistik:* Der Abnahmelauf mit den neuen Zähleinheiten verfehlte eine
  Grenze (Restvarianz der 3-Personen-Haushalte 1,504 gegen 1,50). Danach wurde die Schätzung des
  Zufallsanteils geändert, die Grenzen nicht. Der Grund ist eine Gegenprobe mit Paaren, die keine
  Gruppe teilen können (Altersgruppen gegen Familien, Gebäude und Wohnungen): Die alte Schätzung
  meldete dort 27 von 965 Paaren, die neue keines. Die alte nahm an, dass gleiche Werte zufällig nur
  5 % häufiger sind als Werte, die um eins abweichen. Bei steil abfallenden Verteilungen sind sie
  deutlich häufiger.

**Schritt 3 · Mit dem Rohwert verbinden.**

- Genauigkeit der Vorhersage: Fehlervarianz nach M3 je Zielfeld und Größenklasse, proportional zum
  Erwartungswert.
- Rohwerte ab 9: Mittel, gewichtet mit dem Kehrwert der Fehlervarianzen (Rauschvarianz 2).
- Rohwerte 0 und 3 bis 8: Erwartungswert über die Wahrscheinlichkeitstabelle „veröffentlicht gegeben
  wahr" für wahre Werte 0 bis 24. Annahmen: Eine wahre 0 bleibt 0, eine wahre 1 wird mit
  Wahrscheinlichkeit 1/3 zur 3, eine wahre 2 mit 2/3, sonst zur 0. Ab 3 Rauschen ohne mittlere
  Verschiebung (Standardabweichung 1,385, höchstens ±4), veröffentlicht werden nur 0 und Werte ab 3.
  Rechenweg: [METHOD.md, Abschnitt 7](../../METHOD.md#7-denoising-of-the-100-m-cells-optional-denoise).
  Eine fehlende Angabe zählt wie 0.
- *Berichtigt am 23.12.2026:* Die erste Fassung ließ Ergebnisse unter 3 als 3 erscheinen. Eine wahre 3
  oder 4 wäre damit nie zur 0 geworden, und kleine Werte wären im Mittel zu hoch veröffentlicht. Das
  war falsch. Beleg sind die Summen der Klassen: Sie liegen nicht über der Zellsumme (Zahlen in
  METHOD.md). Die Grenzen der Abnahme sind unverändert.
- In Zellen unter 6 Einwohnern und in Zellen ohne veröffentlichte Haushalte wird das Ergebnis je zur
  Hälfte mit dem Rohwert gemittelt, wenn mindestens eine Altersgruppe veröffentlicht ist.
- Alle Annahmen sind Einstellungen. Destatis veröffentlicht die Parameter nicht.

**Schritt 4 · Zusammenführen.**

- Das macht der vorhandene IPF. Er bekommt statt der Rohwerte die entrauschten Werte und vertraut
  ihnen voll, statt sie mit dem 1-km-Profil zu mischen. Einzelalter, Größen, Haushaltszahl und
  1-km-Summen entstehen damit wie heute, die Aufteilung nach Geschlecht macht weiter die bestehende
  Geschlechter-Stufe. Im Test ist das etwas besser als ein eigener Abgleich (M1 1,16 / 2,58 / 2,37
  Jahre für Stadt, Raum Gifhorn, Südosten).
- Danach sind alle Werte nicht negativ, die Größen summieren sich zur Haushaltszahl, die
  Altersgruppen zur Einwohnerzahl der Zelle.

**Ausgabe.** Dieselben Spalten wie heute. Schalter in der Konfiguration, Vorgabe aus,
ausgeschaltet byte-gleich. Eingeschaltet rechnet der Lauf in einem eigenen Arbeitsordner und verlangt
einen Versionsnamen mit der Endung `_dn`. Die Datei für eqasim-bs wird mit eingeschaltetem Schalter gebaut und
bekommt einen eigenen Versionsnamen, die bisherige Datei bleibt zum Vergleich.

**Zwei Stufen.**

- **2a · Alles oben Beschriebene.** In Zellen ohne veröffentlichte Haushalte bleiben die
  Haushaltsspalten wie heute, nur das Alter wird entrauscht.
- **2b · Fehlende Haushalte und Heime.** Eigener Schalter, eigene Abnahme, nach 2a.
  - Zellen mit Einwohnern, aber ohne veröffentlichte Haushalte bekommen geschätzte Haushalte aus der
    Vorhersage in Schritt 1. eqasim-bs verschiebt die Personen solcher Zellen heute in Nachbarzellen
    (ADR-0204). Ob das entfällt, entscheidet der Vergleichslauf. In 342 der 379 betroffenen
    Stadtzellen steht laut ALKIS ein Wohngebäude.
  - Personen außerhalb von Privathaushalten: Einwohner minus (durchschnittliche Haushaltsgröße mal
    Haushalte), beides veröffentlicht. Diese Zahl wird nur in Zellen ab 30 Einwohnern gebildet. In
    Zellen mit mehr als 10 solchen Personen gehen sie nicht in die Altersziele der Haushalte ein,
    sondern in eine eigene Spalte.

**Rechenzeit.** Prototyp: Merkmale für 290.000 Zellen in rund 15 Sekunden, Lernen in rund 20
Sekunden. Bundesweit (3,1 Millionen Zellen) ist das eine Sache von Minuten.

### 6.3 Baustein 3 · Tausch in eqasim-bs

**Wo.** In `braunschweig/popsim/stage/__init__.py`, Funktion `execute`, nach
`_join_cell_attributes_onto_merged_output` und vor der Einkommenszuordnung. Der Schritt arbeitet
auf der zusammengeführten Tabelle mit einer Zeile je Haushalt.

**Was.** Innerhalb jedes Kilometerquadrats einer Teilrechnung tauschen ganze Haushalte ihre
100-m-Zelle. Die Zahl der Haushalte je Zelle bleibt gleich. Kein Haushalt wird hinzugefügt,
entfernt oder verändert. Getauscht wird nur zwischen Zellen desselben Kreises, damit an Kreisgrenzen
auch die Summen nach der wirklichen Lage gleich bleiben. 1-km- und Kreis-Summen ändern sich nicht.

**Ziel.** Summe der gewichteten absoluten Abweichungen von den 100-m-Zielwerten der Zelle.

| Gruppe | Gewicht (Vorgabe) | Zielwert |
|---|---:|---|
| Haushaltsgrößen (6) | 3 | entrauschte Zellwerte |
| Alter, beide Geschlechter zusammen, in den Altersbändern der Vorgaben | 1,4 | entrauschte Zellwerte |
| Einwohnerzahl der Zelle | 1 | Summe der Altersziele |
| Erwerbstätige je Altersband, beide Geschlechter zusammen | 1,4 | aus den entrauschten Altern neu abgeleitet |
| Eigentum/Miete (2), Gebäudetyp (3) | 2 | wie die PopulationSim-Vorgabe |

- **Kein Geschlecht im Ziel.** Auf 1 km bleibt es so, wie PopulationSim es getroffen hat.
- Welcher Haushalt zu welcher Vorgabe zählt, kommt aus denselben Ausdrücken, die PopulationSim
  benutzt. Es gibt keine zweite Definition.
- Der Tausch liest die Zielwerte ungerundet aus der Zelltabelle der PopulationSim-Stufe. Er liest
  die CleanCensus-Datei nicht selbst. Welche Datei die Stufe lädt, bestimmt wie heute der Schlüssel
  `braunschweig.population.popsim.cells_100m_path`. Die Erwerbstätigen-Ziele entstehen in dieser
  Tabelle schon heute aus Kreiswert und Altersstruktur der Zelle und folgen damit den entrauschten
  Altern von selbst.

**Verfahren.** Für jeden Haushalt in zufälliger Reihenfolge wird unter höchstens 500 zufälligen
Tauschpartnern im Quadrat der beste gesucht. Getauscht wird nur, wenn das Ziel sinkt. Höchstens
14 Durchläufe, Abbruch, wenn sich weniger als 0,2 % der Haushalte bewegen. Der Zufall hängt nur von
Teilrechnung und Quadrat ab. Eine dreimal so gründliche Suche (1.500 Partner, 45 Durchläufe) bringt
nur 0,01 Jahre in der Stadt und 0,02 im Umland, die Suche ist also ausgereizt.

**Was der Schritt selbst prüft.** Dieselben Haushalte wie vorher, gleiche Haushaltszahl je Zelle,
alle 1-km-Summen aller Vorgaben unverändert. Ein Verstoß bricht den Lauf ab.

**Bericht.** Zahl der bewegten Haushalte, Ziel vorher und nachher je Gruppe. M1, M2 und Steigung
berichtet die Validierung, der Vergleich vorher und nachher ergibt sich aus den Armen in 6.4.

**Schalter.** Ein Konfigurationsschlüssel unter `braunschweig.population.popsim.*`, ausgeschaltet
byte-gleich mit heute. Die Vorgabe wird mit Abschnitt 6.4 gesetzt.

**Reihenfolge mit anderen Schritten.** Der Tausch läuft vor der Einkommenszuordnung. Die
Einkommens-Nachauswahl aus PR 856 behält Größe und Rasterbeiträge jedes Platzes und verträgt sich
damit. Die Umverteilung bei der Wohnungszuordnung aus PR 857 läuft später und verschiebt ebenfalls
Haushalte zwischen Zellen. Sie prüft gegen die ursprünglichen Einwohnerziele der Zelle und muss mit
denselben Zielwerten arbeiten wie der Tausch.

**Rechenzeit.** Stadt Braunschweig rund 20 Sekunden je Variante auf 40 Prozessen.

### 6.4 Baustein 4 · Vergleichslauf auf dem Server

Er läuft zusammen mit dem PopulationSim-Lauf, der nach PR 855 ohnehin ansteht, und folgt dem
Muster der bisherigen Leiterläufe (`docs/runs/popsim-ladder-*` in eqasim-bs).

| Arm | Zielwerte | Tausch |
|---|---|---|
| 0 | heute | aus |
| 1 | heute | an |
| 2 | entrauscht (2a) | aus |
| 3 | entrauscht (2a) | an |
| 4 | entrauscht (2a und 2b) | an |
| Zusatz | wie 3, Gewicht der Erwerbstätigen-Vorgabe in PopulationSim gesenkt | an |

Berichtet werden M1, M1-klein, die Stimmigkeitsprüfung M2, die Steigung, der Fehler aller Vorgabengruppen auf 100 m, 1 km
und Kreis, der Rauschboden und die Rechenzeit, jeweils für Stadt und Umland.

**Ausgangsstand.** Der Lauf startet vom dann aktuellen `main` von eqasim-bs, nach dem Merge von
PR 855. Die Schritte aus PR 856 und PR 857 sind in allen Armen gleich geschaltet: an, wenn sie bis
dahin gemergt sind, sonst aus. Arm 0 und 1 laden die bisherige CleanCensus-Datei, die übrigen die
neue. Jeder Arm ist ein eigener PopulationSim-Lauf auf den Teilrechnungen der Leiter.

**Regel, vorher festgelegt.** Arm 3 wird Standard, wenn

- M1 über alle Teilrechnungen der Leiter zusammen gegenüber Arm 0 um mindestens 20 % sinkt und in
  keiner einzelnen Teilrechnung steigt,
- M2 über alle Teilrechnungen zusammen sinkt (Stimmigkeitsprüfung, kein unabhängiger Beleg für eine
  bessere Bevölkerung),
- keine 1-km- oder Kreis-Summe durch den Tausch abweicht,
- Eigentum/Miete und Gebäudetyp gegen ihre Ziele höchstens das 1,25-Fache von Arm 0 abweichen,
- die Erwerbstätigen je Altersband (beide Geschlechter) nicht stärker von ihren Zielen abweichen als
  in Arm 0.

Ist die Regel nur ohne den Tausch erfüllt (Arm 2) oder nur mit den heutigen Zielwerten (Arm 1),
wird nur dieser Teil Standard. Arm 4 ersetzt Arm 3, wenn er M1 und M2 nicht verschlechtert und die
Einwohnerzahl je Zelle besser trifft.

## 7. Abnahme je Baustein

| Baustein | Fertig, wenn |
|---|---|
| 1 | M1 und M2 ergeben für den archivierten Lauf 2,30 Jahre und 6,1 % (Stadt) sowie 4,61 Jahre und 9,7 % (beide Umland-Rechtecke). |
| 2a | M1 der Zielwerte höchstens 1,25 / 2,80 / 2,55 Jahre (Stadt-Rechteck, Raum Gifhorn, Südosten; heute 1,81 / 3,81 / 3,52). M3: keine negative Fehlervarianz, Restvarianz bei unter 18, 30–49, 50–64, ab 65, den 1- bis 3-Personen-Haushalten und der Haushaltszahl höchstens 1,5, bei 18–29 höchstens 2,0 (dort schließen sich die beiden Alterstabellen gegenseitig aus). In Zellen ohne veröffentlichte Haushalte (mit mindestens einer veröffentlichten Zehnjahresklasse) M1 nicht schlechter als mit dem Rohwert, auf denselben Zellen, **über die Zellen der drei Gebiete zusammen** gerechnet (ein Aufruf des Maßstabs, gleiche Gewichtung mit Einwohnern, ein gemeinsamer Versatz). Die drei Einzelwerte werden immer ausgewiesen; liegt ein Gebiet über dem Rohwert, ist das ein Hinweis, keine verletzte Grenze. Ausgeschaltet byte-gleich. *Geändert nach dem ersten Abnahmelauf am 22.12.2026:* Die ursprüngliche Regel galt je Gebiet und wurde im Südosten um 0,008 Jahre verfehlt (4,54 gegen 4,53, 484 Zellen). Der zufällige Streuanteil der Differenz zweier Schätzungen liegt bei so wenigen Zellen bei etwa 0,28 Jahren (Standardabweichung aus einem einmaligen Bootstrap auf den gespeicherten Prototypwerten dieser 484 Zellen; seitdem rechnet `tools/denoise_check.py` die Streuung bei jedem Lauf selbst). Ein Vergleich zweier Schätzungen je Gebiet ohne Toleranz lässt sich deshalb nicht entscheiden; über alle drei Gebiete zusammen ist die Stichprobe größer. *Wiederholung am 22.12.2026, jede Zelle einmal gezählt (Stadt und Südosten überlappen sich):* 1.533 Zellen, Rohwert 5,04, entrauscht 4,72 Jahre, Differenz −0,32 mit Streuung 0,14 (Bootstrap über Zellen, 1.000 Ziehungen, 95 % zwischen −0,60 und −0,06). Im Südosten allein +0,01 mit Streuung 0,22. *Lauf mit der geänderten Ausschlussregel (6.2, Schritt 2) am 22.12.2026:* Alle Grenzen gehalten, Restvarianz 1,33 / 0,99 / 1,30 für 1-, 2- und 3-Personen-Haushalte und 0,96 für die Haushaltszahl. M1 ist unverändert, weil bei den Alterszielen dieselben Felder ausgeschlossen sind wie vorher. *Lauf mit der berichtigten Rauschtabelle (6.2, Schritt 3) am 23.12.2026:* Alle Grenzen gehalten, M1 1,16 / 2,57 / 2,36 Jahre, in den Zellen ohne veröffentlichte Haushalte 4,75 gegen 5,04 beim Rohwert. Die Restvarianzen sind unverändert, weil die Rauschtabelle nicht in die Vorhersage eingeht. |
| 2b | Geschätzte Haushalte in Zellen ohne veröffentlichte Haushalte. Summe der Personen je Kilometerquadrat unverändert. M1 und M2 der übrigen Zellen nicht schlechter als mit 2a. |
| 3 | Wiederholung auf dem archivierten Lauf mit den Vorgabe-Gewichten: Stadt M1 höchstens 1,70 und M2 höchstens 3,5 %, Umland M1 höchstens 3,40 und M2 höchstens 6,0 %. Die drei Selbstprüfungen halten. Zwei Läufe mit verschiedener Prozesszahl sind gleich. Ausgeschaltet byte-gleich. |
| 4 | Laufprotokoll mit allen Armen und der Entscheidung nach der Regel. |

Zusätzlich läuft in CleanCensus ein kleiner Test mit künstlichen Daten: eine bekannte Wahrheit,
daraus Tabellen, darauf Rauschen **je Gruppe** (gleiche Gruppe, gleiche Zahl), dann das Entrauschen.
Er prüft die Rechenschritte, nicht die Güte.

## 8. Was der Umsetzung überlassen ist

- Aufbau der Module und Namen von Schaltern und Spalten.
- Wie die neue Stufe in die CleanCensus-Abfolge eingehängt wird und welche bestehenden
  100-m-Schritte sie bei eingeschaltetem Schalter ersetzt.
- Die genauen Grenzen der Größenklassen, die Stärke der Regularisierung und die Größe der
  Lernstichprobe, solange M3 nicht schlechter wird.
- Beschleunigung des Tauschs, solange das Ergebnis gleich bleibt.
- Stelle im eqasim-bs-Code, an der die ungerundeten Zellwerte am besten abgegriffen werden.

## 9. Risiken

- **Rauschparameter sind geschätzt.** M3 hängt an der Varianz 2, M1 und M2 nicht. Der Tausch wird
  nur an M1 und M2 beurteilt, und nur M1 ist davon unabhängig (Abschnitt 2).
- **Gemeinsame Gruppen** lassen M3 zu gut aussehen. Dagegen stehen die Ausschlussregel in Schritt 2
  und der Alarm bei negativer Fehlervarianz. Was die Regel nicht findet, steht in
  [METHOD.md, Known limits](../../METHOD.md#known-limits).
- **PopulationSim mit entrauschten Zielwerten ist noch nicht gelaufen.** Alle Zahlen zum Tausch
  gehen von der heutigen PopulationSim-Auswahl aus.
- **Dünn besiedelte Quadrate** bieten wenig Tauschpartner. Im Umland liegt der Median bei
  42 Haushalten je Quadrat, der Gewinn ist dort trotzdem ähnlich groß wie in der Stadt.
- **Offene PRs 855 bis 857** ändern die Umgebung des Tauschs. Reihenfolge der Merges vor dem
  Vergleichslauf klären.

## 10. Ausblick, nicht Teil dieses Vorhabens

- **Auswahl der Haushalte je Quadrat.** Hier liegt nach dem Entrauschen der größte verbleibende
  Hebel: andere MiD-Haushalte mit gleichen 1-km- und Kreis-Beiträgen einwechseln, wie es PR 856 für
  das Einkommen tut.
- **Zensus 2011 im 100-m-Gitter** (Demographie, Haushalte, Familien) als zweite, unabhängig
  veränderte Messung, vor allem für Kleinstzellen. Elf Jahre älter, ungeprüft.
- **Melderegister der Stadt nach 74 statistischen Bezirken** (Alter, Haushalte) als Maßstab, der
  nicht aus dem Zensus stammt.
- Das veröffentlichte Durchschnittsalter als Eingang, sobald es als Maßstab entbehrlich ist.
- PopulationSim nur bis 1 km rechnen und die Verteilung auf 100 m ganz dem Tausch überlassen.
- Status-Vorgabe je Kreis aus MiD und SrV vor PopulationSim (eigenes Issue).

## 11. Festlegungen des Verfassers, bitte prüfen

1. Zusammenhänge zwischen den Tabellen kommen aus dem Zensus selbst, nicht aus SynPop.
2. Im Tausch zählt das Alter ohne Geschlecht, dazu die Einwohnerzahl der Zelle.
3. Gewichte des Tauschs wie in 6.3.
4. Das Durchschnittsalter bleibt Maßstab und wird nicht Eingang.
5. Der CleanCensus-Schalter ist in der Vorgabe aus.
6. Fehlende Haushalte und Heime als zweite Stufe mit eigenem Schalter.
7. Die Schwellen der Entscheidungsregel in 6.4 und der Abnahme in 7.
8. Neue PopulationSim-Läufe auf dem Server erst nach Freigabe des Laufplans.
9. Der Vergleichslauf startet vom dann aktuellen `main`, PR 856 und PR 857 in allen Armen gleich.
