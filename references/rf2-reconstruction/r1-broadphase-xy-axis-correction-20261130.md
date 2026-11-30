# R1 broadphase axis correction

Checked 2026-11-30 against the retained installed-build analysis PE
`tyres/output/reconstruction/modmode-runtime/modmode.analysis.pe` (SHA-256
`f691415989272ff52276cfda631dd4cb81d723d6a6d6c3abac9768f8c95f55fa`)
and the same-call stock R1 native packet at
`tyres/output/reconstruction/r1-broadphase-chain-20261130-2236/`. The packet
manifest and source identity are recorded in
`r1-samecall-broadphase-recorder-20261130.md`. No new native process was
attached for this correction.

The earlier translation treated `aaac90` as an X/Z AABB query. Direct
disassembly of `0x140aaac90..0x140aaad52` shows X/Y instead:

| Native address | Comparison | Effect |
| --- | --- | --- |
| `140aaacb3..140aaacbc` | query `+0x0c` vs node `+0x00` | reject if max X is below node min X |
| `140aaacbe..140aaacc8` | query `+0x10` vs node `+0x04` | reject if max Y is below node min Y |
| `140aaacca..140aaacd3` | query `+0x00` vs node `+0x0c` | reject if min X is above node max X |
| `140aaacd5..140aaacdf` | query `+0x04` vs node `+0x10` | reject if min Y is above node max Y |

The saved root AABB is X `[-0.08105815201997757,
0.08105816692113876]`, Y `[-0.010572019964456558,
0.5862094759941101]` metres. Every captured row query has maximum Y
`-9.999999843067494e16` metres. The native root therefore rejects all six
rows at the second comparison. The former X/Z translation falsely descended
to 229 and 301 segment IDs in rows 2 and 3.

`runtime_segment_broadphase.py` now tests X/Y, and both
`runtime_grid_row_broadphase.py` and `compare_r1_broadphase_chain.py` pass the
binary32 Y interval to it. Replaying the immutable packet returns
`{"status":"exact","nonempty_rows":0}`: all six six-float query boxes and
all six ordered empty result lists match the native capture. The empty
bucket rows also agree when conditioned on the native returned IDs.
Fifteen targeted tests pass, including an explicit node with X/Y overlap
and disjoint Z; the Z interval must not reject it.

This establishes the native axis choice and exact empty-row behavior for
this R1 invocation. It does not validate traversal order below the root,
nonempty segment emission, bucket arithmetic with candidates, grid-cell
contact admission or a complete force trajectory. The next discriminating
native measurement needs at least one corrected terrain-grid row whose Y
interval overlaps the tyre BVH and yields a nonempty `aaac90` return, with
the same bounded query/tree/bucket capture.
