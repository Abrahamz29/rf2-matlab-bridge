# Sport225 Case0: fortsetzbare Source-Kontaktserie

Stand: 2026-12-05, Zwischenstand nach Test5. Die Serie läuft weiter;
der vollständige Case0-Fit und die übrigen Fälle sind noch nicht abgeschlossen.

`tyres/tools/run_sport_patch_case0_fast_series.py` übernimmt den geprüften
Test2-Endzustand als Controller-/History-Vorgänger und löst Test3–9 jeweils
mit frischer Geometrie und Null-Dynamik. Nach einem 100-Schritte-Batch-Anker
folgen getrennte Fast-Checkpoints. Nur ein tatsächlich konvergierter
100er-Block darf den nächsten Test freigeben. Ein atomar ersetztes Journal
bindet die Übergaben und erlaubt den Neustart nach begrenzter Laufzeit.
Die Herkunft bleibt `source_native_seeded`: Das strukturelle Profil wurde
aus Source-Case0 berechnet; seine ursprünglichen Anfangscontrols haben
native Ahnen. Die neue reine SourceIdle-Linie wird hier nicht untergeschoben.

| Test | Konvergierter Schritt | Restfehler (N) |
| --- | ---: | ---: |
| 0 | 13700 | 0.0169666478015305 |
| 1 | 13400 | 0.01917151622288979 |
| 2 | 13500 | siehe gespeicherter Test2-Endbericht |
| 3 | 13700 | siehe Serienjournal/Endbericht |
| 4 | 14100 | 0.01657256614836514 |
| 5 | 14400 | 0.01711392614252358 |

Die Schwelle beträgt jeweils rund 0.01931125 N. Das Journal liegt unter
`tyres/output/reconstruction/sport225-patch-case0-auto-t3to9-20261205/`.
Jeder dort abgeschlossene Test besitzt einen separaten nativen
Endgeometrie-/Lastvergleich. Beispielsweise beträgt Test5s maximaler
Y-Knotenfehler 1.0974 µm und der maximale lokale Lastfehler 0.01956 N.
Native Endschrittzahlen sind in diesen älteren Rohpaketen nicht aufgezeichnet;
gleiche Solvertrajektorien werden daraus nicht behauptet.

`tyres/tools/build_sport225_case0_volume_manifest.py` inventarisiert nur
abgeschlossene Berichte und bindet Bericht- sowie Checkpoint-Hashes.
Root führte den nachgeschalteten `build_sport225_source_patch_volume.py`
mit fünf echten Samples unabhängig aus: kein vollständiger Zehnerfall,
keine erfundenen Koeffizienten, Header9–11 bleiben `null`. Die Berichte heißen
`sport225-case0-source-volume-input-root-partial5-20261205.json` und
`sport225-case0-source-volume-root-partial5-20261205.json`.

Die vorbereitete Fortsetzung für Cases1–6 wird in
`sport225-patch-cases1to6-source-preparation-20261205.md` getrennt behandelt.
Sie darf erst mit dem tatsächlichen Case0/Test9-Endcheckpoint beginnen.
Das optionale residente Arraybackend und sein separater Vergleich stehen in
`sport225-patch-fast-v2-resident-arrays-20261205.md`; die aktive Serie benutzt
bis zu einer ausdrücklichen Migration weiterhin den bisherigen Fast-Backend.
