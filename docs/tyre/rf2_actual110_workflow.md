# Tatsächliche 110-Test-Kette: Rechen- und Exportablauf

Stand: 05.12.2026. Diese Anleitung beschreibt den ausgeführten Sport225-
Diagnosepfad. Alle 110 echten Integrationen, die elf R/D-Fälle, der finale
Lookup, der Diagnoseexport und der tatsächliche MATLAB-Verbrauch sind
abgeschlossen. Auch der native Bundle-Gesamtvergleich ist bestanden. Der
[Actual110-Nachweis](../../references/rf2-reconstruction/sport225-actual110-diagnostic-export-20261205.md)
bindet die tatsächlichen Artefakte und ihre SHA-256; der
[Abschlussaudit](rf2_completion_audit.md) hält die verbleibenden Gates fest.

## Eingaben und Rechenfolge

Die Eingaben sind die gepinnte
`tyres/scenarios/qsa_matrix_validation/sport225_onepoint_legacy.tgm`,
das aus dem eigenen strukturellen Grundzustand erzeugte Profil
`tyres/output/reconstruction/sport225-case0-source-patch-profile-20261205.f64le`
und die expliziten Regler-/Historyzustände. Die ältere native
Anfangsherkunft bleibt in den Manifesten deklariert.

„Warmstart“ bezeichnet die Startpositionen des Solvers: Test0 frisch,
Test1 vorherige Endpositionen und Test2–9 die native Positionsvorhersage.
Die Karkassentemperatur ist der festgelegte TGM-Prüfpunkt; Warmstart ist
keine zusätzliche Temperaturachse.

Die vollständigen Cases0/1 liefern 20 echte Tests. Die additive V8-Serie
integriert anschließend Cases2–10 mit 90 weiteren echten Tests. Ihre
beiden Journale bleiben getrennt. V7-Solver und C4-Rechenkern sind
unverändert; jeder Test trägt eigene konvergierte Reports und Checkpoints.
Ressourcen- und Zeitgrenzen sind keine Konvergenzkriterien.

## Einen fertigen Case in R/D umwandeln

Der [kombinierte Manifestproducer](../../tyres/tools/build_sport225_patch_warm_all_actual_v8_manifest.py)
speichert den aktuellen V8-Journaltext unveränderlich im Manifest und
prüft Quelle, Elternzustände, Positionen, History und Konvergenz erneut.
Nur vollständige Zehnergruppen gelangen in die R/D-Eingangsliste.

```powershell
python tyres/tools/build_sport225_patch_warm_all_actual_v8_manifest.py `
  --warm01-manifest tyres/output/reconstruction/sport225-patch-warm01-manifest-full20-20261205.json `
  --out <frischer-manifest-snapshot.json>

python tyres/tools/build_sport225_source_patch_cases_v3.py `
  --input <manifest-snapshot.json> --case <2-bis-10> `
  --out <frisches-basis-rd-verzeichnis>

python tyres/tools/wrap_sport225_patch_warm_actual_v8.py `
  --manifest <manifest-snapshot.json> --case <2-bis-10> `
  --source-v3-dir <basis-rd-verzeichnis> --out <frisches-wrapper-verzeichnis>
```

Für Cases0/1 existieren bereits die eigenen warmen V7-Wrapper. Die neue
V8-Hülle kopiert keine Ergebnisse zwischen Fällen: Sie bindet je zehn
wirkliche Testreports an die unveränderten V3-R/D-Wortbytes.

## Finaler Lookup und vollständiges Diagnosebundle

Erst nach Case10/Test9 muss das kombinierte Manifest
`complete_cases=[0,1,2,3,4,5,6,7,8,9,10]`,
`actual_integrated_fit_tests=110` und `derived_cases=[]` liefern.
Dann wird gleichzeitig das getrennte 70-Test-Subset für Cases0–6 erzeugt.
Die vier Tangentiallastfälle 7–10 gehören zum Patchdatenkörper; ihre Daten
werden nicht als zusätzliche Achse des Struktur-Lookups behandelt.

```powershell
python tyres/tools/build_sport225_patch_warm_all_actual_v8_manifest.py `
  --warm01-manifest tyres/output/reconstruction/sport225-patch-warm01-manifest-full20-20261205.json `
  --out <final110-manifest.json> --out-lookup-subset <lookup70-manifest.json>

python tyres/tools/build_sport225_source_lookup_actual_v5.py `
  --lookup-manifest <lookup70-manifest.json> --out <frisches-lookup-verzeichnis>

python tyres/tools/build_sport225_source_bundle_index_witness_v1.py `
  --spec <actual110-export-spec.json> --out <frische-indexzeugen.json>

python tyres/tools/export_sport225_actual_diagnostic_bundle.py `
  --input <actual110-export-spec.json> --out <frisches-bundle-verzeichnis>

python tyres/tools/compare_sport225_source_bundle_native.py `
  --bundle <bundle-verzeichnis> --out <frischer-posthoc-vergleich.json>
```

Die Exportspezifikation hat `schema=1`,
`kind=sport225_source_actual_export_input`, `tgm`/`tgm_sha256`,
`actual_manifest`/`actual_manifest_sha256`,
`lookup={folder,report_sha256}` sowie elf nach Case0–10 geordnete
`cases=[{case,folder,report_sha256},…]`. Die Caseordner verweisen auf die
wirklichen warmen Wrapper. Alle Pfade und SHA-256 werden vor Ausgabe
geprüft. Ein unvollständiges tatsächliches Manifest und synthetische
Transportfixtures werden nicht als Full110-Export angenommen.

Das Bundle enthält Lookup220, R11×16, D11×49×12×13 und die diagnostische TGM.
Der unabhängige Posthoc-Beobachter prüft auch die geschriebene TGM-Datei,
deren Wort-/CRC-Roundtrip und die Zuordnung jedes Arrayslices. Native
Vergleichsdaten werden ausschließlich anschließend gelesen.

## MATLAB und Bedeutung der Daten

```matlab
addpath("tyres/matlab/functions");
report = rf2SourceDiagnosticBundleSmoke("<bundle-verzeichnis>");
indices = rf2SourceDiagnosticBundleIndexWitnessSmoke( ...
    "<bundle-verzeichnis>", "<indexzeugen.json>");
```

Der MAT-Roundtrip ergänzt die Prüfung von Dateihashes, Form und IEEE-Bits.
Für den endgültigen Verbrauch werden zusätzlich nichtnullige R/D-Werte
an konkreten Indizes gegen die ursprünglichen einzelnen Case-Dateien
geprüft. So ist auch die Anordnung der Fall-, Knoten-, Auslenkungs- und
Umfangsachsen belegt.
Der [Indexzeugen-Producer](../../tyres/tools/build_sport225_source_bundle_index_witness_v1.py)
liest diese Werte aus den einzelnen Case-Dateien vor dem Join. Der
[MATLAB-Prüfer](../../tyres/matlab/functions/rf2SourceDiagnosticBundleIndexWitnessSmoke.m)
verlangt die passende Actual110-Spezifikation und verwirft partielle
Entwicklungszeugen.

Dieser künstliche Einpunkt-Lookup enthält die drei nativen NaNs in Header
9–11. Das Bundle bleibt deshalb `diagnostic_only=true` und
`suitable_for_runtime=false`. Es belegt Rechenkette und Datenformat dieses
Prüffalls; ein endliches Produktionsgitter ist eine getrennte Aufgabe.
Die unabhängig geprüfte R1-Echtzeitlinie bleibt ein anderer Reifen.
