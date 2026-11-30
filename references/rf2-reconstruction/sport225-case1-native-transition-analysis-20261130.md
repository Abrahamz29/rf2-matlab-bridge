# Sport225 Case-0 return to Case-1 entry (2026-11-30)

Local source: `tyres/output/reconstruction/sport225-case1-entry-linked-20261130-1916/`.
The recorder's manifest binds the rFactor 2 executable, one-point Sport225 TGM,
injected hook script and both captured packets. The analysis programs validate
that manifest before comparing the packets.

## Same-invocation native transition

`tyres/output/reconstruction/sport225-case1-native-transition-20261130-1916.json`
compares the Case-0 success packet at local step 19,999 (20,000 completed steps)
with the Case-1 entry packet before its first integration. Both packets use
thread 21,920 and the same state address. The Case-1 entry hook observed zero
axis-force calls. The scheduler's count, mean-force history and stagnant count
remain exactly equal. Ramp, damping, pressure, temperature, plane offset,
selected torque and all 11,956 masses remain exactly equal. The selected force
changes from zero to 452.45002889791925 N in the first axis.

Every position and velocity component changes (35,868 components per field),
consistent with fresh Case-1 geometry and zero velocity. Of the force
components, 34,986/35,868 are equal; 882 change across 294 node rows. For
previous force, 35,574/35,868 components are equal; 294 change across 98 node
rows. Contact magnitudes are equal for all 11,956 nodes. These are direct
same-invocation observations; they do not depend on a source replay.

## Conditional initializer check

`tyres/output/reconstruction/sport225-case1-native-seed-20261130-1916.json`
constructs fresh Case-1 state from the same TGM while taking only ramp and
damping from the native Case-0 success packet. Position, velocity and current
force match the native Case-1 entry bitwise for all 35,868 components of each
field. Mass and contact magnitude match all 11,956 components; all checked
Case-1 controls match. This validates the Case-1 initializer under measured
Case-0 controls. It is **not** an independent reproduction of the Case-0
trajectory or a proof of Case-1 integration parity.

## Independent source comparison

`tyres/tools/compare_sport_case1_entry_candidates.py` now requires a
hash-bound source Case-0 checkpoint and completion report at the **measured**
native completion count. It also compares source Case-0 state against the
Case-0 packet from this same invocation. The older checkpoint is rejected by
the current provenance digest after source changes. A fresh source trajectory
is running at `tyres/output/reconstruction/sport225-case0-source-current-20261130`
and must reach 20,000 completed steps before an independent Case-1 candidate
comparison can be made.
