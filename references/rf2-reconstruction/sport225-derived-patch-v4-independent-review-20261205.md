# Sport225: abgeleitete PatchR/D-Fälle 2–6, unabhängiger Review

Stand: 05.12.2026. Geprüft wurden
[`build_sport225_derived_patch_cases_v4.py`](../../tyres/tools/build_sport225_derived_patch_cases_v4.py)
und der nachgelagerte
[`Oracle-Comparator`](../../tyres/tools/compare_sport225_derived_patch_cases_v4_oracle.py).
Grundlage ist ausschließlich das gehärtete V2-Zertifikat
`sport225-patch-singleton-equivalence-v1-complete-v2-20261205.json`.

Eine frische Ausgabe liegt unter
`tyres/output/reconstruction/sport225-derived-patch-cases2to6-v4-v2-independent-20261205`.
Ihr Manifest, alle fünf Reports und alle R-/D-Dateien sind bytegleich zur
Root-Ausgabe `sport225-derived-patch-cases2to6-v4-v2-20261205`.
Für Case2, 3, 4, 5 und 6 sind die jeweils 128 R-Bytes und 30.576 D-Bytes
direkte, hashgleiche Kopien des tatsächlich aus zehn Quelltests erzeugten
Case1. Jeder Report nennt `origin=deterministic_equivalence`,
`actual_representative_case=1`, `source_only=false`,
`new_integrations=0`, `new_solver_checkpoints=0` und
`native_validations_in_derivation=0`. Ein neuer Solver-Checkpoint oder eine
aufgewertete Source-Ahnenlinie wird nicht behauptet.

Der Comparator wählt pro Fall ausdrücklich den nativen R-Block bei
`case×128` Bytes und `patch_d_caseXX.bin` mit der entsprechenden
Fallnummer. Im frischen nachgehärteten Vergleich
`sport225-derived-patch-cases2to6-v4-v2-independent-oracle-gated-20261205.json`
hat jeder Fall 8/16 bitgleiche R-Doubles und 25/7644 bitgleiche
D-float32-Werte; die größte D-Abweichung ist jeweils 577,109375 Pa.
Die nativen Daten dienen nur als Orakel **nach** der Ableitung.

Bei der ersten Durchsicht fehlte im Comparator eine Prüfung, dass die
Manifestzeilen selbst genau die geordnete Liste 2–6 enthalten; die
`derived_cases`-Kopfleiste allein reichte dafür nicht. Der zuständige
Agent ergänzte diese Guard. Die erneute positive Prüfung bestand;
duplizierter Case2, fehlender Case6 und umgekehrte Reihenfolge wurden
an der Manifestgrenze abgewiesen. Details:
`tyres/output/reconstruction/sport225-derived-patch-v4-oracle-negative-gate-20261205/review.json`.

Die physische Gleichsetzung bleibt auf das zertifizierte
Sport225-Einpunktgitter und den geprüften zyklischen Controllerzustand
beschränkt. Sie ersetzt keine unabhängige Integration dieser fünf Fälle
oder eine Validierung allgemeiner P/T/ω²-Gitter.
