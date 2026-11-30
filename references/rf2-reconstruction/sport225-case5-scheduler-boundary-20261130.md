# Sport225 Fall 5: erste Integration und 4-Schritt-Scheduler

## Ausgangsbefund

Die verifizierte Fall-5-Startaufnahme `tyres/output/reconstruction/sport225-patch-step-20261130-41896/` liefert den nativen dynamischen Anfangszustand, QSA-Kontrollen und den globalen Adaptive-Zustand vor dem ersten Integrationsaufruf. `tyres/tools/compare_sport_patch_source_start.py` reproduziert die erste Kraftberechnung aus dem TGM bitgenau. Der Sprung von counter 512 nach 538 wurde in `tyres/tools/compare_sport_step512_to538.py` native-seeded reproduziert. Offen bleibt die Entwicklung des Startzustands bis counter 512, insbesondere Ramp/Damping und der adaptive Scheduler.

Im disassemblierten ModMode-Code `tyres/output/reconstruction/modmode-runtime/0x14099f260.asm` steht bei `0x1409a09b7` der Aufruf `0x1409a3cd0` (Integration), direkt danach bei `0x1409a09bc` bis `0x1409a09ca` das globale Counter-Inkrement und der 4-Schritt-Test. Nur bei jedem vierten globalen Counterwert folgt ab `0x1409a0a04` die Residual-Messung. `tyres/reconstruction/qsa_automated.py:30` bildet diesen Scheduler ab.

## Enge neue Prüfbasis

- `tyres/tools/capture_rf2_sport_patch_scheduler.js`, `.py` und `_bridge.mjs` erfassen lesend sieben Pakete eines **frischen** Sport225 Einpunkt-Laufs: `start` (QSA counter `0xffffffff`) sowie Integrations-Exit und abgeschlossenen Scheduler zu den Countern 0, 3 und 32. Jeder Datensatz enthält den QSA-Header, 48 Scheduler-Bytes und alle 11.956 Knotenstates. Der Hook begrenzt die Beobachtung auf 34 Integrations-Eintritte, prüft Controller/QSA, Test-ID, Achsen, Modus, Signaturen, Thread, Callsite und Speichergrenzen und stoppt nach dem letzten Paket.
- `tyres/tools/compare_sport_patch_scheduler.py` bereitet den Zustand aus dem TGM und den **nativen Startkontrollen** auf. Die Kraft wird wie im nativen Fall-5-Reset auf Null gesetzt. Es werden genau 33 Schritte (counter 0..32) mit `nonaxisymmetric_step` und anschließendem `adaptive_update` gerechnet. Der Vergleich umfasst alle Positions-, Geschwindigkeits- und Kraftkomponenten, Ramp/Damping und die fünf Schedulerfelder an den sieben Grenzen. Counter 3 ist der erste 4-Schritt-Sample nach dem globalen Startcounter 122800.
- Die Architektur trennt Integration und Scheduler explizit: An `0x1409a3cd0`-Exit sind die globalen Schedulerfelder noch alt. Erst der nächste Eintritt beobachtet den abgeschlossenen Scheduler des vorherigen Schrittes. Der globale Startcounter der PID-41896-Aufnahme ist `122800`; daraus folgen nach counter 0, 3 und 32 erwartete Counter `122801`, `122804` und `122833`. Dieses Epoch-Signal verhindert die Verwechslung von Integrations- und Schedulergrenzen.

## Statische Prüfung und nächster Trigger

Am 2026-11-30 bestanden `python -m py_compile` für beide Python-Dateien, `node --check` für Hook und Bridge und der Python-Importcheck. Ein Paketfixture aus `step_entry.bin` der PID-41896-Aufnahme bestand die neue `packet()`-Validierung und ergab Startcounter `122800`. Eine native Aufnahme mit dieser Hook-Version wurde noch nicht ausgeführt.

Der Hauptprozess muss eine **unveränderte, idle, frische** ModMode/tTool-Instanz mit geladenem `tyres/scenarios/qsa_matrix_validation/sport225_onepoint_legacy.tgm` und jungfräulichem globalem Scheduler bereitstellen. Dann den Recorder mit PID, TGM und neuem Ausgabeverzeichnis vor `Run Automated` starten; danach `Run Automated` einmal auslösen. Beispiel:

```powershell
python tyres/tools/capture_rf2_sport_patch_scheduler.py <PID> tyres/scenarios/qsa_matrix_validation/sport225_onepoint_legacy.tgm --out tyres/output/reconstruction/sport225-scheduler-<PID>
python tyres/tools/compare_sport_patch_scheduler.py tyres/output/reconstruction/sport225-scheduler-<PID> tyres/scenarios/qsa_matrix_validation/sport225_onepoint_legacy.tgm --out tyres/output/reconstruction/sport225-scheduler-<PID>/source-comparison.json
```

Das Ergebnis entscheidet zunächst, ob counter 0 und die erste 4-Schritt-Aktualisierung stimmen. Es ersetzt noch keine 0→512-Reproduktion. Der Comparator nimmt die Startkontrollen und globalen Anfangsfelder als native Inputs; die vorigen vier Strukturtests sind nicht source-only rekonstruiert.
