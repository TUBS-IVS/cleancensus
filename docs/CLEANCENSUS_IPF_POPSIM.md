# CleanCensus, IPF und PopulationSim

**Großraum Braunschweig · Kurzfassung vom 21.12.2026**

**Empfehlung für PopulationSim** ist die weitgehend ungerundete Variante (`fractional`). CleanCensus gleicht die Zensustabellen weiter mit IPF ab. Pro 100-m-Zelle bleibt die Haushaltszahl ganzzahlig. Die übrigen Zielwerte für Haushaltsgrößen, Alter, Geschlecht und Erwerbstätigkeit dürfen Nachkommastellen behalten. PopulationSim wählt dann ganze Haushalte aus.

## Warum das hilft

Durch die bisherige Einzelrundung ergaben die sechs Haushaltsgrößen in **974 von 2.210 Zellen** eine andere Summe als die vorgegebene Haushaltszahl. Mit der ungerundeten Übergabe sank die Zahl dieser Widersprüche auf **0**. In 45 statt 149 Zellen blieben mehr Haushalte als Einwohner vorgegeben.

## Ergebnisse auf 100 m

Die Tabelle zeigt den Fehler der erzeugten Bevölkerung gegenüber den ursprünglichen, ungerundeten Zielwerten. Je kleiner, desto besser.

| Variante | Einwohner | Haushaltsgrößen | Alter × Geschlecht | Erwerbstätige | Alle 38 Ziele |
| --- | ---: | ---: | ---: | ---: | ---: |
| Bisherige Einzelrundung | 18,07 % | 19,62 % | 40,34 % | 28,45 % | 32,47 % |
| Zusätzliches IPF nur für Haushaltsgrößen | 17,15 % | 18,84 % | 39,66 % | 28,01 % | 31,83 % |
| **Weitgehend ungerundet** | 17,13 % | 17,08 % | 38,71 % | 26,71 % | **30,60 %** |
| Erweitertes IPF | 17,39 % | 16,66 % | 38,93 % | 26,86 % | 30,64 % |
| Lineare Optimierung | 16,29 % | 17,67 % | 39,78 % | 27,12 % | 31,39 % |
| Gemeinsam harmonisierte Haushaltstabellen¹ | 16,79 % | 19,49 % | 38,46 % | 26,94 % | 31,10 % |

¹ Im Zusatztest wurden nur die Größenprofile aus dem gemeinsamen CleanCensus-Abgleich ohne Alterskorrektur übernommen.

**Über alle 38 Ziele sinkt der Fehler von 32,47 auf 30,60 %**, eine relative Verbesserung um 5,8 %. Erweitertes IPF liegt knapp dahinter und trifft die Haushaltsgrößen am besten. Die lineare Optimierung trifft die Einwohnerzahl am besten.

Auf 1 km fällt der Unterschied mit 5,51 gegenüber 5,48 % klein aus. Gemessen an den bisherigen 44 gerundeten Vorgaben steigt der Fehler auf 100 m sogar von 13,26 auf 14,07 %. Eine Verdopplung auf 2.000 Iterationen brachte im separaten Test keinen Vorteil.

**Aussagekraft.** Die drei Teilrechnungen umfassten 26.203 Haushalte in acht Kreisen. Nur 193 Zellen lagen in Braunschweig. Der direkte Vergleich für die gesamte Stadt steht noch aus.

[Ausführliche Übergabe und PopSim-Vergleich](UEBERGABE_CLEANCENSUS_IPF_POPSIM.md) · [CleanCensus-Zusatztest](JOINT_PILOT_REPORT.md) · [Überblick der Varianten](CLEANCENSUS_2026-12-21.md)
