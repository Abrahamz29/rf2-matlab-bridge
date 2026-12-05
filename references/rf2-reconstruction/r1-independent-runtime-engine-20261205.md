# R1: unabhängige Echtzeitrechnung

Quellcode: `tyres/tools/runtime_r1_engine.py` und
`tyres/tools/runtime_r1_force_kernel.py`. Einmaliger Szenenaufbau nutzt
die R1-TGM und die erklärte flache Zwei-Dreieck-Szene des Captures
`tyres/output/reconstruction/r1-linked-ring-wear-20261205-run1`.
Der Aufbau bindet statische Terrain-/Materialdeskriptoren,
BVH-Topologie und Readerdefaults einmalig. Die Engine-Funktion
`advance(scene,state,prescribed_hub_motion,dt)` liest keine Capture-Datei
und kein natives Phasenergebnis.
Die neun Materialblöcke stammen aus dem ersten Force-**Enter**-Paket;
kein Force-Leave-Wert dient als Initialparameter.
Der erste Runtime-Header stammt als ausdrücklich deklarierter
Initial-Control-Template aus dem Capture; Ring, Kontaktpool, Thermalseiten,
Gas und leerer Cache werden aus TGM/Szenario überschrieben. Administrative
Pointer-Bindings und der Rotation-Repair-Zähler sind ebenfalls
Initialbedingungen, keine Reifenparameter.

Jeder Schritt berechnet aus dem fortgetragenen Zustand TGM-Lookup und
Ringvorbereitung, 504 Segmente, BVH-Kandidaten, Kontaktpersistenz,
Sektormassen/Wärme, Borstenkräfte mit Friktionscache und Abrieb,
Gasdruck sowie Ringkopplung und Frameintegration. Die Nabenbewegung ist
eine ausdrücklich vorgegebene Randbedingung. Die initiale TGM-Tabelle,
64 Logspeed-Koeffizienten und der rsqrtss-Helfer werden einmal beim
Szenenaufbau geladen. Das gezielte
`tyres/tools/check_runtime_r1_engine_no_step_io.py` sperrt danach vier
Python-Dateiöffnungswege und rechnet 16 Schritte ohne Öffnungsversuch.

Der getrennte Comparator
`tyres/tools/compare_r1_independent_engine.py` liefert
`tyres/output/reconstruction/r1-independent-engine-native4-source16-20261205-run1-v4.json`:
Für die ersten vier Schritte verwendet er die tatsächlich vorgegebenen
Nabenposen des Native-Captures und vergleicht nur hinterher. Kräfte und
Momente, aktive Kontakte, Cache, beide Thermalseiten, vier Gaswerte und
alle Ringzustandsfelder stimmen in jedem Schritt bitweise. Der Pool
trifft sämtliche gültigen Bytes; uninitialisierte `+0x100`-Logslots
werden nur bis zu ihrem ersten Quell-Write maskiert. Anschließend
berechnet dieselbe Engine weitere zwölf Schritte ohne fünftes
Native-Paket mit einer definierten geradlinig rotierenden Nabe.

Der gezielte 16-Schritt-Recorder
`tyres/tools/capture_r1_linked_16.py` hat einen unabhängigen Lauf bei
50 mm Deflection, 20 m/s und 50 % Slip aufgezeichnet:
`tyres/output/reconstruction/r1-linked-runtime16-20261205-run2`.
Der Comparator
`tyres/tools/compare_r1_independent_engine_native16.py` rechnet mit
den 16 vorgegebenen Nabenposen durch. Kräfte/Momente, gültige Poolbytes,
aktive Kontakte, Cache, beide Thermalseiten, Gas und Ring stimmen in
jedem Schritt bitweise. Der Bericht ist
`tyres/output/reconstruction/r1-independent-engine-native16-20261205-run2-v3.json`.
95 native Reads des lokalen Removal-Slots wurden beobachtet. Sein
Eingangswert ist in Schritt 2 sogar 32762, während der Quelllauf ohne
vorherigen Force-Aufruf-Scratch 16/16 exakt bleibt. Die Engine startet
den call-lokalen Scratch deshalb mit null; ein zwischen Aufrufen
fortgetragenes j1 wurde nicht als native Semantik übernommen. Eine
Kandidatenvektor-Reallokation nach der anfänglichen Kapazität 42 wird
rein administrativ vergrößert; diese Pointergröße ist keine physikalische
Reifeneigenschaft. Größere Geländeformen, andere Reifen und längere
Abriebverläufe benötigen weitere Validierung.
