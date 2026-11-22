# Die 6×6-Strukturmatrix hinter dem Lookup

Beleg: ModMode `14099f260`, insbesondere Testauswertung und sechs Aufrufe von
`140ab09e0`. Code und Assembly wurden aus dem geladenen tTool-Code gewonnen;
Provenienz: `references/rf2-reconstruction/modmode-runtime-capture.json`.
Die Implementierung steht in `tyres/reconstruction/qsa_compliance.py`.

## Messfolge und Matrixeinträge

Je Kombination aus GaugePressure, CarcassTemperature und RotationSquared
werden fünf Tests verwendet. Test0 speichert den Grundzustand. Die weiteren
Tests beaufschlagen den Reifen mit X-Kraft, X-Moment, Y-Kraft und Y-Moment.
Die Kraftamplitude beträgt `40 * TotalMass`, die Momentamplitude
`12.5 * TotalMass`. Beobachtet werden der gewichtete Ringmittelpunkt und die
Ringorientierung aus den nativen Helfern; ein beliebiger Mittelwert aller
Mesh-Knoten ist kein gleichwertiger Ersatz.

Die native Matrix beginnt bei Zustand+0x2b8. Ihre Zeilen entsprechen den
Testbelastungen Fx,Fy,Fz,Mx,My,Mz, ihre Spalten den Antworten
x,y,z,rotation_x,rotation_y,rotation_z. Diese Speicherorientierung muss bei
einer physikalischen Spaltenvektorinterpretation ausdrücklich berücksichtigt
werden; der Code transponiert sie nicht stillschweigend.

| Test | Geschriebene Matrixwerte |
|---|---|
| X-Kraft | C00=(x−x0)/F; C03=(rx−rx0)/F |
| X-Moment | C30=(x−x0)/M; C33=(rx−rx0)/M |
| Y-Kraft | C11=y/F; C12=z/F; C14=ry/F; C15=rz/F |
| aus Y-Kraft | C21=−C12; C22=C11; C24=−C15; C25=C14 |
| Y-Moment | C41=y/M; C42=z/M; C44=ry/M; C45=rz/M |
| aus Y-Moment | C51=−C42; C52=C41; C54=−C45; C55=C44 |

Nur die X-Antworten subtrahieren hier den gespeicherten Grundzustand. Die
anderen Antworten werden direkt verwendet. Die **16 übrigen Matrixeinträge**
werden in dieser Auswertung nicht beschrieben. Ihre
Initialisierung ist noch nicht belegt. Deshalb verlangt die API eine explizite
anfängliche 6×6-Matrix und bewahrt diese Einträge, statt Nullen zu erfinden.

## Inversion und Lookup

Die Automatik löst sechsmal `C * v_i = e_i` und legt die Ergebnisse als Spalten
einer inversen Matrix ab. Der native Löser verwendet Gauß-Elimination mit
Pivotwahl nach dem größten Betrag und weist einen exakt nullwertigen Pivot
zurück. Das ist kein Beleg für gute Konditionierung; eine toleranzbasierte
Pseudo-Inverse wäre ein anderes Verfahren.

Die Lookup-Headerpositionen12 bis23 enthalten anschließend diese zwölf
row-major-Indizes der inversen 6×6-Matrix:

`0, 3, 7, 8, 10, 11, 18, 21, 25, 26, 28, 29`.

Damit ist die Bedeutung dieses zwölfwertigen Headerblocks deutlich enger
bestimmt als eine bloße Kurvenanpassung: Er stammt aus der Inversion der
strukturellen Antwort auf die vier Störungen. Die übrigen Headerblöcke und
die nachfolgenden vier Werte pro Profilknoten sind getrennte Daten.

Zwei gezielte Prüfungen bestätigen die zwanzig Speicherzuweisungen,
Symmetrievorzeichen, Baselinesubtraktion, unveränderte übrige Einträge und
die Headerauswahl. Ein Vergleich mit neu berechneten nativen QSA-Zuständen
steht aus; insbesondere fehlen noch Teile der vollständigen Kraftassemblierung.
