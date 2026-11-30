# Sport225 Case 0: initial-state run variability audit

Measured 2026-11-30 from existing native artifacts only. The older combined
capture is `tyres/output/reconstruction/sport225-case0-firststeps-combined-20261130-pid46568`;
the fresh midpoint capture is
`tyres/output/reconstruction/sport225-case0-midpoints-20261130-2009`.
`tyres/tools/audit_sport_case0_run_variability.py` reproduces the bitwise
field comparison; it treats signed zero as distinct and reads the full
11,956-node position, velocity, current-force, mass and previous-force arrays.

Both `before.json` idle snapshots have bit-identical values for all five
node fields, including every vector component of the nodes that later move.
Their TGM and executable hashes, profile, scalar settings, selected bulk,
scheduler and idle counter also match. The JSON file hashes differ because
the snapshots have run-specific metadata.

The older run shows a real force-preparation stage between its idle snapshot
and `case0_start.bin` (the native packet immediately before the first
integration call): 294 force rows, comprising 882 scalar components, change.
All 11,956 rows of position, velocity, mass and previous force remain
bit-identical through that interval. Between that start packet and counter-0
exit, all 294 moving-node position and velocity rows change, as expected.

At counter-3 exit, the two native runs differ in exactly 294 position,
velocity and current-force rows, all three components per row. Mass agrees
for all 11,956 rows. Previous force differs in 98 rows. The first differing
node index is 0 for each of those fields. This is the **earliest observed
native divergence** in the fresh run, not the proven first divergent
integration transition: the fresh capture has no `case0_start` or counters
0–2 packet. The shared idle state rules out an earlier difference in the
five inspected idle node fields. It does not rule out a difference in the
unrecorded force-preparation result or in any of counters 0–3.

The narrow discriminating measurement is one fresh, same-run `case0_start`,
counter-0 exit and scheduled packet, plus counter-3 exit. The existing
`capture_rf2_sport_combined_firststeps.py` records exactly these. Compare
full node forces at `case0_start` first. If they match the older run, compare
the counter-0 full state; only if that matches should counters 1–2 be added.
No additional native run was made for this audit.
