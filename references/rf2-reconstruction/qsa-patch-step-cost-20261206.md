# Patchschrittkosten und ausgelassene Einfederungsstufen

Zwei Laborversuche vom 6. Dezember 2026 nutzten Revision `4563c6f`.
Die Eingaben stammen aus denselben zugelassenen TGM-Quellen und
Startzuständen wie die regulären C-Läufe.

Die analytische Bulk-Tangente wird mit jeder nativen Rotationsaktualisierung
neu aus der gelieferten Netztopologie berechnet. Druck, Kontakt, Linkkräfte,
Regler und Integration laufen weiterhin pro Schritt. Vor den
Konvergenzprüfungen wird die reguläre Kraft ausgewertet. Kurze gepaarte
Läufe am Sport225 und BFGoodrich R1 mit zwei Workern dauerten 13 bis 17 %
kürzer. Im vollständigen Sport225-Test MID / 5 erreichten beide
Verfahren dieselbe Stoppschrittzahl von 12.900. Die Normalkraftdifferenz
betrug −4,17 × 10⁻¹⁰ N. Beim Austausch der einen Beobachtung im
regulären MID-Fall blieben die 7.644 veröffentlichten D-Werte bytegleich.
Über acht Rotationsintervalle mit derselben Matrix stieg die lokale
Abweichung der D-Rohdichte im kurzen MID-Test auf 301 Pa. Vor einer
Freigabe sind die vollständigen Patchketten und Fahrprogramme zu prüfen.
[Methode, Messungen und Reproduktion](../../tyres/output/patch-affine-transient/README.md)

Ein späterer R1-Vergleich endete bei 72.000 Schritten mit 1,5011 N
Restkraft in beiden Varianten oberhalb der Konvergenzschwelle. Die
Normalkraft unterschied sich an den Prüfgrenzen um höchstens
3,75 × 10⁻¹⁰ N. Bei sechs Workern betrug die gemessene Solverzeit
150,81 s regulär und 184,69 s affin. Die affine Hälfte lief zeitweise
parallel zum eingefrorenen Sport225-Kaltlauf.
[Begrenzter R1-Vergleich](../../tyres/output/patch-affine-transient/full-pair-r1.json)

Im zweiten Versuch wurden je Sport225-Patchfall 4, 6 oder 8 von 10
regulär gelösten Einfederungsstufen als Stützstellen behalten. Die
ausgelassenen Positionen und Normalreaktionen wurden durch monotone
kubische Interpolation entlang der Ebenenposition angenähert.
Die 21 Fahrprogramme ergaben diese maximalen Abweichungen für die
Kontaktkraft und das Kontaktmoment, während die übrigen Lookup-Felder
auf dem regulären Stand blieben.

| Gelöste Stufen je Fall | Kraftabweichung | Momentabweichung |
|---:|---:|---:|
| 4 | 999,55 N | 189,72 Nm |
| 6 | 474,30 N | 108,99 Nm |
| 8 | 30,47 N | 9,52 Nm |

In zwei ausgelassenen Stufen aus dem Viererstützraster überschritt die
Restkraft nach 2.500 regulären C-Schritten noch das ursprüngliche
Konvergenzkriterium. Diese Interpolation liefert damit keine Grundlage
zum Einsparen der geprüften Einfederungsstufen.
[Patchvergleich](../../tyres/output/patch-depth-holdout-4563c6f/prepare.json) ·
[Fahrprogramme](../../tyres/output/patch-depth-holdout-4563c6f/drive.json) ·
[C-Nachrechnung](../../tyres/output/patch-depth-holdout-4563c6f/refine.json)
