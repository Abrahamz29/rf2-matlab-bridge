# Sport225 structural cases 0–2 plus Patch case 5: one-session recorder

Prepared 2026-11-30 from the installed ModMode image (SHA-256
`0a4ef600332836a269c0ccdb2a293f018bc3d9ed3d3e48ac07584edb4e938460`),
retained `0x14099f260.c` and the existing
`capture_rf2_sport_patch_combined.*`/`capture_rf2_qsa_matrix.*` recorders.
No new native run was made. The selected one-point TGM SHA-256 is
`eb5aebde5123541c0ff8765c2eb70e45a39962e6d4732af2f6d22fbf596e7506`.

`tyres/tools/capture_rf2_sport_patch_combined_early.py/.js/_bridge.mjs`
uses **one** Frida session with exactly one `99f260` automated-caller hook
and one `9a3cd0` step hook. This avoids two agents patching the same
caller prologue. At a successful `99f260(QSA,id)` return for IDs 0, 1 and
2, in that order, it captures a 2,142,328-byte packet: QSA header including
the current 36-value matrix, total mass, all 11,956 node records, 49 profile
records, the one-point compact lookup record, and the five adaptive-history
globals. The node vector permits independent source ring-observer evaluation;
the baseline ring center/rotation and profile samples are already written in
the compact record by case 0. Cases 1–2 store their X response in matrix
fields, but this recorder does **not** claim a separately observed native
ring-observer return for those cases.

The existing case-5 part then captures seven start/integration/scheduler
boundaries at counters 0, 3 and 32 and the successful full-state Patch test
record in the same session. Every packet is bound to the selected QSA and
controller, invocation test ID, thread, exact dimensions, bounded vector
lengths and SHA-256. IDs 0–2 must complete before the case-5 capture starts.
Their common thread is checked; the case-5 thread is recorded separately,
because same-thread execution across all structural and Patch cases has not
been independently established. Profile outer coordinates and QSA mode are
**observations**, not pre-run equality gates; the exact executable and TGM,
virgin idle state and one-point lookup are pre-run gates.

Trigger on a fresh idle Sport225 one-point tTool process after loading the
specified TGM, before any automated step:

```powershell
python tyres/tools/capture_rf2_sport_patch_combined_early.py <PID> tyres/scenarios/qsa_matrix_validation/sport225_onepoint_legacy.tgm --out tyres/output/reconstruction/<new-empty-name> --timeout 7200
```

Wait for `ARMED bounded Sport structural and case-5 recorder`, then use
the tTool UI once to start `Run Automated`. The recorder detaches after the
first successful ID-5 return, a failed gate or timeout; it does not control
the UI. The standalone combined/scheduler/success recorders must not be
armed on the same process at the same time. This one-point variant cannot
observe the target condition in a multi-point TGM without a separately
verified axis/grid-index configuration. Its packets will locate the early
case difference against a later matching multi-point capture; they do not
by themselves explain the historical TGM generator provenance or physical
tyre accuracy.
