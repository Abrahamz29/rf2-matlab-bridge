# Source TGM profile to native collision segments

Local comparison, 2026-11-30. This extends the existing R1 V3 segment replay
with three upstream inputs from source and the incoming state: seven Runtime52
profile samples, `Realtime.BristleLength`, and the magnitude of the **incoming**
angular velocity. The exact 504-slot `e00` BVH map, 72 angle pairs and predicted
ring frame still come from the same native invocation.

The TGM is
`tyres/cache/tgm/BFGoodrich_g-ForceR1_205-50-R15x7__df045992c91e.tgm`
(SHA-256 `df045992c91ef8b4a930b77081d1c87b0a857bf767910ddc573de2ada73655e1`).
The generated Runtime52 table SHA-256 is
`0ab50aa1c61c66a436cf716e47bfbc8e35555f89a59e0151f1bd60a572ed93e5`.
The native V3 producer input/output raw SHA-256 values are
`a15c19b21d75fac2ac212b25e43a0f9cdc3aba0ccfa6d2cf5a67b93f9af3b97d`
and `3d0c15ff57d0f1225a91f46cc93522c47295f0d0b1bbce6687b40709adf374c8`.
The executable SHA-256 is
`0a4ef600332836a269c0ccdb2a293f018bc3d9ed3d3e48ac07584edb4e938460`.

From the idle-before state the lookup query is 149888.37095303778 Pa gauge,
298.15000005681577 K and 1053.6548488432004 rad²/s². The queried seven
profile float4 rows match the 28 captured native input floats **28/28 exactly**.
`BristleLength=0.12` m from TGM matches runtime+710 bitwise. The speed
`sqrt((wx²+wy²)+wz²)=32.46005004375687` rad/s matches the fifth argument
bitwise. `compare_native_segment_producer.py --runtime-table` substitutes these
three source/incoming-state values into the segment producer. All **3024/3024**
native endpoint doubles match bitwise across 504 segments; no first divergence.
The full report is
`tyres/output/reconstruction/r1-native-segment-source-profile-depth-speed-20261130.json`.

The epoch choice follows the documented `9ac770` call sequence in
`runtime-precontact-order.md`: lookup uses incoming omega, then inertia changes
omega before contact-force processing. This V3 capture is separate from the
40-contact force capture in `r1-source-runtime52-force-overlay-20261130.md`;
their native states must not be spliced into one trajectory. Both comparisons
independently demonstrate the same lookup timing at their own boundaries.

This closes only three producer inputs. It does not derive the predicted ring
frame, native angle table, terrain/track geometry, BVH permutation, candidate
selection, contact admission, or a full TGM-to-force step.

Reproduce with an independently generated Runtime52 table and the retained V3
capture, choosing a fresh report path:

```powershell
python tyres/tools/build_runtime_table.py tyres/cache/tgm/BFGoodrich_g-ForceR1_205-50-R15x7__df045992c91e.tgm --out tyres/output/reconstruction/r1-runtime-table-source-overlay-20261130.json
python tyres/tools/compare_native_segment_producer.py tyres/output/reconstruction/r1-native-segment-producer-v3-20261129 --tgm tyres/cache/tgm/BFGoodrich_g-ForceR1_205-50-R15x7__df045992c91e.tgm --runtime-table tyres/output/reconstruction/r1-runtime-table-source-overlay-20261130.json --out tyres/output/reconstruction/r1-native-segment-source-profile-depth-speed-20261130.json
```
