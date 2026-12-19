# Quellen zur FEBio-Reifenimplementierung

Quellenstand 19.12.2026. Detailergebnisse, Rechenaufrufe und Grenzen der Prüfungen sind im [FEBio-Arbeitsablauf](../docs/tyre/febio_rolling.md) dokumentiert.

| Quelle | Verwendung |
|---|---|
| [FEBio v4.13](https://github.com/febiosoftware/FEBio/releases/tag/v4.13) und [Plugin-Dokumentation](https://febiosoftware.github.io/febio-docs/user/chapter9/9.1-using-plugins/) | Host-Version, Plugin-Registrierung und Abgrenzung zur nativen Festkörperrechnung |
| [FEBio, Prestrain material](https://febiosoftware.github.io/febio-docs/user/chapter4/4.21-prestrain-material/) und [Guidelines for Using Prestrain](https://febiosoftware.github.io/febio-docs/user/chapter9/9.10-guidelines-for-using-prestrain/) | Lokale Faservordehnung, Materialreferenz und Gleichgewicht vor dem Lastversuch |
| [NASA RP-1351, Basic Mechanics of Laminated Composite Plates](https://ntrs.nasa.gov/citations/19950009349) | Einfluss der Lagenposition auf Dehn- und Biegesteifigkeit |
| [CDTire/3D, User Manual, Abschnitt 7](https://2025.help.altair.com/2025/hwdesktop/hwx/topics/motionview/CDTire_User_Manual_2023.1.1.pdf#page=51) | Strukturierte, parametrierbare Netzfamilie und unabhängige Kontaktauflösung als Vorbild |
| [Abaqus-Theorie zum stationären Transport](https://docs.software.vt.edu/abaqusv2025/English/SIMACAETHERefMap/simathe-c-steadystatetransport.htm) und [Nackenhorst, 2004](https://doi.org/10.1016/j.cma.2004.01.033) | Bewegungsbeschreibung im achsfesten Netz, schwache konvektive Trägheit, Relativgeschwindigkeit am Kontakt |
| [Abaqus-Beispiel eines stationär rollenden Reifens](https://abaqus.uclouvain.be/English/SIMACAEEXARefMap/simaexa-c-rollingtire.htm) | Nullmoment um die Radachse als Kriterium für freien Lauf |
| [Tolpekina und Persson, 2019](https://www.mdpi.com/2075-4442/7/3/20) | Abgrenzung von Gleitreibung, Haftanteil und viskoelastischen Materialverlusten |
| [Behnke und Kaliske, 2015](https://doi.org/10.1016/j.ijnonlinmec.2014.06.014) | Geplante Kopplung der stationären Rollmechanik mit zeitabhängiger Wärmeleitung und getrennten Wärmequellen |
| [KIT-Reifenkraftmessungen](https://doi.org/10.35097/p0rr2jc5wmf0drf8) und [OPARA-Latschdruckmessungen](https://doi.org/10.25532/OPARA-1028) | Kandidaten für spätere Vergleiche mit Messdaten bei übereinstimmender Konstruktion, Geometrie und Betriebsbedingungen |
