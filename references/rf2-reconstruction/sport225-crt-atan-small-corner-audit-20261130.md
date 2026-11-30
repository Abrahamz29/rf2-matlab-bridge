# ModMode CRT atan2: small-ratio and corner branches

Inspected 2026-11-30 from the retained local decompilation
`tyres/output/reconstruction/modmode-runtime/0x14055df6c.c` of the installed
ModMode build (SHA-256
`0a4ef600332836a269c0ccdb2a293f018bc3d9ed3d3e48ac07584edb4e938460`).
The reconstruction now lives in `tyres/reconstruction/qsa_native_crt_atan.py`;
`qsa_native_crt_atan_small.py` retains compatibility imports for prior audits.
The tested table-branch arithmetic remains unchanged. The new path translates the finite
ratio interval **1e-8 through 1/16** with native split-double correction and
polynomial evaluation order. For smaller, normal finite ratios it follows the
direct-ratio and quadrant path. It also returns the observed numerical values
for signed zero and infinity corners. The composed helper uses the existing
table branch for larger finite ratios. Finite subnormal and underflow branches
were subsequently reconstructed in
`sport225-crt-atan-underflow-source-20261130.md`.

The local Windows CRT `C:/Windows/System32/msvcrt.dll` version
`7.0.26100.9711`, SHA-256
`fc1447db4e4814cbcb002179a8003a41f383fc417879f628727043cab8c25093`,
is a **surrogate oracle**, not ModMode itself. It agreed bitwise with the
previous ModMode table translation on 927 sampled ordinary inputs. The new
small-ratio translation agreed bitwise on more than 1,000 fixed-seed normal
inputs spanning scales 1e-200 to 1e200, both argument orders and all four
sign quadrants, plus exact interval endpoints. A separate 376-case normal
tiny-ratio exponent sweep also agreed bitwise. Signed-zero and infinity
corners agreed on their 32 unique value combinations. The composed helper
also agreed on 300 uniform samples, 1,000 broad-exponent samples and 196
signed subnormal-to-large combinations. These are numerical return-value
checks; they do not establish floating-point status flag behavior.

When inserted only into the retained Sport225 Case-0-to-2 observer audit,
the composed helper and native section sin/cos reproduce baseline X-Rx and
both early 6x6 matrices at **36/36 binary64 values each**. Those inputs are
native solved nodes, so this is observer/reduction parity only. NaN arguments
still require `FUN_14057e940` error-handler analysis. Subnormal and
underflow cases have exponent and manual-rounding branches in ModMode; their
later source translation is documented separately. Matching the local CRT
samples is not direct native standalone return parity. This is a bounded step
toward full `atan2` reconstruction, not a complete replacement.

The portable source-branch tests pin the inclusive 1e-8 and 1/16 boundaries,
the separate rounded pi constants in the negative-X quadrant, signed-zero
axes, and the direct-ratio path. The earlier Windows CRT comparisons are
surrogate checks. No standalone return packets from ModMode's `0x14055df6c`
were captured, so bitwise parity of that function remains unobserved. The
native status flags, NaN error handler and direct standalone return packets
are still gates for a full arbitrary-input replacement.
