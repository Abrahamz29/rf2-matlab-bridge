# Upstream inputs of the 504 segment producer

2026-11-29. Static inspection of the retained ModMode image
`tyres/output/reconstruction/modmode-runtime/modmode.analysis.pe` (SHA256
`f691415989272ff52276cfda631dd4cb81d723d6a6d6c3abac9768f8c95f55fa`),
its retained `0x1409ac770.asm/.c`, `0x1409ae430.asm/.c`,
`0x1409a6550.c`, `0x14098f150.asm`, and an offline check of the already
saved R1 V3 producer input. Addresses are preferred VAs. No new attachment.

## Depth `d`: TGM BristleLength

The TGM parser at `9a6550.c:455` reads `BristleLength` into its output
parameter block at +0x220. `9ae430` holds that block at RBP+0x80, hence
RBP+0x2a0. At `9afaaa..9afab2`, it copies this binary64 value to
Runtime+0x710. `98f150` uses Runtime+0x710 to offset the seven start-profile
points along their normals. The R1 source TGM
`tyres/cache/tgm/BFGoodrich_g-ForceR1_205-50-R15x7__df045992c91e.tgm:1725`
specifies `BristleLength=0.12`; the same-invocation V3 input contains
`d=0.12`. This identifies the parameter's origin and unit (metres), not a
separate runtime wear calculation.

## Extension `u`: magnitude of ring angular velocity

`9ac770` reads Runtime+0xef0, +0xef8 and +0xf00 at `9ac852..9ac86c`.
These are the three components of the rigid-ring angular velocity in the
state beginning at Runtime+0xe10 (state-relative +0xe0). Its exact scalar
evaluation is `sqrt((wx*wx + wy*wy) + wz*wz)`: scalar SSE multiply/add at
`9ac863..9ac87d`, `SQRTPD XMM8,XMM9` at `9acb55`, and fifth argument store
at `9acbc1` before the `98f150` call at `9acbd6`. The V3 input has
`u=32.46005004375687` rad/s. `98f150` then forms the end-profile scale
`(u*u)*1e-7 + 1.033`. The captured scalar alone does not establish that the
ring velocity was independently reproduced from TGM and earlier dynamics.

## Predicted ring frame

At `9ac770.c:129..132`, the third `98f150` argument is
`max(param_2,param_4)` and the second is `param_2`. At `98f47f..98f48d`,
`0b1560` copies the current rigid-ring state at Runtime+0xe10 into a stack
local. At `98f493..98f4a1`, `ab3790` advances that **copy** by
`max(param_2,param_4)-param_2`. The 504 segment writer reads the resulting
position/orientation, not the original Runtime+e10 pose. The local
`runtime_rigid_ring.py` already implements the bounded `ab3790` drift from a
supplied state and duration. This does not yet derive the state, both caller
time arguments, or the coupled forces from the TGM. The V3 capture contains
the predicted frame, but not a same-invocation pre-copy ring state and both
time arguments; it cannot by itself check this upstream drift.

## `e00` and `e08` maps

`aac290` allocates 504 records and two 504-entry uint16 maps. Its
`aac330..aac349` loop sets both maps to `0..503`. This is only their initial
state. After `9ae430` writes initial segment coordinates, it calls
`aabd70` (`9ae430.c:901`). That function builds temporary bounds and calls
the recursive partitioner `aa78b0` at `aac1a8`. At `aa7e30..aa7e49`, the
partitioner's leaf path writes an output ordinal and source index into
the two maps as inverse associations. `aac200..aac258` then copies 48-byte
segment records according to the resulting `e00` mapping, and `aac26d`
updates AABBs. Consequently `e00` is a geometry-dependent BVH order, not a
constant or an angle/profile arithmetic permutation. `98f150` later writes
each new source sample through `e00` to preserve this prepared order; `e08`
maps segment slots back to the contact pool.

Offline V3 check: its captured `e00` has all 504 values `0..503` exactly
once, but 502 positions differ from identity; its first seven values are
`295,284,283,264,260,256,252`. The initial identity array therefore must
not be substituted for a running R1 map. Full bitwise regeneration of this
BVH order still needs the exact initialization geometry, float32 bound
rounding, partition comparisons and tie handling from `aa78b0`/helpers.

## Remaining boundary

The segment writer itself matches V3 in all 3024 endpoint doubles. Its
inputs remain partly prepared: seven Runtime52 float profiles from the
pressure/temperature/speed lookup, the pre-copy ring state and caller time
arguments, 72 angle pairs, and the BVH-generated map. The findings above
identify `d`, `u`, predicted-frame semantics, and the map producer; they do
not imply an independent TGM-to-segment or force solution.
