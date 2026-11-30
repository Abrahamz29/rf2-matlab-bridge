# PatchV1 D generation from completed contact tests

Inspected 2026-11-29. Primary local source: retained ModMode
`tyres/output/reconstruction/modmode-runtime/0x14099f260.c`, SHA256
`428849b4c1896996d6bdd6a348f3b82fc0e8e1f817ce3c22b923895029a688fb`,
lines 1222–1517. Executable identity is in `modmode-runtime-capture.json`.
The independent implementation is `tyres/reconstruction/qsa_patch_d.py`.
The source reconstruction was initially tested analytically; a same-epoch
native case-0 D comparison is documented below.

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
mean. **Only the first depth value** is capped at zero after each update;
the native assignment at `99f260.c:1475–1482` addresses `local_978`
regardless of which depth was just updated. The earlier reconstruction
incorrectly capped all twelve depths. Since depths are updated in sequence,
later corrections in a sweep see earlier updates. Final values are converted
to float32 and stored **depth-major within material**: `D[material*156 +
depth*13 + node]`.

The reconstruction checks monotone x and finite inputs to avoid undefined
offline division behavior. Native code does not provide these validations.
The first same-epoch native D capture is now available: the fresh one-point
Sport225 run on 2026-11-30 completed patch case 0 at automated ID 14. Raw
packet SHA-256 is
`2f9f8a537e876a29911bb3991cce5846d26c0500d6adc5303fd5c43e245359b0`,
native 49×12×13 float32 D SHA-256 is
`e25c3766dfe64571c32bb02314dc7a83e42ab075b186d1c5e6d37aa8c8a1fb2a`.
The original all-depth clamp replay matched only 240/7644 floats, maximum
error 821472.75. Correcting the clamp and replaying the **same captured
processed ten contact records** matches all 7644/7644 float32 values
bitwise, maximum error zero; report:
`tyres/output/reconstruction/sport225-onepoint-patch-case0-20261130/comparison-clamp-fixed.json`.
The regression includes the captured first profile/circumferential node's
twelve D floats. This validates the D interpolation/smoothing and layout for
one completed patch case. It does not independently generate the ten contact
test records or cover other patch cases.

Version 1.103 on-disk TGM D
payload stores `materials × 12 × 7` float32 values, so the current in-memory
13-position producer must not be assumed to serialize directly into that
legacy layout. The relationship between the seven exported positions and
thirteen working positions remains open.
