# Completion evidence for the rFactor 2 tyre reconstruction

Audit date: 2026-11-29. Scope: the user-requested path from a TGM tyre through
QSA equilibrium, its calculated 6×6 matrix and lookups, to runtime contact
force. This is a requirements audit of current artifacts, not a new native
measurement or a claim that the full model has been reconstructed.

## Requirement-by-requirement state

| Required boundary | Current direct evidence | Status and decisive remaining proof |
|---|---|---|
| Source identity and TGM/container layout | `docs/tyre/rf2_reconstruction.md`, `docs/tyre/rf2_matrix_pipeline.md`, `tyres/tools/tgm_container_schema.py`, `tyres/tools/tgm_container_writer.py`; hashes in individual native reports | Version-scoped parser, writer, record ordering and checksums are implemented. Exact behavior on another EXE or malformed/legacy variant is not implied. |
| TGM → structural geometry, materials, forces | `docs/tyre/rf2_structural_pipeline.md`, targeted native geometry/force reports linked there | Individual preparation and force kernels have narrow parity checks. Need a fully source-generated, native-compared equilibrium state for the same R1 P/T/ω² point. |
| Five structural observations → one compliance matrix | `references/rf2-reconstruction/r1-auto-baseline-converged.json`, `r1-auto-fx-converged.json`, `r1-auto-mx-converged.json`, `r1-auto-frame128-summary.json`, `r1-native-fy-trajectory-parity.md` | **Incomplete.** Offline baseline/Fx/Mx passed their unchanged residual thresholds. Fy after 600 steps has MAX+MEAN 21.20547 N versus 0.01640997 N; My has not started. Native same-state Fy matches through step 4 within 5.30e-8 N maximum force difference, but differs by 0.3233 N at step 32; the first observed material divergence lies between them. A completed native matrix recorder is armed, with no result yet. |
| Matrix arithmetic and 12 stored inverse fields | `tyres/reconstruction/qsa_compliance.py`, `tyres/tools/test_qsa_compliance.py`, `references/rf2-reconstruction/qsa-native-matrix-comparison-checklist.md`, `r1-stored-matrix-analysis.md` | The 20 assignments, six linear solves and 12-field selection are reconstructed. The stored-record inverse check is conditional algebra; it does not validate a newly computed native matrix. Native same-epoch 36 values, ring observations and 12 header values after completed cases remain to be compared. |
| Remaining LookupV2 and PatchV1 generation | `docs/tyre/rf2_matrix_pipeline.md`, container writer/round-trip tests, `docs/tyre/rf2_qsa_volume_pipeline.md`, `references/rf2-reconstruction/qsa-patch-r-midpoint-correction.md`, `qsa-patch-d-generation.md`, `patch-v1103-load-expansion-and-write-shape.md` | Existing R1 lookup/patch payloads round-trip. PatchV1 R midpoint correction, volume coefficient insertion and the 13-position working D producer are statically reconstructed. The native loader expands legacy seven-position rows to thirteen; the writer stores the actual thirteen-position length without changing version 1.103, and both shapes are supported locally. The ten source contact records per case, eleven completed patch cases, source-generated lookup grid and native same-case comparisons remain. |
| Lookup → Runtime52 | `docs/tyre/rf2_matrix_pipeline.md`, `tyres/tools/test_lookup_runtime.py`, R1 eight-corner report linked in the matrix overview | 52/52 fields match one interior original-lookup query. Need same check against newly generated lookup, plus selected boundary/extrapolation cases and the separate double volume-coefficient path. |
| Runtime segment and collision candidates | `references/rf2-reconstruction/r1-native-segment-producer-comparison.json`, `r1-native-full-bvh-comparison.json`, `r1-native-triangle-admission-comparison.md`, `runtime-segment-input-provenance.md`, `runtime-bvh-build-provenance.md`, `r1-contact-growth-and-persistence-gate.md` | All 504 prepared segments match 3,024/3,024 native coordinates from one invocation. A later full-tree BVH capture matches all 16 ordered candidates and 128/128 fields; the earlier accepted-leaf replay matched 17 records. The selected-pool admission update matches 40 active slots, 17 indices and 102 stored qwords. A separate native collision step grows the list from 17 to 20 contacts, appending IDs 291/290/289 with positive depths. Bristle depth, angular-speed scalar, predicted-frame origin and BVH build algorithm are identified; TGM-only preparation of Runtime52/frame/tree, per-candidate inactive admission and multi-step persistence remain open. |
| Prepared contacts → force, torque and history | `references/rf2-reconstruction/r1-native-admitted-force-comparison.json`, `docs/tyre/rf2_force_exactness.md` | 40 loaded contacts in a connected step and an earlier 54-contact prepared phase match the recorded boundary. Need independent contact creation and multi-step state evolution from source/previous state before claiming TGM→force prediction. |
| Physical tyre validity | `references/rf2-reconstruction/r1-measurement-validation-inventory.md` | 19 unique R1 tTool observations at one pressure/temperature setting, no independently measured tyre-rig series in the checked corpus. Software parity cannot establish real force/moment, thermal, wear or uncertainty accuracy. Obtain measured curves/time series across load, slip, pressure and temperature if physical fidelity is part of acceptance. |

