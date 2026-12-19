# FEBio für das allgemeine Reifenmodell

FEBio 4.13 dient als Plattform für Montage, Inflation, Vorlast, transiente Mechanik und den geplanten stationären Rollschritt. Die Meilensteine bauen aufeinander auf. Die Abnahme eines Meilensteins prüft die für ihn definierten Fähigkeiten und dokumentiert verbleibende Grenzen.

## M0 ausführen

Der Windows-Pfad verwendet x64-MinGW aus GNU Octave 10.1.0, CMake und Ninja. Mit dem vorhandenen FEBio-Build und Python ab 3.12 lassen sich Plugin und Plattformtests aus dem Projektstamm ausführen.

```powershell
python -B tyres/febio/build_platform.py --toolchain tyres/output/febio-sport225-20261217/toolchain --plugin-build tyres/output/febio-platform-20261219/plugin-existing
```

Für einen Neuaufbau die drei Archive unter ihren folgenden Namen in einem gemeinsamen Ordner bereitstellen. Das Buildskript prüft ihre SHA-256-Werte und wendet den versionierten MinGW-Patch an.

| Archiv | Quelle |
|---|---|
| `FEBio-v4.13.tar.gz` | [FEBio v4.13](https://codeload.github.com/febiosoftware/FEBio/tar.gz/refs/tags/v4.13) |
| `superlu_mt-v4.1.0.tar.gz` | [SuperLU_MT v4.1.0](https://codeload.github.com/xiaoyeli/superlu_mt/tar.gz/refs/tags/v4.1.0) |
| `ninja-win.zip` | [Ninja 1.13.2 für Windows](https://github.com/ninja-build/ninja/releases/download/v1.13.2/ninja-win.zip) |

```powershell
python -B tyres/febio/build_platform.py --toolchain tyres/output/febio-platform-20261219/toolchain --plugin-build tyres/output/febio-platform-20261219/plugin --archives tyres/output/febio-sport225-20261217/toolchain --mingw-bin 'C:/Program Files/GNU Octave/Octave-10.1.0/mingw64/bin' --jobs 8
```

Die Plattformprüfung verwendet synthetische FE-Modelle und dokumentiert FEBio-Version, Eingaben, Berechnungsprotokolle und Vergleiche. Im Projekt dient der bisherige [lokale DLL-Nachweis](../../references/steady_state_rolling_formulation.md) als Ausgangspunkt.

```powershell
python -B tyres/febio/validation/check_platform.py --toolchain tyres/output/febio-sport225-20261217/toolchain --plugin tyres/output/febio-platform-20261219/plugin-existing/tyre_m0.dll --out tyres/output/febio-platform-20261219/validation
```

Für den Neuaufbau im Prüfaufruf den neu gebauten Solver und das zugehörige Plugin angeben. Für jeden Lauf einen frischen Ausgabeordner wählen. Die Prüfung umfasst zwei statische Schritte mit Solverwechsel, eine anschließende zeitabhängige Rechnung, den Wiederanlauf aus einem FEBio-Archiv sowie den Kontakt eines Gummiblocks mit einer festen Ebene. Bei fehlender DLL muss der angeforderte Plugin-Solver abgelehnt werden.

M0 bestand die Plattformprüfung am 19.12.2026 mit FEBio 4.13.0 und SuperLU_MT. Die Verschiebungen, Geschwindigkeiten, Beschleunigungen, Reaktionen und Spannungen waren in den Vergleichsläufen bei protokollierter Genauigkeit identisch. Der Blocktest ergab 11,4954 N normale Kontaktkraft sowie 57,477 µm Überdeckung bei 100 µm Vorschub gegen anfänglich 20 µm Abstand. Das Plugin verwendet für diesen Test eine analytische Ebene mit konstanter Referenzfläche. Die Anpassungen am Kontakt für rollende Reifen beginnen in M4. [Prüfprotokoll](../../tyres/output/febio-m0-platform-verified-20261219/report.json)

```powershell
python -B tyres/febio/validation/check_platform.py --toolchain tyres/output/febio-sport225-20261217/toolchain --plugin tyres/output/febio-platform-20261219/plugin-existing/tyre_m0.dll --out tyres/output/febio-platform-20261219/validation
```

Für den Neuaufbau im Prüfaufruf den neu gebauten Solver und das zugehörige Plugin angeben. Für jeden Lauf einen frischen Ausgabeordner wählen. Die Prüfung umfasst zwei statische Schritte mit Solverwechsel, eine anschließende zeitabhängige Rechnung, den Wiederanlauf aus einem FEBio-Archiv sowie den Kontakt eines Gummiblocks mit einer festen Ebene. Bei fehlender DLL muss der angeforderte Plugin-Solver abgelehnt werden.

## Meilensteine und Abnahme

| Phase | Ergebnis und Nachweis |
|---|---|
| M0 | Reproduzierbarer Build, FEBio-Standardläufe mit und ohne DLL, Solverwechsel, Dreifelddomäne, Kontakt und Neustart |
| M1 | Parametrischer Querschnitt mit expliziten Lagen und Materialachsen. Geometrie, Masse, Laminatsteifigkeit und statische Rechnung prüfen |
| M2 | Vordehnung je Faserfamilie, freies Gleichgewicht, Montage, Inflation und Radlast. Vorgespanntes Laminat und Ring vergleichen. [FEBio-Materialversuch](../../references/febio_cord_prestrain.md) |
| M3 | Stationäre ALE-Kinematik mit geschlossenen Materialbahnen. Ringlösungen, Grenzfall bei Drehzahl null und reibungsfreien Kontakt prüfen |
| M4 | Rollkontakt, Freilauf über das Achsmoment und wählbares Reibgesetz. Kräfte, Momente, Haftung, Gleiten und Dissipation prüfen |
| M5 | Kräfte und Momente über Längsschlupf, Schräglauf, Sturz und deren Kombination bei mehreren Lasten und Drücken. Zwei Reifenkonstruktionen und eine konvergierte transiente Referenz vergleichen |
| M6 | Viskoelastische Materialzustände entlang der Materialbahn, Hysterese, Rollwiderstand. Periodizität und Dissipation gegen Referenzen prüfen |
| M7 | Zeitabhängige Wärmeleitung, Straßenkontakt, Konvektion außen und innen, Wulst-Felgen-Kontakt und Felgenheizung. Temperatur, Druck und Mechanik koppeln. Energiebilanz, Netz- und Zeitschrittkonvergenz sowie Prüfstandsdaten auswerten |
| M8 | Erweiterte Reibung, Verschleiß und Profiländerung anhand entsprechender Messreihen |
| M9 | Kennfelder und reduzierte Modelle gegen freigegebene FE-Fälle und zurückgehaltene Messpunkte prüfen |

Für die physikalische Validierung gehören Konstruktionsparameter, Betriebszustände und Messunsicherheit zusammen. Öffentliche [KIT-Kraftmessungen](https://doi.org/10.35097/p0rr2jc5wmf0drf8) und [OPARA-Latschdruckmessungen](https://doi.org/10.25532/OPARA-1028) sind Kandidaten zur Prüfung einzelner Größen. Kalibrierung und Validierung verwenden getrennte Versuchspunkte.
