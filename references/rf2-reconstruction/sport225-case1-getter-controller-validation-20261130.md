# Sport225 Case-1 first display getter controller validation (2026-11-30)

This source capture starts at historical counter 19. A matched 20,000-step
native run subsequently measured Case-1 entry counter 22. Both first
display updates are non-expanding, so the force parity reported here remains
valid. See `sport225-case0-success-display-counter-source-fix-20261130.md`
for the measured entry and expansion timing.

## Scope and evidence

The installed rFactor 2 1.1.3.4 native same-run packet is
`tyres/output/reconstruction/sport225-case1-first-display-20261130-run1/`
(manifest SHA-256 `91820642254a3eea5b17edf70e2340d73372162ca39f6e7cc48ff09bc72fc44f`).
It brackets Case-1 integration exits and subsequent scheduler/UI phases at
steps 999, 1000 and 1001. The source starts independently from its completed
Case-0 checkpoint and the same TGM; it never loads a native Case-1 state.

The native exit-to-scheduled interval after step 1000 has two UI convergence
getter calls and changes exactly 294 active/neighbor stored-force triples.
Positions and velocities do not change during that interval. The source
controller in `tyres/tools/solve_sport_case1_bounded.py` now invokes the
existing `assemble_axisymmetric` twice after each 1000-step display update,
at fixed positions and velocities, with rotation refresh disabled. The
second call carries forces, contact magnitudes, feedback and bulk records
from the first. The force kernels, integration step and adaptive scheduler
were not modified.

## First-boundary comparison

The bounded source capture includes all 11,956 state records at integration
exit, scheduler, and after the display/getter boundary. The comparison is
phase aligned against the retained native packet:

- Corrected source capture:
  `tyres/output/reconstruction/sport225-case1-source-boundary1000-getters-20261130-v2/`
  (manifest SHA-256 `94d2a402fce27e3f85c2768243bb95bc4e157dbc33f4f7e8f2c14cec4e4f72f7`).
- Phase comparison:
  `tyres/output/reconstruction/sport225-case1-boundary1000-getters-comparison-20261130-v2.json`
  (SHA-256 `69e337a53005ecbed2f238110c08908839054317f526bebb34c72718ae6ed209`).

| Completed step and source phase | Native phase | Stored forces equal | Positions equal | Velocities equal | Force error |
| --- | --- | ---: | ---: | ---: | --- |
| 1000 scheduled, before getter | scheduled | 11,662/11,956 | 11,956/11,956 | 11,953/11,956 | differs |
| 1000 after display and two getters | scheduled | **11,956/11,956** | **11,956/11,956** | 11,953/11,956 | **exactly 14.714405615580906 N** |
| 1001 integration exit | exit | **11,956/11,956** | **11,956/11,956** | 11,953/11,956 | exact |
| 1001 scheduler | scheduled | **11,956/11,956** | **11,956/11,956** | 11,953/11,956 | exact |

The three velocity differences were present before the getter and are at most
`2.7755575615628914e-17 m/s` in the first boundary packet. No new position
or velocity differences appear at the getter or next integration. This is
same-condition, same-step parity for the first periodic force refresh and its
immediate consequence, not evidence for the entire convergence trajectory.

## Remaining boundary

The retained native step-5000 scheduled force error is
`0.9507955670732188 N`. Its earlier source comparator used a controller
without these periodic getter calls, so that comparison cannot establish the
new source trajectory. A fresh source run from the Case-1 entry is needed.
Display expansion at later eighth display updates, later force
refreshes, completion and lookup reduction remain separate checks.

The first UI-getter replay and static call path are described in
`sport225-case1-getter1000-source-replay-20261130.md`; the native packet
protocol is in `sport225-case1-first-display-native-result-20261130.md`.

Reproduce the source capture and comparison from retained inputs:

```powershell
python -B tyres/tools/capture_source_sport_case1_boundary1000.py --out tyres/output/reconstruction/sport225-case1-source-boundary1000-getters-20261130-v2 --getter-refresh
python -B tyres/tools/compare_sport_case1_boundary1000.py tyres/output/reconstruction/sport225-case1-first-display-20261130-run1 tyres/output/reconstruction/sport225-case1-source-boundary1000-getters-20261130-v2 --out tyres/output/reconstruction/sport225-case1-boundary1000-getters-comparison-20261130-v2.json
```

Both output paths must be fresh when reproducing. Python syntax checks and
the full bounded capture/comparison completed successfully.
