# Analytische Patch-Tangente für Ultra-Fast

Der experimentelle Gleichgewichtslöser kann die dünnbesetzte
Tangente aus der aktuellen nativen Kraft, Geometrie und den
aktuellen Tetraederrotationen aufbauen. Eine unabhängige zentrale
C-Richtungsableitung muss jede verwendete Tangente bestätigen.
Es folgen die reguläre Kraftprüfung und die native Bestätigung
mit der zum jeweiligen Lastfall gehörenden Reglerhistorie.
Ungeeignete Geometrie, fehlende Bibliothek, abweichende
Fingerabdrücke und nicht bestandene Richtungsprüfungen wählen
die farbigen finiten Differenzen.
[C-Tangente](../../tyres/tools/native/rf2_qsa_patch_tangent.c) ·
[Python-Anbindung](../../tyres/tools/tyre_build_patch_tangent.py)

Die optionale DLL und ihr separates Manifest lassen sich an eine
bestehende Windows-x64-Core-Bibliothek anbinden. Der Builder
verwendet die strikten Gleitkomma- und SSE2-Optionen des Projekts.

```powershell
python -B -m tyres.tools.build_rf2_patch_tangent --compiler $gcc --out $coreDirectory
```

In einer Einzelmessung kostete der Matrixaufbau einschließlich
CSC 81 ms am Sport225 MID/5 und 204 ms am R1 MID/2. Die relativen
Abweichungen zur unabhängigen C-Richtungsableitung waren
1,71 × 10⁻⁸ und 1,13 × 10⁻⁹. Die DLL überprüfte außerdem einen
aktiven Drehzahlmischterm und lehnte unter anderem eine ungültige
Zellinzidenz und veraltete Rotationsdaten ab. An den ersten sieben
Sport225-Patchtests bestätigte der begrenzte Ultra-Fast-Aufruf
alle Kandidaten nach je 100 Schritten. Der unabhängige Prüfer
rekonstruierte ihre Endresiduen aus den V6-Zuständen.
[Native Schnittstellenprüfung](../../tyres/output/ultra-analytic-tangent/production-sidecar-check.json) ·
[Sieben bestätigte Patchfälle](../../tyres/output/ultra-analytical-admission/verified.json)

## Serieller Kaltlauf

| Phase | Voriger Ultra-Fast-Stand | Aktueller Lauf |
|---|---:|---:|
| MATLAB einschließlich Export | 146,17 s | **125,77 s** |
| Struktur | 19,93 s | 13,84 s |
| Patch und Export | 125,20 s | 110,80 s |
| Patch-Solver einschließlich Vorkorrektur und C-Bestätigung | 100,68 s | 87,48 s |

Der Lauf bestätigte alle 40 Struktur- und 110 Patchtests. Er
verwendete 60 analytische Tangenten, deren größte relative
Richtungsabweichung 2,47 × 10⁻⁶ betrug. Die Zahl der vollen
Kraftauswertungen in der direkten Patch-Kandidatensuche sank
von 6.797 auf 1.453. Die separate Vorkorrektur der Normalfälle
ist in diesen Zählern ausgenommen. Die Patch-Endzustände
erforderten weiterhin 11.000 reguläre C-Schritte.
[Kaltlauf](../../tyres/output/ultra-fast-analytic-tangent-cold/cold-result.json) ·
[Quell- und Bibliothekshashes](../../tyres/output/ultra-fast-analytic-tangent-cold/source-version.json)

Die Struktur verwendet Geometrie- und Materialdaten erneut,
bereitet Ringdaten mit derselben Summationsreihenfolge auf
und vermeidet Kopien des Achszustands. Ein separater
Sport225-Vergleich reproduzierte alle 40 Beobachtungen,
acht Compliance- und Inversmatrizen und den gesamten
Endcheckpoint bytegleich. Beim R1 stimmten drei bestätigte
Achsfälle und der Zustand nach 200 Schritten im ersten
regulären Vollnetzfall überein.
[Strukturvergleich](../../tyres/output/ultra-structure-grid-reuse/production-matched.json) ·
[R1](../../tyres/output/ultra-structure-grid-reuse/production-r1.json)

Der unabhängige Vollvergleich rekonstruierte die Endresiduen
und beide Exportdateien. Die größten absoluten Abweichungen
am Kontakt entsprachen 4,27 % der jeweiligen Referenzspitzen
derselben Achse und desselben Fahrprogramms. Die normierte
Auswertung unten hat für beide Aufbauten dieselben Maxima auf
zwei Nachkommastellen.
[Vollvergleich](../../tyres/output/ultra-fast-analytic-tangent-cold/full-pair-with-drive.json)

## Kaltlauf mit statischer Vorberechnung

`opts.patchCaseParallel = true` teilt in `ultra_fast` das
angeforderte Worker-Budget zwischen Hauptprozess und höchstens
zwei privaten Prozessen. Die Vorberechnung startet nach der
nativen Bestätigung und Veröffentlichung des ersten Patchtests.
Die Prozesse rechnen mit der authentifizierten Struktur und
der gerade bestätigten Ausgangsgeometrie. Sie schreiben keine
Patch-Checkpoints. Der Hauptprozess prüft den Vorgänger, die
tatsächliche Kraftgleichung und die Restkraft. Er startet
die reguläre C-Bestätigung mit der jeweils echten Historie.
Ungeeignete oder fehlende Vorschläge lassen den regulären
Solver des experimentellen Pfads weiterrechnen.
[Vorberechnung](../../tyres/tools/tyre_build_ultra_prefetch.py) ·
[Prüfung der Rückfallpfade](../../tyres/output/ultra-parallel-static/production_guard_checks.py)

Bei übereinstimmendem Budget von sechs C-Workern benötigte
der vollständige kalte Sport225-Aufbau **92,27 s**. Das sind
33,50 s oder 26,6 % weniger als der serielle Lauf mit
analytischer Tangente. Gegenüber dem 146,17-s-Stand sank die
Wandzeit um 53,90 s. Die Strukturphase dauerte 13,57 s,
Patch einschließlich Export 77,70 s. Beide Prozesse lieferten
alle 40 Tangentialvorschläge rechtzeitig. Alle 40 wurden
publiziert. Alle 40 Struktur- und 110 Patchtests bestanden
die native Prüfung. Die Patchphase benötigte insgesamt
11.000 reguläre C-Schritte.
[Kaltlauf](../../tyres/output/ultra-fast-static-prefetch-cold/cold-result.json) ·
[Quell- und Bibliothekshashes](../../tyres/output/ultra-fast-static-prefetch-cold/source-version.json)

Der unabhängige Prüfer validierte alle Patch-Endresiduen und
rekonstruierte die beiden Exporte. In jedem der 21 Fahrprogramme
teilt der Vergleich die größte punktweise Abweichung einer
Komponente durch deren höchste absolute Referenz über dieselbe
Zeitspanne. Diese Übersicht kennzeichnet Komponenten mit weniger
als 1 % des stärksten Referenzpeaks derselben Größe im jeweiligen
Programm als schwache Referenzen. Der Grenzwert dient der
Darstellung der Prozentwerte.

| Größe | Größte normierte Abweichung bei Referenzen ab 1 % | Abweichung und Referenzpeak im selben Fall | Schwache Referenzen |
|---|---:|---|---:|
| Kontaktkraft | 4,27 % | 34,22 N bei 800,45 N | 11 von 63 |
| Kontaktmoment | 39,16 % | 1,37 Nm bei 3,49 Nm | 25 von 63 |
| Nabenkraft | 1,49 % | 11,81 N bei 792,14 N | 10 von 63 |
| Nabenmoment | 10,44 % | 0,93 Nm bei 8,90 Nm | 22 von 63 |

