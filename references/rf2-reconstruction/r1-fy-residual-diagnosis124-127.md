# Fy-Residualdiagnose, Frames 124â€“127 (2026-11-29)

**Ein stationÃ¤res Plateau ist mit diesen Daten nicht belegt.** Der nahezu gleiche
Endwert 126â†’127 verdeckt verschiedene KrÃ¤fte: das Maximum sinkt von 20,0878 auf
19,3370 N, wÃ¤hrend der Mittelwert von 2,2051 auf 2,8305 N steigt. Ihre Summe bleibt
dadurch bei etwa 22 N. Die unveränderte Vollmodell-Schwelle beträgt
0,01640997 N; Fy ist weiterhin nicht konvergiert (3 von 5 Fällen abgeschlossen). Die rÃ¤umlichen Maxima, Kraftvorzeichen, Geschwindigkeiten
und kinetische Energie Ã¤ndern sich weiter deutlich. Das stÃ¼tzt eine noch laufende
Startschwingung, garantiert aber keine spÃ¤tere Konvergenz.

## Methode und Ã¼berprÃ¼fbare Daten

Das eigene Skript `tyres/tools/analyze_qsa_fy_residuals.py` liest die originalen
Checkpoints und Frame-Logs. Es prÃ¼ft deren SHA-256, rekonstruiert die Zeit aus
jedem gespeicherten Ramp-Wert und berechnet rÃ¤umliche Summen nach Schicht, Profil
und Umfangssektor. ZusÃ¤tzlich wertet es pro Snapshot die Kraftstufen zweimal
bei **denselben eingefrorenen Positionen/Geschwindigkeiten** aus: einmal mit den
gespeicherten Bulk-Rotationen, einmal mit neu berechneten Rotationen. Keine
Integration, ParameterÃ¤nderung oder SolverÃ¤nderung wurde durchgefÃ¼hrt. Die
Checkpoint-Hashes wurden nach der Analyse nochmals geprÃ¼ft und sind unverÃ¤ndert.

Reproduktion:

```powershell
python tyres/tools/analyze_qsa_fy_residuals.py --out references/rf2-reconstruction/r1-fy-residual-diagnosis124-127.json
```

Der [JSON-Bericht](r1-fy-residual-diagnosis124-127.json) enthÃ¤lt alle Eingangshashes,
125 abgetastete Mittelwerte aus den 500 Fy-Schritten, rÃ¤umliche Statistiken,
Hotspot-Vektoren und StufenbeitrÃ¤ge. `native_completion` stammt unverÃ¤ndert aus
den ursprÃ¼nglichen Logs. Weitere Summen/RMS sind diagnostische Python-Reduktionen
und werden nicht als bitgleiche native Konvergenzauswertung ausgegeben.

## Befunde

| Frame | Fy-Schritte | physische Zeit, ms | natives MAX+MEAN, N | kinetische Energie, J | maximale Geschwindigkeit, m/s |
|---|---:|---:|---:|---:|---:|
| 124 | 200 | 0,123526 | 53,8554 | 2,1670 | 2,1161 |
| 125 | 300 | 0,174698 | 34,9233 | 1,2324 | 1,0125 |
| 126 | 400 | 0,227769 | 22,2930 | 1,5271 | 1,3774 |
| 127 | 500 | 0,282739 | 22,1675 | 1,0558 | 0,8974 |

- **Sehr kurze physische Zeit:** `UserDTMultiplier Ã— base_dt` ist
  0,949558892 Âµs. Der dokumentierte Auto-Controller setzt bei Schritt 56 die Ramp
  auf 0,5 zurÃ¼ck, nachdem der Mittelwert 3511,469 N erreicht. Danach wÃ¤chst sie
  regulÃ¤r bis 0,5888. Kein Stagnations-Cap tritt in den 500 Schritten auf. Die
  lange Rechenzeit entspricht deshalb erst 0,283 ms modellierter Relaxation.
- **Fortgesetzte Schwingung:** Im letzten Block steigt der abgetastete Mittelwert
  zunÃ¤chst auf 3,7911 N bei Schritt 456 und fÃ¤llt anschlieÃŸend durchgehend auf
  2,8305 N bei Schritt 500. Am selben Ã¤uÃŸeren Knoten 22288 (Sektor 161, Profil 1)
  wechselt die X-Kraft von âˆ’29,4752 N bei Frame 125 auf +16,9810 N bei Frame 127.
  Zwischen 126 und 127 verÃ¤ndern sich Positionen maximal um 51,89 Âµm und die
  Kraftvektoren maximal um 21,44 N. Ein nahezu eingefrorener Zustand liegt nicht vor.
