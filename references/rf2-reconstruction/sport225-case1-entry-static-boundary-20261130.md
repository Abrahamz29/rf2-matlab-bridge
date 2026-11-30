# Sport225 Case 1 entry: static call boundary

Inspected 2026-11-30 from retained local ModMode decompilation/assembly:
`tyres/output/reconstruction/modmode-runtime/0x14099f260.{c,asm}`,
`0x1409917e0.c`, `0x1409a44c0.c`, `0x1407dc350.c`, and
`0x1407e7a50.c`. This is control-flow evidence; no new native Case-1
call-entry observation was made.

The automated structural controller calls `9917e0` at `0x1409a05d7` when
initializing the next structural test. Its integration call is
`9a3cd0` at `0x1409a09b7`, returning to `0x1409a09bc` where the global
adaptive counter increments. The sole `9a44c0` call in `99f260` is at
`0x1409a0a04` with `R8D=0`, the flag that **does not** recompute force;
it samples the stored force norm for the adaptive controller.

The distinct UI callback `7e7a50` invokes
`9a44c0(QSA,axisymmetric,1,0)`. That third argument causes `9a44c0` to
call `0b7280` in the axisymmetric path before returning the force norm.
Consequently, UI getter calls outside `99f260` can populate Case-1 force
memory before its first integration. Case 0 showed two effective
no-refresh recomputes from the captured entry-force pattern, but their
exact callers were not traced. This static path
does **not** fix the number or timing for Case 1. The retained Case-1
packet is a successful return at local step 48,000, not an entry packet.
Keep `entry_recomputes` explicit in the Case-1 pilot/runner until a
same-invocation call-entry measurement decides it.

The controller's display counter at `controller+0x169c` is incremented
after the automated call in `7dc350`; on each eighth axisymmetric update
that same path invokes `9a4850` to expand the displayed sectors. No reset
appears between structural tests in the inspected path, so the source
Case-0 display count 20 is carried to the next controller update (21).
The adaptive globals at `0x144d1bfb0..0x144d1bfd0` are updated in
`99f260`, with no reset in the examined Case-1 initialization path.
The native Case-1 return's global counter 68,000 equals the 20,000
Case-0 steps plus 48,000 Case-1 steps, confirming the counter carry.

This supports a resumable independent Case-1 experiment with explicit
entry-force uncertainty. It does not establish same-step source/native
parity or an exact Case-1 lookup/matrix row. A bounded first-Case-1
integration-entry packet including current forces, gas/force settings,
ramp/damping and scheduler history is the decisive next native oracle.
