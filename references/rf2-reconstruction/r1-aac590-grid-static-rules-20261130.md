# R1 `aac590` special grid: isolated static rules

Inspected 2026-11-30 from local `tyres/output/reconstruction/modmode-runtime/aac590-objdump.txt`, generated from retained ModMode PE SHA-256 `f691415989272ff52276cfda631dd4cb81d723d6a6d6c3abac9768f8c95f55fa`. No new external source or native run was used. The bounded pure rules are implemented in `tyres/tools/runtime_terrain_grid_static.py`; seven synthetic tests are in `tyres/tools/test_runtime_terrain_grid_static.py`.

## Proven memory and loop order

- At `aac760..aac772`, primitive byte `+0x0c` bit `0x08` selects the special branch. The `0x60` rejection in the regular branch (`aac778`) is **not** applied before the special branch.
- At `aac918..aac932`, vertex indices are three unsigned 32-bit integers at primitive `+0/+4/+8`, multiplied by 64 for the vertex array. The relevant vertex doubles are X `+0x18`, Y `+0x20`, Z `+0x28`. Later at `aacd3c..aace80`, primitive bytes `+0x0d..+0x0f` are three **signed** sample coefficients, and `+0x13` is an unsigned index into the terrain's binary32 material-height array at `terrain+0xb0`.
- At `aac945..aaca98`, the three X and Z vertex coordinates are bounded in binary64, each resulting min/max is rounded to binary32 (`cvtpd2ps`), widened to binary64 (`cvtps2pd`), shifted by the query origin, multiplied by the binary64 `1/spacing`, and truncated toward zero by `cvttsd2si`. Outside-range endpoints are rejected, then the remaining endpoints are clamped to `[0,N-1]`. For the selected call, `N=7`.
- The reciprocal is computed **inside** `aac590`, not supplied by its caller: `aac623` copies incoming `XMM3` (spacing) to `XMM6`, `aac690` loads the binary64 constant at `0x14100af90` into `XMM8`, and `aac6a4` executes `divsd XMM8,XMM6`. The retained PE stores `000000000000f03f` at that address, exactly binary64 `1.0`. The selected caller at `9906a6` copies its `XMM12` spacing to `XMM3` immediately before `CALL 0x140aac590`. The helper's `1.0 / spacing` therefore mirrors this operation for finite ordinary values under the default binary64 rounding mode.
- At `aacbd0..aacf49`, outer rows advance by `+N`; inner columns by `+1`. The linear index is **`N*x_index + z_index`**. At `aacbf0`, position slot `index` is `sample_positions+24*index`; X is at `+0`, sampled Y is stored at `+8`, Z is at `+16`. The sampled Y write at `aacec4` targets `+8`. Primitive pointer at `aacecb` is `sample_primitives+8*index`; a separate initialized flag byte is indexed identically.
- At `aace92..aaced0`, a candidate is written only when `candidate_y - query_y < 0`. Here `query_y` is loaded from `query+8` at `aacd31`, **not** from the pre-call sample slot. If a prior sample exists, its absolute vertical distance from `query_y` must be **strictly larger** than the candidate's; equality preserves the earlier primitive. Traversal order therefore resolves exact ties. This rule is only modeled for finite values.

## Arithmetic boundary still requiring native parity

The interpolation at `aacac9..aace8d` uses binary64 geometric products, divisions, signed primitive coefficients, a binary32 material value, and three `rcpss` approximations at `aacd74`, `aacd8c`, and `aacdae` (the third opcode is at `aacdae`, not `aacdb2`). Each reciprocal operand first passes through `cvtpd2ps`; each reciprocal result then passes through `cvtss2sd` before binary64 products. `rcpss` is an approximate x86 operation, so replacing it with `1.0 / value` is not a bitwise reconstruction. A same-call packet of vertices, primitive bytes, material array, pre-call positions, and post-call 49 heights/pointers is still needed to establish parity.

## Instruction-ordered candidate arithmetic

The isolated `special_triangle_height` helper now translates the finite,
positive-orientation branch at `aacac9..aace8d` into ordered binary64 steps,
with the three `rcpss` results supplied by an explicit callback. The installed
PE constants read from RVAs `0x100af90`, `0x100afa8`, `0x100a628`, and
`0x100b0d8` are exactly `1.0`, `1.000001`, `1/8192`, and `2.0`. This uses
local installed ModMode bytes; no external source was added.

Let A/B/C be primitive-index-order XYZ vertices and S the XZ sample. The
positive signed XZ determinant is
`D = (Cz-Az)*(Bx-Ax) - (Cx-Ax)*(Bz-Az)`. The three inside tests compare the
signed edge expressions with zero or the B/C edge limit before interpolation.
The code then computes two barycentric weights `wC`, `wB` via a binary64
`1/D`, followed by `wA = (1-wC)-wB`. Its unperturbed Y is obtained by the
ordered plane numerator and a final `queryY - planeDistance`; keeping the
query Y in this cancellation preserves the native roundoff order. Signed
primitive bytes at offsets 13–15 supply perturbations
`2*wA*wB*rcpss(f32(1.000001-wC))*coeff0/8192`,
`2*wB*wC*rcpss(f32(1.000001-wA))*coeff1/8192`, and
`2*wC*wA*rcpss(f32(1.000001-wB))*coeff2/8192`, added in that order. The
binary32 material-height value is widened and subtracted last.

Seven synthetic tests cover the existing grid rules, planar Y/material
rounding, coefficient pair weights, callback operand order, and outside-triangle
rejection. The callback is deliberately required: a Python reciprocal is not
the machine's approximate `rcpss` result. Thus the helper is an instruction
translation conditional on supplied hardware reciprocals, **not** a claimed
bitwise native interpolation or a validated 49-sample terrain result. The
same-call native packet above is still needed to close that boundary. A local
SSE `rcpss` oracle is now implemented and checked separately in
`r1-rcpss-local-oracle-20261130.md`; its existence does not establish full
49-sample terrain parity.
