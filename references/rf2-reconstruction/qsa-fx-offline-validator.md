# Offline-Fx-Validator: Ereignisse und Algebra

29.11.2026. Ergänzung zu qsa-fx-capture-plan.md, basierend auf vorhandenem ModMode-Export 14099f260.asm. Keine neue Prozessanbindung oder Solver-/Runneränderung.

qsa_fx_capture_validation.py prüft jetzt zwölf Ereignisse: Eintritt, erfolgreicher Abschlusszweig, Ringzentrum, Ringrotation, Matrix, sechs Löserrückgaben und Header. Invocation, Thread, QSA und Test1 müssen übereinstimmen; Spalten0..5 und alle Status0 sind Pflicht. Fehlende, vertauschte oder gemischte Ereignisse werden abgewiesen.

compare_fx_algebra nimmt24 Baseline-Headerwerte, Zentrum/Rotation, Gesamtmasse,36 Matrixwerte und24 finale Headerwerte entgegen. Es rekonstruiert C00/C03 mit nativer Reihenfolge, erhält die übrige Einheitsmatrix und nutzt den bestehenden geordneten Sechsfachlöser. Verglichen werden float64-Bitmuster einschließlich signed zero. Header0..11 müssen unverändert bleiben. Die Fehlerlisten benennen Matrixindizes bzw. relative Header12..23-Indizes; keine toleranzbasierte Erfolgsbehauptung.

Belegt sind ASM-Zuweisungen und die Offline-Algebra. Ein künftig unabhängig zugelassenes natives Paket könnte damit die Fx-Auswertung Beobachter→Matrix→Header prüfen. Die fünf Tests enthalten synthetische algebraische Fixtures, keine neuen nativen Messwerte.

Offen bleiben Herkunft und Admission des Ereignispakets: Codebytes, EXE/TGM, Pointer-/Gittergrenzen und Hashes muss ein Recorder unabhängig prüfen. Metadaten allein authentifizieren keinen Capture. Masse×40 ersetzt keine unabhängig gemessene tatsächliche Anregung. Ringbeobachter aus konvergierten Positionen, native Konvergenztrajektorie und Mx/Fy/My sind nicht validiert. Die Fx-Zwischenmatrix beweist deshalb weder die vollständige physikalische6×6-Matrix noch den Lookup. Bei singulärer Offline-Matrix entsteht ausdrücklich kein gültiger inverser Header, selbst wenn Metadaten erfolgreiche native Solver behaupten.

Prüfung: python -m unittest tyres.tools.test_qsa_fx_capture_validation. Fünf Tests bestehen: retained-Code/Tamper, Recordbounds, exakte Zwischenalgebra/signed zero, Ereignis-/Solververletzungen und Singularität.
