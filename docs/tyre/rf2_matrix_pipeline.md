# rFactor 2: vom Reifenquerschnitt über die Strukturmatrix zur Kontaktkraft

Stand: 05.12.2026. Diese Übersicht beschreibt den im Projekt rekonstruierten Ablauf. Ein **Betriebspunkt** ist zunächst eine Kombination aus Druck, Karkassentemperatur und Drehzahlquadrat. Für jeden Betriebspunkt entstehen strukturelle Messwerte. Erst die Sammlung dieser Datensätze bildet die große Lookup-Tabelle. Die physikalischen Bauteile und Zustände fasst die [Modellkarte](rf2_physical_model_map.md) zusammen.

Eine wichtige Präzisierung: Es gibt hier nicht sechs unabhängige 6×6-Matrizen. Die Automatik baut **eine 6×6-Nachgiebigkeitsmatrix** auf und löst anschließend **sechs Gleichungssysteme**, um ihre sechs inversen Spalten zu berechnen. Ein12-Feld-Ausschnitt dieser Inversen wird gespeichert. Zusätzlich existieren Zwischenmatrizen nach den einzelnen Strukturtests.

## Der gesamte Datenfluss

```mermaid
flowchart TD
  A[TGM: Querschnitt, Materialien, Ply-Lagen und QSA-Achsen] --> B[Geometrie, Massen, Verbindungen und Gas initialisieren]
  B --> C[Je P/T/omega²: Grundzustand + Fx, Mx, Fy, My]
  C --> D[Ringmittelpunkt und Ringrotation beobachten]
  D --> E[6x6 Nachgiebigkeit C]
  E --> F[Sechsmal C v = Einheitsvektor lösen]
  F --> G[12 Einträge aus C invers in Header12 bis23]
  C --> H[Trägheiten und unbelastetes Gasvolumen]
  H --> I[24 Headerwerte und4 Werte je Querschnittsknoten]
  G --> I
  J[Weitere Kontakt-/Lasttests: elf Patch-Fälle] --> K[PatchV1: R-Metadaten und D-Kontaktfelder]
  J --> L[Volumenpolynom über Kontakt-Normalkraft]
  L --> I
  I --> M[LookupV2: gespeichertes P/T/omega²-Gitter]
  M --> N[Querschnitt auf7 Abtastpunkte reduzieren: Runtime52]
  N --> O[Acht Gitterecken interpolieren]
  K --> P[Lokale Patchlast und Normaldämpfung]
  O --> P
  P --> Q[Zwei Borsten: Haftung, Gleiten, Zustandswechsel]
  Q --> R[Kräfte und Momente summieren; Wärme und Verschleiß fortschreiben]
```

Die Diagrammlinien beschreiben die rekonstruierte Verarbeitung. Sie bedeuten nicht, dass bereits ein kompletter neuer TGM-Lookup aus allen konvergierten Tests erzeugt und als Gesamtmodell validiert wurde.

## 1. TGM-Eingaben und Koordinaten

| Eingang | Verwendung und Einheit |
|---|---|
| `Geometry=(X,Y,thickness)` | Meter. Im belegten nativen Aufbau istX die Koordinate entlang der Reifenachse,Y die Profilradiuskoordinate; ein rotationssymmetrischer Punkt entsteht als `(X,Y*cos(theta),Y*sin(theta))`. Die Geometrie nicht aufgrund anderslautender älterer Arbeitsnotizen vertauschen. |
| `TreadDepth`, Ply-Dicken | Meter; Profil-/Gummidicke und Laufstreifentiefe sind unterschiedliche Größen. |
| `BulkMaterial`, `TreadMaterial`, Ply-Material | Temperaturabhängige Materialzeilen; unter anderem Dichte, Elastizität, Wärmekapazität und Leitfähigkeit. Ihre Spalten und native Interpolation bleiben explizit. |
| `NumNodes`, `NumSections`, `NumLayers` | Anzahl Profilknoten, Umfangssektoren und Strukturlagen; kein Druck-/Temperaturgitter. |
| `GaugePressure` | Überdruck inPa; bei Gasgleichungen wird mit101325Pa zum Absolutdruck ergänzt. |
| `CarcassTemperature` | Kelvin; Celsiusanzeige ist eine UI-Umrechnung. |
| `RotationSquared` | Quadrat der Winkelgeschwindigkeit,rad²/s²; weder Drehzahl inrpm noch bereits eine Winkelgeschwindigkeit. |

Der strikte Parser erhält wiederholte Node-Abschnitte und Zeilennummern. Er repariert mehrdeutige Zahlen nicht automatisch. Die native Innengeometrie, Massenverteilung und Ringgewichtung werden getrennt aufgebaut. Ein einfacher Mittelwert aller Knoten würde die nachfolgenden Ringbeobachtungen ändern.

Code: [tgm_input.py](../../tyres/reconstruction/tgm_input.py), [qsa_geometry.py](../../tyres/reconstruction/qsa_geometry.py), [qsa_observers.py](../../tyres/reconstruction/qsa_observers.py). Die oben benannten Achsen sind Reifen-/Strukturkoordinaten. Die Runtime transformiert sie mit der Ringorientierung in Weltkoordinaten; sie dürfen nicht pauschal als Fahrzeuglängs-/querachse eingesetzt werden.

## 2. Fünf Strukturtests je Betriebspunkt

| Test | Anregung | Auswertung |
|---|---|---|
| 0 | Grundzustand | Referenzmittelpunkt/Rotation, Trägheiten und Gasvolumen |
| 1 | KraftFx mit Amplitude `40*TotalMass` | X-Verschiebung und X-Rotation relativ zum Grundzustand |
| 2 | MomentMx mit Amplitude `12.5*TotalMass` | X-Verschiebung und X-Rotation relativ zum Grundzustand |
| 3 | KraftFy mit derselben Kraftamplitude | Y-/Z-Verschiebungen und Y-/Z-Rotationen |
| 4 | MomentMy mit derselben Momentamplitude | Y-/Z-Verschiebungen und Y-/Z-Rotationen |

Die erzeugten Kraft- und Momentgrößen werden in N bzw. Nm verwendet. Baseline und X-Tests laufen im belegten Automatikablauf achsensymmetrisch, die Y-Tests mit vollständiger Umfangsassemblierung. Jeder Test beginnt mit frischer Strukturinitialisierung; bestimmte Reglerhistorien werden nativ weitergetragen. Der native Strukturpfad prüft nach 1.000-Schritt-Blöcken den Kraftfehler und geht erst bei 100 % numerischem Fortschritt zur nächsten Stufe. Diese numerische Schwelle ist von der physikalischen Modellgültigkeit zu unterscheiden.

Der native Case-1-Eintritt ist nun als vollständiger Vor-Integrationszustand
aus demselben Aufruf wie das erfolgreiche Case-0-Ende aufgezeichnet. Case 0
erreichte die Abschaltschwelle nach 20.000 Schritten. Zwischen Case-1-Setup
und erster Integration gab es keinen Aufruf des abgegrenzten
achsensymmetrischen Kraft-Assemblers. Positionen, Geschwindigkeiten und
Kräfte werden neu gesetzt; Zähler, Rampe und Dämpfung laufen weiter. Eine
Quellrekonstruktion dieser Initialisierung stimmt mit allen aufgezeichneten
Case-1-Feldern bitgenau, **wenn** der native Case-0-Endzustand samt Reglern
vorgegeben wird. Der inzwischen vollständig aus der TGM gerechnete Case 0
erreicht die native 20.000-Schritte-Grenze ebenfalls. Von diesem unabhängig
berechneten Zustand aus sind Case-1-Position, Geschwindigkeit, Masse, Kraft
und Kontaktbetrag am Eintritt bitgenau; die native Messung zeigt dort
null neue Achsenkraft-Aufrufe. Die Case-0-Trajektorie selbst ist sehr nah,
aber nicht bitgenau, und getragene Dämpfung/Reglerhistorie weichen gering ab.
[Native Messung](../../references/rf2-reconstruction/sport225-case1-linked-entry-result-20261130.md),
[unabhängiger Übergangsvergleich](../../references/rf2-reconstruction/sport225-case0-case1-independent-linked-comparison-20261130.md).

