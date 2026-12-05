# Sport225 PatchV1-Fälle 1–6: vorbereiteter Source-Lauf

Stand: 2026-12-05. Die Case0-Kontaktserie des Thermal-Agenten läuft noch;
Fälle 1–6 wurden hier **noch nicht** als Kontaktgleichgewicht gelöst.
Der unabhängige statische Test
`tyres/tools/audit_sport_patch_case1_6_setup.py` mit dem bestehenden
`sport225-case0-source-patch-profile-20261205.f64le`-Grid ergibt
`sport225-patch-case1to6-source-native-seeded-setup-20261205.json`.
Für die Einpunktachsen 1×1×1 sind alle sieben Cases0–6 an derselben
P/T/R²-Gridkoordinate; 7/7 Profile und die zehn Plane-Heights sind
bitidentisch. Test0-Höhe ist `−0.31635630452993435 m`, Test9-Höhe
`−0.27241833028598206 m`. Der Audit löst keine Kontaktkräfte.

Die echte native-order Folge benötigt den aus dem jeweils letzten
konvergierten Test geerbten Controller (Ramp/Damping) und die globale
AdaptiveHistory. `tyres/tools/prepare_sport_patch_next_case_fast.py` prüft
deshalb den Fast-Test9-Endbericht, Batch-Parent, alle Hash-Provenienzen und
das neu berechnete Abschlusskriterium, bevor er Test0 des nächsten Falles
mit frischer TGM-Geometrie und Null-Dynamik vorbereitet. Origins werden
unverändert weitergegeben. Der neue Journalrunner
`tyres/tools/run_sport_patch_cases1_6_fast_series.py` setzt dann Test0–9 je
Fall mit 100 Batch-Ankerschritten und fortsetzbaren Fast-Segmenten fort;
jeder Test muss an einem echten konvergierten 100er-Block enden.

Die aktuelle Grid-/Controller-/History-Linie ist ausdrücklich
`source_native_seeded`, **keine reine SourceIdle-Linie**. Die reine
Case0-Strukturfolge bis Step22000 darf diese Kontakt-Checkpoints nicht
stillschweigend umbenennen. Die identischen Einpunktprofile machen die
statische Vorbereitung unabhängig von der laufenden Case0-Serie; der
Kontaktlauf selbst bleibt wegen Controller/History-Handoff seriell und beginnt
erst nach deren autoritativem Case0/Test9-Checkpoint. Für Cases7–10 gilt ein
separates Fixed-Force-Setup; diese Tools sind bewusst auf Cases1–6 begrenzt.
