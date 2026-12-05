# Sport225 Patch Case0: Source-Checkpoint bis PatchR/D

Stand: 2026-12-05. `tyres/tools/build_sport225_source_patch_case.py` liest ein
geordnetes Manifest aus `build_sport225_case0_volume_manifest.py`. Für jeden
Test überprüft es Report- und Checkpoint-Hashes, Quellmodule, TGM- und
Strukturprofil-Identität und berechnet die Konvergenzmetrik aus dem gespeicherten
11956-Knoten-Zustand erneut. Es akzeptiert nur vollständige 100er-Blöcke.

Das 49-Knoten-Profil stammt aus
`sport225-case0-source-patch-profile-20261205.f64le`; der Source-Grid- und
Controller-Stamm bleibt **native-seeded**. Test0 trägt literal `native` für
Controller/History, spätere Tests `source_native_seeded`. Damit ist die
Kontaktlösung source-berechnet, aber die Gesamtkette nicht source-only.

Der Producer berechnet die zehn Höhen und 49×13 vorbereiteten Koordinaten aus
dem Profil, liest 13 äußere Querschnitte mit Position und Kontaktlast aus
jedem konvergierten Source-Checkpoint, und bildet daraus die 16 Header-Doubles,
Last/Volumen und rohe 49×13×4-Records. Erst bei zehn vollständigen Tests
werden Lastdichten, Querschnittsfüllung, PatchR16 und PatchD49×12×13f32
berechnet. Er liest keine nativen Patch-Rohpakete; solche Pakete dürfen erst
in einem getrennten Vergleich verwendet werden.

Die Teilaufnahme
`tyres/output/reconstruction/sport225-case0-source-patch-rd-partial-v2-20261205`
enthält sechs Testrecords, fehlend 6–9, ohne erfundene R/D-Werte. Der neue
Test0-Header stimmt mit dem unabhängigen vorhandenen Source-Header-Audit
wortgleich überein; dessen Vergleich zum nativen Rohpaket ergab 14/16 Header-
Doubles bitweise, maximale Differenz 1.256e−17, Lastdifferenz 1.095e−8 N,
Volumendifferenz 2.984e−16 m³.

Der getrennte nachgelagerte Native-Vergleich
`sport225-case0-source-patch-rd-partial-oracle-20261205.json` findet über
sechs Tests 84/96 exakte Header-Doubles, 3018/3822 exakte Kontaktlasten,
4/3822 exakte vorbereitete Koordinaten und 0/3822 exakte Tiefen. Das
Structural-Profil und die konvergierten Solverschritte sind numerisch nahe,
jedoch nicht identisch zu den separaten nativen Rohpaketen. Das ist keine
PatchD-Paritätsaussage; sie ist erst nach Test9 möglich.
Die größten Abweichungen sind 1.21e−13 m in der vorbereiteten Koordinate,
3.78e−6 m in der Tiefe und 0.0429 N in einer Kontaktlast.

Nach Test6 entstand zusätzlich
`sport225-case0-source-patch-rd-partial7-20261205`: sieben vollständig
validierte Source-Records, fehlend 7–9, weiterhin ohne R/D-Ausgabe.

Die spätere Case0-Fortsetzung wechselte auf den Block-V3-Solver. Der
Thermal-Agent erzeugt dafür mit
`tyres/tools/build_sport225_case0_mixed_volume_manifest.py` ein streng
gebundenes Manifest aus alten Tests0–6 und neuen Tests7–9. Der R/D-Producer
akzeptiert das Schema backendneutral; die ersten sieben Rohrecords des
gemischten Manifests sind bytegleich zum bisherigen sieben-Test-Output.

## Vollständiger Case0-Abschluss

`sport225-case0-mixed-volume-input-full10-20261205.json` bindet alle zehn
wirklich konvergierten Tests. Die Ausgabe
`sport225-case0-source-patch-rd-full10-20261205` enthält PatchR16 (128 Byte),
PatchD49×12×13f32 (30.576 Byte), zehn rohe und zehn verarbeitete Records;
der Bericht bindet 81 tatsächlich geladene lokale Quellmodule per SHA-256.

Der getrennte Oraclebericht
`sport225-case0-source-patch-rd-full10-oracle-20261205.json` vergleicht gegen
den vollständig gehashten finalen Native-Snapshot. R ist 8/16 Doubles
bitgleich, D 25/7644 float32-Werte. Maximaler absoluter D-Fehler: 8551.875
in der Lastdichteeinheit; RMS 2929.081. Bezogen auf das größte native D
sind das 1.041 %, bezogen auf den nativen D-RMS 1.018 %. Die gemischten
R-Einheiten verlangen einen Vergleich je Index: beispielsweise R10 als
Volumenkoeffizient weicht 2.618e−8 m³ ab (relativ 8.24e−7), während R0
eine sehr kleine Ringrotation ist und sein relativ großer Fehler von 22.7 %
einem absoluten Fehler von nur 1.057e−9 entspricht. Der nachgelagerte
Vergleich ändert keinerlei Source-Input.

Quellen: `tyres/reconstruction/qsa_patch_case_producer.py`,
`qsa_patch_structural_grid.py`, `qsa_patch_test_record.py`,
`tyres/tools/build_sport225_source_patch_volume.py`,
`tyres/tools/audit_sport_patch_source_test0_header.py`, sowie die obigen
lokalen Source-Checkpoints und Native-Orakelpakete.
