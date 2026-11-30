# R1 updated segments: source map and angle overlay

Offline comparison 2026-11-30, using the exact stock R1 TGM (SHA-256
`df045992c91ef8b4a930b77081d1c87b0a857bf767910ddc573de2ada73655e1`),
retained ModMode analysis PE (SHA-256
`f691415989272ff52276cfda631dd4cb81d723d6a6d6c3abac9768f8c95f55fa`),
the initial same-load BVH capture
`tyres/output/reconstruction/r1-initial-bvh-20261130-55164/`, and the earlier
V3 updated-segment capture
`tyres/output/reconstruction/r1-native-segment-producer-v3-20261129/`.
Their executable/TGM identities, packet hashes, ranges and epochs are checked
before comparison. No simulator was started for this overlay.

The new `compare_r1_updated_segment_source_overlay.py` rebuilds the initial
60×52 lookup table and 504 initial segments from the TGM, then runs the now
byte-exact initial BVH builder to obtain `e00`. For the V3 step it independently
queries the TGM table at the bracketing pre-inertia state: gauge pressure
149,888.37095303778 Pa, carcass temperature 298.15000005681577 K, and
squared angular velocity 1053.6548488432004 rad²/s². It uses source
`BristleLength=0.12 m`, computes angular-speed magnitude from that captured
incoming ring velocity, and regenerates all 72 angle pairs from the PE
constants and independently verified CRT helper.

Against the V3 `98f150` input, source values match **28/28** profile floats,
**144/144** angle doubles, **504/504** `e00` indices, and the depth/speed
scalars bitwise. The bracketing idle snapshot's ring center and three axes
match the captured predicted frame in **12/12** doubles; the comparison uses
the snapshot frame. Feeding these values to the existing instruction-ordered
`runtime_segment_producer` reproduces **3,024/3,024** updated endpoint doubles
bitwise. Both resulting segment arrays have SHA-256
`4dafaa59772db23f5f6322862ecdf1fe8bcac2ffa6db2658c73c52d8df3b778a`.
The local ignored report is
`tyres/output/reconstruction/r1-native-segment-producer-v3-20261129/source-initial-map-angle-frame-overlay-20261130.json`.

Reproduce without a native process:

```powershell
python tyres/tools/compare_r1_updated_segment_source_overlay.py tyres/output/reconstruction/r1-initial-bvh-20261130-55164 tyres/output/reconstruction/r1-native-segment-producer-v3-20261129 tyres/cache/tgm/BFGoodrich_g-ForceR1_205-50-R15x7__df045992c91e.tgm --out tyres/output/reconstruction/r1-native-segment-producer-v3-20261129/source-overlay-recheck.json
```

This is a prepared-frame replay, not an independent trajectory. The two
captures are from different processes; their maps and source identities
agree, but no cross-process dynamic state is concatenated. The V3 hook lacks
the pre-copy rigid-ring state and both time arguments at `9ac770→98f150`.
The 12-frame-value match to a bracketing snapshot does not establish a
general zero-duration drift rule or generate the frame from the TGM.

The next bounded frame oracle should capture, in one `98f150` invocation,
Runtime+`0xe10` before `0b1560`, the two time arguments that form
`max(param_2,param_4)-param_2` at `9ac770.c:129–132`, and the stack-local
frame after `ab3790` (the existing V3 packet already captures the latter).
Compare `runtime_rigid_ring.drift_step` against that frame before claiming
source/state-to-segment production. In the same collision step, terrain
provider `aac590` first supplies grid/triangle data (`98f150.c:481–482`),
`aab9d0` updates the generated BVH bounds (`:502–508`), and `aaac90` returns
ordered broadphase segment indices (`:552–566`). A later capture for
independent contact generation must preserve the returned terrain data,
updated tree/segment state and bounded `aaac90` indices in that same epoch.
The retained V3 packet does not contain those terrain or broadphase results.