Eine neue phasenidentische native Aufnahme und der unabhängig fortgesetzte
Quelllauf erreichen Fall 1 beide bei lokalem Schritt 48.000 und globalem
Zähler 68.000. Die Restfehler unterscheiden sich um 4,27e-10 N. Von 11.956
Kraftzeilen sind 11.662 bitgleich, der größte Positionsunterschied beträgt
3,75e-15 m. Damit ist der Abschlussschritt reproduziert, die vollständige
Trajektorie aber noch nicht bitgleich. [Fall-1-Endvergleich](../../references/rf2-reconstruction/sport225-case1-source-success-and-native-oracle-limit-20261201.md).

Der anschließend **frisch aus der TGM** aufgebaute Fall-2-Eintritt stimmt
mit dem nativen Setup vor der ersten Integration in allen 11.956 Knoten und
54.000 ausgewählten Bulk-Werten bitgenau. Nativ laufen davor zwei
Anzeige-Getter mit alter Fall-1-ID bei Anzeigezähler 70; Fall 2 beginnt bei
Anzeigezähler 71. Übernommene Reglerwerte behalten kleine Unterschiede aus
dem Fall-1-Endzustand. Die erste Fall-2-Integration ist damit separat zu
prüfen. [Fall-2-Eintritt](../../references/rf2-reconstruction/sport225-case2-native-entry-comparison-20261201.md).

Die neue Sport225-Aufnahme zeigt erfolgreiche Rückgaben der Strukturtests 0, 1 und 2 bei den lokalen Schrittzählern 19.999, 47.999 und 29.999. Ihre aus den aufgezeichneten Kräften berechneten Fehler sind 0,00014598, 0,00013242 und 0,00016560 N, jeweils unter der nativen Schwelle von 0,00019311 N. Die Rückgaben sind damit nach diesem **numerischen** Kriterium konvergent. [Native-Zwischenstufen](../../references/rf2-reconstruction/sport225-early-structural-native-result-20261130.md).

Der unabhängig aus der TGM gerechnete Sport225-Grundfall 0 verwendet den
Gridpunkt 234100 Pa Überdruck, 353,15 K und zwei Kraft-Neuberechnungen vor
der ersten Integration. Er stimmt an den fünf gemessenen Startbarrieren bis
Schritt 3 bitgenau und erfüllt bei Schritt **20.000** dieselbe
Abschaltschwelle wie ModMode. Der Endzustand ist numerisch sehr nah, aber
noch nicht bitgenau: aktive Positionen weichen höchstens 7,64e-14 m und
aktive Kräfte höchstens 3,04e-8 N ab; die neun daraus neu berechneten
Basis-Headerfelder sind nicht bitgleich. [Quellkonvergenz](../../references/rf2-reconstruction/sport225-case0-corrected-convergence-20261130.md),
[Endvergleich](../../references/rf2-reconstruction/sport225-case0-completed-native-comparison-20261130.md).

Diese frühen Bitgleichheiten gelten für den damals gemessenen nativen Lauf.
Eine weitere frische Case-0-Aufnahme mit demselben geprüften Reifen, Profil,
Leerlaufzustand und Regler-Vorlauf unterscheidet sich bereits bei Zähler 3
von jenem nativen Lauf: Genau 294 aktive Knoten haben andere Positionen,
Geschwindigkeiten und Kräfte. Die erste abweichende Phase zwischen Preflight
und Integration wurde noch nicht aufgezeichnet. Daher darf die neue Folge
ab Zähler 3 nicht zur Lokalisierung einer späteren Quellabweichung benutzt
werden. [Laufvariabilität](../../references/rf2-reconstruction/sport225-case0-midpoint-run-variability-20261130.md).

Die Beobachter verwenden native Ringgewichtung und Winkelreduktion. Rotationsdifferenzen werden in Radiant geführt; der Winkelhelfer begrenzt Differenzen auf `[-pi,pi)`. Belastete Y-/Z-Antworten werden beim Matrixaufbau direkt verwendet; nur die X-Antworten subtrahieren den Grundzustand. Eine vermeintlich symmetrischere Differenzenbildung wäre eine Änderung des Verfahrens.

Belege und ausführbarer Ablauf: [Strukturpipeline](rf2_structural_pipeline.md), [qsa_compliance.py](../../tyres/reconstruction/qsa_compliance.py). Die rekonstruierte Offline-R1-Automatik hat Grundzustand, Fx und Mx konvergiert; Fy steht nach 600 Vollmodellschritten noch bei 21,20547 N Restfehler gegen 0,016410 N Schwelle, My wurde noch nicht gestartet. Die [Fy-Diagnose](../../references/rf2-reconstruction/r1-fy-residual-diagnosis124-127.md) zeigt, dass der zuvor beinahe konstante Summenrest kein belegtes Plateau war: Maximum und Mittelwert änderten sich gegenläufig. Im nächsten unveränderten 100-Schritt-Block sank der Summenrest wieder, während sich der Hotspot verschob und die kinetische Energie weiter fiel. Das ist kein nativer tTool-Endzustandsbeleg und keine abgeschlossene Fünf-Test-Folge. Referenzen: [R1-Grundzustand](../../references/rf2-reconstruction/r1-auto-baseline-converged.json), [Fy-Checkpoints 124–127](../../references/rf2-reconstruction/r1-auto-frames126-127-compiled-stages.json), [Frame 128](../../references/rf2-reconstruction/r1-auto-frame128-summary.json). Für einen echten nativen Matrixvergleich siehe die [Vergleichscheckliste](../../references/rf2-reconstruction/qsa-native-matrix-comparison-checklist.md).

Ein separater nativer R1-Lauf blieb an acht gemessenen Fy-Barrieren zwischen
Schritt 722799 und 723499 oberhalb derselben Abschlussschwelle und zeigte
eine starke Kraftspitze. Das ist eine [begrenzte Konvergenzbeobachtung](../../references/rf2-reconstruction/r1-qsa-fy-batch-progress-v3-findings.md),
kein Beweis dauerhafter Nichtkonvergenz. Die früheste gemessene Abweichung
zwischen nativer und Offline-Fy-Trajektorie liegt vor der ersten Integration
in der Kraftvorbereitung oder Assemblierung. Bei identischem nativen
Eingangszustand weicht die zusammengesetzte Kraft in Schritt 24 höchstens
2,36e-8 N ab; siehe [Kraftgrenzen](rf2_force_exactness.md).

Eine spätere, vollständigere Aufnahme des **ersten** nativen Fy-Schritts
lokalisierte und beseitigte die verbleibende Bulk-Abweichung: Die erste
polare Normalensumme beginnt nativ bei Sektor 0. Mit dieser Summenordnung
stimmen 33.000/33.000 Cell-Wörter ohne Zeiger und 86.940/86.940
Kraftkomponenten am Bulk- und Kraftausgang bitgenau. Dieser neue Vergleich
verwendet den nativen Eingangszustand desselben Schritts. Die vorherige
Offline-Fy-Trajektorie und ihr späterer Konvergenzverlauf werden dadurch
nicht rückwirkend zu einer unabhängig berechneten nativen Folge.
[Erstschritt-Beleg](../../references/rf2-reconstruction/r1-fy-first-step-bulk-norm-order-20261130.md).

## 3. So entsteht die 6×6-Matrix

Die **native Speicherordnung** verwendet Belastungen als Zeilen und Antworten als Spalten:

- Zeilen: `Fx,Fy,Fz,Mx,My,Mz`.
- Spalten: `x,y,z,rotation_x,rotation_y,rotation_z`.

Nach allen vier Störungen hat die Matrix diese Struktur:

```text
       x    y    z    rx   ry   rz
Fx     a    0    0    b    0    0
Fy     0    c    d    0    e    f
Fz     0   -d    c    0   -f    e
Mx     g    0    0    h    0    0
My     0    i    j    0    k    l
Mz     0   -j    i    0   -l    k
```

