# Sport225 Case 1: corrected source trajectory to 5,000 steps (2026-11-30)

## Reproducible run

The source Case-1 controller in `tyres/tools/solve_sport_case1_bounded.py`
performed two force-only assemblies after each 1,000-step display update.
It started from the linked source Case-0 terminal state, with zero entry
recomputes and no reuse of pre-correction Case-1 checkpoints. The one-point
`sp1.tgm` SHA-256 was
`eb5aebde5123541c0ff8765c2eb70e45a39962e6d4732af2f6d22fbf596e7506`;
the native executable SHA-256 was
`0a4ef600332836a269c0ccdb2a293f018bc3d9ed3d3e48ac07584edb4e938460`.

The source run used two bounded segments because the runner limits one call to
300 seconds:

```powershell
python tyres/tools/solve_sport_case1_bounded.py --out tyres/output/reconstruction/sport225-case1-getter5000-source-20261130-part1.json --checkpoint-out tyres/output/reconstruction/sport225-case1-getter5000-source-20261130-part1.checkpoint --seconds 300 --max-steps 5000
python tyres/tools/solve_sport_case1_bounded.py --out tyres/output/reconstruction/sport225-case1-getter5000-source-20261130-part2.json --checkpoint-out tyres/output/reconstruction/sport225-case1-getter5000-source-20261130-part2.checkpoint --resume tyres/output/reconstruction/sport225-case1-getter5000-source-20261130-part1.checkpoint --seconds 300 --max-steps 5000
```

Part 1 reached step 2,552 (residual 3.9150747127508705 N). Part 2 resumed
with provenance validation and reached exactly step 5,000, global scheduler
counter 25,000. The final report SHA-256 is
`84d53df32abfab2b8c3f5ec0bf07ffaaf1f12efe9eabf70c51391d69b3b4a0e5`;
the part-2 checkpoint manifest SHA-256 is
`9a9c3bce9701d3680a2b7a46605869acb05c3185ead91c527417ab397b3c49ba`.

## Native comparison

Native reference:
`tyres/output/reconstruction/sport225-case1-midpoints-20261130-2243/counter4999_scheduled.bin`
(SHA-256 `461bb590ffb0cf28f56c62ba88463d69ef5df830942aacea4208d95a9e43d3b8`).
Counter 4,999 means 5,000 completed local steps. The source checkpoint is
after the controller's fifth display update and two getter recomputations,
so the native **scheduled** phase is its corresponding comparison point.

| State at 5,000 completed steps | Source | Native |
| --- | ---: | ---: |
| Residual after display/getters (N) | 0.1303905800392884 | 0.9507955670732188 |
| Scheduler previous mean force (N) | 0.04422084232888642 | 0.3019375096478084 |
| Scheduler stagnant samples | 1 | 1 |
| Damping | 0.99834938582449 | 0.9928980742570405 |
| Ramp | 1.0 | 1.0 |

All 11,956 state records were compared from the source checkpoint to the
native scheduled packet using the field offsets and vector comparison in
`tyres/tools/compare_sport_case1_earlysteps.py`:

| Vector field | Different active rows (98) | Different other rows (11,858) | Maximum component difference |
| --- | ---: | ---: | ---: |
| Stored force | 98 | 196 | 0.6628913356 N active; 40,543.628366 N other |
| Velocity | 98 | 11,858 | 0.03813793663 m/s active; 0.5825022066 m/s other |
| Position | 98 | 11,858 | 0.0002157922 m active; 0.0012951111 m other |

The source pre-display step-5,000 residual was 0.1306927991681649 N;
the two getter calls lowered it to 0.1303905800392884 N. The earlier
first-display boundary and step 1,001 were reproduced exactly in stored
forces and residual, so the remaining 5,000-step difference develops later.
The first disagreement in the mean-force history is bounded to after step
1,001 and at or before step 5,000. The damping values therefore follow
different force histories; these data do not establish an independent damping
rule defect. This run does not locate the first causal step. A native capture at completed steps
2,000, 3,000 and 4,000 with exit/scheduled phases, scheduler state and getter
brackets is the next bounded experiment.

All cited artifacts are local project outputs; no external source was used.
