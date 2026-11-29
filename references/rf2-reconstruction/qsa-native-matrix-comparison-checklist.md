# QSA-Matrix: Checkliste für einen nativen Vergleich nach Fx

Prüfstand 29.11.2026; ausschließlich lokale Implementierung und erhaltene Binärexporte. Diese Checkliste beschreibt benötigte Belege, keine neue Capture-Freigabe und keinen bereits bestandenen nativen Gleichgewichtsvergleich.

## Ergebnis der Format-/Matrixprüfung

Die [Matrixübersicht](../../docs/tyre/rf2_matrix_pipeline.md) stimmt mit [qsa_compliance.py](../../tyres/reconstruction/qsa_compliance.py) und ModMode `14099f260` hinsichtlich der 20 Zuweisungen, Vorzeichen, sechs Inversionen und zwölf gespeicherten Inverseneinträge überein. Es ist **eine 6×6-Matrix mit sechs Lösungen**, nicht sechs unabhängige Matrizen. Native Zeilen sind Fx,Fy,Fz,Mx,My,Mz; Spalten sind x,y,z,rx,ry,rz. Für Spaltenvektoren gilt Antwort=Cᵀ·Last. Nur die X-Antworten subtrahieren die Baseline.

Zwei Präzisierungen sind für die Validierung wesentlich:

- `r1-auto-baseline-converged.json` enthält einen konvergierten **rekonstruierten Offline-Automatiklauf** mit Helper-/Checkpoint-Hashes. Sein Name und Status sind kein Nachweis eines nativen tTool-Endzustands. Entsprechend beweist auch eine nachfolgende Offline-Fx-Konvergenz für sich keine native Matrixparität.
- Die PatchV1-Angabe `N*12*13` gilt für das aktuelle Layout. Der [Container-Parser](../../tyres/tools/tgm_container_schema.py) unterscheidet ausdrücklich Version `1.103` mit `N*12*7` gespeicherten float32-Werten. Runtime-Dimensionen dürfen nicht rückwirkend als Länge dieses Legacy-Payloads eingesetzt werden.

LookupV2 enthält pro P/T/omega²-Punkt `24+4*N` little-endian doubles; Offset des Records ist `((p*nT+t)*nR+r)*(192+32*N)`. Header12..23 enthält inverse row-major-Indizes `0,3,7,8,10,11,18,21,25,26,28,29`. Patch-R enthält pro Fall 16 doubles/128 Bytes; D ist ein separater float32-Körper. Star85-Wörter und deren Byteumordnung sind Transportformat, keine zusätzliche physikalische Achse. Weder Patch-Winkel noch die zwei Kraft-Rückkopplungspaare sind ein belegter vierter LookupV2-Slip-Parameter.

## Priorität 0: Fx-Ergebnis zulässig und vergleichbar machen

1. **Identität und Betriebspunkt:** EXE- und TGM-Hash, native Funktion/Build, QSA-Zustandszeiger, P/T/omega²-Indizes und Werte, Node-/Section-/Layerzahlen, Gesamtmasse und tatsächliche Anregung festhalten. Native Amplituden sind `40*TotalMass` N bzw. `12.5*TotalMass` Nm; im erhaltenen Caller steht TotalMass bei Zustand+0xa88. Keine Masse aus einer anderen Initialisierung einsetzen.
2. **Echten Abschluss belegen:** Testkennung, Rückgabe des Automatikaufrufs und Abschlussprüfung sichern. `14099f260` speichert Ergebnisse erst nach erfolgreicher Prüfung durch `1409a46b0`; ein beliebiger Screenshot oder entspannter Zwischenstand reicht nicht. Kraftpuffer und Beobachtung müssen zur Testauswertung gehören, nicht zu einer nachfolgenden UI-Neuberechnung.
3. **Baseline desselben Gitterpunkts:** Die tatsächlich gespeicherten Header3/4 (Ringzentrum X und Ringrotation X) sichern. Eine separat berechnete Offline-Baseline ist kein Ersatz für den nativen Subtrahenden.
4. **Fx-Beobachtung und Matrix:** Native Ringzentrum-/Rotationsausgaben von `1409a56b0`/`1400b6840` sowie die 36 doubles bei Zustand+0x2b8 unmittelbar nach der Fx-Auswertung sichern. Für unabhängigen Beobachtervergleich zusätzlich Positionen, Massen, Profil-Ringgewichte und Achsensymmetrie-/Expansionszustand derselben Epoche erfassen. Ein ungewichteter Knotenmittelwert ist unzulässig.

