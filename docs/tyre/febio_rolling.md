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

## M1 ausführen

```powershell
python -B tyres/febio/build_static.py --model tyres/scenarios/febio/synthetic_radial.json --mesh-profile smoke --out tyres/output/febio-static-synthetic
```

`model.feb` enthält Aufpumpen und anschließenden reibungsfreien Plattenkontakt bei vorgegebenem Weg. `mesh.json` dokumentiert die Knoten und Elemente des Reifens, die Materialzonen, die Betriebsbedingungen und den SHA-256-Wert der Modelldatei. Die erzeugten FEBio-Decks verwenden das native Festkörpermodul und die Dreifelddomäne.

Der Querschnitt verläuft von Wulst zu Wulst. `inner_m` und `outer_m` geben pro Station jeweils Axialposition und Radius in Metern an. `s` ist die dimensionslose Profilkoordinate. Die Lagen folgen von innen nach außen. Jede Lage belegt einen Anteil der lokalen Wanddicke. `start_s` und `end_s` markieren die Lagenenden. Außerhalb dieser Grenzen füllt die angegebene Gummimischung das Volumen derselben Zone. Fasern werden über Winkel zur lokalen Umfangsrichtung und effektive Zugsteifigkeit parametrisiert. Die Dichte ist die effektive Dichte der jeweiligen Zone samt Verstärkung.

Der synthetische Reifen verwendet eine montierte drucklose Eingabekontur und feste Wülste. Die Temperatur ist für jeden Versuch vorgegeben. Mehrere Materialstützpunkte werden linear interpoliert. Die synthetischen Materialwerte dienen der numerischen Verifikation. Kraft- und Momentenkennfelder eines konkreten Reifens erfordern Messdaten.

```powershell
python -B -m unittest discover -s tyres/febio/validation -p test_mesh.py -v
python -B tyres/febio/validation/check_laminate.py --toolchain tyres/output/febio-sport225-20261217/toolchain --out tyres/output/febio-laminate-validation
python -B tyres/febio/validation/check_static.py --toolchain tyres/output/febio-sport225-20261217/toolchain --model tyres/scenarios/febio/synthetic_radial.json --mesh-profile tiny --out tyres/output/febio-static-validation
```

M1 bestand die numerische Prüfung am 19.12.2026. Sieben Netztests prüften unter anderem alle 16 Jacobi-Stützstellen von 384 Elementen gegen die direkte 3D-Formfunktion. Im FEBio-Laminatversuch blieb die Axialsteifigkeit der zwei Belegungen gleich. Der Wechsel der steifen Lagen an die Außenflächen erhöhte die Biegesteifigkeit um Faktor 6,55. In der Reifenprobe mit 190 kPa Überdruck wuchs der Radius unten von 325,000 auf 330,118 mm. Die anschließende Plattenzustellung ergab 4.261,48 N bei 169,45 cm² integrierter Kontaktfläche. Die relative Vertikallastabweichung betrug 0,00000062 %. Diese Werte gelten für das grobe Funktionsnetz mit zwölf Umfangssektoren. [Laminatversuch](../../tyres/output/febio-m1-coupon-01/report.json) · [Statischer Reifenversuch](../../tyres/output/febio-m1-tiny-02/report.json)

## M2 ausführen

Für einen Reifen mit Fertigungsvordehnung die Geometrie vor der mechanischen Relaxation als `as_built_zero_pressure` kennzeichnen. Eine bereits gemessene, frei entspannte Kontur erfordert eine Bestimmung dieser Ausgangsgeometrie. `prestrain` ist die dimensionslose Vordehnung einer Faserfamilie entlang ihrer lokalen Richtung. Im Beispiel ist die Bandage mit 0,006 angesetzt, entsprechend 0,6 %. Die übrigen Materialparameter entsprechen dem M1-Prüfreifen.

```powershell
python -B tyres/febio/build_static.py --model tyres/scenarios/febio/synthetic_prestrained.json --mesh-profile tiny --out tyres/output/febio-prestrained-synthetic
```

In der ersten Phase steigt der Streckfaktor von 1 auf `1 + prestrain`. Sechs Freiheitsgrade an drei Knoten unterdrücken dabei die Starrkörperbewegung. Der resultierende Zustand enthält die Eigenspannungen im Verbund. Anschließend werden die Wulstknoten auf den Positionen der Eingabekontur festgesetzt, bevor der Druck und die Radlast aufgebracht werden. Das Modell bildet die Montage über vorgegebene Wulstpositionen ab. Die Spannungen je Element und die Reaktionen der freien Haltepunkte werden protokolliert.

Mit 0,6 % Vordehnung in der Bandage verschoben sich die Knoten bei freier Relaxation um bis zu 2,522 mm. Die größte Kraftkomponente an einem Haltepunkt betrug 0,077 µN. Die Vertikalkraft bei gleicher Plattenhöhe betrug 4.214,16 N, gegenüber 4.261,48 N bei Vordehnung null. Der Nullfall reproduzierte die Knotenpositionen aus M1 nach Inflation und Einfedern bis auf rund 10⁻¹³ m. Diese Werte betreffen den synthetischen Reifen im groben Funktionsnetz. [FEBio-Prüfprotokoll](../../tyres/output/febio-m2-tyre-01/verified-report.json)

```powershell
python -B tyres/febio/validation/check_prestrain.py --toolchain tyres/output/febio-sport225-20261217/toolchain --out tyres/output/febio-prestrain-material-check
python -B tyres/febio/validation/check_prestrained_tyre.py --toolchain tyres/output/febio-sport225-20261217/toolchain --model tyres/scenarios/febio/synthetic_prestrained.json --mesh-profile tiny --out tyres/output/febio-prestrain-tyre-check
```

M2 bestand die Material- und Reifenprüfung am 19.12.2026. Die Richtungstests decken 0°, 90° und −45° ab. Die Krümmung des asymmetrisch vorgespannten Streifens wich um 0,782 % von der linearen Lösung ab, die Radiusänderung des freien Rings um 0,027 %. Der Neustart während der Vorspannungsrampe reproduzierte den durchgehenden Lauf. [Materialprüfungen](../../tyres/output/febio-m2-prestrain-03/report.json)

## M3 ausführen

`build_spin.py` ergänzt die nativen Schritte um eine Berechnung im achsfesten Netz. `--angular-speed` gibt die vorzeichenbehaftete Drehzahl in rad/s um die positive X-Achse an. Standardmäßig liegt die Straße unterhalb des Reifens. Mit `--footprint` bleibt die reibungsfreie Platte in der Position des vorangegangenen Lastschritts.

```powershell
python -B tyres/febio/validation/check_spin.py --toolchain tyres/output/febio-sport225-20261217/toolchain --plugin tyres/output/febio-m3-plugin-build/tyre_m0.dll --out tyres/output/febio-spin-ring-check
python -B tyres/febio/validation/check_rotating_tyre.py --toolchain tyres/output/febio-sport225-20261217/toolchain --plugin tyres/output/febio-m3-plugin-build/tyre_m0.dll --model tyres/scenarios/febio/synthetic_prestrained.json --angular-speed 40 --footprint --out tyres/output/febio-spin-tyre-check
```

Das Plugin integriert die konvektive Trägheit im räumlichen Netz. Es prüft die periodische Naht und Winkelreihenfolge je Materialdomäne. Der Freiheitsgradvektor und das Materialgesetz des Standard-Festkörpermoduls bleiben Grundlage der Rechnung. Für den stationären Transport von Reibungs- und viskoelastischen Materialzuständen sind weitere Gleichungen vorgesehen. [Formulierung und Quellen](../../references/febio_rolling_implementation_sources.md)

Beim Ringvergleich gegen native Zentrifugallast sank die maximale Knotendifferenz, bezogen auf das mittlere radiale Wachstum der Referenz, von 0,577 % bei 24 Sektoren auf 0,144 % bei 48 und 0,036 % bei 96 Sektoren. Die berechnete Aufweitung bei 96 Sektoren betrug 147,498 µm für beide Drehrichtungen bei 20 rad/s. Die lineare Membrannäherung ergibt 147,156 µm. [Ringprüfung](../../tyres/output/febio-m3-spin-01/report.json)

