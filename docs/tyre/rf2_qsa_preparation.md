# Reusable source coefficient preparation

`tyres/reconstruction/qsa_preparation.py` supplies three source APIs used by
the offline workflow and available to calibration callers:

- `source_anchor_stiffness(model)`: second `RingAndRim` component, mapped by
  reader9a6550 directly to profile+c8.
- `source_plane_coefficients(model, positions, temperature=..., sections=...,
  layers=..., prior_values=None)`: current tread material and geometry stencil.
- `source_bulk_groups(model, positions, temperature=..., sections=...,
  layers=...)`: current material E/nu, density-derived thermal scale and the
  initialized native bulk records in eight dispatch groups. Returns those
  groups plus material intermediates for each profile interval.

The plane stiffness path follows9917e0. At each profile node it uses the first
sector's outer-layer position and its eight native neighbours. Sum the norms
of cross products for pairs(0,1),(1,2),...,(7,0), then(0,2),(2,4),(4,6),(6,0),
skipping pairs with a null neighbour. Each norm sums squared components in
native y,x,z order. The coefficient is
`((sum * 0.08333333333333333) * current_tread_E) / TreadDepth`.
If depth is nonpositive, native code does not write the coefficient. The API
therefore requires an explicit finite prior value and reports `updated=False`;
it never assumes that skipped native storage was zero-initialized. The result
retains all twelve terms and the total for inspection.

Bulk preparation samples density at298.15K and at current carcass temperature.
For each adjacent profile pair it averages each density, current E and current
nu separately. Thermal scale is `pow(mean_reference_density /
mean_current_density, 1/3)`; native zero current mean retains1. Negative ratios
are rejected explicitly by the offline wrapper. Initialized source coordinates
are caller inputs; later deformed coordinates must not replace those reference
coordinates during thermal material initialization.

`qsa_material.native_material_table(rows)` selects the native bulk/tread/ply
axis settings: low scale1, lower fraction-FLT_MAX, high scale1, upper
fraction+FLT_MAX. Thus material tables extrapolate linearly, including250K below
the R1 first row. The general `MaterialTable` API retains its explicitly
clamped defaults for compatibility. Native extrapolation reproduces algorithm
behavior; it does not establish physical validity outside material support.

Evidence: `tyres/output/reconstruction/modmode-runtime/0x1409917e0.c`, assembly
near994430..4447, constructor0b18c0 and reader9a6550. The detailed source-field
mapping is recorded in `references/rf2-reconstruction/qsa-source-coefficients.md`.

Validation on2026-11-22: all69 R1 plane coefficients match the idle-verified
native capture bit-for-bit, both when using captured positions and when using
fully source-generated geometry. Report:
`references/rf2-reconstruction/r1-native-plane-comparison.json`. Reproduce with:

```powershell
python tyres/tools/compare_qsa_plane_snapshot.py tyres/output/reconstruction/r1-native-qsa-plane-20261122/qsa-snapshot.json tyres/cache/tgm/BFGoodrich_g-ForceR1_205-50-R15x7__df045992c91e.tgm --out references/rf2-reconstruction/r1-native-plane-comparison.json
```

Five preparation tests cover the analytical stencil, unchanged-value contract,
native extrapolation versus generic clamp, thermal means/zero density, all69
native values, and250K source bulk preparation. The native comparison validates
coefficient preparation, not a loaded transient trajectory.

`source_link_transition` reads the explicit QSA
`PlyCompressionTensionTransition=(compression,tension)` pair. Reader9a6550
computes its blend as `(-1 / max(1e-99, tension-compression))*compression`,
preserving reciprocal-then-multiply order. The R1 bounds produce
0.8571428571428571, not 0.5. Missing pairs are rejected rather than silently
assigning an unverified constructor default. A source regression also checks
the matching zero-extension tangent on the two transition branches.
