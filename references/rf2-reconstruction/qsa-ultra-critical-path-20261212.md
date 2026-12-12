# Sport225 Ultra-Fast auf dem Ryzen 7 5800X

Ziel der MATLAB-Kaltmessung ist ein Median von höchstens 43,222 s für
40 Strukturtests, 110 chronologische Patchtests und die beiden Exporte.
Die Uhr in MATLAB startet unmittelbar vor `tyreBuild`. Die separate
Launcherzeit enthält auch den Start der MATLAB-Sitzung. Jeder Lauf erhält
ein neues Build-Verzeichnis und startet aus der Quell-TGM.

## Messaufbau

Die Baseline verwendet den Python-Stand
`2f3fec66c9d760922b9219b631a8026cb71e3141` und das unveränderte native
Release-Paket beider historischen Referenzläufe. Der SHA-256-Wert des
Kerns ist `7c06462b5ad5f1dcdecc77caf5fb74831feb08fe0d5ad4b374d40f0c81ea9f05`.
Dieses Paket enthält keine analytische Tangenten-DLL. Rechner und Software
sind Ryzen 7 5800X mit 8 Kernen und 16 Threads, MATLAB R2025b und Python
3.14.3 mit NumPy 2.5.5 und SciPy 1.18.1. Die Baseline setzt acht Struktur-
und acht Patchlanes mit aktivierter statischer Vorberechnung ein.

Das Steam-Update vom 11.12.2026 ersetzte die mit der Baseline erwartete
ModMode-Datei. Der unveränderte Aufruf brach nach den 40 Strukturtests
mit der bestehenden PE-Hashprüfung ab. Die Wiederholungen verwenden
einen isolierten Loader für die beiden unveränderten Tabellen aus dem
authentifizierten lokalen Analysearchiv. Dessen ursprüngliche
`.rdata` wurde bei der Aufnahme unverändert übernommen. Beide Tabellen
sind auch in der neuen Steam-Datei bytegleich auffindbar. Die verketteten
3.856 Tabellenbytes haben SHA-256
`bd7c7b7c75c022bf3f432ece973c525c780ec62b57fe583713b7adcdbf7cc674`.
[Aufnahmeprotokoll](modmode-runtime-capture.json) ·
[Baseline-Konfiguration](../../tyres/output/ultra-critical-baseline-20261212/paired-archive-crt-02/configuration.json)

## Historische Messwerte

Der 69,154-s-C100-Lauf benötigte 11.000 native Patchschritte. Der
68,905-s-C20/C100-Lauf benötigte 3.320 Schritte. Ein historischer Lauf
mit 3.000 Schritten dauerte 61,881 s und verwendete ein anderes natives
Paket einschließlich der analytischen Tangenten-DLL. Beim historischen
Release-Paar brauchte die Patch-Solverphase 40,722 s mit C100 und 39,946 s
mit dem kürzeren Gate. Im schnellsten historischen Lauf waren es 32,936 s.
[Historische Messreihe](qsa-ultra-analytic-tangent-20261206.md)

| Verspätetes Ordinal | Case / Tiefe (nullbasiert) | Vordergrund-Solver mit Rückfall | Vordergrund-Solver im Release-C100-Kontrolllauf |
|---:|---:|---:|---:|
| 96 | 9 / 6 | 1,2222 s | 0,2115 s |
| 97 | 9 / 7 | 1,2828 s | 0,1876 s |
| 98 | 9 / 8 | 1,1912 s | 0,1799 s |
| 99 | 9 / 9 | 1,2018 s | 0,1467 s |
| **Summe** | | **4,8981 s** | **0,7258 s** |

