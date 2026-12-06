# Laufzeitbudget der regulären QSA-Integration

Das Ziel beträgt 43,222 s für einen kalten Aufbau eines einzelnen Reifens. Der Sport225-Benchmark auf Windows x64 und Ryzen 7 5800X umfasst acht Strukturpunkte, 40 Struktur- und 110 Patchtests sowie die fertige TGM und Runtime52. Die frühere 432,222-s-Messung entstand mit experimentellen statischen Startzuständen. Die Vergleichsbasis für bitgetreue Änderungen ist der reguläre C-Ablauf mit 946.500 Struktur- und 1.543.900 Patchschritten. Der frühere vollständige Lauf mit sechs Patch-Workern benötigte 2.477,728 s. [Historischer Vollaufbau](sport225-cpu-full-20261206.json) · [Früherer Gleichgewichtsversuch](sport225-fast-build-20261206.md)

## Kalter Ausgangslauf auf `3e2bc9e`

Die Quellen und Bibliotheken des regulären, parallel ausgeführten MATLAB-Builds wurden vor dem Start in einem eigenen Verzeichnis fixiert. Der vollständige Lauf dauerte 2.430,00 s und erzeugte beide Exporte. Alle 40 Strukturfälle, 110 Patchbeobachtungen und die TGM- und Runtime52-Dateien stimmten mit dem früheren regulären Vollaufbau überein. Der Strukturabschnitt dauerte 306,00 s. Auf Vorbereitung, Integration, Beobachtung und Checkpoint entfielen 5,55 s, 289,91 s, 8,82 s und 1,43 s. In der Patchphase kostete die eigentliche Integration 2.062,86 s, die Einrichtung 36,56 s, Checkpoint und Beobachtung zusammen 13,21 s. Weitere numerische Proben liefen zeitweise auf demselben Rechner. Der neue CPU-Kern wird in einem getrennten Kaltlauf gemessen. [Vollständiger Referenzvergleich](../../tyres/output/target43-reference-3e2bc9e/verified-final.json)

Die Vollprüfung erzeugte beide Exporte unabhängig aus den jeweils
authentifizierten Beobachtungen. Die erneute Runtime52-Aufbereitung und die
21 transienten Fahrprogramme lieferten für diese beiden regulären Aufbauten
dieselben Vergleichswerte. [Export- und Fahrvergleich](../../tyres/output/target43-reference-3e2bc9e/full-pair-with-drive.json)

## Zusammengebauter CPU-Kern

Der neu gebaute Kern durchlief das gesamte strukturelle Raster mit denselben
946.500 Schritten. Alle 40 Beobachtungen, die letzte Restkraftmessung und der
letzte Zustandsdigest waren gegenüber dem früheren regulären Vollaufbau
identisch. Dieser Strukturabschnitt dauerte 321,66 s bei gleichzeitig
laufendem Ausgangsbuild und weiteren Kernprüfungen. Die beiden Wandzeiten
eignen sich deshalb jeweils als Beobachtung, ohne daraus den Laufzeitgewinn
der zusammengeschalteten Änderung abzuleiten. [Strukturvergleich](../../tyres/output/target43-reference-3e2bc9e/assembled-structure-parity.json)

Ein anschließender MATLAB-Aufruf startete mit diesem neu berechneten
Strukturzustand in die Patchphase. Im begrenzten Aufruf wurden drei reguläre
Patchtests abgeschlossen. Schritte, Restkraft, Regler und alle Werte der
Patchbeobachtungen stimmten mit der früheren Referenz überein.
[MATLAB-Patchvergleich](../../tyres/output/target43-reference-3e2bc9e/assembled-matlab-parity.json)

Im getrennt gestarteten kalten MATLAB-Lauf des Stands `3e3534b` dauerte die
Strukturphase 214,99 s. Ihre 946.500 Schritte, alle 40 Beobachtungen und der
letzte Zustandsdigest stimmen mit dem vollständigen kalten Referenzlauf
überein. Der Aufruf beendete auch alle 110 Patchtests mit 1.543.900
regulären Schritten und erzeugte beide Exporte. Die MATLAB-Wandzeit sank
in diesen beiden Läufen von 2.430,00 s auf **1.636,41 s**. Das sind
**793,59 s oder 32,66 %**. Für die Patch-Integration wurden separat
1.365,89 s gegenüber 2.062,86 s gemessen. Die Messungen liefen zeitweise
parallel zu weiteren Versuchen auf dem Host.
[Kalter MATLAB-Aufruf](../../tyres/output/target43-current-3e3534b/cold-result.json)

TGM und Runtime52 sind zwischen den beiden regulären Ständen und beim
unabhängigen Re-Export für jeden Stand byteidentisch. Alle 4.855
Komponentenvergleiche der strukturellen Beobachtungen, Patchbeobachtungen
und daraus erzeugten Tabellen waren bitgleich. In den 21 Fahrprogrammen mit
insgesamt 2.688 Schritten pro Reifen stimmten alle 756
Komponentenvergleiche und alle Endzustands-Hashes überein.
[Regulärer Vollvergleich einschließlich Fahrprogrammen](../../tyres/output/target43-current-3e3534b/full-pair-with-drive.json)