Beispielsweise gilt `a=(x_Fx-x_0)/F`, `b=(rx_Fx-rx_0)/F`, `g=(x_Mx-x_0)/M`, `h=(rx_Mx-rx_0)/M`. Die Y-Z-Paare werden mit den dargestellten Vorzeichen aus den Y-Tests abgeleitet; zusätzliche unabhängige Fz-/Mz-Tests sind für diesen Block nicht erforderlich. Insgesamt werden 20 Speicherplätze beschrieben. Die 16 übrigen Plätze bleiben0 nach der nativen Einheitsinitialisierung und dem Überschreiben aller Diagonalelemente.

Die neue Einpunktaufnahme zeigt die Reihenfolge im Speicher: Nach Grundfall 0 ist die Live-Matrix noch die Einheitsmatrix. Fall 1 schreibt die row-major-Felder 0 und 3, Fall 2 zusätzlich 18 und 21. Diese vier Werte sind bitgenau gleich den entsprechenden Feldern einer unabhängig aufgenommenen fertigen Fall-4-Matrix. Parallel hat schon Fall 0 die neun Basiswerte und die Knotenfelder des Lookup-Datensatzes neu berechnet; die zwölf gespeicherten inversen Werte bleiben zu diesem Zeitpunkt noch die Eingabe aus der TGM. [Messbeleg](../../references/rf2-reconstruction/sport225-early-structural-native-result-20261130.md).

Mit **nativen** Endknoten als Eingabe reproduziert der Quell-Observer mit
Python-Trigonometrie die Case-1-Matrix in 35/36 und die Case-2-Matrix in
34/36 binären Double-Werten. Der isolierte, zum installierten ModMode-Build
passende CRT-Tabellenzweig für `atan2` und der native Sinus/Cosinus-Pfad
schließen diese Beobachter-Lücke für die gespeicherten Zustände: beide
Matrizen stimmen dann **36/36 bitgenau**. Das prüft die Beobachtung und
Reduktion, ersetzt aber keinen unabhängig gelösten Fall 1 oder 2.
[Observer-Vergleich](../../references/rf2-reconstruction/sport225-early-matrix-observer-replay-20261130.md),
[CRT-Winkelbeleg](../../references/rf2-reconstruction/sport225-ring-crt-atan-matrix-parity-20261130.md).

In einer zusammenhängenden Case-0/1/2-Aufnahme stimmt inzwischen auch die
erste **eigenständig berechnete** Case-2-Integration mit dem nativen Zustand
überein: 11.956/11.956 Knotenreihen für Kraft, Geschwindigkeit, Position,
Masse und Kontakt bei Eintritt, Austritt und Planung; der erste Restfehler
ist in beiden Läufen exakt 182,08096521710706 N. Eine konvergierte
eigenständige Case-2-Matrix folgt daraus noch nicht.
[Case-2-Erstschrittvergleich](../../references/rf2-reconstruction/sport225-case2-native-firststep-comparison-20261204.md).

Die unabhängige Case-2-Rechnung konvergiert inzwischen wie tTool bei
30.000 Schritten, globalem Zähler 98.000 und exakt demselben Restfehler
0,00016560232559769636 N. Sämtliche gespeicherten Knotenkräfte sowie die
aktiven Positionen und Geschwindigkeiten stimmen bitgenau. Die aus den
eigenständigen Grund-/Mx-Endzuständen berechneten Einträge C[3,0] und
C[3,3] weichen noch um 1,09e-17 bzw. -1,78e-18 von den jetzt gemeinsam
erfassten nativen Matrixfeldern ab. Mit nativen Grund-/Mx-Endknoten trifft
derselbe Observer beide Felder bitgenau. Die vollständige eigenständige
Matrix benötigte zu diesem damaligen Zeitpunkt noch die gelösten 3D-Fälle
Fy und My; der spätere vollständige Abschluss steht unten in der Evidenztabelle.
[Case-2-Quellabschluss und Matrixvergleich](../../references/rf2-reconstruction/sport225-case2-source-success-and-matrix-20261204.md).

Der anschließende erste volle 3D-Schritt von Case3 ist ebenfalls unabhängig
aus dem frischen Quellnetz geprüft. Bei Eintritt, Austritt und Planung
stimmen sämtliche 11.956 Knotenreihen für Kraft, Geschwindigkeit, Position,
Masse, Kontakt und vorherige Kraft sowie die ausgewählten Bulkwerte und
Reglerfelder bitgenau. Der Restfehler liegt noch bei 182,08090931677563 N.
Der Erstschritt belegt somit den 3D-Rechenpfad, noch keinen gelösten
Fy-Matrixeintrag.
[Case-3-Erstschrittvergleich](../../references/rf2-reconstruction/sport225-case3-source-firststep-parity-20261204.md).

Aus den separat gespeicherten nativen Case-4-Endknoten ergeben sich alle
**8/8** My/Mz-Matrixfelder bitgenau, und zwar in zwei unabhängigen
Einpunktaufnahmen. Ein neuer erfolgreicher Case-3-Fy-Mitschnitt liefert nun
auch die zuvor fehlenden gelösten Knoten: Sein Quellbeobachter reproduziert
alle **8/8** Fy/Fz-Matrixfelder bitgenau. Beide Vergleiche beginnen bei
nativen Endzuständen und beweisen keine unabhängig gelöste Fy/My-Trajektorie.
[Case-3-Reduktion](../../references/rf2-reconstruction/sport225-case3-fy-matrix-observer-parity-20261130.md),
[Case-4-Reduktion](../../references/rf2-reconstruction/sport225-case4-my-matrix-observer-parity-20261130.md).

| Block von C | Einheit |
|---|---|
| Kraftzeilen / Verschiebungsspalten | m/N |
| Kraftzeilen / Rotationsspalten | rad/N |
| Momentzeilen / Verschiebungsspalten | m/(Nm) |
| Momentzeilen / Rotationsspalten | rad/(Nm) |

Für die übliche Darstellung mit Spaltenvektoren bedeutet diese gespeicherte Orientierung `Antwort=C^T*Belastung`. Der Code speichert die Matrix trotzdem in seiner nativen Orientierung. Eine stille Transposition würde die Auswahl der späteren Headerfelder verfälschen.

Für jede Spalte wird `C*v_i=e_i` gelöst. Der native Gauß-Löser arbeitet mit Pivotwahl nach Betrag und weist exakt nullwertige Pivots zurück. Es wird keine Pseudoinverse oder frei gewählte Regularisierung ergänzt. Vier Zwischenstufen mit je sechs Löserspuren machen den Aufbau nachvollziehbar.

Aus `K=C^-1` kommen diese row-major-Indizes in Header12..23:

`0,3,7,8,10,11,18,21,25,26,28,29`.

Das entspricht `K00,K03,K11,K12,K14,K15,K30,K33,K41,K42,K44,K45`. Der Begriff „Steifigkeit“ benötigt weiterhin die oben erklärte Speicherorientierung und die gemischten Kraft-/Moment-/Weg-/Winkeleinheiten. Weitere Zuordnungen einzelner gemischter Felder werden nicht aus einem Zahlenwert geraten.

