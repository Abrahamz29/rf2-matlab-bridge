# Nachbau-Spezifikation des rFactor-2-Reifenmodells

Stand: 05.12.2026. Ziel ist derselbe **Modellaufbau**: Welche physischen
Objekte und Zustände existieren, welche Eingaben brauchen sie und wie werden
sie gekoppelt? Die hier belegten Beispiele sind die Sport225-Einpunkt-QSA
und der R1 auf einer erklärten ebenen Testszene. Sie begründen keine
Allgemeingültigkeit für beliebige TGM, Strecken oder Temperaturen.
Eine anschauliche Übersicht steht in
[der HTML-Erklärung](rf2_model_explained.html); die detaillierte
[Matrixpipeline](rf2_matrix_pipeline.md) und
[Modellkarte](rf2_physical_model_map.md) belegen die folgenden Grenzen.

## 1. Eingangskontrakt und Koordinaten

| Eingabe | Erforderliche Bedeutung und Einheit | Herkunft |
| --- | --- | --- |
| TGM-Profil | `Geometry=(X,Y,Dicke)` mit **X axial**, **Y radial**, Metern; Umfangspunkt `(X,Y cos θ,Y sin θ)`. `TreadDepth` ist separat die Profiltiefe. | TGM |
| Konstruktion | Zwei QSA-Strukturlagen, Bulk-/Tread-/Ply-Materialien, Temperaturtabellen, Dichte, Elastizität, Dämpfung, Wärmegrößen, Verbindungen und Felgenanker. | TGM und belegter versionsgebundener Konstruktor |
| QSA-Betriebspunkt | Überdruck in Pa, Karkassentemperatur in K, RotationSquared in rad²/s²; Gasrechnung nutzt Absolutdruck. | TGM-Gitter und tTool-Teststeuerung |
| Runtime-Szene | Fahrbahngeometrie/-material, Rad-/Nabenpose und Bewegung, Zeitschritt, Luft-/Fahrbahntemperatur, Feuchte und Startzustände. | Explizite externe Szene; TGM allein reicht nicht |
| Numerik | Prüfkräfte, Relaxations-, Dämpfungs-, Getter- und Abbruchfolge; sie definieren die reproduzierbare Gleichgewichtssuche, nicht Materialgesetze. | belegter tTool-Code und versionsgebundene Defaults |

Alle Schnittstellen müssen Achsen, Vorzeichen und Maßeinheiten mittragen.
Insbesondere ist eine UI-Einstellung „45 mm Deflection“ in unserer R1-Szene
eine **Nabenverschiebung vom Nennradius**: `0,325−0,045=0,280 m`
Nabenhöhe. Ein freier warmer Profilradius von etwa `0,2898 m` zeigt, warum
45 mm nicht als gemessene Reifenkompression ausgegeben werden dürfen.
UI-25 % bei 20 m/s setzt nominal 25 m/s Umfangsgeschwindigkeit und
`ω≈76,923 rad/s` anhand des Nennradius; der lokale Kontaktschlupf verwendet
die tatsächliche Geometrie und Bewegung. Auch UI-0 % beweist kein
schlupffreies Rollen. [Szenenbeleg](../../references/rf2-reconstruction/r1-deflection-nominal-radius-slip-20261205.md).

## 2. Offline: Konstruktion und strukturelle Reduktion

**Zustand:** Position, Geschwindigkeit, Masse und Restkraft jedes Knotens;
lokale Bulk-Zellen samt Referenzform und Rotation; gerichtete Ply- und
Lagenverbindungen; Druckflächen, Felgenrand und numerische
Relaxations-/Reglergeschichte. Lokale Kraftbeiträge werden je Knoten
addiert. Der Solver verändert den Zustand bis zum geprüften
Gleichgewichtskriterium. Eine globale FE-Steifigkeitsmatrix wird hier
**nicht** als notwendiges gespeichertes Objekt behauptet. Die Restkraft
ist ein Solverfehler, keine Reifen-Straßenkraft.

**Schnittstelle `solve_qsa(TGM, Betriebspunkt, Lastfall, Vorgeschichte)` →
konvergierter Knotenzustand + Ringbeobachter + Gasvolumen:** Der Grundzustand
und vier Störungen `Fx`, `Mx`, `Fy`, `My` ergeben fünf echte
Strukturzustände. Ringverschiebungen/-drehungen relativ zum Grundzustand,
dividiert durch die Störlast, bilden **eine 6×6-Compliance C**. Die
Umfangssymmetrie ergänzt `Fz`/`Mz`; die native Speicheranordnung hat
Lasten `Fx,Fy,Fz,Mx,My,Mz` als Zeilen und Antworten
`x,y,z,rx,ry,rz` als Spalten. Je nach Block gelten `m/N`, `rad/N`,
`m/(N·m)` oder `rad/(N·m)`. Sechs lineare Lösungen invertieren C;
zwölf ausgewählte Einträge der Inversen werden gespeichert. Die Runtime
rekonstruiert daraus ihre achsen- und vorzeichenabhängige Ringkopplung.
[Struktur-/Matrixbeleg](rf2_qsa_compliance_matrix.md).

