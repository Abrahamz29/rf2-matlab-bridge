# R1: Laststufen und verlängertes Messfenster

2026-11-22. Die zweite CSV enthält die sechs alten Baselinezeilen und sechs
neue Fälle. Das Auswertungsskript prüft den alten Prefix gegen die gehashte
Baseline, dann die neuen Zeilen gegen die Fallreihenfolge und Lastziele des
Manifests. CSV-Testindices bleiben als Rohstrings erhalten.

Unveränderte Bedingungen: 210000 Pa, 348.15 K, null Geschwindigkeit/Sturz,
Reinitialize=1, Wear=0. Standardfenster Schritte 7200–13200; verlängertes
Fenster 20400–26400. Letzteres verschiebt bei gleicher Fensterbreite den
Beobachtungszeitraum nach hinten. Kein Zeitverlauf liegt vor.

| Soll [N] | Fz Standard [N] | Fz verlängert [N] | Deflection Standard [m] | Deflection verlängert [m] |
|---:|---:|---:|---:|---:|
| 1000 | 999.3475817364 | 1000.0957245459 | 0.0021596834 | 0.0021548108 |
| 3725 | 3724.9910498250 | 3725.0000049992 | 0.0101218313 | 0.0101244314 |
| 6000 | 6000.0467388768 | 5999.9999816697 | 0.0148468975 | 0.0148543936 |

Die längeren Fenster liefern hier kleinere absolute Ziellastfehler. Die
Deflection verändert sich um −4.8726, +2.6001 beziehungsweise +7.4961 µm.
Dies ist ein empirischer Vergleich zweier Beobachtungsfenster, kein Nachweis
vollständiger Konvergenz oder einer rekonstruierten Lastregelung.

Rohindices der neuen Fälle: `0.7726687370`, `1.8863300700`,
`2.7726687369`, `3.8863300700`, `4.7726687369`, `5.8863300700`.
Sie unterscheiden sich mit der Fensterwahl und werden nicht gerundet.

Reproduktion:

```powershell
python -B tyres/tools/analyze_rf2_load_settling.py tyres/output/reconstruction/r1_load_settling_20261122/CustomRealtimeTable.csv tyres/output/reconstruction/r1_baseline_20261122/CustomRealtimeTable.csv tyres/scenarios/ttool/reconstruction/r1_load_settling.manifest.json --out references/rf2-reconstruction/r1_load_settling_20261122.provenance.json
```

Das portable JSON enthält Hashes aller drei Eingaben, Prefixprüfungen,
Fenstergrenzen, rohe Indices, Kräfte, Deflections und Fehler. Die technischen
Einschränkungen der ersten Baseline (QSA-Kanäle, Temperaturkanal, CSV-vs-UI)
gelten weiterhin. Rohdaten bleiben lokal im Output-Verzeichnis.
