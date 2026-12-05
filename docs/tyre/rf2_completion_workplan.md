# Abschlussarbeit am rFactor-2-Reifenmodell

Stand: 05.12.2026. Auftrag: den rekonstruierten Modellaufbau zu einer
eigenständig ausführbaren Struktur- und Echtzeitrechnung vervollständigen.
Aktuelle Belege stehen im [Ledger](rf2_reconstruction.md), die physikalischen
Bauteile in der [Modellkarte](rf2_physical_model_map.md).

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

- Der Strukturagent hat Case3 bis zum nativen Abschluss bei Schritt 12.400
  selbst konvergiert; alle geprüften Knotenzustände und der Controller sind
  bitgenau. Case4 läuft aus einem eigenen frischen Zustand; der gemeinsame
  Matrixbau ist vorbereitet. Die neue Netzbeschleunigung ist bis Schritt 100
  samt Rotationsaktualisierung und zwei Kraftauswertungen unabhängig geprüft;
  eine Umstellung erhält die ursprünglichen Checkpoints als Elternzustände.
  Ein neuer nativer Case3-Lauf bestätigt den ersten 100er-Block und den
  Abschluss in allen geprüften physikalischen Zuständen und klärt die
  Anzeige-/Getterfolge.
- Der Patch-Agent hat den eigenen Case0-Querschnitt bis zum ersten
  Kontaktkraftschritt verbunden. Ein fortsetzbarer Kontaktlöser und die
  PatchR/D-Weiterverarbeitung sind ausführbar. Die 110 konvergierten
  Kontaktlastfälle fehlen; Fälle 7–10 bleiben bis zur Prüfung ihrer
  Kraftvorgabe und automatischen Lastverteilungsbreite gesperrt.
- Die gemeinsame native R1-Aufnahme ist abgeschlossen: Zwei späte Dreiecke
  erzeugen alle 42 Kontakte des ersten Schritts. Kandidaten, Aufnahme in den
  Kontaktpool, Reibungscache und erste Kraftphase lassen sich an ihren Grenzen
  exakt nachrechnen. Selbst erzeugte Kontaktwärme fließt jetzt direkt in die
  Sektor- und Gasrechnung; deren geprüfte Ausgänge bleiben exakt. Die
  erste erzeugte Kontaktkraft fließt direkt durch Ringkopplung und
  Bewegungsintegration; die Eingänge für den folgenden Kollisionsschritt
  bleiben in Arbeit. Die bisherigen
  Terrainkonstanten aus dem Kraft-Ausgangspaket sind als solche ausgewiesen.
  Eine weitere Aufnahme bei 50 % Schlupf und 50 mm Einfederung enthält
  positiven Materialabtrag samt Folgeschritt sowie Terrainparameter vor der
  Kraftberechnung. Acht erste positive Quell-Abträge und 33 weitere im
  Folgeschritt treffen die nativen Dicken exakt; die acht ersten Dicken
  bleiben am nächsten Krafteingang erhalten. Die späteren dynamischen
  Kontakt-/Sektoreingänge sind dabei noch native Vergleichseingaben.

## Bereits gesicherter Ausgangspunkt

- Sport225 Grundzustand, Fx und Mx besitzen unabhängige konvergierte
  Quellenläufe. Case2/Mx trifft den nativen Abschluss bei Schritt 30.000
  samt sämtlichen Knotenkräften und Restfehler exakt. Zwei daraus gebildete
  Matrixfelder besitzen noch sehr kleine Quellzustandsabweichungen.
- Die erste unabhängige volle Case3/Fy-Integration trifft alle 11.956
  Knotenzustände an den geprüften Grenzen bitgenau. Case3- und
  Case4-Gesamtkonvergenz ist noch offen; Case3 ist abgeschlossen.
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
