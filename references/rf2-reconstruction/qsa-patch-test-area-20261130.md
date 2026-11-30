# Patch contact-test area before D generation

Inspected 2026-11-30. Local primary source is retained ModMode Ghidra output
`tyres/output/reconstruction/modmode-runtime/0x14099f260.c`, SHA-256
`428849b4c1896996d6bdd6a348f3b82fc0e8e1f817ce3c22b923895029a688fb`,
particularly lines 670–845. Its executable identity is recorded in
`modmode-runtime-capture.json`. The independent bounded implementation is
`tyres/reconstruction/qsa_patch_test_area.py`.

For each completed contact test, the producer samples thirteen circumferential
positions, offsets −6…+6 relative to section zero, at the outer structural
layer for every profile node. It stores the plane projection from state
coordinates `+0x30/+0x38/+0x40` and the state `+0x90` plane-contact scalar in
a 0x20-byte sample record. After the tenth test, it computes each profile
node's local area from the two adjacent profile segments. Each segment
contributes half its Euclidean X/Y length times mean absolute radial
circumference divided by the number of sections. An endpoint gets one half;
an interior node receives two. A zero/nonpositive area yields inverse zero.
The initial sample `+0x18` is `state(+0x90)/area` in source arithmetic order.

The new functions expose this area and initial thirteen-value density stage.
Four targeted analytic tests cover an interior node, endpoints, radial
segments, zero area and input shape. They do not generate the ten converged
native contact tests. Later cross-test fallback and D smoothing remain
separate, so these tests are **not** native PatchV1 parity or a completed
patch model. A same-epoch capture of the ten source records and resulting D
payload is still required to verify the entire producer numerically.
