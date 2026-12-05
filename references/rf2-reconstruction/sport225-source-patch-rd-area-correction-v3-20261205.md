# PatchD-Flächenquelle: ursprüngliches TGM-Profil

Stand: 2026-12-05. Im Case-Finalzweig des gespeicherten
`tyres/output/reconstruction/modmode-runtime/0x14099f260.c` (etwa Zeilen
790–850) wird die Knotenfläche aus dem Profilarray QSA+0x100 mit
0x2d0-Byte-Stride gebildet: halbe Nachbarlängen mal mittlerer Umfang je
Querschnitt. Das strukturinterpolierte, aufgepumpte Profil bestimmt dagegen
die zehn Ebenenhöhen und vorbereiteten Kontaktkoordinaten. Alle 49
`geometry_from_tgm(...).outer[:2]` sind bitweise identisch zu den 49
`before.profile.outer[:2]` der separaten nativen Rohaufnahme.

Die eingefrorenen Case0/V2-Producer nutzten irrtümlich das aufgepumpte
Profil für die Lastdichte-Fläche. Die neue getrennte Version
`tyres/tools/build_sport225_source_patch_cases_v3.py` nutzt das originale
TGM-Profil für diese Fläche und behält das strukturelle Profil für den
Kontakt-Sweep. Kein nativer Rohwert wird in die Source-Rechnung eingespeist.

Case0 mit zehn echten Quell-Checkpoints wurde neu berechnet in
`sport225-case0-source-patch-rd-v3-20261205`; die nachgelagerte Prüfung ist
`sport225-case0-source-patch-rd-v3-oracle-20261205.json`. PatchR bleibt
8/16 Doubles bitweise exakt. PatchD bleibt wegen der unabhängig
konvergierten Kontaktzustände 25/7644 float32-Werte exakt, aber der größte
absolute Fehler sinkt von 8551.875 auf 577.140625 und der RMS-Fehler von
2929.081 auf 97.4443. Relativ zum nativen D-RMS fällt er von 1.018 % auf
0.03387 %. Die restliche Differenz wird nicht als Flächenformel-Parität
ausgegeben; die Source-Kontaktzustände haben bereits kleine Last- und
Positionsunterschiede zum separaten Native-Lauf.

Root hat den vollständigen V3-Lauf getrennt wiederholt in
`sport225-case0-source-patch-rd-v3-root-review-20261205`. Rohe Records,
verarbeitete Records, R16, D7644 und der komplette Bericht sind bytegleich
zur ersten V3-Ausgabe. Alle 81 geladenen lokalen Source-Dateien entsprechen
ihren aufgezeichneten SHA-256-Werten. Der nachgelagerte Root-Orakelvergleich
bestätigt die oben genannten Zahlen. Ein
[Lastdichteplot](sport225-case0-patchd-plot-20261205.md) ordnet die Fehler
zusätzlich nach Profilort und Lookup-Auslenkung ein.
