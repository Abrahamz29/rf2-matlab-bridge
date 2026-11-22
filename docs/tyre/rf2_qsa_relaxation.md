# Partial QSA relaxation reference

`tyres/reconstruction/qsa_relaxation.py` implements only the numerical update
visible in Dedicated `0x1404ef5d0`, plus the residual reduction in `0x1404f0140`.
Binary identity and full native evidence are recorded in
`references/rf2-reconstruction/dedicated-evidence-index.json`; local source
facets are `tyres/output/reconstruction/0x1404ef5d0.c` and `0x1404f0140.c`.

This is not a working tyre QSA solver: masses, current positions/velocities,
previous forces and newly assembled forces must be supplied by the caller.
Structural/material/contact force assembly is not supplied by this module.

The implemented operation order is:

1. `ramp = min(ramp + 0.0002, 1)`.
2. Optional damping uses the maximum velocity norm before integration:
   `max(0.99, 0.9994 - speed*0.001)` normally,
   `max(0.99, 0.9995 - speed*0.01)` in axisymmetric mode.
3. `dt = (step_factor * time_scale) * ramp` corresponding to offsets0x10,0x08,0x18.
4. Per node: `factor = (1/mass)*dt`;
   `v = damping*v + (F + (F-Fprevious)*0.1)*factor`;
   `x = dt*v + x`.

Native code copies old forces before assembling new forces. The pure function
accepts both explicitly and returns the new forces as next-step history.
For axisymmetric subsets, pass all native velocity samples via
`damping_velocities`; the native damping scan includes inactive neighbor sectors.
The native post-step rotation into adjacent sectors and global feedback update
are not implemented. No claim is made about timestep-factor physical meaning.

Residual is the sequential sum of Euclidean force-vector norms, multiplied by
section count in axisymmetric mode. It is not RMS and not the maximum norm.
Force recomputation inside the native residual function is outside this primitive.

Offline validation rejects nonpositive/nonfinite masses, incompatible array
lengths and invalid step inputs. Those guards are deliberate safety checks and
do not describe native malformed-input behavior.

Validation: eight unittest cases in `tyres/tools/test_qsa_relaxation.py` cover
constant force, force-history correction, damping, ramp saturation, all-node
auto-damping sampling, invalid masses, residual scaling and arithmetic order.
No original-process trajectory comparison has yet been performed.
