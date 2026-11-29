# Prepared terrain-candidate admission

The late candidate branch of Mod Mode `98f150`, ASM `9911bc..99125f`
(reviewed2026-11-29), maps a terrain candidate through runtime+e08 to one
contact-pool record. If its signed active index at+60 is negative, the branch
appends that pool pointer to the active list, writes the new index, and seeds
contact+c0 with the exact `c7efffffe0000000` sentinel. Admission precedes the
depth comparison. It does not initialize bristle or thermal state.

For each candidate, contact+c0 is replaced only when the candidate depth at
RDX+8 is strictly greater than the current depth (finite inputs). The selected
candidate supplies point RDX+10/18/20, normal RDX+28/30/38 and primitive
pointer RSI. The branch writes normal c8/d0/d8, primitive e8, and plane e0 as
`(pointY*normalY + pointX*normalX) + pointZ*normalZ`. An equal-depth later
candidate retains the earlier primitive and plane.

`tyres/reconstruction/runtime_collision_admission.py` implements this ordered
mutation for a complete, explicitly supplied candidate event stream, with
index/pool bounds and finite-value checks. Analytic tests cover admission,
duplicate depths, strict maximum, sentinel behavior and invalid mappings.
The other candidate branch and the upstream terrain/grid search are still
needed for a complete `98f150` reconstruction. A native entry/exit capture at
the exact admission boundary has not yet been made; the previous 52-contact
capture covers only the earlier pruning stage. The binary's unordered NaN
comparison can select a candidate; this offline implementation rejects NaN.

Source evidence: `tyres/output/reconstruction/modmode-runtime/0x14098f150.c`
and `.asm`, exact analyzed executable SHA-256
`0a4ef600332836a269c0ccdb2a293f018bc3d9ed3d3e48ac07584edb4e938460`.
