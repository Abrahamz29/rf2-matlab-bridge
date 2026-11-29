# Benachbarte rFactor-Projekte: Quellenabgleich

Lesende Prüfung29.11.2026. `C:/Users/Victor/Documents/PYTHON/rfactor2` existiert nicht. Vorhanden sind `rf2-main`, `rf2-track` und dieses `rf2-tyre`. Geprüft wurden die reifenbezogenen Quellen/Referenzen/Outputs der beiden Nachbarprojekte, nicht fremde Fahrzeug-/Streckendaten. Keine Rohdateien kopiert oder geändert. Pfade, SHA256, Größe und UTC-Dateidatum stehen in `neighbor-project-inventory-20261129.json`.

## Ergebnis

Keine zusätzlich gefundene Quelle schließt den fehlenden nativen Fx-/6×6-Endzustandsvergleich oder die unabhängige Source-to-Force-Gesamtvalidierung. Die wesentlichen vorhandenen Quellen sind bereits hashidentisch im aktuellen Projekt verfügbar.

| Pfad unter C:/Users/Victor/Documents/PYTHON/rf2-main/ | Nutzbarkeit | Grenze |
|---|---|---|
| tyres/input/tgm/G_9.2-20.0-13x10_Soft_Slick_1975.tgm | Lookup-/Patch-Transportreferenz; SHA f668b0a5… | Hashgleich zum aktuellen GY-Input; kein neu repariertes Original und kein R1-Konvergenzbeleg |
| tyres/input/ods/QSA Batch Tester V0.28 - BT44B Front.ods | Vorhandene QSA-Batchsyntax/Versuchsplanung | Hashgleich e35dc91e…; keine neue native Matrixmessung |
| tyres/input/ods/Realtime tTool Batch Tester V0.20 - Brabham BT44B Rears.ods | Vorhandene Realtime-Batchdefinition | Hashgleich b3dfb1ab…; keine zusätzliche R1-Messserie |
| tyres/scenarios/ttool/results/something_2026_05_21_23_37_04/CustomRealtimeTable.csv |20 alte Exportzeilen | Hashgleich347cbb80…; Kräfte/Geschwindigkeiten0, keine zugelassene R1-Quellidentität |
| tyres/database/rf2_tyre_database.sqlite | Parameterarchiv und indexierte Exporte | Read-only SQLite:1 ttool_run,20 ttool_samples,5 behaviour_summaries; einziger Run ist dieselbe something-CSV, keine zweite Messquelle |
| docs/tyre/tgm_lookup_table_research.md | Historischer Transportdecoder-/Formatstand | Spricht noch von rohen32-Bit-Interpretationen; kein Header-/6×6-Beobachter-/Native-Inversionsvergleich |
| tyres/references/rF2_TGM_TyreTool_QuickStart_V3.pdf | Vorhandene Werkzeugreferenz | Hashgleich ec3e6fdf…; in dieser Prüfung nicht erneut inhaltlich ausgewertet |
| tyres/references/Optimisation+of+the+tyre+model+in+rFactor2+environment+for+AVEHIL+professional+simulator.pdf | Vorhandene externe Workflow-/Modellreferenz | Hashgleich77ffb575…; keine neue lokale tTool-R1-Messung; PDF nicht erneut inhaltlich ausgewertet |

Die entsprechenden TGM/ODS/CSV/PDF-Dateien in `rf2-track` sind ebenfalls hashidentisch. Dessen leicht abweichende alte Lookup-Markdown-Datei ist kein eigenständiger Binärbefund. Die Datenbank ist in beiden Nachbarprojekten hashgleich ffad7c87…, weicht jedoch von der aktuellen Datenbank ab; ihre tatsächlich abgefragten Run-/Sampletabellen enthalten trotzdem nur die alte20-Zeilen-Serie. Der gespeicherte Datenbankpfad `scenarios/tyre/...` ist historisch und darf nicht als existierender aktueller Pfad angenommen werden.

Auch unter Einbeziehung ignorierter/verborgener Dateien ergab die gezielte Dateisuche in beiden `tyres`-Bäumen keine `.asm`, `*snapshot*.json`, `*compliance*.json` oder `*QSA*.csv`. Das ist eine begrenzte Suchaussage, keine Behauptung über alle Laufwerke oder nicht dokumentierte Archive.

## Konsequenz für die konkrete Lücke

Vorlagen und alte Daten bestätigen den verfügbaren Arbeitsablauf, liefern aber keine gleichzeitig aufgenommenen nativen Ringbeobachtungen,36 Matrixdoubles und12 inversen Headerwerte nach einem erfolgreichen Fx-Test. Ein abweichender Dateiname oder eine Datenbankzusammenfassung darf nicht als zusätzliche Messung gezählt werden. Der bereits vorbereitete kontrollierte native Fx-Validator bleibt daher nötig; Nachbarquellen ersetzen seine fehlenden Abschluss-/Epochendaten nicht.
