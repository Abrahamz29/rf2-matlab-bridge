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
zwischenliegenden Bahn verdecken. Weitere Rasterpunkte mit Rotation
und Druckänderung sowie die gekoppelten Vollgitter- und Patchtests
bleiben offen. Die Methode wird im Labor geprüft.
