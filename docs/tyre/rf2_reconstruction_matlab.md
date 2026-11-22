# MATLAB-Anbindung der rekonstruierten Lookup-Tabelle

Die Funktionen liegen im vorhandenen `tyres/matlab/functions`-Pfad; Apps
werden nicht geändert. MATLAB R2025b wurde am 2026-11-22 tatsächlich im
Batchmodus geprüft.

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
