# Abschlussarbeit am rFactor-2-Reifenmodell

Stand: 05.12.2026. Auftrag: den rekonstruierten Modellaufbau zu einer
eigenständig ausführbaren Struktur- und Echtzeitrechnung vervollständigen.
Aktuelle Belege stehen im [Ledger](rf2_reconstruction.md), die physikalischen
Bauteile in der [Modellkarte](rf2_physical_model_map.md). Eine bebilderte
[Modellerklärung](rf2_model_explained.html) führt durch beide Rechenphasen.
Die [Nachbau-Spezifikation](rf2_reimplementation_requirements.md) beschreibt
die benötigten Zustände und Schnittstellen unabhängig vom Testverlauf.

| Arbeitspaket | Zuständigkeit in dieser Arbeitsrunde | Konkreter Abschluss |
|---|---|---|
| 1. 3D-Struktur und Matrix | Strukturagent (`case2_firststep`) | Case3/Fy und Case4/My aus eigenen frischen Zuständen konvergieren; komplette Compliance und inverse kompakte Felder aus den fünf eigenen Strukturtests bilden |
| 2. Kontaktlasttests, Patch und Lookup | Patchagent (`r1_thermal_review`) | Zehn Kontaktlastzustände je benötigtem Patchfall selbst lösen; R/D erzeugen, Volumenmischung und Lookup-Datensätze reproduzierbar verbinden |
| 3. Zusammenhängende Echtzeitrechnung | Runtime-Agent (`r1_contact_force`) | Aus erklärten Gelände-/Radanfangsbedingungen Segmente, Suchbaum, Kontakte, Borstenkräfte und Ringbewegung über mehrere Schritte erzeugen |
| 4. Wärme, Gas und Verschleiß | Runtime-Agent, nach eigener Teilaufgabenliste | Örtliche Temperaturen, Gasdruck/-temperatur, Materialabtrag und Degradation mit den erzeugten Kräften fortschreiben; mindestens einen positiven Abrasionsfall prüfen |
| Zusammenführung und native Aufnahmen | Hauptagent | Gemeinsame Szenarien, Einheiten, Eingangszeitpunkte und Provenienz prüfen; erforderliche tTool-Aufnahmen durchführen; Ergebnisse integrieren und dokumentieren |

Die Teilmodelle laufen in drei Agenten parallel. Wärme/Verschleiß und
Kontaktkräfte haben gemeinsame dynamische Zustände; bis ein Slot frei wird,
liegen diese zwei Pakete beim selben Runtime-Agenten. Die Paketzuordnung
erteilt keine Freigabe für parallele UI-Steuerung: native Aufnahmen
koordiniert ausschließlich der Hauptagent.

Aktueller Integrationsstand dieser Runde:

**Wörtliche Abschlussanforderung:** Die erste Planfassung (`7feff7e`)
nennt 110 fehlende konvergierte Kontaktlastfälle. Der abschließende Pfad
rechnet deshalb alle 110 Tests tatsächlich: V7 für Cases0/1 und eine
additive V8-Journalfortsetzung für Cases2–10, bei unverändertem
V7-Solver/C4-Rechenkern. Die vorhandenen Äquivalenzbelege für identische
Singleton-Fälle bleiben eigenständige Analyseergebnisse; sie werden für
diesen Vollnachweis nicht als weitere eigene Integrationen gezählt.

**Korrektur des Patch-Ablaufs:** Die unten erhaltenen vollständigen
Case0/1- und Äquivalenzbefunde beschreiben die frühere Kaltstartlinie.
Ein nativer Codeaudit belegt inzwischen frische Test0, Positionsübernahme
bei Test1 und `2·latest−previous` bei Test2–9. Zwei isolierte Source-Läufe
mit dieser Regel treffen die native Endlast bis auf etwa 1,3e−8 N und
das Volumen bis auf 5e−16 m³. Die V6-Kaltserie wurde nach Case7/Test4
angehalten; die reale V7-/V8-Warmfolge ersetzt sie für die noch offene
110er-Ablaufabnahme.
Der unveränderte C4-Rechenkern ist für Null- und Tangentiallasten geprüft.
[Nativer Reset/Cache](../../references/rf2-reconstruction/sport225-patch-native-test-reset-audit-20261205.md),
[Kausaltest](../../references/rf2-reconstruction/sport225-patch-case7-warm-start-causal-probe-20261205.md).