Die Differenz von 4,1723 s ist aus den vier gepaarten Vordergrundwerten
abgeleitet. Die beiden Läufe meldeten je 40 fertige Hintergrundvorschläge,
5.323 Hintergrund-Kraftauswertungen und 46 Faktorisierungen. Im kürzeren
Lauf wurden 36 Vorschläge übernommen. Die vier Vordergrundrückfälle
verursachten 443 Kraftauswertungen und vier Faktorisierungen. Die
historische Aufzeichnung enthält keine individuellen Fertigstellungszeiten.
[C20/C100](../../tyres/output/ultra-fast-short-release-eight/cold-result.json) ·
[C100](../../tyres/output/ultra-fast-c100-release-eight/cold-result.json)

Im 68,905-s-Lauf lagen rechnerisch 28,958 s außerhalb des Patch-Solvers.
Die strukturierte Messung erfasste 7,938 s für Struktur einschließlich
Checkpoint, 1,018 s für Patch-Zulassung, 3,289 s für Patch-Setup,
3,965 s für Patch-Checkpoints, 1,238 s für Beobachtungen und 2,753 s für
Reduktion und Export. 8,829 s blieben in diesen historischen Kategorien
ohne Zuordnung. Der schnellste historische Lauf hatte einen Rest von
28,945 s außerhalb des Patch-Solvers.

## Timeline

`RF2_ULTRA_TIMELINE=1` erzeugt pro Build einen Ordner `timeline` neben
dem Endbericht. `chrome-trace.json` enthält die Prozess- und Threadspuren.
`critical-path.json` enthält die Zeitfenster und Kandidatenwerte. Die
prozessübergreifende Zeitbasis ist `monotonic_ns`. Der Slack ist der
Zeitpunkt der Vordergrundanforderung minus der Zeitpunkt, zu dem der
Hintergrund den Kandidaten fertig zur Verfügung gestellt hat. Negative
Werte kennzeichnen einen zu späten Kandidaten. Der Abruf der
Fertigmeldung und die Übernahme sind separat markiert.

Die Wandzeit pro Phase ist die Vereinigung ihrer beobachteten Intervalle.
Die CPU-Zeit eines Threads und die kumulierte CPU-Zeit eines Prozesses
werden separat erfasst. Verschachtelte Phasen und Vordergrund/Hintergrund
können sich überlappen. Laufzeitvergleiche verwenden die äußere
MATLAB-Messung mit deaktivierter Timeline.

## Wiederholte Baseline

| Modus | Vollständige Kaltläufe | Median | Minimum | Maximum | Populations-Standardabweichung | P90 |
|---|---:|---:|---:|---:|---:|---:|
| C100 | 5 | 68,945 s | 66,689 s | 69,823 s | 1,170 s | 69,722 s |
| C20/C100 | 5 | 68,397 s | 65,373 s | 82,735 s | 6,321 s | 77,270 s |

C100 bestätigte in jedem Lauf 40 Vorschläge und benötigte 11.000
Patchschritte. Beide Exporte stimmten in allen fünf Läufen bytegleich
mit der Release-Referenz überein. C20/C100 bestätigte 36 oder 37 Vorschläge
und benötigte 3.240 bis 3.320 Schritte. In allen fünf Läufen war Runtime52
bytegleich mit der historischen Kurzbestätigungsreferenz. Zwei Läufe mit
demselben Muster verspäteter Vorschläge erzeugten auch dieselbe TGM.
Der 82,735-s-Ausreißer bleibt in der Verteilung. Seine Exportphase
dauerte 10,661 s, und unmittelbar nach dem Lauf war der Rechner
zu 29,3 % ausgelastet. Der Median der Patch-Solverphase lag bei 40,539 s
für C100 und 37,512 s für C20/C100. Die jeweilige Differenz von
Gesamtlaufzeit und Solverphase lag im Median bei 28,406 s und 29,510 s.
[Einzelmessungen und Paketprüfsummen](qsa-ultra-critical-baseline-20261212.json)

## Gemessener kritischer Pfad vor der Änderung

