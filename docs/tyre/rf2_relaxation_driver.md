# Bounded source QSA relaxation

`qsa_source_state.py` prepares source geometry, masses, links, anchors, contact
coefficients and bulk records once. `qsa_relaxation_driver.py` then reuses that
state for bounded non-axisymmetric stepping. It does not rebuild the tyre each
iteration. Only the native rotation refresh updates prepared bulk rotations.

Example full-mesh run:

```powershell
python tyres/tools/run_qsa_relaxation.py tyres/cache/tgm/BFGoodrich_g-ForceR1_205-50-R15x7__df045992c91e.tgm --settings tyres/scenarios/qsa_source_relaxation32.json --out-dir tyres/output/reconstruction/r1-source-relaxation32 --steps 32 --checkpoint-every 16
```

Output directories must be empty to prevent overwriting previous results.
The example explicitly transfers the observed native base timestep
7.304299170703125e-6s into scenario settings, with user multiplier0.13, ramp1,
initial counter0xffffffff, fixed absolute pressure251325Pa and external101325Pa.
It uses source tread coefficients even though the contact plane remains clear,
and the source transition blend0.8571428571428571. The source-only preparation
does not load a native snapshot; the timestep is nevertheless an explicit
observed-control input, not recalibrated by this driver. A separate full-source
calibration subsequently reproduced exactly the same value; its report is
`tyres/output/reconstruction/r1-full-calibration-native-transition.json`.

## Observation and force history

`--observation integration` (default) evaluates completion using the force that
was assembled before that step's drift. `--observation recompute` models the
optional native9a44c0 getter: recompute pressure from current volume if needed,
rebuild forces without refreshing rotations, and keep those forces as the next
step's history. This second mode changes state, not merely the plot or log.
It also costs an extra full force assembly each iteration. The run records
which mode was selected; the two traces must not be presented as identical
integration semantics.

Completion follows the native max-plus-mean force metric and its mass-scaled
threshold. A completed numerical metric does not prove physical accuracy.
The driver stops when the metric is satisfied, unless
`--continue-after-complete` explicitly requests the entire bound. A run that
reaches its step limit reports that reason even if it has not converged.
If a scenario omits contact stiffness, a noncontact admission check runs before
and after every step so later penetration cannot silently lose contact forces.

## Trace and checkpoints

`trace.jsonl` is flushed after every completed iteration. It includes the native
counter, dt, accumulated simulated time, ramp, damping, rotation refresh,
pressure, contact load, plane offset, maximum speed and displacement, force
norms, threshold, completion percentage and the completion boolean.

Compressed `checkpoint-NNNNNN.json.gz` files preserve dynamic positions,
velocities, current forces, masses, counter/ramp/damping, plane/patch controls
and every cell's current rotation. They include source/settings hashes and
observation mode. Temporary files are renamed only after writing completes.
Checkpoints require matching static source/settings preparation; they are not
standalone tyre models and the CLI does not yet expose a resume operation.
`report.json` records the bound, executed steps, stop reason, final metric,
wall/simulated time, source/settings provenance and checkpoint names.

## Verification scope

Five driver tests compare repeated execution with explicit individual steps,
verify post-drift observation updates force history, test completion/empty
bounds and noncontact admission, inspect compressed checkpoint contents and run
two steps from a separately prepared four-sector source model.
Native single-step agreement is documented separately in
`rf2_native_step_validation.md`; it does not establish multi-step agreement.
The hardware-dependent inverted-tetrahedron repair is available with explicit
`--sse-helper PATH.dll`; without it, that branch is rejected. It has analytical
hardware tests, not a native inverted-element trajectory comparison.
Automatic timestep calibration belongs to its separate reconstruction workflow.

## Recorded full R1 run

The32-step full source run completed on2026-11-22 in276.58seconds wall time,
including initialization and checkpoint writing. It retained28980 states and
14280 bulk cells. Trace and hashes are preserved in
`references/rf2-reconstruction/r1-source-relaxation32.json`; dynamic checkpoints
at16 and32 are in the output directory and were reopened and checked for finite
state arrays and complete cell rotations.

Simulated time reached3.0385884550124975e-5seconds. Combined force error fell
from25.878820984664525N to14.707457864848859N; the native threshold remained
0.01640996890820712N. Reported completion rose from2.51815% to3.34030%.
The final maximum nodal speed was1.5217572381849416m/s and the final maximum
step displacement1.4449981172724018e-6m. Contact load remained zero.
The run stopped at the requested bound and **did not converge**. These values
demonstrate an executing prepared-state loop, not a settled tyre or validated
multi-step native trajectory.

## Resuming checkpoints

`--resume PATH.json.gz` restores positions, velocities, forces, all bulk
rotations and control history onto freshly rebuilt static coefficients. Source
and settings hashes, observation mode, dimensions, masses and finite values
must match. Use a new empty output directory; the previous checkpoint is not
modified. Iteration numbers continue from the checkpoint; `steps_completed`
and simulated time describe the new run segment only.

A test splits a four-step trajectory at a rotation refresh and obtains exactly
the same final state after serialization/restoration as the uninterrupted run.
The actual full R1 checkpoint32 also passed source rebuilding and zero-step
restoration with identical decoded checkpoint contents. Evidence:
`references/rf2-reconstruction/r1_checkpoint_restore_20261122.json`.
