# Prepared new-contact activation

`runtime_bristle_activation.py` implements the state0→1 branch of ModMode
140989870, with argument/arithmetic grouping verified in assembly98c7f3..
98ca09. Its output shares anchor, tangent/world force and torque semantics
with the existing sticking trial and sliding continuation; it does not silently
reuse their different threshold rules.

Given signed normal velocity vn, penetration d and positive dt, if vn*d<0
compute a=max(-1,d/(vn*dt)), backward time tau=a*dt and contact fraction a+1.
Initialize the anchor from P+T0*(tau*v0)+N*(tau*vn)+T1*(tau*v1), preserving
native vector addition grouping. Otherwise anchor=P, displacements zero and
fraction1. No additional guessed penetration clamp or normal convention is
introduced.

History is `((S*M1c0+M1b8)*staticAdhesionScale)*(staticRelax*fraction)`.
The multiplication of relaxation and fraction occurs first in assembly.
Effective load is max(normalLoad-history,0). Tangential trial is spring times
displacement minus damping times velocity. Damping power is
`(v1*(v1*C1)+v0*(v0*C0))*(1-fraction)`.

If trial-force magnitude squared strictly exceeds static capacity squared,
scale force by capacity divided by the native double square root. Equality
does not clamp. Crucially, this activation clamp does **not** rewrite the
anchor, and final state is1 even when clamped. Later established-stick equality
instead transitions to sliding. World torque uses the unchanged activation
anchor relative to ring center. History is exposed both in binary64 and its
subsequent native float32 storage form.

Four tests cover partial contact timing, lower time bound, noncrossing branch,
clamp/equality/state/anchor behavior, and passing the resulting anchor into the
existing state1 trial. Inputs retain explicit prepared static curve/material
scalars; their unknown producers are not assigned invented TGM names. Outer
contact admission/deletion, packed two-bristle state and overall heat/wear
ordering remain outside this helper. Nonfinite inputs/results and nonpositive
dt are rejected as offline admission rules. Native trajectory comparison is
still required for a complete contact-law claim.

Source: retained140989870 C and assembly, hashes in
`references/rf2-reconstruction/runtime_bristle_trial_sources.json`; accompanying
branch notes are in runtime-bristle-evidence.md under references.
