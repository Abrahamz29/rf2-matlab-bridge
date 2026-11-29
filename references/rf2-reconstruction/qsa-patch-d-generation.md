# PatchV1 D generation from completed contact tests

Inspected 2026-11-29. Primary local source: retained ModMode
`tyres/output/reconstruction/modmode-runtime/0x14099f260.c`, SHA256
`428849b4c1896996d6bdd6a348f3b82fc0e8e1f817ce3c22b923895029a688fb`,
lines 1222–1517. Executable identity is in `modmode-runtime-capture.json`.
The independent implementation is `tyres/reconstruction/qsa_patch_d.py`.
This is static code reconstruction with analytic tests, not native D parity.

For each of eleven PatchV1 cases, the producer clears a `materials × 12 × 13`
float32 D buffer. Each case has ten preceding contact tests. A material's
test record is a vector of thirteen 0x20-byte nodes. At each node, the
generator reads doubles at offsets +0 and +0x18 from all ten test records.
The first value is the interpolation coordinate; the second is the candidate
depth/height value. We leave the latter's physical interpretation conditional
until the test-record producer is established.

Nine intervals between ten source samples are divided into quarters, yielding
37 `(x,y)` pairs. For anchors 8,12,…,32, a conditional slope adjustment
modifies the three preceding interpolated y values with native weights
`(1/16,9/16)`, `(1/4,1/4)` and `(9/16,1/16)`. The adjustment requires both
neighboring y anchors positive and increasing x spans across both sides.
For depths 0…11, initial values are linearly interpolated at `depth*step`,
where `step` is QSA state double +0x3f0. The first value is capped at zero.

Ten sequential smoothing sweeps then visit each of the twelve depths. At each
depth they sample seven positions from its half-step interval (clamped to
0…11), compute the difference between interpolated current 12-depth values
and the dense 37-point curve, and subtract one quarter of the seven-sample
mean. Each result is capped at zero. Since depths are updated in sequence,
later corrections in a sweep see earlier updates. Final values are converted
to float32 and stored **depth-major within material**: `D[material*156 +
depth*13 + node]`.

The reconstruction checks monotone x and finite inputs to avoid undefined
offline division behavior. Native code does not provide these validations.
The exact native D bytes require source records from completed tests and a
same-epoch output capture; none are available. Version 1.103 on-disk TGM D
payload stores `materials × 12 × 7` float32 values, so the current in-memory
13-position producer must not be assumed to serialize directly into that
legacy layout. The relationship between the seven exported positions and
thirteen working positions remains open.
