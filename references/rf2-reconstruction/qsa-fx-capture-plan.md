# Native Fx-Zwischenmatrix: begrenzter Capture-Plan

29.11.2026. Grundlage: vorhandene `modmode-runtime/0x14099f260.asm` und `.c`, mit [Capture-Provenienz](modmode-runtime-capture.json). Keine neue Anbindung. Die folgenden Adressen sind **preferred VA**, geladen stets `module_base + (VA - 0x140000000)`.

| Messpunkt vor Instruktion | Was zu diesem Zeitpunkt sicher verfügbar ist |
|---|---|
| 14099f260 | RCX QSA-Zustand, EDX gewünschter Test; nur Test1 und freigegebener Zustand, Invocation/Thread binden |
| 1409a0b2a | Abschluss-Gate passiert: 9a46b0-Aufruf bei 0b17, COMISD bei 0b1c, JC bei 0b24 übersprungen |
| 1409a103b | Rückkehr des Fx-Ringzentrumhelfers 9a56b0; RAX zeigt auf drei doubles. RDI+R14*8 ist der gewählte Lookup-Record |
| 1409a106f | Rückkehr der Ringrotation 0b6840; drei doubles ab RBP-0x50; noch vor Subtraktion/Multiplikation |
| 1409a1088 | C00 (Store105a) und C03 (Store107f) vollständig geschrieben; Zustand+2b8, 36 doubles lesen |
| 1409a1342 | Jeweils Rückkehr ab09e0; EAX Status, R12D Spaltenindex. Sechs Ereignisse 0..5, Erfolg EAX=0 |
| 1409a147b | Zwölf Headerstores13b7..1471 abgeschlossen; denselben beim Zentrum gebundenen Record lesen |

R15 ist an Fx-Messpunkten der QSA-Zustand, EBX der Testindex. Den Recordpointer beim Zentrum sichern, **nicht** RDI am Ende wiederverwenden: Register werden im Löserpfad anderweitig verwendet. Header3/4 liegen relativ zum Record bei 0x18/0x20, Header12..23 bei 0x60..0xb8. Ein begrenzter 192-Byte-Headerblock ist ausreichend. Gesamtmasse liegt Zustand+0xa88, aktuelle Testkennung als int32 bei +0x258. XMM9 hält beim Fx-Zentrum die tatsächliche Kraftamplitude; nur mit nachgewiesener Rohregister-Unterstützung als double auslesen, andernfalls Masse und native 40-Multiplikation als getrennte Prüfung kennzeichnen.

Die Sollreihenfolge lautet entry → successful gate → center → rotation → matrix → sechs solve returns → header. Ein Testinitialisierungsaufruf oder noch nicht konvergierter Block liefert diese Folge nicht und darf kein Ergebnis vortäuschen. Ein Abbruch/Timeout ist in diesem Fall korrekt. Nur Headervergleich ohne sechs erfolgreiche Solverstatus könnte unverändert gelassene oder uninitialisierte Ergebnisse als inverse Matrix ausgeben.

## Implementierte Offline-Vorbereitung

[prepare_qsa_fx_capture.py](../../tyres/tools/prepare_qsa_fx_capture.py) erzeugt ausschließlich einen Plan: explizites `--prepare-only`, exakter zugelassener EXE-Hash, kanonische ausgerichtete Modul-/QSA-Adressen, RVA-Auflösung, Hash der erhaltenen Assembly, feste und registerabhängige Lesebereiche, Ereignislimits und Recorder-Auflagen. Der Zielpfad wird exklusiv neu angelegt. Das Werkzeug hat keinen Prozesszugriff und erzeugt keinen ausführbaren Hook.

Aufrufschema (BASE und QSA aus einem separat validierten Profil, keine Beispieladresse als Liveadresse übernehmen):

```text
python tyres/tools/prepare_qsa_fx_capture.py --prepare-only --exe-sha256 0a4ef600332836a269c0ccdb2a293f018bc3d9ed3d3e48ac07584edb4e938460 --module-base BASE --qsa QSA --out NEW_PLAN.json
python -m unittest tyres.tools.test_prepare_qsa_fx_capture
```

