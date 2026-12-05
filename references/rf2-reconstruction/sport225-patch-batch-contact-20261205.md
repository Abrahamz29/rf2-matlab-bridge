# Sport225 Patch contact batch continuation

Checked 2026-12-05 without a new native process. The source input is the
196-double outer profile derived from the completed TGM-built Case0
structural checkpoint:
`tyres/output/reconstruction/sport225-case0-source-patch-profile-20261205.f64le`.
That structural checkpoint retained native-seeded initial controls. The
Patch Case0/Test0 controller values and adaptive history in this experiment
come from the earlier native Case5 entry capture. The solver reports
`source_only=false` and binds all input hashes, backend identity, DLL hashes,
getter policy and source files in each checkpoint.

The optional batch backend uses `qsa_step_batched` with `NativeBulkBatch`, the
same compiled stage kernel as the established compiled per-cell path, and an
equivalent force-only getter. `qsa_patch_contact_solver` applies two explicit
getters after each nonterminal 100-step block when requested. This models the
observed UI force-refresh route, but the exact Patch Case0 getter count at
every later block has not been independently captured; it is an explicit
trajectory policy in these runs, not a material law.

`tyres/output/reconstruction/sport225-patch-case0-batch-verify100-20261205.json`
compares both backends from the same fresh source state. At steps 2, 32, 33
and 100, including both getters after step 100, all force, position, velocity,
contact, controller, adaptive-history and tetra-rotation values match bitwise.
`all_exact=true`; whole-mesh time for this 100-step comparison is 1.505×
faster than the established compiled per-cell backend. Step 33 is the first
rotation refresh after the captured first step.

The first bounded batch segment reached step 607 in 240 s:
`tyres/output/reconstruction/sport225-patch-case0-batch-seg01-20261205.json`.
It saved a hash-bound checkpoint at the same basename plus `.checkpoint`.
After six nonterminal 100-step boundaries it had made 12 getter calls. The
last checked residual, at step 600, was `17.637217049385708 N` versus a
`0.019311250722447982 N` completion threshold. The resumed second segment
reached step 1200:
`tyres/output/reconstruction/sport225-patch-case0-batch-seg02-20261205.json`
and its checkpoint. It made 12 additional getters and its residual was
`10.8675903739241 N`. Neither segment converged, and neither yields a Patch
record or a native final-state comparison.

The next source-only integration requires self-generated Case4 controller
values and adaptive history, plus completed structural grid records for the
other pressure/temperature/speed cells. The current source Case0 outer
profile contains no invented LookupV2 header; it can feed Case0 test setup
directly. Cases 7-10 are guarded until nonzero patch-force width initialization
is validated. No C batch or established full-3D source module was edited for
this continuation.

## Completed Case0/Test0 and Test1 handoff, 2026-12-05

The bounded continuation reached a genuine `converged_block` at step 13700:
`sport225-patch-case0-batch-seg18-20261205.json` and its checkpoint. The
stored residual was `0.0169666478015305 N`, below
`0.019311250722448 N`. The terminal block did not run the two optional
force getters. `prepare_sport_patch_next_test.py` independently recomputed
the convergence metric from checkpoint forces and masses, checked exact
agreement with the report, and produced
`sport225-patch-case0-test1-entry-20261205/`. Test1 starts from fresh TGM
geometry with zero force/velocity and inherits ramp `1.0`, damping
`0.9993911436767606`, and global adaptive counter `136500`.

`compare_sport_patch_source_test0_final.py` compared the completed source
state with the earlier native raw Test5 record (report
`sport225-patch-case0-test0-source-vs-native-final-20261205.json`). Across
637 captured outer nodes, the maximum position difference is
`4.135580766728708e-14 m`. Contact load is bitwise exact for 602/637
nodes; the maximum remaining difference is `5.53542545134178e-10 N`.
Both have 35 positive contact nodes. The plane heights differ by
`4.44644321362375e-14 m`. The native raw packet does not contain its exact
solver step count or full inner mesh, so this is a final outer-state
comparison, not a same-step full-state proof. The source run remains
`source_only=false`: its Case0 structural profile and Patch controller
history have native ancestry. Test1 has begun from the validated handoff.
