# QSA lookup and runtime-force completion audit (2026-11-30)

Scope: exact installed ModMode build and retained R1/Sport225 fixtures. This is a repository and native-evidence audit, not a new binary measurement. “Complete” below means independently generating the requested result from TGM plus declared scenario inputs, without substituting an unobserved native intermediate state. Software parity and real-tyre accuracy are separate claims.

## What is established

- The structural record layout and algebra are understood: five structural cases per pressure/temperature/rotation-squared point produce one 6×6 compliance matrix; six solves yield twelve stored inverse entries. `docs/tyre/rf2_matrix_pipeline.md`, `tyres/reconstruction/qsa_compliance.py`, and the completed native one-point packet in `sport225-onepoint-native-matrix-route-20261130.md` support this. In that packet, inversion reproduces all twelve stored fields exactly. A second fresh one-point run reproduced its entire 1,760-byte record bytewise (`sport225-fresh-matrix-repeat-result-20261130.md`).
- Grid context matters. In native one-point, two-pressure and full original-grid runs at an otherwise identical Sport225 target condition, four C entries and all 196 per-node fields change. The fresh original-grid run reached case 144 but still disagrees with the historical source record 28 in all twelve inverse fields and 196 per-node fields (`sport225-full-grid-record28-route-20261130.md`). The record's generating executable and solver history are not preserved; grid history alone is insufficient to explain the historical difference. The process-global adaptive scheduler provides a static causal route, not an isolated measured cause (`sport225-ghidra-grid-history-audit-20261130.md`).
- At Sport225 Patch case 0, the raw native records for ten tests, the processed sample path and the D encoder have bounded comparisons. The raw-to-processed replay matches 25,480/25,480 doubles across matched but distinct native runs (`sport225-patch-raw-native-parity-20261130.md`). At first positive contact, the same-step contact scalar matches 11,956/11,956 doubles; from **native post-bulk forces**, the tail matches 35,868/35,868 force components, and from **native final forces**, one integration matches positions and velocities 35,868/35,868 each (`sport225-first-positive-contact-parity-20261130.md`). These seeded boundaries do not constitute an independently generated Patch solution.
- The R1 runtime lookup built from its existing TGM records matches all 52 float32 values in one force-bearing native phase, and substituting those values preserves exact final force/moment replay (`r1-source-runtime52-force-overlay-20261130.md`). The existing lookup remains an input; it is not a freshly solved complete QSA output.

## Missing proof for a complete reconstruction

| Dependency | Current evidence boundary | Required proof |
|---|---|---|
| Nonlinear Patch solve | At step 512, source rotation refresh from the native position seed matches all 527,040 stored rotation doubles. A native-seeded source replay from 512 through 538 is bitwise exact at the compared force/state boundaries. A separate TGM-built case-5 start-to-512 replay finishes but differs from the native counter-512 state by up to 3.62 µm, 0.0272 m/s and 0.00386 N. | Localize the first start-to-512 divergence using the prepared native counter-0/3/32 recorder, then replay through successful convergence for all ten case-0 tests (`sport225-step512-to538-source-replay-20261130.md`, `sport225-case5-start-to512-compiled-result-20261130.md`). |
| QSA record generation | Native structural matrices and record arithmetic are observed at selected points; an independent source solver has not produced every completed point and all Patch/volume bodies. R1 offline Fy remains unconverged in the documented run. | Match all five settled structural cases, their observations, adaptive scheduler state and 6×6 C/K at several P/T/rotation points and tyres; then eleven Patch cases and the load-volume polynomial, including full record serialization. Never promote an unconverged frame to a record (`docs/tyre/rf2_matrix_pipeline.md`, `tyres/reconstruction/qsa_structural_pipeline.py`). |
| Historical Sport225 lookup | A fresh full-grid native target differs from the historical source record despite equal declared target inputs. | Establish provenance of the historical record, or explicitly treat it as a separate version/state target. Do not tune a current solver to that record without a matched generating environment (`sport225-full-grid-record28-route-20261130.md`). |
| Independent runtime force trajectory | Exact prepared-input force replay and source Runtime52 substitution exist. Initial R1 segments/BVH now match, but the prepared frame/terrain candidate/contact list and continuing state are not independently generated. Ghidra/live bytes show the normal `98f150` lookahead has `dt=0`; a separate positive-duration frame-helper replay is exact. | Start from declared terrain, motion and TGM, generate the `9ac770` prepared rigid-body state and native terrain/contact oracles, then compare multistep forces/moments without captured intermediate contacts (`rf2-tyre-reconstruction-status-20261130.md`, `r1-segment-frame-zero-lookahead-20261130.md`). |
| Physical accuracy | Nineteen unique local R1 tTool observations are simulator outputs at one pressure/temperature setting, not independent real-tyre measurements. | Compare against independent force/moment, transient, pressure, temperature and wear measurements with uncertainty and compatible slip/sign conventions (`r1-measurement-validation-inventory.md`). |

## Highest-value next measurement

The Sport225 rotation refresh and native-seeded late trajectory are now
verified. The first unresolved numerical boundary is earlier in case-5
stepping, between its exact TGM-built first force and the divergent
counter-512 endpoint. The R1 first-Fy microscopic residual was closed by
matching the native polar-normal accumulation order
(`r1-fy-first-step-bulk-norm-order-20261130.md`). Prioritize the prepared
same-invocation counter-0/3/32 and successful case-5 capture, then the
source-driven structural cases and remaining Patch cases. Broad grid and
physical validation remain necessary for the full model claim.
