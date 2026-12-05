# Sport225 Patch Case0: zehn zusammenhängende Source-Kontaktfälle

Stand 2026-12-05. Die aufeinanderfolgenden Tests 0–9 sind aus TGM,
Source-Profilgrid und explizit geerbtem Controller/History-Zustand berechnet.
Der Ursprung bleibt `source_native_seeded`, also **nicht source-only**.
Die abgeschlossene Fast-Linie für Tests 0–6 und die geprüfte Block-V3-Linie
für Tests 7–9 sind im gehashten Manifest
`tyres/output/reconstruction/sport225-case0-mixed-volume-input-full10-20261205.json`
verbunden (SHA-256 `17a88dadcc607620068c622526c5167cb67db43020591fde55529317fb9b4f91`).
Der alte Test-7-Teilpfad bleibt separat erhalten und ist kein Endpunkt dieser
Linie.

Jeder der zehn Source-Abschlüsse hat `complete=true`,
`stopped=converged_block` und eine erneut aus dem Checkpoint berechenbare
Restkraft unter `0.019311250722448 N`. Der native Vergleich verwendet nur
13 gespeicherte äußere Sektoren mit 637 Knoten; der exakte native
Terminalschritt und die übrige native Mesh wurden nicht erfasst.

| Test | Source-Schritte | Restkraft N | größte Positionsabweichung µm | größte Kontaktlastabweichung N | belastete Knoten Source/Native |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 0 | 13700 | 0.016967 | <0.001 | <0.000001 | 35/35 |
| 1 | 13400 | 0.019172 | 1.215 | 0.023543 | 77/77 |
| 2 | 13500 | 0.017897 | 3.783 | 0.042870 | 121/121 |
| 3 | 13700 | 0.017434 | 3.184 | 0.029862 | 143/143 |
| 4 | 14100 | 0.016573 | 2.030 | 0.031414 | 195/195 |
| 5 | 14400 | 0.017114 | 1.097 | 0.019552 | 233/233 |
| 6 | 15200 | 0.016867 | 0.565 | 0.009003 | 255/255 |
| 7 | 15900 | 0.017726 | 0.345 | 0.007759 | 309/309 |
| 8 | 16300 | 0.018272 | 0.487 | 0.013388 | 317/317 |
| 9 | 16700 | 0.019217 | 1.816 | 0.015280 | 322/322 |

Die äußeren Abweichungen liegen höchstens bei 3.784 µm; das ist ein
physikalisch enger Endvergleich, jedoch kein Nachweis bitgleicher
Source-/Native-Trajektorien. Die native Kontaktlastverteilung an den
erfassten Knoten wurde pro Test unabhängig aus den Raw-Paketen verglichen.

`tyres/tools/build_sport225_source_patch_volume.py` akzeptiert das Voll10-
Manifest und erzeugt
`tyres/output/reconstruction/sport225-case0-source-volume-full10-20261205.json`
(SHA-256 `28af5d4bc168ce4493f6338e10e8d1470b21e9e5c3ef1be7284693642f597f74`).
Das liefert zehn echte Last-/Volumenpunkte und den vollständigen Case0-
Kubikfit für PatchR[10..13]. Für die globalen Lookup-Header 9–11 fehlen
weiterhin die entsprechenden zehn Tests der Cases 1–6; sie bleiben im
Bericht ausdrücklich `null`.

Der anschließend geprüfte Source-R16/D-Producer und sein Native-Orakelvergleich
stehen in der [Flächenkorrektur-Notiz](sport225-source-patch-rd-area-correction-v3-20261205.md).
Die geometrischen, Kraft- und Volumenvergleiche dieser Notiz bleiben
eigenständige Abnahmegrenzen.
