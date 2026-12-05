# Patch-Fälle 7–10: feste Seitenkraft und automatische Breite

Geprüft 2026-12-05 an der lokalen ModMode-Decompilation
`tyres/output/reconstruction/modmode-runtime/0x14099f260.c`,
`0x140991540.c`, `0x140991460.c` und `0x140987ac0.c` sowie an
`tyres/tools/audit_sport_patch_fixed_force_setup.py`. Zweck: die
Initialisierung der letzten vier PatchV1-Fälle vor einem langen Solve
eingrenzen. Der numerische Report liegt unter
`tyres/output/reconstruction/sport225-patch-fixed-force-source-static-v2-20261205.json`.

`99f260.c:2052–2064` schreibt für Case 7/8 das negative/positive
`LateralTestForce` nach QSA `+0xb8`, für Case 9/10 analog das
`LongitudinalTestForce` nach `+0xc0`. **Korrektur 2026-12-05:** Der alte
Fallback von 5000 N im aktiven `qsa_patch_source_setup` war für den
aktuellen Build falsch. `0x1409ac190.c:66–67` setzt beide QSA-Constructor-
Slots `+0x270/+0x278` bitgenau auf `0x40a3880000000000` = **2500 N**.
Sport225 hat keine der beiden TGM-Assignments. Die getrennte
`qsa_patch_force_defaults_v2.py` liefert daher 2500 N; die laufende
Case0–6-Provenienz wird nicht geändert. Der unten genannte ursprüngliche
5000-N-Report ist historisch und durch den neuen `...-v2-...json`-Report
ersetzt.
Die Positionsziele `+0x98/+0xa0` bleiben null. `991540` überschreibt eine
Kraft nur bei einem **nichtnulligen Positionsziel**. Es berechnet bei
Kraft ungleich null und Breite `+0xb0 <= 0` die Breite aus zentralem
Profilradius, Ebene und Section-Zahl neu. `991460` setzt daraus die
Auswahlkanten; `987ac0` verteilt die Kräfte auf die ausgewählten äußeren
Knoten nach Masse. In der Rekonstruktion entspricht das
`patch_source_settings` → `feedback_prepare` → `selection_descriptor` →
`distribution_reciprocals`/`initial_forces`.

Für die source Profileingabe Sport225 ergeben Test 0 und Test 9 je Case:

| Case | Kraft X/Z [N] | Breite Test 0 | Breite Test 9 | maximale Lastsummenabweichung [N] |
| --- | --- | ---: | ---: | ---: |
| 7 | −2500 / 0 | −2.0 | −12.989711398980889 | 4.6e−13 |
| 8 | +2500 / 0 | −2.0 | −12.989711398980889 | 4.6e−13 |
| 9 | 0 / −2500 | −2.0 | −12.989711398980889 | 4.6e−13 |
| 10 | 0 / +2500 | −2.0 | −12.989711398980889 | 4.6e−13 |

Die für den Audit genutzte Profilzelle hat native Vorfahren; die
geerbten Controllerwerte stammen aus einem native-seeded Source-Handoff.
Die Prüfung bestätigt den statischen Kraftpfad und die rechnerische
Normierung, **nicht** das native Kräfte- oder Breitenresultat der Fälle
7–10 nach einem Integrationsschritt. Ein entscheidender Capture wäre die
erste `99f260`-Setup-Grenze eines dieser Fälle mit QSA `+0x88`, `+0x98`,
`+0xa0`, `+0xb0`, `+0xb8`, `+0xc0`, `+0x270`, `+0x278`, danach
`991540`-Ein-/Ausgang und die erste `b82e0`-Kraftausgabe samt äußerer
Knotenmasse. Der bestehende positive Source-Initialisierungsweg sperrt
Case 7–10 deshalb weiterhin bis zu dieser nativen Gegenprobe.
