# Erste belastete R1-Baseline — 2026-11-22

Ein echter tTool-Realtime-Batch mit sechs Fällen wurde ausgeführt: drei
unbelastete Fälle, danach drei belastete Fälle; jeder mit Reinitialize=1.
Es handelt sich um drei Wiederholungen innerhalb eines Prozesses, nicht um
drei unabhängige Programmstarts.

## Identität und Bedingungen

- Geladen als `something.tgm`, SHA256
  `df045992c91ef8b4a930b77081d1c87b0a857bf767910ddc573de2ada73655e1`:
  hashidentisch mit BFGoodrich g-ForceR1 205/50 R15x7 aus dem lokalen Cache.
- UI nach Laden: 69 Nodes, Masse 8.409969 kg (Agentenbeobachtung).
- INI: `tyres/scenarios/ttool/reconstruction/r1_stationary_baseline.ini`,
  SHA256 `7903e61138f1756704e02cc4d6ee69aac6ec7bc3f306f0a3731063043969459d`.
- 210 kPa Überdruck, 348.15 K Eingabe; CSV meldet 75 °C. Alle Geschwindigkeiten
  und Sturz null, Wear=0, Thermodynamics=1, Sample Rate=2400, Time Mult=100.
- Vor Batchstart Goal Load=-1 und Run Physics aus. Der Custom-Test-Button
  führte die Fälle aus; die ursprüngliche custom_realtime.ini wurde danach
  wiederhergestellt (Hash im Provenienzmanifest).

## CSV-Ergebnis

| Zeilen | Rohindices | Fz [N] | Goal [N] | Deflection [m] | Dynamic Unloaded Radius [m] |
|---|---|---:|---:|---:|---:|
| 0–2 | 0.7726687370; 1.7726687369; 2.7726687369 | 0 | -1 | -2 | 0.289886 |
| 3–5 | 3.7726687369; 4.7726687369; 5.7726687369 | 3724.991049825 | 3725 | 0.0101218313 | 0.289898729 |

Die drei belasteten Exportwerte sind identisch; Spannweite und
Stichprobenstandardabweichung sind bei der exportierten Präzision null.
Mittlere Zielabweichung: **−0.008950175 N (−0.000240273 %)**.
Fx=−0.0000324221 N, Fy=0.0031971854 N in allen belasteten Zeilen.

Die Zuordnung erfolgt über die bekannte Fallreihenfolge. Rohindices werden
nicht gerundet oder als ganzzahlige Fallkennungen umgedeutet.

## Aussagegrenzen und offene Befunde

- Der Lauf belegt belastete Realtime-Ausgabe und Wiederholbarkeit der
  exportierten Werte. Er beweist weder zeitliche Konvergenz noch QSA-Konvergenz.
- QSA-Felder (Nodes, Masse, Patch Area, Air Cavity Temp, Carcass Temp,
  Convergence Criteria usw.) sind in dieser CSV null. Diese Werte werden als
  unbefüllte/unklare Kanäle behandelt, nicht als physikalische Nullzustände.
- CSV meldet RealRoad Temperature=27 °C und Weather Ambient=25 °C, aber
  **Weather Track Temperature=−273.15 °C**, obwohl INI 300.15 K vorgibt.
  Ursache ungeklärt: Import, Export oder Zustandsführung. Dies ist keine
  thermische Validierung; 75 °C kann ein eingestellter statt gemessener Zustand sein.
- Die UI-Momentaufnahme während des Laufs zeigte andere Indices/Kräfte;
  nach Ende beobachtete der ausführende Agent Fz=3725.08 N, Index=0,
  Run Physics aus. CSV und UI sind deshalb getrennte Evidenz; ob die CSV
  Zeitmittelwerte enthält, ist noch nicht nachgewiesen.
- NominalRadius=0.2875 m war nur geometrischer Startwert. Die beobachteten
  unbelasteten Radien liefern jetzt eine bessere Referenz für Folgetests.

Rohdaten lokal unter `tyres/output/reconstruction/r1_baseline_20261122/`.
Portables Manifest mit Quellenhashes, sechs ausgewählten CSV-Beobachtungen
und UI-Provenienz:
`references/rf2-reconstruction/r1_baseline_20261122.provenance.json`.

Nächste Gegenproben: längere Einschwingfenster, unabhängige Prozesswiederholung,
identische Last bei verändertem nominalem Startwert, Druck-/Temperaturvarianten
und Vergleich des unbelasteten Radius mit der rekonstruierten Lookup-Auswertung.