M3 bestand die numerische Prüfung am 19.12.2026. Am aufgepumpten Reifen außerhalb des Straßenkontakts wuchs der mittlere Radius der Außenfläche bei 40 rad/s um 0,186 mm. Beim vorgespannten Prüfreifen auf der reibungsfreien Platte waren es 0,152 mm. Die Differenz zwischen Wulst- und Straßenreaktion am zweiten Betriebspunkt lag bei 65 µN. Die M0-Vergleiche mit der erweiterten DLL lieferten bei protokollierter Genauigkeit dieselben Ergebnisse. [Reifen ohne Kontakt](../../tyres/output/febio-m3-tyre-free-01/verified-report.json) · [Vorgespannter Reifen auf der Platte](../../tyres/output/febio-m3-tyre-footprint-01/verified-report.json) · [M0-Rückprüfung](../../tyres/output/febio-m3-platform-regression-01/report.json)

## M4 am horizontalen Prüfstand

Der Rollkontakt berechnet die tangentiale Relativgeschwindigkeit aus der Umfangsableitung der verformten Geometrie und der vorgegebenen Straßenbewegung. Der elastische Haftzustand wandert in Drehrichtung entlang des Latschs. Bei Gleitbeginn begrenzt das Coulomb-Gesetz die Schubspannung auf das Produkt aus `mu` und dem lokalen Normaldruck. Nur der irreversible Gleitanteil trägt zur ausgewiesenen Verlustleistung bei. Für den Normaldruck verwendet dieser Stand einen Penalty-Ansatz. Die ausgegebene Latschfläche ist die belastete Referenzfläche.

```powershell
python -B tyres/febio/run_rolling.py --toolchain tyres/output/febio-sport225-20261217/toolchain --plugin tyres/output/febio-m4-table-build/tyre_m0.dll --model tyres/scenarios/febio/synthetic_radial.json --out tyres/output/febio-rolling-check --angular-speed 20 --road-y 6.10 --mu 0.9 --tangential-penalty 2e8
```

In der FEBio-Geometrie verläuft die Radachse in X. Bei positiver Drehzahl zeigt die Bewegung der Lauffläche unten in Richtung +Y. Die Straßenkomponenten sind Geschwindigkeiten im Nabenrahmen. `--free-roll 16 20` sucht die Drehzahl im angegebenen Intervall anhand des Moments um die Radachse. Optional regelt `--vertical-load` die Straßenhöhe je Drehzahl. Jeder Versuchspunkt erhält Eingabedatei, Log und Kontaktbilanz.

Mit `--friction-table` kann ein Kennfeld für lokale Pressung, Gleitgeschwindigkeit und Temperatur geladen werden. Die drei Achsen sind aufsteigend. Die Koeffizienten stehen in der Reihenfolge Pressung, Geschwindigkeit, Temperatur. Die Temperatur ist der am schnellsten wechselnde Index. Begrenzte Kennfeldauswertungen erscheinen als `limited` im Log. Die Temperatur wird für diesen Schritt vorgegeben. [Synthetisches Kennfeld](../../tyres/scenarios/febio/synthetic_friction_table.json)

`--reuse-inflation` verzweigt dieselbe native FEBio-Zustandsdatei für die Plattenzustellung und den Rollschritt. Die Folgeschritte schreiben die vollständigen numerischen Knotenausgaben. Die XPLT-Datei endet in diesem Modus beim Aufpumpen, da FEBio 4.13 beim Anhängen von Plotdaten im geprüften Wiederanlauf abstürzte. Ein durchgehender Lauf schreibt auch nach der Inflation Plotdaten.

Die aktuelle DLL bestand acht analytische Kontakttests und zehn Prüfungen des Kennfelds und der Tangente. Die größte Abweichung der Knotenkräfte im Kontaktversuch lag bei 3,33·10⁻¹⁰ N. Die größte relative Abweichung der analytischen Tangente zur zentralen Richtungsableitung betrug 2,98·10⁻⁸. Die beiden Reibgesetze stimmen für identische konstante Reibwerte überein. Am frei verformbaren Prüfreifen ergab das synthetische Kennfeld bei 20 rad/s und 6,10 m/s rund 4.251 N Radlast, −2.840 N Längskraft in globalem Y und 468 W Gleitverlust. Die Kraftbilanz zwischen Kontakt und Wulst wich um 3,45·10⁻⁸ N ab. [Kontakt](../../tyres/output/febio-m4-contact-table-01/report.json) · [Kennfeld und Tangente](../../tyres/output/febio-m4-tangent-verified-01/report.json) · [Verformbarer Reifen](../../tyres/output/febio-m4-loaded-table-01/report.json)

M4 bestand die numerische Abnahme am 19.12.2026 im synthetischen Prüfaufbau. Nach Eingrenzung über das Vorzeichen des Achsmoments ergab der abschließend geprüfte Betriebspunkt bei 6,10 m/s und 19,04243 rad/s ein Restmoment von 0,04588 N m. Der über die Plattenhöhe eingestellte Lastpunkt erreichte 4.259,997 N bei 4.260 N Soll. Der Wiederanlauf nach Inflation lieferte identische protokollierte Ergebnisse wie der durchgehende Lauf. Diese Ergebnisse gelten für das grobe Funktionsnetz. Die Netzkonvergenz von Kennlinien und die physikalische Prüfung gegen Messdaten bleiben eigene Freigaben. [Freilauf](../../tyres/output/febio-m4-free-roll-balance-01/report.json) · [Lastpunkt](../../tyres/output/febio-m4-load-control-balance-01/report.json) · [Wiederanlauf](../../tyres/output/febio-m4-reuse-verified-01/report.json)

## M5 für Kraft- und Momentenkennlinien

`run_handling.py` führt eine Liste stationärer Betriebspunkte aus und schreibt die sechs Kraft- und Momentenkomponenten in `handling.csv`. Das Exportkoordinatensystem liegt in der Straßenebene. X zeigt vorwärts, Y nach links und Z entlang der Straßennormalen. Alle Momente beziehen sich auf die Radmitte. Das zusätzliche `axle_torque_nm` ist weiterhin das Moment um die tatsächliche Radachse und dient der Freilaufsuche.

Der Schräglaufwinkel ergibt sich aus den tangentialen Straßenkomponenten über `α = atan2(road_x, road_y)`. Der Längsschlupf verwendet den zum Betriebspunkt angegebenen effektiven Rollradius und die Vorwärtskomponente. Damit gilt `κ = ω R_eff / road_y − 1`. Aus den Freiläufen im groben Netz stammen die Referenzradien 320,34 mm und 303,24 mm. Eine Änderung der Radlast, des Sturzes oder der Netzauflösung kann eine erneute Freilaufsuche erfordern. [Kompakter Referenzreifen](../../tyres/output/febio-m5-compact-free-01/report.json)

```powershell
python -B tyres/febio/run_handling.py --toolchain tyres/output/febio-sport225-20261217/toolchain --plugin tyres/output/febio-m5-plugin-build/tyre_m0.dll --model tyres/scenarios/febio/synthetic_radial.json --scenario tyres/scenarios/febio/synthetic_handling.json --mesh-profile tiny --jobs 3 --out tyres/output/febio-handling-synthetic-check
python -B tyres/febio/validation/check_handling_batch.py tyres/output/febio-handling-synthetic-check
```

Sturz wird durch eine ebene Straße mit entsprechend gedrehter Normalen im Nabenrahmen erzeugt. Die Plattenzustellung und die Radlast werden auf diese Normale bezogen.

Neun analytische Kontaktfälle bei bis zu ±3° Sturz und die 18 bisherigen Kontaktfälle bestanden mit derselben M5-DLL. Gegenüber der analytisch vorgeschriebenen Verteilung betrug der größte absolute Fehler einer Knotenreaktion 1,12·10⁻¹⁰ N. Das ist eine Verifikation der Kontakt- und Momentenberechnung bei vorgegebener Geometrie. [Prüfung der geneigten Ebene](../../tyres/output/febio-m5-camber-02/report.json)

