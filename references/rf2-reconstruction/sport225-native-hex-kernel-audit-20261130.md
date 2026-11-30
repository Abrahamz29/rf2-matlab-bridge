# Sport225: Freigabeprüfung für `rf2_bulk.dll`

Der optionale Kern `tyres/reconstruction/native_bulk.py` prüft SHA256 von `tyres/output/reconstruction/native/rf2_bulk.dll` gegen `rf2_bulk.build.json` (`a7b553570d02a471d92d2ef1ef9a6c7462641ce009210a3cd8018143f76dbc1f`) und SHA256 der C-Quelle `tyres/tools/native/rf2_bulk.c` (`1ab3006ad0bf38478851ff3eeb68210a121b2d5841265639f88b21e56313be7b`). Der Build nutzt `-fno-fast-math` und `-ffp-contract=off`.

Die vorhandenen Paritätstests in `tyres/tools/test_native_bulk.py` vergleichen drei Schritte auf einem kleinen Fixture-Mesh und 100 einzeln deformierte Hexaeder gegen `hex_force_step`. Sie belegen keine Bitgleichheit eines vollständigen Sport225-Fall-5-Schritts oder eines mehrschrittigen Sport225-Loops mit diesem DLL-Kern. `tyres/tools/compare_sport_step512_to538.py` verwendet den Python-Kernel; seine bitgenaue native Parität lässt sich nicht auf die DLL übertragen.

## Ergänzte Sport225-Vollschrittprüfung

Der zunächst fehlende Nachweis wurde mit `tyres/tools/test_sport_native_bulk_parity.py` gezielt ergänzt. Der Test baut den TGM-Zustand auf und vergleicht den **vollständigen** `StepResult` des Python-Kerns und der hashgebundenen DLL an zwei Inputs: nativer Fall-5-Start aus PID41896 und nativer Counter-512-Seed aus PID30684. Beide Aufrufe aktualisieren Rotationen (`refresh_rotations=true`). Beide StepResults einschließlich Positionen, Geschwindigkeiten und Kräften sind bitgenau. Das protokollierte Ergebnis steht in `tyres/output/reconstruction/sport225-native-bulk-parity-20261130.json`; der Test brauchte 60,34 s einschließlich Capture-Validierung und zweifacher Zustandsvorbereitung. Diese Parität ist ein DLL-vs-Python-Nachweis an zwei getrennten Sport225-Grenzen, kein Beweis für alle 513 Zwischenzustände.

`tyres/tools/compare_sport_case5_start_to512.py` akzeptiert nun optional `--bulk-helper` **nur** mit `--parity-report`. Der Report muss beide exakten Sport225-Fälle und übereinstimmende DLL-, C-Quell- und TGM-Hashes ausweisen; `NativeHexForce` validiert DLL und C-Quelle erneut selbst. Ohne diese Optionen bleibt der Python-Kernel der Standard.

Der separate Vier-Schritt-Benchmark (`tyres/output/reconstruction/sport225-start-to512-python-benchmark-20261130.json` und `sport225-start-to512-dll-benchmark-20261130.json`) ergab:

| Phase | Python | DLL |
| --- | ---: | ---: |
| Validierung und Vorbereitung | 10,00 s | 10,63 s |
| Integration Counter 0..3 | 20,60 s | 9,69 s |
| Gesamtlauf | 30,61 s | 20,31 s |

Erster Kraftvektor und alle protokollierten numerischen Checkpoints sind identisch. Auch mit DLL bleiben 513 Schritte deutlich jenseits der 120-s-Grenze; der vollständige 0→512-Lauf wurde deshalb nicht gestartet.
