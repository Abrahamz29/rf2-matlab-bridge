# rFactor 2 tyre reconstruction: verified boundaries, 2026-11-30

This is a status map for the exact ModMode executable and the R1/Sport225
fixtures named in the linked notes. "Exact" means bytewise agreement at the
stated boundary and fixture; it does not imply a universal tyre model or
physical validation.

| Chain | Current evidence | Next unclosed boundary |
| --- | --- | --- |
| TGM to QSA lookup grid | Sport225 one-point and full-grid structure, output layout and matrix arithmetic have native comparisons in `sport225-onepoint-native-matrix-route-20261130.md` and `sport225-full-grid-record28-route-20261130.md`. | Independent generation of every grid point across multiple source tyres and operating conditions. |
| PatchV1 case 0 | Ten native pre/post contact-test packets; solved outer state copies to all 6,370 depth and 6,370 contact scalar slots bitwise; source area/fallback/fill matches 25,480/25,480 processed values across separate runs; D generation matches 7,644/7,644 float32 values. A separate first-step packet contains full 11,956-node state; the Offline-Assembler matches all 35,868 force doubles at post-bulk and again at force exit. Plane-contact load is still zero in that first step. See `sport225-patch-raw-native-parity-20261130.md`, `sport225-patch-first-force-parity-20261130.md` and `qsa-patch-d-generation.md`. | Reproduce subsequent integration, the first positive-contact force call and 100-step convergence, then other Patch cases. |
| R1 runtime collision structure | TGM-derived 504 initial segments match all 3,024 endpoint doubles; independent builder matches 495 nodes, 504 reordered records and both maps bytewise. Source profiles, angles and map also reproduce all 3,024 updated segment doubles when supplied the captured ring frame. See `r1-initial-segments-source-parity-20261130.md`, `initial-bvh-builder-native-parity-20261130.md` and `r1-updated-segment-source-overlay-20261130.md`. | Generate the updated ring frame, terrain candidates and active contacts without native intermediate state. |
| R1 QSA first Fy step | Prepared force kernels and links are extensively matched. The remaining first-step bulk residual is 119/86,940 components at 44 nodes, maximum vector error about 6.55e-14 N; see `r1-fy-bulk-hotspot-oracle-20261130.md`. | Compare 88 contributing bulk cells at the same step to distinguish preparation from arithmetic. This microscopic residual is a software-parity check, not a measured tyre-force error. |
| Measured force/thermal/wear behavior | The current measurement inventory and missing channels are in `r1-measurement-validation-inventory.md`. | Compare independent physical force/moment, transient, pressure, temperature and wear data before claiming real-tyre accuracy. |

The highest-value next Ghidra-assisted probe is one **full-volume Patch solve
step**, including the force-assembly input and output, at automated test 5.
The static call map is `patch-solver-static-control-flow-20261130.md`; the
reuse and missing-state audit is
`sport225-patch-first-force-dependencies-20261130.md`.
Read-only native packets can test it against source code; decompilation by
itself cannot establish the initial state, exact floating-point results or
measured physical accuracy.
