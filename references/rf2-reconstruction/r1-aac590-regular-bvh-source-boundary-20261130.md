# R1 `aac590`: bounded regular-triangle BVH source path

Static inspection on 2026-11-30 used the retained
`tyres/output/reconstruction/modmode-runtime/modmode.analysis.pe`, SHA-256
`f691415989272ff52276cfda631dd4cb81d723d6a6d6c3abac9768f8c95f55fa`,
and `aac590-objdump.txt` from that image. Preferred addresses below belong
to this image; no live process or new native capture was used.

`tyres/reconstruction/runtime_terrain_bvh.py` reconstructs the **regular
triangle** subset of `aac590` from caller-supplied, already rounded binary32
X/Z query bounds and bounded snapshots of the owner's node, primitive and
vertex arrays. It validates every offset against those arrays. The root is
node zero at `terrain+0x68`; a node is 32 bytes. `140aac6f4..aac719`
rejects strict X/Z AABB separation, so equality counts as overlap.
`aac71f..aac725` uses the low two bits at node `+0x18` as leaf count.
An internal node follows the contiguous child at `+0x20` and stacks the
signed relative child offset at `+0x1c` for later traversal
(`aacfe0..aacff3`, pop at `aacf9c..aacfb0`). A leaf visits 1–3 consecutive
24-byte primitive records beginning at index `+0x1c` (`aac72b..aac760`,
`aacf83..aacf92`).

For a primitive whose byte `+0x0c` has bit `0x08` **clear**, bits `0x60`
reject it (`aac770..aac77a`). The source then reads three uint32 vertex
indices from primitive `+0/+4/+8`, and X/Z doubles from each 64-byte vertex
at `+0x18/+0x28`. The branches at `aac7c9..aac884` reject the triangle
when all three X values or all three Z values lie on one strict outside
side of the binary32 query interval. The surviving primitive pointer is
appended in traversal order (`aac88a..aac913`). The source function returns
the corresponding ordered primitive indices; callers add the captured
primitive-array base and `24*index` to compare pointers.

The module reports bit-`0x08` **grid primitive visits** separately. It does
not claim which samples those primitives write, their final height/owner
selection, or native `rcpss` parity (`aac918..aacf4f`). It also does not
derive the query bounds from origin and spacing: `aac685..aac6ef` rounds
those bounds to binary32 before traversal. The combined R1 recorder will
provide one same-call input/output packet for the first actual native
comparison. Current verification is seven synthetic tests for order, inclusive
boundary, flags, triangle interval and allocation rejection; no native
regular-pointer output has yet been compared.

`tyres/tools/compare_r1_terrain_regular_bvh.py` accepts the combined
same-call R1 capture. It validates all five packets and the manifest first,
reads the 64-byte query and XMM3 spacing, and reconstructs the four
binary32 query bounds using the native double multiply/add order. It then
decodes the occupied node, primitive and vertex arrays from their validated
ranges. Every native output pointer must address an aligned record in the
captured primitive array, and its indices and vertex bytes must equal the
captured input allocation. Only then does the comparator report the ordered
regular index-vector equality. Grid primitive visits and the hash of the
native post-call 7x7 grids are listed separately without a grid parity claim.
Four synthetic combined-packet tests cover equality, a real source/native
selection difference, an invalid output pointer and inconsistent vertex
bytes. No native packet from this recorder exists yet.

No external source was used. This note and implementation are narrower than
the complete producer described in `r1-aac590-static-producer-audit-20261130.md`.