- **RÃ¤umliche Konzentration:** Der hÃ¶chste Restfehler wechselt von innerem
  Profil 0 (124) zu Ã¤uÃŸerem Profil 1 (125), innerem Profil 1 (126) und Ã¤uÃŸerem
  Profil 1 (127). Profile 1/67 liegen direkt neben den verankerten Endprofilen
  0/68. Bei 127 betrÃ¤gt der mittlere Kraftbetrag Ã¼ber Profil 1 bereits 12,94 N;
  der Befund ist also kein einzelner defekter Knoten. Endknoten haben
  `RingAndRim[1] = 850000000 N/m`; Profil 1 selbst hat keinen direkten Anker.
- **Bulk/Links:** Am grÃ¶ÃŸten Hotspot von 127 ergibt die post-step Diagnose
  Bulk `(20,370; 6,398; 5,306) N` und Druck `(-3,657; -0,158; 1,507) N`.
  Direkte Links, Anker und Kontakt an diesem Ã¤uÃŸeren Knoten sind null.
  Beim inneren Hotspot von 126 wirken dagegen Bulk und Links gemeinsam.
  Die globalen NettokrÃ¤fte dieser inneren Bulk-/Link-Stufen sind nur etwa
  1e-13 N; es gibt hier keinen Hinweis auf verlorene GegenkrÃ¤fte.
- **Druck und Kontakt:** Beide absoluten DrÃ¼cke bleiben konstant bei 101325 Pa;
  die Gasgleichung ist wegen `fixed_pressure=true` nicht aktiv. Lokale
  DruckbeitrÃ¤ge bleiben bis etwa 7,43 N groÃŸ, trotz null Ãœberdruck. Ihre globale
  Nettokraft ist nahezu null. Sie dÃ¼rfen nicht kÃ¼nstlich pro Knoten aufgehoben
  werden. Gespeicherte **und neu ausgewertete KontaktkrÃ¤fte sind exakt null**.
- **Rotation:** Drehzahl, `rotational_blend` und alle aufgebrachten Drehmomente
  sind null. Davon zu unterscheiden sind die Bulk-Korotationsmatrizen: eine
  isolierte Aktualisierung bei identischem p/v Ã¤ndert den Kraftvektor maximal
  um 0,00944â€“0,02114 N Ã¼ber die vier Snapshots. Das erklÃ¤rt keinen 22-N-Restfehler.

## Grenzen und nÃ¤chste isoliert prÃ¼fbare Hypothesen

1. **Startschwingungen nahe der verankerten Profilenden sind die stÃ¤rkste
   Arbeitshypothese.** Ein kÃ¼nftiger kurzer, unverÃ¤nderter Lauf sollte die KrÃ¤fte
   und Geschwindigkeiten derselben Profil-1/67-Knoten hÃ¤ufiger speichern. PrÃ¼fkriterium:
   Vorzeichenwechsel mit fallender HÃ¼llkurve statt Beurteilung allein aus zwei
   100-Schritt-Endwerten. Hier wurde kein weiterer Lauf gestartet.
2. **Die groÃŸe frÃ¼he Kraftspitze bei Schritt 56 bleibt eine offene Herkunftsfrage.**
   Sie lÃ¶st den sourcebelegten Ramp-Reset aus. Die gespeicherten Logs reichen
   nicht fÃ¼r eine rÃ¤umliche Rekonstruktion dieses frÃ¼heren Zustands. Ein kurzer
   nativer Vergleich mit identischem Fy-Fall, Startzustand und Controllerzustand
   wÃ¤re aussagekrÃ¤ftiger als eine Ã„nderung von Zeitschritt oder Material.
3. **Bulk-Rotationsalter, Kontakt und Gasdruckdrift sind durch die jetzigen
   isolierten Proben als Hauptursache nicht gestÃ¼tzt.** Keine Ã„nderung des
   Refresh-Takts, der Druckbehandlung oder der Konvergenzschwelle ist begrÃ¼ndet.

Wichtig: gespeicherte KrÃ¤fte gehÃ¶ren zur Kraftauswertung **vor** dem letzten
Integrationsschritt; gespeicherte Positionen/Geschwindigkeiten liegen danach.
Die post-step Stufenwerte sind daher keine Zerlegung des gespeicherten Residuals.
Der Phasenunterschied betrÃ¤gt maximal 24,50 N bei 124, aber nur 0,273 N bei 127.
Nur der Vergleich gespeicherter gegen frisch berechnete Rotationen verwendet
exakt dieselbe Geometrie und Geschwindigkeit. Die frÃ¼here Backend-ParitÃ¤tsprÃ¼fung
ist keine native Mehrschrittvalidierung; ein Rekonstruktionsfehler kann damit
nicht generell ausgeschlossen werden. FÃ¼r Solver-Edits liegt hier kein isolierter
Gegenbeleg vor.

Quellen: die im JSON gehashten Checkpoints/Logs; `qsa_force_assembly.py`
(ModMode `0x1400b82e0`), `qsa_automated.py` (`0x14099f260`),
`qsa_relaxation.py`, `qsa_convergence.py` und
`references/rf2-reconstruction/qsa-automatic-schedule.md`.
