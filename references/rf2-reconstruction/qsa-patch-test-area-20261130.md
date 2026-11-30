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

The initial functions expose this area and thirteen-value density stage.
Four targeted analytic tests cover an interior node, endpoints, radial
segments, zero area and input shape. They do not generate the ten converged
native contact tests. The subsequent stages are discussed below, so these
tests are **not** native PatchV1 parity or a completed patch model. A
same-epoch capture of the ten source records and resulting D payload is still
required to verify the entire producer numerically.

## Reverse test fallback (2026-11-30)

The same decompilation, lines 796–875, shows a second stage after all ten
contact tests. For each profile node and each of the thirteen circumferential
samples it visits test records 9 down to 0, first dividing the plane-contact
scalar by the profile area. Records 8 and 9 retain that value. For records 7
down to 0, a nonpositive value is replaced using the next two already
processed records. The fallback starts as `2*y[t+1]-y[t+2]`; when
`x[t]<x[t+1]<x[t+2]`, it instead linearly extrapolates the two later
densities to `x[t]`. The fallback is capped at zero. Positive original
densities pass through. The source coordinates are the plane projections
stored at record `+0`, and densities at record `+0x18`.

`patch_node_load_density_with_fallback` in
`tyres/reconstruction/qsa_patch_test_area.py` implements this bounded stage
for a single profile node. Three analytic tests cover ordered interpolation,
unordered fallback, positive pass-through, zero area and shape rejection;
all seven tests in the module pass. This remains a **static source replay**.
The ten converged contact-test inputs and a same-epoch native D comparison
remain missing.

## Cross-profile sample fill (2026-11-30)

The retained Ghidra block at lines 888–1064 then scans profile nodes from
first to last and each of thirteen circumferential samples from 0 to 12. It
only enters the search when the **tenth** test record's density at `+0x18`
is exactly zero. From profiles in the first half it scans toward larger
profile indices; from profiles in the second half it scans toward smaller
indices. The far endpoint is excluded by the native loop bound. It tries the
same circumferential index first, then the remaining twelve indices forward
for current indices 0–5 or backward for indices 6–12. The first candidate
whose tenth-record density is **positive** supplies the source.

The native block copies the candidate's entire four-double `0x20` sample
record into the target position in **each of the ten test records**, preserving
the test-specific source values. It mutates in scan order, so earlier fills
can supply later searches. The code at
`tyres/reconstruction/qsa_patch_cross_fill.py` reproduces this discrete
search and copy, with input shape/finite-value checks for offline safety.
Four analytic tests cover all-ten-record copy, circumferential direction,
far-endpoint exclusion and malformed input. They pass. This is a static
source reconstruction, not a native PatchV1 D match: the ten completed
contact-test records and the subsequent 37-point interpolation/smoothing
still require a same-epoch comparison.
