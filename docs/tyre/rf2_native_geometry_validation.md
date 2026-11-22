# Native R1 geometry comparison, 2026-11-22

The idle tTool process was observed with Run Physics off and unchanged elapsed
time162.5. `capture_rf2_qsa_snapshot.py` followed the statically identified UI
object path, verified the executable hash and all69 source Geometry triples,
then read only scoped QSA fields. No target function was called, no memory was
modified and the process was not suspended. This is not an atomic snapshot. A repeated capture additionally verified all three
idle controls before and after reading: Run Physics, Run Automated and the
independent QSA iterations-per-frame setting. All were zero.

The captured source is R1 SHA256
`df045992c91ef8b4a930b77081d1c87b0a857bf767910ddc573de2ada73655e1`.
The executable hash and exact inputs/output hashes are recorded in
`references/rf2-reconstruction/r1-native-geometry-comparison.json`.
The UI pointer derivation is recorded in `ttool-live-object-path.md` under the
same reference directory. Process IDs and ASLR addresses are ephemeral.

| Compared quantity | Result |
|---|---|
| Inner profile | All138 binary64 coordinates exactly equal |
| Spatial positions | 86,204 of86,940 binary64 coordinates equal |
| Largest position discrepancy | 5.551115123125783e-17m |
| Native maximum absolute velocity | 0m/s |
| Native summed nodal mass | 8.409968908207658kg |
| Native stored TotalMass | 8.409968908207121kg |

This validates the reconstruction of the inner contour, override handling and
section/layer/profile position layout for this particular loaded initial state.
Masses in this comparison are still native inputs, not independently generated
masses. Tiny position differences are consistent with separate trigonometric
implementations; their exact cause has not been established.

The native force state is **not converged** under the reconstructed full-state
completion metric: combined error25.87882098466452N against a
0.01640996890820712N threshold. The2.51815% convergence score is not elapsed
simulation progress. Thus this capture provides no equilibrium-validation claim.

Recompute the comparison without accessing the running process:

```powershell
python tyres/tools/compare_qsa_geometry_snapshot.py tyres/output/reconstruction/r1-native-qsa-idleverified-20261122/qsa-snapshot.json tyres/output/reconstruction/r1-prepared-structure.json --out tyres/output/reconstruction/r1-native-geometry-comparison.json
```

The comparison checks source hashes and complete vector lengths before comparing
values, and refuses to overwrite input artifacts. Captures remain local and
ignored; only their bounded summary and provenance are versioned.

## Selected bulk initialization parameters

The extended, idle-flag-verified capture includes cells0,34 and14246, each with
ten tetrahedral records. Reconstructing their parameters from the captured
positions, explicit TGM material rows at298.15K and captured thermal scale gives:

- All270 rotation entries,60 scaled Lamé entries and360 geometry-map entries
  are binary64-identical.
- 294 of360 gradient entries are binary64-identical; maximum absolute error is
  5.421010862427522e-20, below2.811e-16 of the respective group's peak magnitude.

The comparison report is `references/rf2-reconstruction/r1-native-bulk-comparison.json`.
This isolates initializer arithmetic; native node positions and thermal scale
are inputs, and only three cells are covered. It does not establish full force
or equilibrium parity. Reproduce with `compare_qsa_bulk_snapshot.py`, passing
the idle-verified snapshot, original R1 TGM and a distinct `--out` path.
