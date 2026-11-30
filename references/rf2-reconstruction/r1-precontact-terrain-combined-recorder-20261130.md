# R1 one-step precontact and terrain recorder

Prepared 2026-11-30 without UI or native attachment. The installed ModMode
executable expected at capture has SHA-256
`0a4ef600332836a269c0ccdb2a293f018bc3d9ed3d3e48ac07584edb4e938460`;
the retained analysis PE used for static signature verification has SHA-256
`f691415989272ff52276cfda631dd4cb81d723d6a6d6c3abac9768f8c95f55fa`;
the source TGM is the stock R1 SHA-256
`df045992c91ef8b4a930b77081d1c87b0a857bf767910ddc573de2ada73655e1`.
This combines the proven hook sites from
`r1-9ac770-samecall-oracle-20261130.md` and
`r1-terrain-producer-boundary-20261130.md` in one Frida session and one
selected single-step call. The separate recorder files remain unchanged.

## Selected call order and packets

`capture_r1_precontact_terrain.py` first checks the executable/TGM hashes,
69-node R1 and 504-contact-pool shape, idle single-step controls, and loaded
instruction signatures. The local preflight also verifies all 15 combined
hook signatures in the retained analysis PE. Its single injected script then
requires:

1. `9ac770` entry from caller return `base+7dcff0`: 0x1408-byte runtime
   `entry` packet.
2. The same runtime/thread's `98f150` entry from `base+9acbdb`:
   0x1408-byte `collision` packet. The script retains the caller's R9
   terrain argument and resolves the documented null/global fallback.
3. Within that `98f150`, the `aac590` call site `base+9906b8`: bounded
   `terrain_input` packet with the query, both 49-slot stack grids and all
   populated terrain BVH nodes, primitives and vertices. The terrain owner,
   pointer/count header, stack geometry, resolution 7 and XMM3 low 64 bits
   are bound to this call.
4. The `terrain_materials` packet captures `terrain+0xb0` and, for each
   special-grid primitive (flag byte `+12` bit 3), the bounded material
   height table through the greatest referenced byte `+19` index. This
   adds at most 8+256×4 = 1,032 bytes and closes the previously missing
   read needed by the prepared special-grid replay. The packet is linked
   to the same terrain/frame/caller and its pointer is checked on return.
5. Immediately after `aac590` at `base+9906bd`: `terrain_output` retains
   up to 512 ordered triangle pointers, index triplets and three vertex
   positions per triangle. `terrain_grid_output` additionally retains the
   post-call 49 pointer and 49 position slots (1,568 bytes). Each emitted
   triangle must subsequently reach `aab010` at `base+99117c` in order.
6. At `base+990765`, after all 49 material-height corrections and before
   `aaad60`/`aab9d0` updates the segment tree, `terrain_grid_corrected`
   records the same 49 pointer slots and the 49 corrected XYZ positions.
   The hook requires the same frame, terrain owner and thread, zero remaining
   loop count and final pointer positions. The validator requires unchanged
   grid pointers and bit-identical X/Z coordinates; only finite Y values at
   nonnull pointer slots may change. This is a native post-height oracle, not
   a source-generated grid.
   The companion `terrain_height_inputs` packet retains the global material
   table pointer, exact `pi` and binary32 scale constants, and one 64-byte
   record per grid slot. Each nonnull record contains material ID, amplitude,
   frequency, both `14008f5b0` low-binary32 returns and both XMM1/XMM2
   argument pairs. Hooks at `99071f`, `990724`, `990737` and `99073c` bind
   these to the same loop. The validator replays the caller's rounded height
   arithmetic against all 49 corrected Y words and reports any mismatch;
   the helper body remains unresolved.
7. `98f150` return closes the capture only after all above phases and all
   triangle-consumption checks. The bridge writes raw packets atomically
   to fresh paths and verifies phase order, raw byte ceilings and identity.
   The Python validator reopens every packet and checks hashes, source
   addresses, lengths, owner, frame and caller linkage.

The terrain input cap is 427,800 bytes: 1,816 fixed bytes plus at most
2,048×32 node, 4,096×24 primitive and 4,096×64 vertex bytes. The output
cap is 47,120 bytes for 512 triangles; the height-input packet is exactly
3,160 bytes. A count, pointer, owner, frame,
thread or vertex-index mismatch fails rather than widening a read.
The full `aac590` algorithm, `14008f5b0` helper and output-to-contact force
path remain to be
independently replayed; these native arrays are an oracle, not a result from
the TGM alone.

After the parent coordinates an idle R1 process and one single step, run:

```powershell
python tyres/tools/capture_r1_precontact_terrain.py PID tyres/cache/tgm/BFGoodrich_g-ForceR1_205-50-R15x7__df045992c91e.tgm --out FRESH_DIRECTORY --timeout 60
```

The process is not attached merely by importing or testing this module.
Twenty-two targeted synthetic tests across combined, terrain and height validators
pass, as do Python compilation and both Node syntax checks. No native result
or source-only force parity is claimed before the coordinated capture.

## Combined comparison

`tyres/tools/compare_r1_precontact_terrain.py` first validates all eight raw
phases against the combined manifest. It then calls the existing
`compare_r1_precontact_samecall.py` arithmetic with the verified precontact
packet hashes adapted **in memory** to its standalone manifest interface.
The result reports source parity for the `9ac770` entry-to-collision rigid
state separately from an `aac590` input/output **capture-only** inventory and
the post-height caller arithmetic driven by captured helper returns.
It does not label the native triangle list or post-call grids as source
generated. The material count, both grid hashes and number of changed Y slots
are included in the terrain
inventory. Once a real combined capture exists, run:

```powershell
python tyres/tools/compare_r1_precontact_terrain.py FRESH_DIRECTORY tyres/cache/tgm/BFGoodrich_g-ForceR1_205-50-R15x7__df045992c91e.tgm tyres/output/reconstruction/r1-runtime-table-precontact-20261130.json --out FRESH_REPORT.json
```

Three synthetic combined-manifest integration tests pass, including a
tampered observation and a wrong runtime. These tests do not fabricate a
native parity result; no combined real-world measurement has been run yet.
