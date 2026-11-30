# Sport225 Patch case 0: source start and first force (2026-11-30)

`tyres/tools/compare_sport_patch_source_start.py` rebuilds the first full-mode case-5 mesh, mass, link, profile and bulk data from the exact one-point Sport225 TGM (SHA-256 `eb5aebde5123541c0ff8765c2eb70e45a39962e6d4732af2f6d22fbf596e7506`). It validates the native first-step packet `tyres/output/reconstruction/sport225-patch-step-20261130-41896/` against its manifest and saved observations. The packet is from installed ModMode SHA-256 `0a4ef600332836a269c0ccdb2a293f018bc3d9ed3d3e48ac07584edb4e938460`. The comparator uses that **same case-5 packet's** pressure, plane, gas, link transition, time/ramp and damping controls as explicit inputs. It does not claim to derive those controls from preceding cases.

The generic `prepare_source_state()` assembles bootstrap forces immediately. Native Patch case-5 `step_entry` instead has all 35,868 force doubles equal to zero. Resetting the TGM-built state forces to zero before `nonaxisymmetric_step()` matches the native initialization phase. This is a case-specific start rule, not a change to the generic relaxation driver.

| Boundary | Exact source/native values |
|---|---:|
| Initial positions | 35,868 / 35,868 float64 components |
| Initial velocities | 35,868 / 35,868 float64 components |
| Initial masses | 11,956 / 11,956 float64 values |
| Initial forces after explicit Patch zero reset | 35,868 / 35,868 float64 components |
| First force return, full 11,956-node volume | 35,868 / 35,868 float64 components |

The original generic bootstrap forces match **0/35,868** zero native entry components, with maximum absolute difference `112.88093730711478 N`. The first source step refreshes rotations, advances ramp from `0.9051999999999829` to `0.9053999999999829`, uses `dt=1.1119519548956042e-06 s` and produces damping `0.9994`. The native packet ends before caller integration, so this capture does not compare first-step positions/velocities after drift. Report: `tyres/output/reconstruction/sport225-patch-step-20261130-41896/source-start-first-force.json`, SHA-256 `890f647b9eda209ae0588b4fa776fe8568cffd4e45494af64760510cd656c362`.

## Why the current drivers cannot establish a source-only step-538 trajectory

- `tyres/reconstruction/qsa_structural_pipeline.py` stops after structural cases 0..4; it does not enter the eleven Patch cases or carry the specific post-structural adaptive state into case 5. Native first case-5 ramp `0.9051999999999829`, damping `0.9993807857245779`, and process-global counter 122800 are already history dependent. In this comparator they are observed controls, not independently computed results.
- `tyres/tools/run_qsa_relaxation.py` calls `qsa_relaxation_driver.run_relaxation`, a generic prepared-state loop. That loop calls `nonaxisymmetric_step()` and a completion metric but **never calls `qsa_automated.adaptive_update()`** or the `99f260` 100-step block controller. Native process-global mean/residual history is sampled every fourth step and may reset/cap ramp, as shown in `patch-solver-static-control-flow-20261130.md`. A 538-step generic run with frozen starting controls would therefore be an unvalidated alternative trajectory.
- The first native force packet lacks `step_exit` after integration; the positive-contact packet only retains phases at step 538. Neither packet contains the intervening state or rotation-refresh history. The separate same-step step-538 bulk capture proves that native rotations close its force gap when supplied, not that a source trajectory generated those rotations.

The narrow next oracle is a **single native step-0 integration exit** with the current case-5 start packet, then bounded checkpoints around native steps 32, 128, 512 and 538 containing full node state, plane/ramp/damping, process-global adaptive history and rotation snapshots at refresh boundaries. A source controller should first replay case-5 100-step block/scheduler semantics and compare step 1, then bisect the earliest divergent checkpoint. Capturing process-global scalar history every fourth step is small and would distinguish ramp resets from force/integration drift. Finally the preceding five structural cases and the Patch transition must produce the case-5 starting controls without a native seed. Do not infer an exact 538-step trajectory from the exact first force and one late same-state force comparison.

Reproduce the bounded comparison with a fresh output path:

```powershell
python tyres/tools/compare_sport_patch_source_start.py tyres/output/reconstruction/sport225-patch-step-20261130-41896 tyres/scenarios/qsa_matrix_validation/sport225_onepoint_legacy.tgm --out tyres/output/reconstruction/sport225-patch-step-20261130-41896/source-start-first-force-repeat.json
```
