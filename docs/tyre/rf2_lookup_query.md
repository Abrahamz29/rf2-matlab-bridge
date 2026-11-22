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

Out-of-grid inputs are deliberately rejected: the interpolation primitive
supports native extrapolation parameters, but this command has not established
their configuration in the actual target. Interpolated directions are not
silently normalized. A query result is not evidence of native runtime equality.
The MATLAB bridge preserves the query object unchanged; see
`rf2_reconstruction_matlab.md`.

Verification covers an analytically affine unequal-axis grid, exact upper
boundaries, singleton axes, row ordering, immutable inputs, and precision/range
guards. A real R1 query confirms the expected grid-row mapping, independently
of any force-model validation.
