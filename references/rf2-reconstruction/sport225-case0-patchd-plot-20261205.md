# Sport225 Case0: PatchD-Lastdichte als physischer Vergleich

Stand: 2026-12-05. Die reproduzierbare SVG-Grafik
`tyres/output/reconstruction/sport225-case0-patchd-source-native-v3-v2-20261205.svg`
stammt aus `tyres/tools/plot_sport225_patch_d_case0.py`. Das Tool prüft die
SHA-256-Bindung der korrigierten Source-D49×12×13f32 und des finalen nativen
Case0-Blocks vor dem Vergleich. Native-Werte werden nicht in die
Source-Produktion zurückgespeist.
Eine unveränderte, mit dem Repository gespeicherte Ausgabe liegt unter
[`docs/tyre/figures/sport225-case0-patchd-source-native.svg`](../../docs/tyre/figures/sport225-case0-patchd-source-native.svg).

Links sind die Profile der mittleren Umfangsspalte 6 an fünf
Lookup-Auslenkungen gezeigt: axiale TGM-Position am Laufstreifen in mm und
Lastdichte in kPa. Rechts zeigt die Fehlerkarte derselben Umfangsspalte alle
49 Profilknoten und zwölf Lookup-Auslenkungen. Der volle 49-Knoten-Querschnitt
läuft durch beide Seitenwände und ist axial nicht monoton; deshalb verwendet
die Fehlerkarte den Knotenindex. Die Lookup-Auslenkung ist `j × 3.1622026918`
mm, kein direkt gemessener Karkassenweg. Alle 13 D-Slots sind verschiedene
Umfangsorte derselben Lastdichte [Pa].

Der größte Fehler der mittleren Umfangsspalte beträgt 215.092 Pa. Über alle
7644 Werte beträgt er 577.141 Pa bei Profilknoten18, Lookup-Index0,
Umfangsort2. Das sind 0.0703 % des größten nativen D-Werts (821472.75 Pa).
Die TGM-Referenzfläche von Knoten18 ist 1.473843276555003e−4 m²;
577.141 Pa entsprechen darauf einer Lastskala von 0.0851 N. Dieser
Flächenwert ist eine Größenordnungseinordnung, nicht die Behauptung, dass
der geglättete Lookupwert selbst eine unmittelbar gemessene Knotenkraft ist.

## Negative Werte am ersten Lookup-Anker

Der größte Vergleichsfehler liegt bei Lookup-Index0. `qsa_patch_d_node`
setzt dort nach der Glättung `D0=min(D0,0)`; der Tabellenwert darf also
negativ sein. Er ist eine extrapolierte **Lastdichte-Koordinate** und keine
unmittelbare Zugkraft zwischen Straße und Reifen. Im gespeicherten nativen
Runtimepfad `0x140989870.c:853–912` wird die Tabelle erst zweidimensional
nach Umfangsort und Kontakttiefe interpoliert und halbiert. Danach werden
Normalgeschwindigkeitsdämpfung und Kontaktzustand berücksichtigt
(`:939–950`). Ein neuer Kontakt mit negativer resultierender Normallast
betritt den Borsten-Dispatch nicht (`:950`). Für einen bestehenden Kontakt
prüft der Pfad zusätzlich History gegen Normallast und setzt beim
Nichtbestehen die weitergereichte Last auf null (`:1025–1043`). Die
Source-Funktionen `runtime_contact_load.patch_half_load`,
`normal_contact_load` und `runtime_bristle_inputs.initial_history` bilden
diese Schritte nach. Die Aussage gilt für die belegten Branches; der
Tabelleneintrag allein ist kein vollständiger Nachweis für das Vorzeichen
jeder denkbaren späteren Weltkraft bei beliebigen TGM-Parametern.

Quellen: `tyres/reconstruction/qsa_patch_test_area.py`,
`tyres/reconstruction/qsa_patch_d.py`, die gehashte Source-Ausgabe
`sport225-case0-source-patch-rd-v3-20261205` und der gehashte finale
Native-Snapshot `sport225-final-idle-lookup-patch-20261205-run1`.
