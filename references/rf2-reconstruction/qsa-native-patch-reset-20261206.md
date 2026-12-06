# Native Materialvorbereitung für den regulären Patch-Solver

Messung vom 6. Dezember 2026 mit der C-Bibliothek aus `3e3534b`. Im vollständigen regulären Sport225-Lauf entfielen 17,14 der 34,37 Sekunden Patch-Vorbereitung auf die drei Fälle, die erstmals Materialdaten für eine Temperatur aufbauten. Der in `54dc507` enthaltene Pfad übernimmt dafür den bereits im Strukturbericht gebundenen nativen Konstruktor. Er setzt für jeden Patch-Test Druck, Drehzahl, Ebene, vorgeschriebene Kraft und Reglerzustand aus dessen eigenen Einstellungen.

| Quelle | Profilknoten × Sektoren × Lagen | Fall / Test, nullbasiert | Bisheriger Kaltaufbau | Nativer Kaltaufbau |
|---|---:|---|---:|---:|
| Sport225 | 49 × 122 × 2 | NFX / 3 | 4,840 s | 0,546 s |
| R1 | 69 × 210 × 2 | NFZ / 2 | 12,048 s | 1,515 s |

Die Zeiten sind je eine gepaarte Einzelmessung der Materialvorbereitung. Beim Sport225 stammten die äußeren Profile aus dem regulären 40-Test-Strukturbericht. Beim R1 wurde das vorliegende äußere Profil des passenden Einpunkt-Lookups für den isolierten Test verwendet. Beide Pfade erzeugten dieselben vorbereiteten Daten und byteidentische sechs native Materialpuffer. Nach 100 regulären C-Schritten stimmten Positionen, Geschwindigkeiten, Kräfte, Zellrotationen und Kontaktlasten bitweise überein. [Sport225-Rohdaten](../../tyres/output/patch-native-reset-d64cbf7/ab-sport-7-3.json) · [R1-Rohdaten](../../tyres/output/patch-native-reset-d64cbf7/ab-r1-9-2.json) · [Lokaler Reproducer](../../tyres/output/patch-native-reset-d64cbf7/bounded_ab.py)

Der konvergierte Sport225-Fall MID / 1 benötigte direkt 13.000 Schritte und 258 Getter-Aufrufe. Nach einem echten V6-Teilzustand bei 12.950 Schritten benötigte der Wiederanlauf weitere 50 Schritte. Gegen den ursprünglich veröffentlichten Lauf waren die Kontrollbytes, die Beobachtungen und nach Berücksichtigung des geänderten Herkunftshashes alle entpackten Zustandsbytes gleich. Der neue Direktlauf, der geteilte Lauf und ein zusätzlicher Abschluss mit den aktiven Python-Quellen lieferten dasselbe komprimierte V6 und dasselbe Manifest mit SHA-256 `045bb19a5eed03b0bc6ba5b01f8ac1f39f051d295cc4938cd21bdc4a5a2c7013`. [Direkt- und Splitprüfung](../../tyres/output/patch-native-reset-d64cbf7/frozen-v6/checked.json) · [Abschluss mit aktiven Quellen](../../tyres/output/patch-native-reset-d64cbf7/active-resumed-50.json)

Ein separater Prototyp untersuchte die warme Positionswahl im Sport225-Fall MID / 6. In zehn gepaarten Wiederholungen betrug der Median 86,60 ms beim bisherigen Verfahren und 14,43 ms bei Wiederverwendung unveränderlicher geprüfter Koordinaten mit jeweils einer neuen Terminalprüfung. Die vollständigen Startpositionen und alle vier Positionshashes waren gleich. Diese Messung umfasst die Koordinatenverarbeitung eines Folgetests. Die Wirkung auf einen vollständigen Aufbau ist offen. [Lokale Rohzeiten](../../tyres/output/patch-native-reset-d64cbf7/warm_selection_ab.json)

Die Produktionsvorbereitung verwendet die Koordinaten und ihre Binary64-Hashes
weiter, solange der geprüfte Endzustand im Workspace vorliegt. In einem
anschließenden Vergleich sank die vollständige Vorbereitung von MID / 6
von 122,81 auf 38,38 ms. Beim R1 mit 28.980 Netzknoten sank allein die
Positionswahl von 175,43 auf 38,31 ms. Startkoordinaten und Hashes blieben
gleich. Ein Folgepunkt lieferte nach 100 C-Schritten mit Koordinaten aus
dem laufenden Prozess oder nach erneutem Einlesen dieselben Zustandsbytes.
Die V6-Leseprüfung lehnte manipulierte Berichte, Manifeste, Kontrollbytes
und komprimierte Zustandsdaten weiterhin ab.
[Gepaarte Zeiten](../../tyres/output/patch-warm-4563c6f/coordinates-ab.json) ·
[V6-Prüfungen](../../tyres/output/patch-warm-4563c6f/v6-checks.json)
