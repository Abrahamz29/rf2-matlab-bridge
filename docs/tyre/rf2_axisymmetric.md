# Axisymmetric QSA assembly and step

`tyres/reconstruction/qsa_axisymmetric.py` reconstructs ModMode `1400b7280`,
`1400b9a40`, `1400b9d20`, and the active-sector branch of `1409a3cd0`.
Binary source notes: `references/rf2-reconstruction/qsa-axisymmetric-assembly.md`.

The API consumes the full allocated position, velocity, mass and force arrays.
It overwrites sector-zero initial forces, processes bulk sectors zero then
N-1, seven directional links (7,0,1,2,3,4,5), pressure sectors N-1 then zero,
sector-zero anchors and sector-zero outer-plane contact. It keeps both endpoint
writes. Unvisited force and contact entries retain their supplied values.

Normalizers use selected outer nodes in sector zero; selected global forces and
torques are divided by N. Patch force is normalized within the active selection.
Centrifugal force acts in Y only, without the full-path finite-difference blend.
Plane magnitudes are stored without an invented circumference multiplier.

The step integrates only the active sector and rotates its updated positions and
velocities into sectors one and N-1. Other positions/velocities remain unchanged.
Automatic damping observes velocities from the entire allocation. Gas volume uses
the native axisymmetric volume path. Load control sums the complete carried
contact array. `previous_forces` contains only the history slots actually copied.
Pass `result.assembly.plane_magnitudes` into the next step explicitly.

Eight directional link coefficients are required per profile, including reversed
rest lengths prepared by source initialization. Four-slot full-assembly inputs
cannot be reused unchanged. Rotation records are retained between calls.
The assembly call refreshes rotations when the incremented uint32 counter has
its low five bits clear. Assembly proof: `9a3ebb` increments the counter,
`9a3ebe` tests `0x1f`, `9a3ec2` sets R8B, and `9a3ed1` calls `0b7280`.

Validation: analytic small mesh checks cover traversal order, inactive state,
selection normalization, seven-link endpoint writes, history, damping and
neighbor synchronization. Native live axisymmetric parity and convergence are
not yet validated. This module alone does not implement automated QSA tests or
claim equilibrium.

Run: `python -m unittest tyres.tools.test_qsa_axisymmetric -v`.

## Source adapter and bounded run

`prepare_source_state(model, settings, axisymmetric=True)` prepares all materials,
eight directional link slots, source plane/anchor coefficients, and bulk records
once. It initializes force observation with the axisymmetric assembler. Its
`plane_magnitudes` accompanies the returned state. The bounded driver retains
both force and contact arrays, reuses material records, and evaluates completion
on 138 active nodes with the full 28,980-node denominator for the R1 source.

Reproduce:

```powershell
python tyres/tools/run_qsa_axisymmetric.py tyres/cache/tgm/BFGoodrich_g-ForceR1_205-50-R15x7__df045992c91e.tgm --settings tyres/scenarios/qsa_source_relaxation32.json --out-dir tyres/output/reconstruction/r1-source-axisymmetric128 --steps 128
```

Choose a fresh output directory. The tool writes a flushed JSONL trace, final
compressed state, separate carried contact scalars, and a report. The checkpoint embeds carried contact scalars and validates source/settings/helper hashes on resume. Static preparation currently creates
all bulk cells once; each step evaluates only the two adjacent sector bands.

The actual 128-step R1 run took47.47s. Combined error decreased from25.87882 to
9.91163N, versus threshold0.000164099689N. The score reached0.406894%, hence
**not converged**. Simulated duration was0.0001215435382s and contact remained0N.
All final state/contact entries were reopened and checked finite. Versioned
trace and artifact hashes: `references/rf2-reconstruction/r1-source-axisymmetric128.json`.
The explicitly supplied timestep7.304299170703125e-6s was independently reproduced
by the source calibration; the scenario multiplier remains0.13. These are bounded
offline integration results, not native axisymmetric parity evidence.

## Native single-step comparison,2026-11-22

Read-only captures `r1-native-axisym-step0-20261122/qsa-snapshot.json` and
`r1-native-axisym-step1-20261122/qsa-snapshot.json` establish one counter transition
FFFFFFFF→0 with symmetry enabled. The tool `compare_native_qsa_step.py` now
selects the mode from captured flags, consumes eight directional source links,
uses after-step history only for the138 active states, retains inactive forces,
and carries the captured `contact90` values.

