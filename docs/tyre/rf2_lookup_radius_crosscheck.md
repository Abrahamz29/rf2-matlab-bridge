# Lookup-Profil gegen echte R1-Baseline

Stand 2026-11-22. Reproduzierbar mit
`python -B tyres/tools/compare_r1_lookup_baseline.py`.
Alle 24 Headerwerte, Node-Minima/Maxima und Quellhashes stehen in
`references/rf2-reconstruction/r1_lookup_vs_baseline.json`.

## Exakter Stützpunkt, kein Fit

Für 210000 Pa, 348.15 K und RotationSquared=0 sind die Achsenindizes
`(2,1,0)`. Bei der binär rekonstruierten Reihenfolge Druck langsam,
Temperatur mittel, Rotation schnell ist dies Record **28**.

| Größe | Wert [m] |
|---|---:|
| Maximaler Betrag der zweiten dekodierten Node-Komponente | 0.2898860452187575 |
| tTool-CSV Dynamic Unloaded Radius, unbelastete Fälle | 0.2898860000 |
| Differenz | 0.0000000452187575 |
| Größtes hypot(Node-Komponente 0, Node-Komponente 1) | 0.2977565513714992 |

Diese Übereinstimmung ohne Anpassung stützt die Hypothese, dass die zweite
Profilkomponente hier die radiale Lage trägt. Die Norm beider Profilkoordinaten
liefert dagegen einen deutlich anderen Wert. Ein einzelner Zustand beweist
noch keine allgemeine Runtime-Formel oder universelle Koordinatenkonvention.

Der mittlere Node 34 enthält nach QSA:
`[-5.2416547927803207e-08, -0.2898860452187575,
1.0716689102189611e-08, -0.9998872656723954]`.
Seine TGM-Geometrie vor QSA lautet `(0, -0.2875, 0.0112)`.
Die dekodierten vier Werte sind zwei Profilkoordinaten plus zwei
Richtungskomponenten laut Binäranalyse; sie sind nicht vier Geometrieeingaben.

## Header-Hypothesen und belegte Grenzen

Header 0–2: `(0.5657601635, 0.3300255086, 0.3300263368)`.
Header 5–7: `(0.4451096319, 0.2473120181, 0.2473127389)`.
Die Größenordnung und Struktur passen zu Total-/Ring-Trägheitskomponenten.
Dies ist zunächst ein Zahlenvergleich mit den TGM-Standardträgheiten,
kein alleiniger Nachweis von Feldnamen. Die Standardbedingungen sind nicht
automatisch die hier gewählten Druck-/Temperaturbedingungen.

Header 8–11 sind laut separater Binäranalyse Volumenpolynomkoeffizienten.
Hier ist der konstante Koeffizient 0.02457072490708852; die anderen sind
−1.155712138946593e−8, −3.256992527552072e−12,
−6.295812837903143e−17. Der Vergleich exportiert zusätzlich die Stoffmenge
aus der beobachteten Initialisierungsformel
`n = V0 * (GaugePressure + 101325) / (T * 8.31447215)`.
Dies ist eine Reproduktion der Formel, keine Messung des Luftvolumens.

Die binären Belege stammen aus Dedicated 1.1.3.4, der Lauf aus Mod Mode.
Die Übereinstimmung ist ein erster empirischer Gegencheck über diese
Artefaktgrenze, kein vollständiger Nachweis gleicher Implementierungen.

Quellen: gehashte lokale TGM und CSV im JSON-Bericht; native Belege unter
`references/rf2-reconstruction/dedicated-evidence-index.json`.
