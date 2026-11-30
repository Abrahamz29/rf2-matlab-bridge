# R1 source-derived Runtime52: full prepared table

Offline comparison, 2026-11-30. The retained linked R1 capture at
`tyres/output/reconstruction/r1-native-admitted-linked-20261129/manifest.json`
(SHA-256 `8b01179ca1f27b5fa7e5b2f30e350dcb8b72f7ef51e44b6f1e6065e390a7baff`)
contains the native prepared runtime table under
`replay_inputs.decoded.gas_enter.volume.table` and again under
`gas_leave.volume.table`. The captured executable SHA-256 is
`0a4ef600332836a269c0ccdb2a293f018bc3d9ed3d3e48ac07584edb4e938460`;
the R1 TGM SHA-256 is
`df045992c91ef8b4a930b77081d1c87b0a857bf767910ddc573de2ada73655e1`.

The source-derived table from `build_runtime_table.py`, saved as
`tyres/output/reconstruction/r1-runtime-table-source-overlay-20261130.json`
(SHA-256 `0ab50aa1c61c66a436cf716e47bfbc8e35555f89a59e0151f1bd60a572ed93e5`),
has **60 records × 52 float32 values = 3,120/3,120 exact native values** at
both captured gas boundaries. Each table has seven profile nodes, 60 conditions,
and a 208-byte stride. Packing each float32 in row order gives the same SHA-256
for native enter, native leave and source:
`5d67224e44ae3380a66e39876ebee5646e3d008f01aa671c243ec0ba548b3518`.
The native snapshot records the same table hash. The captured pressure,
temperature and rotation axis inverse spacings also agree with reciprocals
formed from the source axis values, bit for bit.

This establishes the **stored LookupV2 → prepared Runtime52 table conversion**
for this R1 TGM over the complete grid, strengthening the earlier single-query
and force-phase substitution checks. It does not independently solve the TGM's
LookupV2 records from QSA, establish the general constructor defaults for other
tyres, or generate a runtime force trajectory. The source table is a conversion
of the existing TGM lookup. The captured native allocation lacks a proven end
pointer; its 60-row size comes from the bounded axes and stride and the capture
was revalidated rather than atomic, as its manifest states.

Reproduce by rebuilding the source table with the command in
`r1-source-runtime52-force-overlay-20261130.md`, then compare the float32-packed
rows at the two manifest paths above with the rebuilt JSON `table`; check the
TGM/executable identity and three SHA-256 values before interpreting equality.
The focused regression runs this rebuild and comparison from the retained
fixture: `python -B tyres/tools/test_runtime_table.py RuntimeTableTests.test_full_r1_prepared_table_matches_retained_native -v`.
