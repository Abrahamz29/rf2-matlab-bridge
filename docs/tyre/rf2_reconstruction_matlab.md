# MATLAB-Anbindung der rekonstruierten Lookup-Tabelle

Die Funktionen liegen im vorhandenen `tyres/matlab/functions`-Pfad; Apps
werden nicht geändert. MATLAB R2025b wurde am 2026-11-22 und für das
vollständige Sport225-Diagnosebundle am 2026-12-05 tatsächlich im Batchmodus
geprüft. Der aktuelle Sport225-Export umfasst 110 echte Quell-Kontakttests;
der frühere 60×52-R1-Import unten bleibt eine eigene, partielle Schnittstelle.

```matlab
setup_rf2_matlab();
lookup = rf2ReadReconstructedLookup("tyres/output/reconstruction/r1-runtime52.json");
lookup.runtime52   % 60 x 52 single, gespeicherte float32-Werte
lookup.header24    % 60 x 24 single; keine erfundenen Spaltennamen
lookup.node7       % 60 x 7 x 4 single
lookup.axes       % unveränderte deklarierte Stützstellen
lookup.axisUnits  % Pa, K, rad^2/s^2
lookup.query      % null im Builder-JSON: keine Abfrage ausgeführt
lookup.evidence
lookup.status     % partial_reconstruction

rf2ExportReconstructedLookup( ...
    "tyres/output/reconstruction/r1-runtime52.json", ...
    "tyres/output/reconstruction/r1-runtime52.mat", ...
    "tyres/output/reconstruction/r1-runtime52-matlab-copy.json");
```

`node7` enthält Profilkomponente 0/1 in Metern und Richtungskomponente 0/1
dimensionslos, in dieser Reihenfolge. Keine neue radial/lateral-Konvention
wird eingeführt. `samplesZeroBased` bewahrt Python-/native Node-Indizes
unverändert bei; MATLAB-Anwender müssen bei Arrayzugriffen selbst +1 verwenden.

Der Loader verlangt Version, Achsen, Einheiten, Status, Beleg-/Scope-Metadaten,
genau 52 endliche Werte je Gitterpunkt und sieben gültige Sampledeskriptoren.
Er prüft verlustfreie float32-Repräsentierbarkeit. `document` enthält die
ursprüngliche JSON-Struktur; `sourceJsonBytes` bewahrt die Originalbytes.

Export lädt die Quelle neu, speichert eine MAT-Struktur `lookup` und optional
eine byteidentische JSON-Kopie. Er serialisiert keine veränderten MATLAB-
Arrays zurück und verändert insbesondere weder Achsen noch Query oder
Einheiten. Eingabe und Ausgabepfade müssen unterschiedlich sein.

Der Python-Builder ergänzt dafür additive Metadaten: `schema_version=1`,
`axes`, `axis_units`, `status=partial_reconstruction`, `query=null`.
Ältere JSON-Ausgaben ohne diese Metadaten müssen neu erzeugt werden.

## Nachweis und Grenzen

`rf2ReconstructedLookupSmoke` prüft am echten R1-JSON die 60x52-Tabelle,
7x4-Node-Anordnung, MAT-Roundtrip, unveränderte JSON-Bytes/Achsen/Query und
Ablehnung einer fehlerhaften 51-Spalten-Tabelle. Ergebnis: bestanden.
Zusätzlich bestanden acht Python-Runtime-Table-Tests.

Der Sandboxstart scheiterte zunächst am Benutzer-Prefdir und anschließend
am MathWorks-Dienstzugriff. Der erfolgreiche genehmigte Batchstart verwendete
ein isoliertes Projekt-`MATLAB_PREFDIR` und Zugriff auf bestehende MathWorks-
Dienste außerhalb der Sandbox. Keine UI-Automatisierung war erforderlich.

## Kontaktgeometrie aus den52 Laufzeitwerten

`rf2ReconstructedContactGeometry` führt inzwischen auch die geometrische
Rekonstruktion in MATLAB aus: sieben Querschnittsprofile,72 Umfangszellen,
Verschleißkorrektur, Welttransformation, Ebenenprojektion und Tangentenbasis.
Material- und Zellindizes bleiben ausdrücklich nullbasiert. Die Eingabe `frame`
enthält `axis_a`, `axis_b`, `axis_c` und `ring_center`; Normale und
Ebenenkonstante kommen aus einem vorbereiteten Kontakt.

