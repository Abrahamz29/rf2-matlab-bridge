# Nine thermal material regions

`tyres/reconstruction/thermal_material_regions.py` translates the scalar
descriptor branch of retained Dedicated `0x1404f2cb0.c`. Its output is a
partial reconstruction, not a validated native descriptor or thermal solver.
The source identity is recorded in
`references/rf2-reconstruction/thermal_initialization_sources.json`.

Two coordinate arrays are mandatory: native node offsets +0/+8 provide the
integration measure; +e8/+f0 provide the other stored arc width. Their physical
relationship is deliberately not guessed. The caller also supplies per-node
thickness, tread depth, bulk/tread MaterialTable objects and three conductivity
multipliers. MaterialTable interpolation defaults clamp; those defaults are
an explicit caller choice and are not a recovered native constructor policy.

The native crossing helpers already translated in `runtime_table.py` identify
the two fractional boundaries. Alternatively independently established
crossings may be supplied. The nine regions are left sidewall, seven equal
arc-width tread regions, and right sidewall. Both coordinate arrays use the
same fractional crossing indices, but their arc widths differ. Integration
walks the +0/+8 arc sequentially, with each region divided into two halves.
Every segment/half-region intersection is sampled at its midpoint; the first
half's endpoint is the recorded center. This is the same center algorithm as
runtime52, but the center alone cannot substitute for material integration.

All bulk/tread tables are evaluated at exactly **298.15 K**, before spatial
interpolation. Node scalar vectors contain 17 fields, mapped to descriptor
byte offsets 0x10 through 0x90:

| Offsets | Quantity |
|---|---|
| 0x10 | total thickness minus tread depth |
| 0x18..0x40 | six bulk material properties, source order |
| 0x48..0x58 | bulk property 5 times each node conductivity multiplier |
| 0x60 | tread depth |
| 0x68..0x90 | six tread material properties, source order |
| 0x98 | region width from +e8/+f0 coordinates |
| 0xa0 | region width from +0/+8 coordinates |

For each subsegment, interpolate the endpoint scalar vectors, multiply by its
arc length, and add to the running integrals. Divide the final integrals by
the region's +0/+8 width. Conductivity products are formed at endpoints before
interpolation; interpolating conductivity and multiplier independently would
produce a different equation. Each contribution records midpoint fraction,
segment index, half index, arc length, values and running sums.

Three analytic tests cover constant fields, distinct arc coordinate widths,
shared runtime52 centers, a spatially linear temperature-interpolated field
crossing unequal segment boundaries, and rejected degenerate geometry.
Run `python -B -m unittest discover -s tyres/tools -p test_thermal_material_regions.py`.

Limitations: optional float32 response-array averaging at descriptor+0xa8 is
not implemented. Loop-unrolled native width summations are expressed as
ordered scalar loops; last-bit equality is not claimed. The final endpoint
allows a relative 1e-12 positive floating-point remainder, matching the native
loop's final-node stopping behavior within this admitted domain. This tolerance
is our input-domain guard, not a recovered native comparison. Degenerate
segments and absent crossings are rejected rather than reproducing native
fallback behavior. Native descriptor comparison remains outstanding. Capacity,
conductance, wear and thermal evolution are outside this module.
