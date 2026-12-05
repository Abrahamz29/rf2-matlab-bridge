# Was bei der rFactor-2-Reifenkraft bereits exakt ist

Aktualisierung 05.12.2026: Die aktuelle R1-Rekonstruktion startet aus TGM
und erklärter ebener Szene. Drei kalte Vergleichsläufe bestehen jeweils
16/16 Schritte bei Kräften, Momenten und den definierten Zustandsfeldern.
Der warme, vollständig eigenständig vorgegebene 256-Schritt-Verlauf von V4
weicht bei der Gesamtkraft maximal um 1.09e−9 N und beim Moment um
2.83e−10 Nm ab. 256 Schritte bei 2400 Hz entsprechen etwa 0.107 s.

Der strenge Gesamtzustandsvergleich ist dort nur in 12/256 Schritten
bitgleich: Das Original liest bei einer Kontaktentfernung einen zuvor im
Aufrufpfad nicht gesetzten Stackslot. Dessen nicht festgelegter Inhalt beeinflusst
die Kontaktverwaltung. V4 verwendet einen erklärten Anfangswert von null.
Lokale Temperatur-, Dicken- und Historienabweichungen wurden zusätzlich
quantifiziert; ihre Maxima am Schritt256 betragen 1.94e−12 K,
8.68e−19 m und 3.26e−19. Die konkrete Stackzahl wird als
Implementierungsgrenze dokumentiert. Sie liefert keinen zusätzlichen
physikalischen Reifenparameter.
[V4-Nachweis](../../references/rf2-reconstruction/r1-warm256-v4-source-result-20261205.md).

Die beschriebenen Millimeter und Prozent sind tTool-UI-Vorgaben. Beim
R1-Test setzt 45 mm Deflection die Nabenhöhe auf 0,280 m, ausgehend von
0,325 m Nominalradius. Der warme freie Profilradius liegt dagegen bei rund
0,2898 m. Weder 45 mm tatsächliche Reifenkompression noch 25 % lokaler
Kontaktschlupf folgen daraus. Der
[Szenenbeleg](../../references/rf2-reconstruction/r1-deflection-nominal-radius-slip-20261205.md)
trennt diese Größen und die bewegliche Ringpose.

Bei der Struktur sind inzwischen alle fünf Störungsfälle eines Sport225-
Betriebspunkts konvergiert und die komplette Compliance-/Inversmatrix
gebildet. Der aktuelle Stand und die noch fehlenden Kontaktlastreihen
stehen im [Ledger](rf2_reconstruction.md). Die nachfolgenden Abschnitte
bewahren den früheren Diagnoseweg vom 04.12.; dort als offen bezeichnete
Grenzen sind anhand des aktuellen Ledgers zu lesen.

Eine konkrete Ursache kleiner Patch-Endkraftabweichungen ist inzwischen
isoliert: Das Original startet Test1 aus den vorherigen Endpositionen
und Test2–9 bei gültigem Cache mit einer Positionsvorhersage. Die ältere
Quellserie baute jeden Test kalt auf. Mit allein dieser Korrektur sinkt
bei Sport225-Case7/Test1 die Lastabweichung von 1,63 N auf 1,25e−8 N,
bei Test2 von 3,40 N auf 1,28e−8 N. Die vollständige neue Warmserie ist
noch zu prüfen. Der [Kausalbeleg](../../references/rf2-reconstruction/sport225-patch-case7-warm-start-causal-probe-20261205.md)
zeigt, warum strengere Vergleiche hier eine fehlende Ablaufregel gefunden
haben; die Abbruchtoleranz musste dafür nicht verschärft werden.

Die inzwischen vollständige warme Case0-Serie bestätigt dies räumlich:
7.643/7.644 PatchD-Werte stimmen bitgenau, ein Wert unterscheidet sich um
0,015625 Pa. Der D-RMS-Fehler sinkt von etwa 97,44 Pa in der alten Kaltlinie
auf 0,000178714 Pa. Das ist ein belegter Zwischenrechenpfad dieses Reifens;
die Einzelabweichung liefert keinen Anlass für weiteres ULP-Tuning.
[Warmer Case0-R/D-Nachweis](../../references/rf2-reconstruction/sport225-case0-warm-source-patch-rd-20261205.md).

„Exakt“ braucht einen definierten Eingang und eine
Ausgangsgrenze. Die rekonstruierte Kontaktkraftphase `989870` stimmt für einen
früheren R1-Zustand mit 54 Kontakten und für einen zusammenhängend erfassten,
krafttragenden R1-Schritt mit 40 Kontakten überein. Im zweiten Fall sind alle
drei Kraft- und Momentkomponenten, Kontaktliste, Zustände und geprüften
Historien-/Temperaturfelder am Phasenaustritt gleich. Der Vergleich verwendet
dieselben erfassten Eintrittszustände und den nativen RSQRTSS-Helfer.

