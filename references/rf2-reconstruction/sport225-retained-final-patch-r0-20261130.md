# One native final PatchR field retained in the existing Sport225 packet

Audited 2026-11-30 from the validated same-invocation native packet
`tyres/output/reconstruction/sport225-onepoint-patch-case0-20261130`
(packet SHA-256 `2f9f8a537e876a29911bb3991cce5846d26c0500d6adc5303fd5c43e245359b0`),
the exact one-point TGM (SHA-256
`eb5aebde5123541c0ff8765c2eb70e45a39962e6d4732af2f6d22fbf596e7506`),
and retained local ModMode decompilation `0x14099f260.c`, lines 1067–1224.
No process was attached and no new native binary analysis was performed.

The old `patch.bin` packet was taken on the successful return of contact test
14. Its 40-byte `qsa_contact_controls` range begins at QSA+`0x3d8` and ends
at QSA+`0x400`. The final eight bytes are therefore the **final native
PatchR[0]** at QSA+`0x3f8`. The packet also retains all ten completed test
headers and their sample vectors from that invocation. It does **not** retain
PatchR[1..15].

`tyres/tools/audit_sport_patch_r0_existing.py` validates packet digest,
manifest, TGM/executable identities, QSA address, record and sample pointers,
and the ten sample lengths before using those native records. For the 49-node
profile, the native midpoint expressions `(49-1)>>1` and `49>>1` both select
**node 24**. The previous prepared final-R recorder incorrectly sampled
nodes 24 and 25; its JavaScript hook and synthetic test now sample 24 and 24.
The hook's successful test-14 return gate also now requires QSA byte 0 to
remain zero while the controller's automated-running byte is one. That is the
same phase and flag combination accepted by the earlier successful
`capture_rf2_sport_patch_case0.js` hook. At arm time the controller byte is
zero and QSA byte 0 is zero. A focused guard test checks both onLeave hooks.

The source `patch_r_from_test_records` reconstructs R[0] as
`-4.659557250670568e-09`, bitwise equal to the retained native R[0]. The
four-value volume solve returns status 0. The audit report is
`tyres/output/reconstruction/sport225-patch-r0-retained-audit-20261130.json`
(SHA-256 `f5432300a02a166cd869a6a09faa3f101043800a2fa5fea91974ed73c2796454`).
This is **1/16** final R fields, using observed same-call test inputs. The
remaining 15 final doubles still require the prepared bounded recorder.
Neither result independently generates the contact tests from TGM geometry.

Verification: two targeted real-packet tests pass, including a one-bit packet
tamper rejection; the corrected final-R hook passes `node --check`, and its
two existing offline tests pass. The real-packet audit does not assert parity
for any unrecorded R field.
