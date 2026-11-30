# Sport225 step 538: bulk rotation-history gap (2026-11-30)

## Observed boundary

The same-call ID-5 packet `tyres/output/reconstruction/sport225-first-contact-20261130-56536/` retains force entry, post-bulk, force exit, and integration exit for counter 538. The source force assembly with TGM-initialized cell rotations disagrees at the first observed post-bulk boundary (0/35,868 bitwise force components; maximum vector error 19.432700900081777 N). Seeding the remaining force stages with the **native post-bulk vector** gives 35,868/35,868 exact force components; seeding integration with the native final force gives exact position and velocity. These results locate the unresolved boundary but do not identify which bulk input or operation causes the difference.

## Native data dependency checked in retained Ghidra output

`tyres/output/reconstruction/modmode-runtime/0x1409a3cd0.c` increments the 32-bit `QSA+0x4` counter before calling `FUN_1400b82e0` with `(counter & 0x1f) == 0`. `0x1400b82e0.c` first initializes all node forces, then calls `FUN_1400ba210(param_1,param_3)`. `0x1400ba210.c` visits eight color groups and invokes `FUN_140998610` only when the flag is true, followed by `FUN_140998380` for each cell. `0x140998610.c` writes the nine rotation doubles at the start of each tetra record via `FUN_1409993b0`; `0x140998380.c` consumes those records for force production. Therefore step 538 (nonrefresh) consumes rotations most recently refreshed at **counter 512** within this test, assuming no independent reinitialization between those two calls. Current step-538 node positions cannot reproduce that historical rotation snapshot by refreshing from the current state.

For 49 profile nodes, two layers, and 122 sections, there are `122 * (49 - 1) = 5,856` bulk cells. The native cell vector is `QSA+0x168..+0x170`, with `0xbf8` bytes per cell; each cell has ten tetra records at `cell+0x108+t*0x118`, `t=0..9`. The first `0x48` bytes of each tetra record hold its rotation matrix (nine float64 values). A rotations-only snapshot is 5,856 * 10 * 0x48 = **4,216,320 bytes**; copying complete cells would be 17,942,784 bytes. The 11,956 state records already captured at each phase contain current positions and forces, but not this cell vector.

## Smallest discriminating measurement

At the same guarded ID-5, counter-538, full-mode `FUN_1400b82e0` invocation, retain:

1. The **pre-bulk initialized force vector** at `FUN_1400ba210` entry (all `node+0x00..+0x17` values, or the existing full state block). This separates initial-force error from bulk error; `force_entry` is too early because native initialization runs before `0ba210`.
2. The **prepared-cell rotation matrices** at that same entry, with the eight cell state pointers and cell-vector bounds validated against the captured node block. Preserve native section/layer/profile cell order and the eight-color order. Divide the 4.2 MB matrix snapshot into bounded packets if needed.
3. A **small verified sample of full `0xbf8`-byte cells** at the same entry to compare the TGM-rebuilt reference positions, thermal scale, gradients and Lamé coefficients. The initial Sport force call was fully exact after a refresh, which supports the implementation, but does not prove that every prepared record is still identical at step 538.

The existing post-bulk packet can then be compared to an offline replay seeded with native pre-bulk forces and native rotations while rebuilding the remaining cell fields from the exact TGM. If this matches, the residual is explained by historical rotations and/or initial-force initialization; comparing the source pre-bulk vector separately resolves the latter. If it differs, capture one selected `FUN_140998380` cell's eight node forces immediately before and after that call, plus its complete cell record, to isolate the first cell-level arithmetic discrepancy. Do not infer a bulk-law defect from the present 19.43 N diagnostic.

For **source-only** step-538 replay, the native rotations remain an oracle input until the counter-512 positions and rotation refresh are reproduced from prior source steps. A counter-512 post-refresh rotation capture would test that predecessor directly; reproducing the trajectory from step 0 additionally requires the evolving state, plane/load control, time and damping controls at the relevant step boundaries. Exact same-state force tail and one exact integrator step do not by themselves prove the 538-step history or final Patch lookup matrix.
