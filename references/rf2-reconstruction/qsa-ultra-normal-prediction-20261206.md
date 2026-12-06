# Ultra-Fast mit wiederverwendeter Tangente und nativer Vorbereitung

Die Messung verwendet dieselbe unberechnete Sport225-TGM, dieselbe
Windows-x64-C-Bibliothek und dieselben sechs Worker je Phase wie der
Kaltlauf mit 208,697 s. Der reguläre `fast`-Pfad dient weiterhin als
Vergleich für Struktur, Patch, TGM, Runtime52 und 21 Fahrprogramme.
[Vorheriger Ultra-Fast-Lauf](qsa-ultra-fast-20261206.md) ·
[Reguläre Vergleichsbasis](qsa-fast-baseline-20261206.md)

In der ersten Patchfallgruppe korrigiert der noch verfügbare
Faktor der jeweiligen Einfederungsstufe die Startpositionen für
die übrigen normalen Lastbedingungen auf derselben Stufe. Die
Vorkorrektur verwendet jeweils deren tatsächliches Kraftresiduum.
Bis zur regulären Position in der Testreihenfolge speichert sie
höchstens 48 MiB Koordinaten und keine zusätzlichen Faktoren. Der
veröffentlichte Ausgangstest muss zur laufenden Vorgängerkette
gehören. Die Position wird nach dem Abgleich ihrer Gleichung mit
dem regulär zugelassenen Ziel erneut auf Restkraft geprüft und mit
dessen originalen C-Reglerdaten bestätigt. Eine verworfene oder
fehlende Prognose geht zurück an die direkte Gleichgewichtssuche
und deren regulären Rückfall.
[Patch-Gleichgewicht](../../tyres/tools/tyre_build_patch_equilibrium.py) ·
[Prüfung der veröffentlichten Vorfahren](../../tyres/tools/verify_qsa_full_pair.py)

Die isolierte Produktion nach bereits berechneter Struktur
beendete alle 110 Patchtests und beide Exporte in 154,124 s bei
unterschiedlicher Nebenlast. Sie verbrauchte 11.000 C-Schritte.
Die Vorkorrektur stellte 53 bestätigte Startvorschläge bereit.
Gegenüber dem vorherigen Ultra-Fast-Lauf änderte sich die
Patch-Normalkraft um höchstens 0,2723 N. Die Patch-Kontaktmasken
blieben gleich. Die 21 Fahrprogramme ergaben maximal 6,50 N und
2,03 Nm Unterschied am Kontakt.
[Isolierte Patchphase](../../tyres/output/ultra-cross-condition-inverses/full-production-patch/job/result.json) ·
[Paarvergleich](../../tyres/output/ultra-cross-condition-inverses/full-production-patch/pair-with-prior-ultra.json)

Die native Patch-Materialvorbereitung verwendet den bereits vom
Strukturbericht attestierten Konstruktor. In drei gepaarten
Einzelstarts sank die Vorbereitungszeit zusammen von 15,106 auf
2,349 s. Die jeweils 100 C-Schritte ergaben dieselben physischen
Zustandsdaten, Kontrollwerte und Beobachtungen. Die produktive
Bindung schreibt die erweiterte Herkunft in den V6-Manifesthash.
[Gepaarte Einzelstarts](../../tyres/output/ultra-patch-native-prepare/paired-summary.json) ·
[Prüfung eines produktiven Endzustands](../../tyres/output/ultra-patch-native-prepare/active-mid-integration/independent-check.json)

In der Struktur werden die bandförmigen Fourier-Matrizen je
Tangente einmal faktorisiert. Für statische Residuen kann der
Strukturlöser eine verifizierte C-Kraftbibliothek mit eigenen
Arbeitsbereichen je Last verwenden. Der Abschluss integriert die
bisherigen C-Bestätigungen. Bei fehlender Funktion bleibt der
reguläre mathematische Pfad verfügbar. Der getrennte Vergleich
reproduzierte alle 40 Strukturbeobachtungen und den entpackten
Endzustand bytegenau. Der ursprüngliche Solver benötigte in diesem
Versuch 31,998 s, der aktuelle Solver 19,254 s. Beim BFGoodrich R1
stimmten drei bestätigte axiale Fälle und der Zustand nach weiteren
200 Schritten im ersten Vollnetzfall überein. Mit deaktiviertem
Band-LAPACK und ohne statische C-Bibliothek blieben die fünf
geprüften Sport225-Beobachtungen bytegleich.
[Strukturlöser](../../tyres/tools/tyre_build_structure_equilibrium.py) ·
[40er-Paarvergleich](../../tyres/output/ultra-structure-prepared-factors/matched.json) ·
[Vergleich zum vorigen Kaltlauf](../../tyres/output/ultra-structure-prepared-factors/published-exact.json) ·
[R1](../../tyres/output/ultra-structure-prepared-factors/r1.json) ·
[Fallback](../../tyres/output/ultra-structure-prepared-factors/nooptional/result.json)