**Schnittstelle `build_lookup(konvergierte Zustände)` → LookupV2:**
Das Gitter hat die drei Achsen **P / T / ω²**; Schlupf ist keine belegte
Lookup-Achse. Ein Record enthält 24 Headerwerte und vier Profilwerte pro
TGM-Knoten. Die Runtime wählt daraus sieben Profilstellen und verwendet
24 + 7×4 = **52 float32-Werte**, zwischen Gitterpunkten interpoliert.
Header 8 ist das unbelastete Gasvolumen; 9–11 sind die Koeffizienten eines
lastabhängigen Volumenpolynoms in Normalkraft `F`:
`V(F)=H8+H9·F+H10·F²+H11·F³` mit Einheiten `m³`, `m³/N`,
`m³/N²`, `m³/N³`. [Format und Auswahllogik](rf2_runtime_table.md),
[Volumenpfad](../../references/rf2-reconstruction/sport225-volume-ieee-v2-20261205.md).

**Schnittstelle `build_patch(konvergierte Kontaktlasttests)` → PatchV1:**
Elf Lastfälle liefern getrennte R-Metadaten und örtliche D-Felder.
Je Fall sind zehn echte Prüftests für das Last-/Volumenpolynom nötig;
PatchR/D sind weder die Ring-6×6-Matrix noch fertige Reibkräfte.
Der Testübergang gehört zur reproduzierbaren Gleichgewichtssuche:
Test0 baut das Netz frisch auf, Test1 übernimmt die Endpositionen von
Test0, Test2–9 starten bei gültigem sequentiellem Cache mit
`2·Endposition(Vorgänger)−Endposition(Vorvorgänger)`. Massen und
Referenzzellen werden neu aufgebaut, Kräfte und Geschwindigkeiten genullt;
Reglerhistorie, Ramp und Damping werden getrennt weitergetragen. Ein
Kaltstart jedes Tests kann dasselbe Abbruchkriterium mit einer etwas
anderen Endkraft erreichen. Bei Sport225-Case7/Test1 und Test2 beseitigt
die native Positionsregel die zuvor beobachteten Abweichungen von
1,63 beziehungsweise 3,40 N bis auf etwa 1,3e−8 N. Das ist ein belegter
numerischer Ablauf, kein zusätzliches Materialgesetz.
[Reset-/Cachebeleg](../../references/rf2-reconstruction/sport225-patch-native-test-reset-audit-20261205.md),
[kontrollierter Kausaltest](../../references/rf2-reconstruction/sport225-patch-case7-warm-start-causal-probe-20261205.md).
Die Eingangsflächen haben zwei verschiedene Quellen: Die
**Lastdichtefläche** wird aus dem ursprünglichen TGM-Profil gebildet;
Ebenenhöhen und Kontaktkoordinaten des Prüfsweeps benötigen dagegen das
**aufgepumpte strukturelle Profil**. Diese Unterscheidung ist im
[PatchD-Flächenbeleg](../../references/rf2-reconstruction/sport225-source-patch-rd-area-correction-v3-20261205.md)
quantitativ geprüft. Ein Einpunkt-P/T/ω²-Gitter wie Sport225 kann im
nativen Volumenblend `0/0` und NaN in Header 9–11 erzeugen: ein
Diagnosefall, kein endlicher Produktions-Lookup.

## 3. Runtime: gekoppelte Zustände und Schrittfolge

**Ring:** Masse, Trägheit, Position, Orientierung, Geschwindigkeit und
Drehimpuls des beweglichen Rings relativ zum Rad-/Felgenkörper. Die
Lookup-Steifigkeit, sechs Federmultiplikatoren und vorbereitete Dämpfer
ergeben gekoppelte Rückstellkraft und -moment; die Gegenwirkung geht an
den angebundenen Körper. Für den geprüften Pfad entstehen die Dämpfer aus
dem TGM-Dämpfungsgrad `ζ` und diagonalem `K`, etwa translatorisch
`2ζ√(m Kdiag)` und rotatorisch `2ζ√(I Krot,diag)`. Der volle QSA-Knotensolver
läuft dabei nicht pro Runtime-Schritt erneut.

**Kontakt:** Sieben ausgewählte Profilstellen über 72 Umfangspositionen
geben 504 Kollisionssegmente. Aktive Kontakte speichern Identität, Tiefe,
Anker, lokale Basis, Normal- und Tangentialgeschwindigkeit sowie ihre
Historie. Patchlast und Normaldämpfung liefern die Normalkomponente.
Zwei Borsten je Kontakt speichern Verformung und Phasen wie neuer Kontakt,
Haften und Gleiten; Material-, Druck-, Temperatur- und
Geschwindigkeitsfunktionen begrenzen die tangentialen Kräfte. Lokale
Kräfte und Hebelarme ergeben die Gesamtkraft und das Moment.
[Kontakt-/Borstenbeleg](rf2_two_bristle_replay.md).

