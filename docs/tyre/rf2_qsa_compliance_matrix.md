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

### Zahlenbeispiel aus dem nativen Sport225-Einpunktlauf

Bei 234100 Pa Überdruck, 353,15 K und Drehzahlquadrat 0 hat der gelöste
Reifen 11,311250722447982 kg Gesamtmasse. Die Automatik setzt daher
`F=452,45002889791925 N` und `M=141,39063403059978 Nm`. Aus der nativen
Fall-4-Matrix ergeben sich für den X-Block:

| Koeffizient | Nativer Wert | Daraus folgende Antwort auf die Testlast |
|---|---:|---:|
| `C00=(x_Fx−x_0)/F` | 2,086402929716259e-6 m/N | `x_Fx−x_0=0,0009439930658428249 m` |
| `C03=(rx_Fx−rx_0)/F` | 1,0297635522232246e-7 rad/N | `rx_Fx−rx_0=4,6591654896142194e-5 rad` |
| `C30=(x_Mx−x_0)/M` | 5,262657077345896e-8 m/Nm | `x_Mx−x_0=7,440904208515593e-6 m` |
| `C33=(rx_Mx−rx_0)/M` | 7,69027226818519e-6 rad/Nm | `rx_Mx−rx_0=0,0010873324718666426 rad` |

Das Grundprofil hat `x_0=9,876542536343862e-6 m` und
`rx_0=8,742740175191248e-9 rad`; nur im X-Block werden diese Werte vor
der Division abgezogen. Alle Zahlen stammen aus dem **nativen gelösten**
Datensatz `tyres/output/reconstruction/sport225-onepoint-native-matrix-20261130/observation.json`.
Dieses **historische Zahlenbeispiel** erklärt die Matrixbildung allein aus
nativen Endzuständen; es war damals noch kein Beleg für unabhängig gelöste
Fall-1-/Fall-2-Endzustände. Der spätere Quellabschluss ist unten getrennt
ausgewiesen.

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
Der gespeicherte native Sport225-Einpunktlauf enthält die vollständige
Fall-4-Matrix und ihren Lookup-Datensatz. Die unabhängige Inversion der
**nativen** Matrix trifft alle zwölf Headerfelder bitgenau. Der Quell-Observer
rekonstruiert aus den aufgezeichneten nativen Endknoten die Case-1- und
Case-2-Matrizen mit je 36/36 sowie die acht My-/Mz-Felder aus Case 4 mit
8/8 bitgenauen Werten. Das waren historische, isolierte Prüfungen der
Reduktion und Algebra mit nativen Knotenzuständen als Eingabe.
Aus dem nativen gelösten Case-0-Knotenzustand sind außerdem die acht
Baseline-Headerfelder 0..3 und 5..8 bitgenau rekonstruiert; Feld 4 hat einen
separaten Ringrotationsnachweis.

**Neuer Fünf-Test-Quellabschluss für den Sport225-Einpunkt:** Die fünf
Strukturtests sind nun aus eigenen Zuständen konvergiert und ergeben die
vollständige [Quellmatrix](../../tyres/output/reconstruction/sport225-source-full6x6-matrix-20261205-v3.json).
Gegen die getrennte native Fall-4-Aufnahme stimmen **32/36**
Compliance-Doubles bitgenau überein; die größte absolute Abweichung der vier
anderen beträgt `1,0938709212295143e−17`. Die aus dieser **Quellmatrix**
berechneten zwölf kompakten Inverswerte stimmen **8/12** bitgenau mit Native
überein, bei höchstens `8,298666216433048e−7` absoluter Abweichung. Davon
zu unterscheiden sind die **12/12** bitgenauen Werte bei der Inversion der
**nativen** Matrix und die **12/12** exakt übertragenen Quellwerte im
[MATLAB-Verbrauch](../../tyres/output/reconstruction/sport225-source-full6x6-matlab-review-20261205.json)
(Quellrecord gegen MATLAB, nicht gegen Native). Der
[Belegaudit](../../references/rf2-reconstruction/rf2-core-evidence-audit-20261205.md)
prüft Report- und Checkpoint-Bindungen. Der Matrixlinie liegt ein älterer
nativer Idle-Kontrollvorfahr zugrunde; die fünf strukturellen Integrationen
sind Quellrechnungen. Dies belegt einen Betriebspunkt, kein mehrpunktiges
Produktionsgitter.

Eine frühere Untersuchung lokalisierte die erste beobachtete Case-5-Abweichung
in den Integrationsschritten 98–111: Schritt 97 stimmte im Quell-Replay
bitgenau, bei Schritt 112 waren bereits die vorherigen Kräfte verschieden.
Dieser historische Schluss ist bedingt durch
zwei separat dokumentierte laufabhängige Headerwerte. Die Zellrotationen
bleiben bei Schritt 112 und 127 gleich und weichen erst bei 128 ab. Details
stehen in [der damaligen Native-Aufnahme](../../references/rf2-reconstruction/sport225-case5-counter127-conditional-parity-20261130.md).
