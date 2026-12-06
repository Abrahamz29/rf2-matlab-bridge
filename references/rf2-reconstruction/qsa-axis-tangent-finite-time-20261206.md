# Krafttangente für die endliche axialsymmetrische Relaxation

Der Laborversuch baut aus dem aktuellen Modell örtliche und
geschwindigkeitsabhängige Krafttangenten für ein axialsymmetrisches
Profil. Er integriert weiterhin jeden C-Schritt und aktualisiert
Rotationen, Rampen, Dämpfung und Anzeigephase. Bei möglichem Wechsel
des Stagnationsreglers verwirft der Versuch das Intervall und setzt
die reguläre Rechnung ab dem gesicherten Zustand fort. Gespeicherte
Endpunkte dienten als unabhängige Referenz.
[Algorithmus und Reproduktion](../../tyres/output/target43-axis-total-tangent/README.md)

| Drei Achsentests an einem stationären Arbeitspunkt | Reguläre Integrationszeit | Tangente mit Anlauf und Rückrollen | Größte relative Änderung von C00, C03, C30, C33 |
|---|---:|---:|---:|
| Sport225 | 4,55 s | 3,43 s | 0,0123 % |
| BFGoodrich R1 | 5,95 s | 3,20 s | 0,000472 % |

Alle sechs Stoppschrittzahlen stimmten mit der regulären Folge überein.
Beim Sport225 wurden 16 Blöcke mit insgesamt 3.400 Schritten verworfen.
Die Gruppe benötigte einschließlich Tangentenproben 65.214 volle
Kraftberechnungen gegenüber 98.000. Beim R1 waren es 37.217 gegenüber
91.000. Die Zeiten erfassen die Integration unter zeitweiser Nebenlast.
[Messwerte und Referenzidentitäten](../../tyres/output/target43-axis-total-tangent/summary.json)

Durch einen kürzeren Anlauf stieg die Sport225-Abweichung in C30 auf
+8,19 %. Mit echten Kräften an jeder vierten Reglerprobe änderte sich
C30 um −31,56 %. Regelmäßige Kraftproben können daher einen Fehler der
zwischenliegenden Bahn verdecken.

Der Folgetest vom 6. Dezember 2026 rechnete das vollständige Sport225-Strukturraster
mit allen 40 Lasttests. Die 24 axialsymmetrischen Tests verwendeten die Tangente.
Die 16 übrigen liefen mit dem Vollnetz und ergaben unveränderte Beobachtungen.
Alle Stoppschrittzahlen stimmten. Über acht Druck-, Temperatur- und
Drehzahlpunkte änderte sich C30 um höchstens 0,141 %, K30 um höchstens
0,138 %. Einschließlich der Proben und Rückläufe benötigten die axialen
Tests 490.550 statt 749.000 volle Kraftauswertungen. Die Strukturzeit lag
bei 161,45 s gegenüber 163,15 s im separaten, unter anderer Nebenlast
gemessenen Referenzlauf.
[Strukturraster und Reproduktion](../../tyres/output/target43-axis-total-grid/README.md)

Beim unabhängigen R1-Punkt mit 210 kPa Überdruck, 348,15 K und
20.400 s⁻² Drehzahlquadrat blieben die drei Stoppschrittzahlen gleich.
C30 änderte sich um +0,002173 %, die native Integration benötigte
3,761 s gegenüber 7,018 s. Die Patch- und Fahrprogrammvergleiche stehen
für diese Methode noch aus.
[R1-Vergleich](../../tyres/output/target43-axis-total-grid/r1spin-compare.json)
