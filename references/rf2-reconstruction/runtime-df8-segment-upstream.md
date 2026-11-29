# df8-Segmentproducer vor aab010

Statische Nachprüfung29.11.2026; keine Live-Anbindung. Quellen: vorhandene `tyres/output/reconstruction/modmode-runtime/0x14098f150.c/.asm`, `0x1409ae430.c/.asm`, `0x140ab3790.c/.asm` und `aab010-segment-provenance.md`.

## Hauptbefund

Die sechs doubles je df8-Segment werden nicht nur bei der TGM-Initialisierung angelegt. **98f150 erneuert sämtliche72×7 Segmentpaare vor Terrainabfrage/Broadphase.** Das ist der konkrete Producer für spätere aab010-Eingaben. Die sieben Profilgruppen kommen aus Runtime52-Positionen/Richtungen: je vier float32 bei Runtime1080+16*j, j=0..6. `e00` remappt Quellsample→Segmentindex; `e08` remappt Segmentindex→Kontaktpool. Diese beiden Abbildungen nicht austauschen.

## Formeln aus erhaltenem Caller

Sei Profil `(x,r,nx,nr)` aus diesen vier float32-Werten, bei der Berechnung nach double konvertiert. Native zusätzliche Eingaben sind `d=Runtime710` und der fünfte98f150-Parameter `u`. Startprofil:

`xs=x-nx*d; rs=r-nr*d`

Endprofil:

`scale=(u*u)*1e-7+1.033; xe=x*scale; re=r*scale`

Der Frame wird vorab über `0b1560(local,Runtime+e10)` kopiert und mit `ab3790(local,param3-param2)` vorhergesagt. Für seinen Mittelpunkt C und Basisvektoren A/B/Cbasis, und den Winkelvektor V(theta) aus den zwei radialen Basisvektoren, gilt algebraisch:

`start=(center + xs*A) + rs*V(theta)`

`end=(center + xe*A) + re*V(theta)`

Dies ist die kompakte mathematische Form. Die C-Ausgabe zeigt einzelne Komponenten mit unterschiedlicher Additionsschreibweise; für Bitparität muss die Instruktionsreihenfolge je Komponente erhalten bleiben. Insbesondere nicht zu einer generischen Matrixmultiplikation mit frei reassozierter Summe zusammenziehen. Start und Ende unterscheiden sich nicht nur um Laufstreifendicke; die native Randverlängerung des Endprofils ist explizit.

Pro Winkel laufen sieben Profile; der Sampleindex ist `7*angleIndex+j`. Zieladresse `df8+48*uint16(e00+2*sampleIndex)`. Die native Schleife läuft72mal; stores schreiben startXYZ bei0/8/10hex und endXYZ bei18/20/28hex. Danach folgt die AABB-Aktualisierung aab9d0 (CALL99078c), vor aaac90-Broadphase (CALL9908bf) und später aab010.

## Genaue statische Anker

Alle Zahlen preferred VA; RVA ist VA−140000000hex:

- 98f47f..98f48d: Adresse Runtimee10 und Kopierhelper0b1560.
- 98f493..98f4a1: param3−param2 und Aufrufab3790.
- 98f4a6..98f4bd: fünfter Parameter vom Stack, Quadrat, Multiplikation, Addition des Endskalierungsfaktors.
- 98f4c6..98f4ea: erstes Profil1080/1088, Runtime710, float→double, native Subtraktion.
- C-Block ab erstem `ushort(e00+(uVar11-2)*2)`: sieben unrollte Segmentstores, `uVar11+=7`, Schleife72.
- 9ae430: CALL9af3ba→aac290 initialisiert Containerde8; danach ebenfalls sieben Profilwerte×72Winkel. Initialstart zieht `local_1b88` entlang Profilnormalen ab, Initialende bleibt das ursprüngliche Profil. Diese Initialsegmente sind **kein Ersatz für die pro Schritt aktualisierten98f150-Segmente**.

## Noch fehlende bzw. separat zuzulassende Eingaben

1. Die aktuelle Runtime52-Profilabfrage desselben Schritts und deren float32-Werte; TGM-Rohknoten allein reichen nicht. Der vorhandene Source-Tabellenaufbau/Interpolator kann dies liefern, muss aber richtigen P/T/omega²-Zeitpunkt verwenden.
2. Identität und Bedeutung des fünften98f150-Parameters u aus Caller/ABI, sowie Ursprung/Einheit von Runtime710. Diese Notiz benennt beide absichtlich nicht als Geschwindigkeit oder TreadDepth ohne weiteren Beleg.
3. Native Kopiersemantik0b1560 und vorhergesagter Frame aus ab3790 inklusive tatsächlicher Zeitargumente. ab3790 ist lokal exportiert; aktuell erfasster Ringframe darf nicht ungeprüft statt des lokalen prädizierten Frames eingesetzt werden.
4. Exakte72 Winkelwerte/Trig-Reihenfolge und die Komponentenreihenfolge der Transformation. Initiale Sin/Cos-Tabellen sind im Projekt bereits untersucht; die konkrete Verwendung hier muss gegen die Assembly verbunden werden.
5. e00-Permutation, df8-Grenzen und AABB-Baumrebuild: aac290 liegt nicht als benannter C-/ASM-Export im geprüften Ordner vor. Bereits erfasste Mapdaten sind vorbereitete Eingaben, keine source-generierte Permutation. aab9d0 bestimmt den aktualisierten Bounding-Baum, nicht die oben geschriebenen Segmentkoordinaten.

Damit ist ein enger nächster Offline-Baustein vorbereitet: aus explizit zugelassenem Profil, prädiziertem Frame, u,d und e00 die504 Segmentpaare erzeugen und gegen dieselbe Invocation vergleichen. Die direkte Source→aab010-Gesamtkette ist damit noch nicht geschlossen; vor allem Frame-/Argument-/Permutationsevidenz nicht durch Fits ersetzen. Keine vorhandenen Kontakt-Recorderdateien wurden geändert.