```matlab
addpath('tyres/matlab/functions');
report = rf2ReconstructedContactGeometrySmoke( ...
    'tyres/output/reconstruction/r1-native-runtime-active1-20261122/qsa-snapshot.json', ...
    'references/rf2-reconstruction/r1-native-contact-geometry-20261122.json');
```

Der tatsächliche R2025b-Batchlauf verglich63 Kontaktkandidaten mit2961
skalaren Zwischenwerten. Die maximale Differenz zur Python-Rekonstruktion
betrug `2.220446049250313e-16`; alle Prüfungen einschließlich ungültiger
Materialindizes bestanden. Ergebnis und Quellhashes:
`references/rf2-reconstruction/matlab-contact-geometry-20261122.json`.
Die geometrische Herleitung steht in `rf2_runtime_contact_geometry.md`.

Dies bleibt eine partielle Rekonstruktion. MATLAB führt noch keine QSA,
Lookup-Interpolation, Kontaktkraftberechnung oder vollständige Reifensimulation
aus. Die Übereinstimmung mit Python ersetzt keinen nativen Kräftevergleich.

## Strukturmatrix und native Inversionsschritte

`rf2ReconstructedComplianceInverse(C)` löst die sechs Systeme `C*v_i=e_i`
mit der rekonstruierten Pivotwahl und Rechenreihenfolge. Das Ergebnis enthält
die inverse Matrix, die zwölf Headerwerte12..23 sowie alle Pivotindizes und
modifizierten erweiterten Matrizen. Indizes in den Traces bleiben nullbasiert.
Ein exakt nullwertiger Pivot liefert `singular`, die bisherigen Traces und
keine vorgetäuschte Inverse. Eine Toleranz oder Pseudoinverse wird nicht ergänzt.

```powershell
python tyres/tools/build_matlab_compliance_fixture.py --out tyres/output/reconstruction/matlab-compliance-fixture.json
```

```matlab
addpath('tyres/matlab/functions');
report = rf2ReconstructedComplianceInverseSmoke( ...
    'tyres/output/reconstruction/matlab-compliance-fixture.json');
```

Die Fixture-Erzeugung verlangt einen neuen Ausgabepfad. Der ausgeführte
R2025b-Test verglich835 Binary64-Werte bitgenau mit Python, einschließlich
sämtlicher Zwischenmatrizen. Vier Fälle decken asymmetrische Matrizen mit
Zeilentausch, gleich große Pivotkandidaten sowie frühe und späte Singularität
ab. Dies sind synthetische Lösertests, keine konvergierten Reifenmessungen.
Quellhashes und Ergebnis stehen in
`references/rf2-reconstruction/matlab-compliance-inverse-20261122.json`.
Herleitung: `rf2_qsa_compliance_matrix.md`; Python-Referenz:
`tyres/reconstruction/gaussian_solver.py` und `qsa_compliance.py`.

## Vollständige Matrix aus fünf Quell-Strukturtests

Am 05.12.2026 wurde die aus fünf konvergierten Sport225-Quellzuständen
berechnete 6×6-Compliance mit `rf2SourceStructuralMatrixSmoke` in MATLAB
R2025b Update 5 verwendet. Alle zwölf kompakten Inverswerte stimmen bitgenau
mit der Python-Inversion dieser Quellmatrix überein. Compliance, vollständige
Inverse, Rechentraces und Herkunftsbericht bleiben beim MAT-Roundtrip erhalten.
Der unabhängig per MATLAB-Matrixprodukt gemessene Identitätsrest ist
`2.220446049250313e-16`. Der Quellenlauf besitzt weiterhin die im
Rekonstruktionsbericht dokumentierten nativen Anfangskontroll-Vorfahren.

```matlab
addpath('tyres/matlab/functions');
rf2SourceStructuralMatrixSmoke( ...
    'tyres/output/reconstruction/sport225-source-full6x6-matrix-20261205-v3.json', ...
    'tyres/output/reconstruction/sport225-source-matrix-export.mat');
```

Der Export verlangt einen frischen MAT-Ausgabepfad. Der Quellenbericht muss
fünf erfolgreich konvergierte Fälle enthalten; eine singuläre Matrix oder
abweichende kompakte Inverswerte werden abgelehnt. Nachweis der ausgeführten
Prüfung: `tyres/output/reconstruction/sport225-source-full6x6-matlab-review-20261205.json`.
Auch der bestehende R1-Lookup-Smokecheck wurde am selben Datum mit frisch
erzeugter 60×52-Tabelle und sieben Profilstützstellen erfolgreich wiederholt;
MAT-Daten und JSON-Bytes bleiben unverändert.

