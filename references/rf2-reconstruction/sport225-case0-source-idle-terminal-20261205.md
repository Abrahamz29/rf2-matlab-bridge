# Sport225 Case0 aus reinem SourceIdle-Seed bis zur Konvergenz

Stand: 2026-12-05. Neuer Fortsetzer:
`tyres/tools/solve_sport_case0_source_idle_bounded.py`. Er startet ausschließlich
vom bereits geprüften
`tyres/output/reconstruction/sport225-case0-source-idle100-pure-20261205-v3.checkpoint`
und rekonstruiert die unveränderten TGM-, Szenario- und Kalibrierungseingaben.
Der Seed verwendet kein NativeIdle-Capture. Jede Fortsetzung bindet den
Parent-Manifest-Hash, Source-Dateihashes, Runtime, TGM, Szenario, Kalibrierung
und Seed und speichert einen neuen Zustand; alte Checkpoints wurden nicht
umetikettiert. Maximale Laufzeit pro Segment: 240 s, innerhalb der 300-s-Grenze.

Der unveränderte `run_sport_case0_source_idle100.py` wurde als unabhängige
Kontrolle nochmals frisch ausgeführt. Sein vollständiger dekomprimierter
Step100-Zustand und sämtliche Controls sind gleich dem verwendeten pure-v3-
Checkpoint. Der Fortsetzer erreichte 101 und 104 erfolgreich; danach liefen
1000er-Segmente bis zum ersten vollständigen Konvergenzblock bei **Step22000**.
Die 24 Manifestübergänge von Step100 über 104/500/1000…22000 wurden samt
State-, Control- und Report-SHA-256 erneut geprüft: 24/24 gültig.

Root wiederholte unabhängig die Fortsetzung Step100→104 und verglich den
vollständigen dekomprimierten Zustand sowie alle Controls exakt. Die 24
Parent-/Datei-Hashbindungen und die aus dem geladenen Step22000-Zustand
neu berechnete Konvergenzmetrik wurden ebenfalls bestätigt; Bericht:
`sport225-case0-source-idle-terminal-root-review-20261205.json`.

Terminalbericht:
`tyres/output/reconstruction/sport225-case0-source-idle-bounded22000-20261205.json`.
Checkpoint:
`tyres/output/reconstruction/sport225-case0-source-idle-bounded22000-20261205.checkpoint`.
Der aus dem Endzustand neu berechnete kombinierte Fehler ist
`0.00012518304481260486 N` bei der nativen Schwelle
`0.00019311250722447982 N`. Completion wird nur am 1000er-Testblock gesetzt.
Step20000 war noch offen (`0.00030016219470130757 N`).

## Vergleich zur älteren korrigierten Linie

`sport225-case0-corrected-extended-20261130` ist ein nachträgliches Oracle
mit NativeIdle-gebundener Anfangskontrolle. Die Fehlermetriken stimmen bei
1000, 2000, …, 7000 **exakt** überein; bei 7000 betragen beide
`0.016747350917633852 N`. Die ältere Steuerung startet den
Displayzähler bei 1, der belegte reine SourceIdle-Seed bei 0. Die in
`qsa_display.update_axisymmetric_display` implementierte achte
Sektorexpansion fällt daher in der alten Linie auf den Displayblock 7000,
in der reinen auf 8000. Bei 8000 tritt die erste beobachtete Differenz auf:
alt `0.0498070500263041 N`, pure `0.04993960529071672 N`. Getter- und
1000er-Display-Cadence des Fortsetzers entsprechen ansonsten dem alten Solver.
Die unterschiedliche Expansionsphase erklärt den ersten Divergenzpunkt;
weitere Rundungs- und adaptive Folgeeffekte wurden nicht separat zerlegt.

Bei gleicher Step20000-Grenze beträgt die maximale Differenz über die 98
aktiven Knoten: Position `6.827539600351429e-08 m`, Kraft
`0.0002302584250211126 N`, Geschwindigkeit `0.00012208259395857362 m/s`.
Beim jeweils konvergierten Ende (alt 20000, pure 22000) sind die Maxima
`2.0679840964654694e-08 m`, `4.466602594188629e-05 N` und
`0.00015627990361563032 m/s`; die Controller-Rampen sind 0.9036 bzw. 1.0.
Das ist eine quantitative Endzustandsnähe, keine Bitidentität der beiden
Trajektorien. Die reine Linie erfüllt das native Struktur-Abschlusskriterium.

Aus beiden jeweiligen Terminalzuständen wurden mit denselben Source-Observern
die Lookup-Header0–8 und das 196-Wort-Profil erneut berechnet. Die größte
absolute Headerabweichung ist `3.341847354398908e-08` (Index 2);
Gasvolumen/Header8 unterscheidet sich um `3.3795511528156297e-10 m³`,
das Profil maximal um `4.772695189059206e-07 m`. Das sind Änderungen der
Lookup-Baseline, keine fertig validierte neue 220-Wort-Lookupmatrix. Die
Compliance-Matrix C benötigt gemeinsame Source-Fortsetzungen der Fälle 1–4
aus *diesem* Case0-Endzustand; ihre numerische Änderung wurde daher nicht
aus gemischten alten und neuen Linien behauptet.

Wiederaufnahmebeispiel aus einem unveränderten Parent:

```powershell
python tyres/tools/solve_sport_case0_source_idle_bounded.py --parent tyres/output/reconstruction/sport225-case0-source-idle-bounded20000-20261205.checkpoint --out tyres/output/reconstruction/<frischer-name>.json --max-steps 22000 --seconds 240
```