Details: [6×6-Matrix und Zwischenstufen](rf2_qsa_compliance_matrix.md).
Die sechs Löser und Headerauswahl sind rekonstruiert und analytisch getestet.
Zwei unabhängige native Sport225-Einpunktläufe mit frischem Prozess, gleichem
Reifen und virgin Scheduler schlossen jeweils alle fünf Strukturtests ab.
Ihre 36 Matrixwerte, zwölf Inverswerte, 24 Headerwerte und 196 Knotenwerte
sind bitgenau gleich; auch der komplette 1.760-Byte-Lookup-Datensatz ist
bytegleich. Die unabhängige Inversion reproduziert die zwölf gleichzeitig
gespeicherten Headerfelder exakt (Identitätsrest 3,87e-18). Der historische
Originaleintrag am gleichen P/T/omega²-Punkt weicht weiterhin ab. Die zwei
frischen Läufe schließen Wiederholungsstreuung **unter diesen Bedingungen**
als Erklärung aus; ursprüngliche Solverversion und Gitterhistorie bleiben
unbekannt. Die volle Gittererzeugung ist noch nicht reproduziert. Ein nativer
Zwei-Druckpunktlauf nutzt denselben Ziel-Datensatz nach einem vorherigen
Druckpunkt: Vier der 36 Matrixwerte und alle 196 Knotenwerte ändern sich.
Der Gitterkontext beeinflusst das Ergebnis messbar. Ein frischer Lauf mit
allen ursprünglichen 60 Gitterpunkten erreichte Zieltest 144 nach 32,5 Minuten.
Sein Eintrag unterscheidet sich erneut: Gegenüber dem historischen TGM-Eintrag
weichen alle zwölf inversen und alle 196 Knotenwerte ab. Der aktuelle
vollständige Gitterverlauf allein reproduziert das historische Ergebnis also
nicht. Die Ghidra-Prüfung zeigt einen möglichen Weg über prozessglobale
Residuenhistorie und Zeitrampenfaktor; dieser Weg ist noch nicht als alleinige
Ursache isoliert. Die erzeugende Version und weitere Startbedingungen des
historischen Eintrags sind unbekannt. Siehe
[Zwei-Druckpunkt-Messung](../../references/rf2-reconstruction/sport225-two-pressure-matrix-route-20261130.md)
und [Original-Gitter-Messung](../../references/rf2-reconstruction/sport225-full-grid-record28-route-20261130.md)
sowie [Ghidra-Auswertung](../../references/rf2-reconstruction/sport225-ghidra-grid-history-audit-20261130.md).
[Matrix-Erfassung](../../references/rf2-reconstruction/sport225-onepoint-native-matrix-route-20261130.md),
[frischer Wiederholungsvergleich](../../references/rf2-reconstruction/sport225-fresh-matrix-repeat-result-20261130.md).

Ein Vergleich der drei vorhandenen Erfolgs-Pakete zeigt genauer, wo der
**frische** Gitterkontexteffekt sitzt: Der numerische Fall-4-Endzustand und
alle 32 Matrixfelder außerhalb des X-Blocks sind bitgenau gleich. Bereits
Fall 0 speichert andere Grundzustands- und Profilwerte. Seine X-Basisänderung
erklärt höchstens etwa 1,7 % der vier abweichenden X-Matrixfelder; die
belasteten X-Antworten aus Fall 1 und 2 müssen ebenfalls verschieden sein.
Der historische TGM-Eintrag bleibt davon getrennt und hat unbekannte
Generator-Provenienz. [Endzustandsvergleich](../../references/rf2-reconstruction/sport225-matrix-case4-endstate-crossrun-20261130.md).

Ein neuer Sport225-Patch-Vergleich reicht vom nativen Counter-512-Zustand bis
vor Counter 538: 26 Quellcode-Schritte stimmen bei Positionen,
Geschwindigkeiten, bisherigen Kräften und Reglerfeldern bitgenau. Der
Counter-512-Rotationsrefresh stimmt für alle 527.040 gespeicherten
Rotationswerte; die TGM liefert die übrigen geprüften Cell-Felder.
Der Anfangszustand des Patch-Falls und seine erste Kraft sind ebenfalls
bitgenau rekonstruiert, wenn die nativen Fallkontrollen vorgegeben sind.
Ein neuer, quellseitig fortgesetzter Vergleich stimmt bei den ausgewählten
Zählern 32, 33, 64, 65, 95, 96 und 97 einschließlich Kräften, Scheduler und
allen 527.040 gespeicherten Rotationswerten bitgenau. Die damalige Aufnahme
zeigte als erste ausgewählte Abweichung Schritt 112; die genauere Aufnahme
unten lokalisiert den fehlenden Zwischenschritt nach der Integration von
Schritt 99. Die gespeicherten Zellrotationen des früheren Vergleichs bleiben
bei 112 und 127 noch gleich und weichen erst bei 128 ab. Der
Konvergenzvergleich bleibt offen.
[Aktueller Counter-127-Beleg](../../references/rf2-reconstruction/sport225-case5-counter127-conditional-parity-20261130.md),
[Enger Native-Vergleich](../../references/rf2-reconstruction/sport225-case5-narrow-native-comparison-20261130.md),
[Midpoint-Beleg](../../references/rf2-reconstruction/sport225-case5-midpoint-native-comparison-20261130.md),
[26-Schritt-Beleg](../../references/rf2-reconstruction/sport225-step512-to538-source-replay-20261130.md),
[Startbeleg](../../references/rf2-reconstruction/sport225-patch-source-start-first-step-20261130.md).

Eine zusätzliche Prüfung der gespeicherten Zustände 97, 112, 127 und 128
zeigt jeweils mindestens 1,2 mm Abstand sämtlicher Knoten von der
Kontaktebene. Die bekannte Abweichung des Ebenenoffsets von rund 49 nm
erzeugt in diesen Zuständen keine Ebenenkraft; auch die dokumentierten
Patch-Kraft- und Breitenreglerpfade verwenden ihn dort nicht. Zwischenphasen
und andere Verbraucher bleiben ungeprüft.
[Offset-Grenze](../../references/rf2-reconstruction/sport225-case5-plane-offset-gate-20261130.md).
Ein neuer Quell-Sensitivitätslauf setzt ab Checkpoint 32 genau den nativen
Ebenenoffset und die um 1000 verschobene Scheduler-Epoche ein. Schritt 97
bleibt mit allen 35.868 Positions-, Geschwindigkeits- und Kraftkomponenten
bitgenau; Schritt 112 weicht trotz nun gleicher Kontrollwerte weiterhin in
allen drei Vektoren ab. Diese beiden bekannten laufabhängigen Unterschiede
reichen also als Erklärung nicht aus. Die damalige Historienauswertung
begrenzte den unterschiedlichen Kraftmittelwert auf eine Abtastung bei
**99, 103 oder 107**; die inzwischen aufgezeichneten Zwischenphasen ersetzen
diese indirekte Grenze.
[Kontrollwert-Gegenprobe](../../references/rf2-reconstruction/sport225-case5-control-normalized-replay-20261130.md),
[Historiengrenze](../../references/rf2-reconstruction/sport225-case5-history-step107-bound-20261130.md).

Die neue Sport225-Aufnahme enthält für 97, 99, 103, 107 und 112 jeweils
einen Zustand direkt nach der Integration und einen am Eintritt des nächsten
Schritts. Bis einschließlich `99_exit` stimmen vier Knotenvektoren mit je
35.868 Komponenten und alle 527.040 gespeicherten Zellrotationen bitgenau
mit dem TGM-basierten Replay überein. Zwischen `99_exit` und dem nächsten
Eintritt schreibt tTool ausschließlich die aktuellen Kräfte aller 11.956
Knoten neu. Ein einmaliger Aufruf der bereits rekonstruierten
Kraft-Assembly ohne Integrationsschritt reproduziert diesen Übergang und
alle zehn ausgewählten Zustandsphasen bis 112 bitgenau. Der Zeitraum
überspannt das Ende eines 100-Schritte-Blocks; der Live-Hook belegt, dass
der Anzeige-Getter „Convergence Criteria“ die Kraft-Assembly mit
`recompute=1` aufrufen kann. Ob genau dieser Getter den Sprung im gemessenen
Block verursacht hat, ist noch nicht dynamisch belegt. Ebenenoffset und
absolute Scheduler-Epoche unterscheiden sich weiterhin zwischen den
verglichenen nativen Läufen; die Paritätsaussage bleibt auf die ausgewählten
Zustandsfelder und diese Kontrollgrenze beschränkt. Diese zusätzliche
Neuberechnung ist kein neuer Material- oder Kontaktterm.
[Native-Grenze](../../references/rf2-reconstruction/sport225-case5-step99-scheduler-force-refresh-20261130.md),
[Replay](../../references/rf2-reconstruction/sport225-post99-refresh-replay-20261130.md),
[UI-Aufrufpfad](../../references/rf2-reconstruction/sport225-step99-ui-force-refresh-candidate-20261130.md).

Am vorhandenen R1-Lookup-Gitterpunkt 28 (210 kPa Überdruck, 348,15 K,
Stillstand) sind die zwölf gespeicherten inversen Felder direkt dekodiert.
Unter der oben belegten Blockstruktur ergänzen sie eine invertierbare 6×6-Matrix;
der algebraische Rückinversionsrest ist höchstens 2,22e-16. Die Ergänzung der
24 nicht gespeicherten Felder ist eine bedingte Rekonstruktion, keine weitere
native Messung. [Werte, Einheiten und Konditionierung](../../references/rf2-reconstruction/r1-stored-matrix-analysis.md).

