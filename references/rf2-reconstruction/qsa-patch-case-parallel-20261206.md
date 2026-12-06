# Unabhängige Patchfall-Rechnung für einen einzelnen Reifen

Beim ersten Einstich eines Patchfalls entsteht die Geometrie aus der
berechneten Struktur und der neuen Lastvorgabe. Die reguläre Folge
übernimmt trotzdem Rampenwert, Dämpfung und adaptive Historie vom letzten
Einstich des vorherigen Falls. Ein separater Versuch prüfte, wann sich
dieser Übertrag tatsächlich auf die weiter integrierte Kinematik
auswirkt. [Reguläre Zulassung und Zustandsübergabe](../../tyres/tools/tyre_build_grid_patch_resident.py)

## Gleichheit der unabhängigen Rechenläufe

Für alle zehn Übergänge zwischen Patchfällen des kalten Sport225-Laufs
wurde derselbe neue Fall zweimal geöffnet. Die Vergleichsseite übernahm
den vorigen Endzustand. Die zweite Seite verwendete die Reglerwerte aus
der Struktur und eine leere adaptive Historie. Positionen,
Geschwindigkeiten, Kräfte, Kontaktwerte, Rotationen und Reglerwerte
stimmten spätestens nach acht echten C-Schritten überein. Nach acht
Schritten waren auch alle Werte der adaptiven Historie mit Ausnahme
ihres absoluten Schrittzählers gleich. Im nativen Regler steuert der
Zähler den Viererschritt-Rhythmus. [Zustands- und Reglervergleich](../../tyres/output/regular-patch-color-barrier/case-carry.json) · [Native Reglerfolge](../../tyres/tools/native/rf2_qsa_patch_workspace.c)

Zwei Fallzweige wurden danach unter diesen Bedingungen unabhängig und
parallel aus derselben Struktur berechnet. Der Vergleich las die
regulären Patch-Endpunkte erst nach Abschluss. Die Rechnung löste auch
in jedem Zweig den darauffolgenden warmen Einstich aus dem eigenen
ersten Endzustand.

| Patchfall und Einstich | Reguläre C-Schritte bis zur Bestätigung |
|---|---:|
| Fall 3, Test 0 | 13.900 |
| Fall 3, Test 1 | 13.100 |
| Fall 8, Test 0 | 30.600 |
| Fall 8, Test 1 | 13.200 |

Alle vier Gegenüberstellungen ergaben dieselbe Startgeometrie, die
gleichen Positions-, Geschwindigkeits-, Kraft-, Material- und
Kontaktwerte sowie dieselben Stoppschritte und Getter. Nach Addition des
jeweiligen Anfangszählers stimmte auch die absolute Historie.
[Unabhängige Endpunktrechnung](../../tyres/output/regular-patch-color-barrier/case-complete.json)

## Laufzeit und Grenze

Im getrennten Leistungsversuch wurden zwei Fallanfänge mit je 500
Schritten in sechs abwechselnden Durchgängen entweder nacheinander oder
parallel berechnet. Die dynamischen Zustandshashes waren bei jeder
Aufteilung identisch. Bei jeweils sechs Workern nacheinander dauerte die
Rechnung im Median 1,710 s. Zwei gleichzeitig laufende Fälle mit je drei
Workern dauerten 1,605 s, mit je vier Workern 1,355 s. Die Messung
umfasst die C-Integration dieser zwei Zustände unter Nebenlast auf dem
Ryzen 7 5800X. [Laufzeiten](../../tyres/output/regular-patch-color-barrier/case-workers.json)

Eine vollständige parallele Pipeline benötigt eine Prüfung der
tatsächlich getragenen Anlaufzustände vor der Veröffentlichung, eine
korrekte Zählerübernahme und einen seriellen Wiederanlauf bei
unterschiedlichen Eingängen. In einer Gegenprobe wurde der übernommene
Rampenwert auf 0,5 gesetzt. Nach acht Schritten wichen die Zustände bei
Sport225 und R1 weiterhin von der jeweils mit Rampenwert 1 gestarteten
Rechnung ab. Die Fallzuordnung bleibt durch die
reguläre Reihenfolge und die authentifizierten Checkpoints vorgegeben.
Die Messung betrifft Sport225 und vier vollständige Patchtests.
[Rampen-Gegenprobe](../../tyres/output/regular-patch-color-barrier/case-carry-negative.json) · [Reproduktionsskript und lokale Messwerkzeuge](../../tyres/output/regular-patch-color-barrier/)