Die größte absolute Abweichung des Kontaktmoments betrug
10,70 Nm bei 250,60 Nm Referenz, entsprechend 4,27 %. Die größte
absolute Momentabweichung unter den schwachen Kontaktreferenzen
betrug 1,71 Nm bei 1,77 Nm Referenz. Die Patch-Kontaktmasken
blieben gleich. Vier archivierte Aufbauten ließen sich mit ihren
jeweiligen ursprünglichen TGM- und Runtime52-Bytes erneut
exportieren.
[Vollvergleich](../../tyres/output/ultra-fast-static-prefetch-cold/full-pair-with-drive.json) ·
[Archiv-Exporte](../../tyres/output/ultra-fast-static-prefetch-cold/archive-reexport-verified.json)

Ein begrenzter Folgeaufruf ohne Tangenten-DLL und mit einem C-Worker
bestätigte drei Patchtests mit finiten Differenzen. Der Bericht
meldete den Worker-Rückfall, und der unabhängige Prüfer
rekonstruierte die drei Endresiduen.
[CPU-Rückfall](../../tyres/output/ultra-fast-static-prefetch-cold/single-worker-no-tangent/verified.json)

Im neuen Lauf entfielen 38,43 s auf Arbeit außerhalb der
Patch-Solverphase und weitere 10,86 s auf die separaten
C-Bestätigungen innerhalb dieser Phase. Bei der beobachteten
Taktung benötigt das Ziel von 43,222 s daher kürzere oder
überlappte Arbeit auch außerhalb der Gleichgewichtssuche.

## Getrennte CPU-Parallelprobe

In der statischen Tangentialphase wurden vier unabhängige
Lastfolgen mit je vier Einfederungsstufen berechnet. Beide
Varianten verwendeten dasselbe Budget von acht C-Workern. Die
serielle Variante benötigte 28,59 s, vier Prozesse mit je zwei
C-Workern 14,56 s, jeweils nach der vorgelagerten Normalrechnung.
Alle 16 Gleichgewichtskoordinaten waren bytegleich. Die unabhängige
C-Prüfung mit der tatsächlichen Reglerhistorie akzeptierte alle
16 Zustände und gehört zeitlich zu einem separaten Schritt.
[Seriell](../../tyres/output/ultra-parallel-static/serial.json) ·
[Parallel und native Bestätigung](../../tyres/output/ultra-parallel-static/parallel.json) ·
[Vollvergleich des Laboraufbaus ab fertiger Struktur](../../tyres/output/ultra-parallel-static/full-patch-overlap/full-pair-lab-with-drive.json)

Die separate Überlappung von gzip-Kompression und Beobachtung
senkte die Zeit einer bestätigten V6-Veröffentlichung an drei
Sport225-Punkten um 31,4 bis 33,9 ms. Das entpackte V6, die
Kontrollen und die Beobachtungen stimmten überein. Neue
gzip-Mitgliedsgrenzen änderten die komprimierte Prüfsumme und
das Manifest. Die beiden Wiederanlaufproben und der Export
einer vollständigen 110er-Kette mit diesem letzten V6
bestanden. Die Variante bleibt ein Laborversuch.
[V6-Zeitvergleich](../../tyres/output/ultra-checkpoint-writer-study/publication-summary.json) ·
[Wiederanlauf und Export](../../tyres/output/ultra-checkpoint-writer-study/restart-0109.json)

## Struktur- und Patch-Zwischenstände im Ultra-Fast-Build

Die Strukturphase verwendet die bereits nativ aufgebauten Quell-Tetraeder.
Der bisherige Python-Zustand bleibt für Rückfälle und zum Einlesen von
Zwischenständen verfügbar. Der Schreiber übernimmt bestätigte Rotationen
direkt und erzeugt das bestehende JSON-Format. In der Patchphase erzeugt
der V6-Schreiber ab vier verfügbaren CPU-Lanes kompakte gzip-Blöcke für
die Rotationen. Er verwendet die beim jeweiligen Schreiben freien Lanes.
Bei fehlender nativer Schreibhilfe, kleinerem CPU-Budget oder Überschreiten
der V6-Größengrenze schreibt der bisherige Pfad. Beide Schreibweisen lassen
sich mit den vorhandenen Lesern wiederaufnehmen und exportieren.
[Strukturspeicher](../../tyres/tools/tyre_build_structure_storage.py) ·
[Patch-Schreiber](../../tyres/tools/tyre_build_patch_ultra_v6.py)

Im gepaarten Sport225-Arbeitstest dauerte die Strukturphase 11,09 statt
14,05 s und das Schreiben des Struktur-Zwischenstands 0,073 statt
1,594 s. Alle 40 Beobachtungen, die acht Compliance- und
Steifigkeitsmatrizen und der entpackte Zustand waren bytegleich.
Die erfassten Kraft- und Momentkomponenten wichen in keinem Test ab.
Mit dem früheren Checkpoint rechneten beide Versionen von Test 5 bis 10
und mit separat geschriebenen Zwischenständen weiter bis Test 11.
Beim BFGoodrich R1 (69 Profilknoten, 210 Sektoren) lief ein Zwischenstand
in beiden Versionen von Schritt 200 bis 400 mit bytegleichem Endzustand.
[Gepaarter Strukturtest](../../tyres/output/ultra-structure-modal-reduction/exact.json) ·
[Wiederaufnahme Sport225 und R1](../../tyres/output/ultra-structure-modal-reduction/restart-evidence.json)

In drei Sport225-V6-Proben sank die gesamte Veröffentlichungszeit mit
vier Lanes um 7,2 bis 12,0 % und mit sechs Lanes um 18,0 bis 28,7 %.
Die entpackten Nutzdaten blieben bytegleich. Die gzip-Dateien wuchsen
um 4,31 bis 5,38 % und erhielten eigene Prüfsummen. Drei neue
Python-Prozesse lasen die Zwischenstände und wiesen eine gezielte
Dateiänderung ab. Der neu exportierte 110er-Stand und die archivierten
Fast- und Ultra-Fast-Stände erzeugten wieder dieselben TGM- und
Runtime52-Bytes.
[Patch-Zeitproben](../../tyres/output/ultra-v6-production-92s/final-timing.json) ·
[Patch-Wiederanlauf](../../tyres/output/ultra-v6-production-92s/restart-and-export.json) ·
[Fast-Archivexport](../../tyres/output/ultra-structure-modal-reduction/export-fast-baseline-155d778/comparison.json) ·
[Ultra-Fast-Archivexport](../../tyres/output/ultra-structure-modal-reduction/export-ultra-fast-static-prefetch-cold/comparison.json)

In zwei getrennten kalten MATLAB-Aufrufen auf demselben Ryzen 7 5800X
mit sechs C-Workern und gleicher TGM sank die Wandzeit von **93,45 auf
89,81 s**. Die Strukturphase dauerte 11,94 statt 13,56 s, darin sank
der Checkpoint von 1,630 auf 0,073 s. Die Patch-Zwischenstände benötigten
5,98 statt 8,40 s. Beide Aufrufe bestätigten 40 Struktur- und 110
Patchtests. Die Patchphase benötigte je 11.000 reguläre Schritte.
Beide exportierten TGM und Runtime52 mit identischen SHA-256-Werten.
Ein erster Kaltlauf mit gleichzeitigen Laborprüfungen benötigte 98,36 s
und erzeugte dieselben Ausgaben.
[Eingefrorene Wiederholung](../../tyres/output/ultra-fast-checkpoint-old-repeat/cold-result.json) ·
[Neue Wiederholung](../../tyres/output/ultra-fast-checkpoint-six-repeat/cold-result.json) ·
[Lauf mit Nebenlast](../../tyres/output/ultra-fast-checkpoint-cold/cold-result.json)

Mit acht explizit gewählten C-Workern dauerte der neue Aufbau **86,94 s**.
Der Vergleich innerhalb der neuen Version ergibt 2,87 s weniger als
mit sechs Workern. Die Strukturphase dauerte 11,33 s. Die Patchphase
bestätigte 110 von 110 Tests mit jeweils 100 regulären C-Schritten.
Die SHA-256-Werte beider Exporte entsprachen dem Sechs-Worker-Lauf.
Die 86,94 s entsprechen 20,11 % der historischen 432,222 s.
[Acht-Worker-Kaltlauf](../../tyres/output/ultra-fast-checkpoint-eight-retry/cold-result.json) ·
[Vergleich der Kaltläufe](../../tyres/output/ultra-fast-checkpoint-six-repeat/cold-comparison.json)

