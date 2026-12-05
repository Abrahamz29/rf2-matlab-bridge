# Explizite Patch-Fast→Block-V3-Migration

`solve_patch_contact_fast_block_v3_bounded.py` lädt einen unveränderten Fast-Checkpoint samt originalem Batch-Parent. Der neue Checkpoint erhält `backend=fast_block_v3` und bindet alle alten Eingangs-/Quell-/Binärhashes, den neuen Block-Wrapper/Builder/C-Quellhash, den V3-DLL-/Buildhash sowie Manifest-, State- und Control-Hash des Fast-Migrationsparents. Jede Fortsetzung liest diese neue Provenienz strikt; kein alter Checkpoint wird umbenannt oder überschrieben. Die Verarbeitung läuft in höchstens 100-Schritte-Blöcken bis zum angegebenen Schrittlimit, Zeitlimit oder echten Konvergenzblock.

Die getrennte Test6-Prüflinie nutzte den abgeschlossenen, nativen Controller-Ahnen folgenden Fast-Checkpoint bei Schritt8100. Migration zu8200 und Resume zu8300 schrieben jeweils einen neuen Checkpoint. `verify_patch_fast_block_v3_migration.py` las den finalen Checkpoint erneut mit voller Provenienz und verglich Zustand, Kontakt, adaptive History und Schritte gegen eine neue Fortsetzung des alten Fast-Pfades 8100→8300: **alle Felder Float64-bitgenau**, vier Getter. Bericht: `tyres/output/reconstruction/sport225-patch-fast-block-v3-migration-test6-8300-compare.json`. Das ist ein isolierter Test; die laufende Case0-Serie blieb auf Fast.

Ein weiterer isolierter Lauf startete Case0/Test5 bei Schritt14100 und konvergierte mit V3 echt bei14400. `prepare_sport_patch_next_block_v3.py` validierte dieses Abschluss-Checkpoint und bereitete Test6 mit frischer TGM-Geometrie, Nullkräften/-geschwindigkeiten sowie geerbten Ramp-/Damping-/History-Werten vor. Die resultierenden `controls.json` und `history.json` sind byte- und SHA256-identisch mit der vorhandenen Thermal-Test6-Übergabe. Belege: `tyres/output/reconstruction/sport225-patch-fast-block-v3-migration-test5-final14400.json` und `sport225-patch-fast-block-v3-test5to6-handoff-20261205/manifest.json`.

`run_sport_patch_cases1_6_block_v3_series.py` ist der neue journalisierte Serienpfad. Er beginnt erst nach einem echten Case0/Test9-Abschluss, baut für jeden neuen Test einen Batch-Schritt100-Anchor und einen alten Fast-Schritt200-Migrationsparent, führt danach nur V3-Blöcke fort und übergibt ausschließlich nach revalidierter Konvergenz an den nächsten frischen Test. Grid-/Controller-/History-Ursprungslabel bleiben unverändert (`source_native_seeded` für die bisherige Linie). Der Serienpfad wurde syntaktisch geprüft, aber noch nicht gestartet; seine tatsächliche Fortsetzung erfordert die separate Root-Entscheidung nach Case0/Test9.

## Migrationstest wiederholen

Root wiederholte den untenstehenden Roundtrip-/Alt-Fast-Vergleich unabhängig:
8100→8300, sämtliche Felder bitgleich, vier Getter, gebundene Parent- und
Checkpoint-Manifeste. Bericht:
`sport225-patch-fast-block-v3-migration-root-recheck-20261205.json`.

```powershell
python tyres/tools/verify_patch_fast_block_v3_migration.py --parent-report tyres/output/reconstruction/sport225-patch-case0-auto-t3to9-20261205/test6-fast-seg04.json --parent-checkpoint tyres/output/reconstruction/sport225-patch-case0-auto-t3to9-20261205/test6-fast-seg04.checkpoint --block-report tyres/output/reconstruction/sport225-patch-fast-block-v3-migration-test6-8300.json --block-checkpoint tyres/output/reconstruction/sport225-patch-fast-block-v3-migration-test6-8300.checkpoint --tgm tyres/scenarios/qsa_matrix_validation/sport225_onepoint_legacy.tgm --grid tyres/output/reconstruction/sport225-case0-source-patch-profile-20261205.f64le --controls tyres/output/reconstruction/sport225-patch-case0-auto-t3to9-20261205/test6-entry/controls.json --history tyres/output/reconstruction/sport225-patch-case0-auto-t3to9-20261205/test6-entry/history.json --out tyres/output/reconstruction/sport225-patch-fast-block-v3-migration-root-recheck-20261205.json
```
