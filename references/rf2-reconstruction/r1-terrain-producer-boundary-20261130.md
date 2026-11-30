# R1 runtime terrain producer boundary

Checked 2026-11-30 without native attachment. Static source: retained
`tyres/output/reconstruction/modmode-runtime/modmode.analysis.pe`, SHA-256
`f691415989272ff52276cfda631dd4cb81d723d6a6d6c3abac9768f8c95f55fa`.
GNU Octave bundled `objdump` was used for the preferred-VA ranges below. The
existing same-invocation native full-tree packet is
`tyres/output/reconstruction/r1-native-full-bvh-20261129/` (input raw SHA-256
`298a6be15a67a5e1f8f9790322e3e96713d6f01cab51f70516d3cacd7e7f3dd4`).

## Actual producer order

At preferred VA `14099067b..1409906b8`, `98f150` resets the output vector
at runtime `+da0/+da8`, passes the terrain object (R15), stack query at
`RSP+40`, resolution 7, XMM3 and three stack arguments to `aac590`. The
third stack argument is the output vector pointer `runtime+da0`. The first
two are stack geometry buffers at `RBP+410` and `RBP+f0`. `aac590` returns
at `1409906bd`. The following loop modifies 49 sampled height values;
capture the order instead of treating an idle terrain grid as the current
query output.

The first collision path then makes six row queries of the segment BVH via
`aaac90` at `1409908bf`. It builds a binary32 query box at `RBP-70` from
terrain row coordinates: min X/Y at offsets 0/4, max X/Y at 12/16. The
`aaac90` disassembly at `140aaac90..140aaad52` reads the BVH root from
`runtime+de8`, compares only these X/Y bounds with strict separation and
visits first child before a deferred second child. A leaf emits 1, 2 or 3
consecutive segment indices starting at its node `+1c` word. In the
previously captured R1 diagnostic invocation all six native queries returned
zero indices, with matching hook/thread/frame identities; see
`collision-bucket-capture-plan.md`. That fact is specific to that invocation.

The late triangle path starts at `140991109`: `runtime+da0/+da8` is a vector
of pointers. For each pointed record, `14099113c..14099116a` loads three
uint32 vertex indices at offsets 0/4/8. Each position is three doubles at
`*(terrain+98) + 64*index + 18h`. `aab010` at `14099117c` traverses the
504-segment BVH and creates ordered candidates; `140991197..14099127d`
admits those candidates into the active pool. The already reconstructed
`runtime_triangle_bvh.py` and `runtime_collision_admission.py` implement
these latter prepared-input stages.

## What the recorded packets contain

The **one full-BVH invocation** has the `runtime+de8` container, all 495
32-byte BVH nodes, all 504 six-double updated segments, all 504 `e08`
segment-to-pool IDs and the first selected triangle's three vertex
positions. Its return packet has all 16 ordered candidate records. Source
replay matched all 16 candidate IDs and 128 compared fields bitwise. The
packet records the selected triangle's three indices and `terrain+98`
vertex allocation address as metadata, but does **not** retain the entire
vertex allocation, complete `runtime+da0/+da8` list, or the query and
terrain-BVH inputs consumed by `aac590`.

The segment-producer, initial-BVH, triangle-admission and admitted-force
packets come from **other invocations**. They establish their respective
bounded stages, but their raw arrays cannot be concatenated into one
source-only trajectory. The admitted-force packet includes contact descriptors
and force-phase terrain/cache fields; it does not contain the preceding
`aac590` query input or full generated triangle list. The planned new
`9ac770` precontact packet will test rigid-state preparation, not this
terrain producer.

## Smallest next same-call oracle

For the R1 fixture, one `98f150` call should bind a read-only `aac590`
entry at `1409906b8` to its return at `1409906bd`, then to the existing
`aab010` and collision-leave barriers by runtime pointer, thread, caller
frame and invocation ordinal. Record the actual query buffer, resolution,
XMM3, both stack geometry buffers and a **bounded, pointer-validated set of
the terrain node/primitive/vertex records read by `aac590`**. At return,
record `runtime+da0/+da8`, every emitted triangle's three indices, and all
referenced vertex positions. Include the 49 post-query height values if the
six row-bucket branch is compared. Reject oversized or out-of-allocation
pointers rather than scanning arbitrary terrain memory. Keep the executable,
TGM, terrain fixture and profile hashes plus fresh raw packet hashes.

