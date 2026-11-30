# R1 source volume table in the linked gas call

Offline comparison, 2026-11-30. `tyres/tools/compare_r1_source_gas_volume.py`
loads the exact R1 TGM (SHA-256
`df045992c91ef8b4a930b77081d1c87b0a857bf767910ddc573de2ada73655e1`),
its `build_runtime_table.py` output, and the same-invocation ModMode capture at
`tyres/output/reconstruction/r1-native-linked-replay-inputs-20261129`.
The captured executable SHA-256 is
`0a4ef600332836a269c0ccdb2a293f018bc3d9ed3d3e48ac07584edb4e938460`.

The source table is the previously validated **stored LookupV2 to Runtime52**
conversion, not a fresh QSA solve; see `r1-source-runtime52-full-table-parity-20261130.md`.
The comparator checks all 60 × 52 float32 values against the captured
prepared-volume table and all three source axes. The packed table hashes are
identical: `5d67224e44ae3380a66e39876ebee5646e3d008f01aa671c243ec0ba548b3518`.
The source JSON SHA-256 is
`0ab50aa1c61c66a436cf716e47bfbc8e35555f89a59e0151f1bd60a572ed93e5`.

The linked replay replaces the volume table passed to its coefficient
interpolator with that source table while supplying the independently sourced
Cp samples and gas factor. Across **nine coefficient queries in one native
gas invocation**, final volume, temperature, and pressure each match the
native output bitwise (3/3; all numerical errors zero). The result is retained
at `tyres/output/reconstruction/r1-source-gas-volume-comparison-20261130.json`.

The runtime volume-axis boundary policies and Cp extrapolation policy remain
captured. The latter is `(1, -FLT_MAX, 1, FLT_MAX)` at runtime `+0x1288` in
the retained packet (`rf2_linked_replay_schema.py:36`), but a proven
TGM/constructor-to-that-offset writer has not been traced. Constructor
`0x1400b2580` and parser `0x1409a6550` show the same default pattern for
other lookup descriptors; field correspondence to runtime Cp policy would
still be an inference. A decisive next capture would log the source descriptor
and runtime `+0x1288` immediately before/after `0x1409ae430` admission,
including an explicit policy override if the format allows one. Incoming gas
state, contact load, and the already solved LookupV2 grid also remain inputs;
this comparison does not imply a source-only multistep thermal trajectory.
