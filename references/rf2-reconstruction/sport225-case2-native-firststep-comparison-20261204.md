# Sport225 Case 2: first source-only integration versus native tTool

Compared 2026-12-04. The native source is the same-process seven-packet run
`tyres/output/reconstruction/sport225-case2-firststep-display69-20261201-run3/`:
Case 0 completed 20,000 integrations, Case 1 completed 48,000 and succeeded,
then Case 2 was captured at first-step entry, integration exit and scheduling.
The independent source state is
`tyres/output/reconstruction/sport225-case2-source-firststep-20261201/`,
generated from the source-only Case-2 entry checkpoint, not from a Case-2
native node state. The executable SHA-256 is
`0a4ef600332836a269c0ccdb2a293f018bc3d9ed3d3e48ac07584edb4e938460`;
the one-point Sport225 TGM SHA-256 is
`eb5aebde5123541c0ff8765c2eb70e45a39962e6d4732af2f6d22fbf596e7506`.
The comparator verifies all native packet hashes, the recorder's validated
observation, source checkpoint hashes and entry provenance before comparing.

The reproducible result is
`tyres/output/reconstruction/sport225-case2-firststep-native-source-comparison-20261204.json`,
made with `tyres/tools/compare_sport_case2_firststep.py`. At **all three
phases**, stored force, velocity and position are bitwise equal for **all
11,956 nodes**. Mass and plane-contact scalar fields are also
**11,956/11,956 exact** at each phase; all 98 active previous-force vectors
are exact. In the 144 sampled bulk cells, all **54,000 decoded binary64
values** match at each phase, including rotations, reference geometry and
material terms. The sample covers sections 0, 1 and 121, not all 5,856
bulk cells.

At integration exit and scheduling, native and source convergence error are
both `182.08096521710706 N` (difference zero); both remain unconverged.
The scheduler counter is 68,000 at entry and integration exit, then 68,001
after scheduling, exactly as in the source replay. Ramp is exact throughout;
damping differs at entry by `-1.554312234475219e-14` and is exact after
the first integration (`0.9995`). Inherited Case-1 scheduler means still
differ by approximately `4e-10` in their stored values. Those differences
do not alter the first Case-2 dynamic step in the measured fields.

The native display counter is 71 at first-step entry, exit and scheduling;
no Case-2 UI getter occurred before this integration. The display and
getter chronology is observed by the recorder, while the independent solver
reproduces the physical state and scheduling counter. This establishes the
Case-2 initialization and first integration branch, not its later convergence
or the 3D load cases. The native packet consists of sequential reads of
separate allocations; full thread-atomicity is not claimed.

Reproduce from repository root:

```powershell
python -B tyres/tools/compare_sport_case2_firststep.py --out tyres/output/reconstruction/sport225-case2-firststep-native-source-comparison-RECHECK.json
```

The output path must be fresh. Sources are the pinned local TGM, the retained
native packets and the local source solver; no external source was used.
