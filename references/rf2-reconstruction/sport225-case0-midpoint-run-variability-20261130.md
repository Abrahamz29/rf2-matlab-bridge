# Sport225 Case 0: a fresh midpoint run diverges by counter 3

Measured 2026-11-30 in one fresh ModMode tTool PID 47724 with the installed
`sp1.tgm`, source TGM SHA-256
`eb5aebde5123541c0ff8765c2eb70e45a39962e6d4732af2f6d22fbf596e7506`.
The prepared read-only midpoint recorder was armed before `Run Automated`.
Its 26 full-state packets at counters
`3,4,5,7,15,16,17,31,32,33,63,64,65` (integration exit and next-entry
scheduler phase each) are in ignored local directory
`tyres/output/reconstruction/sport225-case0-midpoints-20261130-2009`.
The packet validator reopened every 2,104,976-byte packet, checked hashes,
Case-0 identity, one thread and unchanged node state across each
scheduler-only interval. The manifest SHA-256 is
`e0dc759406ef6d4645852dc94f236ddeff6f5b5f54395c109621f8ad5dd01741`.

The strict TGM-built `compare_sport_case0_midpoints.py` stopped at its
known-exact counter-3 gate. A bounded four-step diagnostic, without changing
that gate, compares the newly captured counter-3 pair to source and to the
earlier native Case-0 packet in
`sport225-case0-firststeps-combined-20261130-pid46568`:

| Counter-3 exit | Exact | Maximum absolute gap versus source |
|---|---:|---:|
| Position components | 34,986 / 35,868 | 4.7532954794426985e-8 m |
| Velocity components | 34,986 / 35,868 | 0.01463008069067323 m/s |
| Current-force components | 34,986 / 35,868 | 769.575899982784 N |
| Masses | 11,956 / 11,956 | 0 kg |
| Active previous-force components | 0 / 294 | 18.022376181643068 N |

Exactly 294 active node rows differ between the *two native runs* in
position, velocity and current force; the other 11,662 rows agree, and all
11,956 masses agree. The new native counter-3 exit packet SHA-256 is
`3e3ec445be57254b6b151614a8ca9b9182f54b43ab099b75f0a4b0f4a5890323`;
the earlier native Case-0 counter-3 packet SHA-256 is
`922dbfe937980b61cbbe8eec69a7f21d669b369e566e91d7db83eadd473f5fd9`.
Both preflight snapshots have identical
nonpointer settings, profile, sampled state, source identity and zero
adaptive history; all 11,956 idle force rows in the new snapshot are zero.
The *post-preflight, pre-integration* force preparation was not captured in
this run and remains a possible source of variation, not a proven cause.

Changing only the source's candidate number of pre-integration force
recomputes from two to one did not change the counter-3 position or velocity
gaps; it reduced the maximum current-force gap to 385.08960123301426 N.
The diagnostic reports are retained locally as
`sport225-case0-midpoint-start-diagnostic-20261130-2009.json` and
`sport225-case0-midpoint-start-recompute1-20261130-2009.json` under
`tyres/output/reconstruction`.

The next discriminating measurement is the **same-run** Case-0 start and
counter-0 exit/scheduled state. The existing
`capture_rf2_sport_combined_firststeps.py` already captures those and
counter 3. If counter 0 agrees with source and counter 3 does not, then
add counters 1–2; otherwise inspect the initial force setup. The current
midpoint packets remain useful for later boundary analysis, but alone they
do not establish the first divergence after counter 3.