## 4. LookupV2 und PatchV1 sind unterschiedliche Datenkörper

### LookupV2: ein Datensatz je P/T/omega²

Für N Profilknoten enthält ein Datensatz `24+4*N` float64-Werte, also `192+32*N` Bytes. Der native Inhalt ist little endian. Fünf Zeichen der verwendeten Basis85-Darstellung transportieren ein 32-Bit-Wort; Textkodierung und numerischer Datentyp sind unterschiedliche Ebenen.

| Headerposition, nullbasiert | Rekonstruierter Inhalt |
|---|---|
| 0..2 | Gesamte Trägheitskomponenten aus dem Grundzustand,kg*m² |
| 3 | X-Ringmittelpunkt,m |
| 4 | X-Ringrotation,rad |
| 5..7 | Ringträgheitskomponenten,kg*m² |
| 8 | Gasvolumen bei Kontakt-Normallast0,m³ |
| 9..11 | Weitere Koeffizienten des Last-Volumen-Polynoms,m³/N,m³/N²,m³/N³ |
| 12..23 | Zwölf Einträge aus der inversen Strukturmatrix |
| danach | Je Profilknoten vier doubles: zwei räumliche Koordinaten und zwei Richtungskomponenten |

Die vier Werte je Profilknoten stammen aus dem **äußeren Strukturlayer der
ersten Umfangssektion**: X und Profilradius Y werden aus dem gelösten Knoten
kopiert. Die zwei Richtungswerte sind X/Y einer winkelgewichteten Summe aus
bis zu zwölf benachbarten Flächennormalen. Mit aufgezeichnetem nativen
Case-0-Endzustand stimmen alle 196 Profilwerte des Sport225-Datensatzes
bitgenau. Der unabhängig aus der TGM gelöste Endzustand unterscheidet sich
noch minimal und erzeugt deshalb keine bitgleiche Profilfolge.
[Profilbeleg](../../references/rf2-reconstruction/sport225-case0-profile-direction-parity-20261130.md).

Aus den nativ gelösten Sport225-Case0-Knoten lassen sich auch die
Lookup-Headerfelder 0..3 und 5..8 bitgenau bilden (8/8 Werte). Die
Ringrotation in Feld 4 wurde separat geprüft. Dieser Vergleich setzt den
nativen Endzustand ein und belegt die Beobachterrechnung, noch nicht die
eigenständige QSA-Konvergenz.
[Baseline-Header-Beleg](../../references/rf2-reconstruction/sport225-case0-baseline-header-from-native-state-20261130.md).

Der Volumenblock entsteht zusätzlich aus vier ausgewählten Kontaktlasttests je Patch-Fall und einem eigenen4×5-Gleichungssystem. Seine Variable ist die **summierte Kontakt-Normalkraft inN**, nicht Einfederung oder Schlupf. Header8 bleibt das Grundvolumen; die übrigen Koeffizienten werden daran normiert. Siehe [Volumenpipeline](rf2_qsa_volume_pipeline.md).

Aus den sieben **bereits gespeicherten** R1-Patch-Volumenfällen rekonstruiert
die Druck-/Temperatur-/Rotationsmischung alle 180 Headerwerte 9..11 der 60
LookupV2-Gitterpunkte bitgenau. Header8 wird dabei als gespeichertes
Grundvolumen übernommen. Das belegt die Misch- und Serialisierungsrechnung,
noch nicht die unabhängige Erzeugung der Patch-Fälle aus der TGM.
[R1-Volumenmischung](../../references/rf2-reconstruction/r1-stored-patch-lookup-volume-blend-20261130.md).

Das Gitter wird abgelegt als `(p*AnzahlT+t)*AnzahlR+r`: Druck läuft am langsamsten, Rotation am schnellsten. Die Gesamtgröße beträgt `AnzahlP*AnzahlT*AnzahlR*(N+6)*32` Bytes. Format- und Prüfsummenbelege: [Container-Schema](../../tyres/tools/tgm_container_schema.py), [Writer](../../tyres/tools/tgm_container_writer.py). Ein erfolgreiches Lesen/Schreiben beweist die Formatverträglichkeit, nicht die physikalische Richtigkeit eines neu generierten Datensatzes.

Ein typisierter Writer packt Header und Profil in dieser Reihenfolge. Er
schreibt aus den gespeicherten R1-Werten alle 60 Datensätze als identische
144.000-Byte-Nutzlast. Für Sport225 ergibt die begrenzte Kombination aus
nativ gelöstem Case0-Zustand, nativer Case4-Compliance-Matrix und den drei
explizit übernommenen Patch-Volumenwerten einen bytegleichen 1.760-Byte-
Datensatz: 217 Werte werden nachgerechnet, Header 9..11 bleiben native
Eingaben. [Writer-Beleg](../../references/rf2-reconstruction/lookupv2-typed-record-writer-20261130.md).

Dieser ältere Writer-Nachweis verwendet native gelöste Eingänge. Der spätere
[Quell-Vorläufer vom 05.12.](../../references/rf2-reconstruction/sport225-source-lookup-precursor217-20261205.md)
berechnet dieselben 217 Indizes jetzt aus eigenem konvergiertem Case0 und
allen fünf eigenen Strukturtests. Er schreibt keinen vollständigen Record:
Header 9–11 fehlen in diesem Vorläufer ausdrücklich. Ihre
[Source-Volumenpipeline](../../references/rf2-reconstruction/sport225-source-patch-volume-header9-11-20261205.md)
benötigt konvergierte Patch-Tests. Diese 110 Tests liegen inzwischen vor;
der finale Lookup-/Export-/MATLAB-Nachweis daraus wird getrennt geprüft.
Bei der künstlich auf je einen
Achsenwert reduzierten TGM kann der native Seitenfall-Blend außerdem
[tatsächlich durch 0/0 laufen](../../references/rf2-reconstruction/sport225-onepoint-volume-zero-division-branch-20261205.md).
Der abgeschlossene native 115-Test-Lauf bestätigt jetzt NaN in Header 9–11
mit jeweils den Bits `0xfff8000000000000`. Für einen endlichen vollständigen
Export wird ein geeignetes mehrpunktiges Gitter benötigt.

Der frühere diagnostische Assembler erzeugte alle 220 Werte einschließlich
dieser drei NaNs. Seine damalige Linie nutzte zwanzig echte Tests für
Cases0/1 und leitete Cases2–6 unter einer Einpunkt-Äquivalenzannahme ab;
das ist ein erhaltener Zwischenbefund, nicht der heutige 110er-Nachweis.
Der komplette 1760-Byte-Puffer wurde damals unabhängig identisch erzeugt.
[Diagnostischer Source-Lookup](../../references/rf2-reconstruction/sport225-source-singleton-lookup-record-v3-20261205.md).
Die neue warme Folge hat dagegen alle elf Patchfälle mit je zehn Tests
tatsächlich bis zum Abschlusskriterium integriert. Ihr
[terminales V8-Journal](../../tyres/output/reconstruction/sport225-patch-cases2to10-warm-all-actual-v8-20261205/journal.json)
belegt die letzten 90/90, das
[vollständige Eingangsmanifest](../../tyres/output/reconstruction/sport225-patch-warm-all-actual-v8-manifest-full110-20261205.json)
alle 110. Die anfänglichen Regler-/Gridzustände dieser Linie haben noch
belegte native Vorfahren; sie ist keine reine TGM-Initialisierung.
Der [Actual110-LookupV5-Bericht](../../tyres/output/reconstruction/sport225-source-actual110-lookup-v5-20261205/report.json)
bindet das echte 70er-Subset der Cases0–6 an dieses 110er-Manifest und
erzeugt alle 220 diagnostischen Recordwerte, ohne abgeleitete Patchfälle.
Sein binärer Record hat SHA-256
`a726ec21af9ff94fc59c642a70842525671594e51643803d221c33a3c45d61b7`;
Header 9–11 bewahren die drei nativen NaN-Bitmuster. Der Record ist
ausdrücklich weder endlich noch für die Runtime geeignet.

