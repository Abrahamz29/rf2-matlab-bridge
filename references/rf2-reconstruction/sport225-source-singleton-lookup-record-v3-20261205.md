# Sport225: vollständiger diagnostischer Source-Lookup

Stand: 05.12.2026. Die Datei
`tyres/output/reconstruction/sport225-source-lookup-singleton-v3-cert-v2-20261205/lookup-record220.f64le`
enthält alle 220 binary64-Werte (1760 Byte), SHA-256
`a726ec21af9ff94fc59c642a70842525671594e51643803d221c33a3c45d61b7`.
Der Producer liest kein natives Orakel. Der Record ist wegen der drei
NaNs ausdrücklich **kein endlicher Produktions-Lookup**.

## Eingänge und Ableitungsgrenze

- 217 Werte stammen unverändert aus dem konvergierten Source-Case0 und
  der vollständigen Source-Compliance-/Inversmatrix. Der 196-Wörter-
  Profilteil ist bytegleich dem Source-Profilgrid der Kontaktversuche.
- Cases0 und 1 liefern zwanzig tatsächlich integrierte und erneut anhand
  ihrer Checkpoints geprüfte Kontaktlasttests. Eine zusätzliche echte
  Case2/Test0-Integration bestätigt die physische Gleichheit zu Case1/Test0.
- Die Cases2–6 werden aus dem geprüften Case1-Zyklus deterministisch
  abgeleitet. Sie werden weder als fünf neue Integrationsserien noch als
  neue native Validierungen ausgegeben. Einpunktachsen, alle übrigen
  Eintrittsfelder und die Modulo-4-Abtastphase sind gleich; der absolute
  Historycounter wird korrekt fortgetragen.
- Das gehärtete Zertifikat
  `sport225-patch-singleton-equivalence-v1-complete-v2-20261205.json`
  bindet jede echte Übergabe direkt an Vorgängerreport, Checkpoint,
  vollständige History und Ramp/Damping. Nach Case6/Test9 lautet der
  abgeleitete globale Counter 1.145.700. Es existiert kein erfundener
  Case6-Solvercheckpoint.

Aus den sieben so begründeten Volumenkoeffizientensätzen erzeugt die
additive IEEE-Mischung Header9–11. Alle drei haben die Bits
`0xfff8000000000000` und werden im JSON als `null` mit Klassifikation und
Bitmuster beschrieben. Die übrigen Werte bleiben endlich. Die ursprüngliche
native Anfangsprovenienz der Struktur-/Controllerlinie bleibt erhalten;
der Bericht setzt `source_only_ancestry=false` und
`suitable_for_runtime=false`.

## Reproduktion und unabhängige Gegenprüfung

```powershell
python -B tyres/tools/build_sport225_source_lookup_singleton_v3.py --certificate tyres/output/reconstruction/sport225-patch-singleton-equivalence-v1-complete-v2-20261205.json --out tyres/output/reconstruction/sport225-source-lookup-singleton-v3-fresh
python -B tyres/tools/compare_sport225_source_lookup_final.py --source tyres/output/reconstruction/sport225-source-lookup-singleton-v3-fresh --out tyres/output/reconstruction/sport225-source-lookup-singleton-v3-fresh-oracle.json
```

Ausgabepfade müssen frisch sein. Der Orakelvergleich findet erst nach
der Source-Produktion statt und prüft die final gesicherten nativen Bytes.
12/220 Wörter sind bitgleich: 3/3 Volumen-NaNs, 8/12 Inverswerte und
1/196 Profilwerte. Die kleinen endlichen Abweichungen der übrigen Wörter
stehen einzeln im Bericht; unterschiedliche Einheiten werden nicht zu
einem gemeinsamen absoluten Fehler zusammengezogen.

Root hat den vollständigen Eingangsvergleich der vorbereiteten Cases1–6
für Test0 und Test9 unabhängig wiederholt; der gesamte Auditbericht ist
identisch. Die Erzeugung mit gehärtetem Zertifikat hat denselben
220-Wörter-Puffer wie die Vorversion; alle 81 geladenen Source-Digests
stimmen. Ein unabhängiger Agent wiederholte den finalen gehärteten Lauf:
Record und vollständiger Bericht sind ebenfalls bytegleich. Frühere
Zertifikate und Ausgaben bleiben als Vorversionen erhalten.

Lokale Belege: [Zyklus-/Counterbeweis](sport225-patch-cases1-6-counter-equivalence-20261205.md),
[vollständige vorbereitete Eingänge](sport225-patch-singleton-prepared-equivalence-20261205.md),
[IEEE-Grenze](sport225-volume-ieee-v2-20261205.md),
[Source-Assembler](../../tyres/tools/build_sport225_source_lookup_singleton_v3.py),
[nachgelagerter Vergleich](../../tyres/tools/compare_sport225_source_lookup_final.py).
