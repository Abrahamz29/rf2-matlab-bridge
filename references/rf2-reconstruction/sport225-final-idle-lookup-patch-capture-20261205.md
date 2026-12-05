# Sport225: postautomatischer Final-Snapshot ohne Hooks

Ausgeführt am 2026-12-05 mit dem eigenständigen Tool `tyres/tools/capture_sport225_final_idle_lookup_patch.py`. Root beobachtete beim eigenen PID-32704-Lauf 100,000 % nach sämtlichen 115 automatischen Tests; Run Automated und Run Physics waren deaktiviert. `--after-automated-finished` ist ein bewusstes CLI-Gate, kein selbstständiger Nachweis für Abschluss. Der Prozess wurde erst nach erfolgreicher Sicherung beendet.

Der Reader benutzt `capture_rf2_qsa_snapshot.capture` vor und nach den Rohlesungen. Dieser vorhandene Pfad bindet das untersuchte ModMode-Image, die Sport225-TGM, 49 Profilknoten, 2 Lagen, 122 Sektionen, den statisch nachgewiesenen tTool-UI-Controller/QSA-Pointer und deaktivierte Physik-/Automatikflags. Außerdem müssen Controller/QSA/Modulbasis/PID mit `sport225-patch-case7-first-20261205-run1/before.json` aus demselben Prozess übereinstimmen. Dazwischen und danach liest der neue Reader mit `OpenProcess(PROCESS_QUERY_INFORMATION|PROCESS_VM_READ)` und `ReadProcessMemory` dieselben begrenzten Bereiche zweimal; Pointer, Vektorlängen, automatischer ID-Wert und alle Nutzdaten müssen stabil sein. Es gibt keine Interceptor-Hooks, Ziel-Funktionsaufrufe, Speicherwrites oder UI-Aktionen.

Gebundene Bereiche aus der lokalen ModMode-Decompilation `0x14099f260.c` und dem Writer `0x1409a97b0.c`:

| Daten | Nachgewiesene Adresse/Größe | Gate |
| --- | --- | --- |
| LookupV2 | Pointer QSA+`0xb48`, Einpunkt-Record `(24+4×49)×8=1760 B` | drei Achsenvektoren QSA+`0xac8/0xaf0/0xb18` je genau ein passender Wert; Writer 9a97b0 benutzt dieselbe Länge |
| PatchR | inline QSA+`0x3f8+case×0x80`, 11×128 B | Case-Reihenfolge MID,LGP,HGP,LCT,HCT,LRS,HRS,NFX,PFX,NFZ,PFZ |
| PatchD | Vektoren QSA+`0x978+case×0x18`, 11×`49×12×13×4=30576 B` | für **alle elf** Fälle genau diese Länge; Writer 9a97b0 durchläuft dieselben elf Deskriptoren |
| Testrecords | Vektor QSA+`0x3d8/0x3e0`, 110×`0xb8=20240 B` | 110/110 Complete-Flags `record+0x80=1`; F/V bei `+0x88/+0x90` |

Die Binärdateien bewahren alle Bytes einschließlich NaN-Payloadbits. JSON zeigt pro Lookup-/PatchR-/F/V-Wort Rohbithex, endlichen Dezimalwert oder `null` mit Klassifikation (`nan`, ±Infinity); PatchD speichert ebenfalls Rohdateien plus Klassifikationszahlen und Rohbits für nichtendliche Wörter. Der Reader weist NaN nicht als ungültiges Messergebnis zurück. Manifest/Report binden Rohdatei-, Tool-, Vorläufer-, ModMode- und TGM-SHA-256. Die Ausgabe ist ein Memory-Snapshot, kein gespeichertes TGM und keine Behauptung, dass NaNs physikalisch sinnvoll sind.

Offline-Gate geprüft: Python-Syntax, vorhandenes Prior-Snapshot als Identität, künstliche 11×D/110×Header/220×Lookup-Vektoren sowie NaN-Rohbitklassifikation. Der tatsächliche Snapshot enthält stabile Enddaten bei internem Testindex 114 und 110 gesetzten Complete-Flags. Lookup-Wörter 9..11 enthalten jeweils die NaN-Bits `0xfff8000000000000`. Alle elf PatchD-Blöcke, elf PatchR-Datensätze und 110 F/V-Paare sind unter dem unten genannten Ausgabepfad gesichert. Root wiederholte den Volumenfit und den unabhängigen Case0-Laufvergleich: 44/44 Fit-Koeffizienten, 16/16 Case0-R-Wörter und sämtliche 30.576 Case0-D-Bytes stimmen exakt überein. Das sind Orakelvergleiche mit nativen Eingaben; sie ersetzen keine unabhängige Source-Kontaktlösung. Siehe `sport225-final-patch-volume-oracle-20261205.md` und `sport225-final-patch-case0-crossrun-20261205.md`.

Ausgeführtes Kommando nach beobachtetem Abschluss und Deaktivierung:

```powershell
python tyres/tools/capture_sport225_final_idle_lookup_patch.py --pid 32704 --after-automated-finished --out tyres/output/reconstruction/sport225-final-idle-lookup-patch-20261205-run1
```
