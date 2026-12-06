# Laufzeitvergleich mit rFactor 2

## R1-Prüfstand

Messung vom 06.12.2026 auf einem AMD Ryzen 7 5800X unter Windows.
Beide Läufe verwenden dieselbe BFGoodrich R1 TGM. Ein Fall wertet 480
Samples bei 2.400 Hz aus. Die Nabe bleibt auf 0,280 m Höhe, mit 20 m/s,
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
| MATLAB R2025b `hybrid_c_pool` mit O3, inklusive Nabenreaktionen | 10,343 s je Fall |
| Davon gekoppelter Solver und Ergebnissammlung mit `hybrid_c_pool` | 8,903 s je Fall |
| MATLAB R2025b `hybrid_c_thermal` mit O3, bei parallelen QSA-Läufen | 12,146 s je Fall |
| **MATLAB R2025b mit wiederverwendeter Kontaktgeometrie und vorbereiteten Reibtabellen** | **9,671 s je Fall** |
| Davon gekoppelter Solver und Ergebnissammlung | 8,092 s je Fall |

In diesen frühen MATLAB-Messreihen benötigte der schnellste Hybridaufruf
etwa **124- bis 173-mal so viel Zeit wie tTool**. Mit den zusätzlichen C-Kernen für Kontaktlast, Lookup,
Ring und Gas sinkt die MATLAB-Zeit gegenüber `hybrid_c_bristle` um rund
46 %. Die dritte Reihe verlagert auch Kontaktgeometrie, Dämpfungslast,
Segmentbewegung und das Aktualisieren der Kollisionshierarchie nach C.
Ihre mediane Aufrufzeit lag weitere 0,70 s niedriger. Die Kontaktkraft-
und Kontaktmomentmittelwerte der vier früheren MATLAB-Reihen stimmen exakt
überein. Während
der zweiten und dritten Reihe lief eine QSA-Fortsetzung. Während der
vierten Reihe liefen sowohl tTool als auch der eigene QSA-Solver.
Ihre 22,326 s erfassen die Aufrufzeit bei dieser Rechnerlast. Die letzte
Reihe lief nach Abschluss des nativen QSA-Laufs. Die eigene Patch-Rechnung
lief im Hintergrund weiter.
In einem separaten alternierenden Test mit jeweils 160 Schritten benötigte
`hybrid_c_collision` im Median 7,78 s Prozess-CPU-Zeit gegenüber 8,97 s
mit `hybrid_c_contact`. Der Endzustand war in allen sechs Läufen bitgleich.
Die Materialtabellen wurden in der neuen Version siebenmal pro Fall
bereitgestellt, gegenüber 1.792 Übertragungen im früheren Warmtest mit
256 Schritten. [Alternierende C-Messung](../../references/rf2-reconstruction/r1-collision-paired-160-20261206.json)

Der Wegfall doppelter Geometrieauswertungen senkte ihre Zahl im
481-Schritte-Fall von 73.759 auf 27.383. Dazu kommt die einmalige Aufbereitung
der Druck- und Log-Geschwindigkeitskoeffizienten. Über drei Vorher-nachher-
Läufe mit zusammen 897 Schritten waren die fortgeschriebenen Zustandsprüfsummen
und ausgegebenen Werte exakt gleich. Die anschließende MATLAB-Wandzeit sank
gegenüber dem bisherigen `hybrid_c_pool`-Median von 10,343 auf 9,671 s.
[Optimierte MATLAB-Messung](../../references/rf2-reconstruction/r1-fixed-hub-benchmark-reuse-20261206.json),
[Zustands- und Aufrufvergleich](../../references/rf2-reconstruction/r1-contact-preparation-reuse-20261206.json)

Die separate C-Wärmekern-Messreihe lieferte exakt dieselben mittleren
Kräfte und Momente wie `hybrid_c_pool`. Der Median von 12,146 s wurde bei
zwei parallelen Quell-QSA-Läufen gemessen.
[Messung mit zusätzlichem C-Wärmekern](../../references/rf2-reconstruction/r1-fixed-hub-benchmark-thermal-20261206.json)

