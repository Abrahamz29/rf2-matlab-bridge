# Bedingte Äquivalenz der Patch-Fälle 1–6

Stand: 2026-12-05. Die folgende statische Herleitung und das unten
beschriebene Zertifikat belegen eine deterministische Ableitung; sie
erlauben keine Kennzeichnung als unabhängige Case2–6-Integration.

Der residente Patch-Kern `tyres/tools/native/rf2_qsa_fast_block_v3.c:55–133`
nutzt den `history_counter` ausschließlich bei `++uint32`, `(counter&3)==0`
und zur Ausgabe. Der absolute Quotient beeinflusst dort weder Kraft,
Relaxation noch Adaptivupdate; die Python-Referenz
`qsa_automated.py:30–52` verwendet dieselbe Modulo-4-Bedingung. Separat
verwendet `step_counter&31` den
Rotations-Refresh; dieser Step-Counter wird für jeden Test mit `0xffffffff`
frisch initialisiert (`qsa_patch_source_setup.py:121–157`). `steps%100`
bestimmt die Konvergenzprüfung und Getter-Aufrufe; auch diese lokale Zahl
beginnt bei null. Die Python-Hülle `qsa_fast_patch_block_v3.py:45–128`
übergibt neben dem Counter jedoch weitere echte Eingänge: Positionen,
Geschwindigkeiten, vorherige Kräfte, Massen/Bulk-Gruppen, Kontaktplane,
Gasdruck, Ramp/Damping, adaptive Mittelwerte, Referenzwert und
Stagnationszähler. Deren Gleichheit ist zwingend.

Für die Einpunktachsen sind die Fallkoordinaten der Cases1–6 in
`qsa_patch_structural_grid.py:15–26` alle `(0,0,0)`; der interpolierte
Strukturquerschnitt und zehn Ebenenhöhen sind gleich. In
`qsa_patch_source_setup.py:62–118` unterscheiden sich die tangentialen
Patchkräfte erst ab Case7. Cases1–6 erhalten dieselben Y-up-Plane,
Null-Zielkräfte und denselben TGM-/Grid-Query. Die Vorbereitung erzeugt
frische TGM-Positionen/Massen und Null-Geschwindigkeiten/-Kräfte
(`:121–157`). Der 100er-Block verwendet dieselben `getters_per_block`,
Kraft-/Relaxationskern- und Konvergenzregeln; der Serienrunner muss diese
Parameter tatsächlich gleich übergeben.

**Folgerung:** Wenn die Eintrittszustände Case1/Test0 und Case2/Test0
bitweise gleich sind bis auf den absoluten `history_counter`, dessen
`&3`-Rest gleich ist, dann ist die nachfolgende physische Trajektorie unter
dem V3-Kern deterministisch gleich. Ebenso müssen die vier übrigen
History-Felder, Ramp/Damping, Getterzahl, alle Mesh-/Kontakt-/Gas-Inputs,
Schritt- und Solverparameter übereinstimmen. `qsa_patch_test_record.py`,
`qsa_patch_case_producer.py` und `qsa_volume.py` konsumieren danach
Zustandswerte, Profile und Query; für Cases1–6 gibt es bei gleichen
Inputs keinen zusätzlichen Fallindex im R/D-Postprocessor. Der absolute
Counter bleibt in Checkpoint/Provenienz verschieden und darf bei einer
Äquivalenzableitung nicht als unabhängig erneut gelöster Fall bezeichnet
werden. Auch die native Gleichheit der finalen Cases1–6 ist ein Orakel,
kein Ersatz für die nachfolgend geprüfte Source-Eintrittsgleichheit.

## Verifiziertes Singleton-Zertifikat

Die Eintrittsgleichheit wurde inzwischen für echte Case1/Test0- und
Case2/Test0-Source-Entries bestätigt: `controls.json` ist bytegleich,
die vier nichtzählenden History-Felder bitweise gleich, beide Counter
haben `&3=0`. Der absolute Unterschied 415700−269700=146000 entspricht
exakt der Summe der zehn Case1-Schrittzahlen. Eine echte unabhängige
Case2/Test0-Fortsetzung konvergierte bei denselben 12800 Schritten und
demselben Residuum 0.01804883554202663 N. Dekodierter physischer State
und Control sind vollständig gleich; nur `settings_sha256` als
administrativer Fallhash und `adaptive_history.counter` unterscheiden sich.

`tyres/tools/certify_sport225_patch_singleton_equivalence_v1.py` stellt
`validate_certificate(Path)->dict` bereit. Das prüft erneut die 20 echten
Case0/1-Checkpoints und Konvergenzgates, die beiden Entries, das echte
Case2/Test0-Endgate, Singleton-Sweeps, Source-R/D und Volumenfit sowie
gespeicherte C-/Python-Quellhashes. Zertifikat:
`tyres/output/reconstruction/sport225-patch-singleton-equivalence-v1-complete-v2-20261205.json`.
Die gehärtete Version bindet außerdem jede echte Übergabe an den
Vorgängerreport/-Checkpoint und vergleicht dessen vollständige History
und Ramp/Damping direkt mit dem Folgeeintritt. Die frühere Complete-Datei
bleibt als Vorversion erhalten.
Es gibt für Cases2–6 ausschließlich `kind=deterministic_equivalence` aus,
keine neuen Solver-Checkpoints und keine Behauptung unabhängiger
Native-Validierung. Der berechnete absolute Counter am Ende von
Case6/Test9 lautet 1145700; dieser Wert ist eine abgeleitete
Controller-Randbedingung für den späteren Case7-Eintritt.
Root wiederholte den vorbereiteten Eingangsvergleich unabhängig. Ein
zusätzlicher rekursiver binary64-Digestvergleich der echten
Case1/Test0-/Case2/Test0-Endzustände bestätigt auch die Float-Bits,
einschließlich vorzeichenbehafteter Nullen; nur der administrative
Settings-Hash und der absolute Counter bleiben ausgenommen.
