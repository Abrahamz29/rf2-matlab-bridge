# C-Rechenkern für den MATLAB-Reifenprüfstand

Der erste gemeinsame Build liefert `rf2_native_core.dll` und optional
`rf2NativeCore.mexw64`. Er enthält den residenten QSA-Patch-Solver, die
Struktur- und Patch-Auswertung, den modernen TGM-Codec, die Runtime52-Aufbereitung
sowie die geprüften Rechenkerne für Ring, Gas und vorbereitete Borsten.

`tyreBuild` und `tyreTest` erfordern noch die vollständige TGM-Initialisierung,
die Steuerung der Struktur- und Kontaktlastfälle, ein endlich erzeugtes
Mehrpunktgitter und den gekoppelten Fahrprüfstand. Die einzelnen Rechenkerne
verwenden die vorhandenen Python-Ergebnisse und rFactor-Aufnahmen als
Vergleichsdaten. Die erhaltenen Sport225- und R1-Läufe belegen jeweils
verschiedene Teilstrecken.

## Bauen und in MATLAB aufrufen

Der Build verwendet Windows x64, MinGW-w64 und strikte Gleitkommaoptionen.
Das Manifest enthält die SHA-256-Werte der Quellen, Compiler und Artefakte.

```powershell
python -B tyres/tools/build_rf2_native_core.py --compiler 'C:/Program Files/GNU Octave/Octave-10.1.0/mingw64/bin/gcc.exe' --out tyres/output/native-core --matlab-root 'C:/Program Files/MATLAB/R2025b'
```

```matlab
setup_rf2_matlab;
addpath('tyres/output/native-core');
file = fopen('tyres/cache/tgm/BFGoodrich_g-ForceR1_205-50-R15x7__df045992c91e.tgm', 'r');
bytes = fread(file, [1, inf], '*uint8');
fclose(file);
prepared = rf2NativeCore('prepareLookup', bytes);
point = [210000; 348.15; 20400];
result = rf2NativeCore('queryLookup', prepared.runtime52, prepared.axes, point);
```

`queryLookup` nimmt auch mehrere Spalten für Druck in Pa, Temperatur in K
und Winkelgeschwindigkeit² in rad²/s² entgegen. Die Abfragen müssen im
gespeicherten Gitter liegen. `prepareLookup` akzeptiert endliche LookupV2-Daten
mit expliziten Profil- und Skalierungsparametern. Die Rohdatenbefehle
`decodeTgmPayload` und `encodeTgmPayload` arbeiten auf uint8-Zeilen und
erhalten auch diagnostische Daten. `encodeTgmPayload` gibt die neuen TGM-Bytes
zurück. Die Gitterwerte und die Konstruktion stammen aus der übergebenen
TGM-Vorlage.

| MATLAB-Befehl | Eingaben und Ausgabe |
|---|---|
| `reduceStructure` | Masse in kg, 6×5 Ringbeobachtungen in der Reihenfolge Grundzustand, Fx, Mx, Fy, My. Gibt Compliance, Inverse und zwölf Lookup-Werte aus. |
| `fitVolume` | 2×10 Paare aus Kontaktlast in N und Volumen in m³. Gibt vier Koeffizienten und den Fallback-Status aus. |
| `reducePatchCase` | Profil 2×N in m, Umfangssektionszahl, Rohdaten 4×13×N×10, erster und letzter Header 16×2, Last-/Volumenpaare 2×10 und Eindrückstufe in m. Gibt PatchR und PatchD aus. |
| `reducePatchD` | Vorbereitete 2×13×10×N Werte und Eindrückstufe in m. Gibt die 13×12×N D-Werte als `single` aus. |

Die Patch-Schnittstelle erwartet das ursprüngliche TGM-Außenprofil für
die Lastdichte. Kontaktkoordinaten der zehn konvergierten Tests beziehen
sich auf das aufgepumpte Strukturprofil.

## Gemessene Prüfung

- **QSA.** 500 Schritte aus dem Sport225-Checkpoint liefern bitgleiche
  Positionen, Geschwindigkeiten, Kräfte, Kontakte, Rotationswerte und
  Reglerzustände. Beim vorhandenen Python-Blockaufruf gegenüber dem residenten
  C-Lauf wurden 3,243 s gegenüber 1,801 s gemessen. Die Zeiten schließen
  die Vorbereitung aus. Im direkten C-Vergleich kostet die Kraftrechnung
  weiterhin annähernd gleich viel.
- **Patch-Auswertung.** Die 11 gespeicherten Fälle der Sport225-Reihe liefern
  84.260 bitgleiche R/D-Werte. Die kombinierte C-Funktion bereitet die
  Lastdichten selbst aus den gespeicherten Zustandsdaten auf.
- **MATLAB und TGM.** Der vorhandene R1-Reifen mit 594.376 Bytes durchläuft
  den TGM-Rundgang bytegleich. Die 60×52 Runtime-Werte treffen den
  Quellenvergleich und 52 interpolierte Werte treffen die erfasste
  rFactor-Abfrage bitgleich. MATLAB R2025b führt die C-Funktionen über den
  MEX-Adapter aus.
- **Echtzeit.** Ring-, Gas- und Borstenvergleiche einschließlich der
  Gleitübergänge sind in [den Nachweisen der C-Rechenkerne](rf2_runtime_c_primitives.md)
  festgehalten.

Mit `verify_rf2_native_reduction.py --dll <DLL> --matlab-fixture <neue Datei>`
lassen sich der C-Vergleich und die Eingaben für
`rf2NativeCoreReductionSmoke` erzeugen. `rf2NativeCoreLookupSmoke` nimmt die
R1-TGM, das vorhandene `r1-runtime52.json` und
`r1-native-runtime52-all-eight-corners-20261122.json` entgegen.
Die Prüfungen verwenden die bereits lokal vorhandenen Referenzartefakte.
