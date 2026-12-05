# Sport225: tatsächliche 110er-Linie und Diagnoseexport

Stand: 05.12.2026. Lokale Primärbelege; keine neuen externen Quellen.
Die Serie ist vollständig integriert und ihr Manifest unabhängig geprüft.
Der endgültige Lookup und das tatsächliche Diagnosebundle sind erzeugt;
der MATLAB-Verbrauch und der separate native Gesamtvergleich sind bestanden.
Die Herkunfts- und Gültigkeitsgrenzen des Einpunktfalls bleiben erhalten.

## Fest gebundene Eingaben

- Full110: `tyres/output/reconstruction/sport225-patch-warm-all-actual-v8-manifest-full110-20261205.json`,
  SHA `dee9a6e33eb4c93d8f5f5926d81492db1c69056169f1bac6ad806a2ac476316e`.
  Genau elf vollständige Zehnergruppen, keine abgeleiteten Fälle.
- Tatsächliches Lookup-Subset70: `tyres/output/reconstruction/sport225-patch-warm-all-actual-v8-lookup-subset70-from-full110-20261205.json`,
  SHA `17461ae5facc00d7bab75a459b14e7284261759adf510d2cdc516c33a6df6456`.
  Es enthält Cases0–6 und bindet den Full110-Parent. Das frühere Subset mit
  einem 70er-Parent wird für den Abschluss nicht verwendet.
- Exportspezifikation: `tyres/output/reconstruction/sport225-source-actual110-export-input-20261205.json`,
  SHA `d5135bad7306a43add7bded4d30d8c5154dfd3cf0f70c2099a5d2942c23c2ab9`.
  Sie bindet die TGM, das Full110-Manifest, den endgültigen Lookup-Bericht
  und alle elf tatsächlichen R/D-Wrapper jeweils mit Pfad und SHA.

## Eigener endgültiger Lookup

`tyres/tools/build_sport225_source_lookup_actual_v5.py` wurde erfolgreich
mit dem echten Subset70 ausgeführt. Er benutzt die unveränderte V2-Mathematik
und verlangt zusätzlich den vollständigen 110er-Parent.

Ausgabeordner: `tyres/output/reconstruction/sport225-source-actual110-lookup-v5-20261205`.
Bericht-SHA: `e0f1f582553c04594779fbcaa363536d5b92f7acc96a27d5252b2b99ed5fd0f2`.
Der Puffer `lookup-record220.f64le` hat 220 binary64-Wörter, 1.760 Bytes und
SHA `a726ec21af9ff94fc59c642a70842525671594e51643803d221c33a3c45d61b7`.
Nur Header9–11 tragen die nativen Singleton-NaN-Bits `0xfff8000000000000`.
Damit bleibt er diagnostisch und ungeeignet als endlicher Runtime-Lookup.

Die Wortbytes stimmen mit dem früheren diagnostischen Kandidaten überein;
der neue Bericht entsteht jedoch aus den siebzig tatsächlichen Fits und
dem tatsächlichen 110er-Nachweis. Es wurden keine abgeleiteten Fälle als
Integrationen gezählt und keine nativen Ergebniswerte eingesetzt.
Die ältere native Anfangsherkunft von Grid und Reglern bleibt deklariert
(`source_only_ancestry=false`).

## Unabhängige R/D- und Versionsprüfung

Die elf Fälle ergeben zusammen R88/176 und D84.077/84.084 bitgleiche Wörter;
die sieben D-Abweichungen betragen höchstens 0,015625 Pa. Einzelbelege stehen
im [tatsächlichen V8-Handoff](sport225-patch-all-actual-v8-handoff-20261205.md).
Die gehashte Übersicht ist
`tyres/output/reconstruction/sport225-patch-all-actual-v8-rd-oracle-summary-20261205.json`,
SHA `b77524fd28b53bfddeb6a7aded2dcd0dc744bb628357a9df373128df37ae542f`.

Root hat außerdem die CRT-Binäridentität sämtlicher elf Source-R/D-Berichte
gegen die native Endaufnahme geprüft. Alle identifizieren
`0a4ef600332836a269c0ccdb2a293f018bc3d9ed3d3e48ac07584edb4e938460`.
Diese Versionsprüfung erfolgte nach der R/D-Produktion; sie speiste keine
nativen Koeffizienten in die Quellrechnung zurück.

## Vollständiger Indexzeuge vor dem Join

`tyres/output/reconstruction/sport225-source-actual110-index-witness-20261205.json`
hat SHA `7b04736d467e1764f3b6ca5b5ebcf9eb6dae3b94e3d432df8d853d10bddbbbee`.
Der Producer endete erfolgreich vor dem Start des Actual110-Exporters.
`full_actual_110_proof=true` bindet alle elf tatsächlichen Fälle, den
Full110-Manifest-SHA und die endgültige Exportspezifikation. Die 44 R- und
44 D-Probewörter stammen aus den einzelnen Case-Dateien und sind endlich,
nichtnullig und an explizite Indizes gebunden. Sie wurden vor dem Join
unabhängig gelesen; die spätere MATLAB-Prüfung muss ihre Wortbits erhalten.

## Tatsächlicher Diagnoseexport

