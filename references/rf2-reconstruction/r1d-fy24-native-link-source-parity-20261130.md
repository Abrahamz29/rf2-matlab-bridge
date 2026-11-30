# R1d Fy step 24: native link increment and selected-temperature replay

Measured 2026-11-30. Native raw capture:
`tyres/output/reconstruction/r1d-fy24-links-20261130/` (local ignored output).
Recorder/decoder: `tyres/tools/capture_rf2_onepoint_links.py`; independent
same-call boundaries are return from bulk dispatcher RVA `0xba210` and entry
to pressure setup RVA `0xb88c1`. The saved state vectors have 28,980 records
of `0xb0` bytes. Each packet also has 48 QSA control bytes from `QSA+0x30`.
ModMode source SHA-256 is
`0a4ef600332836a269c0ccdb2a293f018bc3d9ed3d3e48ac07584edb4e938460`;
one-point R1d TGM SHA-256 is
`5f5edf9455e58bb2514d9a3bd6080110b41744817c17684b0964d9a6cfddba0f`.
Raw post-bulk and pre-pressure packet SHA-256 values are respectively
`6564964fb2228b8c8b220f21f005e6ee106c9346ae150ffe11a32f58cb095c1d`
and `6ba8cedf372583330482078642a33a4acd29c8aaaec133e985619c179f3d2e7f`.

The two QSA spans are byte-identical. Decoding their little-endian fields
gives outer pressure `QSA+0x38 = 101325 Pa`, constant-pressure mode
`QSA+0x40 = 1`, and selected inner pressure `QSA+0x48 = 311325 Pa`.
This directly confirms the Fy test-point epoch: the virgin idle snapshot had
`QSA+0x48 = 251325 Pa` and `QSA+0x60 = 298.15 K`; the diagnostic TGM selects
gauge pressure `210000 Pa` and carcass temperature `348.15 K`.

The isolated native link increment has mean node-vector magnitude
`1.387490375456134 N` and maximum `9.362792166309667 N`. The replay tool
`tyres/tools/compare_rf2_fy24_link_stage.py` starts with the *same captured*
post-bulk force, position and velocity. It validates all 57,330 nonnull and
630 null link pointers against the native four-slot traversal before applying
`qsa_links.accumulate_link` in section/profile/slot order. In particular the
link topology is not inferred solely from source documentation.

Using coefficients from the virgin **298.15 K** profile gives only
43,470/86,940 bitwise-equal force components (the complete outer layer) and
up to `45.39053513880046 N` component error. Before the arithmetic correction,
the source initializer at the selected **348.15 K** TGM point gave
62,815/86,940 bitwise-equal components,
maximum component error `1.220357148667972e-12 N`, and maximum node-vector
error `1.4543893824612445e-12 N`. For example profile 0, slot 0 changes
from idle rest length `0.005688164923483839 m`, tension stiffness
`51939412.86897859 N/m`, to source-prepared 348.15 K rest length
`0.005691528996122085 m`, tension stiffness `51169940.08573446 N/m`.
This is strong numerical evidence that the earlier large mismatch came from
replaying idle coefficients at the selected temperature. The first capture
contains state vectors and pressure controls, but no live profile vector.

A second fresh R1d process supplied the **profile-inclusive same-call repeat**
at `tyres/output/reconstruction/r1d-fy24-links-profile-20261130/`. Its
post-bulk/pre-pressure packet SHA-256 values are
`d12065670a4505d2791342b5653a9927882114d835b289a1b8d894b52128804b`
and `020edbdce9f5d604535db1d6de0ff663f567c4a5aa4828af3f9f0c7aa6b395ab`.
Each packet contains the 49,680-byte native prepared profile; the two copies
are byte-identical, SHA-256
`bcde803ba0d459c8a1ec0834c03e6b1412379635d41d590c684473d8edba3892`.
Its QSA control span again reads 101325 Pa outside, mode 1, and 311325 Pa
inside. Replaying the 57,330 links from the **same native post-bulk state with
these live step-24 coefficients** reproduces all **86,940/86,940 force
components bitwise**, with zero component, vector and RMS error. The
profile-inclusive comparator report is
`tyres/output/reconstruction/r1d-fy24-links-profile-20261130/comparison.json`.
The pointer gate again confirms 57,330 nonnull and 630 null slots.

The initial source preparation at 348.15 K reproduced 1,064/1,092 compared
live coefficient doubles bitwise. The largest absolute field difference was
`3.469446951953614e-18 m` for profile 17, slot 3 rest length
(`0.00872916449502572 m` source versus `0.008729164495025723 m` native).
The follow-up audit in `r1d-fy24-link-rest-arithmetic-parity-20261130.md`
traced all 28 differences to branch-specific divide versus reciprocal-multiply
ordering in ply current-volume accumulation. After correcting that ordering,
the source matches all 1,092/1,092 compared link-coefficient doubles and
replays all 86,940/86,940 Fy-24 link-force components **without live profile
coefficients**, maximum error 0 N. The live-profile replay independently
established the force kernel and traversal before this source correction.

The separate pressure-stage run
`tyres/output/reconstruction/r1d-fy24-pressure-anchor-20261130/` has exactly
the same numerical `pre_pressure` state: all 28,980 records are byte-identical
outside their process-specific pointer slots `+0x50..+0x8f`; the number of
nonpointer byte differences is zero. The pointer bytes differ in every record
because these were two fresh processes. This cross-run equality supports
comparison of numerical epochs; the link delta itself is measured within one
force call in one process.

The profile-inclusive repeat used `--capture-profile` with a fresh virgin idle
R1d instance. Its native state and prepared-profile bytes were captured in
the same force call; the TGM and installed ModMode source identities were
gated. The transition controls at `QSA+0x130/+0x138/+0x140` were taken
from the virgin idle snapshot rather than duplicated in the same-call packet;
their use is supported by zero force error, but a direct step-24 byte capture
would separately confirm that epoch. The source parity covers the compared
link fields, not every byte of the profile vector. No converged QSA state,
completed lookup entry, or generality across other tyres/temperatures follows
from this result.
