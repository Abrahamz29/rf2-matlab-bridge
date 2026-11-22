# Dedicated: rekonstruierter Lookup-Leser und Runtime-Übergang



Stand 2026-11-22. Untersucht wurde die lokal installierte rFactor2 Dedicated.exe, SHA-256 `694a10e444e20a51f10c125c3cdd744c0c68426b1746ba992a013590e6099b66`, mit Ghidra 12.1.4 über REA 6.8.0. Die Befunde gelten für dieses Artefakt; Identität mit ModMode-Code ist nicht behauptet. Vollständige lokale Belege: `tyres/output/reconstruction/dedicated-reader-evidence.json`. Versionierbarer Belegindex: `references/rf2-reconstruction/dedicated-evidence-index.json`.



## Gesicherte Codebeobachtungen



- `0x1404f6300`: TGM-Leser mit Vergleichen gegen QuasiStaticAnalysis, LookupData, LookupV2 und PatchV1. Ghidra bestätigt den LookupV2-Stringverweis bei `0x1404f8c4d` (Evidence `ev_1a468a1a2891d2aa79d4d5589434446e799a3b7c895e085bd0fba5775b683d3e`).

- `0x1404f93a0`: liest je fünf Zeichen im Bereich `*..~`, akkumuliert Basis85 und schreibt native uint32. Auf x86-64 sind die geschriebenen Bytes little endian. Die BE-Wörter des bisherigen Offline-Decoders sind eine Transportdarstellung, kein Nachweis von BE-Floats im Original.

- `0x140094280`: allokiert `P*T*R*(NumNodes+6)*32` Bytes, 16-Byte-ausgerichtet. `0x1404f4520` indexiert Bedingungen als `(pressure_index*T + temperature_index)*R + rotation_index`. Innerhalb der Bedingung liegen sechs 32-Byte-Blöcke vor den 32-Byte-Blöcken je Node.

- `0x140501be0`: liest die Quelltabelle ausdrücklich als doubles. Damit sind pro Bedingung 24 Header-doubles und vier doubles je Node gespeichert. Die physikalische Bedeutung sämtlicher vier Nodefelder ist noch nicht ermittelt.

- `0x1400943f0`: Prüfsumme über alle nativen uint16-Werte. Startgewicht 0x3b91, Summe modulo 2^32; nach jedem Wert Gewicht um13 erhöhen, mit0x7fff maskieren, bei Gewicht<13 nochmals13 addieren. Rückgabe als signed int32. Der Offline-Decoder hat diesen Algorithmus anschließend an gespeicherten Dateien gegengeprüft.



## PatchV1



`0x1404f9490` liefert elf Fallnamen in dieser Reihenfolge: MID, LGP, HGP, LCT, HCT, LRS, HRS, NFX, PFX, NFZ, PFZ. Der Leser verwaltet R und D je Fall, keine einzige unstrukturierte R/D-Matrix.



Je Fall werden32 R-Wörter in einen128-Byte-Block und `NumNodes*156` D-Wörter in einen eigenen Vektor gelesen. `0x140094070` bestätigt, dass die Vektorgröße eine Anzahl4-Byte-Elemente ist. Der Leser enthält für Version1.103 eine Migration von sieben zu13 float32-Stützstellen je Gruppe. Die drei zusätzlichen linken Werte sind `2*v0-v1`, die drei rechten `2*v6-v5`; die sieben Originalwerte bleiben in der Mitte erhalten. Die Anzahl der Gruppen ist `NumNodes*12`. Das bedeutet nicht, dass die zwölf Gruppen bereits physikalisch benannt sind.



## Zwischenschritt vor der Runtime-Auswertung



`0x140501be0` erzeugt aus den gespeicherten Daten eine weitere Tabelle. Die Runtime-Struktur setzt die entsprechende Nodeanzahl auf7 und allokiert je QSA-Bedingung `(7+6)*16 = 208` Bytes, also52 float32-Werte. Teile der double-Quelldaten werden explizit nach float konvertiert; weitere Berechnungsschritte dieser großen Funktion sind noch zu rekonstruieren. Ein direktes trilineares Interpolieren aller gespeicherten Node-doubles wäre deshalb kein belegter Nachbau des Runtime-Verfahrens.



`0x140093cd0` sucht ein Achsenintervall binär. Jede Achsenstützstelle speichert ihren double-Wert und den Kehrwert der Differenz zur nächsten Stützstelle. Die Fraktion ist `(x-x_i)/(x_(i+1)-x_i)`. Unterhalb des Gitters wird die Fraktion skaliert und nach unten begrenzt; oberhalb wird `(fraction-1)` skaliert, wieder1 addiert und nach oben begrenzt. Einpunktachsen ergeben einen negativen Intervallindikator und Fraktion0; die Verbraucher setzen den Eckpunktabstand dann auf0.



`0x140098170` berechnet die acht trilinearen Gewichte über Druck, Temperatur und RotationSquared, wandelt die Gewichte nach float um und akkumuliert52 float-Werte in fester Eckpunktreihenfolge. `0x140098490` interpoliert nur vier float-Koeffizienten ab Byteoffset0x20 mit double-Gewichten. `0x140094930` wertet diese vier Koeffizienten als kubisches Polynom mit Horner-Schema aus. Der ModMode-Generierungspfad `14099f260` und Lastsammler `1409a4d50` belegen inzwischen die summierte Kontakt-Normalkraft in N als Eingangsgröße; siehe `rf2_qsa_volume_pipeline.md`.



