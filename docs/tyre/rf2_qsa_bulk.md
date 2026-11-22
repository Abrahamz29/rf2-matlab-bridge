# Native tetrahedral bulk initialization and forces

`tyres/reconstruction/qsa_bulk.py` reconstructs the regular ModMode bulk path
and, with an explicit hardware primitive, its inverted-tetrahedron repair.
It supplies reference primitives, not a complete QSA solver.

## Sequence and record

`initialize_hex` follows `998710`: ten tetrahedra receive half the supplied
Young's modulus, unchanged Poisson ratio and the supplied thermal scale.
The fixed topology exported at `1412f4810` is:

```
0142 1237 1274 1475 2467 3567 0546 0356 0362 1035
```

`initialize_tetra` follows `999fd0`. Assembly99a18d..228 establishes the centroid
sum grouping `p3 + (p2 + (p1 + p0))`, then multiplication by0.25. The plain
decompiled reverse-order expression loses these parentheses. Centered coordinates are multiplied by thermal scale.
`geometry_map` follows `99a5f0`, solving the four-by-seven augmented system:
the first four columns are rows of X, Y, Z and ones, while the last three
columns are the first three identity columns. Partial pivoting, active-tail
swaps, reciprocal scaling and above-then-below elimination are retained.

The 35-double record consists of rotation[9], face gradients[12], scaled
lambda, scaled mu and geometry map[12] (the latter at record+b8..110).
Gradients retain the expanded six-product expressions. Lamé coefficients are
multiplied by `-1 / (signed_triple_product * 6)`. There is no absolute volume:
incorrect cell ordering can reverse mass and restoring-force signs.

`hex_mass_contributions` follows `998100`: each signed triple product times
`0.020833333333333332` contributes volume to each of its four nodes; that
volume times reference density contributes mass. Existing values are added
in the fixed tetra-table order.

`update_hex_rotations` follows optional `998610`, called by `0ba210` before
force evaluation when its refresh flag is set. `9993b0` builds the current
deformation map. For positive determinant, `0b5ed0` obtains its rotation by
scaled Newton iteration using `0b97e0` inverse transpose. Scaling is the
fourth root of the ratio of squared Frobenius norms; assembly contains SQRTSD
followed by SQRTPD. Native termination is
`abs(norm_squared - 3) <= 1.430511474609375e-6`.

`hex_force_step` follows `998380`: remove reference centroids in the native
vertex1/vertex0/vertex2/vertex3 order and apply thermal scale. Each call to
`tetra_force_step` (`998880`) removes the current centroid, transforms by
R-transpose, subtracts reference coordinates, evaluates `linear_tetra_forces`
(`998e90`), rotates the forces by R and adds them to existing forces. The
linear primitive contracts face gradients with displacement and applies the
lambda/mu isotropic stress formula. Trace and coordinate-specific arithmetic
ordering are preserved, with no generic finite-element library substitution.

## Limits

Nonpositive deformation determinant invokes native `999720`: hardware
approximate RSQRTSS normalizes four face normals, the smallest signed height
selects a vertex, and that vertex is moved before rebuilding the matrix.
`inverted_tetra_deformation` now implements this path with a supplied hardware
`rsqrtss` callable. Each face component is rounded to float32 before squared
length accumulation; face 1 adds Y squared before X squared. Strict minimum
selection retains the first face on ties. The selected vertex is changed only
in a temporary copy by subtracting `2*(height+2^-23)*normal`. All deformation
matrix entries then accumulate vertices in order 1,0,2,3 before the ordinary
polar iteration. Normals, heights, selected vertex and repaired matrix remain
inspectable. Assembly999720 confirms these ordering and sign details.

Without the hardware callable this path still raises `NotImplementedError`;
it does not substitute SVD or exact reciprocal square root. The local SSE
helper documented in `rf2_runtime_bristle_sliding.md` supplies the callable.
An actual-hardware analytical test checks restored positive determinant and
orthogonal polar rotation while preserving the input positions. Native game
parity of this exceptional branch has not been measured.

Singular geometry-map initialization returns None at the low-level API;
record construction raises rather than using unchanged native record contents.
Polar iteration has offline finite-intermediate guards and an iteration cap.
These are wrapper policy, not binary behavior. Floating exception flags and
denormal modes are not modeled. Mesh scheduling and material admission remain
callers' responsibility.

## Evidence and validation

Local artifacts inspected 2026-11-22 under
`tyres/output/reconstruction/modmode-runtime/`: `0x1400ba210.c`,
`0x140998100.c`, `0x140998380.c`, `0x140998610.c`, `0x140998710.c`,
`0x140998880.c`, `0x140998e90.c`, `0x140999fd0.c/.asm`,
`0x1409993b0.c/.asm`, `0x14099a5f0.c/.asm`, `0x1400b5ed0.c/.asm`,
`0x1400b97e0.c`, `0x140999720.c`, and `tetrahedron-topology.json`.

`python -m unittest tyres.tools.test_qsa_bulk` passes eight tests covering
unit-tetra coefficients, axial/shear forces, rigid motion, polar stretch,
singular/inverted/nonfinite paths, thermal scaling, ten-tetra accumulation,
modulus halving, orientation-sensitive mass and rotation refresh. These are
analytical and static-code checks, plus a captured-gradient regression.

The idle-verified native R1 capture on2026-11-22 additionally provides isolated
initialization parity for cells0,34,14246 (30tetrahedra). All1050 binary64
record values match exactly:270rotation,360gradient,60scaledLamé and360geometry
map values. See `references/rf2-reconstruction/r1-native-bulk-comparison.json`.
This uses native captured positions and thermal scale as inputs; it establishes
selected-record initialization parity, not full force/equilibrium equivalence.
