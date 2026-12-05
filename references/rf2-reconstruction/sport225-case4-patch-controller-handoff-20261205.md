# Sport225 Case 4 to Patch T0 controller handoff

The independently integrated Case-4 source checkpoint
`tyres/output/reconstruction/sport225-case4-batch-seg07-20261205.checkpoint/`
completed at local step 12,400 / global scheduler 122,800 with recomputed
full-state residual `0.014251043798718815 N`, below
`0.019311250722447982 N`. The source report, checkpoint hashes, TGM,
executable and active solver/kernel hashes are checked by
`tyres/tools/derive_sport_patch_t0_controller_from_source_case4.py`.

The adapter writes fresh, hash-bound
`tyres/output/reconstruction/sport225-patch-t0-sourcecase4-controller-20261205-v2/controls.json`
and `history.json`. Ramp `0.9051999999999829` and damping
`0.9993807857245779` come from the converged source Case-4 state;
the five adaptive-history fields come from its source controller.
No native Case-4 header values at `+0x18` or `+0x28` are read as seeds.
Static base settings are carried from the source Case-4 entry, whose
initial condition ultimately has the documented native idle-snapshot
ancestry.

The controls file is **pre-Patch-T0 base input** for the existing Patch
solver. Patch setup replaces the plane height, selected load and other
test-specific fields from whichever structural grid is chosen. Using the
retained native structural record solely as a comparison oracle, the
resulting Patch-T0 settings match all 26 fields in the old native-seeded
Patch-T0 controls exactly; the five history fields also match exactly.
The audit compares every nested floating-point value as binary64, including
the sign of zero. It recomputes total mass directly from the source state
and verifies that mass against the initial captured condition. The native
grid comparison packet's digest, range ordering, bounds and record size
are checked before use.
`audit.json` records both empty difference maps, comparison-input hashes,
and the source Case-4 checkpoint identity. The source additionally carries
TGM-derived `patch_case_target_offsets=(5000,5000)`, unused in Patch T0.

The new files are accepted by the existing Patch solver input reader.
Old Patch checkpoints retain their original provenance; this equality
of controller/history inputs does not relabel their structural-grid or
trajectory ancestry. A future fully source-grid Patch run can use the
new controls/history with its own grid and fresh checkpoint lineage.

Sources: pinned local Sport225 TGM, source Case-4 report/checkpoint, and
retained native Patch-T0 controls/history/grid for comparison only.