Der separate C20/C100-Trace mit altem Scheduler dauerte 66,981 s aus
MATLAB. Die Patch-Solverintervalle umfassten 37,776 s. Die beiden
Hintergrundprozesse deckten mit ihrer Kandidatenarbeit eine
Wandzeitspanne von 44,510 s ab, davon lagen 30,699 s gleichzeitig in
Vordergrund-Solverintervallen. Die gesamte gemessene Prozess-CPU-Zeit
betrug 105,156 s im Vordergrund und 45,391 sowie 44,953 s in den
beiden Hintergrundprozessen. Die drei maximalen Working Sets betrugen
1.034 MiB, 585 MiB und 584 MiB je Prozess.

| Ordinal | Slack | Vordergrund-Rückfall | Hintergrund-Wandzeit | Hintergrund-Prozess-CPU | Überlappung desselben Tests |
|---:|---:|---:|---:|---:|---:|
| 97 | −1,012 s | 1,262 s | 1,796 s | 1,750 s | 1,013 s |
| 98 | −1,522 s | 1,352 s | 1,918 s | 1,891 s | 1,352 s |
| 99 | −1,829 s | 1,209 s | 1,804 s | 1,797 s | 1,183 s |

Ordinal 96 war in diesem Lauf rechtzeitig fertig. Die drei statischen
Hintergrundlösungen wurden nicht übernommen und meldeten zusammen
335 Kraftauswertungen und drei Faktorisierungen. Die 3,548 s Überlappung
mit dem jeweiligen Rückfall beschreiben beobachtete Doppelarbeit auf
verschiedenen Lanes. Die Phasen lassen sich nicht zu einer zusätzlichen
Wandzeit addieren. Die Arbeitszeiten für frühere Tiefe können außerdem
die Startgeometrie einer späteren Tiefe liefern.

| Phase in der Vordergrundspur | Wandzeit |
|---|---:|
| Struktur einschließlich Fortschrittsmeldungen | 8,198 s |
| Patch-Sitzung | 0,921 s |
| Patch-Vorbereitung | 3,116 s |
| Patch-Solver einschließlich Normalfall-Vorhersage und C-Bestätigung | 37,776 s |
| Davon Normalfall-Vorhersage | 8,434 s |
| Davon Sparse-LU-Faktorisierung | 7,087 s |
| Davon native Bestätigung einschließlich Materialisierung | 5,956 s |
| Checkpoint-Schreiben | 3,820 s |
| Beobachtung und Beobachtungsdatei | 1,215 s |
| Report-Schreiben | 1,315 s |
| Verifikation der Publikation | 4,336 s |
| Fortschrittsanzeige nach Patchtests | 1,227 s |
| TGM- und Runtime52-Export einschließlich erneuter Kettenprüfung | 2,597 s |

[Messlauf](../../tyres/output/ultra-critical-baseline-20261212/trace-before-fixed-c20-c100/run.json) ·
[Kandidaten-Slack und Phasen](../../tyres/output/ultra-critical-baseline-20261212/trace-before-fixed-c20-c100/jobs/tp12214a6f_aed3_4bc2_8d3f_91fef52bd148/timeline/critical-path.json) ·
[Chrome-Trace](../../tyres/output/ultra-critical-baseline-20261212/trace-before-fixed-c20-c100/jobs/tp12214a6f_aed3_4bc2_8d3f_91fef52bd148/timeline/chrome-trace.json)

Zwei weitere Vorher-Profile benötigten 64,337 und 66,229 s. In beiden
waren erneut die Ordinale 97–99 verspätet. Über alle drei Profile
lag der gemessene Slack von Ordinal 96 zwischen +0,385 und +0,558 s.
Seine Hintergrundrechnung dauerte 1,717 bis 2,146 s bei jeweils 112
Kraftauswertungen und einer Faktorisierung. Der historische
Vordergrund-Rückfall desselben Ordinals ist separat mit 1,222 s
gemessen. Für diesen älteren Lauf fehlt die Zeitbasis zur Zuordnung
der Doppelrechnung an Ordinal 96.
[Zweites Profil](../../tyres/output/ultra-critical-baseline-20261212/trace-before-profile-2/run.json) ·
[Drittes Profil](../../tyres/output/ultra-critical-baseline-20261212/trace-before-profile-3/run.json)

