# Sport225 Case-2 first-display and success recorder

Prepared 2026-12-04 from the validated first-step recorder. Files:
`tyres/tools/capture_rf2_sport_case2_success.py`, `.js`, and `_bridge.mjs`.
Read-only Frida hooks observe one fresh idle ModMode tTool process. The script
does not start or control Run Automated. It verifies installed executable and
the pinned one-point Sport225 TGM hashes before and after the run. The native
callbacks do not write target memory.

Arm while the tyre is loaded and the automated controller is idle:

```powershell
python -B tyres/tools/capture_rf2_sport_case2_success.py <PID> tyres/scenarios/qsa_matrix_validation/sport225_onepoint_legacy.tgm --out tyres/output/reconstruction/FRESH_CASE2_SUCCESS --timeout 7200
```

Start Run Automated only after `ARMED`. The recorder enforces the validated
same-process branch: Case 0 at 20,000 steps/display 20; Case 1 entry/display
22, success at 48,000 steps/display 69/global counter 68,000; Case 2 first
entry/display 71, first exit and scheduled state. It then saves Case-2
integration exit at local step 1,000, the next scheduled integration entry at
local step 1,001, and the actual `99f260` successful return. Success is allowed
only at a 1,000-step boundary up to 60,000 steps; the known separate native
run reached 30,000, but that count is an observation to verify, not a gate.

Every Case-2 packet contains the full 11,956-node state, QSA header including
the matrix slots, global adaptive scheduler, controller, 49 profile records
and 144 selected bulk cells. UI getter calls are logged with test ID, QSA step,
thread, display and global counter. The milestone packets bracket the first
post-1000 getter group; this recorder does not separately snapshot each
force-assembler enter/return. The offline validator verifies all first-step
packets with the existing validator, then checks milestone/success packet
hashes, layout, allocation identity, chronology and the native completion
residual. `observation.json` and `manifest.json` are written only after that
validation.

Run1 reached the Case-2 1,000th integration exit and was rejected by the
bridge's initial counter expectation. The observed exit had QSA step 999,
global scheduler counter **68,999**, display 71 and 138 getter calls. The
adaptive increment happens after the integration callback, so the following
scheduled entry must have counter **69,000**. The bridge and offline validator
now check these phases separately. Run1 is partial diagnostic evidence only;
its rejected exit packet was not persisted. A fresh process/output folder is
required for run2.

`node --check` passed for both JavaScript files; Python syntax and CLI-help
checks passed. This is a prepared capture protocol, not yet a native Case-2
success observation. No external source was used.
