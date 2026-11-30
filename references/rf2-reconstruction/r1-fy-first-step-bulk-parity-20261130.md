# R1 first-Fy bulk preparation and force boundary

Measured 2026-11-30 in a newly checked virgin R1 tTool instance. The bounded
capture is retained locally under ignored
`tyres/output/reconstruction/r1-native-fy-bulk-seed-20261130/`. The ModMode
EXE SHA-256 is
`0a4ef600332836a269c0ccdb2a293f018bc3d9ed3d3e48ac07584edb4e938460`;
the R1 TGM SHA-256 is
`df045992c91ef8b4a930b77081d1c87b0a857bf767910ddc573de2ada73655e1`.
The capture `manifest.json` SHA-256 is
`9fef65789a21b62e894e5464d3bbab440ca4ea7d0ba601bcde2495cff38ccda2`;
`observation.json` is
`98afa2b678134a4b47b6a811be1006805be8d9281812ddfcd35ab6c6e2b1244c`.
The raw entry/post-bulk/final packet SHA-256 values are, respectively,
`15c699164a89198c6ed708109f44b9bbf6084a0400b62a50b155aceb1967c23e`,
`8cccfa36320c6ade0849288627fa86b9a781886cd4ac9ce4f4566b9b8b18dfc9`,
and `2e36ebf9471c1e033537b1810e6adbd78f36dc000dccd1c6ca5d69338ff93c72`.

The retained ModMode `0x1400b82e0` first calls bulk dispatcher `0x1400ba210`,
which refreshes cell rotations through `0x140998610` and accumulates bulk
forces through `0x140998380`. The recorder stopped at force entry, after that
bulk dispatcher and after final assembly in the same first Fy step. Its
decoder checked exact source/geometry/idle state, phase order and thread,
all three packet hashes, cell addresses and state-pointer topology. Run
Automated was switched off after the capture. The final native force vector
equals the independent virgin R1 `after1` capture in all **86,940/86,940**
float64 components.

The reusable offline comparator `tyres/tools/compare_native_fy_bulk_seed.py`
rebuilds all cells from the exact TGM and the native force-entry positions.
It compares the 15 selected native cells' 24 reference coordinates, thermal
scale and ten 35-double tetra records, before and after the first rotation
refresh. The eight state pointers in each cell are checked as ordered node
indices. This covers **5,625/5,625 bitwise equal float64 words at entry**
and **5,625/5,625 after bulk**. Thus no mismatching byte offset exists in
these selected cells. Their locations are recorded in the
`r1-fy-first-step-bulk-capture-design.md` note.

Using the same native force-entry state and controls, the source-rebuilt full
bulk assembly differs from native post-bulk force by at most
`6.549826576191286e-14 N` (RMS `1.0518442147120121e-15 N`,
86,821/86,940 components bitwise equal). After links, pressure, anchors,
plane and feedback, the largest force difference is
`2.3592242825998255e-8 N` (RMS `5.879714195947848e-10 N`). The native
cross-run final-force equality and the post-bulk bound place the observed
first-step maximum downstream of bulk accumulation. The residual is
consistent with the separately investigated anchor/angle rounding; this
capture alone does not identify its exact instruction.

Reproduction from the retained local packets:

```powershell
python tyres/tools/compare_native_fy_bulk_seed.py tyres/output/reconstruction/r1-native-fy-bulk-seed-20261130 tyres/cache/tgm/BFGoodrich_g-ForceR1_205-50-R15x7__df045992c91e.tgm --virgin tyres/output/reconstruction/r1-native-fy-divergence-virgin-20261130 --out tyres/output/reconstruction/r1-native-fy-bulk-seed-20261130/comparison-bulk-seed-again.json
```

The actual compared JSON `comparison-bulk-seed-repeat.json` has SHA-256
`f4ca5b9afed5cdb558fff359b67a9f3ebfe632d216a2eebd9a718f125b28418b`.
The CLI requires a fresh output path. Two byte-comparison unit tests, the
real packet comparison and Python syntax passed.

Only **15 of 14,280** native prepared cells were captured. All other offline
cells were source-rebuilt, not checked against native cell bytes. The
post-bulk force comparison uses captured native dynamic state and profile
controls. This is a first-step boundary comparison, not an independently
generated equilibrium, completed 6×6 matrix or physical tyre-force test.