### PatchV1: elf bedingte Kontaktfelder

Die Fallreihenfolge lautet `MID,LGP,HGP,LCT,HCT,LRS,HRS,NFX,PFX,NFZ,PFZ`. Jeder Fall besitzt einen eigenenR-Block mit 128 Bytes, entsprechend 16 doubles bzw. 32 Transportwörtern. Der aktuelle Arbeits-D-Block hat `N*156` float32-Werte (`N*12*13`). Auch mit Version1.103 kann diese volle Länge gespeichert werden. Ältere R1-Daten enthalten `N*12*7`; der native Lader erweitert jede 7er-Reihe auf 13 Werte, während der Schreiber die tatsächliche Vektorlänge ausgibt. [Formatbeleg](../../references/rf2-reconstruction/patch-v1103-load-expansion-and-write-shape.md). R undD sind keine gemeinsame6×6-Matrix.

**Zwischen den zehn Tests eines Falls:** Der native Controller setzt
Test0 frisch auf. Bei Test1 werden nach frischem Mesh-/Massen-/Referenzbau
die Endpositionen des vorigen Tests eingesetzt; bei Test2–9 ergibt ein
gültiger sequentieller Positionscache `2·latest−previous`. Kräfte und
Geschwindigkeiten werden nicht übernommen. Ramp, Damping und globale
Reglerhistorie werden getrennt weitergetragen. Die äußere ID ist
`Anzahl Strukturtests + case·10 + test`; die interne Millionerkennung ist
keine Cache-ID. Die ältere Source-Kaltlinie unten bleibt als Diagnose
erhalten. Die additive V7/V8-Warmserie ist inzwischen abgeschlossen:
Schon die isolierten Case7-Tests1/2 trafen die native Endlast bis auf
etwa 1,3e−8 N. [Reset-/Cacheaudit](../../references/rf2-reconstruction/sport225-patch-native-test-reset-audit-20261205.md),
[V7-Implementierung und Anfangsprüfung](../../references/rf2-reconstruction/sport225-patch-v7-warm-start-solver-20261205.md).

Die erste vollständige warme Quellserie war Case0: zehn echte
Abschlüsse ergeben mit demselben V3-R/D-Producer **7.643/7.644 bitgleiche
D-Werte**, maximal 0,015625 Pa und 0,000178714 Pa RMS Abweichung. R bleibt
in 8/16 Feldern bitgleich; die kleinen übrigen Differenzen sind im
[warmen R/D-Nachweis](../../references/rf2-reconstruction/sport225-case0-warm-source-patch-rd-20261205.md)
einzeln quantifiziert. Die folgenden älteren Kaltbefunde bleiben erhalten.
Case1 und sämtliche Tangentiallastserien wurden danach in der echten
110er-Folge abgeschlossen. Der nachgelagerte
[R/D-Orakelüberblick](../../tyres/output/reconstruction/sport225-patch-all-actual-v8-rd-oracle-summary-20261205.json)
zählt über alle elf Fälle 88/176 bitgleiche R-Doubles und
84.077/84.084 bitgleiche D-Werte; die sieben übrigen D-Werte weichen um
höchstens 0,015625 Pa ab. Das
[diagnostische Bundle](../../tyres/output/reconstruction/sport225-source-actual110-diagnostic-bundle-20261205/manifest.json)
transportiert Lookup und elf R/D-Fälle mit exaktem Container-Roundtrip,
ohne Fixture-Eingaben. In MATLAB R2025b sind der MAT-Bit-Roundtrip und je
44 R-/D-Indexzeugen exakt geprüft
([Bericht](../../tyres/output/reconstruction/sport225-actual110-matlab-review-20261205.json),
[Provenienz](../../tyres/output/reconstruction/sport225-actual110-matlab-review-provenance-20261205.json)).
Bundle und MATLAB-Transport sind diagnostisch; eine endliche Runtime-Tabelle
folgt daraus nicht. Der gesonderte
[Native-Gesamtvergleich](../../tyres/output/reconstruction/sport225-actual110-bundle-vs-native-20261205.json)
hat inzwischen auch den Exportcontainer mit einem unabhängigen TGM-Leser
bestätigt: Lookup-Nutzlast und -CRC sowie alle elf Patch-CRCs stimmen.
Beim Vergleich der selbst berechneten Werte mit dem nativen Gegenstück
sind **12/220 Lookup-Doubles bitgleich**: 0/9 in Header 0–8
(maximale absolute Differenz `1,4652723479002816e−12`), 3/3 NaNs mit
gleichen Bits in Header 9–11, 8/12 inverse Matrixfelder in Header 12–23
(maximal `8,298666216433048e−7`) und 1/196 Profilwerte in Header
24–219 (maximal `2,656347364293765e−12`). Diese absoluten Abstände
gehören zu Feldern mit unterschiedlichen Einheiten; sie sind keine
gemeinsame Fehlernorm. PatchR/D bleiben bei 88/176 beziehungsweise
84.077/84.084 bitgleichen Werten. Der native Vergleich ist ein
nachgelagertes Orakel, kein Input des Quellsolvers. Das Bundle bleibt wegen
der drei NaNs ausdrücklich diagnostisch und ungeeignet für die Runtime.

Ein frischer Sport225-Einpunktlauf schloss die zehn Kontakttests des ersten
Patch-Falls ab. Aus den im selben nativen Abschluss erfassten aufbereiteten
Testdatensätzen erzeugt der rekonstruierte D-Pfad alle 7.644 float32-Werte
bitgenau. Entscheidend ist, dass nur der erste Tiefenwert nach jedem
Glättungsschritt auf null begrenzt wird. Die vorgelagerte Erzeugung der zehn
Kontakttests aus TGM und Strukturzustand war durch diesen damaligen
Einzelvergleich allein noch nicht reproduziert.
[Native Patch-Messung](../../references/rf2-reconstruction/sport225-patch-case0-capture-route-20261130.md).

Im älteren Abschluss-Paket lag zunächst nur das erste finale `PatchR`-Double.
Aus denselben zehn nativen Testdatensätzen ergibt die Quellrechnung für diesen
Wert ein bitgenaues Ergebnis (**1/16**); die übrigen 15 finalen Werte waren
damals noch nicht erfasst. Für 49 Profilknoten wählen beide nativen Mittelpunkt-Indizes
Knoten 24. [Retained-R-Beleg](../../references/rf2-reconstruction/sport225-retained-final-patch-r0-20261130.md).
Die aus zwei getrennten nativen Testserien berechneten 16-Werte-Kandidaten
sind ebenfalls bitgenau gleich. Der am 05.12. gesicherte native Endblock
bestätigt inzwischen sämtliche 16 Werte sowie alle 30.576 D-Bytes im
unabhängigen Laufvergleich.
[Kandidatenvergleich](../../references/rf2-reconstruction/sport225-patch-r-candidate-crossrun-20261130.md).
[Finaler Orakelvergleich](../../references/rf2-reconstruction/sport225-final-patch-case0-crossrun-20261205.md).

Für Case0 liegen inzwischen auch zehn **eigene konvergierte** Kontaktzustände
vor. Daraus erzeugt der neue Producer R16 und sämtliche D-Felder. Er muss zwei
Profile auseinanderhalten: Das ursprüngliche TGM-Profil liefert die Fläche
für `Kontaktlast / Fläche` in Pa; das aufgepumpte Strukturprofil liefert die
vorbereiteten Ebenenhöhen und Kontaktkoordinaten. Die anfängliche Verwechslung
erzeugte rund 1,02 % relativen D-RMS-Fehler. Die korrigierte V3 liegt bei
0,03387 % beziehungsweise 97,44 Pa RMS und maximal 577,14 Pa. Root hat die
Ausgaben unabhängig identisch reproduziert. R ist in 8/16 Feldern exakt;
die Herkunft der Anfangscontrols bleibt ausdrücklich nativ vorgeprägt.
[Flächenkorrektur und Source-Vergleich](../../references/rf2-reconstruction/sport225-source-patch-rd-area-correction-v3-20261205.md).

