# Reguläres Fast auf dem Ryzen 7 5800X

Messung vom 14. Dezember 2026 unter Windows mit MATLAB R2025b. Der
Kaltlauf beginnt mit der unberechneten Sport225-TGM und endet mit TGM und
Runtime52. Der Prozess läuft mit reduzierter Priorität. Fast verwendet
einen Patchfall zur Zeit. Für den Sechs-Worker-Vergleich wurde jeweils ein
logischer Prozessor auf sechs verschiedenen physischen Kernen freigegeben.

## Acht Betriebspunkte

| Phase in Sekunden | Vorher | Optimiert |
|---|---:|---:|
| Vollständiger MATLAB-Aufruf | 1.073,205 | 764,556 |
| MATLAB-Prozessstart bis Prozessende | 1.079,161 | 770,338 |
| Struktur einschließlich Checkpoint | 175,505 | 123,051 |
| Native Strukturintegration | 158,913 | 107,518 |
| Native Patchintegration | 862,955 | 609,488 |
| Patchvorbereitung | 12,374 | 12,211 |
| Patchcheckpoint | 8,195 | 8,191 |
| Patchbeobachtung | 2,216 | 2,194 |
| Export und Reduktion | 3,808 | 2,057 |

Die Strukturintegration ist in der Strukturphase enthalten. Die
Patchphasen sind Wandzeiten bei serieller Fallbearbeitung. Die beiden
Kaltläufe zeigen eine gemessene absolute Einsparung von 308,649 s und
eine abgeleitete Laufzeitminderung von 28,76 %. Die Gesamtauslastung
des Hosts während MATLAB lag bei 27,30 % beziehungsweise 33,16 %. Die
jeweilige Stichprobe vor dem Start lag bei 6,47 % und 1,88 %. In der
optimierten Messung lag der maximale gemessene Working Set des Python-
Prozesses bei rund 854 MiB. Für den Referenzprozess liegt keine
entsprechende Speicherreihe vor. [Referenz](../../tyres/output/fast-six-20261214/eight-serial-01/run-complete.json) ·
[Optimiert](../../tyres/output/fast-six-20261214/eight-optimized-01/run.json) · [Speicher](../../tyres/output/fast-six-20261214/eight-optimized-01/usage.csv)

Alle 40 Struktur- und 110 Patchtests erreichten dieselben Endzustände.
Fast integrierte 946.500 Strukturschritte und 1.543.900 Patchschritte.
Alle 110 Endresiduen wurden aus den gespeicherten Kräften rekonstruiert.
Die Kontaktmasken und Reglerdaten waren gleich. TGM und Runtime52
waren einschließlich des unabhängigen Wiederexports bytegleich mit
dem eingefrorenen Fast-Stand.

| Komponente | Maximaler absoluter Fehler zu tTool | Maximaler Fehler relativ zur Referenzspitze |
|---|---:|---:|
| Kontaktkraft | 0,013058 N | 0,035498 % |
| Kontaktmoment | 0,004093 Nm | 0,593249 % |
| Nabenkraft | 0,007094 N | 0,003241 % |
| Nabenmoment | 0,001375 Nm | 0,008904 % |

Die 21 Fahrprogramme enthalten 2.688 Schritte pro Modell und laufen
im selben Projekt-Runtimepfad. Der normierte Fehler wird pro
Fahrprogramm und Komponente berechnet. Das größte Prozent für das
Kontaktmoment gehört zu einer Referenzspitze von 0,078014 Nm. Der
absolute Fehler dieser Komponente beträgt 0,000463 Nm.
89 Schritte meldeten gegenüber tTool eine andere Zahl aktiver Kontakte.
Gegenüber dem eingefrorenen Fast-Stand änderte sich kein Fahrwert.
tTool benötigte für dieses Raster in der archivierten Messung
42 min 43 s bis 43 min 05 s.
[Fahrvergleich](../../tyres/output/fast-six-20261214/eight-optimized-01/verification.json)

Der optimierte Kern verschiebt Knotenupdates und Teile der
Normberechnung auf die vorhandenen Threads. Summen für den Regler werden
in ursprünglicher Knotenreihenfolge gebildet. Bei sehr kurzen Wartezeiten
prüfen die Windows-Worker den Auftrag, bevor sie das Ereignis des
Betriebssystems abwarten. Die separat geprüften R1- und S7H-Ausschnitte
lieferten bitgleiche Ergebnisse an den untersuchten Schrittgrenzen.
[Sport225](../../tyres/output/fast-six-20261214/sector-sport.json) · [R1](../../tyres/output/fast-six-20261214/sector-r1.json) · [S7H](../../tyres/output/fast-six-20261214/s7h.json)

