# Integrated R1 C series bit parity

Recorded 2026-12-06. No new native simulator run. Comparison uses the retained
source reconstruction and source-initialized R1 packages.

Harness: `tyres/tools/verify_runtime_c_series_frames.py`. It reconstructs the
same typed model/case descriptors passed to the MEX, binds the resident runtime,
and calls `rf2_rt_r1_step` with independently generated C hub inputs. Every step
is compared to `runtime_r1_engine_v4.advance`. Comparisons include all raw
header/pool/side bytes; meaningful active/cache permutation extents and the full
allocated cache; log flags; every ring/gas/damping field; input hub and sampled
force/torque/hub/temperature/wear values. Float comparison uses packed bytes,
so signed zeros and one-bit differences fail. Padding and unused active-list
capacity are not treated as physical state.

Initial integrated failure was at fixed-hub step22, before the tyre step:
hub orientation[5] differed by one ULP. At angle
`-0x1.589d89d89d89ep-1`, Python/UCRT sine is
`-0x1.3f2d9a838e3f9p-1`; the compiler-generated MinGW `sincos` path produced
the neighboring value ending `3f8`. Disassembly of
`rf2_rt_hub_motion_query` showed a call to merged `sincos`. An additive build
with `-fno-builtin-sin -fno-builtin-cos` matched all481 exact-angle hub samples.
The production correction uses separate volatile CRT function calls in the hub
source. No empirical normalization or altered physics was applied.

Evidence:

- `tyres/output/tyrecore-r1-series-frames-20261206/report.json`: original first
  mismatch at step22; preceding21 raw frames exact.
- `tyres/output/tyrecore-r1-series-shared-hub-20261206/report.json`: original
  DLL passes529 raw frames using identical external Python hub inputs, isolating
  the driver trig path from the tyre physics.
- `tyres/output/tyrecore-r1-series-frames-fixedtrig-20261206/report.json`:
  corrected production DLL passes529 frames with independent C hub generation:
  fixed481, fixed16, controlled/free-rolling3000N16 (repair phase61), and
  camber2degrees/lateral0.8m/s16. The opaque `rf2_rt_r1_series` loop is also run
  separately; every trajectory sample and final state matches. Controlled hub
  final state matches too.
- `tyres/output/tyrecore-r1-series-frames-fixedtrig-20261206/means.json`:
  ordered means match trace accumulation bitwise; firstSample2 gives480 samples
  for481 steps and15 for16. Summary-only mode produces the same means exactly.

This establishes parity with the existing bounded R1 source reconstruction,
including its explicit controller and reference limitations. It does not
establish generic calculated-tyre parity or a new native simulator match.