Die C-Variante für WLF und Druckfaktor wurde auch im gekoppelten Lauf
gemessen. Je drei alternierende Läufe mit derselben O3-DLL ergaben
8,18 s Solverzeit mit `hybrid_c_pool` und 8,61 s mit
`hybrid_c_friction`. Über alle 2.886 Schritte stimmten die Zustandsprüfsummen
und Ausgaben exakt überein. In dieser Messreihe war `hybrid_c_pool` schneller.
[Alternierende Reibungs-Messung](../../references/rf2-reconstruction/r1-friction-preparation-paired-20261206.json)

Die Hybridaufrufe starten pro Aufruf einen Python-Prozess und speichern den
kompletten Verlauf. tTool schreibt aggregierte Ergebnisse aus einem bereits gestarteten
Prüfstand. Der Zeitbereich ergibt sich aus den UTC-Zeitstempeln vor und
nach dem UI-Klick. Die CSV-Schreibzeit markiert das Ende.

Die tTool-CSV exportiert die Reaktionen an der Nabe. MATLAB gibt die
Kontaktresultierende und die Nabenreaktion separat aus. tTool startet
seinen Zähler bei null und misst nach dem Physikschritt. Das native
Fenster `FirstStep=1, LastStep=480` entspricht deshalb den physikalischen
Schritten 2 bis 481. Der aktuelle MATLAB-Benchmark integriert ebenfalls
481 Schritte und mittelt die Schritte 2 bis 481. Die tTool-CSV enthält
Mittelwerte. Der separate R1-Vergleich bestätigt 16 identische physikalische
Schritte bei identisch vorgegebener Nabenbewegung.

Über die zehn Vergleichsfälle mit Längs- und Seitenschlupf, Sturz,
Sollradlast und Freilauf beträgt die größte Abweichung einer mittleren
Nabenkraft **0,00031 N**. Bei den mittleren Nabenmomenten beträgt sie
**0,000033 Nm**.
[Sieben Fälle mit fester Nabenhöhe](../../references/rf2-reconstruction/r1-fixed-hub-combined-aligned-20261206.json),
[drei Fälle mit Sollradlast oder Freilauf](../../references/rf2-reconstruction/r1-hub-controls-aligned-20261206.json)

Reproduktion in einer vorhandenen MATLAB-Sitzung, mit den lokalen Pfaden
zu TGM, C-Bibliothek und Python:

```matlab
setup_rf2_matlab;
rf2BenchmarkTyreTest(tgm, nativeLibrary, pythonExecutable, outputJson, 5, "hybrid_c_pool");
```

In tTool die Testdatei fünfmal starten. Die CSV und die Min-/Max-Dateien
nach jedem Batch in dessen Messordner kopieren. Der Vergleichsleser prüft
die Version der Testdatei, die CSV-Hashes, die jeweils fünf neuen Zeilen,
die Testeinstellungen und die Schrittbereiche. Er verbindet die
[nativen Zeitstempel](../../references/rf2-reconstruction/r1-fixed-hub-benchmark-native-20261206.json)
mit den MATLAB-Messungen.

```powershell
python -B tyres/tools/compare_rf2_tyre_benchmark.py --directory tyres/output/tyre-benchmark-20261206 --matlab tyres/output/tyre-benchmark-20261206/matlab-pool-o3-hub-aligned-five.json
```

