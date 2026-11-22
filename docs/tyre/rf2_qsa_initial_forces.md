# QSA initial force construction

`tyres/reconstruction/qsa_initial_forces.py` transcribes ModMode initial-force
construction from local artifacts under
`tyres/output/reconstruction/modmode-runtime/` (inspected 2026-11-22):

- `0x140991460.c`: selection descriptor, cutoff 0.95 times the minimum of zero
  and profile geometry Y; integer edge and fractional edge from half the
  absolute width setting. The native truncation is retained, including the
  integer-boundary case fraction=1.
- `0x1400b9ea0.c`: outer-layer mass and diagonal inertia sums, in section then
  profile order; all selected nodes have geometry Y strictly below cutoff.
  Eight reciprocals describe patch Ixyz/mass and selected Ixyz/mass. Zero sums
  yield infinity, as native division does; they are not silently regularized.
- `0x140987ac0.c`: centrifugal force, periodic four-neighbour rotational finite
  difference, patch X/Z load distribution, selected XYZ loads and XYZ torques.

States use flattened section/layer/profile order. Position is state+30/+38/+40,
mass state+48. Angular speed is solver+68, rotational blend solver+268.
The blend uses the ±1,±2 sections with weights 1/3,1/6 and
`-(omega * section_count / (2*pi))² * mass`; the exact native constant and
evaluation order are retained. Initial force is overwritten, then link,
pressure, tether and plane forces may be accumulated by the caller.

Patch load fields are solver+b8/+c0 (X/Z), selected force +c8/+d0/+d8,
torque +e0/+e8/+f0. Patch edge nodes receive the fractional weight. Torques
use the selected diagonal inertia reciprocal and cross-product components;
each axis is gated by positive nodal perpendicular inertia.

The default is current-coordinate geometry (solver+f8 zero).
The alternate reference-geometry path has an assembly-confirmed index quirk:
normalization uses section angle, whereas the force consumer uses the global
linear state index for its reference angle. This must not be silently changed
to a uniform interpretation. Supplying `reference_geometry_x` explicitly
enables this path and retains both native angle formulas. Helpers
`0x14055eed0.c` and `0x14055e720.c` establish sine and cosine respectively
by their series and quadrant reduction. Python uses platform `math.sin/cos`;
bit-identical results to the executable's transcendental library are untested.

Caller `0x140991540.c` also contains optional position feedback and automatic
patch-width estimation, reconstructed separately in `qsa_feedback.py` (see
`rf2_qsa_feedback.md`). Callers pass its updated loads and width to these
primitives. Full material/stiffness setup and equilibrium iteration remain
separate work.

`python -m unittest tyres.tools.test_qsa_initial_forces` verifies six cases:
descriptor boundaries, outer-layer mass normalization and resultant loads,
torque resultant, rotational stencil wrapping/blend, empty selection, and
the reference-geometry global-index quirk.
This is analytical/static-code validation, not a live executable comparison.
