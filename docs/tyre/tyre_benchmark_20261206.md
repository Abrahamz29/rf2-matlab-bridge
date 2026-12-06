# Laufzeitvergleich mit rFactor 2

## R1-Prüfstand

Messung vom 06.12.2026 auf einem AMD Ryzen 7 5800X unter Windows.
Beide Läufe verwenden dieselbe BFGoodrich R1 TGM. Ein Fall dauert 480
Schritte bei 2.400 Hz. Die Nabe bleibt auf 0,280 m Höhe, mit 20 m/s,
25 % nominellem Schlupf, 150 kPa Überdruck, 25 °C und 0° Sturz.
Ringdynamik, Wärme und Verschleiß sind eingeschaltet. Die
[Testdatei](../../tyres/scenarios/ttool/reconstruction/r1_fixed_hub_benchmark.ini)
enthält fünf gleich konfigurierte Fälle.

| Messung | Ergebnis |
|---|---:|
| rFactor 2 tTool, Median der fünf Aufrufe bis zur geschriebenen CSV | 0,279–0,391 s je Batch mit fünf Fällen |
| rFactor 2 tTool, aus dem Batch abgeleitete Zeit je Fall | 0,056–0,078 s |
| MATLAB R2025b `hybrid_c_bristle`, Median aus fünf frischen Aufrufen | 37,789 s je Fall |
| MATLAB R2025b `hybrid_c_patch`, Median aus fünf frischen Aufrufen | 20,460 s je Fall |
| MATLAB R2025b `hybrid_c_contact`, Median aus fünf frischen Aufrufen | 19,761 s je Fall |
| Davon gekoppelter Solver und Ergebnissammlung mit `hybrid_c_contact` | 18,315 s je Fall |
| MATLAB R2025b `hybrid_c_collision`, fünf Aufrufe bei zwei parallelen QSA-Läufen | 22,326 s je Fall |

Der schnellste MATLAB-Aufruf benötigte etwa **252- bis 354-mal so viel
Zeit wie tTool**. Mit den zusätzlichen C-Kernen für Kontaktlast, Lookup,
Ring und Gas sinkt die MATLAB-Zeit gegenüber `hybrid_c_bristle` um rund
46 %. Die dritte Reihe verlagert auch Kontaktgeometrie, Dämpfungslast,
Segmentbewegung und das Aktualisieren der Kollisionshierarchie nach C.
Ihre mediane Aufrufzeit lag weitere 0,70 s niedriger. Die Kraft- und
Momentmittelwerte der vier MATLAB-Reihen stimmen exakt überein. Während
der zweiten und dritten Reihe lief eine QSA-Fortsetzung. Während der
vierten Reihe liefen sowohl tTool als auch der eigene QSA-Solver.
Ihre 22,326 s erfassen die Aufrufzeit bei dieser Rechnerlast.
In einem separaten alternierenden Test mit jeweils 160 Schritten benötigte
`hybrid_c_collision` im Median 7,78 s Prozess-CPU-Zeit gegenüber 8,97 s
mit `hybrid_c_contact`. Der Endzustand war in allen sechs Läufen bitgleich.
Die Materialtabellen wurden in der neuen Version siebenmal pro Fall
bereitgestellt, gegenüber 1.792 Übertragungen im früheren Warmtest mit
256 Schritten. [Alternierende C-Messung](../../references/rf2-reconstruction/r1-collision-paired-160-20261206.json)

MATLAB startet pro Aufruf einen Python-Prozess und speichert den kompletten
Verlauf. tTool schreibt aggregierte Ergebnisse aus einem bereits gestarteten
Prüfstand. Der Zeitbereich ergibt sich aus den UTC-Zeitstempeln vor und
nach dem UI-Klick. Die CSV-Schreibzeit markiert das Ende.

Die mittlere Normalkraft lag bei 2.067,10 N in MATLAB und 2.071,33 N in
tTool. Für den Betrag der mittleren Längskraft waren es 1.765,30 N und
1.768,75 N. Die Abweichungen liegen damit bei 4,23 N und 3,45 N, jeweils rund
0,2 %. Die tTool-CSV enthält keine Einzelwerte pro Schritt. Für die
Schrittfolge belegt der frühere R1-Vergleich Gleichheit über 16 Schritte
bei identischer vorgegebener Nabenbewegung. Die 480-Schritt-Messung liefert
einen Vergleich der Mittelwerte.

