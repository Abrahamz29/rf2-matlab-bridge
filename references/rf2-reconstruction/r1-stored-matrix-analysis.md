# R1: gespeicherter inverser Strukturblock an Gitterpunkt28

29.11.2026, ausschließlich lokale TGM-/Codeauswertung. Quelle: `tyres/cache/tgm/BFGoodrich_g-ForceR1_205-50-R15x7__df045992c91e.tgm`, SHA256 `df045992c91ef8b4a930b77081d1c87b0a857bf767910ddc573de2ada73655e1`. Lookup-Länge und native Prüfsumme stimmen.

Bei5 Druck-,3 Temperatur- und4 Rotationswerten ist Record28 `(p=2,t=1,r=0)`: GaugePressure210000 Pa, CarcassTemperature348.15 K, RotationSquared0 rad²/s². Die Reihenfolge kommt aus dem vorhandenen Decoder und den expliziten TGM-Achsen, nicht aus einem Fit.

Die zwölf direkt gespeicherten K=C⁻¹-Werte stehen in row-major-Indizes0,3,7,8,10,11,18,21,25,26,28,29:

| Paar/Block | Werte |
|---|---|
| K00,K03 | 514251.27093047556; -11712.149625835913 |
| K11,K12,K14,K15 | 2784594.8786628377; 0.23992216804392824; 2938.300382589079; 4.639312242859363 |
| K30,K33 | -7126.943739139536; 198080.60402879195 |
| K41,K42,K44,K45 | 4260.554021974739; -2.522603400046978; 65792.33180218618; 0.20245745583647004 |

## Identifizierbarkeit und Einheiten

Ohne strukturelle Annahme sind nur12 von36 inversen Feldern bekannt. Mit der **belegten nativen Matrixstruktur** lassen sich die übrigen ergänzen: X/rx bilden einen2×2-Block; die Y/Z-Blöcke haben jeweils Form `[[a,b],[-b,a]]`. Diese Blockalgebra bleibt unter einer existierenden Inversion erhalten. Somit ergeben sich16 Nullfelder und8 vorzeichen-/permutationsgebundene Felder; es wird keine neue Reziprozitäts- oder Symmetrieannahme eingeführt. Die Ergänzung ist ausdrücklich bedingt auf diesen Generatorpfad, kein zusätzlicher gespeicherter Messwert.

Native C-Zeilen sind Lasten, Spalten Antworten, deshalb sind K-Zeilen Antworten und K-Spalten Lasten. K00/K11/K12 haben N/m, K03/K14/K15 Nm/m, K30/K41/K42 N/rad, K33/K44/K45 Nm/rad. Die übliche physikalische Gleichung lautet Last=Kᵀ·Antwort. Numerisch unterschiedliche K03 und K30 sind hier **kein Beleg für eine symmetrische Energie-Hesse-Matrix**; Symmetrisierung oder positive-Definitheitsbehauptung wäre unbelegt.

## Numerischer Befund

Die bedingt ergänzte K ist invertierbar. Ihr Rückinversionsresiduum beträgt maximal2.220446049250313e-16. Die C-Diagonale ist positiv: ungefähr `(1.94617e-6,3.59143e-7,3.59143e-7,5.05259e-6,1.52004e-5,1.52004e-5)` mit den jeweiligen Weg-/Winkel-pro-Last-Einheiten. Das ist algebraisch plausibel, kein physikalischer Validierungsnachweis.

Die rohe Unendlichnorm-Konditionszahl ist42.43662979815487; sie mischt jedoch Kraft/Moment und Weg/Winkel und hängt von den gewählten Einheiten ab. Nach expliziter Zeilenmaximum-, dann Spaltenmaximum-Skalierung beträgt sie1.133874589754401. Beide Skalierungsvektoren stehen im Bericht. Diese Equilibrierung ist ausschließlich ein offengelegtes numerisches Diagnoseverfahren, kein nativer Schritt und keine physikalisch ausgezeichnete Normierung. Die gespeicherten Zahlen zeigen in dieser Diagnose keine nahe Singularität.

## Reproduktion und Grenzen

Werkzeug: `tyres/tools/analyze_stored_qsa_matrix.py`; Bericht: `r1-stored-matrix-record28.json`.

```text
python tyres/tools/analyze_stored_qsa_matrix.py tyres/cache/tgm/BFGoodrich_g-ForceR1_205-50-R15x7__df045992c91e.tgm --record 28 --out NEW_REPORT.json
python -m unittest tyres.tools.test_analyze_stored_qsa_matrix
```

Zwei Tests prüfen die Inversions-Abgeschlossenheit am nichttrivialen Blockbeispiel sowie die explizite Singularitätsmeldung. Das Skript liest TGM und schreibt nur einen neuen Bericht; keine Solveränderung oder native Neuerfassung.

Diese Analyse identifiziert den vorhandenen End-Header unter der Generatorstruktur. Sie vergleicht weder den neu laufenden Fx/Mx/Fy-Test mit tTool noch belegt sie, dass dessen konvergierte Beobachtungen genau diese Original-TGM erzeugen. Für diesen Nachweis bleiben native gleichzeitige Beobachtungen/Matrix/Header gemäß qsa-native-matrix-comparison-checklist.md erforderlich.
