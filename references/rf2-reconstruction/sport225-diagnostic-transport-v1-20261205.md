# Sport225: eigenständiger diagnostischer Binärtransport

Stand: 05.12.2026. Das reine
[Transportmodul](../../tyres/tools/sport225_diagnostic_transport_v1.py)
prüft Arraygrößen, die drei belegten IEEE-NaN-Bitmuster des Einpunkt-Lookups,
CRC und den LookupV2-/PatchV1-TGM-Roundtrip. Sein Aufrufer prüft die
Herkunft der physikalischen Zustände. Das Modul löst selbst keine Reifenfälle.

Die getrennte Implementierung benötigt keine Singleton-Äquivalenz- oder
Zertifikat-Buildlogik. Der finale Actual110-Exporter verwendet dieses
Modul und verlangt vor der Ausgabe sämtliche echten Testabschlüsse.

Das aktuelle Modul besitzt SHA-256
`29d410ce825a9be3dd5dfdb293bb19ca5a86d137090f8594a96616ec4b3582ae`.
Root erzeugte nach dem letzten Importcleanup das explizit synthetische
Fixture `tyres/output/reconstruction/sport225-diagnostic-transport-v1-fixture-rootfinal-v2-20261205/`.
Sein Manifest bindet genau diesen aktuellen Sourcehash. Lookup, R11, D11
und die TGM-Datei sind bytegleich zum bereits geprüften früheren
Transportfixture. Alle elf Patch-CRC, Lookup-CRC und die drei negativen
quiet-NaN-Wortmuster bleiben erhalten. Die ursprüngliche gMa-Zeile bleibt
am Dateianfang.

Das Fixture markiert `fixture_only=true`, `source_cases_complete=false`
und `suitable_for_runtime=false`. Wiederholte Daten dienen ausschließlich
der Formatprüfung. Sie zählen nicht als zusätzliche physikalische Fälle.
Ein positiver Transporttest ersetzt den noch ausstehenden vollständigen
Actual110-Export und dessen MATLAB-Verbrauch nicht.
