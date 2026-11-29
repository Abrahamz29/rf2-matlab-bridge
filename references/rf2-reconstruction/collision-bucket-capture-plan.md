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

## Standalone prepared implementation

`tyres/tools/capture_collision_buckets.py`, its `.js` and separate Node bridge
implement this plan without changing the linked runner. Exact loaded instruction
signatures at all four hook sites (including98f150 entry) are checked before
any hook is installed; all four match the retained hybrid PE bytes. The source,
TGM, loaded runtime/profile and idle controls are gated before attachment.
Only the first complete nonempty row of one matching invocation is retained.
Conservative bounds reject oversized/unaligned results; no scanning is used.
The bridge persists fresh raw files atomically and unloads/detaches on timeout,
failure or completion. Offline decoding verifies hash/frame/row/mapping/slab
identity and compares all six ordered buckets before writing the manifest.

```
python tyres/tools/capture_collision_buckets.py PID R1.tgm --out FRESH_DIRECTORY --timeout 60
```

Fourteen targeted capture/schema/bucket tests pass, including sparse mapping IDs,
raw tampering, wrong frame, oversized/empty/incomplete row rejection, unmapped
segment rejection, invalid source-pointer bounds and exact terrain-origin address.
The origin is additionally constrained toRBP+420+rowIndex*24 for rowIndex in
0,7,14,21,28,35; missing nonempty rows fail on collision return. Both JS files pass
syntax checks. No live attachment was executed during preparation; actual
native bucket parity remains unestablished until the parent coordinates a run.

## First coordinated attempt: no completed nonempty row

The parent ran PID50468 with verified R1 and one single timestep; directory
`r1-native-collision-buckets-20261129` contains only its gated before snapshot.
The bridge armed, then the matching98f150 onLeave reported no completed
nonempty row. This proves entry runtime selection occurred; it does not prove
whether mid hooks matched or all six native query results were empty.

Static review confirms RCX/args0→RDI explicitly at98f1de, so no evidence supports
removing the runtime guard. Zero aaac90 result is explicitly handled by
990964..990967 jumping straight to990a66; late aab010 candidates are processed
after this grid path. Active contacts therefore do not guarantee nonempty
aaac90 buckets. Without per-row telemetry, these alternatives cannot be
distinguished from the first failed attempt.

The tool now persists bounded `failure.json` counters for entry and each mid
hook (hits/matches), plus at most six row IDs/counts including empty rows.
`classify_failure` distinguishes observed all-empty native rows from identity
mismatch or missing hooks. No bounds/identity guard was relaxed, and no new
attachment was performed. Sixteen tests pass, including both failure classes.

The parent's diagnostic rerun is now conclusive:
`r1-native-collision-buckets-diagnostic-20261129/failure.json` records one
matching entry, six hits and six identity matches at every origin/input/output
site, and sample_count0 for rows0,7,14,21,28,35. Therefore the observed call
really has **six empty native aaac90 result lists**; this is not a mid-hook
runtime/thread mismatch. No nonempty numerical bucket oracle exists in that
call. Force-bearing contacts may be retained from previous steps or supplied
by the later aab010 path; this capture does not choose between those causes.
The diagnostic file SHA-256 is
`dd3e4f4de58e64f380b6c2edb605c6ff14eb1c45c78b5b36f464c2122e49cfbe`.
This resolves the first attempt's uncertainty; it does not invalidate its
recorded failure or retrospectively add missing telemetry to that attempt.