For this stationary reference-temperature initial state, all414 active position
components and all414 active velocity components match native exactly. Damping
is exactly0.9995 and dt9.495588921914063e-7s. Reconstructed active integration
forces differ from forces inferred from native velocity by at most3.6621e-15N.
Before-force versus recorded active history is exactly equal. Post-UI active
forces are a separate diagnostic (maximum5.7661e-9N).

The complete captured allocation is not identical to direct step output:
non-neighbor sectors have also been updated in the captured application state.
Rotating the reconstructed active sector into every sector explains the capture
to5.5511e-17m and3.4694e-18m/s. The observer expansion is now independently confirmed by controller1407dc350: every eight UI frames it calls9a4850(QSA,0,0) and restores the symmetry flag. This is separate from integration: the saved9a3cd0 code explicitly writes only
the two adjacent sectors. The adjacent-sector comparison alone differs by at
most1.0061e-16m and1.1926e-17m/s, consistent with distinct trig evaluation angles.
The binary observer callsite and ASM are recorded in references/rf2-reconstruction/qsa-axisymmetric-assembly.md.

Report and input hashes:
`references/rf2-reconstruction/r1-native-axisym-step-comparison.json`.
This validates one active-sector integration step with supplied native initial
geometry/history/controls, source masses/links/bulk. It does not establish
native multi-step equivalence, loaded contact, or equilibrium convergence.


## Resuming bounded runs

The axisymmetric CLI accepts `--resume path/to/final-state.json.gz` and optionally
`--sse-helper tyres/output/reconstruction/native/rf2_sse.dll`. The latter uses the
verified local CPU RSQRTSS helper for native inverted-tetra repair; exceptional
branch native parity remains unmeasured. The helper hash must match when resuming.
Source hash, complete settings hash, masses, dynamic array sizes, rotation shapes,
finite values and the carried plane array are checked before a resumed step.
The output directory must be fresh. `--steps` means additional bounded steps;
JSONL iteration numbers and checkpoint iteration are cumulative. Simulation time
in each run report/trace is duration since that run segment started.

Four-step versus two-step/save/load/two-step small-mesh states and carried contact
arrays match exactly. Tests also reject source/settings/helper mismatch and NaN
contact. Checkpoints made by the earlier separate-contact-file prototype are
intentionally rejected; they are not silently treated as zero-contact states.

## 2048-step continuation checkpoint

The actual R1 run completed2048steps in641.48s, representing1.944697ms simulated
time. Error25.87882→0.495773788N, score1.81933%, maximum active speed0.322901m/s;
threshold remains0.000164099689N. No contact and no nonfinite state occurred.
The final embedded-contact checkpoint was reopened and validated. Fulltrace and
artifact hashes: `references/rf2-reconstruction/r1-source-axisymmetric2048.json`.

A same-controls continuation was launched with8192 additional steps and periodic
128-step checkpoints under `tyres/output/reconstruction/r1-source-axisymmetric10240`.
Its starting error exactly equals the previous final error. That in-progress run
must not be represented as converged until its report establishes the criterion.

## Validated buffer reuse

The bounded axisymmetric driver now admits a fast internal buffer path only
for immutable float tuples after the first fully validated step. Every resulting
full position/velocity/force allocation and carried contact array still receives
shape and finiteness checks at the driver boundary. Public primitive defaults
remain validated. Static topology checks are currently retained every step.
No multiplication/addition or force traversal order changed.

Eight actual R1 steps produced identical full state and trace with reuse on/off.
Indicative concurrent-process timings:3.2053s without reuse,1.5183s with reuse.
See `references/rf2-reconstruction/axisymmetric-buffer-reuse-benchmark.json`.
The existing8192-step continuation was not restarted or changed by this edit.

## End of the separate bounded trajectory

The continuation reached its global10240-step limit and exited successfully.
Final combined error0.001747645793N remains above0.000164099689N; score30.64271%.
It is not converged. The resumed8192-step segment took3107.57s and simulated
7.778786ms, in addition to the initial2048-step segment. Final28,980state vectors
and carriedcontact entries were reopened and finite. No contact occurred.

Report and immutable trace/checkpoint hashes:
`references/rf2-reconstruction/r1-source-axisymmetric10240.json`.
This bounded150kPa/298.15K trajectory is preserved but not continued further;
actual source-grid Auto structural tests now take priority. It is neither
promoted to an Auto baseline nor used as a converged lookup condition.
