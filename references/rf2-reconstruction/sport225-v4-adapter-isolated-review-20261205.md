# Sport225 Patch V4: isolierte Adapterprüfung

Stand: 05.12.2026. Nur lokale Quelladapter und eigene DLLs; kein nativer
Prozess, keine laufende Patch-Serie verändert. Automatisch lesbarer Bericht:
`tyres/output/reconstruction/sport225-v4-isolated-gate-review-20261205/review.json`.

## Ergebnis

- `prepare_sport_patch_next_block_v4.py` und
  `run_sport_patch_cases7_10_block_v4_series.py` lehnten den echten,
  abgeschlossenen V3-Vorgänger Case1/Test1 als Start von Case7/Test0 ab.
  Es wurden dabei keine Entry- oder Serienordner erzeugt. Der echte
  Case6/Test9-Vorgänger stand zum Prüfzeitpunkt noch nicht bereit.
- Ein **ausdrücklich synthetischer, nicht autoritativer** Case7/Test0-Entry
  verwendete Sport225-TGM und das Quellprofilgrid, aber die Controls und
  History des echten Case1/Test1. Dieser Entry dient nur zum Testen des
  V4-Backends und darf niemals als Kontaktserien-Seed verwendet werden.
  Die v2-Setup-Funktion ergab dafür die feste Patchkraft `(-2500, 0) N`.
- `solve_patch_contact_fast_block_v4_bounded.py` erreichte von diesem Entry
  Schritt 1, speicherte den Checkpoint, lud ihn mit vollständigem
  Provenienzabgleich wieder (11956 Kontaktskalare, Step-Counter 0) und
  setzte bis Schritt 2 fort. Der Report kennzeichnet `source_only=false`.
  Dies ist ein Checkpoint-Roundtrip, keine Gleichgewichts- oder Native-Parität.
- Abgewiesen wurden falscher Case, falscher Ebenenoffset, geänderte
  Controls/History, geänderter Vorgänger-Reporthash, fehlende
  Herkunftsangabe, Case6 am V4-Solver und fremde Checkpoint-Provenienz.

Der Entry-Manifestinhalt ist nicht kryptografisch signiert. Ein absichtlich
manipulierter `grid_origin="source"`-Wert kann bei sonst passenden
Dateihashes eine falsche semantische Herkunft behaupten. Die reale
Herkunft ist deshalb über den **producergeprüften echten Handoff** und
dessen Vorgänger-Checkpoint zu auditieren; dieser synthetische Review-Entry
ist gerade kein solcher Beleg. Die Adapter-Guardrails wurden nicht geändert.

## Faktenprüfung der HTML-Erklärung

`docs/tyre/rf2_model_explained.html` stimmt in den hier geprüften Punkten
mit [Matrixpipeline](../../docs/tyre/rf2_matrix_pipeline.md),
[physikalischer Modellkarte](../../docs/tyre/rf2_physical_model_map.md) und
[R1-Szenenprüfung](r1-deflection-nominal-radius-slip-20261205.md) überein:
Sport225 ist das Offline-Strukturbeispiel, R1 das Runtime-Beispiel; die fünf
Strukturzustände ergeben eine 6×6-Compliance; LookupV2 besitzt P/T/ω²,
keine Schlupfachse; 45 mm Deflection setzt bei 0,325 m Nennradius die
Nabenhöhe auf 0,280 m; UI-25 % bei 20 m/s setzt die nominale
Umfangsgeschwindigkeit auf 25 m/s und ω auf etwa 76,923 rad/s. Die
HTML-Erklärung bezeichnet weder 45 mm als tatsächliche Kompression noch
UI-25 % als lokalen Kontaktschlupf.
