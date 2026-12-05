# Sport225: finales Patch-Volumen und Einpunkt-Lookup

Stand: 2026-12-05. Grundlage ist der read-only Finalsnapshot
`tyres/output/reconstruction/sport225-final-idle-lookup-patch-20261205-run1/report.json`
aus einer einzigen abgeschlossenen 115-Test-Folge. Der Recorder las den
220-Double-Lookup, elf PatchR-Blöcke, elf PatchD-Blöcke und 110 Testheader
zweimal identisch bei abgeschalteter Automatik und Physik. Die Rohdateien und
ihre SHA-256-Hashes stehen im Snapshot; nichtendliche Werte bleiben als
IEEE-754-Rohbits erhalten. Die TGM ist
`tyres/scenarios/qsa_matrix_validation/sport225_onepoint_legacy.tgm`.

`tyres/tools/compare_sport225_final_patch_volume.py` nimmt aus jedem der elf
Fälle ausschließlich die zehn gespeicherten Paare `(Kontakt-Normalkraft F,
Gasvolumen V)`. Die native Rechenfolge aus
`tyres/reconstruction/qsa_volume.py` wählt Tests 0/2/4/6, löst die kubische
Viergleichungsmatrix und vergleicht erst danach die vier Koeffizienten mit
PatchR[10..13]. Ergebnis: **44/44 Double-Wörter bitgenau**, kein Fall brauchte
den quadratischen Fallback. Der wiederholbare Bericht ist
`tyres/output/reconstruction/sport225-final-patch-volume-fit-20261205.json`.
Diese Gleichheit belegt den Interpolationsschritt aus *nativen* F/V-Testdaten;
sie ersetzt noch nicht alle 110 Source-Patch-Simulationen.

Die sieben für den Lookup-Blend verwendeten Fälle 0–6 tragen alle denselben
Query-Punkt `(234100 Pa, 353.15 K, 0)`. MID-R[10] ist
`0.031778938350467724 m³`, und die drei nach `MID<=query` ausgewählten
Seitenfälle 2/4/6 haben je `0.03177873061880909 m³`; somit wird jede ihrer
Divisionen `(query−MID)/(side−MID)` zu `0/0`. Der finale Lookup speichert an
Indizes 9–11 jeweils NaN mit Rohbitmuster `0xfff8000000000000`.
Verzweigungen und Writer sind in
`sport225-onepoint-volume-zero-division-branch-20261205.md` belegt. Das
exakte NaN-Bitmuster ist hier eine Beobachtung des nativen SSE-Pfads, keine
Annahme für andere Hardware oder Rundungsmodi.

Dies gilt für die absichtlich degenerierte **Einpunkt-QSA** des Sport225.
Für ein Produktionsgitter mit mehreren P/T/R²-Punkten müssen die sieben
Patchfälle und die Achsenmischung an einem nichtdegenerierten Gitter separat
überprüft werden.