Je acht Funktionsfälle mit den beiden synthetischen Konstruktionen liefen durch. Die Längskraft, Seitenkraft, Kraftbilanz und Momentenbilanz bestanden die Richtungsprüfungen im groben Netz. Der kompakte Reifen erreichte beim separat gerechneten Freilauf 20,11616 rad/s bei 6,10 m/s und 0,0734 N m Restmoment. [Erste Reifenserie](../../tyres/output/febio-m5-radial-01/verified-report.json) · [Kompakter Referenzlauf](../../tyres/output/febio-m5-compact-free-01/report.json) · [Kompakte Reifenserie](../../tyres/output/febio-m5-compact-verified-01/verified-report.json)

FEBio baut bei jeder neuen Tangente das Profil der Kontaktmatrix aus den aktuell geschlossenen Facetten auf. Die Kraftauswertung läuft weiterhin über den vollen Umfang. Beim elastischen Ring, der in Kontakt einfährt und wieder abhebt, sank die maximale Matrixgröße von 147 520 auf 7 408 Einträge. Die größte Kraft- oder Momentendifferenz zwischen beiden Implementierungen lag bei 6,34·10⁻¹² % des jeweiligen Referenzmaximums. Hinzu kommen 27 bestandene Einzelprüfungen für Flachkontakt, Sturz, Reibtabelle und Tangente. [Vergleich am elastischen Ring](../../tyres/output/febio-m5-profile-flexible-02/report.json)

### Zeitabhängige Referenzrechnung

`build_transient.py` schreibt für denselben Querschnitt einen FEBio-Lauf mit gleichmäßigem Umfangsnetz, elastischem Gleitkontakt, bewegtem Band und kinematisch vorgegebener Nabendrehung. Die Verschiebungen von Band und Felge verwenden eine analytische Anfahrkurve. Die native Referenz verwendet die eigenen Mechanik- und Kontaktklassen von FEBio. Die Kraft auf den Reifen und ihr Moment am Nabenursprung werden aus den Bandreaktionen berechnet.

```powershell
python -B tyres/febio/build_transient.py --model tyres/scenarios/febio/synthetic_radial.json --out tyres/output/febio-native-reference --mesh-profile tiny --sectors 12 --profile-intervals 2 --angular-speed 20 --road-y 6.10 --mu 0.9 --ramp-s 0.08 --hold-s 0.70 --dt-s 0.0025 --rhoi -2
```