## Persistente Vorberechnung mit acht Lanes

Die Hintergrundprozesse starten während der Strukturphase und
initialisieren Python, SciPy und ihren eigenen nativen Kern. Nach
authentifizierter Struktur eröffnen sie private Patch-Sitzungen. Die
statische Rechnung beginnt nach Prüfung des veröffentlichten
Patch-0-Ankers. Freie Prozesse übernehmen die früheste noch nicht
beanspruchte Lastreihe. Die Einfederungsstufen einer Reihe bleiben
aufeinander aufgebaut. Ein verspäteter Vorschlag kann als Startgeometrie
für noch benötigte Nachfolger weitergerechnet werden. Ist die letzte
Anfrage der Reihe verstrichen, endet deren spekulative Rechnung.

| Vordergrund / Hintergrund | MATLAB-Wandzeit | Patch-Solver | Übernommen | Native Patchschritte |
|---:|---:|---:|---:|---:|
| 7 / 1 | 92,085 s | 63,789 s | 12 / 40 | 5.240 |
| 6 / 2 | 63,257 s | 35,546 s | 38 / 40 | 3.160 |
| 5 / 3 | 64,923 s | 37,573 s | 40 / 40 | 3.000 |
| 4 / 4 | 66,329 s | 39,705 s | 40 / 40 | 3.000 |

Alle vier Einzelmessungen verwendeten dasselbe Release-Paket und
ergaben vollständige Builds. Die 5/3- und 4/4-Exporte waren bytegleich.
Die 5/3-Zeit lag 3,474 s unter dem Median der fünf C20/C100-Baselines.
Bei 6/2 rechneten die Prozesse 38 der 40 Vorschläge fertig. Die beiden
übrigen Anfragen wurden regulär gelöst. Bei 7/1 waren 18 fertig
berechnete Punkte zu spät für ihre eigene Anfrage und dienten
als Startpunkte für Folgetiefen. Diese Messung weist 28 Rückfälle aus.
[7/1](../../tyres/output/ultra-critical-baseline-20261212/p0-release-bg1/run.json) ·
[6/2](../../tyres/output/ultra-critical-baseline-20261212/p0-release-bg2/run.json) ·
[5/3](../../tyres/output/ultra-critical-baseline-20261212/p0-release-bg3/run.json) ·
[4/4](../../tyres/output/ultra-critical-baseline-20261212/p0-release-bg4/run.json)

Der 5/3-Wiederholungslauf mit Trace dauerte 67,608 s und bestätigte
alle Vorschläge nach insgesamt 3.000 Patchschritten. Der Slack lag
zwischen 5,065 und 38,876 s, bei einem Median von 22,573 s. Beim
Aufbrauchen der Hintergrundaufträge wechselte die Zuteilung von 5/3
über 7/1 auf 8/0. Die Vordergrund-Solverintervalle dauerten 39,563 s.
31,634 s davon überlappten mit statischer Hintergrundarbeit.
Die Prozess-CPU-Zeit betrug 100,328 s im Vordergrund sowie
28,953, 43,672 und 29,125 s im Hintergrund. Das dort beobachtete
größte Working Set war 586 MiB je Prozess. Der C100-Kontrolllauf
mit 5/3 dauerte 70,927 s bei 11.000 Patchschritten und 40
übernommenen Vorschlägen. Seine beiden Exporte sind bytegleich zur
eingefrorenen C100-Referenz.
[5/3-Wiederholung](../../tyres/output/ultra-critical-baseline-20261212/p0-trace-bg3/run.json) ·
[Kandidaten-Slack und Ressourcen](../../tyres/output/ultra-critical-baseline-20261212/p0-trace-bg3/jobs/tp4e364ef0_6acc_4bcf_b52c_6258d484c2b9/timeline/critical-path.json) ·
[C100-Kontrolle](../../tyres/output/ultra-critical-baseline-20261212/p0-c100-bg3/run.json)

