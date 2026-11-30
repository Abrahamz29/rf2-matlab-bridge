# ModMode CRT atan2: finite subnormal and underflow branches

Inspected 2026-11-30 from retained local decompilation
`tyres/output/reconstruction/modmode-runtime/0x14055df6c.c` of installed
ModMode SHA-256
`0a4ef600332836a269c0ccdb2a293f018bc3d9ed3d3e48ac07584edb4e938460`.
No new native process or binary analysis was used.

`tyres/reconstruction/qsa_native_crt_atan.py` now follows three additional
finite-input source branches. If both exponent fields are below `0x3fd`, each
operand is raised by `2^1024`; subnormal operands use the source's synthetic
4.0 exponent plus a subtraction/addition to preserve their mantissa. The
resulting exponent gap selects direct `y/x` for positive X and gaps from
`-29` through `-1022`, signed zero below `-1074`, or the source's `2^100`
quotient and explicit IEEE significand rounding in the underflow interval.
Large positive gaps return signed pi/2; sufficiently negative gaps with
negative X return signed pi. The ordinary table/polynomial paths then receive
the scaled finite operands where applicable.

The portable source-branch test checks the smallest subnormal divided by 2
rounding back to the smallest subnormal, division by 3 rounding to zero,
negative signed underflow and a gap below `-1074`. The installed Windows CRT
`msvcrt.dll` is a **surrogate oracle**: the composed helper agrees bitwise on
196 fixed subnormal/normal/exponent-extreme argument pairs and 1,024
fixed-seed broad-exponent pairs, as well as the existing finite sample tests. Run
`python -B -m unittest tyres.tools.test_qsa_native_crt_atan_small -v`.

This translates numerical return paths only. The native `_set_statfp` status
side effect, NaN error handler `FUN_14057e940`, and direct standalone return
packets from ModMode remain unverified. Existing Sport225 ring-observer parity
tests use solved native node states and do not prove arbitrary-input parity.
