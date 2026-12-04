# Sport225 Case 2 first-step recorder

Prepared 2026-12-01; read-only recorder, not yet executed.

Files: `tyres/tools/capture_rf2_sport_case2_firststep.py`, `.js`, and
`_bridge.mjs`. The script requires the installed ModMode PE and one-point
Sport225 TGM SHA-256 values already used by the Case-1 source comparison,
the exact idle QSA/controller and compact lookup, and a fresh output folder.
It does not start tTool or press Run Automated.

For a fresh idle tTool PID, arm with:

```powershell
python tyres/tools/capture_rf2_sport_case2_firststep.py <PID> tyres/scenarios/qsa_matrix_validation/sport225_onepoint_legacy.tgm --out tyres/output/reconstruction/sport225-case2-firststep-display69-20261201-run1 --timeout 7200
```

Start Run Automated only after `ARMED`. The recorder enforces a single QSA
and thread, Case 0 success at 20,000 steps/display 20, Case 1 entry at
display 22, Case 1 success at 48,000 steps/display 69/global scheduler
68,000. It hooks `0x1409917e0` and saves Case 2 setup exit before the
controller necessarily writes the new test ID. It records every UI getter
through the first Case 2 integration, then captures first integration enter,
exit and the next scheduled entry before the second integration mutates state.
The seven packet phases are `case0_success`, `case1_entry`, `case1_success`,
`case2_setup_exit`, `case2_first_step_enter`,
`case2_first_step_exit`, and `case2_first_step_scheduled`.

Each Case 2 packet carries the full 11,956-node state, 49 profile records,
controller object segment, scheduler globals, and 144 selected bulk cells
(sections 0, 1, 121; 48 cells per section). The selected bulk is bounded
to 441,216 bytes per phase. It is not the full 122-section bulk allocation.
The recorded getter list includes test ID, step, thread, display and global
scheduler counter at call entry. Final validation checks packet hashes,
phase order, dimensions, allocation continuity, getter prefixes and the
same-process Case-0/Case-1 handoff. A getter's per-call force effects require
comparison of consecutive packets or a later targeted force-hook capture.

The Python file passed `py_compile` and CLI-help smoke test; both JavaScript
files passed `node --check`. The first native attempt (run1) captured Case 2
setup exit at display 70/global counter 68,000 with two additional getter
calls, then failed because the recorder rejected the next regular Case-2
controller invocation. The recorder now preserves the first Case-2 call's
getter cutoff and permits later Case-2 controller invocations. Run1 remains
partial/failed and is not validation evidence for the first integration.

Run2 captured setup exit and first integration enter/exit. At integration
exit, the global scheduler counter remained 68,000. The source adaptive
update increments the counter after a completed integration, and the prior
native Case-1 exit/scheduled boundary shows the same timing. Thus the
scheduled next entry is expected at 68,001; run2 did not retain that rejected
packet's metadata. The
bridge had incorrectly required 68,000 for that last phase, rejected it, and
the run was stopped. The bridge and offline validator now use the
phase-specific 68,001 expectation. Rejected packet diagnostics now include
phase, step, scheduler counter, display counter, getter count, thread, QSA,
controller, byte length, and range labels. Run2 remains partial/failed;
run3 must use a fresh output directory.

## Validated run3 handoff

Run3 captured all seven packets under
`tyres/output/reconstruction/sport225-case2-firststep-display69-20261201-run3`.
The original raw packets were retained; after correcting only the offline
getter-chronology validator, `finalize_existing_capture` validated their
hashes and wrote `observation.json` and `manifest.json` without another
native run. Its post-capture validation flag is true.

Case 1 succeeds at local step 48,000/display 69/global counter 68,000 with
136 getter calls. **After** that success and **before** the first Case-2
controller call, the UI increments display to 70 and invokes the getter
twice more, at indices 136–137. Both are still test ID 1, step 47,999,
thread 54,128, global counter 68,000. They belong to the transition, not
to the Case-2 call; run3 records zero getters between Case-2 call entry and
the first Case-2 integration. Case-2 setup exit has old QSA test ID 1,
step -1, display 70, and the next integration entry has test ID 2,
step -1, display 71. The global counter remains 68,000 through first
integration exit and becomes 68,001 at the next scheduled entry.

The Case-2 setup state and first integration entry have bitwise identical
11,956-node state, 49 profile records, and selected bulk cells. The first
integration changes node state; that resulting node state is bitwise identical
at exit and the scheduled entry. Selected bulk and profile bytes remain
unchanged through all four Case-2 packets. The setup torque X is
141.39063403059978 N·m (`12.5 × 11.311250722447982 kg`), with force
load zero. Ramp stays 1.0; damping carries 0.9994810743991389 into
integration and becomes 0.9995 at the first exit.

For an independent source Case-2 start, preserve the two post-success Case-1
getter calls and display transition 69→70 before setup. Then use display 71,
counter 68,000, the carried damping and selected torque at first integration.
This capture does not isolate whether the transition getter calls have a
lasting effect after `9917e0` rebuilds the Case-2 node state; the setup and
entry packets provide the direct state oracle for that comparison.
