# Full-state QSA: kleiner Profiltest und isolierter Beschleunigungsvorschlag

29.11.2026. Keine laufenden Checkpoints oder Solverdateien geändert. Werkzeug `tyres/tools/profile_small_qsa.py` verwendet ausschließlich die deterministische 16-Zustände-/4-Hex-Fixture aus `test_qsa_step`. 20 Wiederholungen desselben Eingangszustands je Variante, `capture_stages=False`, feste Druckvorgabe. Rohprofil: `qsa-small-performance-20261129.json`. Profileroverhead ist enthalten; diese Zeiten dürfen nicht auf 28.980 Zustände hochgerechnet werden.

| Eingangs-StepCounter | Python, 20 Schritte | vorhandener C-Bulk, 20 Schritte |
|---|---:|---:|
| 0, keine Rotationsauffrischung | 0,09110 s | 0,04250 s |
| 31, Auffrischung bei Folgezähler32 | 0,12099 s | 0,07560 s |

Die vollständigen Step-Resultate sind für beide Eingangszähler exakt gleich zwischen Python und vorhandenem C-Bulk. Das ist keine Prüfung eines neuen beschleunigten Algorithmus.

## Konkrete Hebel

1. **Serielle Links und Druckquads als nächsten C-Batch portieren.** Ohne Rotationsrefresh verbrauchen `accumulate_link` und `pressure_quad` zusammen 0,01369 s von 0,04250 s (rund32%). Der bestehende Bulk-Wrapper selbst verbraucht 0,00592 s. Die vielen `_vec`-Prüfungen sind darin teilweise enthalten: kumulative Zeiten nicht erneut addieren. Vorschlag: eigenes optionales C-Modul mit einem Aufruf für die gesamte Linkphase und einem für die Druckphase, zusammenhängende Eingabe-/Forcearrays. Gleiche section/node/slot- bzw. section/layer/node-Reihenfolge und identische Ausdrucksklammerung erhalten. Zunächst seriell, keine SIMD-Reduktion oder Parallelisierung.
2. **Bulk-Aufrufe bündeln, nicht den bereits kompilierten Rechenkern erneut portieren.** `assemble_forces` ruft den C-Wrapper pro Hex auf; jedes Mal entstehen ctypes-Arrays, acht Gather/Scatter-Tupel und Validierungen. Ein separater achtfarbiger Batch-Adapter kann Positions-/Forcearrays einmal packen und den bestehenden geordneten Hex-Kern nacheinander aufrufen. Zell-/Farbreihenfolge exakt beibehalten. Referenz-/Tetra-Daten besitzen bereits einen Immutable-Cache; die Behauptung, alle konstanten Daten würden immer neu gepackt, wäre falsch.
3. **Rotationsrefresh als spätere eigene Stufe.** Beim Counter31 kostet `update_hex_rotations` 0,02575 s; erneute Tetra-Objekte erzeugen zusätzlich Cachemisses im Bulk-Wrapper. Refresh erfolgt aber nur alle32 Schritte. Daher nicht mit seinem Anteil am einzelnen Refresh-Schritt als dauerhaftem Gesamtanteil werben. Bei C-Port müssen Polariteration, invertierte Tetra-Reparatur und echtes RSQRTSS einschließlich Reihenfolge erhalten bleiben.
4. **Statische Topologieprüfung cachen nur mit explizitem immutable PreparedMesh.** Der Assembler baut erwartete Zellen/Farbgruppen pro Schritt neu auf. Das ist ein sichtbarer Pythonhebel, im kleinen Profil jedoch kein Hauptposten. Nicht einfach Prüfungen streichen oder veränderbare Listen anhand ihrer Identität vertrauen. `capture_stages=False` ist im Automatikpfad bereits gesetzt und kein neuer Gewinn.

## Isolierter Patch und Paritätsgate

Empfohlen zuerst `native_qsa_links_pressure.py` plus eigenes `rf2_links_pressure.c`, optionaler Backend-Parameter ohne Änderung des Standardpfads. Bestehende Dateien bleiben bis zu gesonderter Umsetzung unverändert. Build mit denselben strikten FP-Optionen wie der vorhandene Bulk-Kern, insbesondere keine Reassoziation/FMA-Kontraktion/fast-math. Quell- und DLL-Hashes wie beim bestehenden Backend aufnehmen.

Vor Freigabe: exakte Einzelphasenkräfte nach Links und nach Druck für deterministisch deformierte Netze mit positiven/negativen Drücken, unterschiedlichen Geschwindigkeiten, Endknoten und Umfangsnaht; initiale Kräfte ungleich null. Danach vollständige Steps einschließlich Positionen, Geschwindigkeiten, Kräften, Reglerwerten und Rotationrecords bitgleich an Countern FFFFFFFF,0,30,31,32. Mindestens eine kleine Mehrschrittfolge über den Refreshübergang durchführen. NaN/Shape/Indexfehler müssen weiterhin explizit abgewiesen werden. Erst nach diesen Gates einen neuen Backendlauf gegen eine kopierte, gehashte Full-State-Eingabe vergleichen; laufenden Fy-Lauf nicht umschalten.

Kein behaupteter Full-R1-Speedup: Für die gemeldeten etwa250 s/100 Schritte liegt hier kein unabhängiges Full-State-Profil vor. Der kleine Test identifiziert plausible, direkt sichtbare Pythonkosten und einen überprüfbaren Patchumfang, keine garantierte Laufzeitverkürzung.

Lokale Grundlagen: `qsa_force_assembly.py`, `qsa_bulk.py`, `native_bulk.py`, `qsa_step.py`, `qsa_automated.py`, `test_native_bulk.py` unter `tyres/reconstruction` bzw. `tyres/tools`; keine externen Quellen. Reproduktion: `python -m tyres.tools.profile_small_qsa --out NEW_REPORT.json`.