Nach Fx müssen nur C00 und C03 gegenüber der nativen Einheitsinitialisierung neu geschrieben sein:

`C00=(xFx-header3)*(1/(40*TotalMass))`

`C03=(rxFx-header4)*(1/(40*TotalMass))`

Die Reihenfolge Subtraktion → Kehrwert → Multiplikation beibehalten. Die anderen fünf Diagonalelemente bleiben in dieser Zwischenstufe 1; übrige Elemente 0. Die endgültige 20-Einträge-Struktur darf noch nicht erwartet werden.

## Priorität 1: Inversion und Speicherung nach Fx prüfen

- Alle sechs nativen Löserstatus bzw. den erfolgreichen Schreibpfad und die zwölf **zu diesem Zwischenstand** geschriebenen Headerwerte sichern. Offline `invert_compliance` gibt Pivot-/Eliminationsspuren und Residuum aus. Zunächst 36 Matrixwerte, danach Inverse/12 Headerfelder vergleichen; so bleiben Beobachter-, Matrix- und Löserfehler unterscheidbar.
- Bei singulärer Matrix keine regulierte Inverse oder Nullen als native Ausgabe behaupten. Der native Caller schreibt nur erfolgreiche Ergebnisspalten; die Vorbelegung gescheiterter Spalten ist nicht belegt. Die Offline-API meldet den Fehler ausdrücklich.
- Persistente Rohwerte mit Hash, Testkennung und Auswertungsphase ablegen. Ein bereits vorhandener Original-TGM-Header ist höchstens eine separate Endreferenz: Er beweist nicht, dass er aus dieser neu berechneten Fx-Epoche stammt.

## Priorität 2: Vom Zwischenvergleich zur vollständigen Matrix

Mx, Fy und My müssen anschließend am gleichen Betriebspunkt abgeschlossen und jeweils mit Beobachtungen, Matrix und Header nachgewiesen werden. Mx überschreibt C30/C33; Fy schreibt zwei gekoppelte Zeilen, My die letzten beiden. Fy/My verwenden den vollen Umfang, während Baseline/Fx/Mx achsensymmetrisch laufen. Alle fünf Strukturtests starten mit frisch rekonstruierter Geometrie; die Baseline ist Beobachtungsoffset, kein pauschaler nächster Startzustand. Reglerhistorien sind gesondert zu führen.

Erst danach ist der native Vergleich der vollständigen strukturellen 6×6-Matrix zulässig. Ein vollständiger Lookup verlangt zusätzlich sämtliche Gitterpunkte, Baseline-Header/Profilwerte und die Patch-/Volumenläufe. Fx-Konvergenz validiert weder PatchV1 noch den Kontakt-Normallast-Volumenfit oder die Runtime-Kraftphase.

## Lokale Belege und Reproduktion

- [Native Callerexport](../../tyres/output/reconstruction/modmode-runtime/0x14099f260.c): Testauswertung, ab etwa Zeile 470 Fx/Mx/Y-Z-Zuweisungen und anschließende Inversion; Gesamtmasse/Amplituden Zeilen 254–255.
- [Capture-Provenienz](modmode-runtime-capture.json), [Übergangsaudit](qsa-automated-transition-audit.md), [Automatik-Schedule](qsa-automatic-schedule.md).
- [Matrixcode](../../tyres/reconstruction/qsa_compliance.py), [gezielte Tests](../../tyres/tools/test_qsa_compliance.py), [Offline-Baseline](r1-auto-baseline-converged.json).
- [Containerschema](../../tyres/tools/tgm_container_schema.py), [Containerwriter](../../tyres/tools/tgm_container_writer.py).

Engster Codecheck: `python -m unittest tyres.tools.test_qsa_compliance`. Er prüft die rekonstruierte Algebra und ersetzt keinen nativen Fx-Endzustand. Bestehende Dateien und Rohcaptures wurden für diese Checkliste nicht geändert.
