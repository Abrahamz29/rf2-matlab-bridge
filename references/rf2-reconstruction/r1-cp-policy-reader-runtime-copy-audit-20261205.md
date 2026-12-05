# R1-Cp-Policy: Reader-Default und Runtime-Feld sind noch kein Copy-Beweis

Stand: 2026-12-05. Statische Analyse des lokal gesicherten Hybrid-PE
`tyres/output/reconstruction/modmode-runtime/modmode.analysis.pe` (SHA-256
`f691415989272ff52276cfda631dd4cb81d723d6a6d6c3abac9768f8c95f55fa`),
das die autorisiert gelesene ModMode-Textsektion trägt. Es ist nicht bytegleich
mit der installierten EXE. Neue Ghidra-Evidenz wurde nach
`tyres/output/reconstruction/modmode-runtime/evidence-cp-policy-20261205.json`
exportiert; keine Target-Anbindung und keine Engine-Änderung. Die bereits
vorliegende Herkunftsnotiz ist
`r1-thermal-scene-input-origins-20261205.md`.

## Beobachteter Pfad

`0x1400b2580.c:33–36` (SHA-256
`27ba8ae8c8a729c2ae79f3f63e2eaba056200442c7198e55610b2a856a5c617f`)
initialisiert Reader+`0x8a8..0x8b7` als vier Float32-Bits
`(0x3f800000,0xff7fffff,0x3f800000,0x7f7fffff)`.
Der Reader wird in `0x1409ae430.asm:78–85` bei Stackadresse `RBP+0x80`
konstruiert und anschließend an `0x1409a6550` übergeben. Damit läge dessen
Policy-Feld in diesem Frame bei `RBP+0x928..0x937`.

Der Runtime-Aufbau `0x1409ae430.clean.c:1768–1873` (SHA-256
`719b81d26e9a9f3d05c0c8e62c2428806a4b94e5c316316772b2fc6834edbe5b`)
kopiert die Cp-Achsenstützen aus Reader+`0x890` (Stack `RBP+0x910`) in die
Runtime-Vektorzone `+0x1270` und die Cp-Wertestützen aus Reader+`0x8b8`
(Stack `RBP+0x938`) nach Runtime+`0x1298`.
Die ASM bestätigt den zweiten Pfad bei `0x1409b2281–22ad`:
`[RBP+0x938]` ist der Quellvektor, `R13+0x1298` das Ziel des Kopierhelfers.
Das dazwischenliegende Reader-Policy-Feld `RBP+0x928..0x937` wird in der
vollständigen behaltenen `0x1409ae430.asm` (SHA-256
`ca516f4f09555105a9b0120bdb4dd55c25937218669ead34e8ad1c1cd6df5d75`)
**nicht direkt gelesen**; ebenso gibt es dort **keinen direkten Write** auf
Runtime+`0x1288..0x1297`.

Zu Beginn ruft `0x1409ae430` jedoch `FUN_1409add40(Runtime)` auf.
Die gezielte neue Ghidra-Analyse dieser Funktion
(Evidence `ev_cf76d2c049f3ea084e1f3b9453e3ef8c9342b4bc704994b089d4f6734a3f20f6`)
zeigt Reset/Initialisierung vieler Runtime-Felder und `FUN_14007be80`
bei `Runtime+0x1298`, aber keinen direkten Write auf `+0x1288..+0x1297`.
Die separate Ghidra-Analyse von `FUN_14007be80`
(Evidence `ev_3ef6450712c0db2c1a59d173fea8e29c67e7dae1b612a15f4d6d272a80928656`)
zeigt ausschließlich Freigabe und Nullung der drei Vektorpointer ab dem
übergebenen `+0x1298`; sie greift nicht 16 Bytes davor zu.

## Ergebnis und Grenze

Der vermutete **direkte Reader→Runtime-Copy in der Ladefunktion ist nicht
belegt**. Achse und Cp-Werte werden sichtbar übernommen, die vier Policy-Floats
gerade nicht. Dass Reader-Default und beobachtetes Runtime-Feld in R1 dieselben
Bits tragen, bleibt eine Wertgleichheit. Eine eigene Initialisierung des
Runtime-Deskriptors vor `0x1409ae430` ist plausibel, ihr Writer wurde in der
behaltenen Lade-/Reset-Kette nicht identifiziert. Indirekte Aliase oder
außerhalb dieser Funktionen liegende Konstruktoren sind damit nicht
ausgeschlossen. Für einen geschlossenen Ursprung braucht es den konkreten
früheren Runtime-Writer oder einen nachgewiesenen indirekten Kopierpfad.
V3 behandelt die vier Werte deshalb weiterhin als explizite,
buildgebundene Betriebsparameter.