Reproduktion in einer vorhandenen MATLAB-Sitzung, mit den lokalen Pfaden
zu TGM, C-Bibliothek und Python:

```matlab
setup_rf2_matlab;
rf2BenchmarkTyreTest(tgm, nativeLibrary, pythonExecutable, outputJson, 5, "hybrid_c_contact");
```

In tTool die Testdatei fünfmal starten. Die CSV und die Min-/Max-Dateien
nach jedem Batch in dessen Messordner kopieren. Der Vergleichsleser prüft
die Version der Testdatei, die CSV-Hashes, die jeweils fünf neuen Zeilen,
die Testeinstellungen und die Schrittbereiche. Er verbindet die
[nativen Zeitstempel](../../references/rf2-reconstruction/r1-fixed-hub-benchmark-native-20261206.json)
mit den MATLAB-Messungen.

```powershell
python -B tyres/tools/compare_rf2_tyre_benchmark.py --directory tyres/output/tyre-benchmark-20261206 --matlab tyres/output/tyre-benchmark-20261206/matlab-contact-five.json
```

Die numerischen Zusammenfassungen enthalten die einzelnen Zeitmessungen
und Kraftdifferenzen. [C-Borsten](../../references/rf2-reconstruction/r1-fixed-hub-benchmark-result-20261206.json),
[C-Kerne bis Kontaktlast](../../references/rf2-reconstruction/r1-fixed-hub-benchmark-patch-result-20261206.json),
[C-Kerne bis Kontaktgeometrie und BVH-Refit](../../references/rf2-reconstruction/r1-fixed-hub-benchmark-contact-result-20261206.json),
[C-Kollision bei parallelen QSA-Läufen](../../references/rf2-reconstruction/r1-fixed-hub-benchmark-collision-result-20261206.json).

## Sport225-Strukturrechnung

Der vollständige Aufruf von `tyreBuild` benötigte **403,52 s** für
Kalibrierung, fünf konvergierte Strukturtests, Reduktion und Ergebnisdatei.
Die fünf Tests summierten sich auf 116.800 Schritte. Der frische Lauf
lieferte dieselben Ergebnisdaten und denselben Zustandsdigest wie der
separat fortgesetzte Lauf. Der erste Patchtest konvergierte danach aus
dem gesicherten Quellzustand bei 13.700 Schritten in einem eigenen 131,65-s-Lauf.

| Test | MATLAB-Schritte | tTool-Schritte | tTool-interne Zeit |
|---|---:|---:|---:|
| Grundfall | 22.000 | 20.000 | 2,006 s |
| Axialkraft | 48.000 | 48.000 | 4,880 s |
| Axialmoment | 22.000 | 30.000 | 3,046 s |
| Querkraft | 12.400 | 12.400 | 15,681 s |
| Quermoment | 12.400 | 12.400 | 16,068 s |
| **Summe Strukturtests** | **116.800** | **122.800** | **41,681 s** |
| Erster Patchtest | 13.700 | 13.700 | 18,371 s |

Der tTool-Prozess beendete sich beim Laden der TGM ohne Lookup. Der
Zeitlauf verwendete die ladbare Legacy-TGM mit derselben Konstruktion.
Der native Wert summiert die intern erfassten Solverabschnitte. MATLAB
misst Wandzeit inklusive Start und Ausgabe. Die abweichenden Schrittzahlen
im Grundfall und Axialmoment zeigen, dass die beiden Strukturabläufe
verschiedene Konvergenzpfade genommen haben. Die Vergleichsmessung der
vollständigen Lookup-Erzeugung steht aus.
[Sport225-Messdaten](../../references/rf2-reconstruction/sport225-structure-native-comparison-20261206.json)

Die beiden ersten MID-Patchtests der frischen Quellrechnung konvergierten
nach 13.700 und 13.400 Schritten. Der Vergleich ihrer Endwerte mit dem
gesicherten tTool-Lauf vom 05.12. ergab maximal 0,000221 N Unterschied
in der Normalkraft und 5,56 × 10⁻¹² m³ beim Innenvolumen.
[Patch-Messdaten](../../references/rf2-reconstruction/sport225-fresh-first-two-patch-20261206.json)

```matlab
options = struct('maxSteps',200000,'maxSeconds',900, ...
    'axisymmetricEngine','native','fullStructuralEngine','block');
tic
[model,bericht] = tyreBuild(uncalculatedTgm,struct('kind','qsa_structure'),options);
toc
```
