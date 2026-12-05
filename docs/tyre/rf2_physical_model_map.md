# Welche Physik das rFactor-2-Reifenmodell abbildet

Stand: 05.12.2026. Diese Karte verbindet die rekonstruierten Gleichungen mit
den Bauteilen und Zuständen, die ein eigener Nachbau benötigt. Die genaue
TGM→Matrix→Lookup-Rechnung steht in [rf2_matrix_pipeline.md](rf2_matrix_pipeline.md);
die Grenzen der bisherigen Nachweise stehen im
[Rekonstruktionsstand](rf2_reconstruction.md).

## Zwei Rechenmodelle mit unterschiedlichen Aufgaben

Die Strukturberechnung in tTool löst ein diskretisiertes Strukturnetz aus
Bulk-Zellen und Lagen-/Verbindungselementen. Sie bestimmt, wie die Konstruktion unter Druck, Temperatur,
Rotation, Kräften und Momenten verformt wird. Die Echtzeitrechnung verwendet
daraus reduzierte Strukturantworten, einen beweglichen Ring, örtliche
Kontakte und Borstenzustände. Die vollständige Struktur wird im geprüften
Runtime-Pfad nicht in jedem Zeitschritt erneut als QSA-Netz gelöst.

```mermaid
flowchart LR
  T[TGM: Geometrie, Material, Lagen] --> Q[QSA: verformte Struktur lösen]
  Q --> C[Strukturantwort und 6×6-Compliance]
  C --> K[Inverse und Lookup-Datensätze]
  Q --> P[Kontaktlasttests und PatchV1]
  K --> R[Runtime: Ring relativ zur Felge]
  P --> F[Kontaktlast und zwei Borsten je Kontakt]
  R --> F
  G[Gelände und Bewegung] --> F
  F --> M[Kräfte, Momente und Bewegung]
  F --> H[Wärme, Gas und Verschleiß]
  H --> R
  H --> F
```

## Struktur: Was unter dem Reifenprofil steckt

| Bestandteil | Im rekonstruierten Modell | Für einen Nachbau erforderlich |
|---|---|---|
| Räumliche Geometrie | Profilpunkte über den Umfang, zwei Strukturlayer, Dicke und Verbindungen | Achsen, Knotenreihenfolge, Umfangswinkel, Randbedingungen und Lagenabstände |
| Masse | Aus Geometrie, Material und Lagen aufgebaute Knotenmasse | Dichte, Materialvolumen, Lagenmasse und dieselbe Massenzuordnung |
| Gummi/Bulk | Zellen mit Tetraederdaten und lokal aktualisierter Rotation | Referenzgeometrie, temperaturabhängige Materialkoeffizienten und Kraftassemblierung |
| Ply-/Gewebeverbindungen | Gerichtete Zug-, Druck- und Dämpfungsbeiträge | Lagenwinkel, Dicke, Verbindungsflags und daraus vorbereitete Linkwerte |
| Luftdruck | Kräfte auf die diskretisierten Oberflächen | Innen-/Außendruck, Flächenorientierung und Gasvolumen |
| Felgenrand | Ankerkräfte an den Profilrändern | Randsteifigkeit, Ankergeometrie und Bezugssystem |
| Kontakt mit einer Prüfebene | Kontaktkräfte und Lastregelung für die Patch-Tests | Ebenenlage, lokale Kontaktsteifigkeit, Zielbelastung und Regelzustand |

Für einen Knoten summiert der Solver die Beiträge zu einer Restkraft.
Er bewegt die Knoten mit künstlicher Relaxation und adaptiver Dämpfung,
bis das Abschlusskriterium erfüllt ist. Diese Restkraft ist das Maß für
das erreichte Gleichgewicht; sie ist keine gemessene Straßenkraft.
Die hier verwendeten numerischen Zeit- und Dämpfungsparameter gehören
deshalb zur Gleichgewichtssuche. Die Echtzeitintegration besitzt eigene
Zustände und Aufrufreihenfolgen.

