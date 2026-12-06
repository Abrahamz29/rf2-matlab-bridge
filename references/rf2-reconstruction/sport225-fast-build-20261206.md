# Archivierter Sport225-Vergleich der Aufbauverfahren

Der damalige Gleichgewichtspfad und der aktuelle MATLAB-Modus
`solveMode='fast'` sind verschiedene Solverstände. Der aktuelle Modus
beschleunigt die native Quellvorbereitung und verwendet die reguläre
C-Integration. Der archivierte 7:12-Lauf verwendete berechnete
Gleichgewichtszustände als Startwerte und bestätigte sie mit nativen
Schrittblöcken.
[Aktueller MATLAB-Aufruf](../../docs/tyre/tyre_build_transitional.md)

Die Läufe erzeugen dieselbe Sport225-Konstruktion auf einem Raster mit acht
Druck-, Temperatur- und Drehzahlkombinationen. Der Vergleich prüft alle 40
Strukturtests und 110 Patchtests, die exportierten TGM- und Runtime52-Daten
und 21 Fahrzustände im selben C-gestützten Runtime-Pfad. Zwei 480-Schritt-
Fahrzustände mit Temperatur und Verschleiß ergänzen die kürzeren Tests mit
Längsschlupf, Seitenbewegung und Sturz. [Vergleichsskript](../../tyres/output/laufzeitanalyse-20261206/compare_complete_sport225.py)

| Rechenweg auf dem Ryzen 7 5800X unter Windows | Wandzeit | Messaufbau |
|---|---:|---|
| Frühere CPU-Referenz | 75 min 10 s | Kalter MATLAB-Aufbau |
| Bitgleicher CPU-Lauf | 41 min 18 s | Kalter MATLAB-Aufbau mit vier Struktur- und sechs Patch-Workern |
| Kausale Patch-Startschätzung | 34 min 44 s | 28 min 26 s ab geprüfter Struktur plus separat gemessene 6 min 19 s Strukturzeit |
| Patch-Gleichgewicht | 15 min 13 s | 8 min 54 s ab geprüfter Struktur plus separat gemessene 6 min 19 s Strukturzeit |
| Kombiniertes Struktur- und Patch-Gleichgewicht | 9 min 04 s | Kalter MATLAB-Aufbau mit je sechs Workern |
| Archivierter Gleichgewichtspfad | **7 min 12 s** | Kalter MATLAB-Aufbau mit je sechs Workern und Lastfortsetzung bei tangentialen Starts |

Die Startschätzung wurde in 25 von 60 gestarteten Versuchen übernommen.
Der vollständige Patchlauf benötigte 1.215.100 statt 1.543.900 reguläre
Schritte. Die Wandzeit enthält die Kosten für erfolgreiche und verworfene
Versuche. In den Patchbeobachtungen änderte sich die Normalkraft um höchstens
0,689 N bei einer Referenzlast von 8.299,5 N. Die Kontaktstichproben behielten
ihren Aktivitätsstatus. Die größte Änderung einer Position betrug 0,909 µm.
[MATLAB-Zeit](../../tyres/output/laufzeitanalyse-20261206/predictor-full-result.json) · [Vollvergleich](../../tyres/output/laufzeitanalyse-20261206/predictor-complete-comparison.json)

In der Runtime lagen die größten Abweichungen bei 1,782 N und 0,442 Nm an der
Nabe sowie 10,817 N und 3,379 Nm am Kontakt. Die größten Werte traten in
demselben Lastfall auf. Dessen maximale Referenzwerte entlang der betreffenden
Achsen betragen 1.164,8 N und 359,4 Nm an der Nabe sowie 1.174,8 N und
366,0 Nm am Kontakt. Bei 21 der 416 Runtime52-Wörter änderten sich Bits.
Die maximale Abweichung im Gasdruck betrug 0,241 Pa. Das Ziel von 7 min 31 s
entspricht 10 % der früheren CPU-Zeit. [Bitgleicher CPU-Vollvergleich](sport225-cpu-full-20261206.json)

## Patch-Gleichgewicht mit unveränderter Struktur

Die Gleichgewichtsrechnung bestand bei 107 der 110 Patchfälle nach je 100
regulären C-Schritten. Drei tangentiale Startfälle benötigten den regulären
C-Lauf, nachdem das Budget des Gleichgewichtslösers ausgeschöpft war. Die
Summe fiel dadurch auf 85.400 reguläre Schritte. Gegenüber der vollständigen
CPU-Referenz änderte sich die Normalkraft je beobachtetem Patch um höchstens
1,980 N, bei 1.713,8 N Referenzlast. Im Fahrvergleich lagen die maximalen
Abweichungen an der Nabe bei 9,444 N und 2,413 Nm. Am Kontakt waren es
30,494 N und 9,527 Nm, jeweils rund 3,42 % des Spitzenwerts derselben Achse
und desselben Lastfalls. In einem kurzen thermischen Verlauf änderte sich
die Zahl gleichzeitig aktiver Kontaktpunkte um höchstens zwei. Die maximale
Abweichung im Gasdruck betrug 2,201 Pa. [MATLAB-Zeit](../../tyres/output/laufzeitanalyse-20261206/equilibrium-full-result.json) · [Vollvergleich](../../tyres/output/laufzeitanalyse-20261206/equilibrium-complete-comparison.json)

