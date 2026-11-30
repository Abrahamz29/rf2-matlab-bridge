# Sport225 case-5 steps 512→538: native-seeded source replay (2026-11-30)

Two fresh, distinct ModMode processes with the exact one-point Sport225 TGM supplied read-only native packets: step-512 refresh in `tyres/output/reconstruction/sport225-step512-rotation-20261130-30684/` and step-538 bulk entry/return in `tyres/output/reconstruction/sport225-step538-bulk-20261130-51324/`. Both executable hashes are `0a4ef600332836a269c0ccdb2a293f018bc3d9ed3d3e48ac07584edb4e938460`; both TGM hashes are `eb5aebde5123541c0ff8765c2eb70e45a39962e6d4732af2f6d22fbf596e7506`. Manifest SHA-256 values are respectively `3d4826095182f4eefa8333a6cce4b7d5ab59fc7f5119c8532ae029b7a9f2b91e` and `f1c41e689b9ab79bb782253c8d427d960c8adfaee57f53a81e501fa9af712748`. The packet validators verify each run's virgin state, allocation, thread, case, dimensions, chunk hashes and color-group topology before comparison.

The 5,856×10×9 stored rotation doubles after native step-512 refresh equal **527,040/527,040** historical rotation doubles before native step-538 bulk in the other run, bitwise. The same pressure, temperature, speed, timestep scale, plane, target, link transition and force controls are present. Ramp is 1.0 at both boundaries. Damping differs as expected during stepping: `0.9964543062390971` at step-512 bulk entry and `0.996446188462061` at step-538 bulk entry. This cross-run bridge is much stronger than simply assuming two fresh runs followed the same path, although it remains a comparison of two processes.

`tyres/tools/compare_sport_step512_to538.py` rebuilds all static cells, links and masses from the TGM. At native `0ba210` entry for counter 512, the caller has already copied the previous force vector into each node's `+0x98` slot. The replay seeds only current positions, velocities and that previous force vector from this native packet, sets source counter 511, and uses the observed case controls. The first source call refreshes rotations. It then executes source steps 512..537 and compares the resulting pre-step-538 state against the independent native packet; one more source force call compares native step-538 post-bulk.

| Boundary | Exact source/native values |
|---|---:|
| Step-512 post-bulk force | 35,868 / 35,868 float64 components |
| Before step 538: position | 35,868 / 35,868 float64 components |
| Before step 538: velocity | 35,868 / 35,868 float64 components |
| Before step 538: previous force | 35,868 / 35,868 float64 components |
| Before step 538: ramp, damping, plane | all exactly equal |
| Step-538 post-bulk force | 35,868 / 35,868 float64 components |

The report is `tyres/output/reconstruction/sport225-step512-rotation-20261130-30684/comparison-to538.json`, SHA-256 `340e7494663252c1b286be96efbc7349c5561fd8bf7a8a35251e628ed89d2ef8`. This verifies a **26-step native-seeded source trajectory and both endpoint bulk forces**. It does not derive the step-512 dynamic seed or case-5 controls from TGM and preceding solver cases; nor does it prove all 538 steps from case start or final Patch equilibrium. The generic replay does not call `qsa_automated.adaptive_update()`. Saturated ramp at both observed endpoints and exact intervening state show that missing scheduler handling did not change this particular 512→538 segment; this does not establish the earlier segment.

## Earliest remaining trajectory dependency

At first native case-5 `step_entry` in `tyres/output/reconstruction/sport225-patch-step-20261130-41896/`, the ramp is `0.9051999999999829`, damping `0.9993807857245779`, and process-global adaptive counter 122800. The captured three recent mean fields are `0.004459460467814661`, `0.004504131169760762`, `0.004459460467814661`, with zero stagnant samples. Their addresses map respectively to `previous_mean`, `previous_previous_mean`, `reference_mean` in `tyres/tools/rf2_automatic_history_snapshot.py`. `tyres/reconstruction/qsa_automated.py` defines `adaptive_update()` and can take these as an explicit initial history; its `round_to_int` input is immaterial for the observed `step_factor=1.0` because the rounded expression is exactly zero. Thus the captured fields are sufficient to **initialize a native-seeded scheduler hypothesis**. They are not sufficient to verify it: `tyres/tools/run_qsa_relaxation.py` does not invoke `adaptive_update()`, and no native post-integration step-1 or step-32 state/global packet exists. `tyres/reconstruction/qsa_structural_pipeline.py` stops after case 4 and does not generate the case-5 start controls. The 41896 first-step packet has `force_exit` before integration and therefore cannot validate source step-1 positions/velocities against the next native state.

The narrow next oracle is same-run case-5 **step-0 or step-1 integration exit** plus the process-global adaptive fields, followed by a full-state checkpoint at step 32 (and its post-refresh rotations). A source Patch controller should use the captured case-5 start controls/history, call `adaptive_update()` at the native four-step cadence, and compare the earliest checkpoint before attempting a 512-step run. To remove the native start seed entirely, extend the structural pipeline through the case-4→case-5 transition and verify the generated ramp, damping, plane and adaptive history. A single first-step force match and the 512→538 short replay do not prove that transition.

Reproduce with a fresh output path:

```powershell
python tyres/tools/compare_sport_step512_to538.py tyres/output/reconstruction/sport225-step512-rotation-20261130-30684 tyres/output/reconstruction/sport225-step538-bulk-20261130-51324 tyres/scenarios/qsa_matrix_validation/sport225_onepoint_legacy.tgm --out tyres/output/reconstruction/sport225-step512-rotation-20261130-30684/comparison-to538-repeat.json
```
