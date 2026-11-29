# R1 Fy QSA: eight native convergence barriers

Captured 2026-11-30 from the active ModMode process PID 57124, test ID 3,
at the return of `0x1409a46b0` to `0x1409a0b1c`. Evidence is in
`tyres/output/reconstruction/r1-qsa-fy-batch-progress-v3-20261130/`.
The existing matrix recorder at `0x14099f260` was left attached. The
instrument intercepted only `0x1409a46b0` and retained one complete force
buffer per barrier while its worker thread was paused.

Identity and integrity: ModMode EXE SHA-256
`0a4ef600332836a269c0ccdb2a293f018bc3d9ed3d3e48ac07584edb4e938460`,
R1 TGM SHA-256
`df045992c91ef8b4a930b77081d1c87b0a857bf767910ddc573de2ada73655e1`.
`manifest.json` SHA-256 is
`37a6d71ab576705a771c91ea20a250c78f75556c6fac3af8d7fcc36c47d1ed97`;
`observation.json` SHA-256 is
`1a22aa96b1632b7a5a2a86613279d54c5ffa176e532b5d2049bcf539ec8517ff`.
All eight 5.1 MB `batch*.bin` SHA-256 digests were recomputed and matched
both their `batch*-ranges.json` metadata and `observation.json`. The
disassembly and criterion are described in
`docs/tyre/rf2_qsa_convergence.md` and
`tyres/output/reconstruction/modmode-runtime/0x14099f260.asm`.

| QSA step | MAX+MEAN force (N) | Maximum (N) | Mean (N) | Criterion score (%) | Damping |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 722799 | 0.170143 | 0.161054 | 0.009089 | 31.06 | 0.7944 |
| 722899 | 0.239866 | 0.228944 | 0.010922 | 26.16 | 0.8144 |
| 722999 | 0.333709 | 0.323050 | 0.010659 | 22.18 | 0.8344 |
| 723099 | 46256.998866 | 45985.111778 | 271.887089 | 0.06 | 0.8544 |
| 723199 | 9.053912 | 8.943475 | 0.110438 | 4.26 | 0.5176 |
| 723299 | 1.809649 | 1.773042 | 0.036608 | 9.52 | 0.5376 |
| 723399 | 1.287256 | 1.259244 | 0.028012 | 11.29 | 0.5576 |
| 723499 | 1.754398 | 1.725858 | 0.028540 | 9.67 | 0.5776 |

The criterion threshold was constant at 0.0164099689 N, computed as
`(TotalMass + 8)*0.001` for this nonaxisymmetric mode. Each of the eight
barriers exceeded it by at least 10.37 times, so test 3 did not satisfy the
native force criterion during this window. The score is
`sqrt(threshold/(MAX+MEAN))*100`, capped at 100; it is not elapsed progress.
The QSA step increased by exactly 100 at each barrier on the same worker
thread, the ramp stayed at 0.13, and the adaptive counter advanced by 100.

The large value at step 723099 is present in the saved force vector, not a
single corrupt maximum: 700 of 28,980 state nodes exceeded 100 N and 465
exceeded 1,000 N. Several top nodes lie at indices separated by 138, the
69-node × 2-layer section stride, consistent with a spatially extended
excursion. Its raw buffer SHA-256 is
`95b7d7cd5329a8796b66489d05114178a8beb6353d541c5b36f9ec52d9f7ff60`.
The damping then fell from 0.8544 to 0.5176, and the force fell by several
orders of magnitude. The retained barriers establish that an excursion and
damping change occurred, but not which internal step caused either event.
The decompiled adaptive loop changes damping based on intermediate mean-force
history, which these eight end-of-batch packets do not resolve. The observed
increase, spike and partial recovery are consistent with an oscillatory or
unstable relaxation window; eight batches do not prove permanent
nonconvergence or identify a particular material/geometry parameter as its
cause. No completed matrix or final tyre force is established by this capture.
