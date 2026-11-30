# Stock R1 initial BVH: source-only builder versus same-load native return

Compared 2026-11-30. Native oracle:
`tyres/output/reconstruction/r1-initial-bvh-20261130-55164/`, produced by the
bounded `aabd70` entry/return recorder during one stock-R1 TGM reload. Entry
packet SHA-256 `a4bfb0ca50902228d0e7b520e13e800e83fac2516e71b3e9b572cb9025f0ed2a`;
return packet SHA-256 `4ad35abca29b46c6bfa46d658282df81aff857d1606bcdcf62417cb427f59db0`.
The source TGM and executable identities are in that capture's manifest and
`initial-bvh-same-load-recorder-20261130.md`. Raw packets are ignored local
artifacts; the exact comparison report is `final-comparison.json` beside them.

Primary static source: retained ModMode analysis PE SHA-256
`f691415989272ff52276cfda631dd4cb81d723d6a6d6c3abac9768f8c95f55fa`.
`aac070..aac173` casts six endpoint bounds to float32, then forms float32
centers. `aa78b0` tries X/Y/Z median partitions and chooses the smallest
float32 sum of two bounding-volume products, with strict-less replacement.
`aa7fd0` dispatches to the three comparator-specific `nth_element` helpers;
the `0e0590` variant partitions ranges larger than 32 and insertion-sorts
the remainder. The [Microsoft STL source](../microsoft-stl-nth-element-source.md)
helped map the median-of-three, ninther and three-way partition; the actual
ModMode disassembly determined the helper threshold and call sites.

[`runtime_initial_bvh.py`](../../tyres/reconstruction/runtime_initial_bvh.py)
builds records, scores and recursive nodes from **only the 504 captured initial
48-byte segments**. It does not substitute any native node or permutation.
The first full-sort candidate reproduced 237/504 reordered segments and
378/495 leaf-count/tail pairs. Replacing full sorting with the compiled
`nth_element` route reproduced all 504 reordered segments, all 504 entries in
both inverse maps and all 495 node topology words. The remaining 23 node
words were signed zeros. The source temp-record `MINSD/MAXSD` and node
`MINSS/MAXSS` select their second operand on equal values, including `+0/-0`.
Preserving this tie behavior gives full **bytewise parity** for this packet:

| Output | Exact | Total |
| --- | ---: | ---: |
| 32-bit node words | 3,960 | 3,960 |
| 48-byte reordered segments | 504 | 504 |
| `source -> slot` uint16 map | 504 | 504 |
| `slot -> source` uint16 map | 504 | 504 |

Two targeted tests pass, including the exact native packet and signed-zero
invariants. Python syntax passes. Reproduce:

```powershell
python -m unittest tyres.reconstruction.test_runtime_initial_bvh -v
python tyres/tools/compare_initial_segment_bvh.py tyres/output/reconstruction/r1-initial-bvh-20261130-55164 --out <fresh-report.json>
```

This closes the **prepared-initial-segments to BVH** boundary for one stock R1
load. A separate source-TGM replay now generates the 504 initial segments
bitwise; see `r1-initial-segments-source-parity-20261130.md`. The builder
comparison above deliberately starts at the native packet so that its partition
algorithm is tested independently. The first updated collision step, other
tyres and unusual degeneracies remain separate checks.
