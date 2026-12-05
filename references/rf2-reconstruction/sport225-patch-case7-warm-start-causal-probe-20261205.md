# Sport225 Patch Case7/Test1: isolierter Warm-Start-Kausaltest

Stand: 2026-12-05. Die zuvor gesicherte V6-Cold-Serie setzt Test1 aus
frischen Strukturgrid-Positionen auf. Der native Codepfad
`0x14099f260.c:2343–2501` stellt für Test1 dagegen die Endpositionen
des echten Test0 wieder her. Der Befund und die Grenzen der statischen
Rekonstruktion stehen in `sport225-patch-native-test-reset-audit-20261205.md`.

`tyres/tools/probe_sport_patch_warm_start_v1.py` hat genau die 11 956
Positionstripel aus dem gehashten, konvergierten V6-Case7/Test0-Checkpoint
in den **frisch aufgebauten** Test1-Zustand eingesetzt. Masse, Bulk-Setup,
Kontakt, Geschwindigkeit, Kraft und Schrittzähler stammen unverändert aus
dem frischen Test1-Reset; Ramp, Damping und vollständige adaptive History
aus dem echten Test0-Abschluss. Der bestehende V6-C4-Rechenkern und alle
bisherigen V6-Dateien blieben unverändert. Die Probe hat eigenen
`backend=warm_patch_probe_v1` und bindet Parent-Report, Parent-Checkpoint,
Entry, Quellmodule und DLL über SHA-256. Der fortsetzbare 100→13 200-Lauf
steht unter `tyres/output/reconstruction/sport225-patch-case7-test1-warm-probe-v1-seg01-20261205`.

Die Source-Checkpoint-Konvergenz wurde mit `source_sample` neu berechnet.
Der Vergleich mit der nativen 110-Test-Endaufnahme ist **ausschließlich
Posthoc**; Bericht:
`tyres/output/reconstruction/sport225-patch-case7-test1-warm-probe-fv-posthoc-20261205.json`.

| Case7/Test1 | Schritte | Restkraft N | F−Native N | V−Native m³ |
| --- | ---: | ---: | ---: | ---: |
| Cold, frisches Grid | 31 300 | 0.01925002794 | +1.6313939659 | +4.45698758e−7 |
| Warm, echte Test0-Endpositionen | 13 200 | 0.01882246056 | +1.2521e−8 | ungefähr −2.6e−16 |

Der einzelne geänderte Positionsstart beseitigt die zuvor gemessene
Endwertabweichung bei Test1 praktisch vollständig und verkürzt den
Konvergenzlauf um 18 100 Schritte. Damit ist der fehlende Warm-Start für
**diesen Testfall** kausal belegt. Für Test2–9 ist die native bedingte
Positionsvorhersage `2·latest−previous` noch nicht separat nachgerechnet;
der isolierte Test1-Lauf ist keine neue autoritative Gesamtreihe. Die
übrigen Resetfelder folgen dem Source-Constructor; wo die native
Initialisierung statisch geprüft wurde, ersetzt dies keine vollständige
Bitprüfung des gesamten nativen Startzustands.

## Test2 mit nativer Positionsvorhersage

Die getrennte Probe `tyres/tools/probe_sport_patch_predictor_test2_v1.py`
erzeugte Test2-Controls und vollständige adaptive History aus dem **warmen**
Test1-Endcheckpoint. Sie baute das Test2-Mesh frisch auf und setzte pro
Koordinate `latest * 2.0 − previous` mit echtem Warm-Test1-Ende und echtem
Test0-Ende ein. Der binary64-Startpositionsdigest
`a1ac3bf493754b33d41728d0809724acab50a1b788ec5074bf9a8db3dc892896`
stimmt mit dem unabhängig implementierten
`qsa_patch_warm_start_v1.py::select_patch_start_positions` überein.
Entry, Report und Checkpoint liegen unter
`tyres/output/reconstruction/sport225-patch-case7-test2-predictor-probe-v1-*`.
`source_sample` bestätigte Konvergenz und Checkpoint-Digests; der getrennte
Posthoc-Bericht lautet
`tyres/output/reconstruction/sport225-patch-case7-test2-predictor-probe-fv-posthoc-20261205.json`.

| Case7/Test2 | Schritte | Restkraft N | F−Native N | V−Native m³ |
| --- | ---: | ---: | ---: | ---: |
| Cold, frisches Grid | 32 200 | 0.01917743504 | +3.3950224286 | +8.23489752e−7 |
| Predictor, Warm-Test1/T0 | 12 400 | 0.01742677493 | +1.2774e−8 | ungefähr −4.9e−16 |

Damit schließen zwei aufeinanderfolgende Lasttests die zuvor sichtbaren
Cold-Start-Endwertabweichungen fast vollständig durch die statisch belegten
Startpositionsregeln. Die unveränderten nativen Testheader bleiben
Ergebnisorakel und waren kein Solver-Eingang. Für eine komplette Warm-Serie
sind separate Entry-, Handoff- und Checkpoint-Provenienz nötig.