Der unabhängige Vergleich des Acht-Worker-Laufs mit dem regulären
`fast`-Aufbau prüfte alle 110 Patch-Endresiduen, erzeugte beide jeweiligen
Exporte neu und rechnete die 21 Fahrprogramme. Die Struktur-, Patch- und
Fahrvergleichswerte zur regulären Rechnung entsprachen dem vorherigen
Ultra-Fast-Stand einschließlich der oben aufgeführten normierten
Momentabweichungen. Der Modus bleibt experimentell.
[Vollvergleich](../../tyres/output/ultra-fast-checkpoint-eight-retry/full-pair-with-drive.json)

Im 89,81-s-Lauf brauchte die Vorberechnung der 60 Normalfälle 19,53 s.
Die regulären 100-Schritte-Bestätigungen brauchten zusammen 12,15 s.
Außerhalb der Patch-Solverphase lagen weitere 35,00 s. Das Ziel von
43,222 s erfordert daher auch Einsparungen oder Überlappung auf dem
übrigen Ablaufpfad.

Eine offene Lesedatei blockierte unter Windows das atomare Ersetzen
der optionalen Fortschrittsanzeige. Ultra-Fast versucht die Anzeige
dann erneut und kann bei weiter gesperrter Anzeige den nächsten Test
rechnen. Die eigentlichen Zwischenstände und der Endbericht werden
weiterhin vollständig geschrieben. Ein Windows-Dateihandle reproduzierte
den Fehler und bestätigte die nächste Aktualisierung nach Freigabe.
Ein neuer Prozess nahm den abgebrochenen Lauf bei 23 bestätigten
Patchtests wieder auf und erreichte in einem begrenzten Aufruf Test 25.
[Statusprüfung](../../tyres/tools/test_tyre_build_grid_full.py) ·
[Wiederaufnahme](../../tyres/output/ultra-fast-checkpoint-eight-retry/resume-file-lock/result.json)

## Getrennte Nachmessung der Normalfall-Vorhersage

Ein Laborlauf mit neu faktorisierter Tangente am bestätigten
Normalzustand und mehreren rechten Seiten verkürzte die Vorberechnung
von 19,54 auf 15,41 s. Im vollständigen Acht-Worker-Aufbau betrugen
die Wandzeiten 86,94 und 85,53 s. Alle 60 Vorhersagen wurden übernommen.
Der unabhängige Prüfer bestätigte erneut 110 Patch-Endresiduen und
rekonstruierte beide Exporte. Das kontaktseitige Moment wich in einem
Fahrprogramm um 1,45 Nm bei 3,25 Nm Referenzpeak ab, entsprechend
44,50 %. Im geprüften Ultra-Fast-Stand liegt die größte normierte
Kontaktmomentabweichung bei 39,16 %. Die zusammengefasste Vorhersage
bleibt wegen des kleinen Gesamtgewinns und der größeren Abweichung im
Labor.
[Laborkaltlauf](../../tyres/output/ultra-fast-endpoint-factor-retry/cold-result.json) ·
[Physikalischer Vollvergleich](../../tyres/output/ultra-fast-endpoint-factor-retry/full-pair-with-drive.json)

## Zweite vollständige Strukturrechnung

Aus der Quell-TGM des Slick S7H 30-65-18x12 wurden zwei vorhandene Werte
pro Rasterachse gewählt. Profil, Materialien und 200 Sektoren blieben
erhalten. Ultra-Fast bestätigte alle 40 Strukturtests. Die 57 Profilknoten
und 200 Sektoren überschritten die Speicherabschätzung der statischen
Patch-Faktorisierung. Der reguläre native CPU-Pfad übernahm und bestätigte
die ersten drei Patchtests nach 14.200, 13.300 und 14.700 Schritten.
Der auf 110 s begrenzte Aufruf endete mit einem wiederaufnehmbaren
Zwischenstand. Damit ist der Rückfall auf einer anderen Konstruktion
belegt. Die Sport225-Laufzeit lässt sich daraus nicht auf andere Netze
übertragen.
[Quell- und Rasterdaten](../../tyres/output/ultra-alternate-construction/source-proof.json) ·
[Strukturbericht](../../tyres/output/ultra-alternate-construction/structure.json) ·
[Rückfall und Zwischenstand](../../tyres/output/ultra-alternate-construction/result.json)

Eine getrennte Probe erhöhte die Speichergrenze auf 768 MiB und nutzte
den fertig berechneten S7H-Strukturstand. Der erste Patchtest fiel nach
sieben Faktorisierungen weiterhin auf die 14.200 Schritte der
regulären Integration zurück. Die nächsten fünf Fälle bestanden ihre
C-Bestätigung mit jeweils 100 Schritten. Für die beiden zusätzlichen
Lastfälle mit passender regulärer Referenz änderte sich die resultierende
Normalkraft um 0,22 und 0,30 N, entsprechend 0,0102 und 0,0080 %.
Die statischen Referenzmomente um die Nabe lagen nahe null und ihre
absoluten Änderungen unter 4 × 10⁻¹¹ Nm. Ein vollständiger Patch- und
Fahrvergleich steht für diese Speichererweiterung noch aus.
[Begrenzte Laborprobe](../../tyres/output/ultra-fast-wider-sparse-assay/result.json) ·
[Kraft- und Momentvergleich derselben Lastfälle](../../tyres/output/ultra-fast-wider-sparse-assay/matched-slick-patch.json)

## Beobachtung direkt aus dem bestätigten nativen Strukturpuffer

Ultra-Fast liest die bestätigten Achszustände aus dem lebenden nativen
Puffer, bevor die Anzeige den Zustand umformt. Für gespeicherte
Zwischenstände und reguläre Rückfälle wird der vollständige Zustand
weiterhin materialisiert. Die Reihenfolge der Summen für Masse,
Trägheit, Volumen und Rohprofil entspricht dem bisherigen Pfad.
[Beobachtungspfad](../../tyres/tools/tyre_build_structure_observation.py) ·
[Regressionstest](../../tyres/tools/test_qsa_structure_observation.py)

Im gepaarten Sport225-Arbeitstest benötigte das 40er-Strukturraster
9,63 s. Die Rohbeobachtungen, Profile, acht C/K-Paare und der entpackte
Endzustand waren bytegleich. Auf dem S7H wurden ebenfalls alle 40
Strukturtests und dieselben 38.400 C-Schritte einschließlich eines
regulären Rückfalls bestätigt. Die verglichenen Kraft- und
Momentkomponenten änderten sich in beiden Rastern um 0 %. Der
R1-Teiltest reproduzierte drei Achsfälle und 200 Schritte der laufenden
regulären Querlastrechnung. Ein aus der neuen Achsbeobachtung
geschriebener Sport225-Zwischenstand ließ sich mit bytegleichem Ergebnis
weiterrechnen.
[Sport225](../../tyres/output/ultra-structure-modal-reduction/direct-production.json) ·
[S7H](../../tyres/output/ultra-structure-modal-reduction/direct-s7h.json) ·
[R1](../../tyres/output/ultra-structure-modal-reduction/direct-r1.json)

## Wiederverwendung unveränderlicher Patch-Quelldaten

Die jeweilige Ultra-Fast-Sitzung hält bis zu drei bereits verifizierte
Quellvorlagen mit einem gemeinsamen Budget von 32 MiB. Die aktuelle
Geometrie, Rotationen, C-Reglerhistorie und schreibbaren nativen Puffer
stammen weiterhin aus dem angeforderten Test. Geänderte Quellen und
Abweichungen vom vorbereiteten Netz sowie fortgesetzte laufende Tests
verwenden den bisherigen Konstruktor. Auf dem Slick S7H ergaben zwei
warme Bindungen und eine kalte Bindung mit jeweils 100 echten nativen
Schritten dieselben Start- und Endpuffer wie der bisherige Pfad.
[Quellbindung](../../tyres/tools/tyre_build_patch_fast_binding.py) ·
[Sport225-Einzelmessungen](../../tyres/output/ultra-c100-critical/production.json) ·
[S7H-Gegenprobe](../../tyres/output/ultra-fast-live-binding-eight/alternate-binding-parity.json)

