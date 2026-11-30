# ModMode PatchV1 contact-test inputs before D

Inspected 2026-11-30. Primary local evidence: retained Ghidra decompilation
`tyres/output/reconstruction/modmode-runtime/0x14099f260.c`, SHA-256
`428849b4c1896996d6bdd6a348f3b82fc0e8e1f817ce3c22b923895029a688fb`.
The corresponding installed ModMode executable has SHA-256
`0a4ef600332836a269c0ccdb2a293f018bc3d9ed3d3e48ac07584edb4e938460`.
Line references below refer to that decompilation, not inferred source code.

## Test routing and state inputs

At lines 224-246, automated IDs 0-4 are the five structural tests for the
first QSA grid point. IDs 5-114 are internally tagged `1000000 + (ID-5)`.
For a contact ID, `case = (ID-5)//10`, `test = (ID-5)%10` (lines 2008-2010,
629-633). Case 0 therefore uses IDs 5-14, storing ten consecutive `0xb8`
byte headers at `QSA+0x3d8`, each with a node vector at header `+0xa0`.
The vectors contain 13 circumferential positions times profile nodes; each
sample occupies `0x20` bytes (lines 2011-2017, 633-645). The source allocates
110 headers in this path, covering eleven ten-test cases.

The first six cases move one normalized QSA coordinate away from the center
of its axis at a time: pressure to 0.25/0.75 (cases 1/2), carcass temperature
to 0.25/0.75 (3/4), and squared angular speed to 0.25/0.75 (5/6). Case 0
uses 0.5 on all three axes. Cases 7/8 set `QSA+0xb8` to negative/positive
`QSA+0x270`; cases 9/10 set `QSA+0xc0` to negative/positive `QSA+0x278`.
The exact physical meaning of these last two pairs requires tracing the
setters of `+0x270/+0x278`; the signs and offsets are explicit at lines
2018-2064. At lines 2065-2140 each normalized coordinate is bracketed by
integer axis indices and linearly interpolated. Pressure gains 101325 Pa;
the interpolated squared angular speed is square-rooted. The prepared
structural grid at `QSA+0xb48` supplies the eight-corner interpolation.

## Initial plane and ten perturbations

For each case, lines 2216-2313 derive a plane normal, interpolate the outer
layer's 13 neighboring section coordinates for every profile node, and
project them onto the plane normal. Denote the minimum over every projected
sample by `z_min` and the minimum over the two profile endpoint samples by
`z_edge`. The routine stores the projected coordinates into each test's
sample vector *before* solving the contact state. The plane normal is written
at `QSA+0x70/+0x78/+0x80`; its producers are `FUN_14055eed0` and
`FUN_14055e720` (lines 2141-2152).

For test `t=0..9`, lines 2315-2339 set the plane height `QSA+0x88` to:

```
z_min + ((t + 0.5) / 9.5) * 0.4 * (z_edge - z_min)
```

For the first test of each case, the routine also stores the case's nominal
deflection spacing at `QSA+0x3f0`:

```
0.3 * (z_edge - z_min) / 11
```

It then changes each sample's `+0` from projected coordinate to plane
penetration (`plane height - projected coordinate`). The first test samples
the low part of the interval, and the tenth the high part; these are imposed
deflection states, not a ten-point load grid. The spacing value at `+0x3f0`
is **not** the difference between adjacent imposed heights. The native
Sport225 one-point case-0 capture reports `+0x3f0 =
0.0031622026918008347 m`, consistent with this source formula, but that
capture did not retain `z_min` or `z_edge` before the solve, so it is not an
independent numerical check of the interval endpoints.

## Solver and record boundary

The function initializes contact/force controls at `QSA+0x38..0xf8`
(lines 1753-2007), then passes the prepared state to `FUN_1409917e0`
(line 2412). The preceding common path steps `FUN_1409a3cd0` 100 times,
or 1000 when `QSA+0` is nonzero, and samples a convergence proxy every
fourth step. A `FUN_1409a46b0` result below 100 causes this automated ID
to return 0 without writing a completed record (lines 252-326). The exact
physical meaning of that proxy remains unproved. After a successful solve,
lines 629-658 write header values including cavity volume, section angle,
derived radius, temperature, angular speed squared, orientation, and selected
contact controls. They copy the solved outer-layer state `+0x30/+0x38/+0x40`
as a plane projection and state `+0x90` as the unnormalized contact scalar
into the 13 samples (lines 659-793). The tenth test enters area normalization,
reverse-test fallback, cross-profile fill and D construction, already
reconstructed separately.

The available native packet was captured only after successful ID 14 and
those postprocessing stages. Thus it validates the downstream D producer but
cannot prove the ten raw state vectors or the solver's force equation. The
next bounded experiment should capture each ID 5-14 immediately before and
after `FUN_1409917e0` and before ID 14 postprocessing, including `QSA+0x88`,
`+0x3f0`, the ten `0xb8` headers and vectors, outer-layer `0xb0` state nodes,
the `FUN_1409a46b0` result and call count. This would isolate the nonlinear
contact solve from the now-exact D transform without rerunning a broad grid.
