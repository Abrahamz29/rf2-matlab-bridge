# Sport225 Patch test record summary from a solved source state

Checked 2026-12-05 against retained ModMode
`tyres/output/reconstruction/modmode-runtime/0x14099f260.c:633–670`,
the completed source Test0 checkpoint
`tyres/output/reconstruction/sport225-patch-case0-batch-seg18-20261205.checkpoint`,
and the separate native Test5 raw record
`tyres/output/reconstruction/sport225-patch-raw-20261130-18132/test-5.bin`.
No live process was used.

`tyres/reconstruction/qsa_patch_test_record.py` produces the 16-double
PatchR precursor plus the load/volume pair from a completed Full3D state
for Y-up Patch cases 0–6 with zero tangential targets. It uses the
native CRT ring rotation, fixed-pressure operating point, sequential sum
of all node contact loads and signed inner-surface air volume.

`tyres/tools/audit_sport_patch_source_test0_header.py` compared the
source summary with the native record in
`tyres/output/reconstruction/sport225-patch-case0-test0-source-record-summary-validated-20261205.json`.
Fourteen of sixteen header doubles are bitwise identical. The two ring
rotation fields differ at most `1.2560000480294364e-17` rad; summed
contact load differs by `1.0954977369692642e-08` N and air volume by
`2.983724378680108e-16` m³. The source final outer positions already
differ from native by up to `4.135580766728708e-14` m, so these small
differences are expected for independently solved states. This is a
native-seeded test and does not establish a source-only Patch table.
The audit admits only the completed, hash-matched checkpoint/report pair,
recomputes the full 3D convergence metric and checks the native raw
packet/TGM identity before comparing values.
