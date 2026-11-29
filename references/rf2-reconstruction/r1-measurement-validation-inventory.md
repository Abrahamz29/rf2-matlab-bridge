# R1-Messdaten: vorhandene Abdeckung und Validierungsgrenzen

Inventur29.11.2026, rein lesend; aktuelle CSV-Hashes/Zeilenzahlen/Kanalbereiche in `r1-measurement-inventory-20261129.json`. Quellen sind lokale tTool-Exporte und zugehörige INI-/Fallmanifeste, keine unabhängigen Messungen eines realen Reifens.

| Datensatz | Eindeutig neue Beobachtungen | Bereits mögliche Prüfung |
|---|---|---|
| r1_baseline_20261122 | 6:3 unbelastet,3 stationär belastet | Export-Wiederholbarkeit, Radius, Kräfte/Deflection bei Soll3725 N |
| r1_load_settling_20261122 | 6 neue nach6 identischen Prefixzeilen | Soll1000/3725/6000 N jeweils frühes/spätes Fenster; Lastabweichung und Deflectionvergleich |
| r1_lateral_velocity_20261122 | 7 neue nach12 identischen Prefixzeilen | Fy/Mz/Mx/Fx/Rollmoment gegen exportierten Slipwinkel, tatsächliche Fz, Leistungsdiagnosen; Vorzeichensymmetrie |

Es sind **19 eindeutige Testbeobachtungen**, nicht37 unabhängige Zeilen aus drei Dateien. Die bisherigen Analyzer prüfen Prefixidentität und Manifestreihenfolge; gebrochene Testindices bleiben Rohwerte. Alle R1-Fälle haben210 kPa Überdruck, eingestellte75 °C und0° Camber. Lateralfälle:20 m/s längs,−3..+3 m/s quer, FreeRolling=1. Die früheren/lateren Fenster sind7200–13200 bzw.20400–26400 Schritte bei2400 Hz; keine kontinuierlichen Zeitreihen wurden gespeichert.

## Belastbare Aussagen aus vorhandenen Daten

- Die drei belasteten Baseline-Exporte sind bei gespeicherter Präzision identisch, Fz3724.991049825 N; dies ist Reproduzierbarkeit innerhalb desselben Ablaufs, keine unabhängige Prozess-/Prüfstandswiederholung.
- Drei stationäre Last-/Deflectionpunkte und ihr Fenstervergleich sind verfügbar. Späte Fz:1000.0957245459,3725.0000049992,5999.9999816697 N. Daraus kann man eine diskrete Modellantwort vergleichen; vollständige Konvergenz, dynamische Steifigkeit und Hysterese sind nicht gemessen.
- Sieben laterale Kraft-/Momentpunkte decken etwa±8.53077° ab. Fy ist der eingegebenen LatVel entgegengesetzt. Positive/negative Seiten sind separat messbar; kleine Symmetriereste sind bereits dokumentiert. Die Last weicht im Export bis−11.6892/+9.3396 N vom Soll ab; der spätere UI-Wert4841 N ist keine synchrone Kontrollmessung der letzten CSV-Zeile.
- FreeRolling ist kein Nachweis reinen Seitenschlupfs: exportierter Längsschlupf liegt in dieser Reihe bei etwa1.27–4.03%. Deshalb keine reine Fy(alpha)-Kennlinie bei kappa0 behaupten. Weder Peaklage noch postpeak-Abfall sind aus nur sieben Punkten als vollständig erfasst belegt.

## Fehlende Kanäle/Metadaten nach Validierungsziel

| Ziel | Fehlende oder nicht zugelassene Information |
|---|---|
| Physikalische Reifenvalidierung | Unabhängige R1-Prüfstandsmessungen mit Reifen-/Felgenzustand, Last-/Druck-/Temperaturkalibrierung und Unsicherheit; im geprüften R1-Bestand nicht nachgewiesen |
| Reine Längs-/Querkurven und Combined Slip | Kontrollierter Schlupfsweep mit dokumentierter Definition/Radiusreferenz; mehrere Lasten/Geschwindigkeiten/Camber; tatsächlich geregelter Gegen-Schlupf |
| Steady State / Relaxationslänge | Zeitstempel und Rohzeitverläufe von Kräften/Momenten, Slip, Drehzahl, tatsächlicher Last, Zuständen; spezifiziertes Gleichgewichtskriterium und Mittelungsregel |
| Druck-/Temperatursensitivität | R1-Läufe mit variierenden Druck-/Temperaturbedingungen; nur ein Einstellpunkt in den19 zugelassenen Fällen |
| Wärmebilanz / Warmup | Reale Luft-/Karkassen-/Tiefentemperaturen und Gaszustand als Zeitreihe, Kontaktflächen und Wärmeflüsse; CSV-Air-Cavity/Carcass sind unbefüllte QSA-Nullkanäle |
| Wear / Langzeitstabilität | Zeitreihe der tatsächlichen Dicken-/Massenänderung unter bekanntem Energieeintrag; Wear=0 in den CSV-Fällen. Positive Abrasion-Rate allein beweist keinen akkumulierten Verschleiß |
| Wiederholbarkeit/Unsicherheit | Mehrere unabhängige Starts/Reinitialisierungen und Prozessläufe, Störgrößen, Streuung der Rohsamples; gleiche deterministische Exporte ersetzen keine Messunsicherheit |

Weather Track Temperature=−273.15 °C trotz INI-Vorgabe ist ein offener Import-/Export-/State-Befund. Temperature75 °C darf nicht ohne Kanalbeleg als gemessene Karkassentemperatur interpretiert werden. QSA-Felder für Patchfläche, Masse, Konvergenz usw. sind im Realtime-Export null und keine gültigen physikalischen Nullbeobachtungen. Kräfte/Momente sind benannt mit N/Nm, Slip Angle in Grad und Ratio in Prozent; die vollständige Fahrzeugkoordinaten-/Vorzeichenkonvention benötigt weiterhin explizite Definition.

## Andere vorhandene Artefakte richtig einordnen

`tyres/scenarios/ttool/results/something_2026_05_21_23_37_04/CustomRealtimeTable.csv` hat20 Zeilen,127–145 kPa und24–80 °C, aber alle vertikalen Kräfte/Geschwindigkeiten0. Hier ist keine R1-Quellhash-Zuordnung zugelassen; dieser Export erweitert deshalb weder R1-Lastkurven noch R1-Druck-/Temperaturvalidierung. Die CSV unter `tyres/scenarios/slip_angle_5000N_minus12_to_12deg*` sind Szenario/Resultatvorlage, nicht automatisch Messungen.

Native Hook-/Snapshotpaare liefern starke Software-Paritätsbelege für einzelne Schritte (Kräfte, Thermik, Wear). Sie sind keine unabhängige physikalische Messquelle. Gespeicherte LookupV2-Werte und Offline-QSA-Konvergenz sind wiederum Modell-/Rekonstruktionsartefakte, keine zusätzliche Experimentreihe.

Reproduzierbare Detailauswertung liegt bereits in `r1_baseline_20261122.provenance.json`, `r1_load_settling_20261122.provenance.json`, `r1_lateral_velocity_20261122.provenance.json` sowie `tyres/tools/analyze_rf2_load_settling.py` und `analyze_rf2_lateral_velocity.py`. Diese Inventur verändert keine Rohdaten, Szenarien, Solver oder Captureprogramme.
