# R1 six-row grid broadphase composition

Date: 2026-11-30. Source: retained local
`tyres/output/reconstruction/modmode-runtime/0x14098f150.asm`, preferred VA
`1409907c0..140990a60`; prior static boundary is
`references/rf2-reconstruction/r1-terrain-producer-boundary-20261130.md`.
No new native process was attached for this step.

`tyres/reconstruction/runtime_grid_row_broadphase.py` joins three existing
bounded translations: the six grid-row query construction, the `aaac90`
updated-segment-BVH traversal, and `segment_row_buckets`. For each row `r`
in 0..5, the source takes first grid point `7r` and last point `7r+13`,
rounds their X/Z values from binary64 to binary32, and scans the fourteen
Y values for a binary32 height interval. The query box stores low/high XYZ,
but `aaac90` tests X/Z only. Query results remain ordered by the BVH walk;
the caller then bins the resulting segment indices against the row's first
Z and runtime inverse spacing. The Y bounds are retained so a future native
packet can compare the whole six-float query.

This composition requires the 49 **post-height-correction** grid XYZ values,
already updated 32-byte BVH nodes, all 504 current `df8` segments, and
runtime inverse spacing from the **same** `98f150` invocation. It does not
produce any of them, nor a 36-cell candidate event stream or active contact
list. The earlier recorded R1 diagnostic invocation returned six empty
`aaac90` results, so it cannot validate nonempty ordering. These are source
translations and synthetic checks, not native parity for the composed path.

Targeted check: `python -B -m unittest
tyres.reconstruction.test_runtime_grid_row_broadphase
tyres.reconstruction.test_runtime_segment_broadphase
tyres.reconstruction.test_runtime_collision_buckets` passed 11 tests. The
tests cover six query boxes, binary32 rounding, independent row queries,
ordered leaf results and buckets. The next native oracle remains one
same-invocation capture of corrected grid, six query boxes/returns and the
updated tree, including at least one nonempty broadphase row.
