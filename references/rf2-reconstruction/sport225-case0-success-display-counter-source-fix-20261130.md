# Sport225 Case-0 success display-counter alignment (2026-12-01)

Status: measured for the matching 20,000-step native branch. An earlier
18,000-step branch has different display-counter timing and is kept separate.

## Evidence and interpretation

The completed independent source Case-0 checkpoint
`tyres/output/reconstruction/sport225-case0-source-current-20261130.checkpoint/`
stores 20,000 completed steps and controller display counter 19. The source
Case-0 runner stops as soon as the success criterion is met, before calling
its periodic display update. Its Case-1 initializer formerly copied 19.

Retained installed-build decompilation at
`tyres/output/reconstruction/modmode-runtime/0x1407dc350.c` shows the
controller's `0x14099f260` success path advancing the test ID and then
reaching the shared display-counter update. At lines 379-384, a nonzero QSA
symmetry flag increments controller offset `+0x169c`, including after Case-0
success. The update calls `0x1409a4850` only when the new counter is divisible
by eight. Static control flow shows the success path reaches a display tick,
but it does not by itself establish the complete entry counter; the matched
native capture below supplies that value.

The first native recorder at
`tyres/output/reconstruction/sport225-case1-intermediate-display-20261130-run1/`
(manifest SHA-256
`c139649c28b6250a2b21135b1eb646981d34288e66c91fe83c0631993329f328`)
directly observed controller counter 18 at Case-0 success and counter 20 at
Case-1 entry. It also observed native counter 23→24 and display expansion at
Case-1 step 4,000. **This native run completed Case 0 at step 18,000** and
cannot validate the separate 20,000-step branch.

A matched fresh native recorder at
`tyres/output/reconstruction/sport225-case1-intermediate-display-20261201-run2/`
(manifest SHA-256
`82e2f7120c0480788a36a6dfe628ebd47e3b86eda1f044a1c86664bfda3bfd8a`;
observation SHA-256
`6d5e6a984fd4854022d157400f95eb38ad79dfbeeaaa43679f70e87f789d7d3d`)
completed Case 0 at step 20,000. It directly measured display counter 20
at Case-0 success and 22 at Case-1 entry. At Case-1 step 2,000, it measured
counter 23→24 and display expansion; later steps 3,000 and 4,000 move 24→25
and 25→26 without expansion. Its Case-1 entry force, velocity, position and
mass vectors are bit-identical to the earlier 20,000-step native getter run
across all 11,956 state rows. The matching branch therefore has measured
entry counter 22 and first display expansion at step 2,000.

The source `tyres/tools/solve_sport_case1_bounded.py` now aligns its
20,000-step completed Case-0 checkpoint counter 19 to the measured native
Case-1 entry counter 22. It gates on the captured native success20/entry22,
matching executable and TGM hashes, and the native manifest/observation
digests. Case-1 checkpoint provenance records source19, native20→22 and the
native evidence digests, so older counter-19/20 checkpoints cannot be
silently resumed. The source 19→22 alignment does not identify all native
intervening tick phases. No Case-0 solver, force kernel or integration logic
changed.

With counter 22 on entry, the first Case-1 display update after step 1,000
reaches 23 and does not expand. The second update after step 2,000 reaches
24 and expands, matching the native 20,000-step schedule. The older source
counter-19 trajectory first expanded at step 5,000 and the experimental
counter-20 trajectory at step 4,000; both are superseded for the matched
20,000-step branch. The native step-2,000 exit force-error scalar
`6.3347465695206076 N` equals the old source's pre-display value exactly;
the scheduled native scalar after expansion is `6.328773023226305 N`.
That scalar check does not establish full-state parity through expansion.

## Verification

`_source_start(0)` returned display start and provenance value 22 with
global adaptive counter 20,000. Its provenance contains the source19/native
success20/native entry22 transition and the native manifest/observation
digests. The historical counter-19 first-getter replay remains a valid
force-only result: its first display update is non-expanding. The display
expansion unit tests passed (3 tests). A fresh 1,001-step source capture with
start counter 22 passed separately below.

