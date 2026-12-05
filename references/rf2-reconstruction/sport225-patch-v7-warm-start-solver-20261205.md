# Sport225 PatchV1: V7-Warmstart und unveränderter C4-Kern

Stand: 05.12.2026. Der [native Reset-Audit](sport225-patch-native-test-reset-audit-20261205.md) belegt: Test0 jedes Falls startet frisch, Test1 übernimmt alle vorherigen Endpositionen und Test2–9 verwenden bei gültigem Cache `2·latest−previous`. Der frühe Kausalvergleich Case7/Test1 verringerte die Endlastabweichung von 1,631 N (kalter Start) auf etwa `1,25e−8 N`; der Test2-Predictor von 3,395 N auf etwa `1,28e−8 N`. Dies belegt die Bedeutung der Startgeometrie für diese endlichen Konvergenzabschlüsse, ohne die physikalischen Kraftgleichungen zu ändern.

## Additiver Quellpfad

- [`qsa_patch_warm_start_v1.py`](../../tyres/reconstruction/qsa_patch_warm_start_v1.py) wählt ausschließlich XYZ-Startpositionen, prüft äußere QSA-IDs, Knotenanzahl und endliche binary64-Werte und liefert einen rohen Positionsdigest plus Zweigbeleg. Bei Sport225-Case7/Test0 ist die äußere ID 75; `1000070` ist nur die interne Fallkennung.
- [`qsa_fast_patch_block_v7.py`](../../tyres/reconstruction/qsa_fast_patch_block_v7.py) verwendet dieselbe unveränderte `rf2_qsa_fast_block_v4.dll` wie V6 und ergänzt allein die Zulassung von Null-Tangentialkraft bei Breite −1 für Cases0–6. Positive/feste Tangentialkräfte der Cases7–10 behalten den V6-Pfad. C4 ist nur eine Include-Hülle des zuvor geprüften C3-Kerns; es wurde keine neue Physik-DLL gebaut.
- [`solve_patch_contact_warm_v7_bounded.py`](../../tyres/tools/solve_patch_contact_warm_v7_bounded.py) baut den Knoten-/Massen-/Tetra-Reset frisch aus TGM und Strukturgrid, ersetzt danach allein die Positionen durch die nachgerechnete `positions.f64le`, trägt Controller/History aus dem echten Vorgänger fort und rechnet blockweise mit 60.000-Schritt-Grenze. Das unveränderte [V6-Checkpointformat](../../tyres/tools/patch_contact_checkpoint_v6.py) enthält eine neue `fast_block_v7_warm`-Provenienz; ältere Checkpoints werden nicht umetikettiert. Reguläre V7-Nachfolger und der echte Legacy-Case0/Test0-Seed besitzen gesonderte Entry-Gates. Ein zukünftiger zertifizierter Singleton-Sprung nach Case7/Test0 ist fail-closed, bis ein eigenständiger Warm-Zertifizierer und ein neues echtes Case2/Test0-Gegenexperiment vorliegen.

## Gezielte ausgeführte Prüfungen

| Grenze | Ergebnis |
| --- | --- |
| Case0/Test7, echter alter Quellcheckpoint Schritt 14.200 → +32/+33/+100 | V7-C4 gegen alten Fast-Löser bei allen dynamischen Feldern, Kontakt, History und Getterzählung bitgenau; [Report](../../tyres/output/reconstruction/sport225-patch-v7-zero-force-32-33-100-20261205.json) und [Verifier](../../tyres/tools/verify_patch_fast_block_v7_zero_force.py). |
| Case7/Test1, echter V6-Checkpoint Schritt 28.000 → +32/+100 | V7 gegen V6 bitgenau bei vollem `PatchContactProgress`, einschließlich zwei Gettern am 100er-Ende; beide nutzten getrennte Fast-Instanzen und dieselbe C4-DLL. Dieser Vergleich ist ein ausgeführter isolierter Check, kein neuer nativer Lauf. |
| Legacy Case0/Test0, genuine konvergiert nach 13.700 Schritten → V7-Case0/Test1 | Der gehashte warme Entry `sport225-patch-case0-test1-warm-v7-entry-review-20261205` bestand die V7-Provenienzprüfung. Ein 100er-Block wurde gerechnet. Thermal wiederholte mit finalem Solver-SHA und verglich Direct200 gegen Resume100→200: dekomprimierter Vollzustand, Controls, Provenienz und Reportphysik exakt; Checkpoint-Manifest-SHA beider Wege `d40fbd8cc341cf0643dfc2ee9c7d8528f291fcd0c53b9cc3e61acff0986a3330`. Die frühen Smoke-Reports mit älteren Solver-Hashes bleiben Vorversionen. |

Die V7-Serie ist noch kein vollständiger Patch-/Lookup-Abschluss. Der nächste echte Test ist Case0/Test1 bis zur Konvergenz, anschließend die restlichen warmen Case0/1-Tests. Für die Singleton-Äquivalenz muss ein separater echter Case2/Test0 aus dem **warmen** Case1/Test9-Handoff integriert und mit Case1/Test0 verglichen werden. Erst danach kann ein neues Zertifikat Cases2–6 als abgeleitete Gleichheit ausweisen; `no_new_checkpoints` bezieht sich dabei nur auf diese abgeleiteten Fälle, nicht auf den echten Case2/Test0-Gegencheck. Die bisherige kalte V6-Linie bleibt getrennt erhalten.

## Rootreview und gestartete Serie

Root überprüfte Direct200 gegen Resume100→200 nochmals unabhängig:
sämtliche dekomprimierten Statefelder, Control- und Manifestbytes gleich,
Dateihashes und alle aktuellen Sourcehashes gültig. Ein Handoff aus dem
offenen 100er-Smoke wurde abgewiesen, ohne einen Nachfolgerordner anzulegen.
Der Test0-Seed behält seine ursprünglichen nativen Kontroll-/Historyahnen.

Die echte neue Serie ist unter
`tyres/output/reconstruction/sport225-patch-cases0t1-to1-warm-v7-20261205`
gestartet. Der [Journalrunner](../../tyres/tools/run_sport_patch_warm_v7_series.py)
verschiebt den Test erst nach tatsächlicher Konvergenz und erneutem
`source_sample`-Gate. Ressourcenlimits sind kein Konvergenznachweis.
Die ursprünglichen Hashbindungen lauten:

| Eingabe | SHA-256 |
| --- | --- |
| Entry-Manifest | `0abe3f057fdead30472e430564905bc84e1ab9a925a7a50301855198a3b0e907` |
| Solver | `9084a34eff51e9aab744a0af21913f9dbcb3273b897de98571d43e49c41ec693` |
| Handoff | `561c4592a2316066662d4b5c65957b6df7b39414992a91633828f279b03f6ce7` |
| Positionsselector | `43bd15c9bc86fa0494850c506b22a5173123eecd5937461abe7d1555cd3227f6` |
