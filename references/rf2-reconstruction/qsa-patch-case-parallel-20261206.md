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

## Einbindung in MATLAB

`opts.patchCaseParallel = true` startet den nächsten Fall parallel auf
demselben regulären C-Kern. Die Zulassung vergleicht nach acht Schritten
die vollständigen C-Eingänge, die dynamischen Arrays, die Rotationen
und den Regler mit dem tatsächlich übernommenen Vorgänger. Bei jedem
weiteren Einstich prüft sie die entsprechenden Eingänge vor dem ersten
Schritt. Die absolute Reglerhistorie wird beim Schreiben aus der
regulären Vorgängerkette wiederhergestellt.

Zwei echte Sport225-Tests wurden durch diese Zulassung in die bestehende
V6-Kette übernommen. Beide waren gegenüber der seriellen Referenz
bitgleich bis auf die neue Quellenbindung des Checkpoints. Bei einer
absichtlich verfälschten Zustandsprüfung erschien kein Kandidatenexport.
Die ersten 100 regulären Rückfallschritte reproduzierten den direkten
V6-Lauf bytegleich. Auf dem R1 führte allein ein abweichender
Stagnationszähler nach Schritt acht später zu einer Rampen- und
Positionsabweichung. Deshalb gehört der vollständige Regler zur
Zustandsprüfung. [Übernommene Fälle](../../tyres/output/parallel-case-gate-54dc/verified.json) · [Serieller Rückfall](../../tyres/output/parallel-case-fallback-54dc/verified.json) · [R1-Reglergegenprobe](../../tyres/output/patch-case-phase/hidden-history.json)

Ein zeitbegrenzter paralleler Aufruf schrieb den regulären Teilzustand
bei Schritt 1.700. Der serielle Wiederanlauf prüfte dessen Manifest
und setzte denselben Einstich auf Schritt 4.500 fort. Spekulativ
gerechnete Schritte wurden separat gezählt. Im anschließenden
MATLAB-Kaltlauf stimmten die ersten 24 Patchtests einschließlich
kanonischer Zähler, Beobachtungen und Zustandsdaten mit der seriellen
Referenz überein. Im vollständigen Lauf wurden **alle 100
vorausberechneten Patchtests übernommen**. Dafür fielen insgesamt
80 zusätzliche Prüfschritte an. Alle 40 Struktur- und 110
Patchbeobachtungen, die Exporte und die 21 Fahrprogramme waren bitgleich.
[Wechsel von parallel zu seriell](../../tyres/output/parallel-case-resume-54dc/verified.json) · [Paralleler MATLAB-Kaltlauf](../../tyres/output/target43-parallel-case-cold/cold-result.json) · [Unabhängiger Export- und Fahrvergleich](../../tyres/output/target43-parallel-case-cold/full-pair-with-drive.json)

Der vollständige Aufruf dauerte 1.211,83 s mit acht Patch-Workern und
1.243,90 s im separaten seriellen Lauf mit sechs Patch-Workern. Die
Patchphase dauerte 1.047,61 s parallel und 1.044,14 s seriell. Der
Unterschied in der Gesamtdauer entstand im Strukturabschnitt bei
unterschiedlicher Nebenlast. Ein weiterer kurzer A/B mit insgesamt
acht Workern benötigte 1,014 s seriell und 1,104 s parallel für je 500
Schritte in zwei Fällen. Die Option bleibt gezielt auswählbar.
[A/B mit gleicher Workerzahl](../../tyres/output/patch-worker-cache-4563c6f/equal-workers.json)

Eine anschließende Änderung verwendet zugelassene Worker-Workspaces
über mehrere Fälle und liest den nativen Zustandsdigest ohne
Zwischenkopie. Bei sechs Fallstarts in wechselnden Druck-, Temperatur-
und Lastzuständen sank die Summe der Anlaufzeiten von 15,55 auf 5,69 s.
Alle sechs nativen Zustandsdigests blieben gleich. Eine volle
Warteschlange hält den betreffenden Worker vor dem nächsten Test an.
Der Kaltlauf oben wurde vor dieser Änderung gemessen.
[Workspace-A/B](../../tyres/output/patch-worker-cache-4563c6f/verified.json)

In einer Prüfung durchlief ein einziger Worker-Workspace zwei verschiedene
Patchfälle mit insgesamt 27.200 regulären C-Schritten. Beide Fälle bestanden
die Übergabeprüfung. Ihre nativen Zustandsbytes und Beobachtungen stimmten
mit der abgeschlossenen Referenz überein.
[Fallwechselprüfung](../../tyres/output/patch-worker-cache-completed-4563c6f/verified.json)

Der aktuelle Exporter las außerdem alle 110 Ergebnisse des vorigen
Kaltlaufs ein und erzeugte dieselben TGM- und Runtime52-Bytes.
[Erneuter Export](../../tyres/output/target43-parallel-case-cold/reexport-with-workspace-cache/verified.json)
