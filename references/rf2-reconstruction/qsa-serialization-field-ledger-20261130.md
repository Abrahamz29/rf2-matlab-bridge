# QSA serialization field ledger (2026-11-30)

This is a bounded audit of the retained ModMode decompilations and already
captured Sport225 packets. It adds no live measurement. The installed ModMode
executable has SHA-256
`0a4ef600332836a269c0ccdb2a293f018bc3d9ed3d3e48ac07584edb4e938460`;
the retained analysis image and function exports are identified in
`modmode-runtime-capture.json` and
`lookup-matrix-callchain-audit-20261130.md`.

## One compact LookupV2 record

For `N` profile nodes, the in-memory and saved record contains `24+4N`
little-endian binary64 values (`192+32N` bytes). At grid indices `p,t,r`,
its byte offset is `((p*T+t)*R+r)*(192+32N)`. The writer encodes the entire
`P*T*R` body from `QSA+0xb48` into `P=` base85 lines, 25 32-bit transport
words per line, then computes the checksum over little-endian 16-bit payload
words. `tgm_container_schema.py` and `tgm_container_writer.py` implement
these byte operations; the writer's source is retained `0x1409a97b0.c`,
approximately lines 351-379. The source's `Version=1.103` is a container
tag, not a solver-version proof for a historical record.

| Double offset | Producer and meaning | Evidence boundary |
|---|---|---|
| 0-2 | `1409a5860`: total inertia, three components | Native case-0 values and source observer are compared. |
| 3 | `1409a56b0`: ring center X | Native case-0 value and source observer are compared. |
| 4 | `1400b6840`: ring rotation X | Native case-0 value and CRT observer are compared. |
| 5-7 | `1409a5380`: ring inertia, three components | Native case-0 values and source observer are compared. |
| 8 | `1409a5b20(QSA,1)`: unloaded gas volume | Case-0 native value; source air-volume routine exists. |
| 9-11 | Initially cleared by case 0; later normalized coefficients for `V(F)=h8+h9 F+h10 F²+h11 F³` | Static path and synthetic tests; no same-epoch native final coefficient block yet. |
| 12-23 | `C^{-1}` row-major indices `0,3,7,8,10,11,18,21,25,26,28,29` | Same-return Sport225 matrix capture reproduces 12/12 stored values exactly. |
| `24+4j` | Profile node `j` state position `+0x30` (axis X) | Direct `99f260.c:365-457` copy from the outer layer of circumferential section 0. All 49 X values match the native Case-0 state slots 49..97 bitwise. |
| `25+4j` | Same state position `+0x38` (profile radius Y) | Same direct copy; all 49 Y values match those slots bitwise. |
| `26+4j`, `27+4j` | First two components of a local **angle-weighted** surface direction built from linked faces around that state node | Static loop calls `14055d75c` for the angle between normalized edges, sums angle-weighted normalized face normals and divides by total angle. The zero-weight fallback is `(0,-1,0)`; only X/Y are saved. Replayed from captured native Case-0 nodes and native/TGM-matched neighbor topology, all 98 direction words match bitwise. |

The node-field source is visible in retained `0x14099f260.c:365-457`:
`QSA+0x150` state allocation, record writes at `+0xc0`, `+0xc8`, `+0xd0`,
`+0xd8`, and the selected outer-layer state index
`(NumLayers-1)*NumNodes+j`. Here `QSA+0x118` is `NumLayers=2`, so the
selected native states are indices 49..97 in circumferential section 0.
The node fields are **solved profile position and local
direction**, not a second stiffness matrix, tread thickness or a slip axis.
For Sport225 `N=49`, the record is 1,760 bytes. Two fresh one-point native
captures have identical entire records; all 196 node fields are reproduced
bitwise from the captured Case-0 node state by
`audit_sport_case0_lookup_profile_direction.py`; the bounded comparison and
acos-branch coverage are in
`sport225-case0-profile-direction-parity-20261130.md`. The independent TGM-built
Case-0 completion checkpoint remains slightly different (source/native
field-exact counts 1/49, 0/49, 0/49 and 0/49). Source inversion of their captured
36-element `C` gives zero error in all twelve stored fields. Running
`python -B tyres/tools/audit_native_qsa_matrix.py
tyres/output/reconstruction/sport225-onepoint-native-matrix-20261130`
on this audit date returned packet SHA-256
`b3166b7d90ebfd4e591bb083e549a3370543ce7a3c4af02dfad82f544a61e821`,
12 zero header differences and identity residual `3.8706584228150895e-18`.
This checks algebra at a native end state, not independent equilibrium.

