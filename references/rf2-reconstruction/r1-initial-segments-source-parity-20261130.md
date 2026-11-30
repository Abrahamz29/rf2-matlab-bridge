# R1 initial BVH input: 504 segments from source TGM

Measured 2026-11-30 against the same-load `aabd70` entry packet at
`tyres/output/reconstruction/r1-initial-bvh-20261130-55164/`. The original
R1 TGM SHA-256 is
`df045992c91ef8b4a930b77081d1c87b0a857bf767910ddc573de2ada73655e1`;
the ModMode executable and analysis PE hashes are, respectively,
`0a4ef600332836a269c0ccdb2a293f018bc3d9ed3d3e48ac07584edb4e938460`
and `f691415989272ff52276cfda631dd4cb81d723d6a6d6c3abac9768f8c95f55fa`.
The bounded native entry packet SHA-256 is
`a4bfb0ca50902228d0e7b520e13e800e83fac2516e71b3e9b572cb9025f0ed2a`.

`compare_r1_initial_segments.py` rebuilds the 60×52 runtime table from the
source TGM and queries the idle QSA settings observed before the same-file
reload: 150,000 Pa gauge, 298.15 K and zero squared angular speed. All 28
profile float32 fields match the bracketing runtime snapshot. It reads the
source `BristleLength=0.12 m` and binary64 `2π` and `1/72` constants from the
exact analysis PE. `qsa_native_crt_trig.sin_cos`, already independently
checked against all 72 native runtime angle pairs, supplies the 72 angles.
No native segment, angle or profile values are substituted into this replay.

The 9ae430 initial writer uses seven profiles `(x,r,nx,nr)` in each angular
cell. Before `aabd70`, both maps are identity. For each profile and angle
pair `(s,c)`, it writes one 48-byte record in source-sample order:

```
start = (x - nx*d, r*s - nr*s*d, r*c - nr*c*d)
end   = (x,        r*s,          r*c)
```

Here `d` is source BristleLength. The implementation preserves the observed
multiplication/subtraction order and signed zeros; the later 98f150 step
writer has a different extension and frame path. The independently generated
504 records match the raw initial `aabd70` input in **3,024/3,024 float64
components bitwise**. Both predicted and native 24,192-byte segment arrays
have SHA-256
`9f89292e92f35d8045dc759ccaeda4313ae88ea6aef41fed3411475b6f6b680d`.
The report is retained locally at
`tyres/output/reconstruction/r1-initial-bvh-20261130-55164/segment-source-comparison.json`.

Reproduce from the retained capture without launching the simulator:

```powershell
python tyres/tools/compare_r1_initial_segments.py tyres/output/reconstruction/r1-initial-bvh-20261130-55164 tyres/cache/tgm/BFGoodrich_g-ForceR1_205-50-R15x7__df045992c91e.tgm --out tyres/output/reconstruction/r1-initial-bvh-20261130-55164/segment-source-recheck.json
```

Two targeted arithmetic/layout tests and Python syntax checks pass. The
native hook starts at the `aabd70` call, after `9ae430` built the profile and
segments; it did not sample the loader call arguments or Runtime+1080 at
that exact instruction. The query is therefore supported by the bracketing
idle snapshot, the exact 28-field profile agreement, and the exact segment
replay for this load, not a generic proof of every loader condition. This
closes the observed initial input boundary only. BVH partition/reordering is
checked separately against the same-load return packet. Updated per-step
segments, contact selection and force trajectories have different input and
time-step boundaries.
