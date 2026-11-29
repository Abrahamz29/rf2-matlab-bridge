# R1: Geometrieprüfung des nativen Dreieck-Kandidatenpfads

29.11.2026. Grundlage ist der lokal gehashte R1-Einzelschritt in
`r1-native-late-triangle-20261129.json`; die vollständigen Rohbytes liegen
unter `tyres/output/reconstruction/r1-native-late-triangle-20261129`.

Das erste von zwei Geländedreiecken ist eine Ebene bei Y=0. Sein nativer
`aab010`-Ausgang enthält 17 Kandidaten mit Tiefen von 2,2232 bis 10,4308 mm.
Alle 17 Normalen entsprechen exakt der für dieses Dreieck berechneten
`cross(C-A,B-A)`-Orientierung. Die erfassten Kandidatenpunkte liegen höchstens
1,38778e-17 m außerhalb der Ebene. Der Prüfbericht
`r1-late-triangle-plane-consistency.json` enthält Einzelwerte und Rohhashes.

Dies ist ein Konsistenztest der **ausgegebenen** Geometrie. Die nötigen
Segmentendpunkte, Pool-Zuordnung und Teile von `runtime+de8` sind in diesem
Capture nicht enthalten. Daher sind die 17 Tiefen, Punkte und Kandidaten-IDs
noch nicht unabhängig aus TGM und Terrain berechnet. Die beobachtete
Normalenorientierung eines Dreiecks beweist keine allgemeine Winding-Regel.

Reproduktion: `python tyres/tools/analyze_late_triangle_plane.py
tyres/output/reconstruction/r1-native-late-triangle-20261129 --out NEUER_BERICHT.json`.
Prüfung: `python -m unittest tyres.reconstruction.test_triangle_plane_consistency`.
Quelle: lokale Mod-Mode-Messung, nicht externe Literatur.
