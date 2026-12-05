# Sport225 Case0: vollständige warme Quellrechnung bis PatchR/D

Stand: 05.12.2026. Alle zehn Kontaktlaststufen des ersten Patchfalls liegen
mit der rekonstruierten nativen Startstrategie vor. Test0 ist der genuine
alte Batch-Abschluss; Tests1–9 sind eigene V7-Warmrechnungen. Der
[Reset-/Cacheaudit](sport225-patch-native-test-reset-audit-20261205.md) und
die [V7-Anfangsprüfung](sport225-patch-v7-warm-start-solver-20261205.md)
beschreiben die unveränderte C4-Physik und den geänderten Testübergang.

## Tatsächliche Integrationen und Herkunft

| Test | Schritte bis zur Konvergenz | Startpositionen |
| --- | ---: | --- |
| 0 | 13.700 | Frischer Reset, echte Legacy-Quelle |
| 1 | 13.400 | Endpositionen des Tests0 |
| 2 | 12.600 | `2·Ende1−Ende0` |
| 3 | 13.000 | `2·Ende2−Ende1` |
| 4 | 14.100 | `2·Ende3−Ende2` |
| 5 | 13.200 | `2·Ende4−Ende3` |
| 6 | 15.000 | `2·Ende5−Ende4` |
| 7 | 15.000 | `2·Ende6−Ende5` |
| 8 | 13.100 | `2·Ende7−Ende6` |
| 9 | 14.700 | `2·Ende8−Ende7` |

Der gehashte Voll10-Eingang ist
`tyres/output/reconstruction/sport225-patch-warm01-manifest-case0full-20261205.json`
(SHA-256 `bedb612b748df32702d1739e9efa514a161e8d9416055b728a64253c111f3998`).
Seine zehn echten Reports und Checkpoints werden erneut auf Konvergenz,
Dateihashes, Controls, History und Positionscache geprüft. Die ursprüngliche
Kontroll-/Historyherkunft bleibt `native`, das strukturelle Profil
`source_native_seeded`. Die neue Rechnung wertet diese Anfangsahnen nicht auf.

Der eingefrorene V3-Producer erzeugt aus diesen Zuständen R16 und D49×12×13:
`tyres/output/reconstruction/sport225-case0-source-patch-rd-warm-v7-20261205/`.
Report-SHA-256:
`38659b70cc6a33090fd48d8aec594fdd64b53e98898b0a1459ba525f2195a941`.
Die getrennte Hülle unter
`sport225-case0-source-patch-rd-warm-v7-wrapper-20261205/` erhält dieselben
R/D-Wortbytes und bindet zusätzlich die Warmstart-Provenienz. Der
R/D-Producer liest keine nativen Patch-Ergebnisse.
Root wiederholte den kompletten V3-Producer unabhängig unter
`sport225-case0-source-patch-rd-warm-v7-rootreview-20261205/`:
Report, rohe Testrecords, verarbeitete Records, R16 und D stimmen
sämtlich bytegenau mit dem ersten Ergebnis überein.

Die ausführbaren Werkzeuge sind der
[Warm01-Manifestproducer](../../tyres/tools/build_sport225_patch_warm01_manifest_v1.py),
der unveränderte [V3-R/D-Producer](../../tyres/tools/build_sport225_source_patch_cases_v3.py)
und die [warme Provenienzhülle](../../tyres/tools/wrap_sport225_patch_warm_rd_v7.py).
Die eigenständigen Last-/Volumenvergleiche benutzen den getrennten
[V7-Posthoc-Beobachter](../../tyres/tools/compare_sport_patch_warm_v7_native_final_fv.py).

Der vollständige Rechenlauf ab dem erhaltenen Manifest ist reproduzierbar:

```powershell
python tyres/tools/build_sport225_source_patch_cases_v3.py `
  --input tyres/output/reconstruction/sport225-patch-warm01-manifest-case0full-20261205.json `
  --case 0 --out <frisches-output-verzeichnis>
```

## Getrennter Vergleich mit dem nativen Ergebnis

Der Posthoc-Bericht lautet
`tyres/output/reconstruction/sport225-case0-source-patch-rd-warm-v7-oracle-20261205.json`.
Er verwendet die separat erhaltene native Elf-Fälle-Endaufnahme.

| Feld | Ergebnis |
| --- | --- |
| R16 | 8/16 binary64-Werte bitgleich; übrige Fehler pro Feld im Bericht |
| D49×12×13 | **7.643/7.644 float32-Werte bitgleich** |
| Größte D-Abweichung | **0,015625 Pa**, an Profilknoten27/Auslenkungsindex9/Umfangsindex10 |
| D-RMS-Abweichung | **0,000178714457 Pa**, relativ zum nativen D-RMS `6,2123e−10` |
| Mittlere Umfangsspalte6 | Alle 49×12 Werte bitgleich |

Die ältere korrekte Flächenformel mit kalten Teststarts hatte etwa 97,44 Pa
RMS und maximal 577,14 Pa D-Abweichung. Der Warmstart erklärt diese
Restdifferenz nahezu vollständig. Dies belegt die native Ablaufregel und
die gemeinsame Datenverarbeitung für diesen Fall. Der einzelne verbleibende
float32-Unterschied begründet keine weitere Modelländerung oder engere
Abbruchtoleranz. Simulatorparität ist kein Nachweis realer Messgenauigkeit.

Die [aktualisierte Grafik](../../docs/tyre/figures/sport225-case0-patchd-warm-source-native.svg)
zeigt die zentrale Umfangsspalte. Die dort weiße Fehlerkarte ist korrekt:
Der einzige abweichende Wert liegt in Umfangsspalte10. Der globale
Maximalort steht im gehashten Plotbericht
`sport225-case0-patchd-warm-plot-20261205.json`.

Noch offen sind der warme Case1-Abschluss und die tatsächlichen
Cases2–10 bis Test9, insgesamt 110 echte Fit-Testabschlüsse gemäß erster
Planfassung, sowie der Lookup-/Export-/MATLAB-Abschluss. Die reale
Case2/Test0-Rechnung kann zugleich den Zyklusvergleich liefern; ein
Äquivalenzbeleg wird im 110er-Enddatensatz nicht als Integration gezählt.
Der einzelne vollständige Case0 ersetzt keinen dieser Nachweise.
