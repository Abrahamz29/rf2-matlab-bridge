# LookupV2-to-Runtime52 boundary policy

Checked 2026-11-29. Primary local binary evidence is the retained Dedicated
decompilation `tyres/output/reconstruction/0x140093cd0.c`, plus callers
`0x140098170.c` and `0x140098490.c`; Dedicated SHA-256 is
`694a10e444e20a51f10c125c3cdd744c0c68426b1746ba992a013590e6099b66`.
The R1 runtime axis values and four boundary-policy floats are independently
retained in `tyres/output/reconstruction/r1-native-admitted-linked-20261129/manifest.json`
(ModMode SHA-256 `0a4ef600332836a269c0ccdb2a293f018bc3d9ed3d3e48ac07584edb4e938460`,
R1 TGM SHA-256 `df045992c91ef8b4a930b77081d1c87b0a857bf767910ddc573de2ada73655e1`).
This note combines a static algorithm with a captured axis configuration;
it is not a native out-of-grid output comparison.

For an axis with at least two points, the helper chooses the lower interval
index by a binary search using `axis[mid] <= query`. Thus an exact interior
support point selects the interval to its right with fraction zero; the final
support point uses the final interval with fraction one. It first calculates
`f=(query-x[i])*inverse_spacing[i]` as double. Each axis carries four stored
float32 policy values, converted to double for the boundary arithmetic:

- If `f<0`, return `max(low_min, low_scale*f)`.
- If `0<=f<=1`, return `f`.
- If `f>1`, return `min(high_max, 1+high_scale*(f-1))`.

A singleton axis returns signed index `-1` and fraction zero; the callers
replace its negative index and stride with zero, repeating the sole row across
the nominal eight corners. The runtime52 caller then forms corner weights in
pressure/temperature/rotation order and accumulates 52 float32 values. The
four volume coefficients at header positions 8..11 use the same corner
selection but double weights and double accumulation of float32 source values.
`lookup_runtime.Axis`, `corners`, `interpolate_runtime52`, and
`interpolate_coefficients` reproduce these bounded arithmetic rules.

The captured R1 runtime axes use `(low_scale,low_min,high_scale,high_max) =
(1,0,1,1)` on **all three** coordinates. This particular prepared runtime
therefore clamps queries below or above its stored pressure, temperature or
rotation-squared support. The source TGM axis values are 0, 145000, 210000,
275000, 350000 Pa; 273.15, 348.15, 423.15 K; and 0, 20400, 43066.7,
68000 rad²/s². For example, `(-1000 Pa, 500 K, 100000 rad²/s²)` reduces to
the corner at indices `(0,2,3)`, flattened row 11, with weight one.
The three targeted tests in `tyres/tools/test_lookup_boundary_contract.py`
also check mixed clamped/interior corner selection and a separately supplied
nonclamping policy with negative weights.

`lookup_query.py` rejects out-of-grid requests by default. The query CLI can
opt in with `--boundary-policy r1-native-clamp-20261129`; that path checks the
exact R1 TGM SHA-256 and all three axis arrays, applies the captured controls
and includes their EXE/TGM identity in its output. It rejects a different
source hash or grid. It does not compare the resulting out-of-grid values to
a native output: the flag is an explicit source-bound inference from the
observed runtime policy, not a new dynamic parity result. A general query for
another executable/tyre still needs its own source-identified controls.
