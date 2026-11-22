# Lesende Abbildung des geladenen tTool-Codes

Am 2026-11-22 wurde die `.text`-Sektion des bereits regulaer gestarteten
`rFactor2 Mod Mode.exe` (tTool, PID51180) einmal mit `ReadProcessMemory`
gelesen. Der Prozess wurde nicht suspendiert, instrumentiert oder veraendert.
Es wurden keine Anwendungsdatenbereiche erfasst. Das Ziel war, den im
laufenden Programm vorhandenen Code fuer die statische Analyse zu erhalten.

`tyres/tools/capture_rf2_loaded_text.py` begrenzt den Zugriff auf das Modul
mit diesem exakten Namen und die aus dem PE-Header bestimmte `.text`-Range.
Der angeforderte Prozesszugriff ist VM_READ|QUERY_INFORMATION. Das Werkzeug
prueft PE32+, Range und Originalhash vor/nach der Aufnahme und verlangt ein
neues Ausgabeverzeichnis. Ein einzelner Read ist kein atomarer Snapshot.

`tyres/tools/reconstruct_rf2_analysis_pe.py` erzeugt auf expliziten Aufruf
eine lokale Hybriddatei: erfasster Code und unveraenderte Daten/Metadaten
aus der Installationsdatei. DIR64-Relokationen innerhalb des erfassten Codes
werden gegebenenfalls auf die bevorzugte Basisadresse zurueckgerechnet.
In dieser konkreten Aufnahme gab es keine solchen Eintraege. Die Datei ist
nur ein Analyseartefakt; ihre Ausfuehrbarkeit oder Signaturgueltigkeit wird
nicht behauptet. Die Originalinstallation bleibt unveraendert.

Die geladenen 13.649.134 Codebytes stammen von Basis0x7ff6ca990000;
die bevorzugte PE-Basis ist0x140000000. Die Entropie der resultierenden
`.text`-Sektion betraegt6,5384bit/Byte statt7,99999 in der Installationsdatei.
Der Rohscanner findet jetzt17 RIP-relative LEA-Kandidaten zu den zuvor
inventarisierten Strings. Das bestaetigt noch keine Funktionssemantik.

Hashes, Grenzen und Einschraenkungen stehen in
`references/rf2-reconstruction/modmode-runtime-capture.json`. Die lokalen
Codeartefakte liegen ignoriert unter
`tyres/output/reconstruction/modmode-runtime/`; sie gehoeren nicht ins Git.
Vor dem Analysewechsel wurden58 Dedicated-Evidence-Records als Bundle und
providerneutraler Snapshot gesichert. Der Helper-Index bindet den Snapshot
an seinen SHA256.

Reproduktion mit einem bereits regulaer gestarteten, ausgewaehlten tTool:

```powershell
python -B tyres/tools/capture_rf2_loaded_text.py --pid <PID> --out tyres/output/reconstruction/new-capture
python -B tyres/tools/reconstruct_rf2_analysis_pe.py tyres/output/reconstruction/new-capture --out tyres/output/reconstruction/new-capture/modmode.analysis.pe
```

Die Prozesse und Dateihashes muessen zur jeweiligen Aufnahme passen.
Adressen der statischen Analyse sind bevorzugte PE-Adressen, keine
unmittelbar verwendbaren Laufzeitadressen unter ASLR.
