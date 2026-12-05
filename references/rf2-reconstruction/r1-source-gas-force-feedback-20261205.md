# R1 gas carry and force feedback

Checked 2026-12-05 against the four-step linked R1 capture
`tyres/output/reconstruction/r1-linked-ring-wear-20261205-run1`.
`replay_r1_linked_motion_gas.py` evaluates the TGM-converted volume table,
TGM gas heat-capacity samples and gas factor. It accepts a previous source
`GasState`, a source sector temperature, carcass temperature, incoming
angular-speed squared and source elastic patch load. Native exit values
are comparison targets only.
The TGM field is `InternalGasSpecificHeatAtConstantVolume`: the physical
quantity is Cv, despite historical `Cp` identifiers in the Python helpers.
The source gas factor is inverse molar mass; the pressure update forms
`gamma = (Cv + R/M) / Cv`.

Initial gas volume comes from the source volume polynomial at the declared
150 kPa gauge, 298.15 K, zero rotation and zero load. The source initializer
then derives gas amount and absolute pressure. With this seed carried through
all four gas updates and the source contact-load sum, all 16 gas fields match
bitwise. The stand-alone carry check used captured sector temperature; the
single-loop composer subsequently passes the generated sector temperature.
Reports:
`r1-linked-gas-source-four-steps-20261205-run1.json` and
`r1-source-gas-state-force-load-carry-20261205-run1.json` under
`tyres/output/reconstruction/`.

The volume-law load is not the final vertical force. Native `989870`
accumulates `max(0, patchHalfLoad)` before normal damping or the dispatcher
gate. The source force replay exposes these bristle-stage values directly.
`runtime_force_feedback.py` also generates the damped-load diagnostic,
accepted-history count and two force-feedback coordinates consumed by the
next spring/patch calculation. All five fields at all four steps match
bitwise in `r1-source-force-feedback-20261205-run1.json`.

The five generated fields are `f88`, `12d8`, `12e0`, `12e8`, `12f0`.
The first counts accepted provisional bristle histories. The next two sum
nonnegative elastic and damped loads. The final two project the force
increment onto the ring's axial and third axes, preserving the native dot
product order. Carrying these values prevents a hidden reload of native
spring/patch history at the next step.

The gas helper retains the captured static Cp extrapolation descriptor.
Other unrelated native diagnostic bytes are not reproduced by these helpers.
Local sources: pinned R1 TGM, retained ModMode `989870`/`9894d0` disassembly,
the existing source gas/force primitives and hashed same-run packets.
No external source was used.