## Kalter Aufbau mit beschleunigter Strukturphase

Alle 40 Strukturfälle bestanden ihre ursprüngliche C-Konvergenzprüfung.
Der entsprechende Aufbauabschnitt benötigte 66,77 s. Er nutzte eine separat
bitgleich geprüfte Wiederverwendung gepackter Kalibrierungsdaten. Im Patch
waren 107 native Prüfblöcke zu je 100 Schritten erfolgreich. Drei Starts
wechselten zum vollständigen C-Lauf. Die normal zur Ebene beobachtete
Patchkraft änderte sich um höchstens 1,984 N bei 1.713,8 N Referenzlast.
[Strukturverfahren](sport225-axisymmetric-equilibrium-20261206.md) · [Kalibrierung](sport225-source-calibration-20261206.md)

Im Fahrvergleich änderten sich Nabenkräfte um bis zu 25,397 N und
Nabenmomente um bis zu 3,024 Nm. Der jeweilige Referenzspitzenwert derselben
Achse im selben Fahrzustand betrug 3.044,0 N beziehungsweise 331,5 Nm. Im
Lastfall der größten Momentabweichung betrug die Änderung um die vertikale
Achse 0,933 Nm bei 8,899 Nm Referenzspitze. Am Kontakt betrugen die größten
Abweichungen 34,274 N und 10,722 Nm. Das sind 4,28 % der jeweiligen
Referenzspitze derselben Achse. Der Gasdruck unterschied sich um höchstens
2,329 Pa und die höchste Verschleißtiefe um höchstens 0,030 nm.
[Gemessene Wandzeit](../../tyres/output/laufzeitanalyse-20261206/combined-full-result.json) · [Vollvergleich](../../tyres/output/laufzeitanalyse-20261206/combined-complete-comparison.json)

## Vollvergleich des optionalen MATLAB-Modus

`tyreBuild` benötigte vom unberechneten Quellreifen bis zu den beiden
fertigen Exporten 432,222 s. Das sind 9,58 % der früheren CPU-Zeit. Alle 40
Strukturtests und alle 110 Patchtests bestanden die ursprünglichen nativen
Konvergenzprüfungen. Mit der Lastfortsetzung bei den ersten tangentialen
Tests genügten auch dort je 100 native Schritte. Der Patch löste insgesamt
11.000 reguläre Schritte gegenüber 1.543.900 in der bitgleichen Referenz.
[Tangentiale Starts](sport225-tangential-patch-start-20261206.md) · [MATLAB-Vollaufbau](../../tyres/output/laufzeitanalyse-20261206/release-full-result.json)

Die größte Abweichung der Patch-Normalkraft betrug 3,302 N bei 415,48 N
Referenzlast. Die Aktivität der ausgewerteten Kontaktpunkte blieb gleich.
In den 21 Fahrzuständen lagen die größten Abweichungen bei 25,398 N und
3,006 Nm an der Nabe sowie 34,212 N und 10,703 Nm am Kontakt. Die beiden
größten Nabenabweichungen entsprachen 0,83 % und 0,91 % der jeweiligen
Referenzspitze derselben Achse. Um die vertikale Achse änderte sich das
Nabenmoment in diesem Momentvergleich um 0,929 Nm bei 8,899 Nm
Referenzspitze. Der Gasdruck unterschied sich um höchstens 2,384 Pa.
Die Messung dokumentiert den damaligen Gleichgewichtspfad als Laborbefund.
[Vollvergleich aller Naben- und Kontaktdaten](../../tyres/output/laufzeitanalyse-20261206/release-complete-comparison.json)

Ein anschließender MATLAB-Aufruf aus dem Arbeitsbranch bestätigte die
Auswahl `fast` und den ersten abgeschlossenen Strukturtest nach 1.000
nativen Schritten. Der Referenzpfad öffnete frühere V6-Patchstände und
exportierte aus der vollständigen Vorgängerkette TGM und Runtime52 mit
identischen Prüfsummen. Eine Python-Umgebung ohne NumPy oder SciPy wählte
automatisch den Referenzpfad. [MATLAB-Gegenprobe](../../tyres/output/laufzeitanalyse-20261206/release-production-smoke-jobs/tp4f2862b0_3247_48d9_b1d2_7139c5f059f1/result.json) · [CPU-Rückfall](../../tyres/output/laufzeitanalyse-20261206/release-smoke-dependency-fallback/result.json)