Die numerischen Zusammenfassungen enthalten die einzelnen Zeitmessungen
und Kraftdifferenzen. [C-Borsten](../../references/rf2-reconstruction/r1-fixed-hub-benchmark-result-20261206.json),
[C-Kerne bis Kontaktlast](../../references/rf2-reconstruction/r1-fixed-hub-benchmark-patch-result-20261206.json),
[C-Kerne bis Kontaktgeometrie und BVH-Refit](../../references/rf2-reconstruction/r1-fixed-hub-benchmark-contact-result-20261206.json),
[C-Kollision bei parallelen QSA-Läufen](../../references/rf2-reconstruction/r1-fixed-hub-benchmark-collision-result-20261206.json),
[Endmessung mit C-Kontaktverwaltung und dem nativen Auswertefenster](../../references/rf2-reconstruction/r1-fixed-hub-benchmark-aligned-20261206.json).

## R1 mit vollständiger C-Kontaktkraftphase

MATLAB R2025b führte bei identischem 481-Schritte-Profil drei frische Läufe
je Backend aus. Die Reihenfolge wechselte zwischen `hybrid_c_pool` und
`hybrid_c_force`. Alle Mittelwerte der Kontakt- und Nabenkräfte und -momente
stimmten bitgenau überein. Die Kennwerte verwenden wie tTool die physischen
Schritte 2 bis 481.

| Median je Prüffall | `hybrid_c_pool` | `hybrid_c_force` |
|---|---:|---:|
| Vorbereitung | 1,101 s | 1,059 s |
| Solver einschließlich Nabenbewegung | 9,872 s | 0,336 s |
| Zeitverlauf im Speicher sammeln | 61,9 ms | 48,5 ms |
| JSON erzeugen und schreiben | 11,1 ms | 10,7 ms |
| Ergebnis in MATLAB lesen und dekodieren | 28,4 ms | 26,3 ms |
| Gesamtzeit aus MATLAB | 11,647 s | 2,076 s |

Die Gesamtlaufzeit sank um Faktor 5,61, die separat gemessene Solverzeit
um Faktor 29,38. Die frühere native tTool-Messung mit geschriebenen Ergebnissen
lag bei 0,056–0,078 s je Lastfall, aus einem Batch mit fünf Fällen abgeleitet.
Der neue MATLAB-Aufruf benötigt weiterhin Python für Initialisierung und
Zeitschrittsteuerung. [Messwerte und Reihenfolge](../../references/rf2-reconstruction/r1-contact-force-benchmark-20261206.json)

## R1 als nativer MATLAB-MEX-Serienaufruf

`native_c_r1_series` hält Reifenmodell, Kontaktpool, Cache, Wärme- und
Ringzustand für die ganze Serie im C-Speicher. Jeder Fall startet von seinem
eigenen vorbereiteten Zustand. Die einmalige Vorbereitung erzeugt die
statischen R1-Daten und bereitet jeden unterschiedlichen Betriebspunkt vor.
Der vorbereitete Serienaufruf verwendet direkt `rf2NativeCore`.

| Median bei bereitstehendem MEX und vorbereiteten Daten | Ein Fall | Fünf Fälle |
|---|---:|---:|
| MATLAB-Datenbindung und Prüfung | 12,6 ms | 13,2 ms |
| Solver | 43,8 ms | 232,1 ms |
| Direkter MEX-Aufruf einschließlich Ergebnisausgabe | 46,6 ms | 242,8 ms |
| Gesamtzeit aus `tyreTest` | 62,7 ms | 257,1 ms |

Der Fünferbatch umfasst 2.405 Physikschritte. Seine fünf warmen Wiederholungen
lagen zwischen 0,256 und 0,279 s. tTool benötigte für den entsprechenden Batch
mit CSV-Ausgabe 0,279–0,391 s. MATLAB gab zu allen Fällen vollständige
Zeitverläufe zurück. Der erste Aufruf aus der TGM benötigte 1,174 s inklusive
Aufbereitung in einer bereits gestarteten MATLAB-Sitzung.
[Rohmessungen und Parität](../../references/rf2-reconstruction/r1-native-series-mex-benchmark-20261206.json)

