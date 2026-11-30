# R1 default-grid broadphase oracle limit

Date: 2026-11-30. This is an offline audit of the existing same-call native
packet `tyres/output/reconstruction/r1-precontact-terrain-linked-20261130-1932/`
and the separate earlier diagnostic
`tyres/output/reconstruction/r1-native-collision-buckets-diagnostic-20261129/failure.json`.
No new native process was attached. The source query construction is
`tyres/tools/compare_r1_broadphase_chain.py::query_bytes`, translated from
the retained installed ModMode `0x14098f150.asm` at `9907c0..9908bf`.

All 49 captured corrected-grid Y positions are the sentinel `-1e17`; all
49 X/Z positions span `[-0.45, +0.45]` metres. The six **source-predicted**
binary32 row queries have these X intervals (all Z intervals are
`[-0.44999998807907104, +0.44999998807907104]` m):

| Row | Low X (m) | High X (m) |
| ---: | ---: | ---: |
| 0 | -0.44999998807907104 | -0.30000001192092896 |
| 1 | -0.30000001192092896 | -0.15000000596046448 |
| 2 | -0.15000000596046448 | 0 |
| 3 | 0 | 0.15000000596046448 |
| 4 | 0.15000000596046448 | 0.30000001192092896 |
| 5 | 0.30000001192092896 | 0.44999998807907104 |

Both binary32 Y bounds are `-9.999999843067494e16` m in each query.
These are predictions from the captured grid, **not** captured native
`aaac90` query bytes. The earlier, separate native diagnostic recorded six
identity-matched empty `aaac90` result lists. It is not the same invocation
as this grid packet and cannot be joined to it as a numerical parity test.

The grid packet lacks the *updated* segment BVH nodes, both 504-entry maps,
the 504 current `df8` segment records, the six native binary32 queries and
returns, and the six bucket slabs. Consequently it cannot validate native
broadphase traversal or bucket arithmetic offline. This old inference was
superseded by the later same-call packet and source-axis correction: `aaac90`
tests X/Y, so the `-1e17` Y sentinel explains its empty results. See
`r1-broadphase-xy-axis-correction-20261130.md`.

The prepared same-call recorder `capture_r1_broadphase_chain.py` measures
these missing values. If it is run on the same default setup and again sees
six empty rows, that only validates empty-row behavior. Nonempty traversal
and bucket arithmetic require a scenario that actually yields at least one
nonempty `aaac90` row; a force-bearing late-triangle contact is insufficient
evidence that the six-row grid branch is nonempty.
