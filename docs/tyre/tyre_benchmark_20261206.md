# R1-Prüfstand im Vergleich mit rFactor 2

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
| Davon gekoppelter Solver und Ergebnissammlung mit `hybrid_c_patch` | 19,023 s je Fall |

Der schnellere MATLAB-Aufruf benötigte etwa **260- bis 370-mal so viel
Zeit wie tTool**. Mit den zusätzlichen C-Kernen für Kontaktlast, Lookup,
Ring und Gas sinkt die MATLAB-Zeit gegenüber `hybrid_c_bristle` um rund
46 %. Die Kraftmittelwerte in MATLAB blieben identisch. Während der
zweiten MATLAB-Reihe lief auf dem Rechner auch eine QSA-Fortsetzung.
Der A/B-Vergleich ist damit eine Messung des Gesamtablaufs.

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

Der vollständige C-Lauf und die Vergleichsmessung der vollständigen
Lookup-Erzeugung stehen aus.
Für die strukturelle Teiletappe von `tyreBuild` liegt ein eigener Messwert
vor. Der frisch aufgebaute Sport225-Grundfall konvergierte bei 22.000
Schritten. Bis zum ersten Schritt im folgenden Lastfall benötigte der
Hybrid-Solver inklusive Kalibrierung 306,61 s. Im historischen tTool-Log
liegen je nach Lauf 18.026 oder 20.026 interne Iterationen für den
Grundfall vor. Das sind verschiedene Rechenabläufe, deshalb wird daraus
kein Geschwindigkeitsfaktor berechnet.

Reproduktion in einer vorhandenen MATLAB-Sitzung, mit den lokalen Pfaden
zu TGM, C-Bibliothek und Python:

```matlab
setup_rf2_matlab;
rf2BenchmarkTyreTest(tgm, nativeLibrary, pythonExecutable, outputJson, 5, "hybrid_c_patch");
```

In tTool die Testdatei fünfmal starten. Die CSV und die Min-/Max-Dateien
nach jedem Batch in dessen Messordner kopieren. Der Vergleichsleser prüft
die Version der Testdatei, die CSV-Hashes, die jeweils fünf neuen Zeilen,
die Testeinstellungen und die Schrittbereiche. Er verbindet die
[nativen Zeitstempel](../../references/rf2-reconstruction/r1-fixed-hub-benchmark-native-20261206.json)
mit den MATLAB-Messungen.

```powershell
python -B tyres/tools/compare_rf2_tyre_benchmark.py --directory tyres/output/tyre-benchmark-20261206 --matlab tyres/output/tyre-benchmark-20261206/matlab-patch-five.json
```

Die numerischen Zusammenfassungen enthalten die einzelnen Zeitmessungen
und Kraftdifferenzen. [C-Borsten](../../references/rf2-reconstruction/r1-fixed-hub-benchmark-result-20261206.json),
[zusätzliche C-Kerne](../../references/rf2-reconstruction/r1-fixed-hub-benchmark-patch-result-20261206.json).
