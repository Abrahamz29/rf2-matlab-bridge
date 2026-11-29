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

The same local projection of native position and velocity has even-minus-odd
differences of only 2.18e-17 m and 3.70e-11 m/s after step 4, growing to
2.48949e-10 m and 4.08292e-4 m/s after step 32. The force alternation is
thus accompanied by a dynamic state difference, rather than being only a
readout transformation.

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

A separate offline 32-step replay diagnostic in
[`r1-native-fy-spatial-diagnosis.json`](r1-native-fy-spatial-diagnosis.json)
recomputes the captured trajectory and locates all force-vector errors above
1 mN. There are **383 of 28,980 nodes**, entirely in the inner-layer edge
profiles: node 0 (125), 1 (74), 67 (59), and 68 (125). The ten largest errors
are also at node 0 or 68 in neighboring sectors 25…32. At global index 4070
the replay's final assembled force comes from substantial cancellations:
after bulk color 7 `(-16.709,-7.983,-9.578)` N, after inner links
`(-13.747,-0.939,0.937)` N, after boundary pressure
`(-17.626,-0.203,1.805)` N, and after the stiff anchor
`(-1.784,0.303,-0.196)` N. Only the **offline** stage vectors were retained;
native stage vectors are still required to attribute the difference to one
force producer. The concentration at both profile edges reinforces the
high-stiffness/branch sensitivity hypothesis without proving its origin.

The native step counter is 0 after step 1, 3 after step 4, and 31 after step
32. `9a3cd0` refreshes bulk rotations when `(new_counter & 31)==0`, so the
only refresh inside this measured interval is step 1. Step 33 refreshes next;
it cannot explain the already recorded after32 difference.

Reproduce the bounded native-only projection without touching tTool:

```powershell
python tyres/tools/analyze_native_fy_alternation.py tyres/output/reconstruction/r1-native-fy-trajectory-20261129 --out NEW_REPORT.json
```

`tyres/tools/diagnose_native_fy_divergence.py` repeats the 32-step same-state
replay and writes the spatial/stage report; it does not attach to tTool.

The next decisive capture should narrow the native entry epochs between
after4 and after32 on the **same Fy test**, especially around the first
growth of the alternating component. A bounded next pass can record full
step-entry states after steps 5, 8, 16, 24 and 32, then refine the first
divergent interval in a fresh run. At the earliest divergent step, retain
native force vectors immediately after `0ba210` bulk assembly and at
`0b82e0` return, plus the adjacent node 67–68 bulk records and link state.
Compare those stages against an offline replay initialized from the same
preceding native state. Gate the exact EXE/TGM, 69×2×210 state layout,
test ID 3, nonaxisymmetric flag and actual step counter; reserve roughly
5.2 MB per full-state epoch and stop after the declared points. A later test
at another P/T/ω² point is useful for mechanism checks but cannot locate the
first step of this exact trajectory.
