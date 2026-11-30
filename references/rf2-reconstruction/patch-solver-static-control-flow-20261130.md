# Patch contact solver: static control flow (2026-11-30)

## Evidence and scope

Local retained Ghidra ASM/decompilation: `tyres/output/reconstruction/modmode-runtime/0x14099f260.asm`, `0x14099f260.c`, `0x1409a3cd0.c`, `0x1409a44c0.asm`, `0x1409a46b0.c`, and `0x1400b82e0.c`. The analyzed PE SHA-256 is `f691415989272ff52276cfda631dd4cb81d723d6a6d6c3abac9768f8c95f55fa`; it differs from the installed executable SHA-256 `0a4ef600332836a269c0ccdb2a293f018bc3d9ed3d3e48ac07584edb4e938460`. Addresses below belong to the retained analysis. This is a static map, not a claim of native numerical parity for the Patch solver.

## Control-flow boundary

1. `0x1409a05d7` calls `FUN_1409917e0` to initialize the QSA state. `0x1409a05dc` begins the subsequent state/condition setup. The selected Patch test enters the solve branch when QSA `+0x258` equals the current test index (`0x14099f260.c`, around lines 255–260).
2. The branch performs **100** `FUN_1409a3cd0` steps in full three-dimensional mode (`QSA+0x00 == 0`), or **1000** in axisymmetric mode. Global `DAT_144d1bfc8` increments each step. Every fourth global step it calls `FUN_1409a44c0`, tracks mean force residual in `DAT_144d1bfb0/b8/c0`, and may reset the ramp `QSA+0x18` to `0.5` on a rising large residual or cap it at `0.75` after stagnation. These process globals mean a source-only replay needs the incoming global state as well as QSA state; the loop counter is not necessarily aligned to the selected test.
3. `0x1409a0b17` calls convergence scorer `FUN_1409a46b0`. `0x1409a0b1c` compares its return against `100.0`; `0x1409a0b24` branches to failure/return 0 at `0x1409a3be2` if below 100. Only the passing branch proceeds to completed Patch-record writes.
4. The raw record is filled from the final deformed nodes; `0x1409a1dbb` is after the sample-writing loop and before later normalization/postprocessing. See `sport225-patch-raw-capture-protocol-20261130.md` for the native pre/post capture contract.

## One dynamic step: `FUN_1409a3cd0` (`0x1409a3cd0.c`)

| Stage | State/equation |
|---|---|
| Ramp and gas | `QSA+0x18 = min(1, QSA+0x18 + 0.0002)`. If gas is not fixed (`QSA+0x40 == 0`), pressure is `(QSA+0x50 * 8.31447215 * QSA+0x58) / FUN_1409a5b20(qsa, mode)`; otherwise use `QSA+0x48`. |
| Force history | Copy each node's force `+0x00,+0x08,+0x10` to previous-force slots `+0x98,+0xa0,+0xa8`. Increment `QSA+0x04` step counter. |
| Force assembly | Full mode calls `FUN_1400b82e0(qsa, pressure, (step & 31) == 0)`; axisymmetric mode calls `FUN_1400b7280`. The last parameter refreshes an internal rotation path every 32 steps. |
| Adaptive damping | If `QSA+0x20` is enabled, derive `QSA+0x28` from the maximum squared current force, with full-mode coefficient `0.001` and base `0.9994`, floored at `0.99`. Otherwise retain the incoming damping value. |
| Integration | `dt = QSA+0x10 * QSA+0x08 * QSA+0x18`; for each axis, `v_new = (QSA+0x28)*v_old + [F_new + 0.1*(F_new-F_old)]*dt/mass`, where node `+0x48` is mass; `x_new = x_old + dt*v_new`. Node velocity offsets are `+0x18,+0x20,+0x28`; position offsets are `+0x30,+0x38,+0x40`. Axisymmetric mode additionally rotates seam copies. |
| Load controller | If target `QSA+0x90 > 0`, sum each node's contact load `+0x90` and shift plane `QSA+0x88` by `(target - sum)*3e-09` when sum is nonzero, or by `(target - sum)*3e-07` otherwise. Thus the plane may move during the solve. |

## Contact force/equilibrium entrypoints

`FUN_1400b82e0` is the full-mode force assembler (`0x1400b82e0.c`). It initializes force state through `FUN_140991540`, `FUN_140991460`, and `FUN_1400b9ea0`; calls `FUN_1400ba210` for the eight-color bulk/tetra pass (`FUN_140998610` rotation refresh, `FUN_140998380` tetra force, via direct or parallel dispatch); then adds the other structural, pressure, and boundary forces. Its final plane penalty for the sampled outer-layer node is explicit in the decompilation:

```text
penetration = QSA[0x88] - dot(node.position[0x30:0x40], QSA.normal[0x70:0x80])
if penetration <= 0: node.contactLoad[0x90] = 0
else:
    load = penetration * profileNode[0x2c8]
    node.contactLoad[0x90] = load
    node.force[0x00:0x10] += load * QSA.normal[0x70:0x80]
```

This is a normal spring-penalty force inside a nonlinear deforming structural solve. The static code here does not establish a separate tangential tyre-road friction law for the Patch calculation. Node contact load `+0x90` is also the quantity used by the plane-height controller.

`FUN_1409a44c0` scans node-force magnitudes `sqrt(Fx²+Fy²+Fz²)`, returns their **sum** in `XMM0`, and optionally writes their maximum through its fourth argument. The decompiler's apparent void return is misleading: `0x1409a4621` adds each magnitude to `XMM3`, and `0x1409a4696` moves that sum into `XMM0` before return. `FUN_1409a46b0` sets tolerance `T = (QSA+0xa88 + 8) * 0.001` in full mode, or multiplier `1e-05` in axisymmetric mode; computes `R = maxNorm + sumNorm/nodeCount`; returns `100` if `R <= T`, else `100*sqrt(T/R)`. This is the actual completion gate, distinct from the target-load controller.

## Raw-record provenance and reproduction priority

The successful branch sets the `0xb8`-byte Patch record active, stores `FUN_1409a4d50` cavity volume at `+0x88` and `FUN_1409a5b20` volume at `+0x90`, and fills per-profile sample entries at `0x1a0` stride from final outer-layer nodes. For each of the 13 surrounding sections, sample `+0x08` is final plane penetration and `+0x10` is node contact load `+0x90`; sample `+0x00` was prepared earlier from setup geometry. The raw capture at `0x1409a1dbb` must therefore be compared before downstream normalization.

Suggested order for source-only reproduction:

1. Recover the **exact initialized QSA state** and process-global residual history immediately before `0x1409a05dc` for one selected test. Include profile stiffness `+0x2c8`, gas state, target load, plane, node masses, forces and previous forces.
2. Reproduce one `FUN_1400b82e0` force call from that state, comparing node force, contact load, and gas/plane inputs against native. Isolate bulk, link, pressure, and boundary terms before judging the final sum.
3. Reproduce `FUN_1409a3cd0` stepping and `FUN_1409a46b0` score through one complete selected test; preserve floating-point operation order and process-global every-fourth-step cadence.
4. Only then reproduce the `0x1409a1dbb` raw Patch serializer and downstream normalization. A matching raw sample alone does not prove internal force or equilibrium parity.
