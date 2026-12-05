# R1 source initialization v2

Stand: 2026-12-05. Local primary evidence: `0x1409ae430.c`, `0x1409a6550.c`, `0x1400b2580.c` in `tyres/output/reconstruction/modmode-runtime/`, retained `0x1407dc350.c` for default RGBA, and the pinned R1 TGM. Numeric-control and descriptor findings are detailed in `r1-last-five-initial-controls-20261205.md`, `r1-static-material-descriptor-inventory-20261205.md`, and `r1-source-patch-material-tables-20261205.md`.

`tyres/tools/runtime_r1_engine_v2.py` composes verified one-time source values into the existing initial fixture: five Float64 runtime control lanes (`0x9a8`, `0x9b0`, `0x11c0`, `0x11c8`, `0x11d0`), seven material PatchV1 D tables of 1716 Float32 each, 28 consumed bytes of the explicitly declared flat-ground descriptor, and the four-byte initialized default RGBA. The subsequent runtime step uses the existing source collision, force, heat, gas, wear and ring calculations. Native per-step outputs are comparison-only. The initial adapter still supplies other material-record bytes, unconsumed terrain descriptor bytes, material 1, five administrative pointer lanes (`0x708`, `0xd70`, `0xdd8`, `0xde0`, `0x1248`), other address identities, and the administrative rotation phase. These retained values are declared fixture boundaries; no general TGM-only constructor parity is claimed.

The new post-validation comparator `tyres/tools/compare_r1_engine_v2_native16.py` records SHA-256 of all 104 local Python source modules it loads and compares force, torque, full physical contact pool, active contacts, cache payload/permutation/count, both thermal sides, four gas scalars and ring state. Reports in `tyres/output/reconstruction/`:

| Native capture | Operating point | Physically exact steps |
| --- | --- | ---: |
| `r1-linked-runtime16-20261205-run2` | 50 mm, 20 m/s, 50% slip | 16/16 |
| `r1-heldout04-native16-20261205-run1` | 40 mm, 20 m/s, 0% slip | 16/16 |
| `r1-heldout045-slip25-native16-20261205-run1` | 45 mm, 20 m/s, 25% slip | 16/16 |

Report filenames: `r1-engine-v2-source-init-vs-native50-20261205.json`, `r1-engine-v2-source-init-vs-native04-20261205.json`, and `r1-engine-v2-source-init-vs-native045-20261205.json`. The comparator uses the observed native hub pose as an external prescribed boundary in each step. This version was assembled after the three native captures, so these are regressions, not additional prospective heldout successes. The earlier prospective 25% version is preserved separately in `r1-heldout045-slip25-frozen-v2-sources-20261205.zip` with SHA-256 `2433be0271be3226c92f5f883d7a94e505dc5038984fd7bd4413ff0aa74b3f7f`.
