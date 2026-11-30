# Sport225 Case 5: narrow native node and rotation comparison

Date: 2026-11-30. A fresh ModMode `+tTool +multiple +trace=2` process loaded
the installed `pTool/sp1.tgm`; tTool displayed 49 cross-section nodes. The
read-only `capture_rf2_sport_case5_narrow.py` recorder was armed while
`Run Automated` was off, then the UI run was started once and stopped after
the recorder completed. Its output is
`tyres/output/reconstruction/sport225-case5-narrow-20261130-pid61028`.
The PID is an ephemeral run identifier, not a reusable process address.

The capture manifest SHA-256 is
`366c58c293a12559e76bb3de4962930095e4e1eca0dbda327d09d8801449c0c1`.
It binds the installed executable SHA-256
`0a4ef600332836a269c0ccdb2a293f018bc3d9ed3d3e48ac07584edb4e938460`
and the exact one-point TGM SHA-256
`eb5aebde5123541c0ff8765c2eb70e45a39962e6d4732af2f6d22fbf596e7506`.
The validated folder contains 315 files totaling 90,510,905 bytes, including
all scheduled and exit packets for counters 64, 65, 95, 96, 97 and 128.

`capture_rf2_sport_case5_narrow_compare.py` independently resumed the
hash-bound TGM-built source at counter 32. Its result is
`tyres/output/reconstruction/sport225-case5-narrow-comparison-20261130-pid61028.json`.
At both exit and scheduled phases for counters **64, 65, 95, 96 and 97**, all
527,040 persisted cell-rotation binary64 words and all 35,868 components of
each position, velocity and current-force vector match bitwise. The prior-force
vector and checked controls/scheduler also match at those phases.

At the first later selection, counter **128 exit**, only 14/527,040 rotation
words match, and none of the 35,868 components of each node vector match
bitwise. The maximum absolute gaps are 4.724601904149139e-9 m in position,
6.141346477051002e-5 m/s in velocity, 0.004397160329563832 N in current
force and 0.0043254915302988195 N in previous force. Ramp, plane offset,
step number and global counter still match. Adaptive damping and the mean
history differ. The scheduled counter-128 phase retains the same node and
rotation differences.

This bounds the **first divergent step to 98–128**. The comparator reports
`rotations` as the first mismatching field at the counter-128 observation; it
does **not** establish that a rotation calculation caused the divergence.
Node state, previous force and scheduler are already different at that point,
and no step 98–127 boundary was captured. The smallest useful next oracle is
counter 127 exit/scheduled node state and rotations in a fresh invocation. If
127 is exact, investigate step 128 around its rotation refresh and force/bulk
phases. Otherwise split steps 98–127 at counter 112, then capture the first
mismatched step's phases. No additional native run is claimed here.

The native packets verify software parity at the stated boundaries. They do
not prove the full Patch case completion, final LookupV2 serialization or
physical accuracy against a measured tyre.