Aus diesem Quellkandidaten und dem nativen unbelasteten Volumen liegt für
den Sport225-MID-Punkt auch ein rechnerischer Kandidat für LookupV2-Header
9..11 vor. Dieser ältere MID-Kandidat ist kein Nachweis für den abschließenden
Seitenfall-Blend; die finale Aufnahme zeigt dessen NaN-Grenzfall. Dagegen
reproduziert der Quellfit aus den nativen F/V-Stützwerten sämtliche 44
finalen Volumenkoeffizienten aller elf PatchR-Fälle bitgenau.
[MID-Volumenkandidat](../../references/rf2-reconstruction/sport225-mid-volume-header-candidate-20261130.md).
[Finaler Volumenfit](../../references/rf2-reconstruction/sport225-final-patch-volume-oracle-20261205.md).

In der vorbereiteten Runtime hat jedes der sieben Laufstreifenmaterialien ein Feld mit `12 Tiefen * 13 Winkelpositionen * 11 Kanälen =1716 float32`. Kanal0 ist der Grundwert, die weiteren Kanäle sind bedingte Differenzbeiträge. Druck-/Temperatur-/Rotationsdifferenzen wählen jeweils einen der beiden entsprechenden Kanäle. Zwei weitere Kanälepaare verwenden native Kraft-Rückkopplungsgrößen.

**Es gibt hier keine belegte vierte LookupV2-Achse „Schlupf“.** Die13 Patch-Winkelpositionen dürfen ebenfalls nicht ohne Weiteres in eine übliche Schlupfwinkelachse umbenannt werden. Ihre Runtime-Koordinate folgt einer Projektion der lokalen Geometrie auf die Kontaktbasis. Tangentialgeschwindigkeit und Haft-/Gleitzustand werden später explizit verarbeitet. Beleg: [Patch-Abfrage und lokale Geschwindigkeit](../../references/rf2-reconstruction/runtime-contact-load.md).

## 5. Von den gespeicherten Knoten zuRuntime52

Die Initialisierung wählt sieben feste Abtaststellen entlang des undeformierten Laufstreifenbogens. Quellnachbarn und Interpolationsfraktionen werden für alle Betriebspunkte wiederverwendet. Die zwei Ortswerte werden mit SizeMultiplier skaliert; die beiden Richtungskomponenten werden beim Aufbau normalisiert. Masse-/Trägheitsmultiplikatoren und explizite Overrides können Headerwerte beeinflussen.

Es entstehen je Betriebspunkt **52 float32-Werte**: 24 Headerwerte plus 7×4 Profilwerte, zusammen 208 Bytes. Erst diese aufbereitete Tabelle wird zur Laufzeit abgefragt. Für P/T/omega² werden acht Ecken in der Reihenfolge `000,001,010,011,100,101,110,111` gewichtet. Float32-Gewichte, Produkte und Additionen folgen der nativen Rundungsreihenfolge. Die Volumenkoeffizienten8..11 haben daneben einen separaten Pfad mit double-Gewichten; sie sind nicht einfach ein Ausschnitt des bereits gerundeten52-Feld-Ergebnisses.

Bei R1 wurde ein innerer Betriebspunkt mit acht positiven Eckgewichten verglichen: **52/52 Werte exakt**. Das belegt diesen Interpolationspfad am gespeicherten Original-Lookup, nicht eine neu berechnete QSA-Tabelle. Referenz: [Acht-Ecken-Vergleich](../../references/rf2-reconstruction/r1-native-runtime52-all-eight-corners-20261122.json). Code und aufrufbares Beispiel: [Lookup-Abfrage](rf2_lookup_query.md).

Die vollständige aus dem gespeicherten R1-Lookup vorbereitete Tabelle stimmt
an zwei nativen Eintritts-/Austrittsgrenzen in **3.120/3.120 float32-Werten**
bitgenau. Das belegt die Siebenpunktreduktion für alle 60 Gitterpunkte dieses
Reifens, nicht alle möglichen Reifen oder Extrapolationen.
[Vollständiger Tabellenvergleich](../../references/rf2-reconstruction/r1-source-runtime52-full-table-parity-20261130.md).

Im ersten zusammenhängend aufgenommenen R1-Laufzeitschritt bleiben die 648
Thermalzellen mangels Kontakt und Sektoraufruf unverändert. Die Gasphase fragt
dennoch neunmal das Volumenmodell ab. Mit den Eingangsgrößen dieses Schritts
und der zuvor geprüften TGM→Runtime52-Tabelle reproduziert das Quellmodell
Volumen, Stoffmenge, Temperatur und Absolutdruck am Gasaustritt **4/4
bitgenau**. Die neue Messung enthält die Tabellenwerte nicht selbst; deren
Identität stammt aus einem separaten R1-Lauf.
[Verbundener Gasvergleich](../../references/rf2-reconstruction/r1-first-linked-gas-source-replay-20261201.md).

Ein anschließender zusammenhängender R1-Zweischrittlauf erreicht aktive Kontakte
und einen thermischen Sektoraufruf. Mit den aktuell erfassten Zellen, Timern,
Sektorwärmen und Regelzuständen sowie TGM-abgeleiteten Materialwerten liefert
der Quellsektor **450/450 Temperaturen** und die geprüften Timer-, Historien-,
Dicken- und Kopplungsfelder bitgenau. Der folgende Gasaufruf liefert Volumen,
Stoffmenge, Temperatur und Absolutdruck ebenfalls bitgenau. Die Kollision,
Kontaktwärme und der ankommende dynamische Zustand sind in diesem Vergleich
noch native Eingaben; ein eigenständiger mehrschrittiger Kraft-Wärme-Verschleiß-
Lauf ist damit nicht belegt.
[Kontaktaktiver Sektor- und Gasvergleich](../../references/rf2-reconstruction/r1-contact-active-thermal-source-replay-20261201.md).

## 6. Wie daraus Kräfte und Momente werden

Runtime52 liefert Geometrie und strukturelle Daten, aber noch keine fertige Reifenkraft. Der Ablauf ergänzt Kollisionsfläche und Normalenrichtung, bestimmt die Patchlast, zieht Normaldämpfung ab und verarbeitet zwei Borsten je Kontakt. Deren Zustand unterscheidet neuen Kontakt, Haften und Gleiten. Quellparameter und Temperatur-/Geschwindigkeitsfunktionen bestimmen Federung, Dämpfung, Haftgrenze und Gleitkraft. Weltkraft und Moment werden aus der lokalen Basis und dem Ankerhebelarm gebildet. Wärme, Abrasion und verbleibende Dicke verändern den nächsten Zustand.

Das Vorzeichen ist anhand der implementierten Basis zu lesen: Normalanteil `normalLoad*N`, dazu die zwei tangentialen Komponenten. Das Moment verwendet den Anker relativ zum Ringzentrum. Eine globale Fahrzeug-Slip-Konvention wird daraus nicht automatisch festgelegt. Ebenso beeinflussen Aktualisierungen der Trägheit die für Kontaktgeschwindigkeiten verwendete Winkelgeschwindigkeit; die Tabellenabfrage und die Kraftphase können deshalb unterschiedliche, jeweils korrekt zugeordnete Omega-Werte verwenden.

Ein funktionsgenauer Eintritt-/Austrittsvergleich von ModMode 989870 reproduziert für R1 **54 Kontakte mit sämtlichen Kraft- und Momentkomponenten, Kontaktliste, Zuständen, Historien, Temperaturen und Verschleißfeldern exakt**. Quelle und dynamische Eingaben sind dabei sauber getrennt: thermische Materialkoeffizienten, Abrasion/Wear-Grip und die rekonstruierten Reibungsparameter kommen aus der TGM; Geometrie-/Kollisions- und dynamische Zustandsdaten sind für diesen Vergleich erfasst. Dies ist keine abgeschlossene unabhängige Fahrzeug- oder komplette Reifenzeitintegration.

