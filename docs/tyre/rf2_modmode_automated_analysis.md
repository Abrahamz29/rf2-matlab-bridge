# tTool: Automatik, Konvergenz und Matrixaufbau

Quelle ist die am2026-11-22 lesend erfasste ModMode-Codeabbildung, nicht die
Dedicated-Datei. Herkunft und Grenzen stehen in `rf2_runtime_code_evidence.md`.
Der versionierte Index `references/rf2-reconstruction/modmode-evidence-index.json`
bindet Funktionsbelege an den Hash des lokalen Hybridartefakts. Ghidra-Pseudocode
ist keine Originalquelle; bei SIMD-Wurzeloperationen wurden fehlende
Rueckgabewerte anhand der Assembly korrigiert.

## Abbruchkriterium

`0x1409a46b0` bildet ein Fortschrittsmass aus den Knotenkraeften.
`0x1409a44c0` summiert die euklidischen Kraftnormen und liefert die groesste
Norm zusaetzlich ueber einen Ausgabezeiger. Im rotationssymmetrischen Modus
wird eine Sektion ausgewertet und die Summe mit der Sektionsanzahl multipliziert;
das Maximum wird nicht multipliziert. Die folgende Division verwendet die
Anzahl aller Zustandsknoten einschliesslich aller Sektionen und Lagen.

```
error = max_norm + sum_norm / full_state_count
threshold = (TotalMass + 8) * (0.00001 if axisymmetric else 0.001)
progress = 100 if error <= threshold else 100 * sqrt(threshold / error)
```

Der Writer benennt Zustand+0xa88 explizit als `TotalMass`.
`0x14099f260` fuehrt pro laufendem Testaufruf100 Relaxationsschritte aus,
im rotationssymmetrischen Modus1000. Fortschritt unter100 beendet den
Aufruf ohne Ergebnisspeicherung. Alle vier Schritte wird ausserdem die
mittlere Restkraft zur Anpassung der Daempfung beobachtet. Diese
Stagnationslogik ist vom eigentlichen Abbruchkriterium zu unterscheiden.

## Die sechs mal sechs Matrix

Je Druck-/Temperatur-/Drehzahlbedingung folgen fuenf Grundtests:
unbelasteter Zustand, KraftX, MomentX, KraftY, MomentY. Kraftamplitude ist
40*TotalMass, Momentamplitude12.5*TotalMass. Die Teststeuerung schreibt die
Kraefte an Zustand+0xc8/+0xd0 und die Momente an+0xe0/+0xe8.

Aus den Aenderungen des gewichteten Ringmittelpunkts und der Ringwinkel
werden20 Eintraege einer6x6-Nachgiebigkeitsmatrix an Zustand+0x2b8 belegt.
Die Z-Beitraege werden aus den Y-Tests durch die beobachtete Symmetrie und
Vorzeichenwechsel erzeugt. Die gespeicherte Orientierung ist
**Zeilen=Lasttests, Spalten=gemessene Translationen/Rotationen**; sie muss
bei einer physikalischen Vektornotation gegebenenfalls transponiert werden.

`0x1409ac190` initialisiert diese Matrix explizit als Identitaetsmatrix.
Die Konstruktorkette lautet `0x1409abd50 -> 0x1409aa700 -> 0x1409ac190`.
Damit ist die Initialisierung weder eine unbestimmte Speicherannahme noch
eine vollstaendige Nullmatrix. Die20 spaeter beschriebenen Felder enthalten
alle sechs Diagonaleintraege.

Fuer jede der sechs Einheitsvektoren wird das Gleichungssystem mit
`0x140ab09e0` geloest. Der Solver verwendet partielle Pivotierung nach dem
groessten Absolutwert; bei Gleichheit bleibt die erste Zeile gewaehlt.
Ein exakt nullwertiges Pivot liefert-1. Es gibt an dieser Stelle keine
Toleranzschwelle. Die resultierenden sechs Loesungsvektoren bilden die
Inverse. Header12..23 erhalten die Flatten-Indizes
`0,3,7,8,10,11,18,21,25,26,28,29` dieser Inversen.

## Weitere benannte Headerwerte

Der Basistest speichert an Header0..2 die drei gesamten Traegheitsmomente
um den Gesamtmassenschwerpunkt (`0x1409a5860`). Header3 ist die erste
Koordinate des gewichteten Ringmittelpunkts (`0x1409a56b0`); Header4 die
erste Komponente der zugehoerigen Orientierung (`0x1400b6840`). Header5..7
sind die drei Ringtraegheitsmomente um diesen Mittelpunkt (`0x1409a5380`).
Die Ringgewichtung verwendet Geometrienode+0xc0 mal Zustandsknotenmasse.
Header8 wird mit dem Luftvolumen initialisiert, Header9..11 mit null.
Die spaetere Bestimmung benutzt die gesamte Kontakt-Normalkraft als
Polynomvariable, also **V(F), mit F in Newton**. `0x1409a4d50` summiert die
an Knoten+0x90 gespeicherten Kontaktkraefte; `0x1400b82e0` schreibt dort
den positiven Ebenenkontakt-Penalty oder null. Der automatisierte Test
speichert diese Summe zusammen mit dem Luftvolumen.

Aus vier Patchtests mit Indizes0,2,4,6 wird ein kubisches Polynom ueber die
Vandermonde-Zeilen `[1,F,F*F,F*F*F]` bestimmt (`0x140ab0270`). Die vier
Koeffizienten liegen in Patch-R an double-Indizes10..13. Fuer jede Lookup-
Bedingung addiert die Automatik Differenzen des jeweiligen Druck-,
Temperatur- und RotationSquared-Testfalls relativ zu MID; die Auswahl der
niedrigen/hohen Seite erfolgt relativ zum MID-Wert. Die drei Koeffizienten
hoeherer Ordnung werden mit Lookup-V0/getestetem-V0 skaliert. Dies ist ein
weiterer Aufbauzwischenschritt, keine direkte trilineare8-Ecken-Interpolation.

## Schreiben und Checksummen

`0x1409a97b0` schreibt LookupV2 und PatchV1 mitVersion1.103.
`0x140997ae0` erzeugt die vorhandene5-Zeichen-Radix85-Codierung jeuint32,
mit25 Worten pro Textzeile. Dessen Rueckgabewert wird fuer Patch-R und
Patch-D als `C=(R_checksum,D_checksum)` gespeichert.

Die Patchchecksum arbeitet auf nativen little-endian uint16-Werten:
Startakkumulator531, Startgewicht7829, Schritt17, Gewichtmaske32767;
Gewichte kleiner17 werden um17 erhoeht. Die Akkumulation laeuft modulo2^32,
die Ausgabe ist signed32. Die Lookupchecksum benutzt dagegen Start0,
Gewicht15249 und Schritt13. Der Decoder bestaetigt beide Verfahren an den
lokalen R1-/GY-Dateien; eine gueltige Checksumme beweist keine konsistente
Nodeanzahl oder physikalisch gueltigen Datensatz.
