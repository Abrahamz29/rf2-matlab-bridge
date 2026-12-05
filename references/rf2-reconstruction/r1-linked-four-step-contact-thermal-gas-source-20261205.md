# R1: vier gekoppelte Quellschritte mit Wärme, Gas und Ringbewegung

Geprüft am 05.12.2026 gegen denselben nativen tTool-Lauf
`tyres/output/reconstruction/r1-linked-ring-wear-20261205-run1`.
Der Lauf verwendet die unveränderte R1-TGM bei 20 m/s, 50 % Schlupf und
50 mm Einfederung. Das Manifest bindet Binärdatei, TGM, Runtime und Thread.

`compose_r1_linked_single_source_loop.py` führt in jedem Schritt die eigene
Ringvorbereitung, Segmentproduktion, BVH-Aktualisierung, Kandidatensuche,
Kontaktpersistenz, Sektorthermik, Borstenkräfte, Gasfortschreibung, Ringkopplung
und Bewegungsintegration aus. Seine tatsächlich erzeugten Kräfte und Momente
treiben die Ringbewegung; dieser Ringzustand wird zum Eingang des nächsten
Schritts. Kontaktpool, aktive Liste, Thermalseiten, Gaszustand und
Friktionscache werden ebenfalls direkt weitergegeben.

Der Modus `--neutral-initial-pool` baut den Anfangspool und die Thermalseiten
aus TGM-Materialien auf. Masse, Trägheit, sechs Ringdämpfer und Ringanfangszustand
kommen aus TGM und erklärter Prüfstandsszene. Die Phase der periodischen
Rotationsreparatur ist ein gesondert deklarierter Anfangszustand. Der leere
Friktionscache beginnt mit Kapazität vier, Nullbytes und Identitätspermutation.
Nach den acht Konstruktor-Sektoraufrufen beträgt jeder innere Thermaltimer
0,005333333333333333 s.

Der Quellpool enthält neutrale Nullen in den acht vom nativen Konstruktor
uninitialisierten Logbytes jedes Records. Der Vergleich maskiert diese
Bytes nur, solange der Quellalgorithmus diesen Slot noch nicht geschrieben
hat. Nach den vier Kraftphasen sind 40/44/48/49 Logslots geschrieben; alle
jeweils gültigen 129344/129376/129408/129416 Poolbytes stimmen vollständig.
Kräfte und Momente haben in jedem Schritt Fehler null. Aktive Listen,
Cacheallokation und Cachepermutation sind exakt, ebenso vier Gasfelder,
46 physische Prefix-Skalare, 56 beobachtete Kopplungs- und 41 Frame-Skalare
pro Schritt. Der Anfangspool trifft alle 129024 definierten Bytes, der
Ringanfangszustand alle 35 Skalare und jede Thermalseite alle 6912 Bytes.

Positiver Abrieb entsteht in Schritt 3 an acht Zellen und in Schritt 4 an
33 Zellen. Die Source-Dicken werden weitergetragen. Die Sektoren berechnen
aus der entfernten Tiefe auch entfernte Masse, erste Massenmomente und
diagonale Trägheitsbeiträge. Sämtliche dafür benötigten Materialkonstanten
und die thermischen Bulk-Massengewichte sind inzwischen aus der TGM erzeugt.

Der weitergetragene Runtime-Header erhält eigene Patch-/Feder-Feedbackwerte
bei `f88` und `12d8..12f0`, Gaszustand, Sektorwärme, Ringzustand und
Cachezähler. Die Kollision schreibt die eigene aktive Anzahl und das Ende
ihres Kandidatenvektors als `Start + letzte Kandidatenzahl * 64`.
Die einmalige Adressbindung dieses Vergleichsvektors ist keine Reifenmodellgröße.
Isolierte Collision-/Sektorgrenzen treffen alle 5128 Headerbytes. Im gesamten
weitergetragenen Header bleiben derzeit nicht konsumierte, unzugeordnete
Bytes ohne Quell-Write. Ihre Rolle ist nicht belegt; vollständige
Headerparität wird deshalb nicht behauptet.

Aktueller integrierter Bericht einschließlich der aus TGM erzeugten
Materialgewichte und Massenkonstanten:
`tyres/output/reconstruction/r1-linked-single-source-neutral-material-20261205-run1.json`.
Die einzelnen API-Prüfungen und der Defaultmodus mit anfänglicher
Byteoracle-Allokation bleiben separat erhalten. Die Quellinitialisierung
steht zusätzlich in `r1-initial-contact-pool-source-20261205.md`.

Erklärte Szenario-/Setup-Eingaben bleiben ebene Geländedreiecke und deren
Material/RGBA, Anfangs-BVH-Topologie und Indexabbildungen, einige vorbereitete
statische Readerdaten, erste Runtime-Controls sowie die vorgeschriebene
Nabentrajektorie und äußere Beschleunigung. Die Vier-Schritt-Komposition
enthält noch Orakelleser und beweist keine beliebig lange, allein aus der
TGM startende Simulation. Ein von Capture-Dateien unabhängiger Rechenkern
ist der nächste Integrationsschritt. Andere Geländeformen und längere
wearbedingte Transienten sind noch nicht entsprechend geprüft.

Quellen sind die lokale TGM, erhaltene native Pakete und die lokalen
Rekonstruktionsmodule. Keine neue externe Quelle wurde verwendet.
