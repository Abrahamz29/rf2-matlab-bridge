# Sport225 LookupV2: unabhängige Assemblerprüfung

Stand: 05.12.2026. Geprüft wurde
[`build_sport225_source_lookup_record_v2.py`](../../tyres/tools/build_sport225_source_lookup_record_v2.py)
ohne Änderung an Solver, Runtime oder laufender Patch-Serie. Maschinenlesbare
Isolationsprüfungen stehen unter
`tyres/output/reconstruction/sport225-lookup-v2-assembly-isolation-20261205/review.json`.

## Echte derzeitige Quellfälle

Der geordnete Case0-Test0..9-Manifestlauf erzeugte
`tyres/output/reconstruction/sport225-lookup-v2-review-partial-case0-20261205/report.json`:
217 von 220 Wörtern, ausschließlich Indizes 9–11 fehlen, keine Binärdatei.
Der komplette Profilteil (196 binary64-Werte) ist bytegleich dem
`sport225-case0-source-patch-profile-20261205.f64le`-Grid. Nur Case0 hat
einen vollständigen 10-Test-Volumenfit; Cases1–6 fehlen noch. Der Bericht
bleibt `complete_record=false`, `finite_record=false` und
`suitable_for_runtime=false`.

## Negative Eingaben

Fehlt Case0/Test9, fehlt auch der Case0-Fit; Ergebnis bleibt 217 Wörter ohne
Payload. Ein duplizierter Test, vertauschte Profilwörter im Vorläufer und
ein geändertes Profilgrid wurden verworfen. Ein künstliches 70-Einträge-
Manifest, das Case0-Reports als andere Cases ausgibt, wurde beim ersten
falschen Case/Report/Checkpoint-Vergleich verworfen. Diese Prüfung bestätigt
die Eingangs-Gates; sie ersetzt keine echte spätere 70-Test-Montage.

## Ausdrücklich isolierte Vollserialisierung

Nur zur Prüfung der Zusammenführung wurden die 217 Quellwörter mit sieben
aus **nativ aufgenommenen** F/V-Paaren erneut gefitteten VolumeCases
ergänzt. Der isolierte 220-Wörter-Puffer ist 1760 Byte lang; sein
Profilbereich ist weiterhin bytegleich dem Grid. Header9–11 sind die
beobachteten negativen quiet NaNs. Die JSON-Wortdarstellung gibt für diese
Werte jeweils `value=null`, `classification="nan"` und
`binary64_bits="0xfff8000000000000"` aus. Es wurde daraus **keine**
Datei als vollständiger Source-Lookup erzeugt. Eine echte, sourceintegrierte
Case0..6-Testreihe muss den 70er-Gate noch passieren; die
Einpunktdiagnostik bleibt auch dann wegen der NaNs kein endlicher
Produktions-Lookup.