Das beantwortet eine engere Frage: **Wenn die vorbereiteten Kontakte und
Material-/Terrain-Eingaben gegeben sind, kann der rekonstruierte Code ihre
Kraft für diese geprüften Schritte exakt berechnen.** Ein TGM allein enthält
den laufenden Kontaktzustand nicht. Für eine unabhängige Vorhersage müssen
auch Struktur-Lookup-Erzeugung, Runtime-Interpolation, Gelände-/Kollisions-
Kandidaten, Kontaktpersistenz, Gas-/Thermik-/Verschleißzustand und ihre
zeitliche Kopplung aus Ausgangsdaten erzeugt werden.

Ein neuer zusammenhängender R1-Zweischrittlauf trennt Kollision und
Kraftphase zeitlich: Die Kollision nimmt erst 41, dann 43 Kontakte auf,
ohne die Gesamtkraft zu ändern. Danach entsteht Kraft in der Kontaktphase;
nur drei Laufstreifen-Poolrecords wechseln dabei in den etablierten
Zwei-Borsten-Zustand und entwickeln sich im zweiten Schritt weiter. Die
Aufnahme enthält keine Terrain- und Cache-Nutzlast, daher lassen sich diese
Krafteingaben aus ihr noch nicht unabhängig berechnen.
[Verbundener Kontakt-Kraft-Beleg](../../references/rf2-reconstruction/r1-contact-force-link-20261204.md).

Die konkrete noch offene Grenze vor der Kraftphase ist messbar: Im geladenen
R1-Einzelschritt trafen alle sechs Terrain-Grid-Hooks, aber `aaac90` lieferte
sechsmal null neue Segmente. Bereits aktive Kontakte erzeugten dennoch Kraft.
Ein folgender R1-Schritt erfasste am späteren nativen Dreieckspfad `aab010`
17 Kandidaten des ersten Geländedreiecks. Der Pfad ist somit aktiv; seine
Segment-Eingaben wurden inzwischen in einem weiteren, begrenzten R1-Schritt
erfasst. Aus diesen Eingaben reproduziert unser isolierter Segmentkern alle 17
Kandidaten mit bitgenauen IDs, Normalen, Punkten und Tiefen. Ein weiterer
Native-Vergleich reproduziert die Aktualisierung der 17 bereits aktiven
Kontaktfelder und aller 40 Listenplätze bitgenau. Die 504 Segmente eines
separaten nativen Aufrufs werden aus erfassten Profil-/Frame-Eingaben mit
3.024/3.024 bitgleichen Koordinaten erzeugt. Ein vollständiger BVH-Aufruf
liefert aus erfassten Baum- und Segmentdaten dieselben 16 Kandidaten mit
128/128 bitgleichen Feldern. Für den **initialen** R1-Ladevorgang erzeugt die
TGM-Rekonstruktion inzwischen alle 504 Segmente mit 3.024/3.024 bitgleichen
Koordinaten; der daraus gebaute BVH stimmt in allen 495 Knoten, 504
umgeordneten Segmenten und beiden inversen 504er-Abbildungen bytegenau.
Dies belegen der [Initialsegmentvergleich](../../references/rf2-reconstruction/r1-initial-segments-source-parity-20261130.md)
und der [Initial-BVH-Vergleich](../../references/rf2-reconstruction/initial-bvh-builder-native-parity-20261130.md).
Offen bleiben die vorbereiteten Frame-/Terrain-Eingaben und der **pro Schritt
aktualisierte** Baum sowie die einzelnen Schreibvorgänge bei der Neuaufnahme
inaktiver Kandidaten und die Kontaktpersistenz. In einem separat erfassten
Kollisionsschritt wächst die aktive Liste nativ von 17 auf 20 Kontakte; die
neuen IDs 291, 290 und 289 haben positive Kandidatentiefen, aber noch keinen
aktivierten Borstenstatus. Ein vorbereiteter 40-Kontakt-Eintritt darf nicht als
unabhängig aus der TGM erzeugter Kontakt ausgegeben werden.

