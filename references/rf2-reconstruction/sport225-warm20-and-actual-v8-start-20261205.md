# Sport225: Warm20 vollständig, tatsächliche V8-Fortsetzung gestartet

Stand: 05.12.2026. Die erste Planfassung `7feff7e` nennt ausdrücklich
110 fehlende konvergierte Kontaktlastfälle. Der endgültige Pfad rechnet
deshalb alle Fälle 0–10 mit je zehn echten Abschlüssen. Äquivalenzanalysen
werden nicht als zusätzliche Integrationen gezählt.

## Abgeschlossene Cases0/1

Die V7-Serie endete mit Prozess-Exit0, Cursor `(2,0)` und `current=null`.
Der echte alte Case0/Test0 und die 19 neuen warmen V7-Abschlüsse ergeben
20 vollständige Tests. Finales Eingangsmanifest:
`tyres/output/reconstruction/sport225-patch-warm01-manifest-full20-20261205.json`,
SHA-256 `428ffc0e2d1f328c92b7779f2f3935c81eedd850cd3014984d70c792ea7f2a49`.

Aus allen zehn Case1-Zuständen erzeugte der unveränderte V3-Producer
`sport225-case1-source-patch-rd-warm-v7-20261205/`. Report-SHA-256:
`2adf91907dd9308fca78f61b2bfc283b0388f9670f3a3d3a314438bb32037683`.
Die warme Provenienzhülle liegt unter
`sport225-case1-source-patch-rd-warm-v7-wrapper-20261205/`, Report-SHA-256
`3d7d18ca99066c7fe411f9b8a67ce37ea3164c16eabcf1193695b43806ff0450`.
Alle relativen Ergebnisverzeichnisse liegen unter `tyres/output/reconstruction/`.

Der getrennte Native-Vergleich bestätigt R **8/16** und D **7644/7644**
bitgenau; die D-Abweichung ist maximal und im RMS null. Root verglich
zusätzlich sämtliche 30.576 D-Bytes unmittelbar mit dem gehashten nativen
Case1-Block. Beide besitzen SHA-256
`17b5e5ce805ffc18fdad07f3dddb02def007ed402a1076a746d0fea6a1aa722b`.
Zusammen mit dem [warmen Case0](sport225-case0-warm-source-patch-rd-20261205.md)
sind damit beide ersten vollständigen Patchfelder aus wirklichen
Quellgleichgewichten erzeugt. Die ursprüngliche native Kontroll-/History-
Anfangsherkunft bleibt ausdrücklich erhalten.

## V8 ohne übersprungene Fälle

Der neue [Journalrunner](../../tyres/tools/run_sport_patch_warm_all_actual_v8_series.py)
beginnt ausschließlich beim echten Case1/Test9-Elternzustand und einem
frischen Case2/Test0. Er verwendet den unveränderten V7-Solver und dieselbe
C4-DLL. Für alle folgenden Tests entstehen eigene Reports, Checkpoints
und Positionsübergaben. Es gibt keinen Zertifikatssprung.

Der erste tatsächliche V8-Abschluss ist Case2/Test0 nach **12.800 Schritten**
mit Restfehler **0,018048835542 N**. Sein eigener Report ist
`sport225-patch-cases2to10-warm-all-actual-v8-20261205/case2-test0-v8-warm-seg07.json`.
Der [separate Posthoc-Beobachter](../../tyres/tools/compare_sport_patch_warm_v8_native_final_fv.py)
liefert etwa `1,09e−8 N` Last- und `2,78e−17 m³` Volumendifferenz zum
nativen Endheader. Er liest das Orakel erst nach der Quellprüfung.

Der [kombinierte Manifestproducer](../../tyres/tools/build_sport225_patch_warm_all_actual_v8_manifest.py)
bindet das echte Warm20-Manifest und einen unveränderlich eingebetteten
V8-Journaltext. Root erzeugte daraus unabhängig den Teilstand
`sport225-all-actual-v8-root-prefix21-20261205.json`: 21 tatsächliche
Abschlüsse im Inventar, 20 R/D-Eingangsrecords aus den beiden vollständigen
Zehnergruppen. Der einzelne Case2/Test0 erzeugt kein fertiges Case2-Feld.
Die [neue R/D-Hülle](../../tyres/tools/wrap_sport225_patch_warm_actual_v8.py)
verlangt jeweils zehn wirkliche Testabschlüsse.

Der Enddatensatz benötigt weiterhin alle noch fehlenden V8-Fälle bis
Case10/Test9, danach den Lookup aus 70 tatsächlichen Fits 0–6 und den
vollständigen Export-/MATLAB-Nachweis. Ein bestandener Startblock oder ein
fertiger Case2/Test0 ersetzt diese Abschlüsse nicht.
