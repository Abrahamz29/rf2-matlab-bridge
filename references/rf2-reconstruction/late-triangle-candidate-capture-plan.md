# Minimal observation point for the late aab010 producer

2026-11-29, retained98f150 ASM991106..991295. No new live attachment or runner
edit. Six empty aaac90 rows are now observed in a force-bearing invocation;
the next independent candidate source is the subsequent triangle loop.

## Proven native control/data path

Runtime da0..da8 is the active triangle-pointer sequence; count=(end-begin)/8.
If empty,99111d jumps99129b and no late producer runs. Otherwise R14 is the
triangle ordinal and RSI is pointer[ordinal]. RSI0/4/8 are three uint32 vertex
indices. R15 is the terrain object, whose98 field gives the vertex allocation.
Vertex data has40hex stride; positions supplied to aab010 begin at+18hex.
At99117c, the native arguments are:

- RCX=runtime+de8, the collision geometry structure.
- RDX/R8/R9=three actual vertex-position pointers, each three doubles.
- [RSP+20]=runtime+db8, output vector descriptor pointer.

Immediately before call,99116d..991170 resets output.end=output.begin.
At **RVA991181**, immediately after return, output begin/end are runtime
db8/dc0. The native loop derives recordcount=(end-begin)/40hex at991184..99118b.
Each64byte record is pool index uint32 at0, depth double8, point xyz10/18/20,
normal xyz28/30/38. Bytes4..7 are padding; do not treat as another field.
RSI remains the primitive pointer used by the following admission reducer.

## Smallest proposed bounded capture

Use exact source/TGM/profile/idle and loaded-code-signature gates, owner thread,
matching98f150 runtime and frame. Do not scan terrain memory.

1. Hook **RVA99117c**, before native call. Record the current triangle ordinal,
   RSI and three vertex indices (12bytes), plus exactly24bytes at each of the
   native RDX/R8/R9 addresses. Verify RCX=runtime+de8 and [RSP+20]=runtime+db8.
   Verify RSI equals triangleList[R14], using proven begin/end atda0/da8 with
   alignment and conservative count<=512. Optionally verify vertex pointers
   equal terrain98+index*40+18; do not assume an unproven vertex allocation end.
2. Hook **RVA991181**, after call. Read only output descriptor begin/end16bytes,
   require ordered aligned pointers, difference divisible64, and conservative
   recordcount<=504. Copy exactly used records (at most32,256bytes). Read runtime
   pool count700 once and require504; every output pool index must be<504 and
   all depth/point/normal values finite. Bind the result to the same frame,
   thread, RSI and triangle ordinal. Empty output is a valid observed result.
3. Stop after the first complete **nonempty** producer output; if all triangles
   are empty or the triangle list is empty, persist explicit bounded counters
   and report that outcome, never label missing data a numerical mismatch.

This first oracle needs under33KB for one nonempty triangle. It gives real
inputs/outputs for aab010 but does not reconstruct its internal intersection
algorithm. The existing prepared admission reducer can consume the records;
to independently test its mutations, a later optional barrier at99127d would
need the corresponding pre/post active-list and selected pool fields. That
additional mutation oracle is deliberately separate from the minimal producer
capture above. Capacity fields beyond proven begin/end must not be invented.

## Standalone implementation, prepared only

`tyres/tools/capture_late_triangle.py`, `.js` and `_bridge.mjs` now implement
the bounded oracle independently of all existing runners. Exact loaded-byte
signatures at98f150/99117c/991181 are checked before hooking; all three were
verified against the retained hybrid PE. The normal EXE/TGM/profile/idle gates,
fresh atomic files, same-thread/frame/triangle identities,32,256byte candidate
ceiling,512triangle ceiling and timeout/unload/detach apply.

The first nonempty result is retained. If every observed triangle is empty,
the first empty input/output pair is retained together with the verified total
empty count. If the native triangle list itself is empty, its begin/end header
is retained as an explicit successful empty observation. Missing hooks on a
nonempty list or unmatched calls fail rather than masquerading as emptiness.
Successful observation does not imply numerical model validation.

```
python tyres/tools/capture_late_triangle.py PID R1.tgm --out FRESH_DIRECTORY --timeout 60
```

Seven targeted tests cover nonempty/empty records, permitted source addresses,
pool bounds, hashes and empty-list persistence. Both JS files pass syntax checks.
No live attachment or commit was performed while preparing this tool.

Open proof needed for source-only generation: aab010 implementation itself,
terrain triangle discovery/selection, and any collision geometry records under
runtime+de8 read by that helper. Capturing only triangle vertices cannot prove
they are its only inputs. No broader heap capture is justified by this plan.
