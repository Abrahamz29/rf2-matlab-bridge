# Axisymmetric QSA assembly and step

`tyres/reconstruction/qsa_axisymmetric.py` reconstructs ModMode `1400b7280`,
`1400b9a40`, `1400b9d20`, and the active-sector branch of `1409a3cd0`.
Binary source notes: `references/rf2-reconstruction/qsa-axisymmetric-assembly.md`.

The API consumes the full allocated position, velocity, mass and force arrays.
It overwrites sector-zero initial forces, processes bulk sectors zero then
N-1, seven directional links (7,0,1,2,3,4,5), pressure sectors N-1 then zero,
sector-zero anchors and sector-zero outer-plane contact. It keeps both endpoint
writes. Unvisited force and contact entries retain their supplied values.

Normalizers use selected outer nodes in sector zero; selected global forces and
torques are divided by N. Patch force is normalized within the active selection.
Centrifugal force acts in Y only, without the full-path finite-difference blend.
Plane magnitudes are stored without an invented circumference multiplier.

The step integrates only the active sector and rotates its updated positions and
velocities into sectors one and N-1. Other positions/velocities remain unchanged.
Automatic damping observes velocities from the entire allocation. Gas volume uses
the native axisymmetric volume path. Load control sums the complete carried
contact array. `previous_forces` contains only the history slots actually copied.
Pass `result.assembly.plane_magnitudes` into the next step explicitly.

Eight directional link coefficients are required per profile, including reversed
rest lengths prepared by source initialization. Four-slot full-assembly inputs
cannot be reused unchanged. Rotation records are retained between calls.
The assembly call refreshes rotations when the incremented uint32 counter has
its low five bits clear. Assembly proof: `9a3ebb` increments the counter,
`9a3ebe` tests `0x1f`, `9a3ec2` sets R8B, and `9a3ed1` calls `0b7280`.

Validation: analytic small mesh checks cover traversal order, inactive state,
selection normalization, seven-link endpoint writes, history, damping and
neighbor synchronization. Native live axisymmetric parity and convergence are
not yet validated. This module alone does not implement automated QSA tests or
claim equilibrium.

Run: `python -m unittest tyres.tools.test_qsa_axisymmetric -v`.
