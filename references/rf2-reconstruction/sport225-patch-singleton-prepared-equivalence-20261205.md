# Sport225-Einpunktgitter: vorbereitete Patch-Fälle 1–6

Stand: 05.12.2026. Reproduzierbarer
[`Audit`](../../tyres/tools/audit_sport225_patch_singleton_equivalence.py),
Bericht `tyres/output/reconstruction/sport225-patch-singleton-prepared-equivalence-20261205.json`.
Es wurde kein Kontaktgleichgewicht zusätzlich integriert.

Für die Sport225-TGM besitzen P, T und RotationSquared jeweils **eine**
Gitterstelle. `case_grid_coordinate` setzt deshalb die Koordinate der
Fälle 1–6 auf denselben Punkt; die Profilinterpolation erhält denselben
strukturellen Record. Um auch versteckte Fallabhängigkeiten auszuschließen,
hat der Audit für Test0 und Test9 jeweils **dieselben Base-Control-Bytes**
an alle sechs Fälle übergeben und den vollständigen vorbereiteten Zustand
rekursiv mit binären Float64-Digests verglichen:

| Eingangsgruppe | geprüfte Felder | Case2–6 gegen Case1 |
| --- | ---: | --- |
| Patch-Settings | 27 | exakt |
| Sweep/Profil/Projektion/Ebenen | 8 | exakt |
| vollständiger `StepState`, einschließlich Knoten, Massen, Bulk-Referenz und Rotationen | 11 | exakt |
| `assembly_inputs`, einschließlich Referenzgeometrie, Links, Druck, Kräfte und Koeffizienten | 16 | exakt |
| Gas-Settings | 5 | exakt |
| weitere `PreparedSourceState`-Felder einschließlich `bulk_pairs`, Transition, Kontaktvektor und Sourceidentität | 6 | exakt |

Die echte Serienübergabe bestätigt den relevanten Base-Eingang: Die
Controls von Case1/Test0 und Case2/Test0 sind bytegleich (SHA-256
`cc658ec8e4902449f17b1ad4142295ab227baa83296b3b4740146018278fccd3`).
In der adaptiven History sind alle Felder bis auf den globalen Counter
identisch: `269700` versus `415700`, beide `counter & 3 = 0`.
Der eingefrorene
[`C-Block`](../../tyres/tools/native/rf2_qsa_fast_block_v3.c)
prüft für den adaptiven Abtastzeitpunkt nur die unteren zwei Bits,
schreibt den vollständigen Counter aber weiter. Eine mögliche
Äquivalenzreduktion muss daher die Counter-Herkunft bzw. den Offset
ausdrücklich mitführen und darf Checkpoints nicht als bitidentische
Historien umetikettieren.

**Schlussfolgerung:** Die vorbereiteten physikalischen Eingaben für
Case1–6 sind für Test0 und Test9 unter identischen Base-Controls
bitgleich. Dies ist ein starker Ansatz für eine wissenschaftlich
gekennzeichnete Wiederverwendung des Einpunktfalls, **kein** Nachweis,
dass Case2–6 jeweils neu integriert wurden oder dass ihre gesamte
spätere Trajektorie bereits identisch ist. Der echte Case2/Test0-Lauf
und sein Abschlussvergleich bleiben die unabhängige Gegenprobe.
