# Runtime bristle trial evidence

Source: authorized ModMode hybrid, retrieved2026-11-22. Local evidence
`tyres/output/reconstruction/modmode-runtime/0x140989870.c` and `.asm`.
This is a bounded prepared-input subsystem; kinetic friction, terrain queries,
material preparation and contact creation are not reconstructed by these equations.

## Prepared kinetic continuation

Assembly98c0fa and98c2e6 execute RSQRTSS on float32 of
`(v0*v0+1.1754943508222875e-38)+v1*v1`. The approximate reciprocal square root
is sign-flipped as float32 and promoted to double. Its exact hardware result
must be injected or produced by RSQRTSS; substituting1/sqrt is not equivalent.
Set `scale=(-rsqrt_result*mu_kinetic)*effective_load`, then
`f0=v0*scale`, `f1=v1*scale`. Offsets material1f8/208 supply inverse stiffness.
Rewrite anchor componentwise as `(t0*(f0*inv_k0)+normal*0)+t1*(f1*inv_k1)+P`.

For existing state2, test `v1*history1+v0*history0`. If positive, retain state2,
replace history with(v0,v1), and set sliding power to `-(v1*f1+v0*f0)`.
Otherwise switch to state1. After recomputing its effective load, calculate
`f0=(f0*inv_k0)*k0-v0*c0` and analogously f1. If `(load*mu_static)^2` is
strictly less than `f1^2+f0^2`, clamp both forces by
`(load*mu_static)/sqrt(f1^2+f0^2)` and update the anchor from those forces.
Equality does not trigger this clamp. Direction history is retained on reversal.

Transition load history uses caller-prepared constitutive targets, not a new
fitted law. For1→2, target=(material_input*material1d0+material1c8)*kinetic_scale;
for2→1, target=(material_input*material1c0+material1b8)*static_scale.
First `half=h+(stored_float32_history-h)*0.5`, then
`new_h=half+(target-half)*(relaxation*0.5)` (relaxation is halved first in ASM).
New effective load is max(0,normal_load-new_h). Store new_h as float32 at
contact+b8+j*4. These prepared target inputs remain necessary until the
upstream constitutive calculations are independently reconstructed.

Sliding power is initially zero and remains zero for first-slide and reversal
branches. Continuing-slide power is multiplied by a prepared material factor
before runtime+13e8 accumulation. Damping power from the state1 trial enters
runtime+13e0, including1→2 transitions. Packed states are written together as
state0+4*state1 after both bristles. These details preclude replacing the
branches with a generic Coulomb friction update.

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
# Restick damping-energy audit

In989870 the state2-to1 branch includes damping in its trial forces but leaves
reported damping power at zero for that iteration. ASM stack slot[RBP+0x70]
is zeroed at98bdfe; its only later writes are state1trial98bf07 and
state0activation98c9cc. Postprocessing reads it at98cd83/98ceef. Therefore
adding v-squared-times-damper heat on restick would depart from native behavior.