Bei der QSA ist „Restfehler“ eine andere Zahl: MAX+MEAN der inneren
Knotenkräfte unseres Offline-Solvers gegen das rekonstruierte native
Abschlusskriterium. Baseline, Fx und Mx erfüllen es; Fy liegt nach 600
Vollmodellschritten noch bei 21,20547 N gegen 0,016410 N. Das ist keine
gemessene Abweichung der Reifenkraft von rFactor 2. Ohne konvergiertes Fy und
anschließendes My entsteht kein vollständig neu berechneter 6×6-Datensatz.
Ein inzwischen erfasster nativer Fy-Startzustand lässt sich offline durch vier
Schritte mit höchstens 5,30e-8 N Kraftunterschied fortschreiben. Nach 32
Schritten beträgt der größte Unterschied 0,323 N an einem steifen inneren
Profilrand. Im ersten Fy-Schritt ist die native Integration mit dem nativen
Kraftvektor für alle 86.940 Geschwindigkeits- und Positionskomponenten
bitgenau. Bei einem zweiten nativen Lauf stimmen 15 ausgewählte Bulk-Zellen
vor und nach dem Rotationsupdate bitgenau; die Kraft nach der Bulkphase
weicht bei gleichem Eingang höchstens 6,55e-14 N ab. Von der nativen
Post-Bulk-Kraft aus reproduziert der Offline-Code alle 84.420
Nicht-Anker-Komponenten genau; 24 Ankerkomponenten unterscheiden sich um
höchstens 2,36e-8 N. Eine dritte Messung erfasste alle 210 nativen
Sinus-/Kosinus-Paare der Ankerphase. Genau sechs Werte weichen um eine
binary64-Stufe von Python ab; setzt man diese erfassten Werte ein, stimmen
alle 86.940 Kraft-, Geschwindigkeits- und Positionskomponenten des ersten
Fy-Schritts bitgenau. Eine auf den QSA-Winkelbereich beschränkte Nachbildung
der nativen CRT-Arithmetik reproduziert zusätzlich alle 420 gemessenen
Fy-Winkelwerte sowie 144 unabhängige Tabellenwerte und wird nun in der
Ankerberechnung verwendet. Damit sinkt die maximale Kraftabweichung am
Ende eines kontinuierlichen 32-Schritt-Replays von 0,323262 N auf
4,01e-14 N. Der native dynamische Startzustand bleibt dabei ein erfasster
Eingang; Genauigkeit außerhalb der beobachteten Winkel ist offen. Mit
demselben nativen Eingangszustand betrug die maximale Kraftabweichung nach
Schritt 24 vor dieser Korrektur 2,36e-8 N; die
Millinewton-Differenz wurde zuvor entlang der Trajektorie aufgebaut. Diese
Grenzvergleiche sind Diagnosebefunde, keine vollständige TGM-zu-Kraft-Parität.
Eine neue native Vorher/Nachher-Messung direkt um den Ankerblock zeigt für den
**ersten** Fy-Kraftaufruf identische 5.100.480-Byte-Zustände: Der Anker fügt in
diesem Anfangszustand trotz nichtnulliger Endpunktsteifigkeit exakt 0 N hinzu.
Das schließt seine spätere Beteiligung nach Knotenbewegung nicht aus; siehe
[Anker-Mitschnitt](../../references/rf2-reconstruction/r1-onepoint-fy-anchor-first-step-20261130.md).
Ein zweiter nativer Vorher/Nachher-Mitschnitt bei Fy-Schritt 24 zeigt die
spätere Wirkung direkt: Nur die 840 Randknoten ändern sich. Der mittlere
Ankerbeitrag dort beträgt 46,45 N und wirkt jeweils der zuvor vorhandenen
Kraft entgegen; deren mittlere Norm sinkt von 43,77 N auf 2,89 N. Die 28.140
übrigen Zustände sind bytegleich. Die aus dem Ghidra-Datenfluss implementierte
Ankerformel trifft alle 2.520 nativen Randknoten-Kraftkomponenten bitgenau,
sowohl in Schritt 24 als auch beim ersten Schritt. Das ist eine lokale
Kraftaufteilung, keine
Reifengesamtkraft oder Konvergenzaussage. [Schritt-24-Beleg](../../references/rf2-reconstruction/r1-onepoint-fy-anchor-step24-route-20261130.md).
Ein dritter, zusammenhängender Mitschnitt trennt in Fy-Schritt 24 die
Druckschleife vom Anker. Die rekonstruierte Druck-Quad-Formel trifft alle
86.940 nativen Knotenkraftkomponenten nach der Druckphase bitgenau. Dabei
werden 210.000 Pa TGM-Prüfdruck zur äußeren Referenz von 101.325 Pa addiert;
der Leerlaufwert 251.325 Pa gehört noch zur Epoche vor der automatischen
Testpunktauswahl. Der Druckbeitrag hat im Mittel 8,66 N Knotennorm, maximal
22,87 N. Die stärkere Gegenkraft an einem geprüften Randknoten liegt bereits
vor der Druckschleife an. Der genaue Beitrag von Bulk- und Verbindungskräften
in diesem späteren Schritt bleibt offen. [Druckstufen-Beleg](../../references/rf2-reconstruction/r1d-fy24-native-pressure-parity-20261130.md).
Ein separater nativer Fy-Lauf erfüllte auch nach mehr als 723.000 Schritten
die 0,016410-N-Abschlussschwelle nicht; die letzten acht beobachteten
100-Schritt-Barrieren lagen darüber und enthielten eine starke Kraftspitze.
Das belegt für diesen Lauf keine dauerhafte Nichtkonvergenz.

