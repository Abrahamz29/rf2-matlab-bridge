# Sport225 Patch Case7: additive 60k-Fortsetzung ab echter 30k-Grenze

Stand: 05.12.2026. Der unveränderte V5-Lauf Case7/Test0 endet bei
Schritt 30.000 mit `complete=false`, Restfehler
`0.022295987120185323 N` über der Schwelle
`0.019311250722447982 N`. Sein Report und Checkpoint bleiben erhalten.

## Warum die unveränderte C4-DLL weiterverwendbar ist

[`rf2_qsa_fast_block_v4.c`](../../tyres/tools/native/rf2_qsa_fast_block_v4.c)
bindet nur den unveränderten C3-Block ein. In
[`rf2_qsa_fast_block_v3.c`](../../tyres/tools/native/rf2_qsa_fast_block_v3.c)
wird `start_steps` ausschließlich für den 30k-Eintrittsguard, den lokalen
Zähler `steps++`, die `steps%100`-Konvergenz-/Gettergrenze und den
Rückgabezähler benutzt. Die physische Rotation erhält den separaten
`initial_step_counter` (Refresh bei `&31`), die adaptive Abtastung den
separaten `history_counter` (`&3`). Die neue
[`V6-Hülle`](../../tyres/reconstruction/qsa_fast_patch_block_v6.py)
übergibt deshalb `global_steps%100` als lokalen C-Start und rechnet den
zurückgegebenen Schrittzähler wieder auf global um. Pro C-Aufruf bleiben
höchstens 100 Schritte; der Python-Eintritt begrenzt global auf 60.000.
Damit bleiben Körperkraft, Relaxation, Feedback, Getter und deren Reihenfolge
in **derselben** bestehenden DLL. Es wurde keine C-Quelle geändert und
keine DLL neu gebaut.

## Provenienz und Migration

[`migrate_patch_contact_v5_to_v6.py`](../../tyres/tools/migrate_patch_contact_v5_to_v6.py)
lädt den echten V5-Report/Checkpoint mit alter V5-Provenienz und erzeugt
einen neuen V6-Checkpoint. Das Migrationsmanifest bindet Parent-Report-
und Parent-Checkpoint-Manifest-SHA sowie V5-Provenienz; V6 bindet zusätzlich
eigene Sourcehashes, Migration und unveränderte DLL/Buildhashes. Die neue
[`Checkpoint-API`](../../tyres/tools/patch_contact_checkpoint_v6.py)
erlaubt bis 60k, während der alte 30k-Checkpointer unverändert bleibt.
Migration führt **null** Integrationsschritte und **null** Getter aus.
Vollständiger Zustand einschließlich aller Bulk-Rotationen, Kontaktvektor,
adaptive History und Schrittzahl sind bei 30k vor/nach Migration binär
gleich. Der V5-Reportfehler stammt von **vor** den zwei abschließenden
Gettern, die Checkpointkräfte von **danach**; eine künstliche
Metrikgleichheit aus dem gespeicherten Zustand wird daher nicht verlangt.

Die V6-Solverdatei
[`solve_patch_contact_fast_block_v6_bounded.py`](../../tyres/tools/solve_patch_contact_fast_block_v6_bounded.py)
führt den migrierten Test fort; neue Tests starten aus echten
konvergierten V6-Vorgängern bei Schritt null. Root hat den tatsächlichen
Übergang Case7/Test0→Test1 und einen frischen ersten V6-Schritt geprüft.
Die native-seeded Grid-/Controller-Herkunft bleibt ausdrücklich erhalten.

## Unabhängige numerische Prüfung

Der reproduzierbare
[`Boundary-Verifier`](../../tyres/tools/verify_sport225_patch_v6_boundary.py)
startet am echten migrierten 30k-Zustand und vergleicht V6 mit dem
separaten **Schritt-für-Schritt-FastQsaBackend**. Bei global 30032, 30033,
30050, 30100, 30150 und 30200 stimmen vollständiger Zustand,
Kontaktvektor und adaptive History jeweils als rekursive binary64-Digests
exakt überein. Ein einzelner ungerader C-Aufruf 30050→30150 kreuzt die
30100-Grenze, führt dort zwei Getter aus und ist ebenfalls in allen drei
Zustandsgruppen exakt. Bericht:
`tyres/output/reconstruction/sport225-patch-v6-boundary-fast-verify-20261205.json`.

Die echte neue Checkpointfolge 30000→30100→30200 wurde zusätzlich geladen;
der 30200-Zustand stimmt in Zustand, Kontakt und History exakt mit dem
direkten Verifier-Pfad überein. Drei Negativfälle (falscher Parent-SHA,
falsche Parent-Schrittzahl, falscher Case) wurden vor V6-Provenienzannahme
abgewiesen; Bericht
`tyres/output/reconstruction/sport225-patch-v6-negative-gates-20261205/review.json`.

Root wiederholte den kompletten Grenzverifier unabhängig; der Bericht ist
bytegleich. Eine eigene frische Migration führt weiterhin null Schritte
und null Getter aus. Die danach ausgeführte Fortsetzung konvergiert bei
**30800** Schritten mit `0.01904974728008343 N` unter der unveränderten
Schwelle `0.019311250722447982 N`. `source_sample` reproduziert diese
Metrik direkt aus dem gespeicherten Zustand.

Im getrennten finalen Native-Orakel beträgt die summierte Kontaktlast
`412.53831409147773 N`, aus dem Source-Abschluss entstehen
`412.5383141011543 N` (Differenz `9.67657e-9 N`). Das Gasvolumen weicht
um `-9.71445e-17 m³` ab. Der Vergleich benutzt den gehashten nativen
115-Test-Headerblock erst nach der Source-Rechnung; er ist keine native
Eingabe. Bericht:
`tyres/output/reconstruction/sport225-case7-test0-source-native-fv-root-recomputed-20261205.json`.

Die autoritative V6-Serie in
`tyres/output/reconstruction/sport225-patch-cases7to10-block-v6-20261205`
wiederholt denselben 800-Schritt-Abschluss mit identischen dekomprimierten
State-/Control-Bytes, vollständiger Provenienz und Reportmetrik. Anschließend
startet Test1 aus dem echten konvergierten Vorgänger. Die übrigen
Case7–10-Abschlüsse bleiben ausstehend; der erste Erfolg beweist keine
vollständige Serie. Bei 60k ohne Abschluss muss erneut entschieden werden.