Nach der nativen Rechnung wertet `compare_transient_rolling.py` die mittleren Kräfte und Momente über zwei vollständige Umläufe in der Phase mit konstanter Geschwindigkeit aus. Der native Kurzlauf vom 19.12.2026 konvergierte in 28 Inkrementen. Er lieferte 0,01 s bei konstanter Geschwindigkeit und blieb damit unter der Mindestdauer von 0,628 s für dieses Auswertefenster. Das KIT-Messarchiv ist als zusätzliche Referenz für Kennlinienformen dokumentiert. Die Angaben zum gemessenen Reifen und zu einzelnen Betriebsgrößen reichen derzeit für keinen baugleichen Versuch. [Prüfung des nativen Kurzversuchs](../../tyres/output/febio-m5-transient-01/reference-verification.json) · [Details zum Messarchiv](../../references/febio_rolling_implementation_sources.md#sichtung-des-kit-messarchivs)

Der native Reiblauf des synthetischen Radialreifens mit zwölf gleichmäßigen Umfangssektoren endete regulär nach 0,70 s bei konstanter Geschwindigkeit. Die gemessene Bandgeschwindigkeit und die Raddrehzahl erreichten im Auswertefenster die Vorgaben. Die mittlere Radlast stieg in den letzten beiden Umdrehungen von 4 768,89 auf 4 798,70 N. Die mittlere Längskraft sank zugleich von 2 174,77 auf 1 101,79 N. Das Einschwingkriterium von 2 % ist damit für die Reibungsrechnung offen, und der Lauf eignet sich als Diagnose für die native Referenz. [Nativer Reiblauf des Radialreifens](../../tyres/output/febio-m5-native-long-02/reference-verification.json)

Im Reibfall verwendet der native elastische Gleitkontakt dieselbe Penalty-Steifigkeit normal und tangential. Der Vergleich prüft deshalb zusätzlich, ob die stationäre Rechnung denselben Tangentialwert verwendet. Der erste grobe Vergleich lief mit 2·10⁹ Pa/m nativ und 2·10⁸ Pa/m stationär. Die Differenzen dieses Paars dienen der Diagnose. `compare_transient_rolling.py --ale <Fall> --vertical-load <N>` prüft die Radlast aus beiden Rechnungen gegen einen gemeinsamen Sollwert und erlaubt dafür separat bestimmte Zustellungen.

Mit `--ramp-friction` bleibt der native Latsch zunächst reibungsfrei. Der Reibwert steigt beim Anfahren bis zum Sollwert. Im Versuch mit 16 Umfangssektoren sank dadurch die native Radlast vor dem Anfahren von 4 330,67 auf 4 246,35 N. Bei identischer Geometrie, Zustellung und Umfangsteilung ergab der stationäre Latsch 4 152,48 N. Der Startzustand erklärt damit einen Teil der Differenz. [Nativer Start mit Reibungsrampe](../../tyres/output/febio-m5-native-ramped-friction-pilot-01/console.txt)

Im Reibfall mit 16 Sektoren lagen die verglichenen Radlasten nativ bei 4 703,02 N und stationär bei 4 700,11 N. Bei gleicher tangentialer Penalty-Steifigkeit wichen Längskraft und Achsmoment um 1,82 % beziehungsweise 2,48 % ab. Die letzten beiden nativen Umlaufmittel der Seitenkraft, des Kippmoments und des Rückstellmoments änderten sich um jeweils mehr als 2 %. Die Radlast, Längskraft und das Achsmoment erfüllten das Einschwingkriterium. [Nativer Vergleich bei gleicher Radlast](../../tyres/output/febio-m5-native-16-damped-01/reference-verification.json)

`--frictionless-road-normal` aktiviert den nativen Facettenkontakt mit der Straßennormalen. Dieser Kontakt ergibt im analytischen Ring 78,5082789242 N Normalkraft gegenüber 78,5082789239 N analytisch. Im rollenden Kurzlauf betrug die maximale tangentiale Bandreaktion 3,99·10⁻¹⁴ N bei bis zu 5 311 N Normalkraft. Der Lauf prüft die Kontaktorientierung über 0,015 s bei konstanter Geschwindigkeit. Der native Kontakt `sliding-elastic` verwendet die aktuelle Reifennormale und eine andere Haft- und Gleithistorie. Abweichungen zwischen der nativen Reibungsrechnung und der stationären Rechnung enthalten deshalb einen Anteil aus der Kontaktformulierung. [Ringprüfung](../../tyres/output/febio-m5-native-facet-fixture-01/report.json) · [Reibungsfreier Kurzlauf](../../tyres/output/febio-m5-native-facet-normal-01/reference-verification.json)

Im reibungsfreien Radialreifenlauf über 0,70 s bei konstanter Geschwindigkeit betrug die maximale tangentiale Bandkraft 1,36·10⁻¹⁴ N. Die Radlast änderte sich zwischen den letzten beiden Umläufen um 0,43 %. Das Achsmoment änderte sich von −5,48 auf −9,67 N m. Damit bleibt die dynamische Abnahme dieses Umfangsnetzes mit zwölf Sektoren offen. [Reibungsfreier Langlauf](../../tyres/output/febio-m5-native-facet-long-02/reference-verification.json)

Am Gummiring mit Reibwert 0,6 und 1,40 m/s Bandgeschwindigkeit erreichte der native elastische Gleitkontakt bei primärer Reifenfläche stationäre Umlaufmittelwerte. Gegenüber diesen Mitteln lagen die Abweichungen der stationären Lösung bei 0,48 % für die Normalkraft, 8,43 % für die Längskraft und 6,18 % für das Achsmoment. Ein zweiter nativer Versuch verwendete eine primäre Straßenfläche aus 8 × 179 QUAD4-Flächen mit Normale in +Z über den gesamten Fahrweg. Der maximale Quotient aus Tangential- und Normalkraft blieb dabei mit 0,470 unter dem Reibwert. Die Längskraft und das Achsmoment wichen im Umlaufmittel um 34,43 % und 36,95 % ab. Die Kontaktwahl verändert das Kraftniveau erheblich und die Übereinstimmung mit der stationären Lösung bleibt offen. [Nativer Vergleich mit primärer Reifenfläche](../../tyres/output/febio-m5-native-ring-slip-01/reference-verification.json) · [Nativer Vergleich mit primärer Straße](../../tyres/output/febio-m5-reversed-slip/full-01/reference-verification.json)

`build_transient.py --lagrange-plane` verwendet die native zeitabhängige Festkörpermechanik mit einer separat implementierten ebenen Coulomb-Reibung. Die Nabe und Straße bewegen sich wie im nativen Referenzdeck. Der Kontakt bestimmt die relative Verschiebung aus den aufeinanderfolgenden Positionen der Materialpunkte und führt den Haftzustand erst nach einem akzeptierten Zeitschritt fort. Druck und Reibung verwenden dieselbe Referenzfläche und dieselben Penalty-Größen wie der stationäre Modus. Damit lässt sich der Einfluss der Rollkinematik bei gleicher Kontaktphysik prüfen. Diese Referenz benötigt das Reifen-Plugin. Kräfte, Momente am Nabenursprung und belastete Referenzfläche `area0` stehen je akzeptiertem Inkrement in der Konsolenausgabe. Der Vergleich mit dem nativen FEBio-Gleitkontakt bleibt als eigener Versuch erhalten.

Die vorgeschriebene ebene Probe ergab −6 N Scherkraft nach Gleiten und −5 N nach teilweiser Entlastung bei gleicher Normalkraft von 10 N. Nach Abheben und Wiederaufsetzen betrug die Scherkraft null. Ein Neustart aus dem archivierten Gleitzustand ergab dieselben Kräfte, Momente, Kontaktflächen und Haft-/Gleitzahlen wie der durchgehende Lauf. Der größte Fehler einer separat aufgezeichneten Knotenreaktion betrug 1,85·10⁻¹⁴ N. [Transiente Kontaktprobe](../../tyres/output/febio-m5-transient-plane-01/report.json)

Am frei verformbaren Gummiring bestand der transiente Vergleich einschließlich der getrennten Zeit- und Netzprüfungen. Mit 64 Umfangssektoren und einer Zeitschrittgrenze von 1,6 ms betrug die größte punktweise Abweichung über den letzten Umlauf 0,128 % bei den angeregten Kräften und 0,962 % beim Achsmoment. Die Auswertung verwendet das Referenzmaximum des jeweiligen Signals. Die Zeitverfeinerung von 3,2 auf 1,6 ms änderte die Kräfte um bis zu 0,134 % und das Moment um bis zu 0,365 %. Die Umfangsverfeinerung von 48 auf 64 Sektoren änderte diese Größen um bis zu 1,873 % und 1,909 %. Alle drei Läufe endeten regulär und reproduzierten nach Wiederaufnahme die zehn noch vorhandenen überlappenden Kontaktzustände exakt. Dieser Nachweis gilt für die einlagige Ringkrone. [Punktweise Auswertung](../../tyres/output/febio-m5-lagrange-resumed-01/verification.json) · [Zeit- und Netzprüfung](../../tyres/output/febio-m5-lagrange-resumed-01/validated/ring-64-1600/reference-verification.json)

Am vollständigen synthetischen Radialreifen wurde die Wiederholung der statischen Vorlast geprüft. In allen 15 überlappenden akzeptierten Inkrementen lag die größte absolute Änderung einer Knotenkoordinate unter 1,01·10⁻¹² m. Stationärer und transienter Kontakt liefern am Ende der Vorlast jeweils 4 795,36 N Radlast bei 0,0146643 m² belasteter Referenzfläche. Die Rollphasen laufen. [Prüfung der statischen Vorlast](../../tyres/output/febio-m5-lagrange-radial-combined-repeat-01/static-overlap.json)

Bei der nativen Referenz prüft `compare_transient_rolling.py <feiner-Lauf> --time-coarse <größerer-Zeitschritt> --mesh-coarse <gröbere-nativ-Rechnung>` zuerst die Periodizität aller drei Läufe. Der Vergleich mit der stationären Lösung sowie die getrennten Netz- und Zeitschrittprüfungen werten die Mittelwerte und die größten punktweisen Abweichungen über den letzten vollen Umlauf aus. Für die punktweise Abweichung ist das maximale absolute Referenzsignal der Nenner. Bei einem zu kleinen Referenzmaximum gilt die absolute Toleranz. Die Zeitprüfung verlangt eine tatsächliche Verkleinerung der protokollierten Schritte im Auswertefenster.

Am [einlagigen Gummiring](../../tyres/scenarios/febio/synthetic_rolling_ring.json) ist die reibungsfreie Kontrollrechnung über zwei volle Umdrehungen abgeschlossen. Bei 64 gleichmäßigen Umfangssektoren und einer nativen Zeitschrittgrenze von 3,2 ms änderte sich das native Radlastmittel von 190,342 auf 190,335 N. Das stationäre Ergebnis beträgt 190,009 N und weicht um 0,171 % ab. Das native Achsmoment liegt bei 0,226 N m gegenüber praktisch null in der stationären Rechnung. Damit überschreitet der Momentenvergleich die absolute Toleranz von 0,05 N m. [Nativer Vergleich am Gummiring](../../tyres/output/febio-m5-roll-bench/ring/native-64-3200/reference-verification.json)

```powershell
python -B tyres/febio/build_transient.py --model tyres/scenarios/febio/synthetic_rolling_ring.json --out tyres/output/febio-native-ring --sectors 64 --profile-intervals 2 --angular-speed 20 --road-y 2 --mu 0 --frictionless-road-normal --ramp-s 0.04 --hold-s 0.6754424205218055 --dt-s 0.0032 --rhoi 0.5
python -B tyres/febio/run_rolling.py --toolchain tyres/output/febio-sport225-20261217/toolchain --plugin tyres/output/febio-m5-profile-build/tyre_m0.dll --model tyres/scenarios/febio/synthetic_rolling_ring.json --out tyres/output/febio-ale-ring --mesh-profile tiny --sectors 64 --near-sectors 0 --profile-intervals 2 --angular-speed 20 --road-y 2 --mu 0
```

### Stand der M5-Abnahme

Im kombinierten Funktionsfall bei 6,10 m/s, −1 % Längsschlupf und +1° Schräglauf wird die Auflösung in zwei Richtungen separat verändert. Druck, Temperatur, Plattenzustellung und vorgegebene Rollkinematik bleiben für beide Vergleiche gleich. Die Kraftänderung enthält dadurch auch den Netzeinfluss auf die aus der Zustellung resultierende Radlast.

| Verfeinerte Richtung | Fx | Fy | Fz | Mx | My | Mz |
|---|---:|---:|---:|---:|---:|---:|
| Umfang 12 → 24 Sektoren, gleiches Profil | 22,43 % | 4,84 % | 4,86 % | 3,64 % | 22,96 % | 19,58 % |
| Umfang 24 → 36 Sektoren, gleiches Profil | 7,39 % | 4,99 % | 0,58 % | 4,99 % | 7,29 % | 9,00 % |
| Umfang 36 → 48 Sektoren, gleiches Profil | 1,56 % | 1,23 % | 0,11 % | 1,14 % | 1,58 % | 0,51 % |
| Querschnitt 2 → 12 Basisintervalle bei 24 Umfangssektoren | 12,38 % | 0,53 % | 8,25 % | 0,58 % | 12,37 % | 7,90 % |
| Querschnitt 12 → 24 Basisintervalle bei 24 Umfangssektoren | 19,93 % | 7,13 % | 4,33 % | 6,93 % | 19,79 % | 2,15 % |
| Querschnitt 24 → 48 Basisintervalle bei 24 Umfangssektoren | 6,27 % | 1,15 % | 1,99 % | 1,12 % | 6,36 % | 4,71 % |

Die Werte beziehen sich jeweils auf das feinere Netz. Die gleichzeitige Verfeinerung beider Richtungen hatte für `Fx` 12,82 % ergeben, weil sich Teile der beiden Effekte in diesem Versuch aufheben. Die Entwicklungsziele betragen 3 % für Kräfte und 5 % für Momente. M5 braucht weitere Netzstufen, Kennlinien bei mehreren Lasten und Drücken sowie die eingeschwungene native Referenz. [Erster Umfangsvergleich](../../tyres/output/febio-m5-combined-angular-02/angular-comparison.json) · [Zweiter Umfangsvergleich](../../tyres/output/febio-m5-combined-angular-36-01/angular-comparison.json) · [Erster Profilvergleich](../../tyres/output/febio-m5-combined-angular-02/profile-comparison.json) · [Zweiter Profilvergleich](../../tyres/output/febio-m5-combined-profile-24-01/profile-comparison.json)

Bei getrennter Kontaktverfeinerung auf acht Unterteilungen in beiden Netzen ändern sich von 12 auf 24 Umfangssektoren `Fx` um 20,95 %, `Fz` um 5,25 % und `Mz` um 31,19 %. Die Umfangsauflösung bleibt auch bei gleicher, separat geprüfter Kontaktintegration eine eigene Einflussgröße. [Umfangsvergleich mit acht Kontaktunterteilungen](../../tyres/output/febio-m5-combined-angular24-contact8-01/angular-comparison.json) · [Profilvergleich 24 → 48](../../tyres/output/febio-m5-combined-profile-48-01/profile-comparison.json)

Von 24 auf 36 Sektoren bei acht Kontaktunterteilungen liegen alle drei Kräfte unter 3 % und die Momente `Mx` und `My` unter 5 %. Für `Mz` beträgt die Abweichung 6,57 % beziehungsweise 3,05 N m. [Umfangsvergleich 24 → 36 mit acht Kontaktunterteilungen](../../tyres/output/febio-m5-combined-angular36-contact8-01/angular-comparison.json)

Von 36 auf 48 Sektoren hält der kombinierte Fall mit der ursprünglichen Kontaktintegration alle Entwicklungsgrenzen ein. Der größte Kraftunterschied beträgt 1,56 %, der größte Momentenunterschied 1,58 %. Mit acht Kontaktunterteilungen ist der Umfangsvergleich ebenfalls bestanden. Die maximalen Abweichungen betragen 1,17 % bei `Fx` und 1,18 % bei `My`. Der Nachweis gilt für diesen Betriebspunkt bei identischer Profilauflösung. [Umfangsvergleich 36 → 48](../../tyres/output/febio-m5-combined-angular-48-02/angular-comparison.json) · [Umfangsvergleich 36 → 48 mit acht Kontaktunterteilungen](../../tyres/output/febio-m5-combined-angular48-contact8-01/angular-comparison.json)

Im selben kombinierten Betriebspunkt bestand ein Umfangsvergleich bei 24 gleichmäßig verteilten Sektoren im Latsch und geändertem Netz außerhalb des Latschs. Mit 12 statt 24 Sektoren außerhalb des Latschs sank die Knotenzahl von 5 760 auf 4 320. Die größten Abweichungen lagen bei 2,88 % für Kräfte und 2,92 % für Momente. Beide Läufe verwendeten zwei Basisintervalle im Profil. Die Prüfung derselben Umfangsverteilung bei 24 Profilintervallen läuft. [Vergröberung außerhalb des Latschs](../../tyres/output/febio-m5-recovery-20261220/attempt-04/radial-angular-local/angular-comparison.json)

Bei 36 Umfangssektoren und acht Kontaktunterteilungen veränderte eine reine Profilverfeinerung von 2 auf 24 Basisintervalle die Längskraft um 33,20 %, die Radlast um 13,28 % und das Achsmoment um 32,95 %. Die Radlast sank bei gleicher Zustellung von 4,51 auf 3,98 kN. Die Profilauflösung ist damit ein eigener Abnahmepunkt, auch wenn die Umfangsverfeinerung bei festem grobem Profil bereits innerhalb der Entwicklungsgrenzen liegt. [Profilvergleich bei 36 Umfangssektoren](../../tyres/output/febio-m5-combined-angular36-profile24-contact8-01/profile-comparison.json)

Die Nachintegration am verformten 24er-Profil reproduziert seine Radlast bis auf 2·10⁻⁶ N. Die tragenden Facetten liegen in der normierten Profilkoordinate zwischen 0,375 und 0,625. Der Schnitt der verformten Facetten mit der Straße ergibt rund 88,9 mm belastete Breite. Daraus folgt ein weiterer Kandidat mit acht Basisintervallen und lokaler sechsfacher Teilung zwischen `s = 0,40` und `s = 0,60`. Er verwendet 7 560 statt 9 072 HEX8-Elemente. Seine Profilabstände auf den tragenden Facetten sind höchstens so groß wie im durchgehend feinen Netz. Die zugehörige Gleichgewichtslösung läuft. [Nachintegration und Profilauswahl](../../tyres/output/febio-m5-width-audit/result.json)

Der Kandidat mit zwei Basisintervallen und lokaler Profilverfeinerung beendet denselben radialen Betriebspunkt regulär. Die Reaktionsbilanz schließt innerhalb von 2,32·10⁻⁷ N und 7,97·10⁻⁸ N m. Gegen das globale 24er-Profil ändern sich bei identischer Kontaktintegration die Radlast um 8,90 % und das Rückstellmoment um 12,66 %. Das Netz aus acht Basisintervallen mit lokal feinerer Teilung ist der nächste Kandidat. [Profilvergleich mit zwei Basisintervallen](../../tyres/output/febio-m5-profile-restart-20261220/restart/radial-profile2-local/comparison-to-reference.json)

In der Nachintegration der beiden globalen radialen Profile ändern acht auf 16 Querunterteilungen bei jeweils festem Rollzustand alle sechs Komponenten um höchstens 0,28 %. Bei gemeinsamer achtfacher Querunterteilung verbleiben im Vergleich der beiden Knotenstände 38,60 % Differenz in der Längskraft und 19,46 % in der Radlast. Die Ursache liegt damit auch in der Auflösung des verformten Querschnitts. Die gekoppelten Vergleichsläufe prüfen vier gegen acht Querunterteilungen am 24er-Profil. [Nachintegration am Radialreifen](../../tyres/output/febio-m5-radial-profile-diagnosis-20261220/audit.json)

Über die fünf Sturzpunkte von −4° bis +4° reicht der tragende radiale Latsch insgesamt von etwa `s = 0,299` bis `s = 0,701`. Mit der schmalen Feinzone `s = 0,40` bis `s = 0,60` tragen bei +4° rund 21,46 % der Normallast auf Profilintervallen, die gröber sind als im globalen 24er-Profil. Ein Kandidat mit zwölf Basisintervallen und lokaler Halbierung zwischen `s = 0,35` und `s = 0,65` reduziert diesen Anteil in der Nachintegration auf höchstens 0,0661 % über alle ausgewerteten Knotenstände. Er verwendet 8 064 statt 9 072 HEX8-Elemente. Der gekoppelte Vergleich bei Sturz ist der nächste Nachweis für dieses Netz. [Radiale Sturz- und Lastprüfung](../../tyres/output/febio-m5-radial-camber-audit-20261220/audit.json)

`check_m5.py` fasst die numerische Abnahme zusammen. Die [Evidenzdatei](../../tyres/output/febio-m5-gate-01/evidence.json) enthält unter `tyres` je Konstruktion den `handling`-Ordner und die Vergleichsberichte in `mesh`. `native` enthält die Pfade der nativen Referenzberichte. Die Umfangs- und Profilberichte müssen sich auf denselben vollständigen Kennliniensatz beziehen und dieselbe geprüfte Kontaktauflösung verwenden. Die native Referenz braucht einen bestandenen Vergleich mit der stationären Lösung sowie die getrennten Zeit- und Netzprüfungen. Mit der bisherigen Evidenz steht die Abnahme für beide Konstruktionen aus. [Aktueller Abnahmebericht](../../tyres/output/febio-m5-gate-01/verification.json)

```powershell
python -B tyres/febio/validation/check_m5.py tyres/output/febio-m5-gate-01/evidence.json --report tyres/output/febio-m5-gate-01/verification.json
```

`run_handling.py` akzeptiert dieselben Netzparameter `--sectors`, `--near-sectors` und `--profile-intervals` wie der Einzelfall. `compare_rolling_mesh.py --coarse <grob> --fine <fein> --axis angular` verlangt zwei verschiedene Umfangsnetze mit demselben Querschnitt. `--axis profile` prüft die Verfeinerung über den Querschnitt. Mit `--batch` lässt sich für jede im Szenario benannte Kennlinie die größte punktweise Abweichung auf ihren maximalen Referenzwert beziehen. Bei zu kleinem Referenzmaximum gilt eine absolute Toleranz.

Mit `--vertical-load <N>` prüft der Einzelvergleich auch ein Paar mit separat eingestellten Plattenzustellungen. Beide gemessenen Radlasten müssen innerhalb von 0,5 % desselben Sollwerts liegen. Alle übrigen Betriebseingaben bleiben für den Vergleich gleich.

Bei einer Zielradlast von 3 973,49 N lagen die tatsächlichen Radlasten im Profilvergleich bei 3 979,25 und 3 973,49 N. Die Abweichung von `Fx` sank bei diesem Vergleich von 19,93 % auf 8,72 % und blieb damit über der Toleranz von 3 %. [Profilvergleich bei gleicher Radlast](../../tyres/output/febio-m5-combined-matched-load-01/matched-load-comparison.json)

`--refine-profile-range 0.28 0.72 2` halbiert die Profilintervalle zwischen den normierten Profilkoordinaten 0,28 und 0,72. Profilstützpunkte und Lagenbegrenzungen bleiben erhalten. Im exportierten Netz steigt die Anzahl der Profilstationen bei unverändertem Reifenvolumen von 25 auf 35. So lässt sich der Laufstreifen in Profilrichtung verfeinern und der Einfluss getrennt von der Umfangsauflösung prüfen. Die Kraftprüfung dieser Netzvariante steht aus. [Lokal verfeinertes Netz](../../tyres/output/febio-m5-local-profile-deck-01/mesh.json)

Eine zweite Variante mit 24 Profilintervallen und lokaler Halbierung zwischen `s = 0,25` und `s = 0,75` bestand im kombinierten Fall bei 24 Umfangssektoren den Vergleich mit der globalen Profilverfeinerung auf 48 Intervalle. Sie verwendet 10 944 statt 11 712 Knoten. Der größte Kraftunterschied beträgt 1,60 %, der größte Momentenunterschied 3,54 %. Beide Läufe verwenden die ursprüngliche Kontaktintegration. [Vergleich lokale gegen globale Profilverfeinerung](../../tyres/output/febio-m5-combined-profile-local-01/comparison-to-global-profile.json)

`--contact-angular-subdivisions 4` vervierfacht die Zahl der Integrationspunkte in Rollrichtung je Kontaktfacette bei gleichem FE-Netz. `compare_rolling_mesh.py --axis contact` wertet diesen Einfluss separat aus. Im analytischen Haftversuch auf dem Ring sank die Abweichung vom kontinuierlichen Reibkraftintegral bei einfacher, doppelter und vierfacher Kontaktintegration von 12,5 auf 6,25 und 3,125 %. Alle sieben Kontakt- und Tangentenprüfungen bestanden gegen die diskret erwarteten Werte. Beim verformbaren Ring änderte die vierfache Unterteilung die Normalkraft um 0,07 % und die tangentialen Kräfte um rund 12 %. [Kontaktintegration am analytischen Prüfring](../../tyres/output/febio-m5-gauss-quadrature-01/report.json) · [Verformbarer Ring](../../tyres/output/febio-m5-gauss-flexible-01/report.json)

Im kombinierten Reifenfall bei 12 Umfangssektoren änderte allein die vierfache Kontaktintegration `Fx` um 9,51 %, `Fy` um 4,68 %, `Fz` um 0,15 % und `Mz` um 17,12 %. Beim Schritt von vier auf acht Unterteilungen lagen alle sechs Kräfte und Momente innerhalb der Toleranzen. Die größten Abweichungen betrugen 1,49 % bei `Fx` und 1,53 % bei `My`. Für die weitere FE-Netzprüfung dient dieselbe Kontaktintegration auf beiden Netzen. Die berechnete Reibungsleistung änderte sich von 109,78 auf 147,61 W. Die spätere thermische Prüfung braucht dafür einen eigenen Konvergenznachweis. [Kontaktvergleich 1 → 4](../../tyres/output/febio-m5-combined-contact-4-01/contact-comparison.json) · [Kontaktvergleich 4 → 8](../../tyres/output/febio-m5-combined-contact-8-01/contact-comparison.json)

Beim kompakten Reifen überschritten vier auf acht Umfangsunterteilungen die Entwicklungsziele für `Fx` mit 4,59 % und `Mz` mit 5,32 %. Der nächste Schritt von acht auf 16 Unterteilungen hielt bei diesem Betriebspunkt alle sechs Grenzwerte ein. Die größten Abweichungen betrugen 2,57 % bei `Fx` und 2,55 % bei `My`. [Kompakter Reifen 4 → 8](../../tyres/output/febio-m5-compact-contact-8-01/contact-comparison.json) · [Kompakter Reifen 8 → 16](../../tyres/output/febio-m5-compact-contact-16-01/contact-comparison.json)

Bei festgehaltener Kontaktintegration mit 16 Unterteilungen veränderte die Verfeinerung von 12 auf 24 Umfangssektoren am kompakten Reifen `Fx` um 28,30 %, `Fz` um 6,02 % und `Mz` um 47,64 %. Die bestandene Kontaktprüfung belegt die Auflösung innerhalb der Facetten. Für das Umfangsnetz selbst sind weitere Stufen erforderlich. [Umfangsprüfung am kompakten Reifen](../../tyres/output/febio-m5-compact-angular24-contact16-01/angular-comparison.json)

Von 24 auf 36 Umfangssektoren sinkt die Abweichung des Rückstellmoments `Mz` auf 0,19 %. Die Längskraft `Fx` und das Achsmoment `My` ändern sich noch um 5,61 % und 5,55 %. Das Kippmoment `Mx` ändert sich um 1,19 %. Die nächste Stufe prüft 48 Umfangssektoren mit demselben Profil und 16 Unterteilungen der Kontaktintegration. [Umfangsvergleich 24 → 36](../../tyres/output/febio-m5-recovery-20261220/attempt-04/compact-angular36/angular-comparison.json)

Bei 24 Umfangssektoren änderte die Profilverfeinerung von 2 auf 12 Basisintervalle die Radlast des kompakten Reifens um 7,82 % und das Rückstellmoment um 6,68 %. Längs- und Seitenkraft lagen bei 2,60 % und 2,48 %. Die Zustellung blieb für beide Rechnungen gleich. [Profilvergleich am kompakten Reifen](../../tyres/output/febio-m5-recovery-20261220/attempt-04/compact-profile12/profile-comparison.json)

Von 12 auf 24 Basisintervalle ändern sich am selben Betriebspunkt die Längskraft um 12,27 %, die Radlast um 4,10 %, das Achsmoment um 12,23 % und das Rückstellmoment um 8,00 %. Damit liegt auch dieser Schritt oberhalb der Entwicklungsgrenzen von 3 % für Kräfte und 5 % für Momente. Die drucktragenden Flächen des Ausgangsnetzes reichen bei Sturz zwischen −4° und +4° insgesamt von etwa `s = 0,298` bis `s = 0,702`. Bei der Wahl des lokalen Feinbereichs ist diese Verschiebung über den Sturzbereich zu berücksichtigen. [Profilvergleich 12 → 24](../../tyres/output/febio-m5-compact-angular24-profile24-contact16-01/profile-comparison.json) · [Latschbreite bei Sturz](../../tyres/output/febio-m5-width-audit/compact.json)

Am kompakten Reifen ist der Unterschied der Radlast bereits am Ende der statischen Zustellung vorhanden. Dort ergeben sich 3 283,60 N bei zwölf und 3 150,56 N bei 24 Basisintervallen. Eine Nachintegration an den jeweils festgehaltenen Knoten des Rollzustands zeigt eine Abhängigkeit von der Querquadratur. Vier statt einer Querunterteilung ändern die Normalkraft beim 12er-Profil um +12,61 % und beim 24er-Profil um −0,87 %. Der reine Profilvergleich mit einer Querunterteilung ist deshalb für die Netzabnahme zu empfindlich gegenüber der Kontaktintegration. Für die Abnahme entscheidet der neue Gleichgewichtslauf mit verfeinerter Querquadratur. [Rekonstruktion des Kontaktintegrals](../../tyres/output/febio-m5-profile-diagnosis-20261220/audit.json)

Der kompakte Kandidat mit zwölf Basisintervallen und lokaler Halbierung zwischen `s = 0,375` und `s = 0,625` verwendet 5 712 statt 6 384 HEX8-Elemente. Bei unveränderter Kontaktintegration sinkt seine Längskraftabweichung gegenüber dem globalen 24er-Profil auf 1,99 %. Seitenkraft, Radlast und Rückstellmoment liegen mit 3,91 %, 3,39 % und 7,09 % weiterhin oberhalb der jeweiligen Grenze. Der nächste gekoppelte Vergleich verwendet auf beiden Netzen acht Querunterteilungen. [Vergleich des kompakten lokalen Profils](../../tyres/output/febio-m5-recovery-20261220-evening-01/compact-profile12-local/profile-comparison.json)

`--contact-profile-subdivisions` verfeinert die Kontaktintegration quer zur Rollrichtung. Jeder Querintegrationspunkt behält eine eigene Haft- und Gleithistorie entlang des Umfangs. `compare_rolling_mesh.py --axis contact-profile` prüft diese Auflösung bei unverändertem FE-Netz und gleicher Integration in Rollrichtung. In einer Nachintegration am unveränderten verformten Gummiring stieg die Normalkraft von 190,64 N bei einer Querunterteilung auf 227,29 N bei acht. Bei 64 Querunterteilungen ergaben sich 226,81 N. Alle drei Werte verwenden dieselbe Referenzfläche und denselben Knotenstand. Eine Integration auf die projizierte aktuelle Straßenfläche ergibt bei 64 Unterteilungen 194,26 N. Beide Effekte lassen sich dadurch getrennt untersuchen. [Nachintegration am Gummiring](../../tyres/output/febio-m5-reversed-slip/diagnostics.json)

Nach erneutem Lösen des Gleichgewichts ergaben eine, vier und acht Querunterteilungen am Ring 190,64, 192,55 und 193,12 N Normalkraft. Von vier auf acht Unterteilungen blieben die größten Änderungen bei 0,30 % für Kräfte und 0,27 % für Momente. Die Zahl der Integrationspunkte im Kontakt und die maximale Eindringung änderten sich. Zehn Prüfungen am ebenen Streifen und elf Sturzfälle einschließlich teils offener Querstreifen bestätigten Kräfte, Momente, Knotenverteilung und Tangente gegen die vorgeschriebene Analytik. [Gelöster Querauflösungsvergleich](../../tyres/output/febio-m5-ale-ring-slip-profile8-01/contact-profile-comparison.json) · [Ebener Streifen](../../tyres/output/febio-m5-profile-quadrature-fixture-01/report.json) · [Sturzfälle](../../tyres/output/febio-m5-profile-quadrature-camber-01/report.json)

Im Kennlinienpunkt mit 3 % Bremsschlupf und 2° Schräglauf hielt der kompakte Reifen beim Schritt von zwei auf vier Querunterteilungen alle Entwicklungsgrenzen ein. Die größten Abweichungen betrugen 1,75 % für Kräfte und 1,70 % für Momente. Beim Radialreifen änderte sich das Rückstellmoment zunächst um 5,92 %. Beim anschließenden Schritt von vier auf acht Querunterteilungen lagen alle Kräfte innerhalb von 0,38 % und alle Momente innerhalb von 1,27 %. Die separat geprüfte Verdopplung der Unterteilungen in Rollrichtung bestand mit vier Querunterteilungen bei beiden Konstruktionen. [Kompakter Reifen quer](../../tyres/output/febio-m5-sweep-compact-contact-profile-proof-01/contact-profile-comparison.json) · [Radialreifen quer 2 → 4](../../tyres/output/febio-m5-sweep-radial-contact-profile-proof-01/contact-profile-comparison.json) · [Radialreifen quer 4 → 8](../../tyres/output/febio-m5-sweep-radial-contact-profile8-01/contact-profile-comparison.json) · [Kompakter Reifen in Rollrichtung](../../tyres/output/febio-m5-sweep-compact-contact-proof-01/contact-comparison.json) · [Radialreifen in Rollrichtung](../../tyres/output/febio-m5-sweep-radial-contact-proof-01/contact-comparison.json)

Mit acht Querunterteilungen bestand der Radialreifen auch den separaten Schritt von vier auf acht Unterteilungen in Rollrichtung. Der größte Kraftunterschied beträgt 0,85 %, der größte Momentenunterschied 0,88 %. Damit bestehen in diesem Betriebspunkt die Vergleiche für acht Unterteilungen in beiden Richtungen. [Radialreifen in Rollrichtung bei acht Querunterteilungen](../../tyres/output/febio-m5-sweep-radial-contact-at-profile8-01/contact-comparison.json)

Das [synthetische Kennlinienszenario](../../tyres/scenarios/febio/synthetic_handling_sweep.json) enthält 34 Punkte für beide Konstruktionen. Es deckt Längsschlupf bis ±6 %, Schräglauf und Sturz bis ±4°, kombinierten Schlupf und weitere Betriebsbedingungen bei 37 mm Zustellung, 230 kPa Überdruck oder 9,15 m/s ab. `--reference-radius-m` übernimmt den effektiven Rollradius der jeweiligen Konstruktion als Vorgabe. Ein Punkt kann bei Bedarf seinen separat bestimmten Rollradius angeben. Für einen Netzvergleich werden an beiden Netzen dieselben Rollradien und Eingaben verwendet.

`run_handling.py --reuse-footprint` rechnet Inflation und statischen Latsch pro Kombination aus Druck, Temperatur, Zustellung und Sturz einmal. Die Rollfälle übernehmen eine eigene Kopie dieses Zustands und ihre jeweiligen Bandgeschwindigkeiten. Einzelne Betriebspunkte und Gruppen mit fehlendem Archiv laufen über den durchgehenden Rechenweg. Die Neustartfälle führen die numerischen Protokolle fort. Die XPLT-Datei enthält die statischen Schritte aus dem Archiv. Am Prüfring stimmten Verschiebungen und Reaktionen zwischen durchgehendem und wiederaufgenommenem Lauf exakt überein. Am kompakten Reifen bei ±1° Schräglauf betrug die größte Abweichung 2,3·10⁻¹⁰ N bei den Kräften und 6,1·10⁻¹¹ N m bei den Momenten. [Ringprüfung](../../tyres/output/febio-m5-footprint-reuse-01/report.json) · [Vergleich am kompakten Reifen](../../tyres/output/febio-m5-reuse-footprint-compact-01/reuse-verification.json)

`run_handling.py --resume-from <vorheriger Lauf> --out <neuer Ordner>` übernimmt abgeschlossene Betriebspunkte und fertig gespeicherte Latschzustände in einen neuen Kennlinienlauf. `handling-request.json` sichert die Rechnungseingaben, die Solver- und Plugin-Dateien sowie den Code für den Deckaufbau per Prüfsumme ab. Der Lauf berechnet die fehlenden Punkte und erzeugt die gemeinsame `handling.csv` und den Kennlinienbericht. Die Liste `reused_points` nennt die übernommenen Punkte. Im FEBio-Vergleich am Prüfring wurde ein Punkt übernommen und einer aus der archivierten Aufstandsfläche berechnet. Beide Zeilen stimmen in jeder Spalte mit dem durchgehenden Lauf überein. [Prüfung der Kennlinien-Wiederaufnahme](../../tyres/output/febio-m5-batch-resume-proof-02/verification.json)

Alle 34 Decks wurden je Konstruktion aufgebaut. Zwei ergänzende Rechenfälle sind bereits konvergiert. Der Radialreifen bei 230 kPa Überdruck und −1° Schräglauf lieferte 5 025,50 N Radlast. Der kompakte Reifen bei 37 mm Zustellung und +1° Schräglauf lieferte 5 103,18 N. Beide Kraftbilanzen schließen innerhalb von 1,2·10⁻⁸ N. [Druckvariante](../../tyres/output/febio-m5-operating-points-01/radial/handling.csv) · [Lastvariante](../../tyres/output/febio-m5-operating-points-01/compact/handling.csv)

Auf den Ausgangsnetzen mit je zwölf Umfangssektoren sind inzwischen alle 68 Kennlinienpunkte berechnet. Die Radlasten reichen beim Radialreifen von 4,03 bis 5,53 kN und beim kompakten Reifen von 3,22 bis 5,14 kN. Die maximale Abweichung in der Kraftbilanz beträgt 3,50·10⁻⁵ N. Je 30 Punkte verwendeten ein gemeinsames Latscharchiv ihrer Lastgruppe. Diese Kennlinien bilden die Ausgangsstufe für den Vergleich der feineren Netze. [Radialreifen](../../tyres/output/febio-m5-sweep-radial-baseline-01/handling.csv) · [Kompakter Reifen](../../tyres/output/febio-m5-sweep-compact-baseline-01/handling.csv)

Am Radialreifen zeigen alle sieben Längsschlupfpunkte zusammen eine maximale Längskraftabweichung von 28,42 % des Spitzenwerts auf dem 36er-Umfangsnetz. Beide Netze verwenden das gleiche grobe Profil und dieselbe Kontaktintegration. Dieser Umfangsschritt überschreitet damit bereits in der vollständigen Längsschlupfkurve die Abnahmegrenze. Die Fortsetzung des Kennlinienlaufs übernimmt zehn anhand der Decks, Protokolle und Reaktionsbilanzen geprüfte Punkte sowie drei Aufstandsflächen. [Teilauswertung](../../tyres/output/febio-m5-recovery-20261220-evening-01/radial-angular36-partial-comparison.json)

Alle 68 Punkte erfüllen die integrierte Coulomb-Grenze und liefern nichtnegative Reibungsleistung. Die Kraftreihenfolge um den Nennnullpunkt stimmt für Längs- und Querschlupf. Bei nominell null Längsschlupf bleiben Achsmomente von 74,63 N m am Radialreifen und −53,92 N m am kompakten Reifen. Für die Netzvergleiche dient je Reifen ein fester Bezugsradius. Der Freilauf erfordert einen eigenen Abgleich der Drehzahl gegen das Achsmoment. [Prüfung des Radialreifens](../../tyres/output/febio-m5-sweep-radial-baseline-01/baseline-verification.json) · [Prüfung des kompakten Reifens](../../tyres/output/febio-m5-sweep-compact-baseline-01/baseline-verification.json)

Der Freilaufabgleich der Ausgangsnetze ergibt bei 6,10 m/s einen effektiven Rollradius von 319,591 mm für den Radialreifen und 304,134 mm für den kompakten Reifen. Die Restmomente betragen −0,000024 N m und +0,001549 N m. Die zugehörigen Radlasten liegen bei 4,288 und 3,388 kN. Die Werte gelten für die Ausgangsnetze und den jeweiligen Betriebspunkt. [Freilauf Radialreifen](../../tyres/output/febio-m5-sweep-radial-free-rolling-01/report.json) · [Freilauf kompakter Reifen](../../tyres/output/febio-m5-sweep-compact-free-rolling-01/report.json)

Die native Referenz erlaubt mit `--road-x` und `--camber-deg` auch seitliche Bandfahrt auf einer geneigten Straße. Bei 2° Sturz und 0,10646 m/s Soll-Quergeschwindigkeit blieb die gemessene normale Bandgeschwindigkeit unter 10⁻¹⁴ m/s. Die bei konstanter Geschwindigkeit ausgewerteten Tangentialgeschwindigkeiten und die Raddrehzahl wichen um höchstens 0,088 % von den Vorgaben ab. Die reibungsfreie tangentiale Spitzenreaktion betrug 5,92·10⁻¹⁰ N. [Kinematik- und Kraftprüfung](../../tyres/output/febio-m5-native-camber-motion-01/reference-verification.json)

Für längere stationäre Rechnungen legt `--checkpoint-stride 8` regelmäßig ein FEBio-Archiv `state.dmp` ab. `--timeout-s` begrenzt die Laufzeit je Solveraufruf. Die Einstellung `--linear-threads` setzt die Workerzahl für SuperLU und für dessen OpenMP-Parallelisierung. Beim elastischen Ring blieben Kräfte und Momente im Vergleich zwischen einem und vier Threads bis auf Rundungsfehler gleich. [Threadvergleich](../../tyres/output/febio-m5-omp-01/report.json)

Beim Start eines nativen Decks kann FEBio mit `-dump_stride=8 -dump=1 state.dmp` Sicherungspunkte schreiben. Der Export erzeugt dazu `resume.feb`. Für die Wiederaufnahme einer unterbrochenen nativen Rechnung im Arbeitsverzeichnis des Decks `febio4.exe -config config.xml -r resume.feb` aufrufen. Die Datei initialisiert die mathematischen Laststeuerungen erneut. Der direkte Aufruf mit dem Archiv allein führte im dynamischen Blocktest und am Reifen zu einem Speicherzugriffsfehler. Mit der Restart-Datei stimmen im Blocktest alle protokollierten Endwerte mit der durchgehenden Rechnung überein. Am Reifen wurden die ersten Inkremente nach der Wiederaufnahme berechnet. [Blockprüfung](../../tyres/output/febio-m5-restart-controller-01/math/controller_restart/resume.feb) · [Wiederaufnahme am Reifen](../../tyres/output/febio-m5-native-long-resumed-03/console.txt)

## M1 ausführen

```powershell
python -B tyres/febio/build_static.py --model tyres/scenarios/febio/synthetic_radial.json --mesh-profile smoke --out tyres/output/febio-static-synthetic
```

`model.feb` enthält Aufpumpen und anschließenden reibungsfreien Plattenkontakt bei vorgegebenem Weg. `mesh.json` dokumentiert die Knoten und Elemente des Reifens, die Materialzonen, die Betriebsbedingungen und den SHA-256-Wert der Modelldatei. Die erzeugten FEBio-Decks verwenden das native Festkörpermodul und die Dreifelddomäne.

Der Querschnitt verläuft von Wulst zu Wulst. `inner_m` und `outer_m` geben pro Station jeweils Axialposition und Radius in Metern an. `s` ist die dimensionslose Profilkoordinate. Die Lagen folgen von innen nach außen. Jede Lage belegt einen Anteil der lokalen Wanddicke. `start_s` und `end_s` markieren die Lagenenden. Außerhalb dieser Grenzen füllt die angegebene Gummimischung das Volumen derselben Zone. Fasern werden über Winkel zur lokalen Umfangsrichtung und effektive Zugsteifigkeit parametrisiert. Die Dichte ist die effektive Dichte der jeweiligen Zone samt Verstärkung.

Der synthetische Reifen verwendet eine montierte drucklose Eingabekontur und feste Wülste. Die Temperatur ist für jeden Versuch vorgegeben. Mehrere Materialstützpunkte werden linear interpoliert. Die synthetischen Materialwerte dienen der numerischen Verifikation. Kraft- und Momentenkennfelder eines konkreten Reifens erfordern Messdaten.
