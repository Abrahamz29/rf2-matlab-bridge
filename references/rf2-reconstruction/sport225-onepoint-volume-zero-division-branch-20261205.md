# Sport225-Einpunkt: tatsächlicher nativer Volumen-Blend-Zweig

**Nachtrag nach Abschluss der 115 Tests am 2026-12-05:** Der finale reine
Speicher-Snapshot `tyres/output/reconstruction/sport225-final-idle-lookup-patch-20261205-run1/report.json`
enthält alle 110 Testpaare, 11 PatchR-Blöcke und den geschriebenen Lookup-Record.
Case 0 und die tatsächlich gewählten Seitenfälle 2/4/6 haben jeweils positives
R[10]; alle sieben Case-Koordinaten sind identisch mit der Einpunkt-Query.
Der unten hergeleitete `DIVSD 0/0`-Zweig wurde damit in dieser Folge tatsächlich
genommen. Header9–11 sind jeweils NaN mit Rohbitmuster
`0xfff8000000000000`. Die Source-Kubikinterpolation reproduziert alle 44
gespeicherten R[10..13]-Wörter der elf Fälle bitgenau; Bericht und Rechenweg:
`tyres/output/reconstruction/sport225-final-patch-volume-fit-20261205.json`
und `tyres/tools/compare_sport225_final_patch_volume.py`. Die unten stehende
Beschreibung fehlender finaler Orakel dokumentiert den früheren Kenntnisstand.

Stand: 2026-12-05. Read-only-Prüfung der lokalen ModMode-Decompilation `tyres/output/reconstruction/modmode-runtime/0x14099f260.c` (SHA-256 `428849b4c1896996d6bdd6a348f3b82fc0e8e1f817ce3c22b923895029a688fb`) und der zugehörigen ASM (SHA-256 `de3f2458490af5b8f0672bf9c5d6bf287ccf7653da316733283978058a7b2fd9`). Installiertes ModMode-Image und Sport225-TGM sind in `sport225-onepoint-legacy-build-20261130.md` identifiziert. Kein neuer Targetlauf und kein Targetwrite.

## Tatsächliche Koordinaten und Verzweigungen

Die TGM `tyres/scenarios/qsa_matrix_validation/sport225_onepoint_legacy.tgm` (SHA-256 `eb5aebde5123541c0ff8765c2eb70e45a39962e6d4732af2f6d22fbf596e7506`) hat je genau einen P/T/R²-Wert: `(234100 Pa, 353.15 K, 0)`. Native Fallvorbereitung `0x14099f260.c:2011–2050` bildet MID mit `(n−1)*0.5` und Fälle 1–6 mit `(n−1)*0.25/0.75`; bei `n=1` sind alle Koordinaten null. Die Achseninterpolation nimmt damit für MID und alle Seitenfälle denselben TGM-Wert. Der native Fallzustand erhält diese Achsen aus dem Testrecord bei `+0x408/+0x410/+0x418` (`0x14099f260.c:1070–1079`). Der tatsächlich beobachtete MID-Kandidat hat `(234100,353.15,0)` (`sport225-mid-volume-header-candidate-20261130.md`).

Die finale Lookup-Schleife (`0x14099f260.asm:3505–3625`) schreibt Header9–11 **zuerst null** (`0x1409a350d–3517`). Sie prüft danach MID-R[10] bei `0x1409a351c–352a`: `MID<=0` oder ungeordnet überspringt die gesamte Mischung und belässt null. Bei positivem MID wählt jede Gleichheit `MID<=query` die oberen Seitenfälle **2, 4, 6** (`0x1409a3567–3572`, `0x1409a3601–360d`, `0x1409a369c–36a7`). Für jeden Seitenfall prüft sie vor der Achsendivision dessen R[10] mit `COMISD/JBE`: `side<=0` oder ungeordnet überspringt nur diesen Achsenbeitrag (`0x1409a3576–3585`, `0x1409a3611–3620`, `0x1409a36ab–36ba`). Bei positivem Seiten-R[10] führt sie tatsächlich `DIVSD (query−MID)/(side−MID)` aus (`0x1409a359f`, `0x1409a363a`, `0x1409a36ce`). Für den Einpunktfall sind **Zähler und Nenner beide null**. Es folgt kein endlicher Ersatzwert und kein NaN-Filter vor der Skalierung und den Writes `0x1409a3724–3746`.

| Bedingung im finalen nativen Zustand | Belegter Pfad | Ergebnis für Header9–11 |
| --- | --- | --- |
| MID-R[10] nicht positiv | initiale Nullschreibungen; Blend übersprungen | exakt null |
| MID-R[10] positiv, alle gewählten Side-R[10] nicht positiv | drei Achsenbeiträge übersprungen; MID-Skalierung | endlich, falls MID-R[10] endlich und ungleich null |
| MID-R[10] positiv, mindestens ein gewählter Side-R[10] positiv | mindestens eine `DIVSD 0/0`, anschließend arithmetische Fortpflanzung ohne Filter | NaN bei regulärem IEEE-754-Verhalten; kein endlicher Korrekturzweig sichtbar |

Die native Rechenlogik **erzwingt also keine endlichen Werte** für eine Einpunkt-QSA. Sie beweist zugleich nicht, dass die tatsächlich vollendete Sport225-Folge den NaN-Pfad nimmt: Die finalen R[10] der Fälle 2/4/6 wurden lokal noch nicht beobachtet. Der bekannte positive MID-R[10]-Wert `0.031778938350467724 m³` ist eine aus zehn nativen Testrecords berechnete Source-Kandidatur, keine gespeicherte finale native Fallstruktur.

## Umfang der vorhandenen Orakel

Die Original-Sport225-TGM `tyres/cache/tgm/BFGoodrich_g-ForceSport_225-50-R16x7__aad9761f6030.tgm` enthält 60 alte LookupData-Records; alle 60 haben Header9–11 gleich null. Die abgeleitete Einpunkt-TGM kopiert Record28 bytegenau; ihre drei Werte sind ebenfalls null. Das installierte `pTool/sp1.tgm` ist dieselbe vor dem neuen QSA-Lauf gespeicherte Einpunkt-Eingabe. Die native Matrixaufnahme `sport225-onepoint-native-matrix-20261130` liegt vor Patch und hat ebenso null. Keine dieser Nullbeobachtungen ist ein **finales Post-Patch-Lookup**. Der lokale Case7-Recorder `sport225-patch-case7-first-20261205-run1` enthält nur `before.json`, keine vollständigen Post-Case6-Koeffizienten oder Lookup-Werte. Weitere lokale finale Post-Patch-Onepoint-Pakete wurden bei dieser Prüfung nicht gefunden.

Für eine definitive Aussage über den tatsächlich geschriebenen Sport225-Endwert genügen entweder ein vorhandener geprüfter Post-Case6-Fallblock mit MID/2/4/6 R[10] **oder** ein Post-Patch-Lookup-Record derselben nativen Folge. Bis dahin bleibt die branchgenaue Bedingung das belastbare Ergebnis. Der Source-Volume-Producer wurde in dieser Prüfung nicht verändert.