## PatchV1 body and its effect on LookupV2

Automated structural IDs `0..5PTR-1` precede 110 contact IDs, divided into
11 cases of ten tests. The case order is
`MID,LGP,HGP,LCT,HCT,LRS,HRS,NFX,PFX,NFZ,PFZ`. Each case's `R` is 16
binary64 values (128 bytes), copied initially from the first 0xb8-byte test
header. If test 9's center X exceeds test 0's, positions 0/6 receive a
linear intercept correction and positions 14/15 its slopes. Positions
10-13 are replaced with a volume polynomial from selected tests 0,2,4,6;
the independent variable is **summed contact normal force in newtons**.
The exact selected-row solve and fallback are in `qsa_volume.py`. Those
four coefficients are **per Patch case**; Lookup header 9-11 later blends
the first seven cases and normalizes their constant to the case-0 unloaded
volume at header 8. `rf2_qsa_volume_pipeline.md` gives the arithmetic.

`D` is a float32 contact field of `N*12*13` words in the current generated
working vector, ordered profile node, deflection depth, circumferential
sample. Native `99f260.c:1250-1517` creates this from ten contact tests;
`qsa_patch_d.py` matches all 7,644 words for captured Sport225 case 0,
given the ten native processed test records. A legacy source may carry
`N*12*7` words with the same `1.103` tag: reader `9a6550.c` expands it
to 13 positions, whereas writer `9a97b0.c` emits the actual vector length.
`R` and `D` each get their own native checksum in the `C=(R,D)` text pair.
Encoding them faithfully does not imply their source tests were generated.

Across the two retained Sport225 case-0 runs, the ten native test headers
agree on all 20 load/volume binary64 words. The local cubic produces candidate
`R[10:14] = (0.031778938350467724, -1.4371105769011006e-08,
-2.9996121798516688e-12, -3.7955806891366486e-17)`; the check
`python -B tyres/tools/compare_sport_patch_volume_inputs.py
tyres/output/reconstruction/sport225-patch-raw-20261130-18132
tyres/output/reconstruction/sport225-onepoint-patch-case0-20261130`
returned `20/20` exact and solver status 0. No native **final** `R[10:14]`
bytes were captured, so these are reproducible source candidates, not a
native output parity claim.

## Remaining serialization gates

1. Close the first Case-0 numerical divergence after counter 3 so that the
   independent TGM-built equilibrium state, and consequently all `4N`
   node fields, match the native record. The observer/neighbor/direction
   computation from *native solved nodes* is now 196/196 binary64 exact;
   the remaining failure is upstream in the independent solver trajectory.
2. Capture a final native PatchR block for the same ten tests and compare all
   16 binary64 values, especially the midpoint and cubic fields. Then capture
   all eleven cases without substituting native processed test records.
3. Blend seven completed volume cases into header 9-11 for a matched grid
   point; compare the final `LookupV2` bytes and both checksums after a real
   tTool save. The current completed structural case-4 packet precedes this
   patch-derived write, so it cannot certify final header 9-11.
4. Repeat at multiple P/T/rotation points and a second tyre. Historical
   Sport225 record 28 differs from a fresh full-grid run even at matching
   declared axes; its unknown generator version/history cannot serve as an
   exact current-build oracle.

These gates concern simulator serialization parity. Independent measured tyre
force, temperature and wear behavior is a separate physical validation task.
