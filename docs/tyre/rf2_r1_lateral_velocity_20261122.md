# R1: erster lateraler Geschwindigkeitsvergleich

2026-11-22. Sieben neue tTool-Fälle bei LongVel=20 m/s, LatVel=−3..+3 m/s,
Load-Ziel 3725 N, PressurePa=210000, TemperatureK=348.15, Camber=0,
FreeRolling=1, Wear=0 und Reinitialize=1. Fenster: Schritte 20400–26400,
SampleRate=2400, TimeMult=100. Kein Fahrzeug-/Streckenlauf.

Die CSV enthält zwölf alte Zeilen und sieben neue Zeilen. Der Analyzer hat
alle zwölf Prefixzeilen gegen die gehashte Last-/Fensterreihe verglichen,
anschließend Ordinals, Längs-/Quergeschwindigkeiten und Sollast gegen das
Manifest geprüft. Originalexport und lokale Kopie sind nach Laufende
hashidentisch: `2201beb7d0c9cf3cb441261603c8752a7a204d28ee4fdca640f3dbebab3f18f5`.

## Tatsächliche Exportwerte

| LatVel [m/s] | Slip Angle [°] | Slip Ratio [%] | Fz [N] | Fy [N] | Mz [Nm] | Sliding Power [W] |
|---:|---:|---:|---:|---:|---:|---:|
| −3 | −8.53077 | 4.01334 | 3717.8938 | 3069.5393 | 14.2415 | 5223.2281 |
| −2 | −5.71059 | 2.98004 | 3730.9625 | 2659.9255 | 29.4290 | 1892.0327 |
| −1 | −2.86241 | 1.67956 | 3724.9473 | 2199.5199 | 29.3294 | 103.5032 |
| 0 | 0 | 1.27251 | 3725.1483 | 3.0485 | −0.0094 | 0 |
| 1 | 2.86241 | 1.68230 | 3724.9623 | −2189.0881 | −29.1882 | 105.1770 |
| 2 | 5.71059 | 2.96336 | 3734.3396 | −2660.4988 | −29.1515 | 1871.2966 |
| 3 | 8.53077 | 4.03382 | 3713.3108 | −3058.5305 | −13.5894 | 5218.9909 |

**3725 N ist ein Zielwert, keine nachgewiesen konstante Last.** Die
CSV-Ziellastfehler reichen von −11.6892 bis +9.3396 N. Der ausführende Agent
beobachtete nach Laufende instantan ungefähr 4841 N bei LatVel=3, deutlich
abweichend vom letzten CSV-Wert 3713.31 N. Ohne Zeitreihe darf dies weder
als eingeschwungener Zustand noch als gleichbleibende Last interpretiert werden.

FreeRolling führt ebenfalls nicht zu einem exportierten Slip Ratio von null.
Schon bei LatVel=0 stehen 1.27251 % im Export. Die hier gemessenen Kurven sind
daher kein belegter reiner Querschlupfversuch mit verschwindendem Längsschlupf.

## Symmetrie als Gegenprobe

Für hypothetisch ungerades Fy/Mz wird `Wert(+v)+Wert(−v)` ausgewertet.
Normierung: größter Betrag der beiden Werte; kein Fit und keine
Symmetrie-Erzwingung. Fy-Restfehler für |LatVel|=1/2/3 sind
10.4319/−0.5733/11.0089 N beziehungsweise 0.4743/0.02155/0.35865 %.
Mz-Restfehler sind 0.14127/0.27752/0.65211 Nm, relativ bis 4.5789 %.
Nullwinkel-Fy=3.0485 N bleibt als eigener Beobachtungswert erhalten.

Fz, Fx und Rollwiderstandsmoment werden zusätzlich auf hypothetisch gerades
Verhalten geprüft. Relative Abweichungen sehr kleiner Momente sind allein
nicht aussagekräftig; das JSON enthält deshalb stets absolute Reste.

## Wärme-/Zustandskanäle und Grenzen

CSV meldet weiterhin Temperature=75 °C, RealRoad=27 °C, Weather Ambient=25 °C
und Weather Track=−273.15 °C. Air Cavity/Carcass Temp bleiben unbefüllte
QSA-Nullkanäle. Thermodynamics=1, Wear=0. Dennoch wird bei Seitenschlupf eine
positive Bristle Abrasion Rate exportiert; daraus folgt keine nachgewiesene
akkumulierte Verschleißänderung. WLF- und Heat-History-Werte werden unverändert
gesichert, ohne unbekannte interne Skalierungen umzudeuten.

Die steigende Sliding Power bis etwa 5.22 kW ist ein beobachteter Diagnosekanal,
keine selbstständig validierte Wärmebilanz. Es gibt keine Konvergenzbehauptung.

## Reproduktion

```powershell
python -B tyres/tools/analyze_rf2_lateral_velocity.py tyres/output/reconstruction/r1_lateral_velocity_20261122/CustomRealtimeTable.csv tyres/output/reconstruction/r1_load_settling_20261122/CustomRealtimeTable.csv tyres/scenarios/ttool/reconstruction/r1_lateral_velocity.manifest.json --out references/rf2-reconstruction/r1_lateral_velocity_20261122.provenance.json
```

Das portable JSON enthält Quellenhashes, Prefixprüfungen, genaue Rohindices,
alle Kräfte/Momente, Schlupf, Deflection, Rotation, tatsächliche Fz-Normierung,
Temperatur-/Leistungs-/Abrasion-/WLF-Kanäle und Symmetriereste.
Gezielter Test prüft Prefixzuordnung, Rohindex-Erhalt, Symmetriearithmetik,
Leistungskanal und Ablehnung falscher Geschwindigkeiten/Prefixzeilen.
