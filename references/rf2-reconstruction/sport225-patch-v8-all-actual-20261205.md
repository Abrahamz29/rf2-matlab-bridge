# Sport225: alle 110 Patch-Lasttests wirklich integrieren

## Abnahmeregel

Die ursprüngliche Fassung von
[`rf2_completion_workplan.md`](../../docs/tyre/rf2_completion_workplan.md)
(Git-Stand `7feff7e`) verlangt „Zehn Kontaktlastzustände je benötigtem
Patchfall selbst lösen“ und bezeichnet die 110 konvergierten
Kontaktlastfälle ausdrücklich als offen. Eine mathematisch geprüfte
Singleton-Äquivalenz der Cases2–6 ist ein gültiger Diagnosebefund, aber
keine Erfüllung dieser wörtlichen Forderung nach 110 eigenen Integrationen.

Die V7-Warmserie liefert die echten Cases0–1 (20 Tests, davon Case0/Test0
ein ausdrücklich belegter alter Batch-Abschluss). Der additive
[`run_sport_patch_warm_all_actual_v8_series.py`](../../tyres/tools/run_sport_patch_warm_all_actual_v8_series.py)
setzt ausschließlich aus einem echten Case2/Test0-Entry nach Case1/Test9
fort. Er rechnet Cases2–10 mit je zehn echten V7/C4-Integrationen. Der
separate Case2/Test0-Gegenlauf darf als **genau der erste** reale Test in
diesem Journal übernommen werden, falls er vollständig konvergiert ist;
der Runner berechnet ihn dann nicht doppelt. Bei direktem Start integriert
der Runner diesen Test selbst.

Jeder Nachfolger erhält über den unveränderten V7-Handoff einen frisch
aufgebauten Netz-/Massen-/Kraftzustand und die native Warmpositionsregel:
Test0 frisch, Test1 letzte Endpositionen, Test2–9 `2*latest−previous` bei
gültigem Cache. Ramp, Damping und adaptive History stammen aus dem echten
Vorgänger. Nur echte `converged_block`-Reports mit validiertem Checkpoint,
Quellprovenienz und F/V-Metrik gelangen in `completed[]`. Das Journal trägt
geordnete Cases2/Test0 bis Case10/Test9, alle Report-/Checkpoint-/Entry-
Hashes sowie die gepinnten TGM-, Grid-, Runner-, Handoff- und Solver-SHAs.
Es gibt keinen Zertifikatssprung, keinen virtuellen Elternzustand und keine
umetikettierten Checkpoints. Backend und C4-Physik bleiben unverändert.

## Stand

V8-Syntax und CLI sind geprüft; ein falscher Case0/Test1-Start wurde vor
Dateiausgabe abgelehnt. Nach dem echten Case1/Test9-Abschluss wurde der
reale V8-Lauf gestartet. Sein eigener Case2/Test0 konvergierte bei
12.800 Schritten und 0,018048835542 N Restfehler; der getrennte Native-
Vergleich liefert etwa 1,09e−8 N Lastfehler. Der kombinierte Manifestpfad
wurde mit diesem echten ersten V8-Abschluss positiv geprüft. Die übrigen
Tests laufen weiter. Der Abschlussnachweis benötigt das volle Warm01-
Journal plus **90** echte V8-Tests, insgesamt **110** eigene Patch-
Lastabschlüsse; der tatsächliche Start ist kein Gesamtabschluss.
