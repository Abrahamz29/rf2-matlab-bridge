# rFactor 2 tyre reconstruction: verified boundaries, 2026-11-30

This is a status map for the exact ModMode executable and the R1/Sport225
fixtures named in the linked notes. "Exact" means bytewise agreement at the
stated boundary and fixture; it does not imply a universal tyre model or
physical validation.

| Chain | Current evidence | Next unclosed boundary |
| --- | --- | --- |
| TGM to QSA lookup grid | Sport225 one-point and full-grid structure, output layout and matrix arithmetic have native comparisons in `sport225-onepoint-native-matrix-route-20261130.md` and `sport225-full-grid-record28-route-20261130.md`. | Independent generation of every grid point across multiple source tyres and operating conditions. |
| PatchV1 case 0 | Ten native pre/post contact-test packets; solved outer state copies to all 6,370 depth and 6,370 contact scalar slots bitwise; source area/fallback/fill matches 25,480/25,480 processed values across separate runs; D generation matches 7,644/7,644 float32 values. At first positive contact (step 538), source contact, bulk force from same-call native inputs, force tail and integration each match their respective full-volume native boundaries bitwise. All TGM-derived nonrotation bulk-cell fields match. At step 512, source rotation refresh from native positions matches all 527,040 rotation doubles. A native-seeded 26-step source replay from step 512 to before step 538 matches all 35,868 position, velocity and previous-force components, plus ramp/damping/plane, bitwise across independent runs. TGM-generated Patch-start geometry/mass and first force call also match when supplied the native case-5 controller values and zero-force start rule. See `sport225-patch-source-start-first-step-20261130.md`, `sport225-first-positive-contact-parity-20261130.md`, `sport225-step538-bulk-native-parity-20261130.md`, `sport225-step512-rotation-refresh-oracle-20261130.md` and `qsa-patch-d-generation.md`. | Independently generate the step-512 seed from the full solver/controller history, then complete all Patch convergence and remaining cases. |
| R1 runtime collision structure | TGM-derived 504 initial segments match all 3,024 endpoint doubles; independent builder matches 495 nodes, 504 reordered records and both maps bytewise. Source profiles, angles and map also reproduce all 3,024 updated segment doubles when supplied the captured ring frame. A same-invocation frame capture matches 35/35 state fields at `dt=0`; Ghidra and live code bytes show that this zero lookahead is intrinsic to the normal `7dc350` single-step path. A separate positive-duration `ab3790` capture matched 41/41 values. See `r1-initial-segments-source-parity-20261130.md`, `initial-bvh-builder-native-parity-20261130.md`, `r1-updated-segment-source-overlay-20261130.md` and `r1-segment-frame-zero-lookahead-20261130.md`. | Generate the prepared rigid-body state in `9ac770`, then terrain candidates and active contacts without native intermediate state. |
| R1 QSA first Fy step | The previously sparse bulk residual was traced to the first polar-normal summation order. A fresh native capture of all 88 contributing cells and the corrected source match 33,000/33,000 non-pointer cell words at entry and post-bulk and 86,940/86,940 force components after bulk and at force exit, bitwise. See `r1-fy-hotspot-native-20261130.md` and `r1-fy-first-step-bulk-norm-order-20261130.md`. | Reproduce the entire Fy trajectory/convergence, remaining structural cases and completed matrix. First-step parity does not establish equilibrium or physical tyre-force accuracy. |
| Measured force/thermal/wear behavior | The current measurement inventory and missing channels are in `r1-measurement-validation-inventory.md`. | Compare independent physical force/moment, transient, pressure, temperature and wear data before claiming real-tyre accuracy. |

The highest-value next Ghidra-assisted work is the **historical cell rotation
refresh and full QSA step trajectory** that feed the now-verified late-step
bulk kernel. The static call map is
`patch-solver-static-control-flow-20261130.md`; the first active contact
replay is `sport225-first-positive-contact-parity-20261130.md`.
Read-only native packets can test it against source code; decompilation by
itself cannot establish the changing state, exact floating-point results or
measured physical accuracy.
