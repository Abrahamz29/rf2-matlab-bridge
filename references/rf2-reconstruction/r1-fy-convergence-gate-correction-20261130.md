# R1 Fy convergence gate: corrected controls and next discriminating sample

Reviewed 2026-11-30 against the Ghidra/REA ModMode analysis
`tyres/output/reconstruction/modmode-runtime/0x1409a46b0.c`,
`0x1409a44c0.asm`, `0x14099f260.c/.asm` and `0x1409a3cd0.c` of the installed
EXE SHA-256
`0a4ef600332836a269c0ccdb2a293f018bc3d9ed3d3e48ac07584edb4e938460`.
The native R1 full-grid eight-barrier capture is
`tyres/output/reconstruction/r1-qsa-fy-batch-progress-v3-20261130/`, with
TGM SHA-256
`df045992c91ef8b4a930b77081d1c87b0a857bf767910ddc573de2ada73655e1`.
This is a different TGM/run from the later **one-point** R1 stopped snapshot.

## A concrete failed pass at the closest captured barrier

`9a46b0` checks `maximum node-force norm + mean node-force norm` against
`(total mass + 8)*0.001` for the full Fy state. `99f260` performs the check
only after a complete 100-step batch; its `COMISD`/`JC` path returns without
saving the test if the score is under 100. At native step 722799, the raw
`batch0.bin` SHA-256
`1c23b46b81bbef38f63da8e5d306372d2f2161f12635ffe7fbb9b187cc9b1f98`
gives maximum `0.16105407431081847 N`, mean `0.009088942048452477 N`,
combined `0.17014301635927095 N` and threshold
`0.01640996890820712 N`. The combined error is 10.3683 times the native
threshold. **Mean alone is below threshold** (55.39% of it), but the worst
node makes the native test fail. With that mean, maximum would have to fall
below `0.007321026859754644 N`, 22.00 times smaller than observed.

Direct decoding of all 28,980 force vectors locates the maxima at successive
barriers 722799, 722899 and 722999 at state indices 9318, 9455 and 9040:
sectors 67/68/65, outer layer, profile nodes 3/2/1. Thus the near-miss is
an edge-localized, moving maximum, not merely a high global mean. This is a
localization, not proof that a specific bead link or anchor creates it.

## Corrected QSA control fields

The original barrier decoder labeled QSA+0x10 as `ramp` and QSA+0x18 as
`damping`. The native step code reads/writes QSA+0x18 at
`0x1409a3d2e/0x1409a3d63`, increments it by **0.0002**, caps it at 1, and
multiplies the step time by it at `0x1409a3fd9`; this is the time-step ramp.
QSA+0x10 is the user DT multiplier, constant 0.13 across the eight raw
packets. QSA+0x28 is the actual adaptive velocity damping (`0x1409a3fca`);
raw values at barriers
723099 and 723199 are `0.99` and `0.9993326827114547`.
The corrected decoder exposes `user_dt_multiplier`, `ramp` and `damping`
from +0x10, +0x18 and +0x28, respectively. The historical
`observation.json` retains its original labels for provenance; the source
packets and computed force criterion did not change.

The ramp went from `0.854399999999961` at step 723099 to
`0.5175999999999981` at step 723199. The scheduler contains a path that
resets it to 0.5 (`0x1409a0a3d`) when a four-step mean-force sample exceeds
1000 and the previous two samples rise. Under that inspected path, the endpoint value
equals 0.5 plus **88** later increments, placing the most recent reset
after the twelfth step of this batch: QSA step **723111**, global adaptive
counter **846112**. This timing is an inference; the intermediate samples
were not captured. The observed barrier at 723099 had mean 271.887 N, so
the reset trigger cannot be established from that endpoint alone.

## Smallest next native measurement

In a future equivalent late Fy excursion, capture three consecutive
four-step scheduler samples spanning the first 12 steps after the selected
100-step barrier. The historical coordinates would have been QSA steps
**723103, 723107 and 723111**. Capture the scheduler's already computed
mean-force value, its two
previous values, QSA+0x18 before/after the condition, and global counter.
This small scalar sequence tests the inferred reset without another full
5.1-MB force buffer at every integration step. Separately, the only valid
witness that Fy has satisfied the unchanged completion criterion is a
same-return `9a46b0` packet with finite `MAX+MEAN <= 0.0164099689 N`,
followed by the `99f260` success return/test transition. A stopped-state
snapshot or a mean-only value cannot establish that event. Eight barriers
and the one-point stopped snapshot do not prove permanent nonconvergence.