The measured-entry counter-22 independent source capture
`tyres/output/reconstruction/sport225-case1-source-boundary1000-getters-measured22-20261201/`
has manifest SHA-256
`e22c79483a2f8c1e3b866ac00713c811e5de8338d4c0d8f20402a6c46c3230d1`.
Its first Case-1 display update moves 22→23 without expansion and rewrites
exactly 294 force rows after two getter reassemblies. The phase comparison
against the retained native 20,000-step first-display packet is
`tyres/output/reconstruction/sport225-case1-boundary1000-getters-measured22-comparison-20261201.json`
(SHA-256
`50688e64f5fdfae5b40c77caa8527cbbde6e26c7f3b535c315ddbc2598c7d9ff`).
At source step 1,000 after the display/getters and step 1,001 exit/scheduler,
all 11,956 stored-force triples and positions are bit-identical to native;
the force-error scalar is exact at each phase. Three velocity triples retain
the previously observed at-most `2.7755575615628914e-17 m/s` component
difference. This validates the first display boundary for the measured
20,000-step entry counter; the 2,000-step expansion and later trajectory
remain to be checked by a fresh source run.

The earlier experimental counter-20 independent source capture
`tyres/output/reconstruction/sport225-case1-source-boundary1000-getters-success-tick-20261130/`
has manifest SHA-256
`573166bce80a24c50600dd36247c0dff5e8b4a661ebe799f161c153c15311010`.
Its first Case-1 display update moves counter 20→21, changes no positions
or velocities, and changes exactly 294 force rows after the two UI-getter
reassemblies. The phase comparison with the retained native first-display
packet is
`tyres/output/reconstruction/sport225-case1-boundary1000-getters-success-tick-comparison-20261130.json`
(SHA-256
`f51762c5bd2e1bed12614edf03923bcbd8958a7aff301e2dfdc081eeea4af2a0`).
At source step 1,000 after the display/getters and at step 1,001 exit and
scheduler, all 11,956 stored-force triples and positions are bit-identical
to native; the force-error scalar is exact at each phase. Three velocity
triples retain the prior `2.7755575615628914e-17 m/s` maximum component
difference. Since the source counter 19→20, 20→21 and measured-entry 22→23
first display updates are all non-expanding, this force parity could not
distinguish their later display schedules.

Reproduce the measured-entry counter-22 first-boundary capture with fresh output paths:

```powershell
python -B tyres/tools/capture_source_sport_case1_boundary1000.py --out tyres/output/reconstruction/<fresh-source-output> --getter-refresh
python -B tyres/tools/compare_sport_case1_boundary1000.py tyres/output/reconstruction/sport225-case1-first-display-20261130-run1 tyres/output/reconstruction/<fresh-source-output> --out tyres/output/reconstruction/<fresh-comparison>.json
```

## Hidden-state audit around step 1,000

`tyres/tools/compare_sport_case1_hidden_boundary.py` reads the retained native
first-display packet and measured counter-22 source capture without starting tTool. Its
report is
`tyres/output/reconstruction/sport225-case1-hidden-boundary-measured22-comparison-20261201.json`
(SHA-256
`d401e6428147e3c2664aef56263b6547e2763c864c139e86543ea235f8eef6aa`).
At step 1,000 exit, step 1,000 after the two display getters, and step 1,001
exit/scheduler, all 11,956 per-state contact magnitudes and masses are
bit-identical between native and source. QSA plane offset, width parameter,
both patch-force feedback values, ramp and damping are bit-identical in all
four phases. Native QSA symmetry is enabled throughout. Across the native
step-1,000 exit-to-scheduled interval, none of the per-state contact values
or the other state bytes at offsets `+0x50..+0x8f` changes. The source bulk
rotation and static-coefficient checkpoint data also do not change during
its two getter calls.

These observations rule out a first-boundary contact/feedback/control scalar
mismatch in the captured fields. They do not compare native bulk-cell or
tetrahedral rotation records, because the native first-display packet did not
retain those allocations. First compare the fresh measured-entry source trajectory
at step 2,000. If a mismatch remains, bracket its first step and capture the
read-only group pointers plus the active/adjacent-sector bulk-cell records
before and after that assembly. The existing step-512 bulk recorder establishes
the native cell size (`0xbf8`) and eight-group layout; a new bounded capture
can reuse its identity and format checks. No causal claim about the later
force-error drift follows from the present hidden-state parity.