Die 481 Schritte des Prüfstands und 48 Schritte aus drei weiteren Fällen
stimmen bitgenau mit dem Referenzpfad überein. Geprüft wurden Kräfte, Momente,
Nabenbewegung, Ring, Gas, vollständige Zustandsbuffer und Kontaktcache. Die
Serienausgabe mit oder ohne Zeitverläufe liefert dieselben Kennwerte.
[Nachweis zur numerischen Parität](../../references/rf2-reconstruction/runtime-series-c-bit-parity.md)

```matlab
addpath(fileparts(nativeMex));
options = struct('backend','native_c_r1_series','nativeLibrary',nativeMex, ...
    'preparedSeries',preparedJson,'firstSample',2);
programme = struct('steps',481,'deflection_m',.045,'slip_ratio',.25);
[result,report] = tyreTest(tgm,programme,options);
```

Für die erste Aufbereitung kann `tyreTest` mit `options.pythonExecutable`
direkt aus der R1-TGM starten. Ein wiederverwendbares Serienpaket entsteht
mit `prepare_r1_mex_series.py --input request.json --output prepared.json
--first-sample 2`. Für reine Kennwerte kann `options.returnTrajectory=false`
gesetzt werden.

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
verschiedene Konvergenzpfade genommen haben.
[Sport225-Messdaten](../../references/rf2-reconstruction/sport225-structure-native-comparison-20261206.json)

Die residenten C-Solver des Mehrpunktmodus berechneten dieselben fünf
Quelltests in **148,71 s** ab MATLAB. Alle Beobachtungen und die Prüfsumme
des Endzustands waren identisch zum bisherigen 403,52-s-Lauf. Die
Wiederaufnahme am nächsten Betriebspunkt konvergierte nach weiteren
23.000 Schritten und reproduzierte dessen Ergebnis aus dem fortlaufenden
Rasterlauf. Der native Wert von 41,68 s erfasst die internen Solverphasen.
[Mehrpunktmessung](../../references/rf2-reconstruction/sport225-grid-structure-resident-20261206.md)

Beide Solver haben anschließend **alle 40 Strukturtests desselben
Sport225-Rasters** beendet. Der Quellsolver benötigte **991,58 s**
einschließlich Kalibrierung und Checkpoint. tTool protokollierte
**340,75 s** interne Solverzeit, ein Verhältnis von **2,91**. Die acht
Querschnittsprofile unterscheiden sich bei den gespeicherten
Koordinaten um höchstens **0,12 µm**. Die gespeicherten
Steifigkeitsdiagonalen weichen um bis zu **2,53 %** ab. Einzelne
Kopplungseinträge weichen relativ um bis zu **35,08 %** ab.
[Zeitvergleich aller 40 Tests](../../references/rf2-reconstruction/sport225-eight-point-structure-timing-20261206.json),
[Vergleich der acht Strukturrecords](../../references/rf2-reconstruction/sport225-eight-point-native-structure-20261206.json)

Mit dem korrigierten Reglerablauf ergaben der MATLAB-Aufruf und ein
unabhängiger Quelllauf dieselben 40 Beobachtungen und dieselben 946.500
Integrationsschritte. MATLAB benötigte einschließlich Vorbereitung und
Checkpoint 1.563,952 s. Der maximale Unterschied der Profilkoordinaten
gegenüber dem nativen Raster liegt bei 9,44 × 10⁻¹⁶ m. Die größten relativen
Abweichungen der inversen Matrix liegen bei 8,72 × 10⁻⁶ für einen
Diagonaleintrag und 1,82 × 10⁻⁴ für einen Kopplungseintrag. Beide betreffen
am selben rotierenden Gitterpunkt den Mx-Test. Das native Strukturintervall
beträgt bei 40 vollständig protokollierten Tests 340,749 s.
[Korrigierter Strukturvergleich](../../references/rf2-reconstruction/sport225-corrected-matlab-structure-20261206.json)

