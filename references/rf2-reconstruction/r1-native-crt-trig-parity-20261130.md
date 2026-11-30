# ModMode CRT trigonometry at QSA section angles

Investigated 2026-11-30 for ModMode EXE SHA-256
`0a4ef600332836a269c0ccdb2a293f018bc3d9ed3d3e48ac07584edb4e938460`
and R1 TGM SHA-256
`df045992c91ef8b4a930b77081d1c87b0a857bf767910ddc573de2ada73655e1`.
The virgin first-Fy native angle capture is retained in ignored
`tyres/output/reconstruction/r1-native-fy-anchor-angles-20261130/`.
Its `manifest.json` SHA-256 is
`fa9d9e5c4aab51f06cdee448216252c8932731ca45ec0727fd47c130a7fca916`;
`observation.json` SHA-256 is
`5aff9b864abbe4b8b8d39bd9218ab164f9c2509a089e6d98cdca914422f6669d`.
The capture validator identified callsite 0 as a complete ordered sequence of
210 QSA section-angle sine/cosine pairs, with exact binary64 input angles.

The retained native decompilations
`tyres/output/reconstruction/modmode-runtime/0x14055eed0.c` (SHA-256
`05d39456edb7a8c40b4f9af52765eb9e07edc97c283143ca50979bdfe5c7f44c`)
and `0x14055e720.c` (SHA-256
`068e61721e4e0b730666a16cef30439ed44d8211414c607f52dbeb03092439ba`)
show the finite-angle CRT range reduction, quadrant handling and two
polynomials. The reconstruction
`tyres/reconstruction/qsa_native_crt_trig.py` follows those branches for
finite nonnegative angles below `2*pi`, using the native constants. Two
parenthesizations in the polynomial evaluation were selected by comparison
with the captured binary64 results. Their exact machine instruction order is
not independently established from assembly.

| Independent native reference | Exact binary64 results |
| --- | ---: |
| First Fy QSA, 210 angles × sine/cosine | 420 / 420 |
| Earlier runtime segment table, 72 angles × sine/cosine | 144 / 144 |
| Bounded idle native-function sweep, 736 angles × sine/cosine | 1,472 / 1,472 |

The earlier 72-angle table is stored in
`tyres/output/reconstruction/r1-native-segment-producer-20261129/producer_input.bin`
(SHA-256 `3df539765c973ebeabb67d0ae659c2392e012ed834f34ce19eacd890e494117a`).
Its angle is formed by `(section * two_pi) * inverse_72`, as verified by
`tyres/tools/verify_runtime_angle_table.py`; the Fy anchor uses
`(section * two_pi) / 210`. The exact tests preserve these distinct input
orders. Run `python -m pytest tyres/tools/test_qsa_native_crt_trig.py -q`.

The separate sweep and its identity/hash gates are documented in
`native-crt-trig-sweep-plan-20261130.md`. This is **function-output parity
over 1,018 tested angle instances** (some inputs repeat across reference sets),
not proof of
all possible angles or the CRT machine operation order. The routine is now
used by `qsa_pressure.anchor_force`. With native post-bulk state, its
first-Fy-step final force matches all 86,940 native components exactly; see
`r1-fy-native-anchor-angle-parity-20261130.md` for the independent captured
angle substitution that established the cause. A full 32-step trajectory
comparison is a separate gate. The domain guard prevents negative, nonfinite
or large-angle calls from silently using this finite QSA path. No converged
Fy case or generated lookup follows from these checks.
