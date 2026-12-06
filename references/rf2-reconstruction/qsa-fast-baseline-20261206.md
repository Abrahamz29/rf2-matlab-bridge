# Vergleichsbasis für `tyreBuild` im Modus `fast`

Revision `155d77831667633d9afa8296106b873ae296271f` definiert den
eingefrorenen Vergleichsstand. `fast` verwendet die native Quell- und
Materialvorbereitung, die reguläre C-Integration und die native
Konvergenzprüfung. Der Benchmark startet mit der unberechneten Sport225-TGM
auf Windows x64 und Ryzen 7 5800X. Je sechs Worker bearbeiten Struktur
und Patch. Pro Reifen ist jeweils ein Patchtest aktiv. Die Reihenfolge
der Lasttests und die veröffentlichten Felder sind Teil der
Vergleichsbasis. [Quellen- und Bibliothekshashes](../../tyres/output/fast-baseline-155d778/source-version.json)

Das Raster enthält acht Kombinationen aus Druck, Temperatur und
Drehzahlquadrat, 40 Strukturtests und 110 Patchtests. Der eingefrorene
Kaltlauf dauerte **1.091,472 s (18 min 11,47 s)** bis zu beiden
Exporten, bei 946.500 Struktur- und 1.543.900 Patchschritten.

| Phase | Eingefrorener Stand | Regulärer Vorgänger |
|---|---:|---:|
| Vollständiger MATLAB-Aufruf | 1.091,47 s | 1.243,90 s |
| Struktur gesamt | 186,33 s | 198,69 s |
| C-Integration Struktur | 168,00 s | 181,04 s |
| Patch einschließlich Export | 903,83 s | 1.044,14 s |
| C-Integration Patch | 871,50 s | 1.005,42 s |
| Vorbereitung Patch | 12,52 s | 19,57 s |

Die beiden Kaltläufe waren zeitweise unterschiedlich ausgelastet. Die
Wandzeiten gelten für die jeweilige Messung. Der aktuelle Lauf
erzeugte TGM-SHA-256 `3d948709422c7de12aeed8bf69bceeafde2db120365b5566192f3f8cbd1b258a`
und Runtime52-SHA-256 `de2f0ce1cdde77b0418a19385ed340ac09b88ea7ba650a91e39d1b0db66d11c8`.
[Kaltlauf](../../tyres/output/fast-baseline-155d778/cold-result.json) ·
[Strukturvergleich](../../tyres/output/fast-baseline-155d778/verified-structure.json) ·
[Regulärer Vorgänger](qsa-regular-force-partition-20261206.md)

Beide Dateien waren bytegleich, auch beim unabhängigen Re-Export. Alle
4.855 Komponentenvergleiche der Beobachtungen und abgeleiteten Tabellen
waren bitgleich. Dasselbe gilt für 756 Komponentenvergleiche und alle
Endzustände der 21 Fahrprogramme mit 2.688 Schritten pro Reifen. In den
110 V6-Endzuständen stimmten die entpackten Zustandsdaten nach Abgleich
der jeweiligen Provenienzkennung bytegenau überein. Startauswahl,
Reglerkontrollen und Patchbeobachtungen waren gleich.
[Vollvergleich](../../tyres/output/fast-baseline-155d778/full-pair-with-drive.json) ·
[V6-Zustandsvergleich](../../tyres/output/fast-baseline-155d778/verified-patch-v6-states.json)

Die separate Fallparallelisierung wurde vollständig mit acht Patch-Workern
geprüft. Alle 100 vorab berechneten Patchtests bestanden die Übergabe.
Beide Exporte und die 21 Fahrprogramme waren bytegleich. Die Patchphase
einschließlich Export dauerte bei diesem Lauf 1.047,61 s gegenüber
1.044,14 s im seriellen Vergleich. Die Messläufe hatten unterschiedliche
Nebenlast. Die Fallparallelisierung bleibt eine explizite Option.
[Fallparallelisierung](qsa-patch-case-parallel-20261206.md)

Die Windows-x64-Bibliothek enthält den regulären SSE2-Pfad und verwendet
AVX2 zur Laufzeit, wenn der Prozessor diese Erweiterung unterstützt.
Fehlendes NumPy oder eine fehlende verifizierte Bibliothek für die
Quellvorbereitung wählt die reguläre Vorbereitung. Der gesamte
Benchmark läuft auf der CPU.
[Zulassungsprüfung](../../tyres/output/fast-baseline-155d778/fast-admission.json) ·
[SSE2-/AVX2-Gegenprobe](qsa-regular-force-partition-20261206.md)

## Reproduktion

Für den Kaltlauf eine TGM ohne berechnete Lookup-Daten und ein frisches
Ausgabeverzeichnis angeben.

```matlab
opts = struct('solveMode','fast','patchWorkers',6,'structureWorkers',6, ...
    'patchCaseParallel',false,'nativeLibrary',nativeDll,'outputDirectory',freshOutput);
[model, report] = tyreBuild(sourceTgm,struct('kind','qsa_full'),opts);
```

Der Vergleich lädt beide vollständig abgeschlossenen Ergebnisberichte
und ihre überprüften Vorgänger. Er rendert die beiden Dateien erneut
und wertet dieselben Fahrprogramme auf beiden Exporten aus.

```powershell
python -B -m tyres.tools.verify_qsa_full_pair --reference $regularReport --candidate $fastReport --library $nativeDll --expected-source $sourceTgm --drive-suite tyres/scenarios/qsa_matrix_validation/sport225_full_build_drive_comparison_21.json --out $comparison
```

Der historische Sport225-Gleichgewichtslauf mit 432,222 s bleibt eine
eigene Messung. Er verwendete 25.600 Struktur- und 11.000 Patchschritte
aus berechneten Gleichgewichtszuständen. Alle 150 Tests bestanden ihre
native Konvergenzprüfung. In den Fahrprogrammen änderten sich
Kontaktkräfte um bis zu 34,212 N und Kontaktmomente um bis zu
10,703 Nm. Diese Messung liefert den Ausgangspunkt des experimentellen
Pfads. [Archivierter Gleichgewichtslauf](sport225-fast-build-20261206.md)
