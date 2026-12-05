# Sport225 Patch Case 0: finale R/D-Orakel über zwei Native-Läufe

Geprüft 2026-12-05 mit
`tyres/tools/compare_sport225_final_patch_case0_oracles.py` und Report
`tyres/output/reconstruction/sport225-final-patch-case0-crossrun-oracle-20261205.json`.
Der finale Idle-Capture `sport225-final-idle-lookup-patch-20261205-run1`
enthält elf PatchR-Datensätze, elf PatchD-Flächen und 110 Testheader. Der
frühere native Case0-Capture ist
`sport225-onepoint-patch-case0-20261130/patch.bin`. Beide tragen dieselben
TGM- und ModMode-SHAs; der finale Capture wurde lesend zweimal mit
identischen Payloads erhoben.

Das finale Case0 PatchD stimmt mit dem alten verarbeiteten nativen D
**30.576/30.576 Bytes** überein (SHA-256
`e25c3766dfe64571c32bb02314dc7a83e42ab075b186d1c5e6d37aa8c8a1fb2a`).
Für alle zehn Testheader stimmen je 19/19 semantische 8-Byte-Wörter
(`0..15`, `17..19`) sowie das Completion-Flag bitweise. Der übrige
Headerbereich enthält nicht initialisiertes Padding bei `0x80` und
prozessabhängige Zeiger bei `0xa0..0xb7`; daher sind nur 162/184 rohe
Bytes je Header gleich. Der frühere 16-Doubles-PatchR-Kandidat aus
`sport225-patch-r0-retained-audit-20261130.json` stimmt mit dem nun
erstmals vollständig gespeicherten finalen R **16/16 bitweise** überein.

Der Kandidat wurde aus dem früheren **nativen verarbeiteten Case0-Paket**
berechnet. Das Ergebnis validiert die R-Formel und die Reproduzierbarkeit
der Native-Payloads, nicht eine vollständig eigenständig gelöste
TGM→PatchR/D-Kette. Die laufende Source-Case0-Kontaktserie wird separat
mit ihren eigenen Checkpoints und nativen Endzuständen verglichen.