## Separate Probe mit analytischer Float64-Tangente

Das Release-Paket erhielt ausschließlich die bereits vorhandene
analytische Tangenten-DLL mit eigener Build-Datei. Der Release-Kern
behielt seinen Hash. Die DLL hat SHA-256
`1975c0a0ed638cf0755ee87b995b1d53feeecf551a07d50104ed6f4b897a0955`.
Bei 5/3 sank die Laufzeit in diesem Einzelpaar von 64,923 auf
62,393 s. Die Patch-Solverphase sank von 37,573 auf 35,495 s.
Die Hintergrundarbeit benötigte 1.231 statt 5.323 Kraftauswertungen
bei jeweils 46 Faktorisierungen. Mit 6/2 waren es 61,749 s insgesamt
und 33,090 s für den Patch-Solver. Beide Läufe bestätigten 40
Vorschläge mit 3.000 Patchschritten und erzeugten untereinander
bytegleiche Exporte. Die Exporte unterscheiden sich von der
Finite-Differenzen-Rechnung.
[5/3](../../tyres/output/ultra-critical-baseline-20261212/p1-tangent-bg3/run.json) ·
[6/2](../../tyres/output/ultra-critical-baseline-20261212/p1-tangent-bg2/run.json)

## Fahrvalidierung und verworfene Versuche

Der P0-Lauf mit dem Release-Paket und 5/3 Lanes bestand die unabhängige
Rekonstruktion aller 110 Patch-Endresiduen und den Wiederexport. Alle
252 verglichenen Kraft- und Momentkomponenten der 21 Fahrprogramme
waren zur eingefrorenen C20/C100-Referenz exakt. Die Fehler gegenüber
dem regulären Fast waren in allen 252 Komponenten genauso groß wie
im historischen Release-Vergleich. Die Obergrenzen in der Tabelle
gelten für die größte absolute punktweise Abweichung einer Komponente
im jeweiligen Programm. Die JSON-Auswertung führt auch normierte
Abweichungen und Komponenten mit einem Referenzpeak unter 1 % des
stärksten Peaks der entsprechenden Größe auf.

| Größe | P0 gegen Ultra-C100 | Analytische Tangente gegen Ultra-C100 | Grenze |
|---|---:|---:|---:|
| Kontaktkraft | 0,01307291 N | 0,01451478 N | 0,01308 N |
| Kontaktmoment | 0,00325128 Nm | 0,00330416 Nm | 0,00326 Nm |
| Nabenkraft | 0,00819435 N | 0,00645434 N | 0,00820 N |
| Nabenmoment | 0,00123463 Nm | 0,00133271 Nm | 0,00124 Nm |

Die analytische Variante überschritt auch im direkten Vergleich
mit der eingefrorenen C20/C100-Referenz die Grenzen für Kontaktkraft
und Nabenmoment. Gegenüber Fast nahmen 141 der 252 komponentenweisen
Fehler zu. Die Kontaktmasken der Patchtests und die Anzahl aktiver
Kontakte in den Fahrprogrammen stimmten bei beiden Varianten mit
der Referenz überein. Im C100-Kontrolllauf waren alle 40 Strukturtests,
110 Patch-Nutzlasten, Reglerdaten, Beobachtungen und beide Exporte
zum eingefrorenen C100 bytegleich. Der Vergleich lässt ausschließlich
die an den jeweiligen Lauf gebundenen Provenienzdigests aus.
[P0-Fahrvergleich](../../tyres/output/ultra-critical-baseline-20261212/physics-checks/p0-release-bg3-normalized-audit.json) ·
[Analytische Tangente](../../tyres/output/ultra-critical-baseline-20261212/physics-checks/p1-tangent-bg2-normalized-audit.json) ·
[C100-Bytevergleich](../../tyres/output/ultra-critical-baseline-20261212/p0-c100-payload-parity.json)

