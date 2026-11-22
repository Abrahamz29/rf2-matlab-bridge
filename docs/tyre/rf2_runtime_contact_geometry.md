# Vom Lookup-Profil zum Kontaktpunkt

`runtime_contact_geometry.py` verbindet den geometrischen Teil des
52-Float-Laufzeitdatensatzes mit vorbereiteten Kontaktflächen. Der native
Caller schreibt die interpolierten52 Werte ab `runtime+1020`. Die Geometrie
liest ab `runtime+1080`: Profil `m` besteht damit aus den vier Werten
`24+4*m` bis `27+4*m`, für `m=0..6`.

Diese **sieben Querschnittsprofile** sind unabhängig von den **72 Zellen um
den Umfang**. Jede Umfangszelle besitzt drei Winkelsamples: zwei um jeweils
ein Viertel des Zellabstands versetzte Borsten und einen mittleren Prüfpunkt.
Die Initialisierung `9ae430` erzeugt die Sinus-/Kosinuspaare hierfür. Es handelt
sich nicht um72 zusätzliche Lookup-Achsen oder um drei Borsten pro Kontakt.

Die Funktion `profile_from_runtime52` wählt den Querschnitt; die Funktion
`geometry_sample_pairs` erzeugt die Winkelpaare. `prepare_contact_geometry`
legt die vollständigen Zwischenschritte offen:

1. Float32-Profilwerte in Double erweitern.
2. Verschleißtiefe aus ursprünglicher und verbleibender Dicke bestimmen.
3. Die beiden Profilkoordinaten um die verschleißabhängigen Anteile korrigieren.
4. Aus Ringorientierung und Winkelsamples drei räumliche Versätze berechnen.
5. Vorzeichenbehaftete Tiefen zur vorbereiteten Kontaktebene berechnen.
6. Weltpunkte auf diese Ebene verschieben und die Tangentenbasis bilden.

Die Basis folgt `T1 = normalize(A cross N)` und `T0 = N cross T1`.
Die Normalisierung verwendet einen einmal berechneten Kehrwert und den
nativen `FLT_MIN`-Zusatz. Die Ebenennormale wird nicht nachträglich normiert.
Auch die Additionsreihenfolge der Projektion bleibt erhalten: Zuerst wird der
Ringmittelpunkt zum Versatz addiert, dann folgt die Normalkorrektur.

Das Ergebnis enthält alle drei Tiefen, die Anzahl positiver Tiefen, drei
projizierte Punkte und die Basis. Nur die ersten zwei Punkte gehen in die
Borstenverarbeitung ein. `test_runtime_bristle_dispatch.py` prüft den Anschluss
an die Kontaktaktivierung; die einzelnen Geometrietests prüfen zusätzlich
Winkelzellen, Lookup-Indizes, Verschleiß, gedrehte Koordinaten und eine
Auslöschungssituation, in der die Additionsreihenfolge messbar wird.

```powershell
python -m unittest tyres.tools.test_runtime_contact_geometry tyres.tools.test_runtime_bristle_dispatch -v
```

Die Funktion führt keine Kollisionssuche aus. Ebenennormale, Ebenenkonstante,
Ringzustand und ausgewählte Kontaktindizes bleiben Eingaben. Auch die native
Kontaktanlage/-löschung und der vollständige Kraft-/Wärmezeitschritt sind damit
noch nicht ersetzt. Sinus und Kosinus stammen aus der lokalen Mathematikbibliothek;
ein nativer Trajektorienvergleich steht aus.

Eine erste rein lesende Live-Aufnahme mit `capture_rf2_qsa_snapshot.py
--runtime-contacts` bestätigte am22.11.2026 die504 Datensätze im Pool und
lieferte52 gespeicherte Laufzeitwerte sowie die Ringorientierung. Nach dem
Neuladen waren null Kontakte aktiv; diese Aufnahme validiert deshalb keine
Kontaktprojektion oder Kontaktkräfte. Der kompakte Befund steht in
`references/rf2-reconstruction/r1-native-runtime-layout-20261122.json`.
Die Erfassung prüft Binärhash,69 Profilpunkte, Leerlaufflags, Poolgrenzen,
aktive Indizes und Material-/Geometrieindizes vor dem jeweiligen Lesen.

Nach einmaligem Betätigen von `Run Single Timestep` wurden63 aktive
Kontaktkandidaten erfasst. Ihre126 gepackten Borstenzustände enthielten85 mal
Zustand1 und41 mal Zustand0. Die vollständige wiederholte Aufnahme war
byteidentisch (SHA256 `e52fed6a5cd7a39c935eaa9fc769b3e6136a94645fb654fd05c2541191c69983`).
Die Rekonstruktion aus diesen aktuellen Ring-/Profilwerten liegt mit maximal
`1.39e-17 m` Rest auf der Ebene. Das ist eine Konsistenzprüfung der Projektion,
kein Vergleich mit den nicht gespeicherten nativen Projektions-Zwischenwerten.

Der Zustand entstand mit den bereits eingestellten Laufzeitparametern:
Längsgeschwindigkeit20 m/s, Quergeschwindigkeit3 m/s, Solllast3725 N,
FreeRolling und Thermodynamik an, Verschleiß aus. Kontinuierliche Physik und
automatisierte Tests blieben aus. Es wurde kein TGM gespeichert. Die UI-
Einzelschrittbetätigung allein belegt noch keinen extern gemessenen Zeitschritt.

Reproduzierbare Auswertung:

```powershell
python tyres/tools/analyze_native_contact_geometry.py tyres/output/reconstruction/r1-native-runtime-active1-20261122/qsa-snapshot.json --repeat tyres/output/reconstruction/r1-native-runtime-active1-repeat-20261122/qsa-snapshot.json --out tyres/output/reconstruction/contact-geometry-review.json
```

Der Bericht mit sämtlichen63 Zwischenzuständen steht unter
`references/rf2-reconstruction/r1-native-contact-geometry-20261122.json`.

Quellen und konkrete Adressen:
`references/rf2-reconstruction/runtime-contact-geometry.md`,
`references/rf2-reconstruction/runtime-contact-activation.md` und
`references/rf2-reconstruction/modmode-evidence-index.json`.
