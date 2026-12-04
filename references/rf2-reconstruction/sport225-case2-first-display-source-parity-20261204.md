# Sport225 Case 2: source step 1000 and first display

Audited 2026-12-04 against the same-invocation native capture
`tyres/output/reconstruction/sport225-case2-success-20261204-run2/`.
The source starts from the hash- and provenance-validated independent
999-step checkpoint
`tyres/output/reconstruction/sport225-case2-source-bounded-999-20261204.checkpoint/`.
`tyres/tools/compare_sport_case2_first_display.py` loads that checkpoint
read-only, integrates exactly one axisymmetric step, and then applies the
Case-1 scheduler/display/two-getter policy as a separate source prediction.
The ignored report is
`tyres/output/reconstruction/sport225-case2-first-display-comparison-20261204.json`.
The tool revalidates the native complete-capture observation and all packet
hashes. The executable and TGM identities are bound through both inputs.

Native integration exit has Case-2 local step index 999, global scheduler
68,999, display 71 and 138 earlier UI getter calls. Source and native match
bitwise for all 11,956 force, velocity, position, mass and plane-contact
rows, all 98 active previous-force rows, and all 54,000 decoded double
values across the selected 144 bulk cells. Ramp, damping and all five
scheduler fields match. Both compute the same convergence error,
`14.287983594136099 N` (threshold `0.00019311250722447982 N`), so this is
an intermediate step, not success.

At the next integration entry, native has scheduled counter 69,000 and
display 72. Its getter log adds exactly two Case-2 calls, both at step 999,
display 72 and counter 69,000. The carried Case-1 policy predicts these
counts and the native state: all 11,956 force, mass and contact rows,
all 98 active previous-force rows, all selected bulk doubles, ramp, damping
and scheduler fields match bitwise. Both compute the post-getter convergence
error `14.275779042021117 N`. All 98 active position and velocity rows
also match. In the 11,858 inactive rows, 96 velocity and 97 position rows
have last-bit differences; maxima are `1.1102230246251565e-16 m/s` and
`5.551115123125783e-17 m`. The first difference is inactive node 7056.
The display expansion is therefore numerically equivalent at the measured
scale but not fully bitwise in those inactives. The force-producing state
and bulk values are bitwise identical at this boundary.

This establishes the first Case-2 display/getter cadence and source state
parity from an independent 999-step trajectory. It does not by itself prove
every later display, final Case-2 convergence, or the remaining Case3/4
matrix cells. The native recorder separately observed Case-2 success after
30,000 steps; that final-state comparison belongs to a separate milestone.

Reproduce from repository root:

```powershell
python -B tyres/tools/compare_sport_case2_first_display.py --out tyres/output/reconstruction/NEW-case2-first-display-comparison.json
```

Sources: pinned local Sport225 TGM, local native ModMode packets and local
source implementation. No external source was used.