Der vollständige Sport225-Kaltaufbau mit Quellcache und neuer
Strukturbeobachtung benötigte **83,92 statt 86,94 s** mit acht
C-Workern. Die Strukturbeobachtung sank von 1,876 auf 0,319 s. Die
Wandzeit sank um 3,02 s und entspricht jetzt 19,41 % der historischen
432,222 s. Alle 40 Struktur- und 110 Patchtests wurden bestätigt. Der
Patchpfad verwendete 11.000 reguläre Schritte. TGM, Runtime52 und die
Vergleichswerte zur regulären Rechnung in 21 Fahrprogrammen entsprachen
dem vorherigen veröffentlichten Ultra-Fast-Stand. Drei ältere
Archivstände konnten erneut mit identischen Ausgabe-Hashes exportiert
werden. Unbekannte Quellhashes wurden in den Archivproben abgewiesen.
[Kaltlauf](../../tyres/output/ultra-fast-live-binding-eight/cold-result.json) ·
[Zeitvergleich](../../tyres/output/ultra-fast-live-binding-eight/timing-comparison.json) ·
[Vollvergleich](../../tyres/output/ultra-fast-live-binding-eight/full-pair-with-drive.json) ·
[Archivprüfung](../../tyres/output/ultra-fast-live-binding-eight/archive-verified.json)

## Laborproben mit identischem Acht-Worker-Budget

60 von 60 Normalfall-Vorhersagen aus einem separaten Thread-Pool
erreichten den Hauptprozess rechtzeitig. Die interne Wartezeit lag
unter 1 ms. Der vollständige Sport225-Aufbau benötigte trotzdem 88,67
statt 86,94 s. Bei der ersten belasteten Normalstufe erreichte das
Sekantenverfahren sein internes Zeitlimit, worauf der bestehende
Newton-Pfad übernahm. Die Patch-Endresiduen bestanden alle Prüfungen.
Im Fahrvergleich stieg die größte normierte Kontaktmomentabweichung
zur regulären Rechnung von 39,16 auf 44,50 %. Diese Anordnung bleibt
im Labor.
[Thread-Pool-Kaltlauf](../../tyres/output/ultra-fast-normal-overlap/cold-result.json) ·
[Fahrvergleich](../../tyres/output/ultra-fast-normal-overlap/full-pair-with-drive.json)

Auch bei gestaffeltem Start von vier Tangential-Arbeitsprozessen
lagen alle 100 Vorhersagen rechtzeitig vor. Der Kaltaufbau dauerte
97,65 s. Dieser Lauf enthielt bereits in der Strukturphase deutlich
längere Zeiten als die Vergleichsmessung. Seine Export-Hashes
entsprachen denen der ersten Thread-Pool-Variante.
[Gestaffelter Laborlauf](../../tyres/output/ultra-fast-staged-overlap/cold-result.json)