Ein zusätzlicher zusammenhängender Schritt bei 0,0372 m Realtime Deflection erzeugte tatsächlich Kontaktkraft. Sein vorbereiteter 40-Kontakt-Eintritt/Austritt-Vergleich hat ebenfalls exakt gleiche Kraft- und Momentvektoren, Kontaktliste, Zustände und geprüfte Historien-/Temperaturfelder. Für diesen Schritt wurden inzwischen auch die 52 Runtimewerte aus der ursprünglichen TGM mit den **Eingangswerten vor dem Trägheitsupdate** exakt rekonstruiert und vollständig anstelle der erfassten Runtime52 eingesetzt; der Kraftvergleich bleibt exakt. Die spätere Winkelgeschwindigkeit am Krafteintritt führt dagegen zu abweichenden Lookupwerten. Die native Kollision und weitere dynamische Zustände liefern weiterhin Eingaben; der Vergleich ersetzt keine unabhängige Gesamtintegration. [Source-zu-Runtime52-zu-Kraft-Beleg](../../references/rf2-reconstruction/r1-source-runtime52-force-overlay-20261130.md).

Ein **separater** nativer R1-Segmentlauf belegt einen weiteren Eingangsübergang: Die aus der TGM abgefragten sieben Profilpunkte, `BristleLength` und die Eingangswinkelgeschwindigkeit reproduzieren alle 3.024 Koordinaten der 504 nativen Segmentenden exakt. Vorhergesagter Ringrahmen, Winkelpaare und BVH-Zuordnung sind dabei weiterhin erfasst. Die Zustände dieses Segmentlaufs dürfen nicht mit dem obigen 40-Kontakt-Schritt zu einer fiktiven Gesamttrajektorie verbunden werden. [Profil-zu-Segment-Beleg](../../references/rf2-reconstruction/r1-source-profile-to-segments-20261130.md).

Die erste noch nicht belegte **zusammenhängende** Eingangsgrenze für einen
krafttragenden Schritt ist der `9ac770`-Aufruf vom Eintritt bis zur Kollision.
Danach fehlen die gemeinsam erzeugten Terrain-, aktualisierten BVH-,
Zeilenabfrage- und Kontaktdaten. Einzelbelege aus verschiedenen Aufrufen
ergeben keine unabhängige Krafttrajektorie.
[Grenzaudit](../../references/rf2-reconstruction/runtime-first-unclosed-boundary-20261130.md).
Die Quellreihenfolge für sechs Rasterzeilen, 36 Zellen, zwei Dreiecke je
Zelle und die geordneten Segmentkandidaten ist nun als begrenzter Generator
implementiert. Ohne zusammengehörige Raster-/BVH-/Zeilenpakete sind dessen
Ausgaben noch keine validierten nativen Kontakte.
[Rasterkandidaten](../../references/rf2-reconstruction/runtime-grid-candidate-schedule-20261130.md).

Aktuelle Belege: [Kraftphase](../../references/rf2-reconstruction/r1-native-force-phase-comparison.json), [krafttragender verbundener Schritt](../../references/rf2-reconstruction/r1-native-admitted-force-comparison.json), [Source-Wear und Sektoren](../../references/rf2-reconstruction/r1-native-source-wear-sector.json), [Sektorvorlauf](../../references/rf2-reconstruction/r1-native-sector-source-overlay.json).

## Evidenzgrad und verbleibende Arbeit

| Stufe | Was belegt/geprüft ist | Was daraus noch nicht folgt |
|---|---|---|
| TGM→Strukturinitialisierung | Reader/ASM, strikter Parser, gezielte native Geometrie-/Material-/Kraftvergleiche | Vollständige Materialidentifikation eines realen Reifens |
| Fünf Strukturtests→C | Für einen Sport225-Betriebspunkt fünf eigene konvergierte Quellzustände und vollständige [6×6-Quellmatrix](../../tyres/output/reconstruction/sport225-source-full6x6-matrix-20261205-v3.json); 32/36 Compliance-Doubles gegen Native bitgenau, Rest höchstens 1,0938709212295143e−17 abweichend. [Belegaudit](../../references/rf2-reconstruction/rf2-core-evidence-audit-20261205.md) | Ein mehrpunktiges Produktionsgitter oder eine identische Strukturtrajektorie für andere Reifen |
| C→K→12Headerfelder | Sechs native Löserpfade und Auswahl; **native C→Native 12/12** bitgenau, **eigene Quell-C→Native 8/12** bitgenau (maximal 8,298666216433048e−7 Abweichung), **Quellrecord→MATLAB 12/12** exakt | Gute Konditionierung beliebiger Eingaben oder bitgleiche eigene Quellinverse 12/12 |
| PatchV1-Kontaktlasten und R/D | [110er-Manifest](../../tyres/output/reconstruction/sport225-patch-warm-all-actual-v8-manifest-full110-20261205.json) mit elf mal zehn echten konvergierten Tests; [R/D-Orakelüberblick](../../tyres/output/reconstruction/sport225-patch-all-actual-v8-rd-oracle-summary-20261205.json): 88/176 R-Doubles und 84.077/84.084 D-Werte bitgleich, maximale D-Abweichung 0,015625 Pa | Reine TGM-Initialisierung ohne native Regler-/Gridvorfahren oder beliebige andere Reifen |
| LookupV2/Export/MATLAB | [Actual110-LookupV5](../../tyres/output/reconstruction/sport225-source-actual110-lookup-v5-20261205/report.json): 220/220 diagnostische Werte aus echten 70 Lookup-relevanten Kontaktlasttests, bei insgesamt 110 echten Patchtests; drei IEEE-NaNs bleiben erhalten. [Bundle](../../tyres/output/reconstruction/sport225-source-actual110-diagnostic-bundle-20261205/manifest.json) mit exaktem Container-Roundtrip ohne Fixtures; [MATLAB R2025b](../../tyres/output/reconstruction/sport225-actual110-matlab-review-20261205.json) mit bitgenauem MAT-Roundtrip und je 44 R-/D-Indexzeugen. [Native-Gesamtvergleich](../../tyres/output/reconstruction/sport225-actual110-bundle-vs-native-20261205.json): unabhängiger TGM-Leser bestätigt Lookup-Payload/-CRC und elf Patch-CRCs; 12/220 Lookup-Werte bitgleich, R88/176 und D84.077/84.084 bitgleich | Runtime-Eignung des nichtendlichen Einpunktrecords, ein endliches Produktionsgitter oder eine entsprechende Source-zu-Runtime-Kette für den anderen R1-Reifen |
| Lookup→Runtime52 | Siebenpunktreduktion für alle 60 R1-Gitterpunkte mit 3.120/3.120 float32-Werten; Interpolation 52/52 an innerem Testpunkt | Andere Reifen und Extrapolationen getestet |
| Verbundene R1-Kontakt-/Ringphase | [Runtime V3](../../references/rf2-reconstruction/r1-tgm-scene-runtime-v3-20261205.md) baut 504 Segmente, Suchbaum und Kontaktpool aus gepinnter TGM und erklärter Flachbodenszene; in drei kalten 16-Schritt-Läufen je 16/16 vollständige physikalische Zustände exakt gegen Native, einschließlich Kollision, Borstenkraft und Ring | Bitgleichheit nutzt die beobachtete Nabenpose als externe Bewegungsrandbedingung; keine allgemeine Gelände-/Reifenabdeckung oder langzeitstabile Gesamtsimulation |
| Source-Thermik, Gas und Abrieb | [R1 V4 Warm256](../../references/rf2-reconstruction/r1-warm256-v4-source-result-20261205.md): beide thermischen Seiten und Cache 256/256 exakt; größter Kraftfehler 1,1212580764583514e−9 N, Gasdruckfehler 6,402842700481415e−10 Pa. Separater Source-only-Lauf mit 253 positiven Abriebschritten. [Coreaudit](../../references/rf2-reconstruction/rf2-core-evidence-audit-20261205.md) | Volle physikalische Byteparität nur 12/256 wegen nativer uninitialisierter Stackslot-/Kontaktlisten-Grenze; nachträgliche V4-Korrektur, nur geprüfte R1-Flachbodenszene und kurzer Warmtransient |

Die Binärbelege beziehen sich auf konkret gehashte Dedicated- und ModMode-Versionen. Ältere Detailnotizen beschreiben teilweise frühere Zwischenstände; bei Widersprüchen zum Fortschrittsstatus sind die hier verlinkten neueren, gehashten Vergleichsreferenzen maßgeblich. Weder Codeidentität unterschiedlicher Versionen noch unbekannte Einheiten werden ohne Beleg vorausgesetzt.
