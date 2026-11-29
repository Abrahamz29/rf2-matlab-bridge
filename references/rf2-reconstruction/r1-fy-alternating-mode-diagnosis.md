# Native R1 Fy alternation at the inner bead

Observed 2026-11-29 from the four bounded, completed native Fy step-entry
packets in `tyres/output/reconstruction/r1-native-fy-trajectory-20261129/`.
The exact EXE/TGM identities and each packet SHA-256 are in
[`r1-native-fy-alternating-mode.json`](r1-native-fy-alternating-mode.json).
`tyres/tools/analyze_native_fy_alternation.py` independently rechecks those
hashes, the 69×2×210 state dimensions and the R1 profile before decoding the
forces. No new process attachment or tTool action was involved.

The most divergent same-state replay node at step 32 is global state index
4070 = sector 29, inner layer 0, profile node 68. The native profile records
an inner-node positional anchor stiffness of **850,000,000 N/m** at that
node. A 2.055455e-10 m position difference can therefore affect its anchor
force on the scale of 0.175 N; this dimensional product is an illustration,
not a measured stage attribution. The observed total force difference at the
same node is 0.323262 N. Both comparisons use a native-prepared starting
state; neither shows a TGM-only prediction.

For sectors 20…33 at inner node 68, the decoder projects each native force
into the local circumferential tangent:

`Ft = -Fy*sin(2π*sector/210) + Fz*cos(2π*sector/210)`.

| Step-entry epoch | Mean Ft, even sectors | Mean Ft, odd sectors | Largest adjacent-sector difference |
|---|---:|---:|---:|
| after1 | 10.530912990804 N | 10.530912992206 N | 9.1421e-9 N |
| after4 | -3.228317154871 N | -3.228317191045 N | 6.2783e-8 N |
| after32 | 0.398261173127 N | 0.007428903666 N | 0.512316 N |

The after32 native force sequence in that neighborhood alternates strongly
between even and odd sectors; its scale grew by many orders of magnitude
between the saved after4 and after32 checkpoints. This is a **native** spatial
pattern, not merely an offline residual. The applied Fy load itself breaks
rotational symmetry, so the table does not infer a general symmetry law or a
numerical instability from sector means alone. The alternating component and
very stiff bead anchor make amplification of small earlier differences a
concrete hypothesis. They do not identify whether the first discrepancy came
from a source-prepared bulk cell, summation/rounding order, a link branch, or
another stage.

The same decoder checks the native circumferential link from inner node 68
in each sector to its counterpart in the next sector. Its rest length is
0.005688164923483839 m. The stored tension and compression stiffnesses are
51,939,412.86897859 and 20,775,765.147591434 N/m. In sectors 20…33 all
fourteen native length-minus-rest gaps are positive after steps 1 and 4
(about 3.09e-9 and 1.22e-9 m, respectively). After step 32 the gaps span
-3.99924e-10…+2.50029e-10 m, with seven in tension and seven in compression.
The link branch thus differs across these native sectors by this checkpoint.
That is a concrete sensitivity point, but the snapshots do not show when a
branch first split or whether it caused the offline/native difference.

The native step counter is 0 after step 1, 3 after step 4, and 31 after step
32. `9a3cd0` refreshes bulk rotations when `(new_counter & 31)==0`, so the
only refresh inside this measured interval is step 1. Step 33 refreshes next;
it cannot explain the already recorded after32 difference.

Reproduce the bounded native-only projection without touching tTool:

```powershell
python tyres/tools/analyze_native_fy_alternation.py tyres/output/reconstruction/r1-native-fy-trajectory-20261129 --out NEW_REPORT.json
```

The next decisive capture should narrow the native entry epochs between
after4 and after32 on the **same Fy test**, especially around the first
growth of the alternating component. At the earliest divergent step, retain
native force vectors immediately after `0ba210` bulk assembly and at
`0b82e0` return, plus the adjacent node 67–68 bulk records and link state.
Compare those stages against an offline replay initialized from the same
preceding native state. A later test at another P/T/ω² point is useful for
mechanism checks but cannot locate the first step of this exact trajectory.