| Laborvariante | Vollständiger Aufbau | Patch-Solver | Befund |
|---|---:|---:|---|
| Dritte Tangential-Lane erst nach den MID-Ankern | 67,523 s | 37,987 s | 39 Vorschläge und 3.080 Schritte |
| MID-Vorgängerfaktor als Float64-Broyden-Start | 63,883 s | 36,041 s | Neun Versuche, neun Rückfälle auf eine neue Tangente |
| Adaptive Float64-Tangentialfortsetzung mit Achtstufen-Rückfall | 60,789 s | 32,624 s | 286 zusätzliche Kraftauswertungen und vier zusätzliche Faktoren gegenüber analytischem 6/2. Gleiche Exporte mit denselben Grenzwertüberschreitungen |
| Geschützte Einpasspublikation und exakte JSON-Ausgabe | 65,871 s | 38,646 s | 110 geschützte Aufnahmen, keine Ausweichaufnahme. Exporte wie P0 |
| Manifestgebundene native Masse bei Strukturzulassung | 65,375 s | 38,078 s | Admission und Export zusammen 0,822 s kürzer. Exporte wie P0 |

Durch die P2-I/O-Probe dauerte die Gesamtrechnung 0,948 s länger
als im gepaarten 5/3-Referenzlauf. Die native Massenberechnung in der
Zulassung brauchte insgesamt 0,452 s länger. Die isolierten
Teilzeitgewinne führten in diesen vollständigen Läufen zu keiner
gemessenen Gesamtersparnis. Beide Varianten blieben im Labor.
[Spätere Lane](../../tyres/output/ultra-critical-baseline-20261212/p0-delay-bg3/run.json) ·
[MID-Vorgängerfaktor](../../tyres/output/ultra-critical-baseline-20261212/p1-mid-f64/run.json) ·
[Adaptive Tangentialstufen](../../tyres/output/ultra-critical-baseline-20261212/p1-adaptive-f64/run.json) ·
[Einpasspublikation und JSON](../../tyres/output/ultra-critical-baseline-20261212/p2-io-bg3/run.json) ·
[Native Massenberechnung](../../tyres/output/ultra-critical-baseline-20261212/p2-native-mass-bg3/run.json)

Die begrenzte parallele Float64-Normalvorhersage mit einer privaten
Patch-Sitzung benötigte mit analytischer Tangente 69,927 s insgesamt
und 41,561 s im Patch-Solver. Sie übernahm 53 von 60 Normalvorschlägen.
Sieben Normaltests liefen regulär über 100 Schritte. Trotz 40
übernommenen Tangentialvorschlägen stieg die Gesamtzahl auf 3.560
Schritte. Die Variante blieb im Labor.
[Float64-Normalvorhersage](../../tyres/output/ultra-critical-baseline-20261212/p1-normal-f64/run.json)

Im Vorher-Trace umfasste die CSC-Konvertierung 1,909 s in der
Vereinigung aller Prozessspuren. Die zweite Konvertierung mit
Permutation umfasste 0,870 s. Beide Werte schließen überlappte
Hintergrundphasen ein. Die vorhandene Implementierung hält den
symbolischen Graphen an seiner Netzsignatur und benutzt die
vorbereiteten Quellfelder und privaten Normalfall-Workspaces erneut.
Die Zeit für statische Workspace-Bindungen und -Erzeugung lag im
Vordergrund bei 4,379 s. Für eine weitergehende symbolische oder
numerische Wiederverwendung ist die beobachtete CSC-Zeit allein
kein Nachweis eines End-to-End-Gewinns.

## Archiv, Wiederaufnahme und größere Netze

Das eingefrorene Kurzbestätigungsarchiv erzeugte mit der neuesten
Zulassung beide Exportdateien bytegleich. Der von 20 auf 40 Schritte
fortgesetzte Sport225-Zustand und seine Reglerdaten waren mit der
direkten 40-Schritte-Rechnung bytegleich. Eine geänderte Kopie der
Kontrolldatei wurde bei der Zulassung zurückgewiesen.