Mit nativer Fallsteuerung und Vorbereitungscache ergaben sich dieselben
40 Beobachtungen und derselbe Endzustand bitgenau. Über beide
Checkpoint-Abschnitte summieren sich 94,055 s Vorbereitung, 847,259 s
Solverzeit, 11,853 s Beobachtung und 3,150 s Checkpoint-Ausgabe. Die
Wandzeit sank in diesen beiden Läufen von 1.563,952 auf 956,665 s. Die
Hintergrundlast unterschied sich. In den ersten 30 korrigierten Patch-Tests
sind alle 22.932 Patch-D-Werte bitgleich zu tTool. Die größte Abweichung
der Normalkraft beträgt 7,44 × 10⁻¹⁰ N, die des Innenvolumens 7,15 × 10⁻¹⁶ m³.
[Strukturphasen und korrigierter Patch-Vergleich](../../references/rf2-reconstruction/sport225-resident-matlab-structure-20261206.json)

Der native Acht-Punkte-Gesamtlauf hat alle 150 Tests in 42:43,26 bis
43:04,51 min abgeschlossen. Der Endstand enthält acht Strukturrecords und
elf Patch-Fälle mit gültigen Prüfsummen. Das interne Zeitprotokoll enthält
149 Einträge mit zusammen 2.481,477 s. Die beobachtete Wandzeit deckt alle
150 Tests ab. [Native Gesamtzeit und Protokollabdeckung](../../references/rf2-reconstruction/sport225-native-full-timing-20261206.json)

### Vollständiger Sport225-Lauf mit vier C-Workern

| Sport225, acht Gitterpunkte und 150 Tests | Gesamte Wandzeit |
|---|---:|
| tTool bis zur fertigen TGM | 42 min 43 s bis 43 min 05 s |
| MATLAB und C, korrigierter Referenzlauf | 2 h 31 min 44 s |
| MATLAB und C, Fallsteuerung, Cache und vier Patch-Worker | **1 h 15 min 10 s** |

Der optimierte Lauf war 2,02-mal so schnell wie der korrigierte Quelllauf.
Er benötigte die 1,75- bis 1,76-fache tTool-Wandzeit. Die Rechnerlast
unterschied sich zwischen den Läufen.

| Phase in MATLAB und C | Struktur | Patch |
|---|---:|---:|
| Vorbereitung einschließlich einmaliger Rasterprüfung | 78,31 s | 168,46 s |
| Solver | 850,37 s | 3.187,86 s |
| Ergebnisbeobachtung | 11,95 s | 41,32 s |
| Checkpoints | 1,56 s | 163,13 s |
| Reduktion und TGM-/Runtime52-Export | | 2,30 s |

Die 40 Strukturtests benötigten 946.500 Integrationsschritte, die 110
Patch-Tests 1.543.900. Die Schrittzahlen stimmen pro Prüffall mit tTool
überein. Das native Strukturprotokoll zählt zusätzlich 26 Kalibrierschritte.
Alle 110 numerischen Patch-Endzustände, Reglerzustände und Beobachtungen
stimmen bitgleich mit dem korrigierten Quelllauf überein. Beide Quellläufe
haben dieselbe TGM und dieselbe Runtime52-Datei geschrieben. Gegenüber tTool
sind alle 84.084 Patch-D-Werte bitgleich. Die maximale Differenz der
Normalkraft beträgt 1,13 × 10⁻⁹ N, die des Innenvolumens 7,15 × 10⁻¹⁶ m³.
Einzelne Struktur- und Patch-R-Koeffizienten weichen geringfügig ab.
[Vollständiger Vier-Worker-Benchmark](../../references/rf2-reconstruction/sport225-parallel-full-20261206.json)

Mit der optimiert erzeugten TGM lieferte MATLAB im anschließenden direkten
Vergleich mit tTool über drei 64-Schritte-Fälle mittlere Nabenkraftkomponenten
mit höchstens 0,000728 N Abstand und Momentkomponenten mit höchstens
0,000090 Nm Abstand. Die Fälle enthielten 10 bis 15 % Schlupf, bis zu 2°
Sturz und 0,5 m/s Quergeschwindigkeit. Der MATLAB-Aufruf mit vollständigen
Verläufen dauerte 1,321 s. [Realtime-Vergleich der erzeugten TGM](../../references/rf2-reconstruction/sport225-parallel-full-20261206.json)