Der spätere Voll-Cell-Mitschnitt des **ersten** Fy-Schritts hat die oben
genannte Restdifferenz der Bulk-Kraft aufgelöst. Die native erste polare
Normalensumme addiert die Sektoren in der Reihenfolge 0 bis 8. Nach dieser
Korrektur stimmen 33.000/33.000 Cell-Wörter ohne Zeiger am Ein- und Ausgang
des Bulk-Kerns sowie 86.940/86.940 Knotenkraftkomponenten nach Bulk und am
Kraftausgang bitgenau. Die früheren Nanonewton- und Rundungsdifferenzen
beschreiben damit den alten Implementierungsstand; für spätere Fy-Schritte
und den vollständigen Konvergenzverlauf ist weiterhin ein eigener Vergleich
nötig. [Voll-Cell-Vergleich](../../references/rf2-reconstruction/r1-fy-first-step-bulk-norm-order-20261130.md).

Der spätere Sport225-Einpunktvergleich schließt inzwischen den unabhängigen
Mx-Verlauf: Quellmodell und tTool konvergieren bei 30.000 Case2-Schritten
mit exakt gleichem Restfehler und allen 11.956 gespeicherten Knotenkräften.
Die aus eigenen Grund-/Mx-Endzuständen reduzierten zwei Matrixwerte
unterscheiden sich noch um 1,09e-17 bzw. -1,78e-18. Der erste eigenständige
volle 3D-Fy-Schritt stimmt anschließend bei allen Knoten bitgenau; dessen
weiterer Konvergenzverlauf bleibt offen.
[Case2-Abschluss](../../references/rf2-reconstruction/sport225-case2-source-success-and-matrix-20261204.md),
[Case3-Erstschritt](../../references/rf2-reconstruction/sport225-case3-source-firststep-parity-20261204.md).

Strenge bitweise Tests sind für **Software-Rekonstruktion** sinnvoll: Sie
lokalisieren falsche Eingangsepochen, Vorzeichen, Zustandsübergänge und
Rundungsreihenfolge. Physikalische Güte verlangt zusätzlich unabhängige
Kraft-/Momentmessungen über Last, Schlupf, Druck und Temperatur mit
Zeitverläufen und Unsicherheit. Im geprüften R1-Bestand liegen 19 eindeutige
tTool-Beobachtungen vor, aber keine unabhängigen Reifenprüfstandsdaten.

Belege: [Native Kraftvergleich](../../references/rf2-reconstruction/r1-native-admitted-force-comparison.json),
[Terrain-Bucket-Diagnose](../../references/rf2-reconstruction/collision-bucket-capture-plan.md),
[Dreieck-Kandidaten-Captureplan](../../references/rf2-reconstruction/late-triangle-candidate-capture-plan.md),
[Segmentkern-Vergleich](../../references/rf2-reconstruction/r1-native-accepted-leaves-comparison.json),
[Segmenterzeugung-Vergleich](../../references/rf2-reconstruction/r1-native-segment-producer-comparison.json),
[BVH-Vergleich](../../references/rf2-reconstruction/r1-native-full-bvh-comparison.json),
[Kontaktaufnahme-Vergleich](../../references/rf2-reconstruction/r1-native-triangle-admission-comparison.md),
[Kontaktlisten-Zuwachs](../../references/rf2-reconstruction/r1-contact-growth-and-persistence-gate.md),
[Fy-Checkpoints](../../references/rf2-reconstruction/r1-auto-frame128-summary.json),
[Nativer Fy-Mehrschrittvergleich](../../references/rf2-reconstruction/r1-native-fy-trajectory-parity.md),
[Fy-Randknoten-Diagnose](../../references/rf2-reconstruction/r1-fy-alternating-mode-diagnosis.md),
[Erste Fy-Integration](../../references/rf2-reconstruction/r1-fy-first-step-integration-precision-20261130.md),
[Fy-Ankergrenze](../../references/rf2-reconstruction/r1-fy-anchor-trig-seed-20261130.md),
[Native Fy-Ankerwinkel](../../references/rf2-reconstruction/r1-fy-native-anchor-angle-parity-20261130.md),
[CRT-korrigierte Fy-Trajektorie](../../references/rf2-reconstruction/r1-fy-native-crt-trajectory-20261130.md),
[Fy-Kraftphasen Schritt 24](../../references/rf2-reconstruction/r1-fy-stage24-same-entry-20261130.md),
[Native Fy-Barrieren](../../references/rf2-reconstruction/r1-qsa-fy-batch-progress-v3-findings.md),
[Dateninventur](../../references/rf2-reconstruction/r1-measurement-validation-inventory.md).
