# Experimenteller QSA-Modus `ultra_fast`

Die analytische Patch-Tangente, die optimierte Strukturrechnung
und die statische Vorberechnung erreichen im Sport225-Kaltaufbau
**92,27 s** mit `ultra_fast` und `patchCaseParallel=true`.
[Aktueller Messstand](qsa-ultra-analytic-tangent-20261206.md)

`tyreBuild` stellt den Gleichgewichtspfad als eigenen experimentellen
Modus für finite QSA-Raster bereit. Er berechnet die Startlagen aus der
eingelesenen Geometrie, den Materialien und den physikalischen
Randbedingungen des jeweiligen Tests. Der Strukturlöser verwendet
Newton-Schritte mit Band- beziehungsweise Fourier-Tangenten. Im
Patch verwendet der Kandidat eine spärlich faktorisierte Tangente und
bei passenden Vorgängern deren bereits berechnete Faktoren. Bei
Tangentiallast kann er die vorgeschriebene Last stufenweise anfahren.
Jeder Vorschlag durchläuft die native C-Konvergenzprüfung.
[Strukturlöser](../../tyres/tools/tyre_build_structure_equilibrium.py) ·
[Patchlöser](../../tyres/tools/tyre_build_patch_equilibrium.py)

Die Auswahl basiert auf der Netztopologie, den Modellparametern und
dem Speicherbudget. Falls ein Vorschlag die Prüfung verfehlt oder
die Patchkonstruktion das Budget des spärlichen Solvers überschreitet,
arbeitet der betreffende Test vom regulären Eingangszustand mit der
C-Relaxation weiter. Fehlen NumPy oder SciPy, wählt der vollständige
Aufruf die reguläre Integration. Je nach verfügbarer Quellvorbereitung
meldet er dafür `fast` oder `reference`. Die Tests behalten ihre
Reihenfolge. Mit `patchCaseParallel=true` können freie Worker-Lanes
statische Tangentialkandidaten vor der nativen Bestätigung vorbereiten.
[Koordinator](../../tyres/tools/tyre_build_grid_full.py)

```matlab
opts = struct('solveMode','ultra_fast','nativeLibrary',nativeDll, ...
    'patchWorkers',6,'structureWorkers',6,'outputDirectory',freshOutput);
[model, report] = tyreBuild(sourceTgm,struct('kind','qsa_full'),opts);
```

In Python verwendet die separate CLI dasselbe JSON-Format mit
`kind="qsa_full"` und `solveMode="ultra_fast"`.

```powershell
python -B -m tyres.tools.tyre_build_ultra_cli --request $request --out $result
```

Der Bericht kennzeichnet den tatsächlich ausgeführten
Gleichgewichtspfad mit `experimental=true` und
`patchStartPolicy='equilibrium'`. `patchInvocationSteps` zählt
übernommene C-Schritte in der aktuellen Ausführung.
`patchNativeWorkSteps` enthält zusätzlich verworfene Prüfblöcke.
`patchEquilibriumSelections` zählt die in dieser Ausführung
abgeschlossenen Patchtests je Kandidatenentscheidung.
Wiederaufnahmen verwenden die gebundene Solver- und V6-Provenienz.

Für den physikalischen Vergleich liefert die eingefrorene
`fast`-Messung die reguläre Referenz. Der Vollprüfer liest die
veröffentlichten Zwischenstände und Ausgaben beider Läufe, prüft die
Konvergenzwerte und rekonstruiert beide Exporte. Die Fahrprogramme
vergleichen Kraft- und Momentverläufe am Kontakt und an der Nabe.
[Reguläre Vergleichsbasis](qsa-fast-baseline-20261206.md) ·
[Vollprüfer](../../tyres/tools/verify_qsa_full_pair.py)

## Vergleich auf dem vollständigen Sport225-Raster

Der erste kalte MATLAB-Aufruf benötigte **247,839 s** für alle 40
Struktur- und 110 Patchtests sowie beide Exporte. Die Strukturphase
dauerte 28,55 s und benötigte 25.600 C-Schritte. In der Patchphase
bestanden 108 Kandidaten nach je 100 Schritten. Die ersten
Laststufen NFX und PFX erschöpften das Faktorisierungsbudget und
benötigten im regulären Solver je 30.600 Schritte. Die beiden
C-Rückfälle dauerten zusammen 33,86 s, zusätzlich zu den verworfenen
Gleichgewichtssuchen.
[Erster Ultra-Fast-Kaltlauf](../../tyres/output/ultra-fast-sport225-cold/cold-result.json)