Der Referenzlauf trägt Git-Commit `b291848`. Die Optimierung entspricht
Commit `68d3113` und wurde mit identischen strikten FP-Compiler-Flags
gebaut. Die Pakethashes und vergleichbaren Einstellungen stehen in den
Konfigurationsdateien. [Referenzkonfiguration](../../tyres/output/fast-six-20261214/eight-serial-01/configuration.json) ·
[Optimierte Konfiguration](../../tyres/output/fast-six-20261214/eight-optimized-01/configuration.json)

## Originalraster

Die Quelle enthält 60 Betriebspunkte mit 300 Struktur- und 110 Patchtests.
Der zweite Strukturtest endet mit dem alten Budget nach 60.000 Schritten
bei einem Residuum von 0,02109843 N. Mit dem konfigurierbaren größeren
Budget liegt es nach 129.000 Schritten bei 0,00017706 N. Die bestehende
Toleranz beträgt 0,00019311 N. Ein durchgehender Lauf und ein in mehreren
Teilaufrufen über diese Grenze fortgesetzter Lauf stimmen bei 150.000
kumulierten Schritten in den physikalischen Zustandsbytes, den
Beobachtungen und den Zählern überein. Das Wiederaufnehmen mit einem
abweichenden Achsschrittlimit wurde zurückgewiesen.
[Prüfprotokolle](../../tyres/output/fast-six-20261214/axis-regression-03)

Der vollständige Fast-Kaltlauf dauerte mit sechs Workern 1.522,422 s
bis zu beiden Exporten. Einschließlich Prozessstart und -ende waren es
1.528,006 s. Fast beendete alle 300 Strukturtests nach 7.172.900 Schritten
und 110 Patchtests nach 1.500.400 Schritten. Die Strukturphase einschließlich
Checkpoint dauerte 883,344 s. Davon entfielen 773,010 s auf den nativen
Solver. Die native Patchintegration dauerte 603,742 s. Die archivierte
tTool-Messung umfasst rund 85 min 39 s aktive Rechenzeit nach Zusammenführung
des ursprünglichen und des fortgesetzten Laufs. [Kaltlauf](../../tyres/output/fast-six-20261214/original-optimized-01/cold-result.json)

| Komponente | Maximaler absoluter Fehler zu tTool | Maximaler Fehler relativ zur Referenzspitze |
|---|---:|---:|
| Kontaktkraft | 0,018944 N | 0,020464 % |
| Kontaktmoment | 0,003701 Nm | 0,035719 % |
| Nabenkraft | 0,013285 N | 0,003228 % |
| Nabenmoment | 0,001492 Nm | 0,009643 % |

Die 21 unveränderten Fahrprogramme wurden mit beiden 60-Punkte-Modellen
im selben Projekt-Runtimepfad ausgewertet. Die Anzahl aktiver Kontakte
war in allen 2.688 Schritten gleich. Die 110 Patch-Endresiduen wurden
rekonstruiert, und der unabhängige Wiederexport ergab dieselbe TGM und
Runtime52. [Fahrvergleich und Wiederexport](../../tyres/output/fast-six-20261214/original-optimized-01/verification.json)

## Thread-Messreihe

Auf dem Ryzen 7 5800X wurden höchstens sechs physische Kerne belegt.
Bei 1 bis 6 Threads lief ein Thread pro Kern. Bei 7 bis 12 Threads
kamen SMT-Geschwister hinzu. Pro Einstellung und Startzustand wurden
fünf Runden zu je 400 nativen Schritten in gemischter Reihenfolge
gerechnet. Alle Zustandsbytes einschließlich Reglerhistorie waren
je Startzustand über die zwölf Einstellungen identisch. Angegeben ist
der Median in Millisekunden pro Patchschritt.

| Threads | Sport225 normal | Sport225 tangential | R1 tangential |
|---:|---:|---:|---:|
| 1 | 2,801 | 2,771 | 7,077 |
| 2 | 0,907 | 0,921 | 2,952 |
| 3 | 0,639 | 0,648 | 2,089 |
| 4 | 0,514 | 0,517 | 1,712 |
| 5 | 0,458 | 0,454 | 1,546 |
| 6 | 0,422 | 0,418 | 1,415 |
| 7 | 0,547 | 0,576 | 1,832 |
| 8 | 0,517 | 0,513 | 1,647 |
| 9 | 0,511 | 0,512 | 1,574 |
| 10 | 0,501 | 0,500 | 1,491 |
| 11 | 0,500 | 0,493 | 1,469 |
| 12 | 0,527 | 0,514 | 1,536 |

