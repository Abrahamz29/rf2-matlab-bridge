# R1 `aac590` terrain producer: static control-flow boundary

Inspected 2026-11-30 without process attachment. Evidence is the retained
`tyres/output/reconstruction/modmode-runtime/modmode.analysis.pe` (SHA-256
`f691415989272ff52276cfda631dd4cb81d723d6a6d6c3abac9768f8c95f55fa`),
disassembled with the locally installed GNU Octave `objdump`; preferred VAs
below refer to that image. The selected runtime call is at `1409906b8` in
`0x14098f150.c/.asm`. The function occupies `140aac590..140aad06e`.

## Inputs and producer order

`aac590(terrain, query, 7, spacing, sample_positions, sample_primitives,
triangle_vector)` receives an X/Z query origin in doubles at `query+0/+0x10`.
At `aac68a..aac6ef`, it forms the far corner by adding `(7-1)*spacing`,
converts the four bounds to binary32 and computes `1/spacing`. The selected
terrain owner and the bounded node, primitive and vertex arrays are detailed
in `r1-terrain-producer-boundary-20261130.md`.

The root node is `*(terrain+0x68)`. Nodes are 32 bytes. At
`aac6cc..aac725`, a node is rejected if the binary32 query X/Z interval
lies strictly outside its stored X/Z interval (`+0/+0xc` and `+8/+0x14`).
The low two bits of node word `+0x18` are the leaf primitive count 1–3;
zero selects an internal node. For an internal node, `aacfe0..aacff3`
visits the contiguous `node+0x20` child immediately and defers the child
at `node + int32(node+0x1c)` on an explicit stack. This is the output
ordering rule, not a set-based triangle query.

At a leaf, `+0x1c` is the first primitive index. Each primitive is 24 bytes
at `*(terrain+0x80)+24*index`. The loop at `aac760..aacf92` visits the
1–3 primitive records in order. Its byte `+0x0c` controls two paths:

- When bit `0x08` is clear, `aac778..aac913` excludes flags with bits
  `0x60`, tests the three vertices against the query X/Z bounds, and
  appends the surviving primitive pointer to the ordered triangle vector.
  Vertex positions are three doubles at `*(terrain+0x98)+64*vertexIndex+0x18`.
- When bit `0x08` is set, `aac918..aacf4f` handles a sampled height-grid
  primitive. It bounds the triangle in X/Z, maps that bound to integer
  sample indices with `cvttsd2si`, then iterates selected 7×7 samples.
  The inner loop `aacbf0..aacecb` performs triangle inclusion/interpolation
  and writes the sample height at `sample_positions+24*sample+8` and
  primitive pointer at `sample_primitives+8*sample`. The reciprocal steps
  `aacd74`, `aacd8c`, `aacdb2` use approximate `rcpss`; converting this
  branch to ordinary double division would change bit-level behavior.

Thus `aac590` has **two outputs**: an ordered triangle pointer vector and
the 49 sampled height/primitive slots. `98f150.c:486-501` subsequently
modifies sampled heights using surface parameters before its first collision
branch; its later triangle branch consumes the vector at `:502` onward.
An empty row-BVH result in one prior invocation does not remove the need to
capture both `aac590` outputs in a new invocation.

## Remaining proof before source implementation

The complete special-grid primitive branch includes mixed double/float
arithmetic, approximate reciprocal, flags, per-sample material values at
`terrain+0xb0`, and tie handling when multiple primitives cover a sample.
`rcpss` is an approximate binary32 reciprocal; exact results also depend on
the instruction's hardware approximation and the intervening float32
conversions, rounding mode and multiplication order. The disassembly alone
does not establish bitwise source parity for this branch.

The currently retained native packet does not include one same-call
`aac590` input and both post-call grids. The prepared combined recorder
`tyres/tools/capture_r1_precontact_terrain.js` now takes the bounded terrain
arrays, ordered triangle vector, both 49-element post-call grids at
`9906bd`, the corrected height grid at `990765`, and the `9ac770`/collision
boundaries in one selected invocation.
It binds runtime pointer, thread, `98f150` frame, terrain owner, and triangle
consumption through `99117c` to collision leave. Its Python validator checks
the grid packet's ranges and hash. It has passed only synthetic tests so far;
no native R1 packet from this recorder exists yet. After capture, compare
primitive visit order, 49 grid heights/pointers and the triangle vector
before composing with the already verified segment BVH/contact stages. No
new external source was used.
