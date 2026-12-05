# Residente Patch-Blöcke V3/V4

## Umfang

`rf2_qsa_fast_block_v3.c` führt bis zu 100 Patch-Schritte mit residenten Positions-, Geschwindigkeits-, Kraft- und Kontaktarrays aus. Es ruft die unveränderten Force-/Relax-Kerne in derselben Reihenfolge auf, berechnet Konvergenz und adaptive History pro Schritt und führt zwei Force-Getter an jeder unvollendeten 100er-Grenze aus. Die Tetra-Rotationen werden im Block in denselben C-Records erneuert und erst am Blockende in die Checkpoint-Dataclasses materialisiert. Kompilation: `-O2 -fno-fast-math -ffp-contract=off -fno-tree-vectorize -msse2 -mno-avx`; der Builder prüft die Disassembly auf FMA.

V3 lässt nur die belegten festen Controls der Cases 0–6 zu: Ziel X/Z = 0, Patchkraft = 0, Breite = -1 und kein positiver Plan-Load-Regler. V4 ist eine separate Version für feste Patchkräfte der Cases 7–10. Sie berechnet das bestehende native-acos-Feedback einmal am Blockeingang; bei Ziel X/Z = 0, unveränderter Patchkraft und unverändertem Plane-Offset ergibt jeder Schritt denselben Breitenwert. V4 bindet den V3-C-Kern als explizite Build-Quelle und hält die Versionsprovenienz getrennt. Dies ist ein Backend-Vergleich, keine Behauptung zur vollständigen nativen Case7–10-Trajektorie.

## Parität und Laufzeit

Die Verifier lesen den alten Batch-/Fast-Checkpoint mit dessen vollständiger Provenienz, prüfen alle zugehörigen Quell-/Binärhashes und vergleichen die komplette `PatchContactProgress`-Struktur rekursiv per Float64-Rohbytes. Damit sind Zustände, Kontakt, 58.560 Tetra-Rotationen, Controller, adaptive History, Konvergenz und Getterzähler eingeschlossen.

| Prüfung | Ergebnis | Alt → Block |
|---|---|---:|
| V3 Case0/Test5 Schritt100, +32/+33/+100 | 3/3 exakt, +100 mit 2 Gettern | +100: 7,22 → 0,65 s |
| V3 Case0/Test5 Schritt10100, +32/+33/+100 | 3/3 exakt, +100 mit 2 Gettern | +100: 7,21 → 0,64 s |
| V3 ungerader Start150→250 | exakt, Getter bei200 und dortige Completion-Metrik bis250 erhalten | 7,12 → 0,62 s |
| V3 echter Test5-Abschluss14100→14400 in drei Blöcken | exakt, Konvergenz bei14400, 4 Getter | 21,79 → 1,96 s |
| V4 Case7/Test0, -2500 N Fx, Breite -2 | +32/+33/+100: 3/3 exakt | +100: 7,34 → 0,65 s |
| V4 Case9/Test9, -2500 N Fz, Breite -12,989711398980889 | +32/+33/+100: 3/3 exakt | +100: 8,10 → 0,66 s |

Die V4-Testinputs stammen aus `sport225_onepoint_legacy.tgm`, dem Source-Profilgrid und explizit den Case0/Test5-Eingangscontrols und der zugehörigen History. Diese beiden Controls/History-Dateien dienen nur als deklarierter Vergleichsstart; sie sind **keine** native Case7/9-Ahnenlinie. Zeiten sind Einzelmessungen während der laufenden Case0-Serie und schließen Backend-Konstruktion aus.

Autoritative Berichte: `tyres/output/reconstruction/sport225-patch-fast-block-v3-checked-anchor100-20261205.json`, `sport225-patch-fast-block-v3-checked-late10100-20261205.json`, `sport225-patch-fast-block-v3-test5-midblock150-compare-20261205.json`, `sport225-patch-fast-block-v3-test5-seg07-converge-20261205.json`, `sport225-patch-fast-block-v4-fixedforce-parity-20261205.json`. Der ältere V3-DLL/Report ohne Grenzmetrik-Korrektur ist nicht für Migration zu verwenden. Die aktive Case0-Serie wurde nicht migriert.

## Wiederholung des späten V3-Vergleichs

```powershell
python tyres/tools/verify_patch_fast_block_v3.py --report tyres/output/reconstruction/sport225-patch-case0-auto-t3to9-20261205/test5-fast-seg05.json --checkpoint tyres/output/reconstruction/sport225-patch-case0-auto-t3to9-20261205/test5-fast-seg05.checkpoint --tgm tyres/scenarios/qsa_matrix_validation/sport225_onepoint_legacy.tgm --grid tyres/output/reconstruction/sport225-case0-source-patch-profile-20261205.f64le --controls tyres/output/reconstruction/sport225-patch-case0-auto-t3to9-20261205/test5-entry/controls.json --history tyres/output/reconstruction/sport225-patch-case0-auto-t3to9-20261205/test5-entry/history.json --deltas 32 33 100 --out tyres/output/reconstruction/sport225-patch-fast-block-v3-root-recheck-20261205.json
```

Wiederholbarer V4-Test: `tyres/tools/verify_patch_fast_block_v4_fixed_force.py` mit `--tgm`, `--grid`, `--controls`, `--history` aus obigem Kommando und frischem `--out`. Beide Verifier beenden sich bei einer Paritätsabweichung mit Exit-Code 1.

Root wiederholte den späten V3-Vergleich unabhängig: +32/+33/+100 jeweils
vollständig bitgleich, +100 in 7,17→0,646 s (Faktor 11,11).
Auch der unabhängige V4-Fixedforce-Vergleich bestand sämtliche sechs
Case7-/Case9-Fortsetzungen; +100 benötigte 0,632 bzw. 0,671 s.
Belege: `sport225-patch-fast-block-v3-root-recheck-20261205.json` und
`sport225-patch-fast-block-v4-root-fixedforce-recheck-20261205.json`.
