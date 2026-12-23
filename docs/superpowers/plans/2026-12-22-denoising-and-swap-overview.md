# Entrauschen und Tausch · Steuerung der Umsetzung

Entwurf: [2026-12-22-census-denoising-and-household-swap-design.md](../specs/2026-12-22-census-denoising-and-household-swap-design.md), vom Projektverantwortlichen freigegeben am 22.12.2026.

## Aufteilung

| Teil | Inhalt | Plan | Wo | Leitung | Beginn |
|---|---|---|---|---|---|
| A | Maßstab und Entrauschen in CleanCensus | [census-denoising](2026-12-22-census-denoising.md) | eigene Sitzung mit eigenem Arbeitsbaum | Opus medium | sofort |
| B | Tausch in eqasim-bs | [household-swap](2026-12-22-household-swap.md) | eigene Sitzung, eigener Arbeitsbaum in eqasim-bs | Opus medium | sofort, unabhängig von A |
| C | Abnahme an echten Daten | Abschnitt „Abnahme" unten | A und B, jede für ihren Teil | – | am Ende von A bzw. B |
| D | Nationale Datei und Vergleichslauf | Laufplan, wird nach C geschrieben | frische Steuerungssitzung | Opus medium | nach Abnahme von A und B |
| E | Fehlende Haushalte und Heime (Stufe 2b) | eigener Plan nach den Armen 0 bis 3 | eigene Sitzung | Opus medium | nach D |

A und B berühren keine gemeinsamen Dateien und laufen gleichzeitig. Teil E ist bewusst später: Ob Heimbewohner aus den Haushaltszielen herausgenommen werden, ändert, wer im Modell ist. Das braucht eine eigene Entscheidung, und die Zahlen aus D helfen dabei.

## Wer macht was

- **Sitzungen A und B** steuern ihren Plan selbst. Sie geben jede Aufgabe an einen frischen Unteragenten, mit Model und Effort aus dem Plan, und schreiben selbst keinen Produktcode. Eigene Prüfung nur bei den mit xhigh markierten Aufgaben, am Ende eine Schlussprüfung des ganzen Branches. Danach führen sie die Abnahme für ihren Teil durch und holen beim Projektverantwortlichen die Freigabe für Push und PR ein.
- **Die Planungssitzung** (22.12.2026) beantwortet nur noch Rückfragen zum Entwurf.
- **Eine frische Steuerungssitzung** übernimmt D, sobald A und B abgenommen sind. Sie braucht dafür nur dieses Dokument, den Entwurf und die beiden Abschlussberichte.
- **Abschlussbericht von A und B:** Branch, letzter Commit, Testergebnis, Abnahmezahlen, Abweichungen vom Plan.
- Alle Berichte an den Projektverantwortlichen in einfachem Deutsch, Dinge nach ihrer Funktion benannt.

## Modelle und Aufwand

| Arbeit | Model | Effort |
|---|---|---|
| Leitung A, Leitung B | Opus | medium |
| Aufgaben | siehe Tabelle im jeweiligen Plan (Sonnet medium bis Opus xhigh) | |
| Prüfung einzelner xhigh-Aufgaben (A5, A8, B2) | Opus | high |
| Schlussprüfung je Branch | Fable | high |
| Schlussprüfung des Laufprotokolls in D | Fable | high |

## Freigaben des Projektverantwortlichen

| Punkt | Wofür | Status |
|---|---|---|
| F1 | Plan, dazu lokale Commits auf eigenen Branches in CleanCensus **und** eqasim-bs | erteilt am 22.12.2026 |
| F2 | Push und PR in CleanCensus | nach Abnahme A |
| F3 | Issue, Push und PR in eqasim-bs (immer `--repo TUBS-IVS/eqasim-bs --base main`) | nach Abnahme B |
| F4 | Ort und Zeitpunkt des nationalen CleanCensus-Laufs: rund 46 GB freier Arbeitsspeicher, etwa eine Viertelstunde Rechenzeit | vor D |
| F5 | Laufplan mit den PopulationSim-Läufen auf dem Server | vor D |

## Abnahme an echten Daten

**A:** `python -m tools.denoise_check --raw data/raw --out data/outputs/denoise-check` im Arbeitsbaum von A, Rohdaten mit vollem Pfad `C:/Users/bienzeisler/Documents/GitHub/cleancensus/data/raw`. Rückgabewert 0. Vergleich mit dem Prototyp: M1 1,16 / 2,58 / 2,37 Jahre.

**B:** Das neue Modul läuft auf dem Projektserver gegen den archivierten Lauf `prod100_sumo_20261219`. Skript über die Standardeingabe, nichts wird dort geschrieben, nur Kennzahlen kommen zurück (Muster `data/work/denoise-prototype/srv6.py`). Vergleichswerte und entrauschte Zielwerte des Prototyps je Zelle liegen als `ref11_Stadtgebiet.parquet`, `ref11_Nord.parquet` und `ref11_Suedost.parquet` unter `C:/Users/bienzeisler/Documents/GitHub/cleancensus/data/work/denoise-prototype/nat/` (nur Zensuswerte: `new_size_*`, `new_age_*` in den elf Altersbändern der Vorgaben, dazu Durchschnittsalter, Haushaltsgröße, Einwohner, Haushalte). Das Maßstabsmodul muss vorher für den unveränderten Lauf 2,30 Jahre und 6,1 % (Stadt) sowie 4,61 Jahre und 9,7 % (Umland) liefern. Grenzen: Stadt M1 ≤ 1,70 Jahre und M2 ≤ 3,5 %, Umland M1 ≤ 3,40 Jahre und M2 ≤ 6,0 %, Gebäudetyp und Eigentum/Miete höchstens das 1,25-Fache von heute. Prototyp zum Vergleich: 1,59 / 3,1 % und 3,23 / 5,3 %.

## Was in den Laufplan D gehört

- Nationale Datei mit `config_denoise.toml` bauen, Prüfsummen festhalten, mit `sanity` prüfen.
- Arme 0 bis 3 und der Zusatzarm auf den Teilrechnungen der bisherigen Leiterläufe, Stand `main` nach dem Merge von PR 855, PR 856 und PR 857 in allen Armen gleich geschaltet.
- Entscheidungsregel wörtlich aus Abschnitt 6.4 des Entwurfs, vor dem Lauf im Laufprotokoll festgehalten.
- Arm 4 folgt mit Teil E.
- Die Validierung in eqasim-bs liest die Zelldatei am Standardpfad. Für die entrauschten Arme muss sie die neue Datei bekommen, sonst vergleicht sie mit den bisherigen Zielwerten.
- PopulationSim verschiebt Personen aus Zellen ohne Haushalte in Nachbarzellen. Das Tauschziel berücksichtigt sie nicht.
- Zweiter unabhängiger Maßstab: die Melderegister-Zahlen der Stadt nach statistischen Bezirken (Alter, Haushalte) prüfen, weil M2 dafür ausfällt (Entwurf, Abschnitt 2).
