# Sport225 Case 1: native/source comparison through 20,000 steps

Compared 2026-12-01. The same-process native capture is
`tyres/output/reconstruction/sport225-case1-native-20k-20261201-run1/`;
its manifest identifies installed ModMode SHA-256
`0a4ef600332836a269c0ccdb2a293f018bc3d9ed3d3e48ac07584edb4e938460`
and pinned one-point Sport225 TGM SHA-256
`eb5aebde5123541c0ff8765c2eb70e45a39962e6d4732af2f6d22fbf596e7506`.
It reached Case-0 success after 20,000 local steps, display counter 20,
then entered Case 1 at display counter 22. The new Case-1 entry matches the
earlier validated native counter-22 run bitwise in all 11,956 state rows for
stored forces, velocities, positions, masses and plane-contact fields;
ramp, damping and scheduler fields also match. Native scheduled packets at
2,000 and 4,000 steps repeat that earlier run bitwise in those fields.

The independent source run was resumed from its pinned 20,000-step Case-0
checkpoint, with no Case-1 entry force recomputes and display counter 22.
Its 10,000- and 20,000-step checkpoints are in
`tyres/output/reconstruction/sport225-case1-counter22-to-success-20261201/`.
A separate bounded source replay from the validated 16,986-step checkpoint
created the exact 18,000-step checkpoint
`tyres/output/reconstruction/sport225-case1-counter22-step18000-source-20261201.checkpoint/`.
`tyres/tools/compare_sport_case1_native_20k.py` verifies packet, checkpoint
and provenance hashes before comparison. The retained JSON report is
`tyres/output/reconstruction/sport225-case1-native-20k-source-comparison-20261201.json`.

| Local Case-1 step | Bitwise stored-force rows | Max active force difference | Scheduled residual difference, native minus source |
| ---: | ---: | ---: | ---: |
| 2,000 | 11,956 / 11,956 | 0 N | 0 N |
| 4,000 | 11,956 / 11,956 | 0 N | 0 N |
| 10,000 | 11,956 / 11,956 | 0 N | 0 N |
| 18,000 | 11,662 / 11,956 | 3.62e-8 N | +5.21e-10 N |
| 20,000 | 11,662 / 11,956 | 3.38e-8 N | +7.02e-10 N |

At 18,000 and 20,000 steps the 294 changed stored-force rows include all 98
axisymmetric active nodes and 196 inactive rows. At
18,000 the maximum active position difference is 7.77e-16 m, the active
velocity difference 3.40e-11 m/s, and the maximum inactive stored-force
difference 7.64e-8 N. At 20,000 those bounds are 2.14e-15 m, 5.42e-11 m/s
and 8.94e-8 N. Ramp remains exact; damping differs by about 3.9e-14 and
adaptive-history means by roughly 1e-10, while scheduler counters and
stagnation counts remain exact. The native integration-exit residual already
differs at 18,000, before that step's display getter.

The first **sampled force/residual** divergence is 18,000 steps. Full-state
bitwise parity was already lost by 10,000: one active velocity row differs
by 8.67e-18 m/s and 214 inactive velocity rows differ. This capture has no
bulk-cell packet at 10,000, so hidden-state parity there is unverified.
Those tiny velocity differences may contribute to later drift, but this
capture does not establish a cause or the first divergent integration. The 20,000-step
source trajectory is therefore numerically close and still following the
same control branch, not bitwise exact. A tighter native bracket inside
(10,000, 18,000] would localize the first drift if exact arithmetic remains
the objective. This comparison does not establish Case-1 convergence or
Cases 2–4 structural parity.

The next efficient native pass should retain the matched Case-0/Case-1
entry checks and sample integration exit plus scheduled state at 10,000,
10,001, 10,100, 11,000, 12,000, 14,000, 16,000 and 18,000 local steps.
It reaches 18,000 only once and keeps the 10,000 display expansion in the
same invocation. `capture_rf2_sport_case1_late_bracket.py` implements this
third bounded plan and retains full node state, previous-force slots,
control fields and selected bulk-cell bytes at each phase. Replay source
checkpoints from the 10,000-step state at those selected steps. If 10,001
already differs in force, inspect that integration and its incoming velocity
and bulk state; otherwise bisect the first interval with unequal forces.

Sources used here are local retained native packets, source checkpoints and
the installed executable/TGM identity; no external source was used.