Der unabhängige Prüfer rekonstruierte die Endresiduen aller 110
Patchtests sowie beide Exporte. Die 21 Fahrprogramme ergaben maximale
komponentenweise Abweichungen zur regulären Rechnung von 34,30 N
und 10,73 Nm am Kontakt sowie 25,39 N und 3,03 Nm an der Nabe.
Im Strukturraster änderte sich der Kopplungswert C30 um maximal
2,516 × 10⁻⁸ m/Nm. An diesem Punkt betrug die relative Abweichung
64,11 %.
[Erster Vollvergleich](../../tyres/output/ultra-fast-sport225-cold/full-pair-with-drive.json)

Eine nachfolgende Prüfung fand beim Vergleich der Startgleichungen
für die Lastfortsetzung zwei Felder, welche die Sektorgewichte der
vorgeschriebenen Kräfte in X und Z festlegen. Bei X/Z-Ziellast null
erzeugten beide Sektorgewichtungen aus demselben Zustand bytegleiche
native Kraftfelder. Der Vergleich für den Start bei Last null blendet
diese beiden Felder aus. Der Abgleich vollständiger Gleichungen und
Faktoren verwendet weiterhin auch die Sektorgewichte. In vier
Einzelproben bestanden die tatsächlichen Zielgleichungen nach
Lastfortsetzung die native Prüfung, einschließlich NFX und PFX.
[Parametervergleich](../../tyres/output/ultra-fast-sport225-cold/unloaded-equation-comparison.json) ·
[Abgeschlossene Lastproben](../../tyres/output/ultra-fast-sport225-cold/load-seed-verified.json)

Der vollständige Kaltlauf mit dieser Lastfortsetzung dauerte **208,697 s
(3 min 28,70 s)**. Die Struktur benötigte 28,13 s, Patch und Export
179,42 s. Alle 40 Strukturkandidaten und 110 Patchkandidaten wurden
übernommen. Die Patchphase benötigte genau **11.000 native C-Schritte**.
Die gemessene Gesamtzeit sank gegenüber der eingefrorenen
`fast`-Referenz um 80,9 %. Gegenüber dem ersten Ultra-Fast-Lauf dieses
Vergleichs waren es 39,14 s weniger.
[Kaltmessung](../../tyres/output/ultra-fast-tangential-sport225-cold/cold-result.json) ·
[Quell- und Bibliothekshashes](../../tyres/output/ultra-fast-tangential-sport225-cold/source-version.json)

Der Prüfer bestätigte erneut alle 110 Patch-Endresiduen und erzeugte
beide Dateien aus den Beobachtungen. Die Patch-Normalkraft wich maximal
3,302 N ab, die ausgewerteten Patch-Kontaktmasken waren gleich.
Am Kontakt lagen die maximalen Abweichungen der 21 Fahrprogramme
bei **34,26 N und 10,72 Nm**, an der Nabe bei **25,39 N und 3,02 Nm**.
Die größten Kontaktabweichungen entsprechen jeweils rund 4,28 % des
Referenzspitzenwerts derselben Achse und desselben Tests. Der Modus
bleibt wegen der beobachteten Abweichungen experimentell. Das
Laufzeitziel von 43,222 s bleibt offen.
[Vollvergleich mit 21 Fahrprogrammen](../../tyres/output/ultra-fast-tangential-sport225-cold/full-pair-with-drive.json)

Die Wiederaufnahme von 29 bereits bestätigten Patchtests erreichte
drei weitere bestätigte Tests. Die unabhängige Prüfung rekonstruierte
die Endresiduen aller 32 Tests und die 3.200 C-Schritte des neuen
Aufrufs einschließlich des nächsten Teiltests. Die Wiederaufnahme
zwischen `fast` und `ultra_fast` wurde in beiden Richtungen abgewiesen.
Der Test ohne NumPy und SciPy wählte `reference` mit einem expliziten
Rückfallgrund.
[Wiederaufnahme](../../tyres/output/ultra-fast-tangential-sport225-cold/resume-integrated/verified.json) ·
[Modusprüfung](../../tyres/output/ultra-fast-sport225-cold/verified-cross-resume.json) ·
[Abhängigkeitsrückfall](../../tyres/output/ultra-fast-sport225-cold/dependency-fallback/result.json)

Ein begrenzter Gegenlauf auf dem BFGoodrich R1 mit 69 Profilknoten und
210 Sektoren verwendete dieselbe Python-CLI und akzeptierte
die ersten drei Strukturtests nach je 1.000 Schritten. Der vierte
Test hatte nach weiteren 200 Schritten noch 56,81 N Restkraft und
blieb ein Zwischenstand. Dieser Test prüft die Anbindung an eine
zweite Konstruktion. Der vollständige Bau und der Fahrvergleich
sind auf diesem Netz offen.
[R1-Gegenlauf](../../tyres/output/ultra-fast-sport225-cold/r1-bounded/result.json)
