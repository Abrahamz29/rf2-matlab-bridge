# Optional Patch Fast V2: residente Dynamikarrays

## Änderung

`tyres/reconstruction/qsa_fast_backend_v2.py` ist eine neue, optionale Unterklasse des bisherigen `FastQsaBackend`. Sie nutzt die unveränderten `rf2_qsa_fast`-Kerne und speichert deren `ctypes`-Arrays für Positionen, Geschwindigkeiten und Kräfte bis zum nächsten Schritt bzw. Kraft-Getter. Der Identitätsvergleich mit den unveränderlichen Zustands-Tupeln erkennt jeden extern ersetzten Zustand und packt ihn erneut. Nach jedem Schritt bleiben dieselben gewöhnlichen Tupel im Zustand und damit im Checkpoint; es gibt keinen nur intern fortgeschriebenen physikalischen Zustand.

Die Feedback-, Breiten-, Rotations-, Relaxations-, Adaptiv- und Getter-Reihenfolge blieb erhalten. Diese Version verändert keinen aktiven Solver oder vorhandenen Checkpoint. Eine Migration verlangt einen neuen, explizit mit V2-Quellhash und altem Parent-Manifest gebundenen Checkpoint.

## Verifikation

`tyres/tools/verify_patch_fast_v2.py` prüft die Quell- und Binärhashes des jeweiligen Checkpoint-Reports, lädt den Checkpoint mit seiner Provenienz, berechnet beide Backends unabhängig und vergleicht rekursiv **jedes** Feld des `PatchContactProgress`, darunter sämtliche 3D-Positionen, Geschwindigkeiten, Kräfte, Kontaktgrößen, 58.560 Tetra-Rotationen, Controller und adaptive History. Fließkommazahlen werden als acht Rohbytes verglichen.

| Start | Fortsetzung | Bitvergleich | Fast | V2 | Faktor |
|---|---:|---|---:|---:|---:|
| Case0/Test5 Batch Schritt 100 | +32 / +33 | exakt | 2,28 / 2,46 s | 1,54 / 1,54 s | 1,48 / 1,60 |
| Case0/Test5 Batch Schritt 100 | +100, 2 Getter | exakt | 7,39 s | 4,74 s | 1,56 |
| Case0/Test5 Fast Schritt 10100 | +32 / +33 | exakt | 2,29 / 2,48 s | 1,52 / 1,60 s | 1,51 / 1,55 |
| Case0/Test5 Fast Schritt 10100 | +100, 2 Getter | exakt | 7,56 s | 4,93 s | 1,53 |

Belege: `tyres/output/reconstruction/sport225-patch-fast-v2-test5-anchor100-compare-20261205.json` und `tyres/output/reconstruction/sport225-patch-fast-v2-test5-seg05-compare-20261205.json`. Die Zeitmessungen sind Einzelmessungen unter gleichzeitiger Kontaktserie; der Größenordnungsgewinn ist messbar, aber kein isolierter Produktionsbenchmark. Initialisierung (~0,7 s je Backend) ist aus den Tabellenzeiten ausgeschlossen. Die Gesamtserie und deren Checkpoints bleiben bis zur gesonderten Migration auf dem bisherigen Fast-Backend.

Root wiederholte unabhängig die späte Fortsetzung 10100→10200 einschließlich
beider Getter: alle Felder bitgleich, Laufzeit 7,24→4,67 s (Faktor 1,55).
Bericht: `sport225-patch-fast-v2-root-late100-review-20261205.json`.
