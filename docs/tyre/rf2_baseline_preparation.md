# Belastete tTool-Referenzversuche vorbereiten

Stand: 2026-11-22. Befunde aus den lokalen offiziellen ODS-Dateien,
nicht aus einem neuen Solverlauf. Quellenidentität siehe
`references/rf2-reconstruction/ttool_local_templates.md`.

## Tatsächlich exportierte Eingaben

Realtime V0.20 exportiert in `[CustomRealtimeTest]`:
`Camber`, `Deflection`, `FirstStep`, `FreeRolling`, `LastStep`, `LatVel`,
`Load`, `LongVel`, `NominalRadius`, `PressurePa`, `RealRoadGroove`,
`RealRoadMarbles`, `RealRoadTemperatureK`, `RealRoadWaterDepth`,
`Reinitialize`, `RotAngular`, `SampleRate`, `Screenshot`, `SlipAngle`,
`SlipRatio`, `TemperatureK`, `TerrainDryFriction`, `TerrainMacroRoughness`,
`TerrainMicroRoughness`, `TimeMult`, `Wear`, `WeatherAmbientTemperatureK`,
`WeatherTrackTemperatureK`.

Dies ist die beobachtete Schlüsselliste der exportierten Blöcke, keine
vollständige Liste aller vom Programm unterstützten Schlüssel.

Die Spalte **Load [N]** trägt ausdrücklich die Notiz **Overrides Deflection**.
Die Spalte FreeRoll trägt **Overrides Rotation**. Somit gibt es entgegen der
älteren Projektnotiz einen dokumentierten Realtime-Lastbefehl. Seine konkrete
Regelung und die Behandlung negativer Werte müssen im Programm überprüft werden.
ODS-Zellwerte in kPa/Grad Celsius werden als `PressurePa`/`TemperatureK`
exportiert; exportierte Schritte sind keine Sekundenwerte aus den UI-Zellen.

QSA V0.28 exportiert in `[CustomQSATest]`:
`AdaptiveVelocityDamper`, `AirCavityAbsPressure`, `AmbientAbsPressure`,
`CarcassTempK`, `ConstantPressure`, `Load`, `PatchForceX`, `PatchForceZ`,
`PatchGoalCGX`, `PatchGoalCGZ`, `PatchSections`, `RingForce`, `RingTorque`,
`RotationX`, `Screenshot`, `SurfaceCamberDegrees`, `SurfaceHeight`,
`SymmetricTest`, `UseOrigPos`, `UserDTMultiplier`.

QSA verwendet absolute Drücke: beispielsweise 184325 Pa im Reifen bei
101325 Pa Umgebung. Realtime-`PressurePa` darf daher nicht unverändert als
`AirCavityAbsPressure` übernommen werden. QSA-Beispiele enthalten `Load=6000`
für laterale/longitudinale Tests sowie `Load=-1` mit variierter SurfaceHeight;
letzteres ist ein Hinweis auf Höhensteuerung, noch kein Laufzeitnachweis.

## Referenzsequenz

1. Gewählten Reifen und INI hashen; Arbeitskopie, Programmhash und alle UI-
   Anfangszustände protokollieren. Fremde ODS-Ergebnisblätter nicht als eigene
   Messung behandeln.
2. InitialTests mit `Deflection=-2` liefern den unbelasteten Radius über
   Druck/Temperatur/Drehzahl. Diese Fälle nicht als Kontaktvalidierung werten.
3. `1_Deflection-Tests` folgt mit 32 Fällen. Der gespeicherte erste Zustand
   enthält 145000 Pa, 297.15 K, null Geschwindigkeit und Last 0; weitere
   Fälle enthalten positive Lasten. Reifenabhängige Radien anhand Schritt 2
   aktualisieren, anschließend INI erneut aus der ODS erzeugen.
4. Erst nach bestätigten belasteten Ergebnissen RollingResistance, Sweep,
   LateralPeak und PreLongitudinal/Longitudinal ausführen. Das tatsächliche
   kombinierte Blatt heißt **6 CombinedCurves**, Exportlabel `6_CombinedCurves`.
5. Referenzbedingungen dreimal identisch wiederholen. Zusätzliche längere
   Einschwingzeiten auf gleichen Fällen vergleichen; ein aggregierter CSV-Wert
   allein beweist keine stationäre Konvergenz.
6. QSA separat mit PreTest beginnen; dann Radial-/Lateral-/Longitudinalversuche
   und vollständige protokollierte Konvergenzbeobachtung durchführen.

## CSV-Audit

`rf2_ttool_run_audit.py` erhält CSV-Zeilennummer und `Realtime Test Index`
als unveränderten String. Eine Rundung zu ganzzahligen Fallnummern ist verboten:
der vorhandene Export enthält beispielsweise `0.7272176349`.

```powershell
python -B tyres/tools/rf2_ttool_run_audit.py path/to/CustomRealtimeTable.csv --out tyres/output/reconstruction/run_audit.json
```

Audit prüft beobachtete Vertikalkraft (Standard-Nachweisgrenze 1 N), positive
Patchfläche, Ziel-/Istlast-Abweichung, fehlende Spalten und beschädigte Zeilen.
Null-Patchfläche in einem Realtime-Export widerlegt Kontakt nicht automatisch:
QSA-Felder können unbefüllt sein. Fehlende oder nichtendliche Werte bleiben
unbekannt. Konvergenz wird stets als unbekannt ausgegeben, solange keine
separaten Zeit-/Solvernachweise vorliegen.

Der existierende Lauf vom 2026-05-21 hat 20 Zeilen, keine beobachtete Last über
1 N und keine positive Patchfläche. Ergebnis: `existing_run_audit.json`.
