# PatchR/D-Producer für weitere Sport225-Fälle

Stand: 2026-12-05. Der geprüfte Case0-Producer und sein Voll10-Output sind
eingefroren. `tyres/tools/build_sport225_source_patch_cases_v2.py` ist eine
getrennte Version für Case0–10. Sie filtert ein geordnetes Source-Manifest
nach Fall, interpoliert dessen strukturelles Profil und berechnet die zehn
Höhen/49×13 vorbereiteten Koordinaten. Alle vorhandenen Testeinträge müssen
vollständig konvergierte, gehashte Source-Checkpoints sein. Fehlende Tests
ergeben nur Inventar und rohe Source-Records; R/D werden erst nach zehn
wirklichen Testabschlüssen ausgegeben.

Für Case1–6 gelten dieselben Y-up-Headerregeln wie für Case0 mit dem zum Fall
gehörigen Druck-, Temperatur- und Rotations-Query. Für Case7–10 setzt der
gespeicherte native Caller `0x14099f260.c:648–664` Header7/8 aus QSA+b8/c0,
sofern die expliziten Targetpositionen +98/+a0 null sind. Die V2-Version
verwendet dann den Quellzustand `patch_force`, prüft Achse/Vorzeichen und
verwirft widersprechende Targets. Der zugehörige neue
`compare_sport225_source_patch_cases_v2_oracle.py` liest die endgültigen
gehashten nativen R/D-Blöcke erst nach der Source-Erzeugung.

V2 wurde mit dem vollständigen Case0-Manifest geprüft: rohe und verarbeitete
Records sowie R16/D7644 sind bytegleich zum eingefrorenen Case0-Producer;
der getrennte Oraclevergleich reproduziert 8/16 exakte R-Doubles und 25/7644
exakte D-Floats. Case7 ohne echte Source-Tests liefert nur ein 0/10-Inventar.
Für Case1–10 steht die echte zehn-Test-Abnahme noch aus.