## Noch notwendige Recorder-Zulassung

- Live-Codebytes der Messpunkte gegen das zugelassene entschlüsselte Codeabbild prüfen. Textassembly und EXE-Hash allein beweisen nicht die aktuell geladenen Bytes.
- TGM-Hash, Gitterpunkt und begrenzte Lookup-Allokation aufnehmen; `RDI+8*R14` gegen Länge, Recordstride und gewählten P/T/omega²-Index validieren. Keine ungebundene Zeigerdereferenz.
- Pro Invocation maximal die benannten Ereignisse, gleiche Thread-ID, gleiche QSA, gespeicherter Testindex1 und 4096 Bytes Nutzdaten; Timeout und garantiertes Unload/Detach. Keine Zielaufrufe oder Physikschreibzugriffe.
- Der kompakte Plan prüft Beobachterausgaben→Matrix→Header. Für einen **unabhängigen** Positionen→Beobachter-Vergleich fehlen zusätzlich dieselben konvergierten Positionen, Massen, Profil-Ringgewichte und die dokumentierte achsensymmetrische Expansion.

Die Hookadressen sind damit anhand vorhandener Assembly hinreichend bestimmt; die fehlende Live-Zulassung ist kein Anlass, diese Sicherheits- und Epochenbedingungen durch Annahmen zu ersetzen. Die implementierten zwei Tests prüfen Opt-in/Identität/Adressgates, Relokation, Matrixbereich und sechs Solverereignisse. Sie behaupten keinen erfolgten nativen Capture.

## Ergänzung: Offline-Code- und Gittervalidierung

`tyres/tools/qsa_fx_capture_validation.py` nutzt das vorhandene `loaded-text.bin`, dessen gesamte 13.649.134 Bytes mit SHA256 `898974211881c8ec55aed4bb391bab6909b9fcb820a9d34f87865dd409474486` gegen die Capture-Provenienz geprüft werden. Erst dann werden sieben 16-Byte-Fenster an den Hook-RVAs extrahiert. Die Signaturen stehen in `qsa-fx-code-signatures.json`. `validate_code_windows` vergleicht extern gelieferte **Vor-Hook-Codebytes** exakt; es liest selbst keinen Prozess. Die Hybrid-Provenienz weist null normalisierte DIR64-Relokationen aus. Eine bereits durch einen Hook veränderte Instruktion ist deshalb kein zulässiges Vergleichsfenster.

`validate_lookup_record` prüft explizite, unabhängig zugelassene Allokationsgrenzen, Nodezahl, P/T/R-Gittergrößen und Indizes sowie den nativen Recordpointer und R14-Offset in doubles. Die Allokation muss exakt `nP*nT*nR*(N+6)*32` Bytes umfassen; Index `(p*nT+t)*nR+r` muss beide nativen Adressangaben reproduzieren. Zurückgegeben werden nur Baseline3/4- und Inversen12..23-Bereiche. Die Grenzen 4096 Nodes/Achsenlänge und 1 GiB Allokation sind bewusste Offline-Sicherheitslimits, keine behaupteten nativen Maxima.

Verbleibende Grenze: Der existierende Export belegt die Größenberechnung und den Lookup-Basiszeiger bei QSA+b48, aber keinen unabhängig aufgenommenen Allokationsendzeiger. Ein Recorder muss daher den zugelassenen Source-Grid mit den nativen Achsenvektoren und Nodezahl abgleichen und die Lesbarkeit der begrenzten Recordspanne prüfen; vom Kandidatenpointer rückwärts erfundene Allokationsgrenzen sind keine Validierung. Der Offline-Validator kann die Herkunft seiner Bounds nicht beweisen. Live-Bytes, native Achsen und TGM-Identität wurden in dieser Aufgabe nicht neu aufgenommen.

Zwei weitere Tests bestehen: echte retained-Codehash-/Signaturprüfung mit gezielter Byteverfälschung und ein letzter Gitterrecord mit Grenz-, Pointer-, Offset-, Längen- und Typverletzungen. Aufruf: `python -m unittest tyres.tools.test_qsa_fx_capture_validation`.