## Sport225 Actual110: diagnostisches Lookup und Patch R/D in MATLAB

Die V7/V8-Quellserie hat elf Patch-Fälle mit je zehn echten konvergierten
Kontaktlasttests abgeschlossen. Der finale LookupV5 verwendet siebzig
tatsächliche Cases0–6-Fits und bindet deren Subset an den vollständigen
110-Test-Manifeststand. Das erzeugte Diagnosebundle liegt unter
`tyres/output/reconstruction/sport225-source-actual110-diagnostic-bundle-20261205`;
sein Manifest hat SHA-256
`94743433c425f649cd8bd9eec18994547d1174202669801ef5d4339c9f68a276`.
Es ist `fixture_only=false`, `diagnostic_only=true` und
`suitable_for_runtime=false`.

`rf2SourceDiagnosticBundleRead` prüft Datei-SHA, Größen, Case-Reihenfolge
und die drei negativen Quiet-NaN-Wortbits in Lookup-Header9–11. Es gibt
Lookup1×220, PatchR11×16 und PatchD11×49×12×13 zurück. Der ausgeführte
R2025b-Smokecheck bewahrte sämtliche Wortbits im MAT-v7-Speicher/Rückleseweg.
`rf2SourceDiagnosticBundleIndexWitnessSmoke` prüfte zusätzlich 44 R- und
44 D-Wörter an expliziten Case-, Node-, Tiefen- und Umfangsindizes gegen
einen vor dem Bundle-Join aus den elf einzelnen Quell-R/D-Dateien erzeugten
[Indexzeugen](../../tyres/output/reconstruction/sport225-source-actual110-index-witness-20261205.json).
Alle 88 externen Indexvergleiche waren bitgenau. Nullbasierte Quellindizes
werden beim MATLAB-Arrayzugriff um eins erhöht.

Die tatsächliche Abnahme steht im
[MATLAB-Bericht](../../tyres/output/reconstruction/sport225-actual110-matlab-review-20261205.json)
(SHA-256 `54b14a131329b8c892a6a85d76e3db54641a2c630a9d885b890d0f57ea82c5f2`)
und im [Provenienzbericht](../../tyres/output/reconstruction/sport225-actual110-matlab-review-provenance-20261205.json)
(SHA-256 `12d684cf49cfd5e7b29d94b6c4c4be3b6aad23698960cad0a71e49ccd2d67db1`).
Details zu Eingangs-SHAs, Lookup und Container stehen in der
[Actual110-Referenz](../../references/rf2-reconstruction/sport225-actual110-diagnostic-export-20261205.md).
Der ältere synthetische Transportfixture-Test belegt nur das Serialisierungsformat;
die obige Abnahme benutzte die tatsächlichen elf Quellfälle. MATLAB liest und
prüft hier die berechneten Daten, löst die 110 Kontaktfälle aber nicht selbst.
Der separate [native Gesamt-Bundlevergleich](../../tyres/output/reconstruction/sport225-actual110-bundle-vs-native-20261205.json)
ist anschließend mit Bericht-SHA-256
`a9ced5ca0d6ab0bc705bf912e5781471a40d48a4c4821c54e1421be418d16c49`
positiv abgeschlossen. Der unabhängige TGM-Containerleser bestätigte den
Lookup-Payload samt CRC und alle elf Patch-CRCs; die nativen Wortvergleiche
ergaben Lookup12/220, R88/176 und D84.077/84.084 bitgenau, mit maximaler
D-Abweichung 0,015625 Pa. Damit sind die Actual110-Datengates einschließlich
MATLAB-Anordnung und nachgelagertem Native-Orakel bestanden. Die drei
Singleton-NaNs verbieten eine Runtime-Nutzung dieses Diagnose-Lookups.
Native-seeded Anfangsregler und Grid sind kein Source-only-Nachweis; MATLAB
führt weiterhin keinen eigenen R1-QSA-Solver aus, und eine Validierung an
physikalischen Reifenmessungen ist separat nötig. Endaudit und Git-Abgleich
sind noch Root-Aufgaben.
