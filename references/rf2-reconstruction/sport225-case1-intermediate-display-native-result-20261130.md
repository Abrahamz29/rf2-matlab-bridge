# Sport225 Case-1 intermediate display expansion, native run 1 (2026-11-30)

## Capture and identity

The bounded read-only recorder
`tyres/tools/capture_rf2_sport_case1_intermediate.py` was armed on a fresh
idle tTool process with the exact one-point `sp1.tgm`. One automated UI run
produced
`tyres/output/reconstruction/sport225-case1-intermediate-display-20261130-run1/`.
Its manifest SHA-256 is
`c139649c28b6250a2b21135b1eb646981d34288e66c91fe83c0631993329f328`;
the validated `observation.json` SHA-256 is
`b765c0af1668e229010d522f3dbdef591a76de713aba094062e734b9500e70f6`.
The recorded process completed Case 0 in 20,000 integrations; Case-1 entry
and all eight 2,104,976-byte phase packets share one thread and unchanged
QSA, profile and state allocations. All packet hashes and structural gates
pass `validate_capture`. The recorder detached before Case-1 integration 4001
and the UI run was stopped.

## Native display timeline

The controller display counter at `controller+0x169c` was **18 at Case-0
success** and **20 at Case-1 entry**. The two-count increase is directly
observed between these anchor packets; the capture does not resolve its two
individual increment call sites. Its Case-1 phase values are:

| Completed Case-1 steps | Display counter, exit → scheduled | Getter count, exit → scheduled | Force error (N), exit → scheduled | Changed state rows |
| ---: | --- | --- | --- | --- |
| 2000 | 21 → 22 | 38 → 40 | 6.232693160052564 → 6.226820059586711 | 294 force only |
| 3000 | 22 → 23 | 40 → 42 | 2.6291521947200094 → 2.6267598301701733 | 294 force only |
| 3999 | 23 → 23 | 42 → 42 | 0.8447218182312635 → same | none |
| 4000 | 23 → 24 | 42 → 44 | 0.843437707493027 → 0.8421554073394373 | 294 force, 11,760 velocity and 11,760 position |

At completed step 4000 the position and velocity rewrites cover all 98
nodes in each circumferential section 2 through 121; sections 0 and 1 retain
their previous values. The maximum absolute component changes are
0.003662571997020303 m in position and 0.2507598201066262 m/s in velocity.
The 294 stored-force rows change by up to 1266.3824129765853 N; all other
state fields remain bitwise unchanged in the exit-to-scheduled interval.

A focused hook records exactly one native `0x1409a4850` call during the
step-4000 controller update: QSA counter 3999, display counter 24, caller
RVA `0x7dce3b`, and the same thread as the phase packets. The QSA symmetry
byte is 1 at entry and 0 on return; the caller subsequently restores it
before the next integration. This is direct evidence that the every-eighth
display expansion occurred at completed Case-1 step **4000**.

## Interpretation and next comparison

The source trajectory previously carried display counter 19 into Case 1,
so its fourth Case-1 display update reached 23 and did not expand at step
4000. The native entry already has counter 20. This measured one-count
entry offset explains why the source would omit the step-4000 expansion,
but it does not yet prove that this is the only cause of the later
step-5000 force-error difference. Compare a source trajectory with corrected
Case-0-to-Case-1 display chronology at steps 2000, 3000, 3999 and 4000,
including full state, damping and scheduler history, before claiming the
longer convergence trajectory is solved.

The static controller path is retained at
`tyres/output/reconstruction/modmode-runtime/0x1407dc350.c:379-384`.
The capture protocol is
`references/rf2-reconstruction/sport225-case1-intermediate-display-protocol-20261130.md`.
No external source was needed for this result.
