# Sport225 first-force native/source comparator

**Historical diagnostic updated:** the 294-row difference described below
used the virgin UI condition instead of the TGM structural grid condition.
The corrected source replay matches all recorded first-step forces bitwise;
see `sport225-case0-entry-recompute-parity-20261130.md`. The bracket recorder
remains available for studying exact UI call chronology if needed.

Prepared 2026-11-30 from the local first-force recorder, the one-point
Sport225 TGM, and `tyres/reconstruction/qsa_axisymmetric.py`. No new native
capture was made for this comparator. Its script is
`tyres/tools/compare_sport_case0_force_bracket.py`.

The recorder stores complete state immediately before and after the first
automated case-0 `0b7280` call. The comparator revalidates packet, manifest,
recorder script, compact lookup, executable and TGM identities, the native
call's pressure and refresh flag,
the stable allocation and unchanged motion/mass fields. It checks the TGM-built
starting positions, velocities and masses against native **before** calling
the source force assembler. It also requires the native header's plane,
selected-force, torque, width and patch-force controls to equal the prepared
one-point case-0 controls.

Two comparisons are kept separate:

1. The source initializer's precomputed force/contact against the native
   *pre-call* force/contact. This measures how much of the apparent tTool
   pre-integration scratch can be obtained from the TGM alone.
2. Source `assemble_axisymmetric` with **native pre-call force and contact
   arrays** plus TGM-built geometry, bulk groups, links and coefficients,
   against the native *post-call* force/contact arrays. This is a native-seeded
   first-force boundary, not an independent TGM-to-matrix reconstruction.

The output reports exact binary64 component and row counts, maximum absolute
difference, first mismatching node/axis, changed force counts, first-node
source-stage forces, and SHA-256 identities for inputs and source modules. It
does not guess which internal phase caused a difference because the new packet
brackets the full `0b7280` call. If the final force differs, a later phase
capture is needed before modifying bulk, links, pressure or anchors.

After a successful fresh bracket capture, run with a new output file:

```powershell
python -B tyres/tools/compare_sport_case0_force_bracket.py tyres/output/reconstruction/sport225-case0-first-force-bracket-<run-id> 'C:\Program Files (x86)\Steam\steamapps\common\rFactor 2\pTool\sp1.tgm' --out tyres/output/reconstruction/sport225-case0-first-force-parity-<run-id>.json
```

As an independent diagnostic from the **existing** combined first-step
capture, `prepare_source_state` at the one-point case-0 condition matches
11,662/11,956 native pre-step current-force rows; its first node has source
`Fx=+20.323985970003307` N versus native
`Fx=-102.03849480191118` N. The 294 differing rows are consistent with
the observed active and neighboring sectors. This is not proof that the tTool
UI getter produced the native scratch; its caller was not recorded.

Verification before a new run: the comparator compiles. Three targeted tests
check binary64 sign, field offsets and packet bounds; one constructs a valid
stationary bracket from retained first-step bytes and exercises the complete
comparator path, confirming the 294-row precomputed-force difference and a
divergent seeded post comparison. This synthetic bracket is a wiring test,
not a native force-assembly observation. `git diff --check` passes. The full
comparator awaits its matching native bracket packet.