Die fünf Strukturtests sind Grundzustand sowie Störungen mit Fx, Mx, Fy und
My. Für jede Störung werden Ringverschiebung und Ringrotation relativ zum
Grundzustand gemessen. Aus Antwort geteilt durch Anregung entsteht die
Compliance C. Die Umfangssymmetrie ergänzt die Fz-/Mz-Antworten. Die
native Matrix speichert **Lasten als Zeilen und Antworten als Spalten**;
beim Verwenden üblicher Spaltenvektoren muss diese Speicherordnung
berücksichtigt werden. Ihre Inversion liefert die reduzierte elastische
Kopplung. Sie enthält auch Kopplungen zwischen Verschiebung und Rotation.

Der Last-Volumen-Verlauf und die lokale Patchform kommen aus zusätzlichen
Kontaktlasttests. Eine 6×6-Matrix allein beschreibt daher weder die gesamte
Aufstandsfläche noch die spätere Reibung.

Die Kontaktlasttests besitzen zusätzlich einen numerischen Positionscache:
Test0 startet frisch, Test1 mit den vorherigen Endpositionen, Test2–9
bei gültiger Folge mit `2·latest−previous`. Kräfte und Geschwindigkeiten
starten wieder bei null, die Reglerhistorie wird separat weitergeführt.
Dieser Ablauf verändert die endliche Gleichgewichtssuche und muss für
vergleichbare Tabellen reproduziert werden. Er ist kein weiterer
physikalischer Ring. [Quellen- und Kausalbelege](../../references/rf2-reconstruction/sport225-patch-v7-warm-start-solver-20261205.md).

## Echtzeit: Was der bewegliche Ring bedeutet

Der Runtime-Ring besitzt Masse, Trägheit, Position, Orientierung,
Geschwindigkeit und Drehimpuls. Er kann sich relativ zum angebundenen
Rad-/Felgenkörper verschieben und verdrehen. `ring_body_coupling` bildet
aus dieser Relativbewegung die rückstellenden Kräfte und Momente und
übergibt die Gegenkräfte an den angebundenen Körper. Seine zwölf
Lookup-Koeffizienten sind ausgewählte Einträge der invertierten Compliance
K. Die Runtime setzt daraus unter ihren Achsen- und Vorzeichenkonventionen
die reduzierte 6×6-Kopplung zusammen. Das ist keine beliebige symmetrische
6×6-Matrix. Sechs Federmultiplikatoren und sechs vorbereitete Dämpfer kommen
hinzu. Die TGM-Werte `TemporaryRingDamper` sind Dämpfungsgrade: Aus ihnen
entstehen bei der Initialisierung translatorische Dämpfer nach
`2 ζ sqrt(m Kdiag)` und rotatorische Dämpfer nach `2 ζ sqrt(I Krot_diag)`.
Die genaue Rechenreihenfolge steht in
[runtime_ring_damping.py](../../tyres/reconstruction/runtime_ring_damping.py).
Im geprüften R1-Fall verwendet diese Vorbereitung die Start-Lookup bei
Drehzahl null. Die laufende Lookup wird später mit der aktuellen Drehzahl
abgefragt; die vorbereiteten Dämpfer werden dabei nicht jeweils neu berechnet.

In Kurzform ist diese Rechnung eine gekoppelte Feder-Dämpfer-Beziehung
zwischen drei Verschiebungen und drei Rotationen. Die Codefassung erhält
die konkreten Vorzeichen, Bezugssysteme, Hebelarmkorrekturen und die native
Rechenreihenfolge. Aus Dämpfungsleistung wird außerdem Sektorwärme gebildet.
Die Impulsintegration aktualisiert anschließend Geschwindigkeit und
Drehimpuls; die Lageintegration aktualisiert Position und Orientierung.

Die zwei QSA-Strukturlayer und der Runtime-Ring sind verschiedene Begriffe.
Ein versetzter Runtime-Ring kann eine physische Relativbewegung darstellen.
Ob zwei in einer Toolansicht versetzte Konturen diese Bewegung zeigen,
hängt jedoch vom Zeichenpfad und den dargestellten Zuständen ab. Eine
Bildprojektion allein bestimmt diese Zuordnung nicht.

## Kontakt, Reibung und Zustand über die Zeit

Die Runtime bereitet sieben Profilabtaststellen vor. Im geprüften R1-Fall
werden daraus über 72 Winkelpositionen 504 Kollisionssegmente. Ein Suchbaum
grenzt die Geländedreiecke und Segmentkandidaten ein. Die aktive Kontaktliste
trägt Identitäten und Tiefen über mehrere Schritte weiter.

