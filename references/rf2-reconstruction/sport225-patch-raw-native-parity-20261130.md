# Sport225 PatchV1 raw contact tests: native boundary and replay

Measured 2026-11-30. The fresh Sport225 one-point tTool run (PID 18132)
produced ten bounded packets for automated IDs 5–14 under
`tyres/output/reconstruction/sport225-patch-raw-20261130-18132/`.
The ignored capture's `manifest.json` SHA-256 is
`dee64cb6b7b5ea2c9ecc35b2d5257d4cadb5f8068265c8e0e80cfeff06b8a2a2`.
All ten `test-N.bin` packets are 265,824 bytes; their SHA-256 values match
the ordered manifest, and `capture_rf2_sport_patch_raw.decode_test` accepts
every packet. No packet from the three failed development attempts is used.
This run used the installed ModMode executable SHA-256
`0a4ef600332836a269c0ccdb2a293f018bc3d9ed3d3e48ac07584edb4e938460`
and one-point Sport225 TGM SHA-256
`eb5aebde5123541c0ff8765c2eb70e45a39962e6d4732af2f6d22fbf596e7506`.

Each packet captures the prepared state after `FUN_1409917e0` and, in a
later invocation of `FUN_14099f260`, the completed raw header/samples at
`0x1409a1dbb` before case-finalization. The plane normal is `(0,1,0)`
throughout. The imposed height rises from `-0.3163563045299788` to
`-0.2724183302860093` m in ten steps. Its observed ten values match the
Ghidra plane-height formula with zero float64 error when using the observed
nominal deflection spacing `0.0031622026918008347` m; inferred
`z_min=-0.3187973030990882` m and
`z_edge-z_min=0.11594743203269728` m. This inference fixes its first
height and spacing, while the remaining nine heights test the progression.
Positive raw contact scalars rise from 35/637 samples at test 5 to
322/637 at test 14.

The packet also contains thirteen solved outer-layer sections. Recomputing
each stored sample depth from its **same-packet** outer node position and
the plane matches 6,370/6,370 float64 values bitwise. Reading the solved
outer node's `+0x90` contact scalar matches the raw sample's third double
in another 6,370/6,370 bitwise comparisons. These checks verify the
outer-state-to-raw-record copy and circumferential/profile indexing; they do
not solve the contact state independently.

The earlier processed case-0 capture,
`tyres/output/reconstruction/sport225-onepoint-patch-case0-20261130/`,
comes from a **separate fresh native process** (PID 2780), not the same
solver invocation. Its manifest SHA-256 is
`cb735f49ee1ec4eff3bb78b83187fd12a5b55010dab2d1a9ed53db46817f4b57`.
The comparator checks equal executable/TGM/compact-input hashes, all
49 prepared outer profile rows, the selected 335425 Pa absolute,
353.15 K, zero-speed operating point and nominal spacing before comparing
cross-run records. These checks establish matched declared inputs and
prepared profile, not that every hidden solver state or scheduler value was
identical. The bitwise output result below is strong empirical evidence of
repeatability for this case, not a proof for all initial states.

From the new raw samples, the source-derived local-profile area, reverse-test
fallback and cross-profile fill replay produces **25,480/25,480 float64
sample fields bitwise equal** to that prior processed capture. Before
replay, field-0/1 equality is only 3,220/6,370 each, field-2 equality
5,560/6,370 and density field-3 equality 191/6,370; the changes are
expected effects of the cross-profile copies and area/fallback processing.
The prior processed capture's D vector had 7,644/7,644 float32 parity with
the local D producer. Together these observations establish the native
raw-record → area/fallback/fill → D path for this one case. The report is
`tyres/output/reconstruction/sport225-patch-raw-20261130-18132/comparison-processed-v2.json`,
SHA-256
`e4b60e590c29baf39b873ad11c504a47ef40d93f9e4d94740561e2cb15f7338b`.

Reproduce the real-capture comparison with a fresh output path:

```powershell
python tyres/tools/compare_sport_patch_raw_to_processed.py tyres/output/reconstruction/sport225-patch-raw-20261130-18132 tyres/output/reconstruction/sport225-onepoint-patch-case0-20261130 --out tyres/output/reconstruction/sport225-patch-raw-20261130-18132/comparison-again.json
python -m unittest tyres.tools.test_compare_sport_patch_raw_to_processed -v
```

The remaining upstream gap is the nonlinear contact solve: prepared
outer/volume state and imposed plane are captured, but the full volume state,
forces, convergence trajectory and independently computed raw contact scalar
are not. The first eight contact records and the last two are real native
solutions under imposed plane heights, not measured road-tyre force curves.
One case at one pressure/temperature/speed does not validate the other ten
PatchV1 cases or the historical stored lookup.