Die anschließende Aufteilung der Knotenkräfte sowie die native
Patch-Materialvorbereitung senkten den vollständig verifizierten
regulären Kaltlauf weiter auf **1.243,90 s**. Die beiden Integrationsphasen
benötigten zusammen 1.186,46 s. Die fertigen Exporte und alle 21
Fahrprogramme blieben bitgleich.
[Kaltlauf und Phasenzeiten](qsa-regular-force-partition-20261206.md)

Die getrennten Paarmessungen belegen die Änderung innerhalb der betroffenen
Phasen. Die axialsymmetrische R1-Integration über 91.000 Schritte sank von
11,96 auf 5,77 s. Die sektorweise Patch-Parallelisierung senkte die Zeit je
Schritt in sechs wechselnden Paaren um 18–23 % beim Sport225 und um 20,3 %
beim R1. Getrennte SSE2- und AVX2-Builds lieferten in beiden Konstruktionen
identische Getter, Zustände und V6-Wiederaufnahmen. [Achsrechnung](qsa-axis-iteration-cost-20261206.md) · [Patch-Worker](regular-patch-sector-workers-20261206.md)

## CUDA-Kraftberechnung

Auf der RTX 3060 vergleicht ein Experiment zwei Auswertungen derselben FP64-Kräfte. Die bisherige Methode schreibt die einzelnen Tetraederbeiträge und summiert geordnet pro Knoten. Der Versuch mit gemeinsamem Speicher summiert dieselben Beiträge farbweise mit der ursprünglichen Reihenfolge an jedem Knoten. Er prüft vorab, dass sich die Knoten einer Farbgruppe keine Zellen teilen. Beide Wege lieferten bitgleiche C-Kräfte auf dem Sport225-Mitschnitt mit 11.956 Knoten und auf dem unabhängig vorbereiteten R1-Netz mit 28.980 Knoten. Die Gleichheit blieb auch bei veränderten Positionen und Eingangskräften erhalten.

| Netz | Bisheriger GPU-Kern | Beste Variante mit entrollten Schleifen | Farbgruppen im gemeinsamen Speicher |
| --- | ---: | ---: | ---: |
| Sport225 | 0,327 ms | 0,316 ms | 0,507 ms |
| BFGoodrich R1 | 0,741 ms | 0,727 ms | 1,040 ms |

Bei der gemessenen Sport225-Rate ergäbe allein diese GPU-Kraftberechnung rund 487 s für 1.543.900 Durchläufe. Die Messung umfasst einen feststehenden Zustand mit bereits auf dem Gerät liegenden Daten. Rotationserneuerung, Integration, Kopien und Regler fehlen im Zeitwert. Die Versuche liefern keine Freigabe für einen vollständigen GPU-Build. [Paarmessungen und Kraft-Hashes](../../tyres/output/target43-reference-3e2bc9e/gpu-ordered-bulk/ordered-bulk-ab.json)

Ein weiterer Versuch auf derselben RTX 3060 verteilte unterschiedliche
Zustände und private Puffer auf 1, 4 und 11 CUDA-Streams. Alle
Kraftfelder blieben bitgleich. Der Median betrug 303,78, 305,82 und
302,37 µs je Bulk-Auswertung. Bei gleicher Schrittfolge einschließlich
physisch ausgeführter Getter ergibt das für elf Streams rund 471 s
allein für Bulk. Die schnelle GPU-Baumsumme für den Regler wich auf
Sport225 und R1 um 14–57 ULP von der geordneten C-Summe ab. Die
geordnete GPU-Variante erzeugte die geprüften C-Bitmuster.
[GPU-Streams, Regler und Reproduktion](../../tyres/output/patch-gpu-budget/README.md)

Das gesamte 43,222-s-Budget entspricht bei unveränderter Patch-Schrittzahl
rund 28 µs je Patchschritt, selbst wenn alle übrigen Phasen kostenlos wären.
Der schnellste gepaarte CPU-Patchabschnitt mit der neuen Sektoraufteilung lag
auf dem Sport225 bei 1,323 ms je Schritt. Ein Verfahren mit kürzerer Schrittfolge
braucht deshalb einen Vergleich der resultierenden Steifigkeiten, Patchkurven
und Runtime-Ausgaben über unterschiedliche Konstruktionen.

## Dynamische Fortschreibung

Ein weiterer Versuch passte eine niedrigdimensionale lineare Fortschreibung an frühe reguläre C-Positionen an. Er bewertete die Prognose an späteren, für die Anpassung unbenutzten C-Zuständen. Beim R1-Axiallastfall lag ein Zweiblock-Prognosefehler bei 0,116 µm. Derselbe stabile Ansatz wich am tatsächlichen Ende um 236,48 µm ab. Beim Sport225-Axiallastfall betrugen die entsprechenden Werte 0,561 µm und 563,46 µm. Ein guter Treffer unmittelbar nach dem Anpassungsfenster reicht für diesen Ansatz als Annahmekriterium für übersprungene Integrationsblöcke nicht aus. Generierte Prognosen wurden keinem Produktionslauf als Zustand übergeben. [Referenzzustände und Prognosefehler](../../tyres/output/target43-reference-3e2bc9e/reduced-motion-forecast.json)
