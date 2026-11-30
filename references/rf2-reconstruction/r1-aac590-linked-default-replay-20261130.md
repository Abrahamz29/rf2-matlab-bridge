# R1 same-call `aac590` default-terrain replay

Date: 2026-11-30. Source inputs are the native, hash-checked linked R1 capture
`tyres/output/reconstruction/r1-precontact-terrain-linked-20261130-1932`
(ModMode SHA-256 `0a4ef600332836a269c0ccdb2a293f018bc3d9ed3d3e48ac07584edb4e938460`,
stock R1 TGM SHA-256 `df045992c91ef8b4a930b77081d1c87b0a857bf767910ddc573de2ada73655e1`).
The source translation is `tyres/reconstruction/runtime_terrain_bvh.py`, based
on the retained local `tyres/output/reconstruction/modmode-runtime/aac590-objdump.txt`.
No external source was used.

`tyres/tools/compare_r1_terrain_regular_bvh.py` reopens the exact input and
output packets under the combined manifest gate. It reconstructs the binary32
X/Z query bounds from the captured binary64 origin and spacing, traverses the
captured one-node terrain BVH, and emits ordered regular primitive indices
`(0, 1)`. Native `aac590` emitted the same two pointers, and their vertex-index
and coordinate bytes match the captured input allocation. The captured 49
pre-call grid pointers are all null, and neither terrain primitive has the
special-grid flag. The source no-special path therefore leaves all 1,568
pointer/XYZ bytes unchanged. The native output has the same SHA-256
`646bcad1e6a3a4d9e84cef790b088c46af75957de3c76598c754d2646826e93a`.
The report is
`tyres/output/reconstruction/r1-precontact-terrain-bvh-grid-20261130-1948.json`.

This establishes same-call parity for the **prepared default flat terrain**
triangle vector and empty special grid, not a TGM-only terrain generator or
the material-height branch. Five focused comparator tests pass, including a
valid packet whose post-grid coordinate differs from the pre-grid and is
reported divergent. The source-input provenance remains the captured terrain
owner, not an independently built world mesh.

The tTool default terrain in this capture consists of one BVH node, two
ordinary triangles, four vertices, a null `terrain+0xb0` material-height
pointer, and no special-grid primitive. Repeating this same scene cannot
exercise `14008f5b0`: all 49 grid pointers remain null. A discriminating
isolated native case needs at least one special-grid primitive overlapping
the 7×7 sample area, a valid material-height array at `terrain+0xb0`, and a
global material record whose amplitude is nonzero. The existing combined
recorder can then capture the 49 grid outputs and height-helper call pairs.
No such real terrain case is present in the retained project inputs; a
synthetic in-process terrain perturbation would be a separate experiment and
must be labeled synthetic, with the original memory restored or the isolated
tTool process closed after capture.