## Priority and acceptance gates

1. **Complete the first structural operating point.** Preserve source/settings/
   checkpoint hashes; diagnose the Fy transient with unchanged criterion, then
   continue Fy and My only on admitted finite checkpoints. Accept the full
   matrix only when all five cases finish and the 36 compliance values and 12
   stored inverse fields have been recomputed. The offline residual is an
   internal convergence criterion, not native force error. A native tTool
   end-state comparison requires same EXE/TGM, operating point, completed test
   marker, ring observations, matrix and header epoch as specified in the
   [native matrix checklist](qsa-native-matrix-comparison-checklist.md).
2. **Close the contact input boundary.** Reproduce the 504 segments from
   same-invocation Runtime52, predicted frame, producer scalars and e00 map;
   compare segment endpoints before testing BVH traversal and admission.
   Separately preserve previous-contact state and replay more than one loaded
   step into the already exact force phase. The 17 accepted leaves prove only
   arithmetic on the observed accepted set.
3. **Generate a new lookup and patch set from source tests.** Verify every
   declared P/T/ω² record and each patch case, then run the runtime query and
   contact chain against that newly calculated data. Round-tripping an original
   TGM must remain a separate format gate.
4. **Validate behavior at the correct evidence level.** Native phase parity,
   offline convergence, and independent tyre measurements answer different
   questions. Record units, signs, slip definitions, operating conditions and
   uncertainty with any force/moment series. The existing 19 tTool exports are
   useful simulator baselines, not physical rig truth.

## Test coverage and documentation cautions

The targeted unit suites (`test_qsa_compliance.py`,
`test_tgm_container_schema.py`, `test_tgm_container_writer.py`,
`test_lookup_runtime.py`, `test_runtime_force_phase.py`, and the accepted-leaf
tests) check local contracts; the linked native JSON reports check specific
EXE/TGM/epoch boundaries. Neither a broad green unit suite nor a single exact
phase report covers the full input-to-force chain. All tables and captures
must be tied to the same version and operating point before composing their
claims.

The seven targeted suites above passed 38 tests with
`$env:PYTHONPATH='tyres/tools'; python -m unittest tyres.tools.test_qsa_compliance tyres.tools.test_tgm_container_schema tyres.tools.test_tgm_container_writer tyres.tools.test_lookup_runtime tyres.tools.test_runtime_force_phase tyres.tools.test_rf2_accepted_leaf_schema tyres.tools.test_compare_native_accepted_leaves`.
The container tests import their sibling modules directly, so a plain
repository-root module invocation without that path fails at import time;
that is a test invocation requirement, not a model result.

`docs/tyre/rf2_reconstruction.md` is a progress ledger and still describes the
late triangle candidate depths as needing segment inputs. The newer
`r1-native-accepted-leaves-comparison.json` resolves **that leaf arithmetic**;
the remaining upstream and BVH limits above still apply. This audit uses the
newer report for that boundary without treating the entire ledger as current.

No existing implementation, native process or capture was changed for this audit.
