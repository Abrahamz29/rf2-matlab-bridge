# Sport225 Case 2: display and getter control-flow audit

Inspected 2026-12-04. Static evidence is the retained installed-ModMode
`tyres/output/reconstruction/modmode-runtime/0x14099f260.c`,
`0x1407dc350.c`, `0x1407e36e0.c`, `0x1407e7a50.c`, and
`0x1409a44c0.c`; their capture/executable identity is in
`references/rf2-reconstruction/modmode-runtime-capture.json`.
Runtime evidence is the validated same-process Sport225 Case-0/1/Case-2
first-step capture
`tyres/output/reconstruction/sport225-case2-firststep-display69-20261201-run3/`.
This is an audit of the existing artifacts, not a new native execution.

## What is shared by Cases 1 and 2

At `99f260.c:256–323`, an already selected structural test takes **1,000**
integration steps per controller call when QSA is axisymmetric, increments the
process-global adaptive counter at each step, samples force every fourth
global step, then calls `9a46b0` for completion. The branch is keyed by the
selected QSA test ID and mode, not by a special Case-1 or Case-2 loop. Both
tests use the axisymmetric mode; Case 2 changes the applied load to Mx.
`7dc350.c` calls `99f260` once per running-controller invocation and returns
early while it reports incomplete. Thus the fixed batch and success gate used
by the source Case-2 solver follow the same native branch as Case 1.

`7e36e0.c:951–952` registers the **Convergence Criteria** display getter
`7e7a50` for the general Quasi Static Testing UI group, without a test-ID
condition. `7e7a50` calls `9a44c0` with `recompute=1`; `9a44c0` calls the
axisymmetric force assembler in that mode. Such a getter can therefore change
stored forces before the next integration. This static path establishes the
*possible effect*, but it does not prescribe two getter calls per block or
their order relative to a particular render frame.

The run3 `observation.json` contains **136** getters in **68** distinct
`(test ID, QSA step, display counter)` buckets, exactly two in each bucket.
They cover 20 Case-0 and 48 Case-1 UI states: Case-0 display 1–20 and Case-1
display 22–69. Two more getters occur under the *old* Case-1 ID at display 70
after Case-1 success. Case-2 setup exits at display 70, its first integration
enters at display 71, and **zero** Case-2 getters occur before that first
integration. These observations support the Case-1 replay policy and the
Case-2 first-step replay. They do **not** observe a Case-2 post-1000 display
boundary. The source Case-2 solver's subsequent one display update and two
force-only getters every 1,000 steps remain an explicitly unverified
carryover, even though the same UI callback is registered.

## Minimal decisive native bracket

Use the same pinned one-point Sport225 TGM and installed executable, one fresh
tTool process and one automated invocation through Cases 0–2. Bind the QSA,
controller, thread and global scheduler as in the validated first-step
recorder. At the **first Case-2 1,000-step boundary**, retain:

1. Integration exit at local step 1,000 (`QSA+4=999`), before display/old
   force getter effects, with full node state, contact magnitudes, selected
   bulk rotations, scheduler and controller display counter.
2. The display update and every `7e7a50` getter entry/return. Record the
   getter's test ID, `QSA+4`, display counter, thread and global counter;
   bracket each `9a44c0(recompute=1)`/`b7280` force assembly with active
   force vectors, preserving call order. Do not infer the force effects from
   the getter count alone.
3. The next `9a3cd0` integration entry (local step 1,001), which is the
   scheduled state after UI work. Confirm global counter 69,000 and the
   retained force/contact state before that integration mutates it.

If this bracket matches the source, retain later scheduled/exit pairs around
10,000 and 20,000 steps and the genuine `99f260` return value 1 for Case 2.
The existing separate native result reports Case-2 success after 30,000 local
steps/global counter 98,000; a new recorder must gate on the actual successful
return rather than assume that count. Compare the source and native residual,
all active force rows, positions/velocities, contact, adaptive globals,
display counter, selected bulk rotations and resulting Case-2 matrix slots
`C[3,0]` and `C[3,3]`. The saved record appears only after the native
completion gate. A final matched Case-2 state is then the defensible handoff
for Case 3.

Sources are the pinned local binary exports and retained runtime packets; no
external source was used.