`tyres/tools/export_sport225_actual_diagnostic_bundle.py` endete erfolgreich.
Das Bundle liegt in
`tyres/output/reconstruction/sport225-source-actual110-diagnostic-bundle-20261205`.
Sein Manifest hat SHA
`94743433c425f649cd8bd9eec18994547d1174202669801ef5d4339c9f68a276`.
Es erklärt `fixture_only=false`, `all_110_actual_tests_complete=true`,
`diagnostic_only=true` und `suitable_for_runtime=false`.

| Datei | Bytes | SHA-256 |
|---|---:|---|
| `lookup.f64le` | 1.760 | `a726ec21af9ff94fc59c642a70842525671594e51643803d221c33a3c45d61b7` |
| `patch-r11x16.f64le` | 1.408 | `c456dd77a0758b31172dc5fc967c829eed7d96a5659914ed1155cd3e06c25af6` |
| `patch-d11x49x12x13.f32le` | 336.336 | `cabc95973ccd41a0ffcce1ee80e236c4694f1558b70034b92d2e44489a453270` |
| `Sport225_SourceSingleton_DIAGNOSTIC.tgm` | 491.019 | `26372fefc0d3da815a3924dc3332e932560f1888e7618aa0e8e19fcc4d4d5bc8` |

## Tatsächlicher MATLAB-Verbrauch

MATLAB R2025b hat das tatsächliche Bundle mit den vorhandenen Reader- und
Smoke-Funktionen sowie dem neuen Indexprüfer gelesen. Formen sind
Lookup1×220, R11×16 und D11×49×12×13. Der MAT-v7-Roundtrip erhält sämtliche
Wortbits einschließlich der drei Lookup-NaNs; alle 44 R- und 44 D-Probewörter
stimmen an ihren unabhängigen Einzeldatei-Indizes exakt.

Bericht: `tyres/output/reconstruction/sport225-actual110-matlab-review-20261205.json`,
SHA `54b14a131329b8c892a6a85d76e3db54641a2c630a9d885b890d0f57ea82c5f2`.
Das separate Provenienzprotokoll
`tyres/output/reconstruction/sport225-actual110-matlab-review-provenance-20261205.json`
hat SHA `12d684cf49cfd5e7b29d94b6c4c4be3b6aad23698960cad0a71e49ccd2d67db1`
und bindet Bundle, Spec, Witness, MATLAB-Bericht und geladene M-Dateien.
Ein erster Launcher mit Bindestrichen im Skriptnamen wurde vor der
Ausführung abgewiesen. Die Umbenennung zu einem gültigen MATLAB-Bezeichner
behob den Startfehler; Daten und Prüffunktionen wurden nicht angepasst.

## Separater nativer Gesamtvergleich

`tyres/tools/compare_sport225_source_bundle_native.py` endete erfolgreich.
Der Bericht
`tyres/output/reconstruction/sport225-actual110-bundle-vs-native-20261205.json`
hat SHA `a9ced5ca0d6ab0bc705bf912e5781471a40d48a4c4821c54e1421be418d16c49`.
Ein unabhängiger TGM-Leser bestätigt den exakten Lookup-Payload-Roundtrip,
die Lookup-CRC und alle elf Patch-CRCs gegen die exportierten Roharrays.
Das native Orakel wird erst nach der Source-Provenienzprüfung gelesen.

| Lookup-Gruppe | Wortgleich | Größte endliche absolute Zahlendifferenz |
|---|---:|---:|
| Header0–8 | 0/9 | 1,4652723479002816e−12 |
| Volumenheader9–11 | 3/3 | Drei identische negative Quiet-NaN-Wortmuster |
| Inverse Header12–23 | 8/12 | 8,298666216433048e−7 |
| Profil24–219 | 1/196 | 2,656347364293765e−12 |

Die Differenzzahlen gelten jeweils in der Einheit des betreffenden Felds;
es gibt keine gemeinsame Einheit für sämtliche Header- oder Profilwerte.
Insgesamt sind 12/220 Lookup-Wörter bitgleich. Die endlichen Abweichungen
stammen aus der bereits getrennt quantifizierten Struktur-/Matrixlinie;
die geringe Bitgleichheitsquote bedeutet keinen entsprechend großen
physikalischen Fehler. R88/176 und D84.077/84.084 Wörter sind bitgleich,
bei höchstens 0,015625 Pa D-Abweichung. Es wurde keine neue ULP-Suche und
keine nachträgliche Anpassung an native Endwerte vorgenommen.

## Abschlussgrenzen

Diese tatsächlichen Export-, Container-, Native- und MATLAB-Abnahmen
erfüllen den diagnostischen Datenpfad des Originalplans. Das synthetische
Transportfixture wird dafür nicht als physikalischer Nachweis verwendet.
Die drei Singleton-NaNs, ältere native Anfangsahnen, die getrennte R1-
Runtime-Linie und fehlende allgemeine Messdatenvalidierung bleiben Grenzen.
Der [Originalplan-Audit](rf2-final-plan-evidence-audit-20261205.md) ordnet
diesen Befund den expliziten Anforderungen zu. Der geprüfte Git-Meilenstein
`bf1b5578d319506b54d1525febf6337f31112113` wurde erfolgreich nach `origin/rmod-k`
gepusht und ist damit auch operativ bestätigt.
