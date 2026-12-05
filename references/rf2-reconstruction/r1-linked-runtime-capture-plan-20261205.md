# R1: one-call terrain, admission, force and thermal/gas capture

The first missing end-to-end producer boundary is between the terrain
queries in `98f150` and the contact pool consumed by `989870`. Existing
source modules reproduce terrain sampling, corrected 7×7 grid heights,
segment BVH row queries, individual late triangle candidates, admission,
contact force, sector heat and gas when supplied with their exact boundary
inputs. Older R1 broadphase and contact-active thermal captures are different
invocations and cannot be joined as one physical step.

`tyres/tools/capture_r1_linked_runtime.py` arms four read-only observers in
one Frida script before the pinned R1 constructor. The first R1 runtime
invocation is captured at:

| Producer/consumer | Native hook or entry | Bounded payload |
| --- | --- | --- |
| Runtime/collision | `9ac770`, `98f150` | full runtime and contact pool phase packets |
| Terrain producer | `9906b8`, `9906bd`, `990765` | terrain BVH/primitives/vertices, 49 grid points, material heights, corrected grid |
| Updated segment rows | `9907c9`, `9908c4`, `990a66` | updated tree, both 504-entry maps, six row query results and buckets |
| Ordered late candidates | `99117c`, `991181`, `99127d` | every triangle's vertex input, complete 504×48-byte updated segment vector, ordered 64-byte candidate records, active-list/pool admission before and after |
| Contact force | `989870` entry/return | 504-record pool, nine materials, complete friction cache/terrain descriptors, active list and force/torque |
| Subsequent heat/gas | `98d510`, `9894d0` | constructor and first contact-active sector plus subsequent gas, 35 logical packets |

Every observer pins the same runtime pointer and selected callback thread.
The bundle installs one native Frida hook per RVA and dispatches to separate
observer contexts. In the first attempted bundle, terrain signature checking
ran after the thermal observer had patched `98f150`; that false mismatch was
removed by moving all 22 signature checks before hook installation. The next
attempt captured the full constructor and first collision entry, then exposed
an overlapping-hook callback conflict before terrain production. The shared
dispatcher addresses that conflict; its state isolation and detach behavior
passed a Node mock check. Neither failed attempt supplies a candidate or
force-parity result.
The late observer checks that it has captured **all** ordered triangle
ordinals before `98f150` returns. The first force entry must contain the
same positive active count as the first collision exit and contact entry.
Raw snapshots are bounded and hashed. The packet reads are sequential on the
selected callback thread, not a process-wide atomic snapshot; hooks change
timing. No native function is called and no target memory is written.
`compare_r1_linked_runtime.py` then recomputes each late triangle's ordered
candidate list from the captured updated tree, complete segment vector and
`+e08` pool map. It also replays the following first force phase and second
step's sector/gas phases from their native entry states. The older isolated
full-tree R1 observation matched 16/16 candidates and 128/128 fields, but
does not establish the new whole-call result before this linked run is taken.
The comparator additionally checks that the first force snapshot and
contact-phase packet carry the same 504-record pool, and that each carried
contact's thermal/depth/history/wear fields reaches the next sector entry
through the intervening collision. The older two-step R1 packets show this
continuity for 41/41 carried contacts; the new bundle will repeat the check
with the force cache and producer in the same process.

The late branch may not explain every contact. A nonempty grid row uses the
earlier grid-candidate path around `990c06..99125f`, for which this bundle
currently records ordered row buckets and the final pool but no per-candidate
pre/post event. If late admission does not cover the positive active count,
the next **minimal** hook is the grid-candidate append boundary in that span:
capture row/column/triangle ordinal, segment index and inverse-map pool ID,
the 64-byte candidate record, and the relevant pool `+0x60,+0xc0..+0xef`
and active-list delta before/after. Tie those events to the existing
`98f150` thread/frame. Add `98f47f` post-prune when validating persistence
across a third step. These are native intermediate inputs; their existence
does not establish an independent source producer until recomputed from the
source terrain and segment geometry.

For heat/gas, the older same-capture two-step bounded source comparisons
matched 450/450 sector temperatures, 70 timers/histories, and 4/4 gas fields
bitwise, but started from native contact/heat state. The fresh linked run
permits force replay with its own terrain cache and then checks whether the
contact-phase heat fields become the next sector/gas inputs. Wear was enabled
but had zero measured thickness/history/wear-grip increments in the older
two-step run; a positive-wear fixture remains necessary to validate the
coupling path independently.

Local sources: retained ModMode hook disassembly and scripts above; source
modules in `tyres/reconstruction/`; older same-call evidence under
`tyres/output/reconstruction/r1-contact-active-thermal-20261201-run1/` and
`r1-broadphase-chain-20261130-2236/`. No external source used.
