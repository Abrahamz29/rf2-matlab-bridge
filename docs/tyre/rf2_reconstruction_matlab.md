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

Dies ist Datenanbindung und Export einer partiellen Rekonstruktion. MATLAB
führt hier keine QSA, Interpolation, Kontaktkraftberechnung oder vollständige
Reifensimulation aus. Ungeklärte Headersemantik bleibt ungeklärt.