Sechs Threads hatten in allen drei Proben den niedrigsten Median.
Zwölf Threads verlängerten die Schrittzeit gegenüber sechs Threads
um 24,85 %, 22,92 % und 8,57 %. Die Phasen vor und nach der
Patchintegration sind in diesen Schrittzeiten nicht enthalten. Die
Einzelmessungen und P90 stehen im [Messprotokoll](../../tyres/output/fast-six-20261214/thread-sweep.json).

Die Integrationsschritte innerhalb eines Tests hängen chronologisch
voneinander ab. Die acht Farbgruppen der Volumenelemente synchronisieren
zwischen den Gruppen. Pro Gruppe steht nur eine endliche Zahl von
Elementen für die Parallelisierung zur Verfügung. Am Ryzen teilen sich
SMT-Threads die Recheneinheiten eines Kerns. Eine Laufzeit für
200 physische Kerne erfordert einen eigenen Benchmark auf der
entsprechenden Hardware.

## Vollständiger Vergleich mit sechs und zwölf Threads

Beide Kaltläufe verwendeten Commit `b9568dd`, dieselbe unberechnete
Sport225-TGM auf dem Acht-Punkte-Raster und dasselbe native Paket
`a5f82374e0069ca97a03d39f60d411ea4f8e28d890ac4164ce89fc8ea4b97ce3`.
Die Fallparallelisierung war für diesen Vergleich ausgeschaltet.

| Phase in Sekunden | 6 Threads | 12 Threads |
|---|---:|---:|
| Vollständiger MATLAB-Aufruf | 766,954 | 956,921 |
| MATLAB-Prozessstart bis Prozessende | 772,292 | 962,467 |
| Native Strukturintegration | 105,581 | 128,484 |
| Native Patchintegration | 613,164 | 779,391 |
| Patchvorbereitung | 12,319 | 12,342 |
| Patchcheckpoint | 8,296 | 9,357 |
| Patchbeobachtung | 2,267 | 2,260 |
| Export und Reduktion | 2,076 | 2,069 |

Zwölf Threads verlängerten den vollständigen Aufruf um 189,967 s
beziehungsweise 24,77 % gegenüber sechs Threads. Die mittlere
Auslastung des gesamten Hosts während der MATLAB-Prozesse betrug
33,63 % mit sechs und 50,44 % mit zwölf Threads. Die Stichproben
vor dem Start lagen bei 5,26 % und 0,80 %. Die Gesamtlaufzeiten
sind Einzelmessungen. Die Verteilung mit fünf Wiederholungen und
P90 bezieht sich auf die Patchproben.
[Sechs Threads](../../tyres/output/fast-six-20261214/eight-scale-06/run.json) · [Zwölf Threads](../../tyres/output/fast-six-20261214/eight-scale-12/run.json)

Beide Läufe beendeten 40 Struktur- und 110 Patchtests. Die Prüfer
rekonstruierten für beide Läufe alle 110 Patch-Endresiduen. Der
Vergleich mit dem eingefrorenen Fast-Stand ergab identische
Endzustände, Reglerdaten, Kontaktmasken und Exportbytes.
Alle 21 Fahrprogramme ergaben dieselben Abweichungen zur tTool-Referenz.
Nach Aufnahme des bekannten historischen Quellhashes des nativen
Pools wurde auch das C20-Archiv bytegleich wieder exportiert.
[Prüfung sechs Threads](../../tyres/output/fast-six-20261214/eight-scale-06/verification.json) ·
[Prüfung zwölf Threads](../../tyres/output/fast-six-20261214/eight-scale-12/verification.json)

In einer zusätzlichen nativen Probe wurden die beiden Sport225-
Startzustände pro Runde nacheinander oder in getrennten Workspaces
gleichzeitig gerechnet. Die Medianzeit für zwei mal 800 Schritte
betrug 0,870 s seriell mit sechs Threads, 0,811 s parallel mit
3+3 Threads und 0,814 s parallel mit 6+6 Threads. Die Streuung
der drei Varianten überlappte. Der Versuch erfasst ausschließlich die
Integration zweier vorbereiteter Startzustände.
[Messprotokoll](../../tyres/output/fast-six-20261214/thread-case-routes.json)
