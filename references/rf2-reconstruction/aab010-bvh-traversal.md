# `aab010` BVH traversal before segment/triangle intersection

Static/offline reconstruction on 2026-11-29, no native attachment. Source is
`tyres/output/reconstruction/modmode-runtime/modmode.analysis.pe`, SHA-256
`f691415989272ff52276cfda631dd4cb81d723d6a6d6c3abac9768f8c95f55fa`,
and its `0x140aab010.objdump.asm`, SHA-256
`fb8f4a87fe530b201f38d8cb5d2f5e5abedfaf2c71bf3a564553cc3a684410e8`.
RVA below is preferred VA minus `0x140000000`.

## Traversal derived from instructions

The triangle's three binary64 vertices produce the normal
`n=cross(C-A,B-A)` and plane constant `(ny*Ay+nx*Ax)+nz*Az`. The three
triangle-axis minima and maxima are computed in binary64 and **then each
rounded to binary32** (`aab16a..aab246`). This rounded AABB, not a
binary64 AABB, is compared to each node's six binary32 bounds.

At `aab335..aab395` every node is rejected on any of six strict separations:
`node.minX>tri.maxX`, `minY>maxY`, `minZ>maxZ`, or
`node.maxX<tri.minX`, `maxY<minY`, `maxZ<minZ`. Equality survives.
The node is 32 bytes: float32 minima at offsets 0/4/8, float32 maxima at
0c/10/14, uint32 leaf count at 18 and a final word at 1c.

If count is positive, `aab39b..aab3bb` enters that leaf immediately. The
last word is the start segment index; all `count` consecutive 48-byte
segments are tested by the separately reconstructed
`runtime_triangle_segment.py` in index order. **The plane-interval test is
not executed for a leaf**; the individual segment kernel performs the
directed plane/triangle tests instead.

If count is zero, the last word is a signed int32 byte displacement to the
second child (`aab945..aab958`). The first child is `node+32`. Before
descending, `aab893..aab93f` converts the node's float32 bounds back to
binary64 and computes a support interval for the plane normal. With
`n+ = n if n>0 else 0` and `n- = n if n<=0 else 0`, the lower support is
`minY*ny+ + minX*nx+ + minZ*nz+ + maxX*nx- + maxY*ny- + maxZ*nz-`;
the upper support interchanges min/max for each sign. Both sums preserve
the displayed SSE add order in `runtime_triangle_bvh.py`. Reject if
`lower>plane` or `upper<plane`; equality descends. The code pushes the
second child on its local LIFO stack and visits the first child now. Later
`aab879..aab88e` pops the deferred child, so traversal is depth first,
first child first. A rejected node also pops the next pending child.

`tyres/reconstruction/runtime_triangle_bvh.py` decodes bounded raw nodes,
implements the AABB and internal-plane culls, records leaf segment order,
and optionally composes that order with the already native-validated leaf
kernel. It admits only finite nondegenerate triangles, well-formed bounded
trees and at most 504 segments. These are explicit offline safety limits;
malformed-tree and NaN behavior is not claimed reconstructed.

## Native evidence boundary

The existing R1 `--accepted-leaves` capture has 17 accepted leaf events and
their endpoints/IDs, but **no complete BVH node array or rejected leaf
segments**. Its 40-byte container says the captured invocation had 495
nodes (15,840 bytes). That proves neither traversal order through all nodes
nor candidate-set completeness. The later admission capture also starts at
the already produced 17 candidates.

The narrowest full-tree oracle for one same-thread/same-frame `aab010`
invocation would retain: the 40-byte container at runtime+de8, the node
array `root .. root+32*node_count` with `node_count<=2048`, all 504
prepared segment records at df8 (`504*48=24,192` bytes), the e08 uint16
segment-to-pool map (`504*2=1,008` bytes), and the already gated 72 vertex
bytes for the selected triangle. Maximum input payload under those bounds is
**90,848 bytes**; the observed 495-node case would need 41,152 bytes.
The triangle output vector is a separate bounded 504*64-byte comparison.
Require the existing EXE/TGM/profile/idle admission, loaded instruction
signature, pointer alignment/ranges, same invocation/triangle identity,
unchanged container at return, fresh files and raw SHA-256. Do not scan an
arbitrary heap or infer missing rejected nodes from the 17 accepted leaves.
The e00 producer permutation is unnecessary once prepared df8 segments are
captured, but remains necessary for independent source-to-segment generation.

Verification: seven new BVH tests cover six AABB separations, binary32
triangle-bound rounding, both internal plane rejects, leaf plane bypass,
first-child/second-child order, raw layout and malformed bounds. Together
with five existing leaf-kernel tests, 12 targeted tests passed. The bounded
R1 full-tree oracle was subsequently collected and replayed: 16/16 ordered
candidates and 128/128 fields match bitwise for that invocation. See
[the native comparison](r1-native-full-bvh-comparison.json). The prepared
tree and segment inputs are still captured, not generated from a TGM alone.
