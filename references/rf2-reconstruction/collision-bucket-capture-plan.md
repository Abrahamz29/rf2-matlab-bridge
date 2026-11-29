# Missing six-bucket oracle: exact minimal capture plan

2026-11-29. Existing admitted-linked-force raw coverage was audited without
native access. `admitted-collision-bucket-coverage.json` records the source raw
SHA and all17range files checked. The runtime header contains df8/e00/e08
pointers, but **none of their pointed allocations is covered by any recorded
range**. aaac90's stack output and the six bucket buffers are also absent.
Therefore an independent offline bucket comparison cannot be constructed from
these artifacts. Material/pool bytes must not be substituted for segment data.

## Proposed three instruction barriers in one98f150 invocation

All addresses below are RVAs, to be added to the hash-gated loaded image base.
Source: retained `0x14098f150.asm`, original EXE hash in the existing gate.
Use the same approved runtimeRDI, owner thread and RBP frame throughout.

1. **RVA9907c9**, immediately before `MOVSD XMM7,[RAX-138]`:
   read exactly8bytes atRAX-138 as this row's native double Z origin. RAX is
   initialized fromRBP+558 and advanced by the native terrain-row loop; read
   the actual address, do not reconstruct the value from float bounding-box
   fields. Also record R14D/EDX row identity and RBP as metadata. No SIMD-register
   injection or stack write is needed.
2. **RVA9908c4**, immediately after `CALL aaac90` at9908bf:
   source output begins atRBP+1b20, returned end pointer isRAX. Require end>=start,
   difference divisible by4, and conservative offline countN<=504. Read exactly
   N uint32 sample indices, runtime728 inverse spacing8bytes, runtime df8/e00
   pointer8bytes each. The known initialization loop writes72×7 segments through
   the e00 uint16 mapping: read exactly1008bytes there and require every returned
   index to occur in that mapping. Do not assume indices numerically<504, since
   the mapping permits reordered/sparse uint16 indices. Read only the unique
   referenced df8+index*30hex records,48bytes each; require aligned user-space
   pointers and finite coordinates. This bounds segments to24,192bytes plus
   indices2,016bytes and mapping1,008bytes. Zero results are valid.
3. **RVA990a66**, after bucket assignment and before row consumers:
   read six start pointers atRBP+0,+8,..+28 (48bytes) and six end pointers at
   RBP+50,+58,..+78 (48bytes). Start[j] must equal
   `(RBP+1b20)+(j+1)*N*4`; end must be between start and start+N*4, aligned4.
   Copy exactly the used uint32 IDs for each bucket, at most6*N*4=12,096bytes.
   Preserve duplicates/order if native supplies them; compare each bucket's
   ordered IDs against `segment_row_buckets` without sorting.

The input/output slab occupies at most7*N*4bytes fromRBP+1b20. Verify no
derived range exceeds that slab. The adjacent locals are not part of capture.
Recheck df8/e00 pointers at completion, and reject any unmatched row/frame/thread
or source identity. Per row, less than40KB is sufficient; stop after one complete
row for the smallest oracle (a nonempty row is preferable). An optional later
mode can retain all six native terrain-row iterations, but is not needed first.

## Execution and acceptance boundaries

Use established EXE/TGM/profile/idle gates and one parent-coordinated Single
Timestep. No capture code or live hook was added in this task. A future runner
must have fresh output, atomic raw/metadata, byte ceilings, timeout and
unload/detach, and bind all inputs/outputs to the same matching invocation.
The source profile and terrain must remain unchanged during arming/step.
N<=504 is a deliberate capture ceiling, not a claim about the native helper's
global maximum. Reject oversized output rather than widening reads.

Success means all six ordered bucket lists agree exactly under the measured
origin/spacing and referenced segments. It would validate bucket assignment,
not aaac90's broadphase selection, aac590 terrain sampling or aac390 primitive
distance. Those remain explicit source-to-force gaps.
