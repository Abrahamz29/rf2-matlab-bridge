# Sport225 step 538: historical rotations isolate the bulk gap

Captured 2026-11-30 from one native ModMode automated test ID 5, PID 51324, exact executable SHA-256 `0a4ef600332836a269c0ccdb2a293f018bc3d9ed3d3e48ac07584edb4e938460`, exact one-point TGM SHA-256 `eb5aebde5123541c0ff8765c2eb70e45a39962e6d4732af2f6d22fbf596e7506`. The ignored raw directory is `tyres/output/reconstruction/sport225-step538-bulk-20261130-51324/`, manifest SHA-256 `f1c41e689b9ab79bb782253c8d427d960c8adfaee57f53a81e501fa9af712748`. The exact-source comparison is `comparison-source-cells.json`, SHA-256 `687bf1c8bfd1a29473de0dea72cdac41b40fb0f06de1b4c10d3d25037255a36b`.

The read-only recorder selected the **same** `FUN_1400ba210` call at solver step 538 and saved the pre-bulk and post-bulk 11,956-node state, all 5,856 prepared `0xbf8`-byte cell records, and the eight group pointer lists. Its 15 packets total 22,199,488 bytes; cell pointers cover the vector exactly once in color counts `(1464,1464,0,0,1464,1464,0,0)`. All 11,956 nodes changed force during this bulk call; positions and velocities stayed fixed. See `sport225-step538-bulk-capture-protocol-20261130.md` for the bounds and gates.

| Replay or field | Bitwise agreement | Maximum vector error |
| --- | ---: | ---: |
| Source `hex_force_step`, seeded with native pre-bulk forces **and all native prepared cell records**, versus native post-bulk | **35,868/35,868 force components** | 0 N |
| Source `hex_force_step`, seeded with native pre-bulk forces and **TGM-built cells, substituting only native historical rotations**, versus native post-bulk | **35,868/35,868 force components** | 0 N |
| TGM-built versus native cell reference positions | **140,544/140,544 doubles** | 0 |
| TGM-built versus native thermal scales | **5,856/5,856 doubles** | 0 |
| TGM-built versus native tetra gradients | **702,720/702,720 doubles** | 0 |
| TGM-built versus native Lamé scales | **58,560/58,560 each** for lambda and mu | 0 |
| TGM-built versus native geometry maps | **702,720/702,720 doubles** | 0 |
| TGM-initial versus native retained rotation matrices | **0/527,040 doubles** | Maximum absolute component difference `0.06885508941580624` |

The previous 19.43 N late-step bulk residual was caused by supplying **initial** cell rotations where native step 538 uses retained historical rotations. All other prepared cell fields and the bulk force arithmetic match at this boundary. This is now a discriminating same-call result, not an attribution from a downstream force difference alone. The first native rotation component is `0.9994393861506501` versus source-initial `1.0`.

Reproduce the offline comparison with a new output path:

```powershell
python tyres/tools/compare_sport_step538_bulk_history.py tyres/output/reconstruction/sport225-step538-bulk-20261130-51324 --tgm tyres/scenarios/qsa_matrix_validation/sport225_onepoint_legacy.tgm --out tyres/output/reconstruction/sport225-step538-bulk-20261130-51324/comparison-repeat.json
```

This verifies the bulk calculation for **one late-step state** when the historical rotations and pre-bulk force vector are supplied. It does not yet generate those rotations from the counter-512 state, independently reproduce all 538 prior steps, or prove final Patch convergence and lookup output. The next native boundary is the counter-512 rotation refresh (`FUN_140998610`) and its incoming current geometry; a separate pre-bulk initial-force replay can then close the remaining independent force-assembly input.
