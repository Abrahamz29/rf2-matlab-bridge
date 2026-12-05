# R1 source force, ring coupling and integration

Checked 2026-12-05 against the linked four-step capture
`tyres/output/reconstruction/r1-linked-ring-wear-20261205-run1`.
Executable SHA-256:
`0a4ef600332836a269c0ccdb2a293f018bc3d9ed3d3e48ac07584edb4e938460`.
R1 TGM SHA-256:
`df045992c91ef8b4a930b77081d1c87b0a857bf767910ddc573de2ada73655e1`.

The main agent set and visually checked 0.050000 m deflection, 20.00 m/s
longitudinal velocity and 50.000% slip in tTool. The resulting displayed
rotation was 92.31 rad/s / 30.00 m/s. Free Rolling was disabled;
Thermodynamics, Wear and Rigid Ring Dynamics were enabled. Gauge pressure
was 150 kPa and initial temperature 25 C. The recorder was armed before
loading R1, completed after four steps and the owned process was stopped.
These are UI readbacks; the capture packets remain authoritative for native
state at each phase.

`tyres/tools/compare_r1_linked_ring_coupling.py` feeds the reconstructed
`988a30` ring/body coupling output directly into `ring_frame_step`.
At all four captured steps, all 56 observed coupling scalars and all 41
frame scalars match bitwise. This includes ring and hub force/torque,
kinematics, the eight sector heat accumulators and the integrated ring state.
The source coupling force/torque are not replaced with the native frame input.
Report:
`tyres/output/reconstruction/r1-linked-ring-coupling-source-20261205-run1.json`.

The armed recorder revision omitted its later-added `damping_power` label.
With a non-null hub, the coupling overwrites previous power before use;
therefore that unused previous value may be zero. The source power drives
the eight checked heat updates, but its stored native output is not directly
observed. The comparator rejects a null hub without the missing old power.
The final eight bytes of principal inertia are recovered from the same-step
post-gas runtime header and checked unchanged at runtime leave. Earlier
runtime-entry inertia is not substituted. The time step is the idle
controller's `1/sample_rate`, not an independently captured drift spill.

The shared composer now passes its first source collision/cache/contact
force and torque into this coupling/frame path. The same run still matches
7,776 thermal-grid fields, 450 sector temperatures and four gas fields when
its source heat is passed directly into the sector and gas solvers.
Report:
`tyres/output/reconstruction/r1-linked-source-force-heat-ring-composed-20261205-run1.json`.
A positive control adds one newton to the incoming axial ring force. The
composed frame velocity changes by `7.315845645112826e-5 m/s`, confirming
that the generated force is consumed downstream:
`tyres/output/reconstruction/r1-source-force-ring-dataflow-control-20261205.json`.

Remaining captured inputs include initial ring kinematics, momentum/inertia,
hub state, sector mass moments and prepared spring/damper/lookup coefficients.
The next collision and sector-motion producers must consume the generated
prior ring state before this is a complete independent multi-step trajectory.
The source wear comparison in the companion run note is separate from that
claim. No new external source was used; evidence is local source code,
pinned local binary and retained same-run native packets.
