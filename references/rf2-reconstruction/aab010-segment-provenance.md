# aab010: triangle/segment narrow phase and input provenance

2026-11-29, static analysis followed by one opt-in native R1 capture.

Source: `tyres/output/reconstruction/modmode-runtime/modmode.analysis.pe`, SHA256
`f691415989272ff52276cfda631dd4cb81d723d6a6d6c3abac9768f8c95f55fa`.
Fresh GNU Octave bundled objdump export `0x140aab010.objdump.asm` in that directory,
SHA256 `fb8f4a87fe530b201f38d8cb5d2f5e5abedfaf2c71bf3a564553cc3a684410e8`.
Function VA 0x140aab010..0x140aab9be. Addresses below are RVAs at preferred image
base 0x140000000. The hybrid PE preserves the prior captured text; this is not a
claim about a newly attached process.

## Exact input layout

Caller 991179 passes RCX=runtime+de8. aab0b9 retains it in R11.

| Offset in container | Runtime offset | Proven use |
|---|---|---|
| +0 | de8 | root AABB node pointer, aab2b9 |
| +8 | df0 | node count used by adjacent bound updater aab9e7; not needed for leaf arithmetic |
| +10 | df8 | segment base, aab3bb; stride48 bytes |
| +18 | e00 | uint16 map from source sample index to segment index, 98ffe3..98fff3 |
| +20 | e08 | uint16 map from segment index to contact pool ID, aab7d9..7f8 |

Node layout is 32 bytes: six float32 minXYZ/maxXYZ at0..14; uint32 leaf
count at18 and start segment index at1c. Count zero denotes internal node:
first child=node+32, second child=node+signextended_int32(node+1c), at
aab945..aab958. Second child is pushed, first child visited immediately.
The six AABB comparisons and plane interval culling precede leaf processing.

For leaf local ordinal j, segment index=node.start+j. At aab3b3..3c8,
R14=df8+48*index and RDI=R14+40. Six doubles are startXYZ at0/8/10 and
endXYZ at18/20/28. Output pool ID is uint16(e08+2*index), widened to uint32.
It is **not** the segment ordinal. This resolves the previously implicit de8
dependency and why e00 and e08 must not be interchanged.

Caller 98ffe0 onward fills reordered segment slots through e00. Example first
slot: coordinates at stack RBP+410/+418/+420 are multiplied by scalar
RBP+5330 and added to center RBP+f0/+f8/+100 to form start; scalar5338 and
center110/118/120 form end (990049..9900a2 stores). Other slots use distinct
scalars and centers. Complete upstream generation of these prepared centers
and scalars is still outside this leaf reconstruction.

## Implemented leaf math

`runtime_triangle_segment.py` implements finite nondegenerate leaf arithmetic,
including all three triangle edge tests, independently of BVH traversal.
Let e=B-A and f=C-A. Native n=cross(f,e), at aab0d5..aab144. This now proves
the previously merely observed reverse winding. Plane uses (ny*Ay+nx*Ax)+nz*Az.
End dot uses (Ex*nx+Ey*ny)+Ez*nz; start dot uses (Sy*ny+nx*Sx)+Sz*nz.
Reject endDot>plane or startDot<plane, otherwise
t=(startDot-plane)/(startDot-endDot). Point X=(Ex-Sx)*t+Sx,
Y=Sy+(Ey-Sy)*t, Z=Sz+(Ez-Sz)*t (aab44b..47f).

Three inward halfspaces use cross(e,n), cross(n,f), cross(C-B,n) with anchor
A,A,B and Y+X+Z dot grouping. Negative rejects; equality admits
(aab48d..aab6f4). Normalize with reciprocal sqrt((ny*ny+nx*nx)+nz*nz),
then multiply each component (aab6ff..aab76f). Depth is
((Py-Ey)*uy+ux*(Px-Ex))+(Pz-Ez)*uz, aab7ff..aab848.

