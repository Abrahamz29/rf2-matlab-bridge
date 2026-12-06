# Reguläre C-Kraftrechnung und native Patch-Vorbereitung

Die Windows-x64-Worker berechnen auch die Knotenlasten, Ankerkräfte und
Kontaktkräfte abschnittsweise. Für die Zentrifugalrechnung verwenden sie
die ursprünglichen Nachbarsektoren und bestimmen die Indizes einmal pro
Sektor. Die globalen Lastsummen, die Reihenfolge der Tetraederbeiträge
je Knoten, der adaptive Regler und die Abbruchprüfung bleiben erhalten.
Zwei Getter am selben 100-Schritte-Übergang verwenden dieselbe berechnete
Kraft. Der zweite Getter kopiert den ersten Wert und behält seinen Platz
in der Historie. [Kraftpass](../../tyres/tools/native/rf2_qsa_fast.c) · [Workspace](../../tyres/tools/native/rf2_qsa_patch_workspace.c)

## Laufzeit und Gleichheit

Im A/B-Test auf dem Ryzen 7 5800X wurden sechs Runden mit jeweils
300 regulären Schritten und sechs Workern in abwechselnder Reihenfolge
gerechnet. Beide Varianten verwendeten strikte O3-FP-Einstellungen.
Der Versuch maß die neue Sektoraufteilung vor der Getter-Kopie.
Andere Messungen auf dem Host liefen zeitweise parallel.
[Einzelzeiten und Zustandshashes](../../tyres/output/regular-patch-color-barrier/sections.json)

| Startzustand | Vorher, ms/Schritt | Sektoraufteilung, ms/Schritt | Ersparnis |
|---|---:|---:|---:|
| Sport225, Normallast | 0,995 | 0,738 | 25,9 % |
| Sport225, Tangentiallast | 0,897 | 0,665 | 25,9 % |
| R1, Tangentiallast | 3,386 | 2,845 | 16,0 % |

Die vollständige neue C-Bibliothek mit beiden Änderungen stimmte auf
Sport225 und R1 mit dem regulären 3e3534b-Kern an zehn Schrittgrenzen
überein. Verglichen wurden Positionen, Geschwindigkeiten, Kräfte,
Kontaktwerte, Rotationen, Status und Kontrollen. Die Läufe verwendeten
1, 2, 4, 6 und 8 Worker. Nach einem neuen V6-Start ab Schritt 67 und bei
unabhängiger Wiederholung des Getters blieben alle verglichenen Bytes
gleich. Eine dreilagige 14-Sektoren-Probe prüfte die Sektorgrenzen.
Der separat erzwungene SSE2-Pfad lieferte auf Sport225 dieselben Zustände
wie der AVX2-Pfad, einschließlich des V6-Wiederanlaufs.
Zehn Fehlerproben bestätigten die Reihenfolge und Teilzustände bei
Linkfehlern, Drucküberlauf und Ankerkraftüberlauf.
[Sport225](../../tyres/output/regular-patch-color-barrier/final-sport225.json) · [R1](../../tyres/output/regular-patch-color-barrier/final-r1.json) · [Dreilagennetz](../../tyres/output/regular-patch-color-barrier/final-seam.json) · [SSE2](../../tyres/output/regular-patch-color-barrier/sse2-sport225.json) · [Fehlerrückgaben](../../tyres/output/regular-patch-color-barrier/failure-priority.json)

Ein separater Versuch mit einer gemeinsamen Synchronisation für alle
acht Farbgruppen erhöhte die Zeit je Schritt in diesen drei Proben
um etwa 1–6 %. [Synchronisationsvergleich](../../tyres/output/regular-patch-color-barrier/first.json)

Die Strukturphase im gemeinsamen MATLAB-Kaltlauf benötigte **198,69 s**
gegenüber **214,99 s**. Alle 40 Beobachtungen, 946.500 Schritte, der
Endzustandsdigest und die entpackten Checkpointdaten waren gleich.
Beim ersten geprüften Abschnitt der Patchfolge stimmten ebenfalls die
integrationsrelevanten Checkpointwerte und Beobachtungen überein. Der
Checkpoint bindet den neuen C- und Python-Quellenstand.
[Strukturvergleich](../../tyres/output/target43-force-and-reset-cold/verified-structure.json) · [Patch-Zwischenvergleich](../../tyres/output/target43-force-and-reset-cold/verified-patch-prefix.json)

## Patch-Reset und Dateihandoff

Wenn der Strukturbericht die native Quellvorbereitung bindet, nutzt
der kalte Patch-Reset dieselbe Vorbereitung für die Materialfelder.
Sollkräfte, Druck, Kontakte und Regler gehören zum jeweiligen Test.
Die reguläre Vorbereitung deckt Eingaben außerhalb der nativen
Vorbereitung ab. Die isolierte Patch-Einrichtung sank beim Sport225 von
4,84 auf 0,55 s und beim R1 von 12,05 auf 1,52 s. Alle sechs nativen
Materialpuffer und die Zustände nach 100 C-Schritten waren bei beiden
Reifen bitgleich. [Sport225 A/B](../../tyres/output/patch-native-reset-d64cbf7/ab-sport-7-3.json) · [R1 A/B](../../tyres/output/patch-native-reset-d64cbf7/ab-r1-9-2.json)

Beim regulären Sport225-MID-Test 1 reproduzierten 13.000 direkte
Schritte und 12.950+50 Schritte dieselben V6-, Kontroll-, Manifest- und
Beobachtungsbytes. Der aktive Adapter übernahm denselben realen
Teilzustand für die letzten 50 Schritte und publizierte exakt dasselbe
Manifest. [Direkter und geteilter Lauf](../../tyres/output/patch-native-reset-d64cbf7/frozen-v6/checked.json) · [Aktiver Wiederanlauf](../../tyres/output/patch-native-reset-d64cbf7/active-resumed-50.json)

Die experimentelle Wiederverwendung einer einmal validierten warmen
Positionsauswahl senkte im getrennten A/B die Startauswahl eines echten
Folgetests von 86,60 auf 14,43 ms. Die linearen Positionsoperationen und
vier Digests blieben dabei gleich. Diese Auswahlprobe läuft separat
vom Produktionspfad. [Warme Positionsauswahl](../../tyres/output/patch-native-reset-d64cbf7/warm_selection_ab.json)