## Grenzen und Fortsetzung



Die Dekompilierung großer Funktionen hat begrenzte P-Code-Def-use-Abdeckung; ihre vollständigen Pseudocode-/Assembly-Facetten sind separat erhalten. Kein dynamischer Lauf wurde hiermit beobachtet. Nächste Arbeiten: die Berechnung der52 Runtime-Werte vollständig verfolgen, Header-/Nodefelder anhand ihrer Verbraucher benennen und mit tTool-Ausgaben unter kontrollierten Bedingungen prüfen. QSA-Struktursolver, thermische Zustandsintegration und vollständige Kontaktkraftberechnung sind noch nicht rekonstruiert.



## Ausführbare Interpolationsreferenz



`tyres/reconstruction/lookup_runtime.py` bildet die vier oben genannten

Interpolations-/Polynomfunktionen ab. Eingang ist ausdrücklich eine bereits

aufbereitete Tabelle mit52 float32-Feldern je Zustand, nicht die gespeicherte

TGM-Quelldatentabelle. Die Erzeugung der28 Runtime-Nodefelder ist inzwischen in `runtime_table.py` als separat belegter Zwischenschritt umgesetzt (Details unten).



- `Axis.interval(x)`: native Intervallwahl, Einpunktachse(-1,0), double-Fraktion;

  float32-Extrapolationsparameter explizit konfigurierbar.

- `interpolate_runtime52`: Eckreihenfolge000,001,010,011,100,101,110,111;

  float32-Gewichte, separate Rundung von Produkten und Additionen.

- `interpolate_coefficients`: Felder8..11 (Byteoffset0x20) mit double-Gewichten

  und double-Akkumulation; Quellwerte werden vorher auf float32 gerundet.

- `evaluate_cubic`: Horner-Auswertung mit neutral benanntem Eingangx.



Leere, nichtmonotone und nichtendliche Achsen werden offline ausdrücklich

abgelehnt. Dies ist Eingabevalidierung, keine Behauptung über native Fehlerfälle.

Tests: `python -B -m unittest discover -s tyres/tools -p test_lookup_runtime.py -v`.

Sechs Tests prüfen analytische affine Gitter, Achsengrenzen, Singletonachsen,

Extrapolation, float32-Eingangsrundung und kubische Auswertung. Ein zusaetzlicher Ausloeschungstest unterscheidet die float32-Akkumulation

von der double-Koeffizientenakkumulation bei identischen acht Ecken. Ein dynamischer

Bitvergleich mit dem Originalprozess steht weiterhin aus.



## Belegte Reduktion auf sieben Nodes und Realtime-Parameter

`0x1404f2cb0` bestimmt zwei Winkelkreuzungen um ein Drittel bzw. zwei Drittel
 der Nodeanzahl. `0x1404f43b0` berechnet die lokalen Winkel aus benachbarten
 Geometriepunkten; `0x1404f4150` normiert Winkeldifferenzen auf [-pi,pi) und
 interpoliert eine Kreuzung. Zwischen den Grenzen liegen sieben gleichlange
 Abschnitte der undeformierten Bogenlaenge, deren Mittelpunkte die Zielnodes
 bilden. Die zugeordneten Quellnachbarn und Fraktionen werden fuer alle
 Druck-/Temperatur-/Drehzahlzustaende wiederverwendet.

`0x140501be0` kopiert die24 Header-doubles als float32. Je Zielnode werden
 vier Quellwerte linear interpoliert. Die ersten beiden Werte werden mit
 `SizeMultiplier` multipliziert: Realtime-Basis+0x78/+0x80, entsprechend
 Eingangsobjekt+0xd60/+0xd68. Die letzten beiden bilden einen normalisierten
 Richtungsvektor (bei nichtpositiver Laenge Ersatzvektor (0,-1)).
 Realtime-Basis ist Eingangsobjekt+0xce8; sie ist nicht mit dem neu erzeugten
 Runtimezustand identisch.

Der Parser `0x1404f6300` ordnet `MassInertiaMultiplier` den vier doubles
 an Realtime+0x58..0x70 zu und `TemporaryRingMassInertia` den vier doubles
 an Realtime+0..0x18. Die Runtimeinitialisierung verwendet letztere bei
 positiver Masse bzw. drei positiven Traegheiten als Override. Die
 Standardtraegheiten stammen aus `TotalInertiaStandard` und
 `RingInertiaStandard` der Lookupmetadaten. Damit sind nicht alle Headerwerte
 automatisch unveraenderte float32-Kopien nach Abschluss der Initialisierung.

Das kubische Polynom aus Header8..11 liefert bei seiner Initialisierung mit
 x=0 das Gasvolumen: `0x140501be0` speichert V an Zustand+0x12a0 und
 berechnet n=V*(GaugePressure+101325)/(Temperature*8.31447215).
 Das beweist den Volumenverbrauch dieses Ergebnisses, aber noch nicht die
 physikalische Bedeutung der Polynomvariablen x ausserhalb dieses Aufrufs.

Die beiden Winkelhelper sind zusaetzlich in der lokalen Evidence-Datei
 `tyres/output/reconstruction/dedicated-reader-evidence-next.json` enthalten;
 der Snapshot `dedicated-analysis-snapshot.json` bewahrt alle58 Records.
 Der versionierte Evidence-Index referenziert weiterhin den vorherigen
 stabilen56-Record-Bundle.
