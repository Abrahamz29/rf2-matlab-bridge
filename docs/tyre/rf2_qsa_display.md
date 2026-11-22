# Umfangsreplikation in der tTool-Anzeige

`tyres/reconstruction/qsa_display.py` rekonstruiert die periodische Anzeige-
Aktualisierung des Controllers getrennt vom Strukturlöser. Beleg sind
ModMode `1407dc350` und `1409a4850`; siehe
`references/rf2-reconstruction/qsa-axisymmetric-assembly.md` und den dortigen
lokalen Binärnachweis im Evidenzindex.

Im Symmetriemodus erhöht jeder Controller-Aufruf den Zähler an `+169c`.
Ist dessen niederwertiges Byte durch acht teilbar, ruft der Controller
`9a4850(QSA,0,0)` auf und setzt das Symmetrieflag danach wieder auf eins.
Dies geschieht unabhängig vom QSA-Iterationszähler. Eine Anzeigeaktualisierung
ist deshalb kein weiterer Physikschritt.

Die Funktion verteilt Positionen und Geschwindigkeiten von Sektor null in
alle weiteren Umfangssektoren. Für Winkel `a=(sector*2*pi)/sections` gilt:

```
x' = x
y' = y*cos(a) - z*sin(a)
z' = z*cos(a) + y*sin(a)
```

Sie schreibt keine Kräfte oder Kontaktverläufe. Der dritte Parameter null
unterbindet auch das sonst mögliche Neuberechnen der Bulk-Rotationen. Der
aktive Sektor bleibt unverändert. Die Python-Funktion gibt einen neuen Zustand
und den aktualisierten 32-Bit-Anzeigezähler zurück; der Solverzustand wird nicht
an Ort und Stelle verändert.

Die Tests prüfen Taktung, ausgeschaltete Symmetrie, Zählerüberlauf, Rotation
einschließlich eines von null verschiedenen Z-Anteils und unveränderte
Solverhistorie:

```powershell
python -m unittest tyres.tools.test_qsa_display -v
```

Python verwendet die lokale Mathematikbibliothek für Sinus und Kosinus.
Bitidentität mit der nativen CRT wird nicht behauptet. Der Anzeigezähler wurde
in den bisherigen Speicheraufnahmen nicht erfasst; ein ausgewählter
Expansionszweig erklärt deren Zustand, beweist aber nicht die genaue Anzahl
zwischenzeitlicher Controller-Aufrufe.