Five analytic tests pass: ground crossing, three edge rejections/inclusive
boundaries, directional plane rejection, tilted triangle, explicit unsupported
degenerate/coplanar inputs. The subsequent opt-in capture below supplies the
segment inputs for an independent replay of one native invocation.

## Bounded accepted-leaf capture

Keep existing EXE/TGM/profile/idle, triangle input/output and same-thread/frame
gates. Add one narrowly bounded accepted-leaf barrier at RVA aab7d5, before the
leaf start index is loaded. Registers have R11=runtime+de8, R13=leaf, R14=current
segment, R15D=local ordinal, RSI=output vector. Read only container40 bytes,
leaf32 bytes, segment48 bytes and mapped pool ID2 bytes. Require:

- exact signature at aab7d5: `418b4d1c498b4320f20f1065a8`;
- R11 equals the authorized runtime+de8; same aab010 invocation and triangle;
- conservative index/start/count limits <=504, nonzero leaf count,
  local ordinal<count, and index=start+ordinal<504;
- R14 equals captured df8+48*index; leaf address aligned to root32-byte stride
  and below conservatively bounded captured node count; no arbitrary traversal;
- mapped uint16 ID<504 and finite endpoints; output count<=504;
- retain at most504 accepted records, pair their order with function output,
  preserve an empty observation, pointer/header revalidation, hashes and fresh files.

This adds 82 bytes per accepted record plus40 common header bytes (and optional
metadata), enabling independent replay of all17 accepted points/depths/normals
and IDs without dumping the tree. It **cannot** prove candidate-set completeness
or correctness of BVH rejection. That would require the bounded tree and all
segment inputs or a separate visited-leaf trace. Do not equate accepted-only
replay with full broadphase validation.

## Opt-in implementation and measured result

```powershell
python tyres/tools/capture_late_triangle.py PID PATH_TO_R1.tgm --out FRESH_DIRECTORY --timeout 60 --accepted-leaves
```

The existing mode is unchanged unless `--accepted-leaves` is supplied. The
extension `capture_accepted_leaves.js` adds the one signature-gated barrier above.
The host persists `accepted_leaves.bin` and `accepted_leaves-ranges.json` between
triangle input/output. Its payload is a fixed40-byte container plus N records
of82 bytes, capped at41368 bytes. Metadata retains source addresses/local
ordinals. Container bytes are revalidated at function return. Each event also
checks actual output-vector length equals the number of accepted events so far.

`rf2_accepted_leaf_schema.py` verifies hash, exact size, count, node/segment/map
membership, finite endpoints and output pool-ID ordering. Partial records,
missing phases, reordered outputs and changed container/triangle/frame fail.
Empty triangle outputs retain an empty accepted-leaf payload; an empty triangle
list retains the existing explicit empty-list observation. The bridge uses the
existing exclusive temporary-write/rename persistence and finally unload/detach
on timeout or error. Failed partial captures have no completed observation.

Verification: existing seven recorder tests and five new schema tests passed;
Node syntax checks passed for recorder, extension and bridge. One live R1
single-step capture used this mode after loading the byte-identical R1 TGM,
setting 0.0372 m deflection and bootstrapping the contact state. It retained
the first of two terrain triangles, 17 accepted leaves and 17 native outputs.
`compare_native_accepted_leaves.py` replayed the captured endpoints through
`runtime_triangle_segment.py`: all 17 IDs and 136 compared fields (depth,
three point and three normal doubles per candidate, plus ID) match bitwise,
including signed-zero checks. The capture was freshly decoded and its
EXE/TGM and raw-file hashes checked. Compact result:
`r1-native-accepted-leaves-comparison.json`. Raw observation and manifest
remain under ignored `tyres/output/reconstruction/r1-native-late-triangle-leaves-20261129`;
the manifest SHA256 is
`20aebf8a5f8c09f10a4e5d52690e9bece695033cced4fe52f757997e94ae978f`.
This proves this leaf arithmetic for the captured inputs, not the upstream
segment construction, BVH candidate completeness, or full contact persistence.