Ein aufgenommener Kontakt hat noch keine etablierte Borstenverformung.
Die nachfolgende Kontaktphase bereitet Normallast, lokale Basis und lokale
Relativgeschwindigkeit auf und verarbeitet zwei Borsten je Kontakt.
Gespeicherte Anker und Zustände unterscheiden unter anderem neuen Kontakt,
Haften, Gleiten und erneutes Haften. Tangentiale Elastizität, Dämpfung,
Haftgrenze und Gleitkraft hängen von den vorbereiteten Materialwerten,
Temperatur, Druck und Geschwindigkeit ab. Kräfte und Hebelarme ergeben
die Gesamtkraft und das Gesamtmoment am Ring.

Für eine reproduzierbare Krafttrajektorie braucht man deshalb neben dem
Reifen auch Gelände, Radbewegung, Zeitschritt und Anfangszustand. Ein
fester Satz von Schlupf-/Kraftkurven ersetzt diese Zustandsentwicklung nicht.

## Wärme, Gas und Verschleiß

Die thermische Rechnung führt örtliche Temperaturen über fünf Tiefen,
Timer und Materialzustände. Sektoraufrufe und Kontaktaufrufe aktualisieren
diese Daten an unterschiedlichen Stellen im Zeitschritt. Oberflächenkontakt,
Gummiverformung und Ringdämpfung liefern unterschiedliche Wärmebeiträge.
Die neun Materialregionen einschließlich der Seitenwände besitzen dabei
Bulk-Massengewichte je Winkelzelle. Aus diesen Gewichten entsteht die
mittlere Karkassentemperatur für die strukturelle Lookup-Abfrage; sie ist
ein anderer Zustand als die Gastemperatur.
Der Gasaufruf verwendet das lastabhängige Volumenmodell und den aktuellen
thermischen Zustand zur Fortschreibung von Volumen, Stoffmenge,
Temperatur und Absolutdruck. Er führt vier feste Druckkorrekturschritte aus.
Die TGM liefert die spezifische Wärmekapazität bei konstantem Volumen und
die molare Gasmasse. Daraus entsteht der Exponent über
`γ = (Cv + R/M) / Cv`; die historischen Python-Namen mit `Cp` bezeichnen
hier diese eingelesene Cv-Tabelle.
Sein Lastargument summiert die nichtnegativen elastischen Patch-Halblasten
vor der Normalkraftdämpfung; es wird nicht durch die gesamte vertikale
Ringkraft ersetzt.

Abrasion und Degradation sind eigene Zustandsänderungen. Verbleibende Dicke,
Temperaturgeschichte und Wear-Grip-Felder können Geometrie und Reibung
später verändern. Entfernte Profiltiefe ergibt außerdem entfernte Masse,
erste Massenmomente und diagonale Trägheitsbeiträge. Die Sektoren aktualisieren
diese Werte; die folgende Ringvorbereitung übernimmt die geänderte Masse und
Trägheit. Im Vier-Schritt-Lauf sind positiver Materialabtrag und die daraus
berechneten Sektormassen und Massenmomente geprüft.

Die Hitzehistorie besitzt zusätzlich einen eigenen skalaren Index je
Kontaktzelle. Im geprüften R1-Aufbau erhöht ein Sektortick ihn um
`max(0, T − 345.15 K) × 1.3333333333333332e−6` und begrenzt ihn auf
30.999999. Die TGM-Tabelle `DegradationPerUnitHistory` mit 32 Stützstellen
übersetzt diesen Index in einen Reibungsfaktor. Schon der Konstruktor führt
acht Sektorupdates für insgesamt 504 Zellen aus: Bei 90 °C entsteht dadurch
vor dem ersten Kraftschritt ein Index von 0.000024. Starttemperatur,
Historienindex und zugehörige Materialkurve gehören daher gemeinsam zum
Anfangszustand. Der warme 256-Schritt-Versuch hat genau diese zwei zuvor
fehlenden Initialisierungsanteile aufgedeckt; seine ursprüngliche Vorhersage
bleibt als Fehlbefund erhalten. Siehe
[den warmen Versuch](../../references/rf2-reconstruction/r1-v3-warm256-prospective-capture-20261205.md).