Die neue warme Case0-Serie ist jetzt vollständig. Aus allen zehn echten
Endzuständen erzeugt der unveränderte V3-Pfad D mit 7.643/7.644 bitgleichen
Werten; der verbleibende Unterschied beträgt 0,015625 Pa, RMS 0,000178714 Pa.
Der [Case0-Warmnachweis](../../references/rf2-reconstruction/sport225-case0-warm-source-patch-rd-20261205.md)
trennt diese neue Linie von den unten erhaltenen Kaltbefunden.
Case1 ist inzwischen ebenfalls echt vollständig: Alle 7.644 D-Werte sind
bitgleich zum Original. Die V8-Serie ist aus seinem tatsächlichen Test9
bei Case2/Test0 gestartet. Sie hat inzwischen **Case2 bis Case6 mit je zehn
wirklich konvergierten Tests** abgeschlossen: zusammen mit den zwanzig echten
V7-/Legacy-Testabschlüssen von Case0/1 sind das **70/110**. Der letzte V8-Report
für Case6/Test9 meldet 14.700 Schritte, `complete=true` und ein Residuum von
`0,019158760922046512 N`; Report- und Checkpoint-SHA stimmen mit dem
[V8-Journal](../../tyres/output/reconstruction/sport225-patch-cases2to10-warm-all-actual-v8-20261205/journal.json)
überein. Beim hier gesicherten 70er-Meilenstein ging das Journal zu Case7/Test0 über. **Die vier Tangentialgruppen Cases7–10 mit 40 echten
Tests sind anschließend vollständig zu lösen.** Der endgültige V5-Lookup, der elf-Fall-Export und
sein MATLAB-Verbrauch bleiben an den vollständigen 110er-Nachweis gebunden.
[Warm20 und V8-Start](../../references/rf2-reconstruction/sport225-warm20-and-actual-v8-start-20261205.md).

- Alle fünf Strukturtests sind aus integrierten Quellzuständen konvergiert:
  20.000 / 48.000 / 30.000 / 12.400 / 12.400 Schritte.
  Der vollständige 6×6-Matrixbau ergibt 32/36 bitgenaue Compliancewerte;
  vier ältere Fx/Mx-Felder weichen maximal 1,09e-17 ab. Alle neuen Fy/My-Felder
  sind exakt. Die Inversion nativer C reproduziert alle zwölf gespeicherten
  nativen Inverswerte; aus Quell-C entstehen entsprechend kleine Abweichungen.
  MATLAB reproduziert die zwölf Quell-Inverswerte exakt und erhält sie im
  MAT-Roundtrip. Case3 besitzt zusätzlich einen vollständigen nativen
  Endzustandsvergleich; Case4 einen Setup- und Matrixvergleich.
  Die neue Netzbeschleunigung ist bis Schritt 100
  samt Rotationsaktualisierung und zwei Kraftauswertungen unabhängig geprüft;
  eine Umstellung erhält die ursprünglichen Checkpoints als Elternzustände.
  Ein neuer nativer Case3-Lauf bestätigt den ersten 100er-Block und den
  Abschluss in allen geprüften physikalischen Zuständen und klärt die
  Anzeige-/Getterfolge.
  Eine zusätzliche Case0-Linie startet jetzt vollständig aus TGM, erklärtem
  Szenario und eigener Kalibrierung ohne NativeIdle und konvergiert nach
  22.000 Schritten. Root prüfte Endkriterium, alle 24 Hashübergänge und eine
  unabhängige kurze Fortsetzung. Die bestehende vollständige Matrix behält
  ihre ältere Anfangsprovenienz; Linien werden nicht gemischt.
