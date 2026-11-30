# Bounded source translation of the R1 grid-height caller

Reviewed 2026-11-30 from retained local ModMode decompilation
`tyres/output/reconstruction/modmode-runtime/0x14098f150.asm`, instructions
`1409906bd..140990765`, and
`r1-post-aac590-height-correction-gate-20261130.md`. This did not read a new
binary, attach to a process or obtain a native output packet.

`tyres/reconstruction/runtime_grid_height_correction.py` implements the
caller-established 49-slot path in two bounded functions. `helper_arguments`
forms the two low-double XMM1/XMM2 input pairs from the sampled XYZ grid and
the 240-byte material record's frequency at `+0x40`: first `(f*x, f*z)`, then
`((f*pi)*x, (f*pi)*z)`, preserving the native multiplication order. It does
**not** fabricate the first call's XMM0 input, which the caller does not
establish. `correct_grid_heights` accepts the two helper-return low binary32
lanes for each nonnull pointer and applies native `MULSS`, `ADDSS`, `MULSS`,
`CVTSS2SD`, `ADDSD` rounding order:

`Y' = Y + float64(round32(round32(round32(n2*k) + n1) * amplitude))`.

The `k` and amplitude operands are binary32; the frequency, `pi`, X/Z and Y
operands are binary64. Null pointer slots bypass both calls and preserve XYZ.
The translation deliberately requires captured material IDs, frequency,
amplitude, exact `pi`/`k` constants and helper-return lanes. It rejects
missing or nonfinite inputs rather than silently inventing a terrain surface.

Three focused tests cover a binary32 rounding case whose result differs from
an all-binary64 expression, the `f*pi` multiplication order, null-slot
preservation and missing helper/material inputs. They prove the bounded
translation's arithmetic only. Native parity still requires the same-call
post-correction packet and helper lanes described in the earlier capture
gate. The `14008f5b0` body is absent from the retained function files, so
this module cannot independently produce the height correction from terrain
geometry alone.
