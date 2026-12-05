# Case0/Test7-Einstieg in die neue Blockserie

`tyres/tools/run_sport_patch_cases0_6_block_v3_series.py` ist eine neue, vom eingefrorenen Cases1–6-Runner getrennte Version. `start_case` und `start_test` sind explizite Journal- und Quellhash-Inputs. Bei `start_test>0` muss der abgeschlossene Vorgänger derselbe Case/Test−1 sein; bei `start_test=0` muss es der vorige Case/Test9 sein. Für den geplanten Einstieg gilt `start_case=0,start_test=7,end_case=6` und als Vorgänger der fertige Case0/Test6-Fast-Checkpoint bei Schritt15200.

`prepare_sport_patch_next_block_v3.py` prüfte diesen echten Abschluss samt Batch-Parent und rekonstruierter Konvergenz. Die daraus frisch erzeugten Test7-Controls und die adaptive History sind byteweise identisch mit der bisher laufenden Thermal-Test7-Übergabe: Controls SHA256 `9a6e1ae047f6e0bc3e88976d910541e17d5fea43faefa6d5fe16c0adc209c2dc`, History SHA256 `38a14a79a3dcb5258d2d32c3d11008573c3a2c58942d4ff54432cfd4abb8a141`. Manifest: `tyres/output/reconstruction/sport225-patch-block-v3-test6to7-handoff-20261205/manifest.json`.

Root wiederholte den C-Blockvergleich und den Migrations-Roundtrip unabhängig
und gab den Übergang danach frei. Der alte Runner wurde nach vollständigem
Test7-Schritt6100 kontrolliert beendet; sein Journal und seine Checkpoints
bleiben erhalten. Die neue Serie läuft im unten genannten frischen Ordner.
Der erste bestätigte V3-Block erreichte Test7-Schritt2200, danach6200.
Die neue Linie ist ab Test7 autoritativ; Tests0–6 stammen aus der alten
abgeschlossenen Linie. Ein gemischtes Eingangsmanifest bindet beide Journale.
Je Test entstehen ein Batch-Schritt100-Anchor, ein alter Fast-Schritt200-
Migrationsparent und danach getrennte V3-Block-Checkpoints. Erst ein
revalidierter `converged_block` erlaubt den nächsten Handoff.

## Ausgeführter Start und Wiederaufnahme

```powershell
python tyres/tools/run_sport_patch_cases0_6_block_v3_series.py --tgm tyres/scenarios/qsa_matrix_validation/sport225_onepoint_legacy.tgm --grid tyres/output/reconstruction/sport225-case0-source-patch-profile-20261205.f64le --previous-report tyres/output/reconstruction/sport225-patch-case0-auto-t3to9-20261205/test6-fast-seg08.json --previous-checkpoint tyres/output/reconstruction/sport225-patch-case0-auto-t3to9-20261205/test6-fast-seg08.checkpoint --previous-parent-batch tyres/output/reconstruction/sport225-patch-case0-auto-t3to9-20261205/test6-batch-anchor100.checkpoint --previous-controls tyres/output/reconstruction/sport225-patch-case0-auto-t3to9-20261205/test6-entry/controls.json --previous-history tyres/output/reconstruction/sport225-patch-case0-auto-t3to9-20261205/test6-entry/history.json --start-case 0 --start-test 7 --end-case 6 --segment-steps 2000 --deadline-seconds 300 --max-wall-seconds 43200 --out-dir tyres/output/reconstruction/sport225-patch-cases0t7-to6-block-v3-20261205
```