- Der Patch-Agent hat Case0/Test0 nach 13.700 eigenen Integrationsschritten
  bis zum Konvergenzkriterium gelöst. Ein Vergleich der 637 erfassten
  äußeren Knoten trifft die native Endgeometrie bis auf 4,14e-14 m.
  Der Quellzustand erzeugt außerdem den Record-Vorläufer mit Kontaktlast
  und Luftvolumen. Test1 ist nach 13.400 Schritten ebenfalls konvergiert;
  Test2–9 sind inzwischen ebenfalls konvergiert. Damit sind alle zehn
  Kontaktlasttests von Case0 abgeschlossen. Eine beschleunigte, gegen das
  bisherige Backend bitgenau geprüfte Blockrechnung setzt die übrigen Fälle
  mit erhaltenen Checkpoints und Übergaben fort. Gegen die erfassten äußeren
  nativen Knoten liegt Test1 maximal 1,215 µm daneben, die Lastsumme um
  0,396 N bei etwa 1759 N. Das ist keine bitgleiche native Trajektorie.
  Das Profil stammt bereits aus dem eigenen strukturellen Case0;
  die ursprünglichen Controller/History haben native Anfangsahnen.
  Ein neuer Adapter erzeugt diese Anfangscontrols aus dem eigenen Case4:
  alle 26 verbrauchten Felder und fünf Historyfelder sind bitgleich.
  Bestehende Checkpoints behalten trotzdem ihre ursprüngliche Provenienz.
  Case1 ist ebenfalls vollständig integriert. Eine zusätzliche echte
  Case2/Test0-Integration bestätigt denselben numerischen Endzustand.
  Für das Einpunktgitter sind Cases2–6 als deterministisch äquivalent zu
  Case1 belegt: dieselben physikalischen Eingänge, dieselbe Viererphase
  der Adaptivregelung und ein korrekt fortgetragener absoluter Counter.
  Ihre R/D-Felder sind als Ableitungen gekennzeichnet; es werden keine
  weiteren fünf Integrationsserien behauptet. Die vier Fälle7–10 mit
  festen Tangentialkräften benötigen weiterhin eigene Zehnergruppen.
  Aus den zehn eigenen Case0-Endzuständen werden jetzt die R16- und
  D49×12×13-Felder erzeugt. Eine falsche Zuordnung der Referenzfläche wurde
  dabei korrigiert: Die Lastdichte benutzt das originale TGM-Profil, die
  vorbereiteten Kontaktkoordinaten das aufgepumpte Strukturprofil. Root
  wiederholte den korrigierten Producer unabhängig mit identischen Ausgaben.
  Der D-RMS-Fehler gegen den separaten nativen Lauf beträgt 97,44 Pa
  beziehungsweise 0,03387 % des nativen D-RMS; R ist in 8/16 Feldern exakt.
  Das ist ein quantifizierter Kontaktfall, keine vollständige Byteparität.
  Der native Case7-Start bestätigt inzwischen feste −2500 N und die
  automatische Lastverteilungsbreite mit sämtlichen Kraftkomponenten exakt.
  Die getrennte Setup-Version für Fälle 7–10 ist damit freigegeben;
  deren vollständige Kontaktgleichgewichte stehen weiterhin aus.
  Die separate Tangentialkraftserie startet aus dem zertifizierten
  Einpunkt-Übergang. V5 erreichte zuerst seine 30.000er-Ressourcengrenze;
  eine geprüfte additive V6-Hülle setzt denselben Zustand mit derselben
  C4-DLL fort. Root und die autoritative Serie erreichen für Case7/Test0
  dieselbe echte Konvergenz bei 30.800 Schritten. Der abschließende
  Nativevergleich trifft Kontaktlast und Volumen bis auf 9,68e−9 N und
  9,72e−17 m³. Jeder Folgetest braucht einen wirklich konvergierten
  V6-Vorgänger; die vollständigen vier Zehnergruppen stehen noch aus.