### Vollständiger Sport225-Lauf mit AVX2 und sechs Patch-Workern

Der vollständige MATLAB-Aufruf aus der Eingabe-TGM dauerte **41 min 18 s**.
Das sind **45,1 % weniger Wandzeit** als im vorherigen Vier-Worker-Lauf
bei unterschiedlicher Hintergrundlast. Die Strukturphase nutzte vier
Worker für die nicht achsensymmetrischen Fälle und benötigte 378,73 s.
Die Patch-Solverzeit sank auf 1.843,27 s, das Schreiben der
Patch-Checkpoints auf 52,18 s.

Alle 40 Strukturbeobachtungen und die Prüfsumme des Strukturendzustands
stimmen mit dem Vier-Worker-Lauf überein. Alle 110 Patch-Beobachtungen,
Schrittzahlen, Reglerwerte und Kraftabfragen stimmen ebenfalls überein.
Die erzeugte TGM und Runtime52 sind bytegleich zum Vier-Worker-Lauf.
[Vollständiger CPU-Vergleich](../../references/rf2-reconstruction/sport225-cpu-full-20261206.json)

### Frühere Sport225-Läufe

Die erste vollständige Quellrechnung desselben Rasters benötigte mit dem
früheren Strukturregler 2 h 37 min 59,57 s einschließlich Vorbereitung,
Checkpoints und Export. Davon entfielen 991,58 s auf die Strukturrechnung
und 8.487,99 s auf die anschließende Patch-Phase samt Export. Das entspricht
der 3,67- bis 3,70-fachen nativen Wandzeit. Alle 110 Patch-Tests endeten
bei derselben Schrittzahl wie tTool, zusammen nach 1.543.900 Schritten.
Die maximale Abweichung der Normalkraft betrug 0,00650 N, die des
Luftvolumens 5,50 × 10⁻¹⁰ m³. 8.908 von 84.084 Patch-D-Werten waren bitgleich.
[Vollständiger Quelllauf und Laufzeitprüfung](../../references/rf2-reconstruction/sport225-first-full-source-20261206.json)

MATLAB `tyreTest` hat die daraus erzeugte frühere TGM in drei Fällen mit je 64
Schritten geladen. Die Zustandsprüfsummen, Kräfte und Momente des C-Kerns
waren bitgleich zum Python-Referenzpfad. Die Serie enthielt Längsschlupf,
einen Fall mit 2° Sturz und 0,5 m/s Quergeschwindigkeit sowie einen Fall mit
Wärme und Verschleiß. Der gesamte MATLAB-Aufruf dauerte 2,987 s. Mit dem
nativen tTool-Export als Eingabe für denselben eigenen Prüfstand wichen die
Kontaktkräfte bei diesen drei Fällen höchstens um 0,964 N ab. Die größte
Abweichung unmittelbar an der Nabe betrug 1,347 N. Der Vergleich misst
den Einfluss der zwei gespeicherten TGMs auf denselben transienten Solver.
[Prüfprogramme und Rohwerte](../../references/rf2-reconstruction/sport225-first-full-source-20261206.json)

Für einen direkten transienten Vergleich wurde der native Endexport frisch
in rFactor 2 geladen und mit demselben Datei-Hash in `tyreTest` verwendet.
Die drei Prüfungen mit je 64 Schritten liefen mit aktiver Ringdynamik,
Thermodynamik und Verschleiß. Die größte Abweichung einer mittleren
Kraftkomponente an der Nabe betrug 0,000147 N, die größte Abweichung einer
Momentkomponente 0,000059 Nm. Mit der TGM aus der ersten Quellrechnung lagen
die entsprechenden Maxima bei 1,875 N und 0,565 Nm.
[Direkte Realtime-Messung mit identischer Eingabedatei](../../references/rf2-reconstruction/sport225-native-transient-20261206.json)

