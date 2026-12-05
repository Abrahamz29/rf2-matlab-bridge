# Sport225: Source-Pfad für LookupV2 Header 9–11

Stand: 2026-12-05. Lokale Primärbelege: `tyres/output/reconstruction/modmode-runtime/0x14099f260.c` (Fallerzeugung 1050–1221, Lookup-Schreiben 1532–1603), `0x1409a4d50.c` (Kraftsumme), `0x140ab0270.c` (spezialisierte 4×5-Elimination). Die SHA-256-Werte stehen in `references/rf2-reconstruction/qsa_volume_sources.json`; der Producer prüft sie vor jeder Ausgabe. Reproduzierter Algorithmus: `tyres/reconstruction/qsa_volume.py`.

## Eingaben und native Reihenfolge

Ein Patch-Fall braucht zehn abgeschlossene Kontaktequilibrien, Tests 0–9. Die unabhängige Variable jedes Tests ist die linksassoziative Summe aller Knotenwerte `state+0x90` (Kontakt-Normalkraft in N). Die abhängige Variable ist das aus der deformierten inneren Oberfläche und dem TGM-RimVolume berechnete Gasvolumen in m³. Native Testrecords liegen bei `case*10+test`, je `0xb8` Byte; Kraft und Volumen bei Record `+0x88`/`+0x90`. Im Fallblock der Fall-Mittelzustand bei `+0x408/+0x410/+0x418` hält Druck in Pa, Temperatur in K und Rotationskoordinate in der nativen quadrierten Achseneinheit.

Vor der kubischen Lösung setzt der Code die vier Koeffizienten auf null. Bei `F0<F9` berechnet er den quadratischen Ersatz `a=(V9−V0)/(F9²−F0²)` und `(V0−a*F0², 0, a, 0)`. Danach baut er ausschließlich aus den Tests **0, 2, 4 und 6** vier Zeilen `[1,F,F*F,F*(F*F),V]`. Die spezialisierte Elimination in `0x140ab0270` nutzt ihre eigene Pivot-Tiebreak-Reihenfolge und Subtraktion der Produkte. Bei Erfolg überschreibt sie den Ersatz. Die vier Werte werden als PatchR[10..13] beziehungsweise Fallzustand `+0x448/+0x450/+0x458/+0x460` abgelegt. Obwohl vier Tests die kubischen Zeilen liefern, sind alle zehn echten Testabschlüsse für einen vollständigen nativen Fall und den abgesicherten Producer erforderlich.

Für ein Lookup-Gridpunkt beginnt die Mischung mit dem MID-Fall. Bei Druck, Temperatur und Rotation wählt der Code jeweils den unteren Fall für `query<MID`, sonst den oberen Fall. Nur wenn dessen konstanter Volumenkoeffizient positiv ist, addiert er zu **jedem** der vier MID-Koeffizienten `(side−MID)*((query−MID_axis)/(side_axis−MID_axis))`. Die Achsen werden in der Reihenfolge P, T, R verarbeitet; jede Differenz bezieht sich weiterhin auf MID. Ist MID[0] nicht positiv, schreibt er Header9–11 als null. Sonst berechnet er `scale=Header8/blended[0]` und schreibt `Header9=blended[1]*scale`, analog 10 und 11. Die Byte-Offsets im LookupV2-Record sind `+0x48,+0x50,+0x58`; Header8 bei `+0x40` bleibt stehen. Damit ergibt sich `V(F)=Header8+Header9*F+Header10*F²+Header11*F³`; Einheiten m³, m³/N, m³/N² und m³/N³.

## Source-Erzeugung und Grenze

`tyres/tools/build_sport225_source_patch_volume.py` akzeptiert eine **explizite** Zuordnung `(case,test)→Report` für Fälle 0–6 und Tests 0–9. Es prüft Report und Checkpoint-Hashes, die gebundenen Source-/DLL-Dateien, die echten Konvergenzmetriken, Meshgröße, Schrittzahl, Gridlinie sowie TGM und Source-Header8. Es berechnet F/V selbst aus dem Source-Endzustand. Vollständige Fälle liefern PatchR[10..13]; erst sieben vollständige Fälle erlauben einen Header-Versuch. Der Report enthält alle fehlenden Fälle/Tests und `source_only_ancestry`, damit native Initialisierungsahnen sichtbar bleiben. Bestehende Checkpoints werden nicht verändert.

Reproduktion des derzeitigen Teilstandes:

```powershell
python tyres/tools/build_sport225_source_patch_volume.py --input tyres/scenarios/qsa_matrix_validation/sport225-source-patch-volume-inputs-20261205.json --out tyres/output/reconstruction/sport225-source-patch-volume-partial-20261205-v2.json
```

Der Eingabemanifest enthält bisher nur Case0/Test0 und Test1 aus der laufenden Source-Patch-Reihe. Beide sind echt konvergiert; alle weiteren 68 Testpaare fehlen noch. Der Teilreport hat folglich **keine** Koeffizienten und Header9–11=`null`. Diese Reihe ist `source_only_ancestry=false`: Das Grid und anfängliche Controls haben native Ahnen. Eine rein Source-basierte Folge muss mit eigenen Reportpfaden in einem separaten Manifest verarbeitet werden; Linien dürfen nicht gemischt werden.

**Offene Einpunkt-Grenze:** Die Sport225-TGM hat pro P/T/R-Achse nur einen Wert (234100 Pa, 353,15 K, 0). Die Case-Koordinaten 0–6 können deshalb zusammenfallen. Wenn ein gewählter Seitenfall einen positiven konstanten Koeffizienten trägt, kann der native Ausdruck `(query−MID)/(side−MID)` hier `0/0` bilden. Das gespeicherte finale native Lookup nach Patch ist noch nicht als Orakel vorhanden. Der Producer meldet diese Grenze dann ausdrücklich und schreibt keinen geschätzten Header. Der ältere MID-only-Kandidat in `sport225-mid-volume-header-candidate-20261130.md` ist kein verifizierter Endwert.