The first independent comparison is `aac590` input to complete ordered
triangle list and positions. Only after that should it be composed with
TGM-derived Runtime52/segments/BVH, the already proven `aab010` candidate
producer and contact admission. The terrain object and surface data are
external physical inputs: a TGM alone cannot determine them. The exact
`aac590` tree walk and multi-step contact persistence are still unproved.

## Terrain owner and allocation proof

`98f150` takes an optional terrain owner in R9. If R9 is null, its prefix at
`14098f1e7..14098f20d` selects global object `144d3d8a0` and lazily calls
`aad6f0`; the first flat-ground setup at `14098f22c..14098f3db` builds two
triangles and calls `aad080`. For a supplied R9, the caller object remains
the owner. The recorder binds its input pointer to this actual branch,
rather than assuming the global object for every call.

In `aad080`, `140aad0c7..140aad0ef` gets the node count via `aa7ec0`, stores
it at terrain `+70` and allocates `count*32` bytes at `+68`. At
`140aad299..140aad2d7` it allocates `source face count*24` bytes at `+80`.
At `140aad2dd..140aad2ff` it allocates `source vertex count*64` bytes at
`+98`. The builder `aa64e0` increments the populated primitive count at
`+88` as it stores 24-byte records (`140aa6a73..140aa6b14`) and the
populated vertex count at `+8c` as it stores 64-byte records
(`140aa6c63..140aa6c85`). The populated counts remain within the
constructor's allocations for a valid built terrain. `aac590` itself reads
these three base pointers at `140aac6cc`, `140aac732` and `140aac7a7`.

The bounded input now includes all populated nodes (`+70*32`), primitives
(`+88*24`) and vertices (`+8c*64`). Offline ceilings are 2,048 nodes, 4,096
primitives and 4,096 vertices. Oversized/zero invalid counts, pointer or
owner changes, and vertex indices outside the captured vertex count fail
the capture. These ceilings admit the simple R1 ground fixture; they do not
claim native global maxima. The maximum input packet is 427,800 bytes.

## Prepared bounded recorder

`tyres/tools/capture_r1_terrain_producer.py` and its `.js`/`_bridge.mjs`
companion now implement the boundary without a live attachment so far. The
read-only recorder checks loaded instruction bytes at `98f150`, `9906b8`,
`9906bd` and `99117c` and binds the selected `98f150` runtime, thread,
caller RBP, terrain pointer and triangle ordinal throughout. Before
`aac590`, it records the terrain object header (168 bytes), 64-byte query,
49 pointer slots, 49 position slots and reset 16-byte output header (1,816
bytes), followed by the three bounded populated terrain arrays. After
`aac590`, it records at most 512 ordered triangle
pointers, each 12-byte index triplet and its three 24-byte vertex positions
(at most 47,120 bytes). It requires every emitted triangle to reach the
`aab010` call site in order before completing at collision return. All
reads have explicit canonical-address, count and phase limits, raw SHA-256
and fresh-file validation. Four synthetic schema tests pass, as do Python
compilation and Node syntax checks.

Run only on a separately coordinated idle R1 tTool process and a fresh
output directory:

```powershell
python tyres/tools/capture_r1_terrain_producer.py PID tyres/cache/tgm/BFGoodrich_g-ForceR1_205-50-R15x7__df045992c91e.tgm --out FRESH_DIRECTORY --timeout 45
```

This first packet is an **oracle for the complete `aac590` output** with
bounded full populated input arrays. It is not yet a source replay of
`aac590`'s terrain-BVH traversal and primitive selection. That algorithm
is the next offline reconstruction after a native packet establishes this
fixture's actual input/output arrays. The 49 modified stack height values
after `aac590` are not retained by this initial packet; the separate six-row
height-grid branch therefore remains outside its comparison scope.
