# Native tetrahedral bulk initialization and forces

`tyres/reconstruction/qsa_bulk.py` reconstructs the regular, positive-deformation-
determinant path of the ModMode bulk element. It supplies reference primitives,
not a complete QSA solver.

## Sequence and record

`initialize_hex` follows `998710`: ten tetrahedra receive half the supplied
Young's modulus, unchanged Poisson ratio and the supplied thermal scale.
The fixed topology exported at `1412f4810` is:

```
0142 1237 1274 1475 2467 3567 0546 0356 0362 1035
```

`initialize_tetra` follows `999fd0`. Reference centroids use the native reverse
vertex sum order. Centered coordinates are multiplied by thermal scale.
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
The portable implementation currently raises `NotImplementedError` on this
path; it does not substitute SVD or exact reciprocal square root.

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

`python -m unittest tyres.tools.test_qsa_bulk` passes seven tests covering
unit-tetra coefficients, axial/shear forces, rigid motion, polar stretch,
singular/inverted/nonfinite paths, thermal scaling, ten-tetra accumulation,
modulus halving, orientation-sensitive mass and rotation refresh. These are
analytical and static-code checks. Instrumented executable parity and actual
tyre mesh validation remain outstanding.
