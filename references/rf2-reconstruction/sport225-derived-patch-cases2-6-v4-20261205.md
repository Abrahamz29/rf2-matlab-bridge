# Abgeleitete Sport225-Patchfälle 2–6

Stand: 2026-12-05. Das fail-closed-Zertifikat
`sport225-patch-singleton-equivalence-v1-complete-v2-20261205.json`
bindet 20 echte Case0/1-Quelltests, jeden Case1-Handoff, die identischen
Case1/2-Test0-Eintritte bis auf den absoluten Counter sowie einen echten
Case2/Test0-Endvergleich. Es belegt für die Einpunktachsen eine
deterministisch gleiche physische Case1–6-Trajektorie mit jeweils um
146000 verschobenem uint32-History-Counter. Am Ende Case6/Test9 lautet
der abgeleitete Counter 1145700.

`tyres/tools/build_sport225_derived_patch_cases_v4.py` ruft
`validate_certificate` erneut auf und schreibt für Cases2–6 je einen
eigenen R16- und D49×12×13f32-Block sowie Herkunftsbericht in
`sport225-derived-patch-cases2to6-v4-v2-20261205`. Die Daten sind
physische **Ableitungen** aus dem echten Case1-Source-Resultat, keine
umbenannten Solver-Checkpoints: zehn tatsächliche repräsentative
Case1-Tests, null neue Integrationen und null neue Native-Validierungen.
Der Case1-Volumenfit ist mitgeführt. Alle Berichte nennen
`origin=deterministic_equivalence` und den Zertifikat-SHA-256.

Der getrennte nachgelagerte Native-Vergleich
`sport225-derived-patch-cases2to6-v4-v2-oracle-gated-20261205.json` prüft alle
fünf finalen gehashten nativen R/D-Blöcke: jeder Fall hat 8/16
bitweise exakte R-Doubles, 25/7644 bitweise exakte D-float32-Werte,
maximal 577.109375 Pa D-Abweichung. Das entspricht dem Case1-Fehlerbild;
der Native-Vergleich wurde nicht zum Erzeugen der Source-Blöcke benutzt.

Die Herkunft bleibt `source_native_seeded` für Strukturprofil und
Controller-Anfänge. Das Zertifikat ersetzt keine unabhängige
Quellintegration für Cases2–6 und behauptet sie ausdrücklich nicht.
