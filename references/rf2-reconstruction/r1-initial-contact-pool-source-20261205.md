# R1: Kontaktpool vor der ersten Laufzeitkollision

Quelle: R1-TGM SHA `df045992c91ef8b4a930b77081d1c87b0a857bf767910ddc573de2ada73655e1`
und derselbe tTool-Lauf `tyres/output/reconstruction/r1-linked-ring-wear-20261205-run1`.
Quellproducer: `tyres/tools/replay_r1_initial_contact_pool.py`;
Ergebnis: `tyres/output/reconstruction/r1-initial-contact-pool-source-20261205-run1-v4.json`.

Aus TGM-Thermalmaterialien, 298,15 K und den Constructor-Writes entsteht
ein Pool von 72 Umfangszellen × 7 Borstenmaterialien × 0x108 Bytes.
Thermaltimer sind vor der ersten Laufzeitkollision bei allen 504 inneren
Zellen `0.005333333333333333` s. Anker-/Historienwerte tragen den beobachteten
Sentinel, Kontaktindex −1, Cacheindex 0, Normalrichtung (0,1,0),
Kontakt-/Ebenentiefe −FLT_MAX, Verschleißgrip 1. Alle beschriebenen
129024 Bytes (504×0x100) stimmen mit dem nativen ersten CollisionEntry
bitweise überein.

Die letzten acht Bytes je Record (`+0x100`) sind vom Konstruktor
uninitialisierte Heapdaten und ändern sich je Allokation. Der Producer
verwendet 0 als neutralen Standard; eine optionale Overlay-Funktion kann
diese 4032 Bytes nur für einen vollständigen Byteoracle-Vergleich einsetzen.
Mit neutralem Standard liefert die erste Kollision 129024/133056 und die
erste Kraftphase 129344/133056 identische Poolbytes. Kraft und Moment
bleiben jeweils bitweise exakt, ebenso aktive Liste und Friktionscache.
Die Kraftphase überschreibt die Logslots von 40 Records;
die übrigen 464 behalten zunächst den neutralen Wert.

Eine zweite Prüfung speist den neutralen Quellpool und einen aus TGM +
Szenario erzeugten Ringanfangszustand direkt in den vierstufigen
`compose_r1_linked_single_source_loop.py --neutral-initial-pool` ein.
Ergebnis: `tyres/output/reconstruction/r1-linked-single-source-neutral-init-20261205-run1.json`.
Die beiden äußeren Thermallagen werden im selben Quellenproducer aus TGM
erzeugt und treffen jeweils 6912/6912 native Bytes. Der aktualisierte
Vier-Schritt-Bericht mit diesen als Source-Anfangszustand übergebenen
Seiten ist
`tyres/output/reconstruction/r1-linked-single-source-neutral-init-20261205-run1-v4.json`.
Der Vergleich maskiert `+0x100` nur bei Records, deren Logslot noch nie
geschrieben wurde. Nach Kraftschritt 1/2/3/4 sind 40/44/48/49 Logslots
quellgeschrieben; die jeweils gültigen 129344/129376/129408/129416
Poolbytes stimmen vollständig. Kräfte und Momente, aktive Listen,
Friktionscache, alle vier Gaszustände sowie 56 Coupling- und 41 Frame-Skalare
pro Schritt bleiben exakt. Für diese vier Schritte ist der uninitialisierte
Logslot damit nicht erforderlich. Seine mögliche spätere Rolle bei längeren
Trajektorien bleibt offen.

Der leere Anfangs-Friktionscache wird mit einer ausdrücklich gewählten
Kapazität 4 als 384 Nullbytes, Identitätspermutation (0,1,2,3) und
Aktivzahl 0 aufgebaut. Diese Werte stimmen mit dem Capture überein;
die Kapazität ist eine Implementierungswahl und kein TGM-Parameter.
Die Source-Cache-Allokation und Permutation werden in allen vier Schritten
direkt weitergegeben und bleiben exakt.
