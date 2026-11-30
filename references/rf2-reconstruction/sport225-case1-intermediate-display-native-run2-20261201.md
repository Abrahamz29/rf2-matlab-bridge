# Sport225 Case-1 intermediate display, native run 2 (2026-12-01)

## Retained raw capture and validation

The same bounded recorder used for native run 1 produced all raw packets for
`tyres/output/reconstruction/sport225-case1-intermediate-display-20261201-run2/`.
Its initial offline validation stopped because the old validator allowed
position/velocity rewrites only at completed step 4000. The raw capture had
already detached normally with `completion.json`, so no new native run was
needed. The validator now derives the expected expansion from the **measured**
scheduled display counter being divisible by eight and checks the corresponding
position/velocity rewrite. Both run 1 and run 2 validate with this rule.

The raw-only run 2 was finalized offline with `finalize_existing_capture`,
which checked executable/TGM identity and every retained packet before writing
`observation.json` and `manifest.json`. Manifest SHA-256:
`82e2f7120c0480788a36a6dfe628ebd47e3b86eda1f044a1c86664bfda3bfd8a`;
observation SHA-256:
`6d5e6a984fd4854022d157400f95eb38ad79dfbeeaaa43679f70e87f789d7d3d`.
Case 0 completed 20,000 integrations; Case-1 entry and all eight full phase
packets share one thread and unchanged allocations.

## Display phase and trajectory

Run 2 has controller display counter **20 at Case-0 success** and **22 at
Case-1 entry**. Run 1 had 18 and 20 respectively. The two-run difference
persists in Case 1 and shifts the every-eighth expansion by 2,000 local
steps. Each run's two-count success-to-entry rise is observed, but the
individual increment call sites were not captured.

| Completed Case-1 steps | Display counter, exit → scheduled | Getter count | Force error (N), exit → scheduled | Force / velocity / position rows changed |
| ---: | --- | --- | --- | --- |
| 2000 | 23 → 24 | 44 → 46 | 6.3347465695206076 → 6.328773023226305 | 294 / 11,760 / 11,760 |
| 3000 | 24 → 25 | 46 → 48 | 3.029275743693322 → 3.0273845234813512 | 294 / 0 / 0 |
| 3999 | 25 → 25 | 48 → 48 | 1.678433704566892 → same | 0 / 0 / 0 |
| 4000 | 25 → 26 | 48 → 50 | 1.677466112136476 → 1.6764992661350941 | 294 / 0 / 0 |

At completed step 2000 the position/velocity rewrite covers all 98 nodes in
each circumferential section 2 through 121. The largest absolute component
changes are 0.002621770925986977 m in position and 0.6601247346852062 m/s
in velocity. The force rewrite reaches 1258.6521247816272 N; all other node
fields remain bitwise unchanged in that exit-to-scheduled interval.

The focused `0x1409a4850` hook in this recorder only watches QSA counter
3999. Run 2 has no call at that counter, as expected from its display counter
26 at step 4000. The step-2000 expansion is established by the measured
counter 24, the full position/velocity rewrite and the retained static
controller path at
`tyres/output/reconstruction/modmode-runtime/0x1407dc350.c:379-384`;
this capture did not directly bracket the step-2000 `0x1409a4850` call.

## Consequence

The display phase is a measured per-run initial condition, not a constant
deducible from the TGM alone. Comparisons of native and source convergence
must align the **Case-1 entry display counter** and the resulting expansion
schedule. Run 2's damping at completed steps 3000, 3999 and 4000 is
0.9928980742570405; its step-4000 scheduled force error is
1.6764992661350941 N. A direct run-1/run-2 packet comparison finds all
11,956 Case-1 entry force, velocity and position triples bitwise identical,
despite entry display counters 20 and 22. By the step-2000 integration exit,
only 11,662 of 11,956 triples remain bitwise equal in each of those three
fields, **before** run 2's step-2000 expansion. Thus the counter offset
identifies an expansion-schedule difference but does not alone explain the
earlier trajectory split. Uncaptured bulk/contact or controller state and
the intervening UI-getter schedule remain possible causes. This run does
not establish the full later trajectory or any lookup value.

All evidence and static anchors are local project artifacts; no external
source was used.