## Vollständiger Sport225-Kaltlauf

| Phase | Voriger Ultra-Fast-Lauf | Aktueller Lauf |
|---|---:|---:|
| MATLAB-Wandzeit einschließlich Export | 208,70 s | **146,17 s** |
| Struktur | 28,13 s | 19,93 s |
| Patch und Export | 179,42 s | 125,20 s |
| Patch-Material- und Testvorbereitung | 17,21 s | 3,43 s |
| Patch-Solver einschließlich Vorkorrektur und C-Bestätigung | 142,22 s | 100,68 s |
| V6-Checkpoints | 8,23 s | 8,76 s |

Der Kaltlauf gewann 62,53 s oder 30,0 %. Auf dem Rechner liefen
zeitweise weitere Validierungsprozesse. Alle 40 Struktur- und
110 Patchtests bestanden die native Prüfung. Der Lauf übernahm
60 vorbereitete Startpositionen. Die übrigen 50 fanden ihr
Gleichgewicht mit der direkten Rechnung oder der Lastfortsetzung.
Die Zahl der Sparse-LU-Faktorisierungen sank von 144 auf 60.
Die Patchphase benötigte weiterhin 11.000 reguläre C-Schritte.
[Kaltlauf](../../tyres/output/ultra-fast-verified-predictor-cold/cold-result.json) ·
[Quell- und Bibliothekshashes](../../tyres/output/ultra-fast-verified-predictor-cold/source-version.json)

Der unabhängige Prüfer bestätigte die 110 Endresiduen und
rekonstruierte beide Exporte. Über die 21 Fahrprogramme erreichten
die Abweichungen zur regulären Rechnung **34,22 N und 10,70 Nm**
am Kontakt sowie **25,40 N und 3,01 Nm** an der Nabe.
Im Patch änderte sich die Normalkraft um höchstens 3,302 N, und
die Kontaktmasken blieben gleich. Das Struktur-Kopplungsglied C30
wich an einem Rasterpunkt relativ um 64,11 % ab. Die archivierten
`fast`- und Ultra-Fast-Läufe ließen sich jeweils mit ihren
ursprünglichen TGM- und Runtime52-Bytes erneut exportieren.
[Vollvergleich](../../tyres/output/ultra-fast-verified-predictor-cold/full-pair-with-drive.json) ·
[Archiv-Exporte](../../tyres/output/ultra-fast-verified-predictor-cold/archive-reexport-verified.json)

## Weitere numerische Proben

Das Übertragen der Tangentialverschiebung aus einer früheren
Einfederungsstufe bestand in sechs von zwölf Einzelversuchen die
native Prüfung mit dem Faktor des Normalfalls. Alle sechs Fälle in
der axialen X-Richtung scheiterten an der Liniensuche. Die gespiegelte
Verschiebung aus dem Gegenlastfall verringerte in acht Proben das
Anfangsresiduum. Jeder Fall benötigte weiterhin eine neue
Faktorisierung. Beide Varianten blieben im Labor.
[Verschiebungsübertragung](../../tyres/output/ultra-cross-condition-inverses/tangential-1-4-8.json) ·
[Gegenlast](../../tyres/output/ultra-cross-condition-inverses/mirror.json)

Eine separat assemblierte analytische Tangente senkte am Sport225
MID/5 die Newton-Zeit von 0,892 auf 0,665 s. Beide Endzustände bestanden
die native C-Prüfung. Das zugehörige Zweigitterverfahren mit lokalen
Schwarz-Solves benötigte beim ersten Sport225-Patchfall 1,70 s und
bei einem R1-Patchfall 7,20 s einschließlich C-Prüfung. Beim
R1 liegt für diesen Fall eine andere bestätigte Gleichgewichtslösung
als numerischer Vergleich vor. Der reguläre Referenzsolver erreichte
dort innerhalb des bisherigen Budgets keinen Endzustand. Diese
Versuche decken einzelne Lastfälle ab. Für 43,222 s bleibt vor allem
die aufwendige Patch-Gleichgewichtssuche zu verkürzen.
[Sport225](../../tyres/output/ultra-analytic-tangent/5-analytic.json) ·
[Sport225 mit Zweigitter](../../tyres/output/ultra-analytic-tangent/ultra0-trust-0-1.5-4-ras.json) ·
[R1 mit Zweigitter](../../tyres/output/ultra-analytic-tangent/r1mid2-trust-0-1.5-4-ras.json)