An zwei tatsächlich verwendeten Sport225-Tangenten zeigte die
symmetrische Komponente allein keinen Laufzeitvorteil. MATLAB Cholesky
benötigte für den belasteten Test 0,644 s zur Faktorisierung, gegenüber
0,371 s mit der bisherigen LU-Reihenfolge. Am unbelasteten Start
erfüllte die symmetrische Komponente die Voraussetzung der positiven
Definitheit nicht. Die Fourier-Vorkonditionierung erreichte dort das
Residuenziel in einer GMRES-Iteration. An der belasteten Tangente
benötigte sie bei einem gemessenen Kraftresiduum 75 Iterationen und
verfehlte die relative Toleranz von 10⁻⁶.
[MATLAB-Cholesky-Messung](../../tyres/output/ultra-linear-assay/matlab-chol.json) ·
[Belastete Sport225-Tangente](../../tyres/output/ultra-linear-assay/sport-5-terminal.json) ·
[MATLAB-Dokumentation zu chol](https://www.mathworks.com/help/matlab/ref/chol.html)

Auf der RTX 3060 multiplizierte MATLAB R2025b dieselben realen
dünnbesetzten Double-Matrizen um Faktor 3,36 bis 3,85 schneller, sobald
die Daten auf der GPU lagen. Das erste Übertragen dauerte im Test
125 ms, die beiden folgenden Übertragungen je rund 7 ms. MATLAB
meldete für die direkte Lösung mit den dünnbesetzten GPU-Arrays
`SparseMldivideNotSupported`. Der Messwert belegt den Vorteil der
Matrix-Vektor-Produkte auf dieser Hardware.
[GPU-Messung](../../tyres/output/ultra-linear-assay/gpu-probe.json) ·
[MATLAB-Dokumentation zu gpuArray](https://www.mathworks.com/help/parallel-computing/gpuarray.html)

Die experimentelle Überlappung einer angefangenen Patch-Publikation
mit dem nächsten C100-Test ließ Start- und Endzustände, Beobachtungen
und vollständige Exporte in den geprüften Serien unverändert. Vier
Normalfälle sparten 0,112 s, zehn Tangentialfälle 0,336 s. Die
Hochrechnung auf die 100 entsprechenden Sport225-Tests ergibt
3,03 s. Im vollständigen Kaltaufbau mit statischer Vorberechnung
steht diese Messung aus.
[Publikationsversuch und Belastungsgrenzen](../../tyres/output/ultra-patch-publication-pipeline/LAB.md)

Im anschließenden vollständigen MATLAB-Kaltaufbau mit statischer
Vorberechnung benötigte die überlappende Publikation mit acht Workern
97,95 s gegenüber 83,92 s beim synchronen Stand. Die summierte Dauer
der V6-Publikation unter Parallelbetrieb stieg von 5,49 auf 16,55 s.
Beide Artefakte und sämtliche geprüften Kanäle aller 21 Fahrprogramme
waren bytegleich. Die synchrone Publikation bleibt im veröffentlichten
Pfad. Der vollständige Laborlauf prüfte zudem einen manipulierten
Zwischenstand und eine falsche Reglerhistorie.
[Pipeline-Vollmessung und Fehlerproben](../../tyres/output/ultra-fast-publication-live-eight/LAB.md)

Ein kombinierter periodischer Fourier-Vorkonditionierer mit lokaler
Korrektur im tatsächlich belasteten Bereich wurde mit echten
Kraftresiduen auf zwei Konstruktionen geprüft. Die vier Sport225-
Einzelfälle bestanden jeweils den regulären C100-Entscheid. An den
ersten beiden Laststufen war die statische Rechnung schneller, an den
späteren geprüften Stufen geringfügig langsamer. Beim S7H bestanden
zwei belastete Fälle denselben C100-Entscheid. Der unbelastete Start
erforderte weiterhin den bekannten Rückfall. Die lokalen Messungen
belegen weder einen vollständigen Patchaufbau noch die beobachteten
Momentverläufe eines kompletten Fahrprogramms.
[Sport225-Einzelversuche](../../tyres/output/ultra-linear-assay/sport-nonlinear-modal-1.json) ·
[S7H-Einzelversuche](../../tyres/output/ultra-linear-assay/slick-nonlinear-modal-1.json)

Im anschließenden begrenzten S7H-Aufruf verwendeten beide Varianten
denselben authentifizierten Strukturstand. Der modale Kandidat
bestätigte 18 Patchtests, davon 16 nach jeweils 100 regulären
C-Schritten. Zwei Lastanfänge fielen zurück. Die ersten drei Tests
wurden mit den vorhandenen regulären Endzuständen verglichen. Die
größte Abweichung der resultierenden Normalkraft betrug 0,220 N,
entsprechend 0,0102 %. Die Bezugsgrößen der statischen Momente lagen
nahe null. Hier betrug die größte absolute Änderung 1,49 × 10⁻⁷ Nm.
Der Gegenlauf und die modale Variante endeten mit
wiederaufnehmbaren Zwischenständen. Der Voll- und Fahrvergleich
stehen für die modale Variante aus.
[Begrenzter modaler Patchlauf und gematchte Komponenten](../../tyres/output/ultra-fast-modal-wide/matched-slick-first-three.json)

Eine getrennte generische Strukturprobe auf demselben S7H-Raster
hielt die tatsächlichen Übergänge der Rotationsberechnung an vier
Tetraedern ein. Der Kaltaufbau der vollständigen Struktur dauerte
18,87 statt 36,33 s. Der bisherige 12.900-Schritte-Rückfall bestand
den nativen Regler nach 100 Schritten. 39 von 40 Ringantworten waren
identisch. Bei derselben Referenzbewegung ergab der verbleibende
Fall 1,428 % Abweichung in Fy/Fz und 0,00662 % in My/Mz. Diese
Strukturvariante bleibt im Labor.
[S7H-Strukturversuch](../../tyres/output/ultra-structure-modal-reduction/branch-study.md) ·
[Kraft-, Moment- und Matrixvergleich](../../tyres/output/ultra-structure-modal-reduction/branch-grid-scope.json)

## Direkte Übergabe der Patch-Zustandsfelder an C

Ultra-Fast verwendet für gewählte Gleichgewichtskandidaten dieselben
Float64-Felder für die Prüfwerte und als Eingabe der unveränderten
nativen C-Bestätigung. Nicht passende Array-Formate verwenden die
bisherige Konvertierung. 24 gekreuzte Proben auf Sport225 und S7H
lieferten bitgleiche C100-Zustände und Reglerwerte.
[Puffer- und Controllerprüfung](../../tyres/output/ultra-c100-critical/handoff.py)

In der aufeinanderfolgenden Acht-Worker-Messung sank der vollständige
Sport225-Kaltaufbau von **85,24 auf 82,17 s**. Die C100-Bestätigungen
benötigten insgesamt 9,79 statt 10,98 s. Der erste Lauf der neuen
Quelle mit Nebenlast benötigte 87,29 s. TGM und Runtime52 aller
drei Aufrufe stimmen mit dem bisherigen veröffentlichten
Ultra-Fast-Stand bytegleich überein. Alle Patch-Endresiduen wurden
bestätigt und der Vergleich zur regulären Rechnung in 21 Fahrprogrammen
lieferte dieselben Werte. Die 82,17 s entsprechen 19,01 % der
historischen 432,222 s.
[Paarmessung](../../tyres/output/ultra-fast-array-pair-after/timing-comparison.json) ·
[Erster Aufruf mit Nebenlast](../../tyres/output/ultra-fast-array-handoff-eight/cold-result.json) ·
[Vollvergleich](../../tyres/output/ultra-fast-array-pair-after/full-pair-with-drive.json)

Vier ältere vollständige Patchketten und die neue Kette ließen sich
erneut mit denselben TGM- und Runtime52-Hashes exportieren.
Im einzelnen Resident-Runner ergaben die Fortsetzung eines
archivierten V6-Checkpoints von 100 auf 200 Schritte und der
Nachfolgetest eines bei 13.400 Schritten konvergierten Vorgängers
dieselben physikalischen Zustandsbytes. 24 unabhängig geänderte
Identitäts- und Herkunftsfelder wurden abgewiesen.
[Archivexporte](../../tyres/output/ultra-fast-array-pair-after/archive-verified.json) ·
[Fortsetzungs- und Identitätsprüfungen](../../tyres/output/ultra-c100-critical/standalone-results/verified.json)

## GPU-Probe mit den tatsächlichen dreieckigen Patch-Faktoren

Die lokale cuSPARSE-Probe auf der RTX 3060 löste die geordneten
Sport225- und S7H-Systeme mit den aus SuperLU erzeugten FP64-Faktoren.
Am belasteten Sport225-Punkt dauerte ein GPU-RHS einschließlich
Kopien 11,91 ms, gegenüber 16,07 ms auf der CPU. Konvertierung,
Übertragung und GPU-Analyse kosteten zusammen 0,519 s. Daraus ergeben
sich auf diesem Aufbau etwa 125 RHS pro Faktor bis zur Kostengleichheit.
Im Sechs-RHS-Test lag die Grenze bei rund 29 Gruppen pro Faktor, während
das getrennte Broyden-Labor über zehn Originalfaktoren insgesamt 97
Gruppen benötigte. Die relative Abweichung der ausgewerteten linearen
Lösungen lag unter 2 × 10⁻¹³. Die Probe betraf den linearen Löser und
keinen vollständigen Patchaufbau.
[Einzel-RHS Sport225](../../tyres/output/ultra-linear-assay/sport-5-terminal-cuda0.json) ·
[Sechs RHS Sport225](../../tyres/output/ultra-linear-assay/sport-5-terminal-cuda0-csr-6rhs.json) ·
[Sechs RHS S7H](../../tyres/output/ultra-linear-assay/slick-3-terminal-cuda0-csr-6rhs.json) ·
[NVIDIA cuSPARSE 12.2](https://docs.nvidia.com/cuda/archive/12.2.0/cusparse/index.html#cusparsespsv)

## Generischer Ausweichstart für große Patch-Netze

Im S7H-Labor blieb der geprüfte Strukturstand identisch. Nach einem
verworfenen modalen Newton-Versuch am Beginn einer Normalreihe verwendet
die Variante die aus dem jeweiligen Strukturraster berechnete
Profilverschiebung als zweiten Start. Die beiden Lastanfänge, die im
ersten modalen Lauf 14.200 und 13.600 reguläre Schritte benötigt hatten,
bestanden jetzt nach je 100 Schritten. Der begrenzte Aufruf bestätigte
insgesamt 22 Patchtests, davon 21 mit der C100-Bestätigung. Gegenüber
den regulären Endzuständen der ersten drei Fälle betrug die größte
Änderung der resultierenden Normalkraft 0,220 N und der größte
komponentenweise Prozentfehler 0,0331 %. Die geprüften Momentreferenzen
lagen nahe null. Die größte absolute Änderung betrug 1,48 × 10⁻⁷ Nm.
Die 110er-Kette und der anschließende Fahrvergleich bleiben für diesen
Laborpfad offen.
[Zielgleichungen und Komponentenvergleich](../../tyres/output/ultra-fast-modal-wide-seeded/matched-slick.json)

## Wiederverwendbare Arbeitsbereiche für Normalvorhersagen

Ultra-Fast kann die optional gebaute x64-DLL
`rf2_qsa_patch_static_pool.dll` mit geprüftem Buildmanifest verwenden.
Ein Arbeitsbereich bleibt höchstens für sechs quellengebundene
Zustände innerhalb einer berechneten Grenze von 320 MiB erhalten.
Bei Wiederverwendung müssen Geometrie, Materialdaten und übrige
Eingaben bytegleich sein. Nur die Lage der Kontaktebene wird
neu gesetzt. Fehlt die DLL oder scheitert die Eignungsprüfung, bindet
die Rechnung den bisherigen statischen CPU-Arbeitsbereich pro Ziel.
Die reguläre C-Bestätigung entscheidet weiterhin über die Abnahme.

Mit acht CPU-Workern und paralleler Vorbereitung der Tangentialfälle
verkürzte sich ein vollständiger Sport225-Kaltaufbau von **82,17 auf
79,55 s**. Die Normalvorhersagen benötigten **15,11 statt 18,51 s**.
Alle 40 Struktur- und 110 Patchtests wurden abgeschlossen. Jeder
Patchtest bestand nach 100 C-Schritten. TGM und Runtime52 sind
bytegleich zum vorigen Ultra-Fast-Stand. Der unabhängige Vergleich
zur regulären Rechnung lieferte dieselben strukturellen und
Patch-Abweichungen sowie dieselben 21 Fahrprogrammvergleiche.
Sechs vollständige Ketten wurden mit identischen Export-Hashes
erneut exportiert. Die Prüfung deckte auch die Zulassung des
vorherigen Archivs ohne optionale DLL ab.
[MATLAB-Kaltlauf](../../tyres/output/ultra-fast-static-pool-eight/cold-result.json) ·
[Vollvergleich](../../tyres/output/ultra-fast-static-pool-eight/full-pair-with-drive.json) ·
[Archiv- und Ausweichprüfung](../../tyres/output/ultra-fast-static-pool-eight/archive-verified.json)

Die Bindung der 60 Sport225-Normalvorhersagen dauerte in der separaten
Probe 1,01 statt 4,40 s. Kräfte, Kontaktbeiträge und native Zustandsfelder
waren bei allen 60 Zielen bitgleich. Für S7H ergaben 18 geprüfte Ziele
ebenfalls bitgleiche Ergebnisse, mit neun regulären Einzelbindungen
wegen der Speichergrenze. Das vollständige Zeitmaß liegt für Sport225
bei 18,40 % der historischen 432,222 s. Für andere Konstruktionen liegen
bisher Teilmessungen vor.
[Sport225-Komponentenprobe](../../tyres/output/ultra-persistent-static/sport-production.json) ·
[S7H-Komponentenprobe](../../tyres/output/ultra-persistent-static/s7h-production.json)

## Parallele Normalvorhersagen mit unveränderten Faktoren

Im separaten Laborlauf binden die Lastfälle ihre eigenen nativen
Arbeitsbereiche, bevor die jeweilige Netzvorlage aus dem Cache
verdrängt werden kann. Pro Tiefe verwenden bis zu vier Aufgaben den
unveränderten LU-Faktor gemeinsam. Jede Aufgabe verwendet einen
privaten nativen Arbeitsbereich. Die Arbeitsgruppen teilen die freien
CPU-Worker unter sich auf. Die zwei separaten Tangentialprozesse
werden dabei mitgezählt. Während der Normalvorhersage sind beide
OpenBLAS-Bibliotheken auf einen Thread je Aufruf begrenzt. Getestet
wurde das per Hash geprüfte Windows-x64-Wheel von SciPy 1.18.1.
[Wrapper des getesteten SciPy-Stands](https://raw.githubusercontent.com/scipy/scipy/e4e854eaa8f18d807cd3496028e257e36caa93cc/scipy/sparse/linalg/_dsolve/_superluobject.c) ·
[Dreieckslösung im getesteten SuperLU-Stand](https://raw.githubusercontent.com/scipy/scipy/e4e854eaa8f18d807cd3496028e257e36caa93cc/scipy/sparse/linalg/_dsolve/SuperLU/SRC/dgstrs.c)

Auf dem AMD Ryzen 7 5800X benötigten die 60 Normalvorhersagen
**9,24 statt 15,11 s**. Der vollständige Sport225-Kaltaufbau
benötigte **75,17 statt 79,55 s**. Die ersten Laborbindungen,
die alle Lastfälle vorab vorbereiteten, fielen auf die serielle
Vorhersage zurück und benötigten 82,09 s. Das anschließende
Binden während der Vorbereitung aktivierte die Parallelisierung
für alle zehn Tiefen. Alle 110 C100-Startkoordinaten, physikalischen
Endzustände und Beobachtungsdaten waren im schnelleren Lauf
bytegleich. Die Zustandsdateien unterscheiden sich im
Identitätsfeld für die jeweiligen Recheneinstellungen. TGM und
Runtime52 blieben bytegleich. Die Abweichungen zur regulären
Rechnung stimmen im Raster und in allen 21 Fahrprogrammen mit
dem veröffentlichten Lauf überein. Dieser Parallelpfad ist
ein Laborstand. Die 75,17 s entsprechen 17,39 % der historischen
432,222 s.
[MATLAB-Kaltlauf](../../tyres/output/ultra-fast-pooled-rhs-stream-bind/cold-result.json) ·
[Vergleich der 110 Zustände](../../tyres/output/ultra-fast-pooled-rhs-stream-bind/matched-state-identities.json) ·
[Vollvergleich](../../tyres/output/ultra-fast-pooled-rhs-stream-bind/full-pair-with-drive.json)

In der Produktionsanbindung für den dedizierten MATLAB-Kommandoaufruf
dauerte der Sport225-Kaltaufbau **75,29 s**, gegenüber **79,55 s**
mit serieller Normalvorhersage und demselben Acht-Worker-Budget. Alle
60 Vorhersagen liefen parallel über die zehn Tiefen und benötigten
insgesamt **9,19 statt 15,11 s**. Jeder der 110 Patchtests bestand
erneut nach 100 C-Schritten. Der Tabellenausgang und die Abweichungen
zur regulären Rechnung in 21 Fahrprogrammen entsprachen dem
veröffentlichten seriellen Stand. Sieben vollständige Ketten wurden
mit ihren ursprünglichen Export-Hashes erneut exportiert.

Der Prozess verwendet die serielle CPU-Vorhersage bei anderer
Bibliothekskennung, zu geringem Workerbudget oder unpassenden
Arbeitsbereichen. Prüfung und Rückgabe der OpenBLAS-Workerzahlen
erfolgen im dedizierten Prozess. Der Parallelpfad bindet seinen
Runtime-Fingerprint und seine Quellidentitäten an den Patchjob.
[Produktions-Kaltlauf](../../tyres/output/ultra-fast-normal-parallel-release/cold-result.json) ·
[Vollvergleich](../../tyres/output/ultra-fast-normal-parallel-release/full-pair-with-drive.json) ·
[Archiv- und Ausweichprüfung](../../tyres/output/ultra-fast-normal-parallel-release/archive-verified.json) ·
[Prüfung der nativen Übergabe](../../tyres/output/ultra-rhs-original-factor/production-smoke.json)

Mit sechs Patch-Workern und acht Struktur-Workern dauerte derselbe
Kaltaufbau 79,57 s. Seine Normalvorhersagen benötigten 11,19 s.
Alle 110 bestätigten Startkoordinaten, TGM und Runtime52 waren
bytegleich zum Lauf mit acht Patch-Workern. Die vorhandene
MATLAB/C-Schnittstelle begrenzt beide Workerzahlen auf acht.
[Kaltlauf mit sechs Patch-Workern](../../tyres/output/ultra-fast-normal-parallel-6workers/cold-result.json)

## Einzelprobe zu Faktorpräzision und Reihenfolge

Auf zwei Sport225-Tangenten und einer größeren S7H-Tangente
verkürzte Binary32 die Faktorisierung von etwa 0,38–0,89 s auf
0,26–0,59 s. Eine einzelne Anwendung auf die gemessenen Kraftvektoren
erreichte relative lineare Residuen von 1,70 × 10⁻⁵ bis 8,82 × 10⁻⁵.
Ein Korrekturschritt mit dem Binary64-Residuum senkte sie auf
2,91 × 10⁻⁹ bis 2,16 × 10⁻⁸ und benötigte mehr Rechenzeit als
der bisherige Binary64-Rückwärtsschritt. MATLABs verschachtelte
Zerlegung auf dem Knotengraphen verkürzte die einzelne S7H-Lösung
von 31,4 auf 27,7 ms. Für die Aufbereitung der Reihenfolge und
die Faktorisierung kamen zusammen 0,23 s hinzu. Die Messung
benutzte vorhandene Tangenten und Kraftvektoren.
[Präzisionsprobe](../../tyres/output/ultra-mixed-precision/results.json) ·
[Reihenfolgeprobe](../../tyres/output/ultra-mixed-precision/ordering.json) ·
[MATLAB-Dokumentation zu dissect](https://www.mathworks.com/help/matlab/ref/dissect.html)

## Temperaturabhängige Patch-Netze

Eine vergrößerte Cachegrenze nach dem ersten Patchtest veränderte
die gemessene Aufbauzeit der Patch-Arbeitsbereiche im Vollaufbau
kaum. Der kombinierte Versuch mit dem Beobachtungsschreiber
benötigte 78,10 s bei bytegleichen TGM- und Runtime52-Exporten.
Eine genaue Prüfung der ersten Normalvorhersage ergab, dass ein
benötigtes Netz bereits vor diesem Hook verdrängt wird. Ein früher
Hook am ersten tatsächlich erzeugten nativen Netz erhielt den
Besitzer bei allen sieben geprüften Zugriffen. Die zusätzlichen
nativen Felder belegten 17.755.424 Byte.
[Vollaufbau mit spätem Hook](../../tyres/output/ultra-fast-thermal-observer-eight/cold-result.json) ·
[Zugriffsfolge und Speicherprüfung](../../tyres/output/ultra-source-overlap/trace-first.json)

Der frühe Hook leitet die benötigten Temperaturzustände aus dem
tatsächlichen Patch-Raster und die Kosten aus den nativen Feldern
des ersten aufgebauten Netzes ab. Er hält höchstens 32 MiB zusätzliche
native Felder pro Sitzung. Im vollständigen MATLAB-Vergleich mit acht
Patch- und acht Struktur-Workern sank die Zeit von **74,90 auf 71,13 s**.
Die Patch-Solverphase sank von 42,09 auf 38,30 s. Alle 110 Patchtests
bestanden jeweils nach 100 C-Schritten. Beide Exporte waren bytegleich.
[Kaltlauf mit frühem Netzcache](../../tyres/output/ultra-fast-observer-early-cache-eight/cold-result.json) ·
[Vollvergleich](../../tyres/output/ultra-fast-observer-early-cache-eight/full-pair-with-drive.json) ·
[Archiv- und Ausweichprüfung](../../tyres/output/ultra-fast-observer-early-cache-eight/archive-verified.json)

## Patch-Beobachtungen in einem Kodierdurchlauf

Bei bestätigten Ultra-Fast-Kandidaten kann CPython ab 3.14
die Beobachtung in einem Durchlauf kodieren. Der Writer prüft
den SHA-256-Digest über die gerade geschriebenen Bytes vor der
atomaren Veröffentlichung. Ältere Python-Versionen und
reguläre Patchtests verwenden den bisherigen Writer. In der
separaten Probe stimmten 110 Sport225- und drei S7H-Dateien
mit der bisherigen Ausgabe byteweise überein. Prozessabbrüche
erhielten den letzten gültigen Wiederaufnahmepunkt.

Mit ausschließlich dieser Änderung sank die Beobachtungszeit
im vollständigen Sport225-Aufbau von **2,26 auf 1,16 s**.
Der Kaltaufbau dauerte **74,90 s** gegenüber **75,29 s**.
Alle 110 Patchtests bestanden erneut nach je 100 C-Schritten.
Die beiden Exporte waren bytegleich, und die gemessenen
Abweichungen zur regulären Rechnung in 21 Fahrprogrammen
stimmten mit denen des vorherigen Stands überein.
[MATLAB-Kaltlauf](../../tyres/output/ultra-fast-observer-eight/cold-result.json) ·
[Vollvergleich](../../tyres/output/ultra-fast-observer-eight/full-pair-with-drive.json) ·
[Archiv- und Ausweichprüfung](../../tyres/output/ultra-fast-observer-eight/archive-verified.json) ·
[Writer- und Fehlerprüfungen](../../tyres/output/ultra-patch-publication-byteexact/overlay-checks.json)

## Binäre Zustände für bestätigte Ultra-Fast-Patches

Bestätigte Ultra-Fast-Tests können die unveränderten binären
Float64-Felder des C-Kerns als `state.bin` speichern. Das Manifest
verknüpft die Payload und die Steuerdaten weiterhin mit dem
Quellmodell, den Einstellungen und dem SHA-256-Digest. Der Leser
akzeptiert weiterhin die bisherige gzip-Payload. Unvollständige
oder reguläre Tests und Zustände außerhalb der unterstützten
Größe verwenden den bisherigen Schreiber.

Mit dem frühen Netzcache und dem Binärformat dauerte der
Sport225-Kaltaufbau **66,79 statt 71,13 s**. Die Zeit für
Patch-Checkpoints sank von **6,02 auf 3,65 s**. Die 40
Strukturtests und 110 Patchtests wurden vollständig bestätigt.
TGM und Runtime52 waren bytegleich. Alle 110 binären Payloads
ließen sich mit der ursprünglichen Provenienz wieder zu den
exakten gzip- und Kontrollbytes des vorigen Laufs kodieren.
Der Vergleich zur regulären Rechnung lieferte dieselben
Abweichungen in allen 21 Fahrprogrammen. Eine klassische
gzip-Wiederaufnahme bei Schritt 40 nach einem binären
Vorgänger führte zu denselben Regler- und Zustandsdaten
wie der durchgehende Lauf bis Schritt 80.
[Kombinierter Kaltlauf](../../tyres/output/ultra-fast-cache-binary-eight/cold-result.json) ·
[Vollvergleich](../../tyres/output/ultra-fast-cache-binary-eight/full-pair-with-drive.json) ·
[Alle 110 Rückkodierungen](../../tyres/output/ultra-fast-cache-binary-eight/binary-roundtrip.json) ·
[Teil-Wiederaufnahme](../../tyres/output/ultra-fast-cache-binary-eight/partial-resume.json) ·
[Archiv- und Ausweichprüfung](../../tyres/output/ultra-fast-cache-binary-eight/archive-verified.json)

Die gekreuzte Stichprobe aus vier Sport225- und einem
S7H-Zustand ergab eine vollständig identische Dekodierung.
Die mediane Schreibzeit der Sport225-Stichprobe sank von
38,12 auf 18,23 ms je Zustand. Ein separat geprüfter
einmaliger Lesevorgang für die vier Dateien brachte auf dem
älteren Stand 74,47 s gegenüber 74,90 s und blieb ein
Laborversuch.
[Schreib- und Fehlerprobe](../../tyres/output/ultra-binary-checkpoint/results.json) ·
[Separater Leseversuch](../../tyres/output/ultra-fast-receipt-eight/cold-result.json)

## Teilzustände und C-Bestätigung

Eine separate Messung verglich Zustände nach 20, 50 und 100
regulären Schritten bei vier Sport225-Starts und einem R1-Start.
Der größte Vergleichswert bei Schritt 20 war eine Änderung der
Kontakt-Normalkraft um 0,00322 N. Das größte Moment um den
gemeinsamen Koordinatenursprung änderte sich um 0,000211 Nm.
Die vollständige Konvergenzentscheidung des bestehenden
Controllers fällt weiterhin bei Schritt 100. Die Teilzustände
belegen die beobachtete Entwicklung an fünf Startwerten.
[Zwischenzustände aus dem unveränderten C-Kern](../../tyres/output/ultra-c100-halo/boundary-probe.json)

Der vollständige Laborlauf mit kurzer nativer Bestätigung benötigte
**63,02 statt 66,79 s**. Die zehn MID-Anker behielten ihre
100 Schritte. Die übrigen 100 Vorschläge erfüllten die Prüfung
bei Schritt 20. Das Raster enthielt somit 3.000 statt 11.000
tatsächlich ausgeführte Patchschritte. Die Regler-Historie folgte
dem Ist-Zähler von 25.600 bis 28.600. Drei erzwungen abgelehnte
Kurzversuche rechneten im selben nativen Arbeitsbereich bis
Schritt 100 weiter und erreichten regulär bitgleiche Zustände.
Ein frischer Prozess konnte die Einstellungen und die Historie
eines C20-Vorgängers wieder aufnehmen.
[Kaltlauf](../../tyres/output/ultra-short-gate-eight/cold-result.json) ·
[Schritt- und Herkunftsprüfung](../../tyres/output/ultra-short-gate-eight/ledger.json) ·
[Wiederaufnahme](../../tyres/output/ultra-short-gate-eight/restart.json)

Die unabhängige Rekonstruktion bestätigte 110 Patch-Endresiduen
und beide Tabellenexporte. Gegenüber dem bisherigen Ultra-Fast
mit C100 ergaben sich in den 21 Fahrprogrammen die folgenden
größten absoluten komponentenweisen Unterschiede. Die
entsprechenden Referenzspitzen stammen aus jeweils demselben
Test und Kanal.

| Größe | Größte absolute Änderung | Referenzspitze |
|---|---:|---:|
| Kontaktkraft | 0,01440 N | 1.970,93 N |
| Kontaktmoment | 0,00337 Nm | 335,39 Nm |
| Nabenkraft | 0,00725 N | 2.031,36 N |
| Nabenmoment | 0,00173 Nm | 422,08 Nm |

TGM und Runtime52 änderten sich. Die reguläre Vergleichsrechnung
und die Ultra-C100-Referenz verwendeten ihre jeweiligen
vollständigen nativen Bestätigungen. Die Zahl aktiver Kontakte
war in allen verglichenen Fahrprogrammen gleich. Die
Spitzenabweichungen der Kontakt- und Nabenkanäle gegenüber der
regulären Referenz waren in beiden Ultra-Fast-Läufen nahezu gleich.
[Direkter Vergleich zur Ultra-C100-Referenz](../../tyres/output/ultra-short-gate-eight/compare-ultra100-with-drive.json) ·
[Vollvergleich zur regulären Rechnung](../../tyres/output/ultra-short-gate-eight/full-pair-with-drive.json) ·
[Abgleich je Fahrprogramm und Komponente](../../tyres/output/ultra-short-gate-eight/matched-regular-audit.json)

## Optionen der dünnbesetzten Faktorisierung

Auf zwei Sport225-Tangenten brachten geänderte SuperLU-Panelgrößen
bei Binary64 keinen praktisch relevanten Vorteil. Auf der
größeren S7H-Tangente sank die Dauer einzelner Lösungen von
27,27 auf etwa 25,28 ms. Die Ergebnisse wichen in den untersten
Bits ab. Bei wechselnden Paneloptionen endete der Prozess
mit einer Zugriffsverletzung. Der Versuch blieb getrennt
von der veröffentlichten Faktorisierung.
[Rohwerte zur Panelgröße](../../tyres/output/ultra-mixed-precision/panels.json) ·
[SciPy-Dokumentation zu splu](https://docs.scipy.org/doc/scipy/reference/generated/scipy.sparse.linalg.splu.html)

## Native Massenberechnung beim Strukturaufbau

Eine optionale Windows-x64-Bibliothek summiert die Volumen- und
Massenbeiträge der Tetraeder in der Reihenfolge des vorhandenen
Python-Konstruktors. Geometrie, Dichte und Netzgröße stammen aus
dem eingelesenen TGM. Ist die Bibliothek nicht verfügbar oder
passt das Netz nicht zum nativen Aufbau, übernimmt Python.
Die Plies und Verbindungen werden weiterhin vom gemeinsamen
Quellkonstruktor aufgebaut.

| Vergleich | Bisher | Mit nativer Massenberechnung |
|---|---:|---:|
| Sport225, 40 Strukturbeobachtungen | 9,442 s | 7,770 s |
| R1, drei Achsfälle und 200 Schritte regulärer C-Rückfall | 10,607 s | 8,066 s |
| Sport225, Strukturinitialisierung im vollständigen MATLAB-Lauf | 2,948 s | 1,464 s |
| Sport225, kompletter MATLAB-Kaltlauf mit 110 Patchtests | 66,792 s | 67,518 s |

Strukturzustände und Beobachtungen stimmten in den gepaarten
Teilrechnungen bitweise überein. Im vollständigen Lauf waren
TGM und Runtime52 bytegleich. Die nachgelagerte Patchlösung
dauerte dort 39,48 statt 37,56 s. Die Einzelmessungen des
Gesamtablaufs zeigen damit keine Gesamtersparnis für diese
Änderung allein.
[Strukturmessungen und Rückfallprüfung](../../tyres/output/ultra-source-mass/README.md) ·
[Vollständiger MATLAB-Kaltlauf](../../tyres/output/ultra-fast-source-mass-eight/cold-result.json)

## Kombinierter MATLAB-Kaltlauf

Mit nativer Massenberechnung und ausdrücklich aktivierter
`shortPatchConfirmation` dauerte der vollständige Sport225-Kaltlauf
**61,881 s**. Er nutzte acht Patch- und acht Strukturworker auf einem
Ryzen 7 5800X. Alle 40 Strukturbeobachtungen und 110 Patchtests wurden
abgeschlossen. Zehn Patchtests liefen über 100 Schritte, 100 über
20 Schritte. Die Exportdateien waren bytegleich mit den Exporten
des oben dokumentierten 63,02-s-Laufs mit kurzer Bestätigung.
Der zuletzt veröffentlichte Ultra-Fast-Lauf mit C100 benötigte
66,792 s. Die Kombination sparte in diesem Vergleich 4,91 s.
Bis zum Ziel von 43,222 s fehlen 18,659 s.

Der unabhängige Prüflauf rekonstruierte die Exportdateien beider
Vollrechnungen bytegleich aus ihren jeweiligen Zuständen und
verglich die 21 Fahrprogramme mit der regulären Fast-Referenz.
Drei reguläre Altarchive ergaben beim Wiederexport ihre früheren
Dateien bytegleich. Bei fehlender Kurzbestätigungsbibliothek
wurde der C100-Pfad mit derselben regulären Patch-Identität
gewählt. Zwei mit dem Altstand geschriebene 20- und
40-Schritt-Teilzustände wurden in frischen Prozessen fortgesetzt.
Beide Fortsetzungen reproduzierten Zustand und Historie der
direkten Rechnung mit dem Altstand bitweise.
[Kaltlauf und Phasenzeiten](../../tyres/output/ultra-fast-source-mass-short-eight/cold-result.json) ·
[Unabhängiger Vollvergleich](../../tyres/output/ultra-fast-source-mass-short-eight/full-pair-with-drive.json) ·
[Wiederexport und Rückfallprüfung](../../tyres/output/short-confirmation-review/archives.json) ·
[Wiederaufnahme alter Teilzustände](../../tyres/output/short-confirmation-review/partial.json)

Ein weiterer MATLAB-Kaltlauf mit dem finalen Python-Checkout und
dem vollständig neu gebauten nativen Paket dauerte **68,905 s**.
Vier tangentiale Vorschläge waren beim Abruf durch den Vordergrund
noch nicht verfügbar. Damit nutzten 96 Tests C20 und 14 Tests C100.
Die eigentliche Patchlösung stieg von 32,94 auf 39,95 s.
Dieser Wiederholungslauf zeigt, wie stark die Gesamtersparnis
von der rechtzeitigen Bereitstellung der Vorschläge abhängt.
Mit demselben Paket und C100 für alle 110 Patchtests dauerte
der Kaltlauf **69,154 s**. Die Differenz von 0,249 s entspricht
rund 0,36 % der Gesamtlaufzeit. In diesem Paar sank die native
Patcharbeit von 11.000 auf 3.320 Schritte. Der Vorsprung von
4,91 s aus der ersten Messreihe bestätigte sich hier nicht.
Der unabhängige Wiederexport reproduzierte auch diese Dateien.
Die maximalen normierten Kraft- und Momentabweichungen über
die 21 Fahrprogramme gegenüber der regulären Fast-Referenz
blieben praktisch gleich.
Im direkten Vergleich mit C100 aus demselben Paket betrugen
die größten absoluten Änderungen pro Fahrprogramm und Komponente
0,01308 N bei der Kontaktkraft und 0,00326 Nm beim Kontaktmoment.
Die Spitzen der zugehörigen C100-Komponenten betrugen 1.954,58 N
und 359,32 Nm. Für Nabe waren es 0,00820 N und 0,00124 Nm bei
Referenzspitzen von 3.081,34 N und 398,35 Nm.
[Wiederholung mit neuem Build](../../tyres/output/ultra-fast-short-release-eight/cold-result.json) ·
[C100-Kontrolllauf mit demselben Paket](../../tyres/output/ultra-fast-c100-release-eight/cold-result.json) ·
[Unabhängiger Vollvergleich](../../tyres/output/ultra-fast-short-release-eight/full-pair-with-drive.json) ·
[Direkter Vergleich mit C100 aus demselben Paket](../../tyres/output/ultra-fast-short-release-eight/same-package-c100-pair-with-drive.json) ·
[Abweichungen je Komponente](../../tyres/output/ultra-fast-short-release-eight/matched-regular-audit.json)
