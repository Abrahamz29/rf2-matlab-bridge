# Reguläre C-Patchintegration mit Sektoraufteilung

Am 6. Dezember 2026 verteilte der native Windows-x64-Kern die Link- und Druckkräfte auf seine vorhandenen Worker. Jeder Worker schreibt ausschließlich die Kraftvektoren der ihm zugeteilten Umfangssektoren. An den Grenzen liest er die Nachbarsektoren und addiert die Beiträge zu jedem Knoten in derselben Reihenfolge wie der serielle Kern. Das gilt auch beim Übergang vom letzten zum ersten Sektor. Die Aufteilung verwendet die tatsächlichen Meshdimensionen. Zeitschritt, Rotationserneuerung, adaptive Historie und Abbruchschwelle entsprechen dem bisherigen C-Kern.

## Laufzeit auf einem Ryzen 7 5800X

Sechs abwechselnd angeordnete A/B-Runden pro Startzustand, je 200 reguläre Schritte mit sechs Workern. Gemessen wurde ausschließlich die Integration einschließlich der planmäßigen Getter. Beim abschließenden Lauf war der Host mit weiteren Prüfungen belegt. Die Einzelzeiten sind deshalb für das Übertragen auf andere Rechner oder eine komplette Reifenberechnung wichtig. [Rohzeiten und Zustandshashes](../../tyres/output/regular-patch-kernels/release-ready-timing.json)

| Startzustand | Netz, Sektoren × Lagen × Profil | Vorher, ms/Schritt | Mit Sektoren, ms/Schritt | Zeitersparnis |
|---|---:|---:|---:|---:|
| Sport225, normal, Ordinal 6 | 122 × 2 × 49 | 2,466 | 2,015 | 18,3 % |
| Sport225, tangential, Ordinal 71 | 122 × 2 × 49 | 2,430 | 1,871 | 23,0 % |
| BFGoodrich R1 205/50 R15, Fall 7/Test 1, −5000 N | 210 × 2 × 69 | 6,073 | 4,838 | 20,3 % |

Eine separate Messung schlüsselte den früheren Kern auf. Je Sport225-Schritt entfielen 0,819 ms auf Volumenelemente, 0,314 ms auf Links, 0,174 ms auf Druck und 0,198 ms auf die Knotenlasten. Beim R1 waren es 2,621, 0,794, 0,420 und 0,497 ms. Der einmalige Workspace-Aufbau dauerte rund 6,7 bzw. 16,2 ms. Ein zusätzliches transponiertes Materiallayout für AVX2 ergab in drei Fällen zwischen 0,5 % Zeitgewinn und 4,5 % Mehrzeit und wurde verworfen. [Stufenprofil](../../tyres/output/regular-patch-kernels/profile-and-index.json) · [Layoutvergleich](../../tyres/output/regular-patch-kernels/packed-ab.json)

Bei 1,54 Millionen unveränderten Schritten entsprechen die neuen Medianwerte rund **48–52 Minuten** für die beiden Sport225-Konfigurationen beziehungsweise **124 Minuten** für den R1. Strukturaufbau, Ergebnisschreiben und sonstige Arbeit kommen hinzu. Für 43,22 Sekunden insgesamt wären höchstens 28,1 Mikrosekunden je Schritt verfügbar. Die Hochrechnung setzt jeweils eine gleichartige Schrittfolge und die gemessene Hostlast voraus.

## Zustands-, Fehler- und Wiederaufnahmeprüfungen

- Beide realen Konstruktionen wurden mit 1, 2, 4, 6 und 8 Workern gegen die bisherige `native-construction`-DLL gerechnet. An zehn Grenzen bis Schritt 200 waren sämtliche Bytes von Positionen, Geschwindigkeiten, Kräften, Kontaktlasten, Rotations-/Materialfeldern, Kontrollen, Historie, Status und Konvergenzmetrik gleich. An der regulären Getter-Grenze lieferte zusätzlich die unabhängige öffentliche `rf2_qsa_fast.dll` identische Kräfte, Kontakte und Records. [R1](../../tyres/output/regular-patch-kernels/verified-r1.json) · [Sport225](../../tyres/output/regular-patch-kernels/verified-sport225.json)
- Ein V6-Checkpoint wurde bei Schritt 67 aus der alten DLL auf Platte geschrieben und in einer neuen Workspace-Instanz geladen. Die Schritte 95, 96, 99, 100, 101, 128, 192 und 199 stimmten bitweise mit der durchlaufenden alten DLL überein. Ein gezielt verändertes R1-Netz mit 14 Sektoren, drei Lagen und acht Workern bestand dieselbe Kontrolle. Dieses zusätzliche Netz prüft die Partitionierung an schmalen Bereichsgrenzen. [Dreilagige Nahtprobe](../../tyres/output/regular-patch-kernels/verified-three-layer-seam.json)
- Linkfehler, Drucküberlauf und ihr gemeinsames Auftreten ergaben die alten Fehlercodes −101 beziehungsweise −102, ihre ursprüngliche Priorität und identische von außen sichtbare Fehlerzustände. Beim Fehler nach bereits erneuerten Rotationen rekonstruiert der serielle Pfad den ursprünglichen Teilzustand nochmals. Das wurde mit um 0,437 rad gedrehten Startrotationen, negativem Nullwert, Scherung und global gespiegelten Koordinaten auf beiden Netzen geprüft. Ein erneuter Refresh war für alle Ergebniswörter identisch. [Fehlerfälle](../../tyres/output/regular-patch-kernels/failure-parity.json) · [Rotationswiederholung](../../tyres/output/regular-patch-kernels/refresh-replay.json)

## Reproduktion

Der Vergleich verwendet die in den TGMs enthaltenen Strukturprofile für isolierte Kontaktanfänge. Die Messung umfasst keinen kompletten Kaltaufbau. Der frühere kombinierte Kern trägt SHA-256 `7acb4321d50e184d129210258785f5395c43e95c20713e111ec1d178b6994fe3`, die öffentliche separate Kraft-DLL `0a584d81b69f845743e19abf7cf128ae50786ee215c8f164630c1245eceef3e7`. Für Zeitmessungen wurde die neue Quelldatei mit den strikten O3-Flags als isolierte Workspace-DLL gebaut, SHA-256 `bd40b9b314781bc5c66c32529a096d958aa0f9d5973c0cb1ae089ee34068ff91`. Der reguläre Standalone-Builder lieferte den unabhängig geprüften O2-Build `86ba0a5e531021bdee8ff3288f3abd0c1fa9a02bbac7b56ea16ee983d01d417f`.

```powershell
python tyres/tools/verify_qsa_patch_sectors.py --baseline tyres/output/fast-43s-production/native-construction/rf2_native_core.dll --candidate tyres/output/regular-patch-kernels/public-workspace/rf2_qsa_patch_workspace.dll --tgm tyres/scenarios/qsa_matrix_validation/r1_onepoint_matching_lookup.tgm --case 7 --test 1
```

Für Sport225 lautet die Eingabe `sport225_onepoint_legacy.tgm` im selben Szenarioordner, mit `--case 2 --test 3`. Der Prüfer benötigt NumPy. [Prüfprogramm](../../tyres/tools/verify_qsa_patch_sectors.py) · [Standalone-Builder](../../tyres/tools/build_rf2_qsa_patch_workspace.py)
