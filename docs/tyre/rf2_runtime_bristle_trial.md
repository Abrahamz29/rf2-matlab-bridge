# Prepared runtime sticking trial

`runtime_bristle_trial.py` implements the bounded state1 branch of ModMode
140989870, retained C lines1175..1260 and assembly98be81 onward. Packed contact
state uses two bits per bristle:1 is established sticking,2 sliding. This API
does not process other states or orchestrate a complete contact update.

Inputs retain native signs and basis: tangent T0, normal N, tangent T1; anchor
A at contact+0x68+j*0x18; current contact point P; ring center C at runtime
0xe50/e58/e60. Positions are metres, tangential velocities metres/second,
spring coefficients N/m and damping coefficients Ns/m. Displacements are
`u_i=T_i·(A-P)` with native dot order y,x,z. Trial forces are
`f0=u0*k0-v0*c0`, `f1=u1*k1-v1*c1`; material offsets are1f0/200 for springs
and210/218 for damping. Trial damping power is `v1*(v1*c1)+v0*(v0*c0)` watts.
No timestep or thermal partition is inferred from that diagnostic.

Effective load L and normal force magnitude are distinct prepared inputs.
Nonpositive L bypasses this force branch; the result supplies no inferred
contact deletion or state reset. For positive L compute capacity=L*mu and
capacity²=capacity*capacity. Assembly98bef5/98bf11 proves this grouping; the
decompiler's left-associated expanded product is misleading. Subtract
`f1*f1+f0*f0`. A residual less than or equal to zero enters sliding, including
exact equality. That result exposes trial force and transition2 but leaves
world force/torque unset: native sliding code immediately changes force and
anchor using further kinetic-friction calculations outside this module.

For a positive residual, world force components use
`normalLoad*N + f0*T0 + f1*T1` in that order. Torque is `(A-C) cross F` using
the anchor, not contact point P. The anchor remains unchanged. The routine
returns only this contribution, without silently modifying aggregate forces.

Three analytical tests cover spring/damping signs, power, world force, anchor
torque, threshold equality, overload and nonpositive load. Native runtime
contact-state comparison remains outstanding. Prepared static coefficient,
effective load, basis and velocities are not derived here; no kinetic law,
wear, thermal update or full tyre-force model is claimed.

Source hashes: `references/rf2-reconstruction/runtime_bristle_trial_sources.json`.