tTool hatte die drei aggregierten Ergebnisse nach 0,105 bis 0,251 s
geschrieben. MATLAB mit vollständigen Verläufen benötigte nach Wiederverwendung
der TGM-Aufbereitung 1,669 s. Davon entfielen 0,711 s auf die Vorbereitung
der drei Fälle, 0,179 s auf den Solver, 0,022 s auf das Sammeln der Verläufe
und 0,036 s auf die JSON-Ausgabe und das Einlesen. Vor der Wiederverwendung
lagen die Vorbereitung bei 1,348 s und der Gesamtaufruf bei 2,205 s.
Die Läufe wurden bei unterschiedlicher Hintergrundlast gemessen.
[Rohzeiten und Vergleich der Zustandsbytes](../../references/rf2-reconstruction/sport225-native-transient-20261206.json)

Die zehn konvergierten MID-Patchtests desselben Acht-Punkte-Rasters
weichen um höchstens **0,00213 N** in der Normalkraft und
**1,79 × 10⁻¹⁰ m³** im Innenvolumen voneinander ab. Die höchste native
Normalkraft dieser Reihe beträgt etwa **15,09 kN**.
[Mehrpunkt-MID-Vergleich](../../references/rf2-reconstruction/sport225-eight-point-mid-patch-20261206.json)

tTool beendete darüber hinaus alle 115 automatischen Tests und schrieb
elf Patch-Tabellen mit gültigen Prüfsummen. Der letzte Protokolleintrag
und der Zeitpunkt der Ergebnisdatei begrenzen die beobachtete Wandzeit
auf 33,9–35,6 Minuten. Der Einpunkt-Lookup enthält drei NaN-Werte für die
Volumenkoeffizienten H9–H11. Für den eigenen vollständigen Patchlauf
steht die Zeitmessung noch aus.
[Nativer Gesamtlauf](../../references/rf2-reconstruction/sport225-native-full-automated-20261206.json)

Die beiden ersten MID-Patchtests der frischen Quellrechnung konvergierten
nach 13.700 und 13.400 Schritten. Der Vergleich ihrer Endwerte mit dem
gesicherten tTool-Lauf vom 05.12. ergab maximal 0,000221 N Unterschied
in der Normalkraft und 5,56 × 10⁻¹² m³ beim Innenvolumen.
[Patch-Messdaten](../../references/rf2-reconstruction/sport225-fresh-first-two-patch-20261206.json)

Der eigene MID-Fall wurde anschließend aus zehn nacheinander
konvergierten Tests als PatchR und PatchD erzeugt. Gegenüber dem frischen
nativen Lauf weichen die zehn Normalkräfte höchstens um 0,000234 N
und die Innenvolumina höchstens um 1,99 × 10⁻¹¹ m³ ab.
[Vollständiger MID-Fall](../../references/rf2-reconstruction/sport225-fresh-mid-case-20261206.json)

In drei alternierenden Vergleichen desselben Sport225-Patchzustands
benötigten 1.000 Schritte im residenten Kern 7,80 s mit GCC `-O2`
und 7,24 s mit `-O3`, jeweils im Median einschließlich Aufbau und
Auslesen. Die Ergebnisse und Kontrollverläufe stimmten bitgenau überein.
Der Build-Schalter lautet `--optimization O3`.
[Compilervergleich](../../references/rf2-reconstruction/sport225-resident-patch-compiler-20261206.json)

```matlab
options = struct('maxSteps',200000,'maxSeconds',900, ...
    'axisymmetricEngine','native','fullStructuralEngine','block');
tic
[model,bericht] = tyreBuild(uncalculatedTgm,struct('kind','qsa_structure'),options);
toc
```
