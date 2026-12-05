# R1: begrenzter 16-Schritt-Lauf für Removal-Scratch

Quelle: `tyres/tools/capture_r1_linked_16.py`,
`capture_r1_linked_16_motion.js` und
`capture_r1_linked_16_bridge.mjs`; lokales ModMode-Disassembly
`tyres/output/reconstruction/modmode-runtime/0x140989870.asm`.
Stand: 2026-12-05.

Die neue Aufnahme ergänzt den bestehenden verknüpften
Collision/Force/Thermal/Gas/Ring-Recorder, stoppt aber stets nach genau
16 kompletten Runtime-Schritten. Sie verändert die ursprünglichen
Recorder nicht. Alle Hook-Codebytes werden vor dem ersten Attach gegen
das gepinnte, entpackte ModMode-Image geprüft; jeder Lesezugriff ist
begrenzt, und es gibt keinen Target-Write.

`989870` ist der Force-Einstieg. Nach dem Prolog an `989897` liegt RBP
bei Eingangs-RSP minus `0x1868`; der für j1 gelesene lokale 4-Byte-Slot
`[RBP-0x34]` liegt also bei Eingangs-RSP minus `0x189c`. Der Observer
liest ihn bei Force-Enter und vor dem Epilog an `98d4e3` noch einmal.
Bei `98cbd1` wird der tatsächliche Removal-Vergleich
`[RBP+RAX*4-0x38]` protokolliert: Kontakt-Poolindex, Bristle j,
Slotadresse, 32-Bit-Wert und RAX. Maximal 512 Vergleichsdatensätze
pro Force-Aufruf. Die 16 × 12 Hauptpakete bleiben wie zuvor begrenzt.

Damit lässt sich prüfen, ob der exploratory Engine-Carry des letzten
j1-Werts einen echten nativen Step-Grenzübergang beschreibt. Der
Eingangs-Slot kann vor dem ersten lokalen Write uninitialisierten
Stackinhalt tragen; er ist deshalb eine beobachtete Scratch-Grenze und
kein TGM-Parameter. Der native Lauf wird mit 50 mm Deflection, 20 m/s
Longitudinalgeschwindigkeit und 50 % Slip ausgeführt, damit ein
positiver Abrieb- und Removal-Zweig innerhalb des begrenzten Laufs
erreichbar ist.
