# Die 6×6-Strukturmatrix hinter dem Lookup

Beleg: ModMode `14099f260`, insbesondere Testauswertung und sechs Aufrufe von
`140ab09e0`. Code und Assembly wurden aus dem geladenen tTool-Code gewonnen;
Provenienz: `references/rf2-reconstruction/modmode-runtime-capture.json`.
Die Implementierung steht in `tyres/reconstruction/qsa_compliance.py`.

Hier sind zwei verschiedene Matrizen zu unterscheiden: Die 6×6-Matrix
beschreibt eine strukturelle Antwort bei **einem** Betriebspunkt. Die große
Lookup-Tabelle enthält Datensätze für **viele** Druck-/Temperatur-/Drehzahlpunkte.
Nur zwölf Werte der inversen 6×6-Matrix werden Teil jedes Lookup-Datensatzes.

```mermaid
flowchart LR
  A[Ein Betriebspunkt: Druck, Temperatur, Drehzahlquadrat] --> B[Grundzustand und vier Strukturtests]
  B --> C[Ringmittelpunkt und Ringorientierung]
  C --> D[6 mal 6 Nachgiebigkeitsmatrix]
  D --> E[Sechs lineare Gleichungssysteme]
  E --> F[Inverse Matrix]
  F --> G[Zwölf Werte: Header 12 bis 23]
  G --> H[Lookup-Datensatz dieses Betriebspunktes]
```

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
werden in dieser Auswertung nicht beschrieben. Die Resetfunktion `1409ac190`
initialisiert die Matrix als **Einheitsmatrix**. Alle sechs Diagonalelemente
werden durch die vier Tests überschrieben, die übrigen16 Einträge bleiben0.
Die Einheitsinitialisierung ist besonders für die Zwischeninversionen nach
jedem einzelnen Test wichtig. `structural_reduction_history` bildet diese
vier Stufen mit sämtlichen sechs Löser-Traces je Stufe ab.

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

Gezielte Prüfungen bestätigen die zwanzig Speicherzuweisungen,
Symmetrievorzeichen, Baselinesubtraktion, unveränderte übrige Einträge und
die Headerauswahl, Einheitsinitialisierung sowie die sechs Inversionslösungen
an einer asymmetrischen Matrix. Singuläre Matrizen liefern keine erfundene
Inverse: der native Caller lässt fehlgeschlagene Ergebnisspalten unverändert,
deren lokale Vorbelegung nicht belegt ist. Die Offline-API meldet hier einen
Fehlerstatus mit den bereits erhaltenen Löser-Traces.
Ein Vergleich mit neu berechneten nativen QSA-Gleichgewichtszuständen steht
aus. Die vollständige Kraftassemblierung ist inzwischen implementiert und an
einem unbelasteten Anfangszustand verglichen; konvergierte Zustände für diese
vier Strukturtests und deren native Matrixwerte fehlen weiterhin.
