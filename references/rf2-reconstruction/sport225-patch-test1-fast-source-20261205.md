# Patch Case 0/Test 1: Fast-Migration und Abschluss

Geprüft 2026-12-05 an `tyres/tools/solve_patch_contact_fast_bounded.py`,
`prepare_sport_patch_next_test_fast.py`, den Source-Checkpoints unter
`tyres/output/reconstruction/sport225-patch-case0-test1-*` und dem
gespeicherten nativen Test 6 aus `sport225-patch-raw-20261130-18132`.

Der bisherige Batch-Solver lieferte bei lokalem Schritt 4.800
0.5894985837489612 N Restfehler. Ein separater Fast-Checkpoint band
seine Provenienz an das vollständige, hashvalidierte Batch-Elternmanifest.
Batch und Fast aus Schritt 4.000 ergaben nach einem Schritt exakt gleiche
State-, Contact-, History- und Step-Daten. Zwei Fast-Schritte direkt bzw.
mit Split-Resume ergaben identisches dekomprimiertes State-JSON und
Control-Bytes. Der echte Test 1 konvergierte bei Schritt 13.400 mit
0.01917151622288979 N gegen die Schwelle 0.019311250722447982 N.
Report und Abschlusszustand sind `sport225-patch-case0-test1-fast-seg17-20261205.json`
und `.checkpoint`.

Der native Raw-Test 6 erfasst 637 äußere Knoten; ein exakt identischer
nativer Endschritt und die vollständige innere Meshlage liegen nicht vor.
Quelle und Native haben 77 positive Kontaktknoten; 560/637 Lasten sind
bitweise gleich. Die maximale Positionsabweichung ist 1.2149994 µm,
also etwa 3.86e−6 eines 315-mm-Radius. Die maximale einzelne
Kontaktnormallastabweichung ist 0.023543 N. Die Lastsumme unterscheidet
sich um 0.395600309 N bei rund 1759 N, also 0.0225 %. Das berechnete
Luftvolumen unterscheidet sich um 8.59048e−8 m³. Von den ersten
16 Patch-Record-Doubles sind 14 bitweise gleich; die übrigen beiden
Rotationswerte unterscheiden sich maximal um 2.81602e−9 rad. Quellen:
`sport225-patch-case0-test1-fast-native-final-20261205.json` und
`sport225-patch-case0-test1-fast-record-summary-20261205.json`.

Diese Abweichungen sind für die strukturelle Form und die Lastkurve klein,
können aber in PatchR/PatchD und daraus in Lookup-Ausgaben fortbestehen.
Der Handoff zu Test 2 prüfte Elternmanifest, Fast-Provenienz,
Abschlusszustand und die neu berechnete Konvergenzmetrik. Er übernahm nur
Controller/History, erzeugte frische TGM-Knoten mit null Kräften und
Geschwindigkeiten und schrieb
`sport225-patch-case0-test2-entry-20261205`.
Die Trajektorie bleibt `source_only=false`, weil Profil und anfängliche
Steuerung native Vorfahren haben. Eine exakte native Test-1-Trajektorie
oder bitgenaue vollständige Matrix wird nicht behauptet.
