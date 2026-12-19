# Quellen zur FEBio-Reifenimplementierung

Quellenstand 19.12.2026. Detailergebnisse, Rechenaufrufe und Grenzen der Prüfungen sind im [FEBio-Arbeitsablauf](../docs/tyre/febio_rolling.md) dokumentiert.

| Quelle | Verwendung |
|---|---|
| [FEBio v4.13](https://github.com/febiosoftware/FEBio/releases/tag/v4.13) und [Plugin-Dokumentation](https://febiosoftware.github.io/febio-docs/user/chapter9/9.1-using-plugins/) | Host-Version, Plugin-Registrierung und Abgrenzung zur nativen Festkörperrechnung |
| [FEBio v4.13 `FENewtonSolver.cpp`](https://github.com/febiosoftware/FEBio/blob/v4.13/FECore/FENewtonSolver.cpp#L186-L209) und [`FESolver.cpp`](https://github.com/febiosoftware/FEBio/blob/v4.13/FECore/FESolver.cpp#L318-L339) | Lokalen Quellstand am 19.12.2026 geprüft. Die dynamische Kontaktmatrix wird vor der jeweiligen Tangentenreformation aufgebaut. Darauf beruht das Profil über aktuell geschlossene Facetten. |
| [FEBio v4.13 `FEFacet2FacetSliding.cpp`](https://github.com/febiosoftware/FEBio/blob/v4.13/FEBioMech/FEFacet2FacetSliding.cpp#L560-L574), [`FESlidingElasticInterface.cpp`](https://github.com/febiosoftware/FEBio/blob/v4.13/FEBioMech/FESlidingElasticInterface.cpp#L575-L643) und [`FESlidingInterface.cpp`](https://github.com/febiosoftware/FEBio/blob/v4.13/FEBioMech/FESlidingInterface.cpp#L602-L657) | Lokalen Quellstand am 19.12.2026 geprüft. Facettenkontakt verwendet die Straßennormale für die reibungsfreie Kontrollrechnung. Elastischer Gleitkontakt verwendet die Normale des Reifens. Der Knoten-Facetten-Kontakt speichert bei Penalty-Reibung einen Projektionspunkt, dessen Behandlung beim Öffnen vom stationären Kontakt abweicht. |
| [FEBio, Prestrain material](https://febiosoftware.github.io/febio-docs/user/chapter4/4.21-prestrain-material/) und [Guidelines for Using Prestrain](https://febiosoftware.github.io/febio-docs/user/chapter9/9.10-guidelines-for-using-prestrain/) | Lokale Faservordehnung, Materialreferenz und Gleichgewicht vor dem Lastversuch |
| [NASA RP-1351, Basic Mechanics of Laminated Composite Plates](https://ntrs.nasa.gov/citations/19950009349) | Einfluss der Lagenposition auf Dehn- und Biegesteifigkeit |
| [CDTire/3D, User Manual, Abschnitt 7](https://2025.help.altair.com/2025/hwdesktop/hwx/topics/motionview/CDTire_User_Manual_2023.1.1.pdf#page=51) | Strukturierte, parametrierbare Netzfamilie und unabhängige Kontaktauflösung als Vorbild |
| [Abaqus-Theorie zum stationären Transport](https://docs.software.vt.edu/abaqusv2025/English/SIMACAETHERefMap/simathe-c-steadystatetransport.htm) und [Nackenhorst, 2004](https://doi.org/10.1016/j.cma.2004.01.033) | Bewegungsbeschreibung im achsfesten Netz, schwache konvektive Trägheit, Relativgeschwindigkeit am Kontakt |
| [Abaqus-Beispiel eines stationär rollenden Reifens](https://abaqus.uclouvain.be/English/SIMACAEEXARefMap/simaexa-c-rollingtire.htm) | Nullmoment um die Radachse als Kriterium für freien Lauf |
| [Tolpekina und Persson, 2019](https://www.mdpi.com/2075-4442/7/3/20) | Abgrenzung von Gleitreibung, Haftanteil und viskoelastischen Materialverlusten |
| [Behnke und Kaliske, 2015](https://doi.org/10.1016/j.ijnonlinmec.2014.06.014) | Geplante Kopplung der stationären Rollmechanik mit zeitabhängiger Wärmeleitung und getrennten Wärmequellen |
| [KIT-Reifenkraftmessungen](https://doi.org/10.35097/p0rr2jc5wmf0drf8) und [OPARA-Latschdruckmessungen](https://doi.org/10.25532/OPARA-1028) | Kandidaten für spätere Vergleiche mit Messdaten bei übereinstimmender Konstruktion, Geometrie und Betriebsbedingungen |

## Sichtung des KIT-Messarchivs

Am 19.12.2026 lokal geprüft. Das offizielle Archiv war öffentlich abrufbar. Die MD5-Prüfsumme `8fe6695d591f944d0abcd97af3039c8b` stimmt mit der Archivseite überein. Das Archiv mit Lizenz CC BY-NC-SA 4.0 verbleibt im lokalen Ausgabeordner. [Radar4KIT](https://radar.kit.edu/radar/en/dataset/p0rr2jc5wmf0drf8)

- Das Messpaket dokumentiert einen anonymisierten Sommerreifen 205/55 R17 91H auf dem IPS-Innentrommelprüfstand. Der Nenndurchmesser der Trommel beträgt 3,80 m. Die Messdaten decken Längs-, Seiten- und kombinierten Schlupf bei mehreren Radlasten und ausgewählten Sturzstellungen ab.
- Die 32 Messfälle in der TYDEX-W-Konvention enthalten klassierte Kurven für drei Kräfte und zwei Momente. Das Achsmoment und Rohzeitreihen fehlen. TYDEX-H bezieht sich auf die Nabe, TYDEX-W auf den Kontaktpunkt. Die Prozessbeschreibung nennt bereits eine Korrektur bestimmter Größen für die Trommelkrümmung.
- Baugleiche FE-Eingaben für Kordlagen und Gummimischungen fehlen. Angaben zur Felgenbreite, zur Geschwindigkeit und zum Sturz müssen vor einem quantitativen Vergleich geklärt werden. Die Daten eignen sich derzeit zum Vergleichen von Kennlinienformen. Für eine unabhängige Validierung einer konkreten Konstruktion fehlen die zugehörigen Eingaben und eine geprüfte Zuordnung der Bedingungen.
