# Sport225 Patch Case7: Cold-Start-Endwerte gegen natives F/V-Orakel

Stand: 2026-12-05. Die V6-Quellrechnung wurde nach dem vollständig konvergierten
Test4 an einer Journalgrenze angehalten. Das Journal
`tyres/output/reconstruction/sport225-patch-cases7to10-block-v6-20261205/journal.json`
enthält fünf echte abgeschlossene Tests 0–4; `next=(7,5)`, `current=null`.
Der eigentliche tTool-Test5 wurde nicht gestartet.

`tyres/tools/compare_sport_patch_source_native_final_fv.py` validiert jeden
Quellreport samt Checkpoint, Konvergenz und SHA-Bindungen über
`source_sample`. Erst danach liest es die gehashte native Endaufnahme
`tyres/output/reconstruction/sport225-final-idle-lookup-patch-20261205-run1/patch_test_headers110.bin`
als **Posthoc-Orakel**. Die gebündelten fünf Ergebnisse stehen in
`tyres/output/reconstruction/sport225-patch-v6-case7-cold-tests0to4-posthoc-fv-20261205.json`.

| Test | Source-Schritte | Residuum N | Source−Native F N | Relativ zu Native F | Source−Native V m³ |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 0 | 30 800 | 0.01904974728 | +9.67657e−9 | ~2.35e−9 % | −9.71445e−17 |
| 1 | 31 300 | 0.01925002794 | +1.631393966 | +0.09677 % | +4.45698758e−7 |
| 2 | 32 200 | 0.01917743504 | +3.395022429 | +0.10671 % | +8.23489752e−7 |
| 3 | 33 500 | 0.01912231460 | +3.058644600 | +0.06438 % | +8.83699518e−7 |
| 4 | 34 800 | 0.01911086252 | +3.242737626 | +0.05083 % | +8.25578655e−7 |

Die V6-C4-Rechnung benutzt für jeden Test frische Grid-Positionen. Der
statische native Ablauf in `0x14099f260.c:2343–2501` verwendet dagegen bei
Test1 die Endpositionen von Test0 und bei späteren Tests unter Bedingungen
`2·latest−previous`. Der nahezu exakte Test0 und die ab Test1 sichtbaren
F/V-Differenzen sind mit diesem fehlenden Warm-Start vereinbar. Die
Kausalität erfordert einen getrennten Warm-Start-Vergleich; die native
Terminalschrittzahl ist hier nicht beobachtet. Die fünf Cold-Start-Ergebnisse
bleiben als eigene Quelllineage erhalten und werden nicht als native
Trajektorienparität bezeichnet.