- Eine R1-Aufnahme bei 50 % Schlupf und 50 mm Einfederung ist jetzt über
  vier Quellschritte verbunden: Ringzustand, Kontaktpool, aktive Liste,
  Reibungscache, Thermalseiten und Gaszustand werden direkt weitergegeben.
  Anfangspool, Ring und Cache sind aus TGM und erklärten Anfangsvorgaben
  erzeugt. Alle definierten Poolbytes, Kräfte und Momente sowie die geprüften
  Gas-, Kopplungs- und Ringzustände stimmen exakt. Der Lauf enthält positiven
  Abrieb an acht Zellen und 33 weitere Änderungen im Folgeschritt samt
  daraus berechneten Massenmomenten. Nicht initialisierte Logslots bleiben
  nur bis zum ersten eigenen Schreibzugriff aus dem Bytevergleich ausgenommen.
  Ein eigenständiger Rechenkern setzt diese Zustände inzwischen über
  16 Schritte ohne Dateizugriff pro Schritt fort. Eine neue native Aufnahme
  bestätigt alle 16 Schritte bei Kräften, Momenten, gültigen Poolbytes,
  Aktivliste, Cache, Wärmeseiten, Gas und Ring bitgenau. 95 aufgezeichnete
  Kontaktentfernungen lesen ihren Zwischenspeicher erst nach einer Zuweisung
  im selben Kraftaufruf. Der Szenenaufbau erzeugt jetzt auch 504
  Initialsegmente, den 495-Knoten-Suchbaum und beide Slotmaps aus TGM
  und erklärtem Betriebspunkt. Ein vorab eingefrorener zweiter
  Betriebspunkt bei 40 mm/0 % Schlupf schlug mit 1/16 vollständigen
  Schritten fehl. Der Codebeleg klärte einen fehlenden positiven
  Patch-Achsenfaktor und eine Cache-Abschlussphase; die nachträgliche
  Reparatur trifft beide vorhandenen 16-Schritt-Läufe. Dieser Nachvergleich
  ersetzt keine unabhängige Bestätigung. Der dritte Betriebspunkt bei
  45 mm/25 % Schlupf ist mit allen 97 geladenen Quelldateien vor der
  nativen Aufnahme eingefroren und hat anschließend 16/16 Schritte ohne
  Nachanpassung bestanden. Seine exakten Quelldateien sind archiviert.
  Die nachfolgende Runtime v3 erzeugt auch den gesamten neunfachen
  Materialblock und die erklärten Bodendeskriptoren aus TGM und Szene.
  Sie startet ohne Native-Capture-Setup und besteht alle drei vorhandenen
  16-Schritt-Vergleiche. Weitere Reifen und andere Geländefälle sind noch
  außerhalb dieses engen Nachweises.
  Ein anschließend vorab eingefrorener 256-Schritt-Lauf bei 90 °C deckt
  eine warme Initialisierungslücke auf: Das Original aktualisiert die
  Degradationshistorie bereits im Konstruktor. Der unveränderte vollständige
  Zustandsvergleich besteht derzeit 0/256 Schritte; die maximale direkte
  Kraftabweichung beträgt 0,588 N. Die Reparatur wird getrennt untersucht,
  der prospektive Fehlbefund bleibt erhalten. Der native 8-Bit-Cachezähler
  läuft nachweislich bei Schritt 256 von 255 auf 0 über.
  Die getrennte V4 ergänzt History-Starttick und TGM-Degradationstabelle.
  Root wiederholte deren eigenständige 256-Schritt-Szene: maximale Kraft-
  und Momentabweichung 1,09e−9 N bzw. 2,83e−10 Nm. Strikte Parität bleibt
  bei 12/256, weil ein im Original uninitialisierter Stackslot die
  Kontaktverwaltung beeinflusst; die lokale Temperaturabweichung am Ende
  beträgt höchstens 1,94e−12 K. Die Szene umfasst 0,107 s bei 2400 Hz.
  Deflection und Slip sind dabei tTool-UI-Vorgaben: 45 mm setzen bei
  0,325 m Nominalradius eine Nabenhöhe von 0,280 m. Sie belegen keine
  tatsächliche Kompression von 45 mm; ebenso bezeichnet UI-25 % keinen
  gemessenen lokalen Kontaktschlupf. Die
  [Szenenprüfung](../../references/rf2-reconstruction/r1-deflection-nominal-radius-slip-20261205.md)
  erklärt Radius und Vorzeichen; die
  [Featureabdeckung](../../references/rf2-reconstruction/r1-source-v4-input-feature-coverage-20261205.md)
  nennt die Grenzen für andere Reifen und Umgebungen.
