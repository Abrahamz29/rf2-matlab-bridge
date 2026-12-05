# Sport225: zertifizierter Übergang zu Patch Case 7

Stand 2026-12-05. Das gehärtete Zertifikat
`tyres/output/reconstruction/sport225-patch-singleton-equivalence-v1-complete-v2-20261205.json`
hat SHA-256 `67f01cd0ae39d4835f2ba3254a3ff52ea55c8b97b5b1de81a19e83839ae2e539`.
Es bindet echte Source-Tests Case0/1, den tatsächlichen Case2/Test0-
Eintritt und Abschluss, den Singleton-Strukturgrid, R/D- und Volumenwerte
sowie die relevanten C-/Source-Hashes. Cases2–6 sind daraus als
deterministisch äquivalent **zertifiziert**, nicht fünf zusätzlich
integrierte oder native validierte Kontaktserien. Der Ursprung bleibt
`source_native_seeded`.

Die echte Case1-Zykluslänge beträgt `146000` Schritte. Case1/Test0 und
Case2/Test0 haben byteidentische Eintritts-Controls; die History stimmt
bis auf den absoluten Counter `269700` gegenüber `415700` überein,
bei gleicher Viererphase. Die tatsächlich integrierten Test0-Endzustände
haben dieselben numerischen State- und Control-Felder; nur administrativer
Settings-Hash und absoluter Counter unterscheiden sich. Der zertifizierte
Counter nach Case6/Test9 lautet `1145700`.

`prepare_sport_patch_certified_case7_entry_v5.py` validiert das Zertifikat
vollständig und lädt den **echten** konvergierten Case1/Test9-Checkpoint
mit seiner Batch/Fast/Block-V3-Provenienz. Es trägt nur den zertifizierten
Counter fort und erzeugt einen frischen Case7/Test0-Zustand aus TGM/Profil:
Nullgeschwindigkeit/-kraft, feste X-Last `−2500 N`, Breite `−1` vor
Feedback, Ramp `1`, Damping `0.9993608774366577`. Der geprüfte Entry
`tyres/output/reconstruction/sport225-patch-case7-certified-v5-entry-reviewed-20261205`
hat Manifest-SHA-256
`f4762cc415a20429b5196b65220ee0ba86607fb891f15ebc5f93084045b83217`.
Es gibt keinen erfundenen Case6-Report oder -Checkpoint.

Die getrennten V5-Solver-/Handoff-/Seriendateien verwenden den bestehenden
C4-Physikkern ohne Änderung. Der Solver bindet Zertifikat, aktuelle
Certifier-/Abhängigkeits-/DLL-Hashes, TGM/Grid, Entry und Checkpoint-
Provenienz. Volle Zertifikatsrekonstruktion geschieht beim ersten Entry
und beim Serienstart/Resume, nicht pro 100er-Block.

Ein isolierter Case7/Test0-Smoke aus dem geprüften Entry ergab nach Schritt1
Breite `−2`, Patchkraft `(-2500,0) N` und adaptiven Counter `1145701`.
Direkt bis Schritt2 und Split-Resume `1→2` lieferten dieselben
dekomprimierten State-JSON-Bytes, dieselben Control-Bytes und dieselbe
Provenienz. Zwei Negativgates verwarfen einen manipulierten
Case6-Endcounter und einen manipulierten Zertifikats-SHA. Komprimierte
gzip-Dateibytes sind wegen Metadaten kein Paritätsmaß.
Der V5-Nachfolgehandoff verwarf außerdem den unvollständigen
Schritt-2-Smoke als Vorgänger.

Root hat den Entry unabhängig neu erzeugt: Controls, History und Manifest
sind bytegleich. Ein frischer Zwei-Schritt-Lauf mit eingefrorenem Solver
liefert identische dekomprimierte State- und Control-Bytes sowie dieselbe
vollständige Provenienz. Der komprimierte State-SHA kann wegen des
gzip-Zeitstempels zwischen getrennten Läufen abweichen; dies ist keine
physische Zustandsabweichung.

Nach dieser Prüfung wurde die autoritative Serie in
`tyres/output/reconstruction/sport225-patch-cases7to10-block-v5-20261205`
gestartet. Der erste Case7/Test0-Abschnitt erreicht 2000 Schritte und
4.07625333108 N Restkraft; dies ist noch kein konvergierter Testabschluss.
Nur echte Abschlüsse dürfen in die R/D-Produktion eingehen. Frühere V5-Probeoutputs mit dem
Vorzertifikat `...complete-20261205.json` bleiben isolierte, nicht
autoritative Implementierungsprüfungen.

Die V5-Serie erreichte für Case7/Test0 die feste Ressourcengrenze
`30000` Schritte mit `0.022295987120185323 N` Restkraft gegenüber
`0.019311250722447982 N` Schwelle. Der Test ist **nicht konvergiert**.
Report und `case7-test0-v5-seg15.checkpoint` bleiben als unveränderte,
hashgebundene offene Migrationsgrenze erhalten; kein späterer Test wurde
gestartet. Die Restkraft sank zwischen 20000 und 30000 Schritten von
`0.137124` auf `0.022296 N`. Eine getrennte V6-Fortsetzung wird aus
diesem Zustand aufgebaut; der V5-Kern und sein 30000er-Limit bleiben
eingefroren.
