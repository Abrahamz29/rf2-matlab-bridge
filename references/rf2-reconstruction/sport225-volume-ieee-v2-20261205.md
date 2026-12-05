# QSA-Volumenblend: additive IEEE-Version für die Einpunktgrenze

Stand: 05.12.2026. Neue Funktion
[`lookup_volume_coefficients_ieee`](../../tyres/reconstruction/qsa_volume_ieee_v2.py)
belässt die bisherige `qsa_volume.py` unverändert. Der reproduzierbare
Isolationsvergleich ist
[`audit_sport225_volume_ieee_v2.py`](../../tyres/tools/audit_sport225_volume_ieee_v2.py),
Ausgabe `tyres/output/reconstruction/sport225-volume-ieee-v2-audit-20261205.json`.

Der gepinnte native Pfad in
[`0x14099f260.asm`](../../tyres/output/reconstruction/modmode-runtime/0x14099f260.asm)
(finale Lookup-Schleife etwa Zeilen 3505–3746; der Hash des zugehörigen
C-Decompilats steht in [`qsa_volume_sources.json`](qsa_volume_sources.json))
schreibt Header9–11
zunächst null. Er mischt nur bei positivem MID-R[10] und bei jeweils
positivem ausgewählten Seiten-R[10]. Bei Gleichheit nimmt er die oberen
Fälle 2, 4 und 6. Die drei `DIVSD` bilden
`(query−MID)/(side−MID)` ohne Nullnenner-Ersatz. Der Abschluss normiert
mit `Header8/blended[0]` und schreibt die Koeffizienten von F, F² und F³.
Header8 bleibt das bestehende Quellvolumen in m³; die drei Folgeeinheiten
sind m³/N, m³/N² und m³/N³. Die R-Koordinate wird nicht zusätzlich quadriert.

Die V2-Funktion übernimmt dieselbe Fallauswahl und Additionsreihenfolge.
Nur Division durch null folgt explizit IEEE-754: `0/0` ergibt den im
beobachteten Windows/SSE2-Pfad negativen quiet NaN mit Bits
`0xfff8000000000000`; von null verschiedene Zähler ergeben vorzeichenrichtig
Unendlich. Nichtendliche **Eingaben** bleiben verboten, nichtendliche
**Zwischenergebnisse** werden fortgepflanzt. Die ältere Funktion behält ihre
streng endliche Schnittstelle.

## Zielprüfungen

- Vier endliche synthetische P/T/R-Abfragen stimmen in allen vier Headerbits
  mit der bisherigen Funktion überein. Zusätzlich stimmen alle 60
  mehrpunktigen R1-Lookup-Abfragen (5×3×4) in Header8–11 bitgenau zwischen
  alter und neuer Funktion überein; dies benutzt gespeicherte R1-PatchR als
  Eingaben, nicht neu gelöste R1-Patchfälle.
- Für Sport225 stammen die sieben R[10..13]-Vierer aus einem Quellfit der
  70 **nativ aufgenommenen** Kraft/Volumen-Testpaare. Alle 28 Werte stimmen
  mit den final gespeicherten nativen R-Wörtern überein. Das ist ein
  Oracle-abgeleiteter Fit, keine unabhängige Source-Kontakttrajektorie.
- Header8 stammt aus dem Quell-Case0-Vorläufer (0,03177822622733693 m³),
  nicht aus dem finalen nativen Lookup. Die TGM-Achsen liefern die
  Einpunktabfrage. Positives MID und positive Seitenfälle 2/4/6 nehmen
  dreimal den `0/0`-Zweig. Header9–11 ergeben jeweils exakt die finalen
  nativen NaN-Bits `0xfff8000000000000`; Header8 selbst weicht hier um
  etwa 5,54e−15 m³ vom nativen Wert ab.

`python -m py_compile tyres/reconstruction/qsa_volume_ieee_v2.py
tyres/tools/audit_sport225_volume_ieee_v2.py` und der frische Audit-CLI-Lauf
waren erfolgreich. Es wurde kein nativer Prozess gelesen oder verändert.