Diese Teilmodelle verbinden mechanische Zustände mit parametrisierten
Reibungs-, Temperatur- und Verschleißgesetzen. Sie lösen keine vollständige
Gummi-Mikrophysik auf; ihre Materialfunktionen und Parameter gehören zum
nachzubildenden Modell.

## Nachweisstand und zusätzliche Modellbreite

1. Die fünf strukturellen Störungen sind für einen Betriebspunkt aus eigenen
   integrierten Zuständen abgeschlossen. Für Sport225 liegen außerdem alle
   **110 Kontaktlasttests** der elf Patchfälle als echte konvergierte
   Integrationen vor: ein belegter früherer Case0/Test0, die warme
   Case0/Test1–Case1/Test9-Folge und die echte
   [Case2–10-Folge](../../tyres/output/reconstruction/sport225-patch-cases2to10-warm-all-actual-v8-20261205/journal.json)
   mit terminalen 90/90 Abschlüssen. Frühere Kaltstarttests und die
   abgeleiteten Singletonfälle sind separate historische Linien. Die
   110er-Quelllinie übernimmt an ihrem Anfang belegte native Regler- und
   Gridvorfahren; sie ist kein reiner TGM-Start. Alle elf PatchR/D-Fälle
   und der Lookup sind aus den echten Endzuständen erzeugt. Das tatsächliche
   Diagnosebundle ist exportiert; MATLAB R2025b erhält alle Wortbits im
   MAT-Roundtrip und bestätigt 44 R- und 44 D-Indexproben aus Einzeldateien.
   Der [Actual110-Nachweis](../../references/rf2-reconstruction/sport225-actual110-diagnostic-export-20261205.md)
   hält die SHA-Bindungen fest; der separate native Bundle-Gesamtvergleich
   ist bestanden. Weitere Betriebspunkte bleiben offen. Der Einpunkt-Lookup enthält 220
   diagnostische Werte mit drei nativen IEEE-NaNs. Das folgt aus dem
   Singleton-P/T/ω²-Gitter und ist kein endliches Produktionsgitter.
2. Die verbundene Zeitintegration für Ring, Kontakte, Kraft, Wärme, Gas und
   Verschleiß ist für kalte 16-Schritt-Szenen sowie einen warmen
   256-Schritt-Kurztransienten geprüft. Für den geprüften R1-Reifen erzeugt
   Runtime v4 die Anfangsszene und alle neun Materialblöcke aus TGM und
   erklärten Bodeneingaben; native Anfangssnapshots sind nicht mehr nötig.
   Ein zweiter Betriebspunkt deckte einen fehlenden
   positiven Patch-Achsenfaktor und die Cache-Abschlussphase auf; die
   Reparatur ist an den vorhandenen Daten geprüft. Eine weitere vorab
   eingefrorene Betriebspunktvorhersage hat den nativen Vergleich bestanden.
   Die warme Initialisierung ist inzwischen korrigiert; ein uninitialisierter
   nativer Stackslot begrenzt die strikte Kontaktlistenparität. Die selbst
   vorgegebene warme Szene liefert bis 1,09e−9 N gleiche Gesamtkraft.
   Andere Reifen, Geländearten und längere Zeitverläufe benötigen weitere
   Prüfungen. Die künstliche Einpunkt-QSA liefert im nativen Volumen-Blend
   NaN; ein vollständiger endlicher Lookup benötigt ein geeignetes Gitter.
3. Diese Kette an weiteren Reifen und Zuständen prüfen. Für Aussagen über
   reale Reifengüte sind zusätzlich unabhängige Messdaten nötig.

Lokale Gleichungsbelege:
[QSA-Steuerung](../../tyres/reconstruction/qsa_automated.py),
[Ringkopplung](../../tyres/reconstruction/runtime_ring_coupling.py),
[Ringintegration](../../tyres/reconstruction/runtime_rigid_ring.py),
[Kontaktkraftphase](../../tyres/reconstruction/runtime_force_phase.py),
[Sektorthermik](../../tyres/reconstruction/runtime_sector_thermal.py),
[Gasdruck](../../tyres/reconstruction/runtime_gas_pressure.py).
Dies ist eine Synthese der lokalen Rekonstruktion; es wurden keine neuen
externen Quellen verwendet.
