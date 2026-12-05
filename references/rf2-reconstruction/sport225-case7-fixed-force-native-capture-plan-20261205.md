# Sport225 Case 7: erster Fixed-Force-Schritt

Vorbereitet 2026-12-05 aus den lokalen `0x14099f260.c`,
`0x140991540.c`, `0x1400b82e0.c` und dem bereits validierten
`capture_rf2_sport_patch_step`-Protokoll. Der neue bounded Read-only-Recorder
ist `tyres/tools/capture_rf2_sport_patch_case7_first.py` mit eigener JS-
Hookdatei und Bridge. Python- und Node-Syntax wurden geprüft. Der zweite
native Lauf und sein isolierter Source-Vergleich sind unten dokumentiert.
Der vierte Hook `991540` ist vor Attach mit dem 12-Byte-Präfix
`40534883ec30f20f10919800` gepinnt. Es wurde aus dem lokalen
`modmode.analysis.pe` (SHA-256
`f691415989272ff52276cfda631dd4cb81d723d6a6d6c3abac9768f8c95f55fa`)
an RVA `0x991540` gelesen und nicht aus einem Live-Ziel übernommen. Die
übrigen drei Codepräfixe entsprechen dem bereits geprüften Case0-Recorder.

Der Recorder wird an einen frischen, idle Sport225-onepoint-tTool-Prozess
angehängt und vor `Run Automated` bewaffnet. Er prüft Prozess/TGM/Lookup,
QSA-Geometrie und Achsen wie der bestehende Case0-Recorder. Dann wartet er
bis zum ersten externen `99f260`-Argument `75` bei noch anderer QSA-Test-ID
und speichert QSA `0x2a0` Bytes nach dem Setup. `99f260.c:226–253`
wandelt diese externe ID **intern** in `1000070` (Case 7, Test 0) um.
Auf dem folgenden Aufruf mit externer Solve-Test-ID `75` und QSA-ID `75`
zeichnet
er beim ersten `9a3cd0`-Schritt die QSA-, Scheduler-, Record-, Profil- und
vollständigen Knotendaten auf. Vor und nach `991540` liegen eigene Pakete;
der erste `b82e0`-Krafteingang und -ausgang werden ebenfalls erfasst.
Der Recorder ruft im Ziel keine Funktion auf und schreibt keine Zielspeicher.
Timeout höchstens 7200 s; nach dem Terminalsignal hält der steuernde Agent
den ihm gehörenden tTool-Prozess an.

Run 1 (PID 32704) wurde am 2026-12-05 durch das frühere, falsche Gate
`externes Argument == 1000070` bei der ersten Case-7-Setup-Grenze mit
`Contact test call/thread changed` abgebrochen. Es gibt nur `before.json`,
keine verwertbaren Setup- oder Kraftpakete. Der laufende native Prozess
wurde nicht durch den Recorder gestoppt; die Korrektur gilt erst für einen
frischen Attach vor dem nächsten Lauf.

Für die ungefähre Wartezeit liefert der echte onepoint-Capture
`sport225-patch-raw-20261130-18132/test-5.bin` bis `test-14.bin`
Dateizeitstempel von 06:02:09 bis 06:07:10, also etwa 29–36 s je Test.
Case 7/Test 0 liegt etwa 70 Patch-Tests nach ID 5: grob 35–42 Minuten
plus struktureller Vorlauf. Das ist eine Laufzeitabschätzung, kein
gemessener Case7-Durchlauf.

Die entscheidenden Vergleiche sind QSA `+0x98/+0xa0` als Nullziele,
`+0xb8=-2500 N`, `+0xc0=0`, `+0xb0` vor/nach `991540`, die auf
Masse normierte Summe der ersten X-Kräfte in `b82e0` und das
Subsequent-Integrationsverhalten. Erst danach kann das bestehende
Source-Guard für Cases 7–10 gezielt geprüft werden.

Die ursprüngliche Recorder-Version prüfte fälschlich −5000 N. Der
`9ac190`-Constructor setzt die TGM-Default-Testkräfte jedoch auf je
2500 N (`0x40a3880000000000`); Sport225 überschreibt diese Werte nicht.
Run 1 war bereits wegen der externen/internen ID-Verwechslung beendet,
bevor dieses zweite Gate erreicht wurde. Der neue Run prüft −2500 N.

## Run 2 und isolierter Source-Vergleich

Der frische, zusammenhängende Run 2 liegt unter
`tyres/output/reconstruction/sport225-patch-case7-first-20261205-run2`.
Sein Capture-Manifest hat SHA-256
`5a0ed3a29d3a0ee9f664fda969a068895cc9eea5d3b1eebc4089fc01d491612e`.
Alle fünf Stufen und das Setup wurden erfasst und durch den Decoder geprüft.
Der native erste Case-7/Test-0-Schritt verwendet eine feste X-Last von
`−2500 N`, Z-Last `0 N` und ändert den automatischen Breitenparameter
von `−1` auf `−2`. Die Source-Vorbereitung erzeugt dieselben Werte
bitweise.

Der unabhängige Bericht
`tyres/output/reconstruction/sport225-patch-case7-first-source-compare-root-20261205-run2.json`
vergleicht den ersten Kraftschritt ab **nativem dynamischem Eintrittszustand**
mit aus TGM/Source-Profil konstruierten Referenzzellen, Verbindungen und
Randkoeffizienten: `35868/35868` Kraftkomponenten, `11956/11956`
Kontaktskalare, `35868/35868` Startpositionskomponenten und `11956/11956`
Knotenmassen stimmen bitweise. Der Vergleich belegt die Kraftformel und
den Setup-Übergang an dieser Grenze; er ist keine unabhängig berechnete
Case-7-Konvergenztrajektorie. Die native Kontaktlastsumme ist hier noch
`0 N`, da es der erste Schritt ist.

Die Version `qsa_patch_force_defaults_v2.py` fixiert den belegten
Constructor-Default von `2500 N` für Fälle 7–10.
`qsa_patch_source_setup_v2.py` stellt dafür eine getrennte frische
Full-3D-Initialisierung bereit. Ein Sport225-Case-7/Test-0-Smoke ergab
`11956` Knoten, `(-2500, 0) N`, Breite `-1` vor Feedback,
`0xffffffff` als ersten Zähler und Nullkräfte; die statische
Feedback-/Verteilungsprüfung für Fälle 7–10 steht im V2-Static-Audit.
Der ältere aktive
Case-0-Quellkern bleibt aus Checkpoint-Provenienzgründen unverändert;
sein unbenutzter `5000 N`-Fallback darf nicht für neue Fälle 7–10
übernommen werden. Recorder und Comparator sind nach dem geprüften Run 2
eingefroren.
