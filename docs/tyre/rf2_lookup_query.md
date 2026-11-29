# Inspectable lookup query

The reconstructed chain is now executable through geometry-based sample
selection, stored-record conversion, runtime52 interpolation and coefficient
interpolation. It does not yet calculate a complete tyre force or temperature
step. Source evidence is the Dedicated executable and function records indexed
in `references/rf2-reconstruction/dedicated-evidence-index.json`; numerical
primitives are described in `rf2_lookup_reader_runtime.md`.

From the repository root:

```powershell
python tyres/tools/build_runtime_table.py tyres/cache/tgm/BFGoodrich_g-ForceR1_205-50-R15x7__df045992c91e.tgm --out tyres/output/reconstruction/r1-runtime52.json
python tyres/tools/query_runtime_table.py tyres/output/reconstruction/r1-runtime52.json --query 210000 348.15 0 --out tyres/output/reconstruction/r1-runtime52-query.json
python -m unittest discover -s tyres/tools -p test_lookup_query.py
```

The three query values are gauge pressure in Pa, carcass temperature in K and
squared angular velocity in rad²/s². The output retains the input table and
metadata, adds its SHA-256 and records under `query`:

1. The lower interval indices and fractions, in pressure/temperature/rotation order.
2. Eight zero-based row indices, double weights and float32 weights.
3. The 52 interpolated float32 fields, separated into 24 header fields and seven
   four-component node samples.
4. The four separately interpolated coefficients using double weights, and
   their cubic value at zero. This coefficient path is not obtained by slicing
   the already-rounded 52-field result.

`--contact-load-n 3725` additionally evaluates the volume cubic at the summed
contact-normal load in newtons. This variable is established by the native
generation path in `rf2_qsa_volume_pipeline.md`. For R1 at the grid point above,
the float32-derived volume law gives0.024570723995566368m³ at zero and
0.02447922681284446m³ at3725N. These are reconstructed polynomial outputs, not
measured live volumes or evidence of validity over an arbitrary load range.

For R1 at (210000,348.15,0), row28 has weight1 and all other corners weight0.
For an interior query, pressure is slowest and rotation fastest in flattened
index `(p * temperature_count + t) * rotation_count + r`.

Out-of-grid inputs are rejected by default. For the exact R1 TGM and axis grid,
`--boundary-policy r1-native-clamp-20261129` explicitly applies the three
captured native runtime controls `(1,0,1,1)`, which clamp each coordinate to
its support. The command checks the R1 source hash and axis arrays before
using that option. [Boundary evidence](../../references/rf2-reconstruction/lookup-runtime-boundary-policy.md)
describes the rule and its limit: no native out-of-grid result was compared.
Interpolated directions are not
silently normalized. A query result is not evidence of native runtime equality.
The MATLAB bridge preserves the query object unchanged; see
`rf2_reconstruction_matlab.md`.

Verification covers an analytically affine unequal-axis grid, exact upper
boundaries, singleton axes, row ordering, immutable inputs, and precision/range
guards. A real R1 query confirms the expected grid-row mapping, independently
of any force-model validation.

## Native runtime comparison,2026-11-22

A controlled tTool step now provides an independent52-value comparison.
Pressure212957.2967043639Pa, temperature348.15000000000003K and squared
angular velocity5129.344085596847rad²/s² were reconstructed from the captured
pre-step dynamic state. All52 interpolated values match the stored post-step
native output exactly. This query mixes pressure and rotation intervals; its
temperature lies at a grid boundary to numerical precision, so it does not
validate an arbitrary interior temperature or extrapolation.

The table was rebuilt from the R1 TGM with the current native multiplication
by1/7 in sample selection, then compared again with the same exact result.
All row indices, float64/float32 weights, inputs and artifacts are recorded in
`references/rf2-reconstruction/r1-native-runtime52-current-source-20261122.json`.
The separate double-volume-coefficient path and whole force model remain
unvalidated by this comparison.

A second controlled experiment decreased the UI temperature from75 to74.9C.
The first step matched52/52 values at348.05K with pressure on a grid boundary.
The following step used212566.56373144616Pa,348.05K and
5096.583990581236rad²/s²: all three coordinates were strictly inside their
intervals, all eight float32 corner weights were positive, and all52 outputs
again matched exactly. See
`references/rf2-reconstruction/r1-native-runtime52-all-eight-corners-20261122.json`.
This covers an interior temperature close to the upper support point; it does
not establish exhaustive coverage of the grid, extrapolation, or a newly
generated structural lookup. Both before/after captures were idle, source-hash
checked snapshots; the UI issued exactly one realtime timestep between them.

```powershell
python tyres/tools/compare_native_runtime_lookup.py tyres/output/reconstruction/r1-runtime52-native-sevenths.json tyres/output/reconstruction/r1-native-material-before-20261122/qsa-snapshot.json tyres/output/reconstruction/r1-native-material-after-20261122/qsa-snapshot.json --out tyres/output/reconstruction/runtime52-comparison-review.json
```
