# Sport225 Case-0 LookupV2 profile direction parity

Date: 2026-11-30. This offline audit uses the retained local ModMode
`0x14099f260.c:365-457`, `0x14055d75c.c`, and the hash-bound native
`sport225-case0-firststeps-combined-20261130-pid46568/early-0.bin` packet.
No new native run or external reverse-engineering service was used. The
independent source input is the corrected, TGM-built 20,000-step checkpoint
`sport225-case0-corrected-extended-20261130.checkpoint`.

The record's node quartet at binary64 indices `24+4j..27+4j` is built from
the **outer layer of circumferential section zero**, state index `49+j` for
this 49-node, 2-layer tyre. QSA `+0x118` is the layer count 2 and `+0x11c`
is the section count 122. Node fields 24/25 copy state position `+0x30/+0x38`.
The next two fields are the X/Y components of the angle-weighted mean of up
to twelve oriented face normals from eight neighbor pointers at state `+0x50`.
Each face weight is the native `55d75c` acos of normalized edge dot product;
the zero-total fallback is `(0,-1,0)`.

`qsa_lookup_profile_direction.py` translates that bounded face loop, and
`audit_sport_case0_lookup_profile_direction.py` validates the original
native packet and its neighbor-pointer topology before comparison. Run:

```powershell
python -B tyres/tools/audit_sport_case0_lookup_profile_direction.py tyres/output/reconstruction/sport225-case0-firststeps-combined-20261130-pid46568 tyres/scenarios/qsa_matrix_validation/sport225_onepoint_legacy.tgm --checkpoint tyres/output/reconstruction/sport225-case0-corrected-extended-20261130.checkpoint --out tyres/output/reconstruction/sport225-case0-profile-direction-audit-v2-20261130.json
```

From the **captured solved native state**, all 49 X, 49 Y, 49 direction-X
and 49 direction-Y binary64 words match the native record exactly: 196/196.
The 576 contributing faces exercised 96 negative polynomial acos calls,
200 nonnegative polynomial calls and 280 nonnegative square-root calls.
The argument range was `[-0.026109033722553344, 0.8745489310669041]`.
Negative square-root, exact ±1, tiny-ratio and zero-area branches were not
exercised by this fixture.

From the independent TGM-built Case-0 source checkpoint, exact words by
field are `[1,0,0,0]` of 49. Maximum absolute gaps are
`[5.987e-14 m, 7.638e-14 m, 1.579e-12, 2.656e-12]`. This reflects the
already measured small source/native end-state drift, so native-state face
arithmetic parity does **not** prove an independently exact QSA solve or a
fully reproduced LookupV2 record. The next gate is to locate the first
Case-0 source trajectory drift after its previously exact early steps.
