# Sport225: unabhängige Prüfung des zertifizierten Einpunkt-Lookups

Stand: 05.12.2026. Geprüft wurden
[`build_sport225_source_lookup_singleton_v3.py`](../../tyres/tools/build_sport225_source_lookup_singleton_v3.py)
und
[`compare_sport225_source_lookup_final.py`](../../tyres/tools/compare_sport225_source_lookup_final.py).
Es gab keine neue native Aufnahme oder zusätzliche Kontaktintegration.

**Finaler Zertifikatsstand:** Die zuerst geprüfte Datei
`sport225-patch-singleton-equivalence-v1-complete-20261205.json` und die
daraus erzeugten Root-/Review-Records sind Vorversionen. Der
Zertifikatsproducer bindet inzwischen mit `_check_handoff` die komplette
AdaptiveHistory, Ramp/Damping sowie Vorgänger-Report und
Checkpoint-Manifest für Case0/Test9→Case1/Test0, jeden internen
Case1-Testübergang und Case1/Test9→Case2/Test0. Der gültige Abschluss ist
`sport225-patch-singleton-equivalence-v1-complete-v2-20261205.json`.

## Frischer Source-Lauf

Das aktuelle V2-Zertifikat wurde aus seinen unveränderten Quellreporten und
Checkpoints neu validiert. Der unabhängige Ausgabepfad
`tyres/output/reconstruction/sport225-source-lookup-singleton-v3-cert-v2-independent-20261205`
enthält einen 220-Wörter-/1760-Byte-Record und den Report. **Beide Dateien
sind bytegleich** zum Root-V2-Lauf
`sport225-source-lookup-singleton-v3-cert-v2-20261205`.
Der Record-SHA-256 ist `a726ec21af9ff94fc59c642a70842525671594e51643803d221c33a3c45d61b7`,
auch identisch mit der Vorversion. Die Reportdatei unterscheidet sich von
der Vorversion durch die neue Zertifikats-/Producer-Provenienz und ist
unter V2 bytegleich zwischen Root und unabhängigem Lauf.

Die Herkunft bleibt sichtbar: 20 echt integrierte Kontaktprüfungen in
Case0 und Case1, danach Cases2–6 als jeweils
`deterministic_equivalence` mit `representative_case=1`.
`source_only_ancestry=false` hält die native Seed-Ahnenlinie fest;
`no_new_solver_checkpoints=true` verhindert eine Darstellung der fünf
Ableitungen als neue Integrationen. Die Profilwörter bleiben an das
Quell-Strukturgrid gebunden. Wörter 9–11 sind im JSON `null` mit
`classification="nan"` und je den Rohbits `0xfff8000000000000`.
Der Datensatz ist als `complete_diagnostic_record=true`, aber
`finite_record=false` und `suitable_for_runtime=false` gekennzeichnet.

Die nachgelagerte Native-Orakelprüfung am frischen V2-Record ergibt wie
beim ersten Lauf **12/220** bitgleiche Wörter: Header0–8 **0/9**,
Volumenheader9–11 **3/3**, inverse Strukturheader12–23 **8/12**,
Profil24–219 **1/196**. Diese Zahlen sind kein Urteil über die
physikalische Größe der endlichen Abweichungen; die Orakelprüfung
vergleicht Rohwörter.

## Negative Gates

Im separaten Prüfbericht
`tyres/output/reconstruction/sport225-source-lookup-singleton-v3-independent-negative-20261205/review.json`
wurden sieben ungültige Fälle abgewiesen: `certified=false`, falsches
Äquivalenzlabel (jeweils schon bei der echten Zertifikatsrekonstruktion),
die entsprechenden lokalen Builder-Gates mit gezielt injiziertem
In-Memory-Prüfobjekt, falsches R1-TGM und verändertes Profilgrid.
Die In-Memory-Injektion testet ausschließlich die zweite Guard-Schicht;
sie wurde nicht als gültiges Zertifikat gespeichert. Die
Profil-/TGM-Gates vergleichen mit dem zertifizierten Modellhash.
Diese Negativprüfung stammt aus dem Vorversions-Review. Der V2-Producer
wurde zusätzlich durch die erfolgreiche erneute Zertifikatsrekonstruktion
und den frischen Lookup-Lauf geprüft; die alte Prüfdatei wurde nicht
umetikettiert.

Der Comparator prüft die Source-Record-SHA und das native
Snapshot-Manifest, rechnet aber nicht selbst noch einmal alle 20
Kontaktprüfungen; das ist Aufgabe von Zertifikat und Producer.
