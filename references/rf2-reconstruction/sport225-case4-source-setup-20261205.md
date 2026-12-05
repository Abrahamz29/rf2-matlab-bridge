# Sport225 Case 4: native setup and independent source structure

The fresh same-invocation native Sport225 capture is
`tyres/output/reconstruction/sport225-case3-boundary-success-20261205-run1/`.
It records Case-3 success after 12,400 steps and the immediately following
Case-4 setup exit. That setup packet still carries the prior test ID 3,
step `0xffffffff`, display counter 101 and scheduler 110,400; the next outer
call has not yet started Case-4 integration. The selected new load is zero
force and a Y torque of `141.39063403059978 Nm`.

`tyres/tools/compare_sport_case4_setup.py` reconstructs a fresh Full3D
Case-4 structure independently from the pinned TGM and compares it with
this native packet. All 11,956 node positions, masses, velocities and
initial forces match bitwise; selected force and torque match exactly.
Result: `tyres/output/reconstruction/sport225-case4-setup-source-comparison-20261205.json`.
Reproduce with
`python -B tyres/tools/compare_sport_case4_setup.py --out <fresh-report>.json`.

`capture_source_sport_case4_entry.py` accepted the genuinely converged
source Case-3 checkpoint at step 12,400. It generated
`sport225-case4-source-entry-20261205/`, inheriting scheduler 110,400 and
display 101 and verifying its 11,956 nodes and 5,856 bulk cells on readback.
`capture_source_sport_case4_firststep.py` generated a separate first-step
checkpoint, with scheduler 110,401 and exit residual
`182.08105520855486 N`.

The Case-4 source solver supports compiled per-cell and wholemesh batch
force paths. `tyres/tools/compare_sport_case4_batch_backend.py` independently
checked checkpoints at integrated steps 2 and 100: all 17 serialized
physical state fields, including node vectors and bulk rotations, plus
contact and controller were exactly equal; only the backend settings hash
differs as intended. At step 100 the shared residual is
`97.34813777493787 N`, scheduler 110,500. Reports are
`sport225-case4-backend-step2-parity-20261205.json` and
`sport225-case4-backend-step100-parity-20261205.json`. A bounded, resumable
batch trajectory continues from that checkpoint.
Its first bounded segment reached local step 1,979 / global scheduler
112,379 with residual `2.795026529829728 N`, above the native completion
threshold `0.019311250722447982 N`; this is a partial checkpoint.

The Case-4 constant-display and two-getter cadence beyond setup is still
an extrapolation from Case 3 until a matching native Case-4 boundary is
captured. The first integration is independently computed, but no native
Case-4 integration packet has been compared yet.

Sources: pinned local Sport225 one-point TGM, local native ModMode packets,
and local source structural code. No external source was used.
