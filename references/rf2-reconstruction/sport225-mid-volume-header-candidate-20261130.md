# Sport225 MID volume header candidate

Audited 2026-11-30 using only retained local packets. The source rule is
`tyres/output/reconstruction/modmode-runtime/0x14099f260.c`, approximately
lines 1532–1603, from the installed ModMode build identified in
`qsa_volume_sources.json`. No new native process or binary analysis was used.

`tyres/tools/audit_sport_mid_volume_header.py` joins the validated one-point
Case-4 matrix packet (SHA-256
`b3166b7d90ebfd4e591bb083e549a3370543ce7a3c4af02dfad82f544a61e821`)
with the two retained native Case-0 contact-test sequences. Their source
reduction yields the same 16-word PatchR candidate across runs; only final
native R[0] was retained. The Case-4 record provides the already computed
native unloaded-volume header 8, `0.03177822622734247` m³; header 9–11 are
still zero at that pre-Patch phase.

The MID case's stored axes are `(234100 Pa, 353.15 K, 0 rad²/s²)`, equal to
this one-point lookup query. In source `99f260`, each admitted upper-case
contribution therefore has a zero numerator. Assuming its denominator is
valid, the later six Patch cases cannot alter this midpoint result. The
source candidate R[10:14] is
`(0.031778938350467724, -1.4371105769011006e-08,
-2.9996121798516688e-12, -3.7955806891366486e-17)`.
Applying the native operation order `scale=header8/R[10]`, then
`header9..11=R[11..13]*scale`, gives candidate
`(-1.43707837319234e-08, -2.999544962590459e-12,
-3.795495635295243e-17)` in m³/N, m³/N² and m³/N³.

This is **not** three more native exact fields: final native R[10:13], the
three post-Patch LookupV2 header words and the other six case states were not
captured. Their sign/denominator branches and final bit parity require a
same-run post-Patch packet. The complete tire-to-contact-test solve remains
separate. Run the focused real-packet check with
`python -B -m unittest tyres.tools.test_audit_sport_mid_volume_header -v`.
