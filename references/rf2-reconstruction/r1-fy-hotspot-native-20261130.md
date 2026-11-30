# R1 first-Fy bulk hotspot capture (2026-11-30)

The opt-in recorder in `tyres/tools/capture_rf2_fy_bulk_hotspots.py` captured
the first Fy force call in a fresh, exact-source tTool process (PID 30060).
Source ModMode SHA-256 is
`0a4ef600332836a269c0ccdb2a293f018bc3d9ed3d3e48ac07584edb4e938460`;
R1 TGM SHA-256 is
`df045992c91ef8b4a930b77081d1c87b0a857bf767910ddc573de2ada73655e1`.
The local raw capture is `tyres/output/reconstruction/r1-fy-bulk-hotspots-20261130-30060/`;
manifest SHA-256 is
`0cd772d69ab0834f56e1c0f1ef4830a07dcc6d751ce6a3ac8d767b287e744b56`.
The automated UI run was stopped after all three bounded packets were captured.

The independent source comparator checked all 88 tetrahedral hex cells adjacent
to the 44 nodes with the previously observed microscopic force residual.
**Before correcting the polar-normal accumulation order**, both force entry
and post-bulk had **32,917/33,000** bitwise-matching non-pointer float64 cell
words. The other 83 words lay in nine-double rotation fields of 16 cells,
with largest absolute difference `1.1102230246251565e-16`. Reference
positions, thermal scale, gradients, Lamé coefficients and geometry maps
matched exactly.

The pre-fix force comparison had **86,821/86,940** exact post-bulk force
components (maximum vector residual `6.549826576191286e-14 N`) and
**86,831/86,940** exact final components (maximum `6.45993358218113e-14 N`).
Native final forces match the independent virgin capture **86,940/86,940**,
which confirms repeatability for the selected first step. The report is
`tyres/output/reconstruction/r1-fy-bulk-hotspots-20261130-30060/comparison.json`.

Ghidra ASM at `0x1400b5ed0` showed that the first norm adds squares in
index order 0..8, while the source had begun with index 8. After correcting
that order in `tyres/reconstruction/qsa_bulk.py`, a fresh comparison of these
same hashed native packets gives **33,000/33,000** cell words at both phases
and **86,940/86,940** force components both after bulk and at force exit,
bitwise. The corrected report is
`tyres/output/reconstruction/r1-fy-bulk-hotspots-20261130-30060/comparison-norm-order-repeat.json`.
See `r1-fy-first-step-bulk-norm-order-20261130.md` for the code-level proof.
This remains a one-step software-parity result, not a measured tyre-force
error or a completed QSA matrix.