**Wärme, Gas, Verschleiß:** Sektor- und Kontaktaufrufe aktualisieren
örtliche Temperaturen über fünf Tiefen und thermische Geschichte.
Karkassenmitteltemperatur und Gastemperatur bleiben getrennt. Das Gasmodell
nutzt Patchlast, lastabhängiges Volumen, Stoffmenge und den thermischen
Zustand für Temperatur und Absolutdruck; der geprüfte Pfad hat vier
Druckkorrekturschritte. Abrasion und Degradation verändern Restdicke,
Reibung, Sektormasse und Trägheit. Diese geänderten Werte sind Eingaben
späterer Schritte.

Für eine reproduzierbare Implementierung muss die Aufrufreihenfolge
festgelegt sein. Der geprüfte verbundene R1-Kurzlauf folgt grob
**Lookup-/Ringvorbereitung → Segment-/Geländekollision → gegebenenfalls
geplanter Sektortick → Patchnormallast und zwei Borsten mit Kontaktwärme/
Verschleiß → Summenkraft/-moment → Gasupdate → Ringkopplung/-integration →
Kraftfeedback und Zustandsübergabe**. Der Sektortick ist zeitlich
geplant und findet nicht in jedem Kraftschritt statt. Die genaue native
Teilreihenfolge und Cache-/Gettergrenzen stehen in
[der Modellkarte](rf2_physical_model_map.md) und den verlinkten Modulen;
eine Vertauschung kann trotz gleicher Formeln die transiente Kraft ändern.

## 4. Abdeckung und noch nötige Arbeit

**Bereits strukturell rekonstruiert:** die genannten Objektarten,
Kraftassemblierung und reduzierte Matrix für den geprüften Sport225-Punkt;
R1-Runtime-Kopplung von Ring, Kontakten, zwei Borsten, Wärme, Gas und
Verschleiß in begrenzten flachen Szenen. Die lokale
[Eingabe-/Feature-Matrix](../../references/rf2-reconstruction/r1-source-v4-input-feature-coverage-20261205.md)
ordnet TGM-Werte, belegte Defaults und Szenenwerte einzeln zu.

**Offene physikalische Breite:** Wet/Dampness, Marbles, Grooves,
andere Reifen und Materialien, andere Gelände- und Fahrbahnsituationen,
nichtuniforme Starttemperaturen sowie größere Last-/Druck-/Temperatur-/
Drehzahlbereiche sind nicht durch die R1-Flatscene oder das Sport225-
Einpunktgitter allgemein abgedeckt. Diese Zweige brauchen eigene
Eingangsdefinitionen und gezielte Gegenproben; Parameterfit an eine
einzige Kraftkurve ersetzt sie nicht.

**Verifikation der Kontaktlasttests:** Für Sport225 sind nun alle elf
Patchfälle mit je zehn Lasttests tatsächlich bis zum Konvergenzkriterium
integriert: Case0/Test0 stammt aus der belegten früheren Batch-Linie,
Case0/Test1 bis Case1/Test9 aus der echten Warmstart-V7-Folge und
Case2/Test0 bis Case10/Test9 aus der anschließenden V8-Folge. Deren
[terminales Journal](../../tyres/output/reconstruction/sport225-patch-cases2to10-warm-all-actual-v8-20261205/journal.json)
meldet 90/90 V8-Abschlüsse, `next=(11,0)` und keinen aktiven Test; zusammen
sind das **110/110 echte Integrationen**. Der letzte V8-Prozess endete mit
Exit 0. Alte Kaltstart- und Äquivalenzlinien bleiben getrennte historische
Nachweise; ihre abgeleiteten Cases2–6 werden nicht als zusätzliche
Integrationen gezählt. Die Quelllinie enthält weiterhin native Ahnen für
einige anfängliche Regler- und Gridzustände; „110 echt integriert“ bedeutet
keine reine TGM-zu-Patch-Initialisierung.

Alle elf PatchR/D-Fälle und der endgültige Lookup sind aus diesen echten
Endzuständen erzeugt. Das tatsächliche Diagnosebundle ist exportiert;
MATLAB R2025b erhält im MAT-Roundtrip alle Wortbits und bestätigt 44 R-
sowie 44 D-Werte an unabhängig aus Einzeldateien festgelegten Indizes.
Der [Actual110-Exportnachweis](../../references/rf2-reconstruction/sport225-actual110-diagnostic-export-20261205.md)
bindet Manifest, Subset, Lookup, Bundle und MATLAB-Bericht mit SHA-256.
Der separate native Gesamtvergleich des Bundles ist bestanden; Lookup- und Patch-Container sind wort- und CRC-getreu zum Quell-Payload.
Vollständige endliche
Produktionsgitter sowie längere und vielfältigere Runtime-Trajektorien
bleiben weitere Nachweise. Ein warmer R1-256-Schritt-Vergleich hat
sehr kleine Gesamtkraftfehler, aber keine durchgehende bitgleiche
Kontakt-/Vollzustandsfolge. Das ist eine Grenze des bisherigen Nachweises,
nicht ein Beweis, dass die oben beschriebene Physik fehlt.
[Nachweisstand](rf2_reconstruction.md),
[warmer R1-Vergleich](../../references/rf2-reconstruction/r1-warm256-v4-source-result-20261205.md).
