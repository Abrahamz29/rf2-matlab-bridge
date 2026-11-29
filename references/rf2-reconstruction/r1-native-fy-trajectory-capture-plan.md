# Bounded native R1 Fy trajectory capture

Prepared 2026-11-29 from the retained ModMode 0x14099f260 and 0x1409a3cd0
code, plus the existing idle QSA snapshot and controller-global readers.
No native process was attached for this preparation.

## Purpose and exact boundary

The offline R1 Fy run has reached 600 full-state steps but has no native
multistep parity. The new opt-in recorder captures the first full-state Fy
block of the **first QSA operating point**. The step function receives
QSA=RCX and the axisymmetry flag=DL. Its native step counter at QSA+4 starts
at UINT32_MAX; the body increments it before force evaluation. The counter's
low five bits select bulk rotation refresh. The outer 0x14099f260 controller
updates the global adaptive history after each 0x1409a3cd0 return, every
fourth step. Capturing at the *next* step entry thus includes both the
previous integration result and its completed controller update.

The recorder retains four entry epochs at step ordinals 0, 1, 4 and 32.
They represent the native state before step 1, and after steps 1, 4 and 32.
The first and 32nd step cross rotation-refresh boundaries because the new
counter becomes 0 and 32 respectively. All four are inside one native
100-step Fy batch; the recorder detaches after the 33rd entry.

`capture_rf2_fy_trajectory.py` first requires an idle tTool with the exact
R1 TGM (SHA256 `df045992c91ef8b4a930b77081d1c87b0a857bf767910ddc573de2ada73655e1`)
and exact ModMode executable (SHA256
`0a4ef600332836a269c0ccdb2a293f018bc3d9ed3d3e48ac07584edb4e938460`).
It reuses the proven UI-chain QSA snapshot for the loaded 69-node profile,
state dimensions and named scheduler globals. After arming, a separate UI
action must start native automated analysis. This file does not do that.

At the Fy hook the script checks:

- exact entry prologue at RVA 0x9a3cd0, QSA pointer, non-axisymmetric flag,
  QSA+0x258=3, two layers, expected sections, and fixed pressure;
- same thread and state/profile allocations, exactly `69*2*sections` state
  records (28,980 for R1's 210 sections), each 0xb0
  bytes; this bound is derived from the gated loaded profile;
- exact current step counters `UINT32_MAX,0,3,31`, Fy load equal to
  `40*TotalMass`, zero other selected force axes and zero selected torque;
- all 69 outer profile triples still equal the preflight R1 profile.

Each epoch contains one 0x2a0-byte QSA header, total/ring mass, the bounded
state vector, display counter and five named adaptive globals. The start
epoch additionally stores the 69 static profile records. The bridge accepts
only the four ordered phases, caps each packet at 5.3 MB, writes raw payloads
and range metadata exclusively through temporary-file rename, and unloads
the script/detaches on completion, failure or timeout. The Python decoder
rechecks raw hashes, byte spans, pointers, profile, load, step counters,
finite state and unchanged controls. The raw records retain force, velocity,
position, mass, previous-force, contact and other native per-node bytes for
an independent replay; the compact observation reports only summary values.

The exact recorder entry is:

```powershell
python tyres/tools/capture_rf2_fy_trajectory.py PID tyres/cache/tgm/BFGoodrich_g-ForceR1_205-50-R15x7__df045992c91e.tgm --out FRESH_DIRECTORY --timeout 7200
```

The four raw packets together are about 20.6 MB for R1. The preflight
snapshot is separate. A timeout, interruption or wrong phase leaves only
partial raw files, without a completed `observation.json` or `manifest.json`.

## Comparison after a successful capture

1. Rebuild fresh R1 source static geometry/material/link/bulk data for the
   captured P/T/omega² operating point. Use the captured start position,
   velocity, force history, ramp, damping, controller globals and QSA controls
   as the **same-state** dynamic starting condition. The first step refreshes
   bulk rotations; do not substitute a previously captured, later rotation.
2. Run the offline step and adaptive update unchanged. Compare all 28,980
   node positions, velocities, forces and previous-force fields at native
   steps 1, 4 and 32, plus ramp, damping, adaptive history and counter. Keep
   floating-point phase/rounding and the native force-buffer epoch explicit.
3. If the first divergence appears, compare the existing force-stage kernels
   on that exact prior state. Only after this parity gate should further
   offline Fy integration be treated as predictive of native convergence.

The recording alone does **not** establish trajectory parity, Fy equilibrium,
My completion, or a new 6×6 matrix. It also cannot certify that the hooked
native run exactly matches an earlier independent offline initialization;
the captured start state is what provides a controlled common initial state.
The hook changes timing and may affect wall-clock performance, though the
QSA integrator is step-controlled rather than frame-time driven.

Targeted preparation checks: three synthetic schema/admission tests;
`node --check` for recorder and bridge; `python -m py_compile` for the host.
The live capture and same-state offline replay remain the next measured gate.
