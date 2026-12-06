# Sport225-Patch mit AVX2

Am 6. Dezember 2026 liefen die ersten 300 Integrationsschritte von MID-Test 0 auf einem AMD Ryzen 7 5800X unter Windows. Der Test verwendete die acht gelösten Strukturprofile sowie Rampe, Dämpfung, Kalibrierung und Reglerhistorie des dokumentierten Sport225-Vollrasters. Je Lauf wurden drei Blöcke von 100 Schritten einschließlich der Kraftabfragen an den Blockgrenzen gemessen. Die Zeit umfasst ausschließlich den residenten C-Solver. Modellvorbereitung, Worker-Erzeugung, Auslesen und Hashen lagen außerhalb des Messfensters. [Strukturdaten und Vollraster](sport225-parallel-full-20261206.json)

Je Workerzahl wechselten die beiden O3-Builds in der Reihenfolge skalar, AVX2, AVX2, skalar. Die Tabellenwerte in Sekunden halten die beiden Einzelmessungen in ihrer jeweiligen Reihenfolge fest.

| Worker | Skalar | Automatische CPU-Auswahl | Änderung der Medianzeit |
|---:|---:|---:|---:|
| 1 | 0,871008 / 0,887011 | 0,859937 / 0,862141 | beide skalar |
| 4 | 0,462075 / 0,469658 | 0,395138 / 0,387852 | −16,0 % |
| 6 | 0,415852 / 0,536818 | 0,372513 / 0,409752 | −17,9 % |
| 8 | 0,473262 / 0,435733 | 0,436559 / 0,396810 | −8,3 % |

Alle 16 Läufe ergaben denselben SHA-256-Wert `09dc431c1c4389d7b9e7e0fffce6af7f09b2eddb54b8813188b8d3dc178782ab`. Geprüft wurden Positionen, Geschwindigkeiten, Kräfte, Kontakt, Material- und Rotationsrecords sowie die vom C-Arbeitsbereich ausgegebenen Kontrollwerte, Historie, Metrik und Statuszähler. Die Zeitmessungen mit sechs Workern streuten besonders stark. Die Messung gilt für diesen Ausschnitt eines Lastfalls.

## Auswahl des Rechenkerns

Auf x86-64 prüft der MinGW-Build `__builtin_cpu_supports("avx2")`. Der AVX2-Kern verarbeitet vier Zellen derselben bereits auf überschneidungsfreie Knoten geprüften Farbgruppe. Innerhalb einer Zelle bleibt die Additionsreihenfolge erhalten. Restzellen, Rotationsaktualisierung und der Einzel-Worker-Pfad verwenden den skalaren Kern. Der Umschalter prüft die Prozessorfunktion auf AMD und Intel. Die Hardwaremessung fand auf AMD statt. [Worker- und SIMD-Code](../../tyres/tools/native/rf2_bulk_windows_workers.h)

Der Vergleich verwendete MinGW-GCC mit `-O3 -fno-fast-math -ffp-contract=off -fno-tree-vectorize -msse2 -mno-avx`. Nur die lokale SIMD-Funktion trägt `target("avx2,no-fma")`. Das zusätzliche Präprozessorsymbol `RF2_BULK_DISABLE_AVX2` erzeugt einen erzwungenen skalaren Vergleichsbuild. Im disassemblierten AVX2-Testbuild lagen alle YMM-/Vektor-AVX-Befehle in `rf2_bulk_four`. Der GCC-Prozessordispatch prüfte vor `xgetbv` das OSXSAVE-Bit und anschließend die XCR0-Maske 0x6 für XMM/YMM. Im skalaren Vergleichsbuild fehlten AVX-Instruktionen. Beide Builds enthielten keine FMA-Befehle.

Die lokale, reproduzierbare Messung liegt unter `tyres/output/sport225-avx2-study-20261206/` und verwendet die damaligen skalaren Link- und Druckstufen. Der Vergleich isoliert die Änderung am Bulk-Kern. Die Hashes der geprüften Arbeitsbereichs-DLLs sind `eb7ba69890464d84e0a32f327588086494b7b2d4b0bd260db4475993be21432e` für AVX2 und `2235674e470e73ef8512f187052b55b4df70dff081629b6d71340aa51bd5aba1` für den erzwungenen skalaren Build. Der MATLAB-Einstieg für den vollständigen Build ist `tyreBuild(...,struct('kind','qsa_full'),options)`. [Lokales Messprogramm](../../tyres/output/sport225-avx2-study-20261206/benchmark.py) · [MATLAB-Einstieg](../../tyres/matlab/functions/tyreBuild.m)

## Gegenprobe mit dem kombinierten Produktionskern

Für Sport225-Patchfall 9, Test 0 mit Kraftvorgabe (0, −2.500) N wurden Rampe, Dämpfung und Reglerhistorie aus dem konvergierten Vorgänger mit Ordinal 89 übernommen. Die erste 300-Schritt-Fortsetzung lief in Blöcken von 99, 1, 69, 32 und 99 Schritten. Der frühere vollständig skalare Einzel-Worker-Kern sowie der endgültige kombinierte Kern mit einem, vier, sechs und acht Workern lieferten jeweils den gleichen SHA-256-Wert `e80555906d022f8bf0a33e34c426a1fc01d611b919504ae7bcdaa19c7aff598b` über dieselben Zustands- und Kontrollfelder. Die kombinierte DLL mit den überarbeiteten Link- und Druckstufen trägt SHA-256 `31f21fe55ef3c7e44a9186e5d66c07aca781b4c2d96bb7757fff358144d97d09`. [Buildmanifest](../../tyres/output/laufzeitanalyse-20261206/core-optimized/manifest.json)
