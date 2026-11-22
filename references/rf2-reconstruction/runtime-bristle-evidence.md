# Runtime bristle trial evidence

Source: authorized ModMode hybrid, retrieved2026-11-22. Local evidence
`tyres/output/reconstruction/modmode-runtime/0x140989870.c` and `.asm`.
This is a bounded prepared-input subsystem; kinetic friction, terrain queries,
material preparation and contact creation are not reconstructed by these equations.

The tTool controller calls runtime orchestrator9ac770 with runtime object at
controller+0x1f8. In order: optional lookup0b91c0 and contact geometry98f150,
eight rotating thermal segments98d510, contact kernel989870,9894d0, relative
rim/ring coupling988a30, then conditional rigid-ring integration. The option
and parameter semantics require further investigation before a full runtime driver.

Runtime+d68 is active contact count, +d70 the contact-pointer vector.
Contact+0x67 packs two2-bit state flags. Contact+0x66 selects material block
`*(runtime+0x1248)+(material_index+1)*0x1cf8`. For bristle j in0,1, its saved
world anchor is contact+0x68+j*0x18. Contact+0x98+j*8 and+0xa8+j*8 hold the
two-component slip direction history.

For established state1 and positive effective load L, let A be saved anchor,
P contact point, t0/t1 tangent basis, v0/v1 relative tangential velocities.
Compute u0=t0 dot(A-P), u1=t1 dot(A-P), with dot order Y,X,Z. Material block
offsets1f0/200 are stiffnesses and210/218 damping coefficients:

    d0=v0*c0; d1=v1*c1
    f0=u0*k0-d0; f1=u1*k1-d1
    damping_power=v1*d1+v0*d0
    cap=L*mu_static
    margin=cap*cap-(f1*f1+f0*f0)

Assembly98be81..98bf24 confirms cap is squared after one multiplication;
the decompiler misleadingly expands it into four factors. Margin<=0 switches
to state2, including equality. The kinetic branch then replaces forces and
anchor; merely returning the trial force on that branch is not the native law.

When margin>0, anchor is retained. World force per component is
`normal_load*n + f0*t0 + f1*t1`, adding terms in that order. Torque is
`(A-ring_center) cross world_force`; runtime ring center is+e50/e58/e60.
Force accumulators are runtime+e20/e28/e30, torque+f38/f40/f48.
For L<=0, this force branch is skipped; contact removal additionally depends
on the other bristle state and separation velocities, so a bounded trial
routine must not invent unconditional flag clearing.

The law is inlined. Helper991300 only grows a surface cache. Helper0b2380
exchanges heat between five depth layers;0b2210 updates wear depth and
thermal coefficients. Neither helper implements the bristle trial.