Der S7H-Ausschnitt hatte 40 authentifizierte Strukturtests. Bei
fehlendem bestätigten Patch-0-Anker wechselte er zum regulären
Solver und beendete fünf Patchtests. Die drei Tests mit archivierter
Referenz lieferten nach 14.200, 13.300 und 14.700 Schritten dieselben
physikalischen Zustandsbytes und Kontrolldaten. Der R1-Strukturausschnitt
reproduzierte drei abgeschlossene Achsfälle und den vollständigen
Zustand nach weiteren 200 Schritten im ersten regulären Vollnetzfall.
Diese Prüfungen beziehen sich auf die dokumentierten Ausschnitte.
[Archiv-, Resume-, Manipulations- und Rückfallprüfung](../../tyres/output/ultra-critical-baseline-20261212/integrity-regression/normalized-summary.json)

## Zehn Kaltläufe des geprüften P0-Stands

Commit `56bafd49223f43c180648c09a4a06b55a78530fd` lief zehnmal in
frischen MATLAB-Sitzungen mit dem unveränderten Release-Paket und der
C20/C100-Voreinstellung von 5/3 Patchlanes. Die Timeline war aus.
Jeder Lauf bestätigte alle 40 Strukturtests, alle 110 Patchtests und
40 von 40 Tangentialvorschlägen bei insgesamt 3.000 Patchschritten.
Die TGM- und Runtime52-Hashes waren in allen Läufen gleich und
entsprechen dem unabhängig fahrvalidierten P0-Lauf.

| Kennzahl | Ergebnis |
|---|---:|
| Median | **62,423 s** |
| P90 | 62,489 s |
| Minimum | 62,050 s |
| Maximum | 62,558 s |
| Populations-Standardabweichung | 0,146 s |
| Median der Patch-Solverphase | 35,789 s |
| Median der je Lauf berechneten Restzeit außerhalb des Patch-Solvers | 26,464 s |

Die zehn Einzelzeiten in Laufreihenfolge sind 62,449, 62,422, 62,446,
62,050, 62,408, 62,558, 62,171, 62,481, 62,424 und 62,301 s.
Vor den Aufrufen lag die gemessene Hostauslastung bei 1,18 bis 6,18 %.
Die Differenz zum Median der fünf C20/C100-Baselines beträgt 5,974 s
oder 8,73 %. Gegenüber dem geforderten Median fehlen 19,201 s.
Die Zielwerte für Patch-Solver und übrigen Ablauf werden um 12,567
und 6,464 s überschritten. Diese beiden Differenzen basieren auf
separaten Medianen.
[Zehn Einzelmessungen, Phasen und Prüfsummen](qsa-ultra-critical-final-p0-20261212.json)

Der nachgelagerte vollständige Diagnoseaufbau mit erweiterter Timeline
enthält 60 Normalaufträge und 40 Tangentialvorschläge einschließlich
Freigabe, Start, Fertigstellung und Abruf. Der kleinste Tangential-Slack
betrug 5,012 s. Der Diagnoseaufbau dauerte 67,180 s und erzeugte die
gleichen Exporte wie die Zehnerserie. Die separate Archivprüfung wies
gemischte Quellinventare zurück und erzeugte die jeweiligen Exporte
für die eingefrorene Release-Version und die P0-Zehnerserie bytegleich.
[Vollständiger Diagnose-Trace](../../tyres/output/ultra-critical-baseline-20261212/trace-final-complete/jobs/tp69f39f73_7116_4b58_bc83_2b603695bf38/timeline/chrome-trace.json) ·
[Maschinenlesbarer kritischer Pfad](../../tyres/output/ultra-critical-baseline-20261212/trace-final-complete/jobs/tp69f39f73_7116_4b58_bc83_2b603695bf38/timeline/critical-path.json) ·
[Archiv-Wiederexporte](../../tyres/output/ultra-critical-baseline-20261212/archive-generations-verification/summary.json)
