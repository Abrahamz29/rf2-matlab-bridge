# R1 same-call six-row broadphase recorder

Prepared 2026-11-30 from the retained installed-build disassembly
`tyres/output/reconstruction/modmode-runtime/0x14098f150.asm`, the existing
read-only combined terrain recorder and the earlier
`collision-bucket-capture-plan.md`. The retained analysis PE SHA-256 is
`f691415989272ff52276cfda631dd4cb81d723d6a6d6c3abac9768f8c95f55fa`;
the installed executable and stock R1 TGM hashes are required by the runner.
No native attachment was made during preparation.

`capture_r1_broadphase_chain.py`, its separate Frida script and Node bridge
retain the validated `9ac770` → `98f150` → `aac590` prefix in one selected
single-step invocation. Three additional code signatures at `9907c9`,
`9908c4` and `990a66` were checked against the retained PE. The script
requires the same runtime, thread, frame, caller and terrain throughout.
After the corrected 49-slot grid it captures:

1. The updated segment-BVH header, at most 2,048 32-byte nodes, both
   504-entry uint16 maps and inverse row spacing. Its maximum raw size is
   67,600 bytes; it does not read an unbounded allocation.
2. Six ordered binary32 24-byte row queries and their native `aaac90`
   uint32 results, including valid empty lists. Each row retains its native
   binary64 Z origin and only the 48-byte segments referenced by returned
   mapped IDs. The row maximum is 26,240 bytes. Sparse mapped IDs are
   allowed up to the explicit 4,095 capture ceiling; larger IDs fail closed.
3. Six ordered bucket start/end slabs and their used uint32 entries, at most
   12,192 bytes per row. The decoder verifies offsets, source addresses,
   pointer slabs, IDs, SHA-256 hashes, phase order and same-call identity.

The original eight prefix packets, one BVH packet and twelve row packets
are emitted only after all six rows complete. The bridge saves each fresh
packet atomically, enforces byte ceilings, and detaches on success, failure
or timeout. A source comparison can then consume these exact intermediate
arrays; the recorder itself labels them **native observations**, not a
source-driven force result. The grid candidate, primitive ranking, active
contact admission and multistep force path are outside this first slice.

After an idle stock R1 tTool instance is loaded and the parent coordinates
one step, arm:

```powershell
python tyres/tools/capture_r1_broadphase_chain.py PID tyres/cache/tgm/BFGoodrich_g-ForceR1_205-50-R15x7__df045992c91e.tgm --out FRESH_DIRECTORY --timeout 60
```

Wait for `ARMED bounded R1 precontact and terrain producer` before pressing
`Run Single Timestep` once. The existing default flat-terrain call may
produce six empty rows; that is still a valid capture but cannot validate
nonempty traversal or bucket arithmetic. A later force-bearing scenario
with at least one nonempty row is required for that comparison. Synthetic
zero/nonzero row fixtures, source query construction, sparse segment lookup,
and tamper checks passed six targeted tests;
Python/Node syntax and static signatures were checked. No native result is
claimed for this new recorder yet.

For a completed capture, run the separate source comparison:

```powershell
python -B tyres/tools/compare_r1_broadphase_chain.py FRESH_DIRECTORY tyres/cache/tgm/BFGoodrich_g-ForceR1_205-50-R15x7__df045992c91e.tgm --out FRESH_REPORT.json
```

The report checks each native query, ordered BVH result and bucket row
against the source reconstruction. Bucket comparison uses the captured
native candidate IDs so that an earlier BVH mismatch cannot mask an
independent bucket arithmetic mismatch. Empty rows only establish empty-row
behavior; they cannot validate nonempty candidate traversal or admission.

## Earlier native attempt (2026-11-30)

A fresh tTool launch via Computer Use hung before a new window appeared and
was interrupted. A read-only process/window check still found exactly the
eleven pre-existing tTool instances; no new PID or recorder was active, and
no old process, loaded TGM or physics state was changed. This attempt produced
no native packet. The later successful capture below used a verified idle
existing R1 instance.

## Same-call native capture and source comparison (2026-11-30)

The parent verified that the existing idle tTool process 8848 had the exact
stock R1 profile and TGM SHA-256
`df045992c91ef8b4a930b77081d1c87b0a857bf767910ddc573de2ada73655e1`.
It armed the bounded recorder, observed `ARMED`, and triggered exactly one
Realtime single step. The recorder completed successfully at
`tyres/output/reconstruction/r1-broadphase-chain-20261130-2236/`. PID 8848
identifies that capture only and must not be reused as a future identity gate.
The installed executable SHA-256 is
`0a4ef600332836a269c0ccdb2a293f018bc3d9ed3d3e48ac07584edb4e938460`.
The manifest SHA-256 is
`746c7ccb3f364357ea878e7daf192e06b5222495a715e07c3252bec64e69b75c`.

The same selected `9ac770`/`98f150` invocation captured two terrain triangles,
the corrected 49-point grid, the updated 495-node segment BVH and both maps,
all six binary32 row queries, the ordered `aaac90` returns, and the six bucket
slabs. The raw packet validator passed its phase, range, size, hash, thread,
runtime and caller checks. All six native `aaac90` result lists and all six
bucket sets were empty, so this run does not exercise nonempty traversal.

`compare_r1_broadphase_chain.py` was run against these exact packets and the
stock R1 TGM. Its ignored report is
`tyres/output/reconstruction/r1-broadphase-chain-20261130-2236-parity.json`.
All **6/6 query boxes match bytewise**. Empty native and source bucket sets
match for **6/6 rows when conditioned on the native returned indices**. The
original source `query_segment_bvh` returned 229 IDs for row 2 and 301 for
row 3 because it mistakenly compared X/Z. Installed-code disassembly shows
that `aaac90` compares X/Y. After correcting that axis, the same captured
BVH and queries return six empty source lists, **exactly matching all six
native lists**. All query boxes remain byte-exact. The captured BVH root has
Y interval `[-0.0105720200, 0.5862094760]` metres, while every query's
maximum Y is `-9.999999843067494e16` metres, so the root is rejected before
any leaf. The all-empty capture cannot validate nonempty output ordering or
bucket arithmetic. No contact-list or whole-force parity follows. Detailed
correction: `r1-broadphase-xy-axis-correction-20261130.md`.