- Ein Quell-Lookup-Vorläufer erzeugt 217 der 220 Werte aus eigenem
  Case0 und der vollständigen Quellmatrix. Ein neuer diagnostischer
  Assembler ergänzt jetzt Header9–11 aus zwanzig echten Kontaktlasttests
  und den ausdrücklich zertifizierten Einpunkt-Fallableitungen.
  Der vollständige 220-Wörter-Puffer wurde unabhängig identisch erzeugt.
  Der Producer für sie berechnet Kontaktlast und Luftvolumen aus echten
  Patch-Endzuständen; die kubische Anpassung und die sieben Fallmischungen
  sind hergeleitet. Die künstliche Einpunkt-QSA besitzt außerdem eine
  nun direkt beobachtete 0/0-Grenze im nativen Volumen-Blend: Ein vollständiger
  nativer 115-Test-Lauf schreibt tatsächlich NaN in Header9–11. Alle elf
  finalen Patch-Blöcke und 110 Testheader sind gesichert. Ein Produktionsgitter
  mit mehreren Achsenwerten ist davon getrennt aufzubauen; die 217 Werte
  sind kein vollständiger TGM-Lookup-Export.
  Der ältere streng auf siebzig Tests begrenzte Assembler hält seine Grenze ein: Er übernimmt Header
  9–11 erst aus sieben vollständigen Source-Fits, bindet das Profil bytegenau
  an den strukturellen Vorläufer und schreibt vorher keine Binärdatei.
  Eine additive IEEE-Version reproduziert den nativen Einpunkt-NaN-Zweig,
  ohne die bisherige endliche Funktion oder laufende Checkpoints zu ändern.
  Die [Assemblerprüfung](../../references/rf2-reconstruction/sport225-lookup-v2-assembler-review-20261205.md)
  trennt den echten Teilstand von der isolierten Serialisierung mit
  nativen Vergleichsstützwerten.
  Der separate [Äquivalenz-Assembler](../../references/rf2-reconstruction/sport225-source-singleton-lookup-record-v3-20261205.md)
  verwendet stattdessen den geprüften Zyklusbeweis und kennzeichnet genau,
  welche Fälle integriert beziehungsweise abgeleitet sind. Er erzeugt
  keinen fiktiven Case6-Checkpoint. Beide Pfade bleiben diagnostische
  Einpunktdaten und sind kein endliches Produktionsgitter.

## Bereits gesicherter Ausgangspunkt

- Sport225 Grundzustand, Fx und Mx besitzen unabhängige konvergierte
  Quellenläufe. Case2/Mx trifft den nativen Abschluss bei Schritt 30.000
  samt sämtlichen Knotenkräften und Restfehler exakt. Zwei daraus gebildete
  Matrixfelder besitzen noch sehr kleine Quellzustandsabweichungen.
- Die erste unabhängige volle Case3/Fy-Integration trifft alle 11.956
  Knotenzustände an den geprüften Grenzen bitgenau. Case3 ist abgeschlossen;
  Case4 ist ebenfalls abgeschlossen; seine native Knotentrajektorie ist
  bisher nicht direkt aufgezeichnet.
- Patch- und Lookup-Weiterverarbeitung sowie viele Runtime-Teilphasen sind
  isoliert geprüft. Native Zwischenzustände in diesen Teilvergleichen
  gelten weiterhin als Orakeleingaben, bis ihr Producer selbst verbunden ist.

## Gemeinsame Abnahmeregeln

1. Ausgangsdaten, Koordinaten, Einheiten, Zeitschritt und Anfangszustand
   explizit halten. Eine TGM-Datei ersetzt keine Gelände-/Bewegungsszene.
2. Quellrechnung und native Vergleichswerte getrennt halten. Erfasste
   Zwischenzustände dürfen keine eigenständige Trajektorie vortäuschen.
3. Echte Solverkonvergenz und beobachtete Abschlussgrenzen prüfen, bevor
   gelöste Struktur-/Kontaktlastfälle in Tabellen übernommen werden.
4. Kleine Rundungsabweichungen nach ihrem Einfluss auf Zustand, Kräfte und
   Matrix bewerten. Eine erneute Detailmessung braucht eine konkrete offene
   Modellfrage oder einen fehlgeschlagenen relevanten Vergleich.
5. Über die erste Referenz hinaus mindestens einen anderen Reifen oder
   zurückgehaltenen Betriebspunkt ohne Nachanpassung prüfen. Exportdaten
   und MATLAB-Verbrauch anhand der bereits vorhandenen Adapter prüfen.
6. Jede abgeschlossene Stufe mit ausführbarem Werkzeug, erhaltenem Ergebnis
   und knapper Befundnotiz sichern. Erst nach geprüften Meilensteinen committen.

Die Übereinstimmung mit rFactor 2 und die Validierung an realen Reifen sind
getrennte Aussagen. Unabhängige Messdaten sind für reale Reifengüte nötig;
sie werden nicht durch Simulatorparität ersetzt.
