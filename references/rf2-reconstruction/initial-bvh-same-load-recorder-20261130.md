# Initial R1 BVH: bounded same-load recorder

Prepared 2026-11-30 from the retained unpacked ModMode analysis PE
`tyres/output/reconstruction/modmode-runtime/modmode.analysis.pe`, SHA-256
`f691415989272ff52276cfda631dd4cb81d723d6a6d6c3abac9768f8c95f55fa`,
its `0x1409ae430.asm`, and the prior static route in
`runtime-bvh-build-provenance.md`. The installed packed executable expected
by the recorder has SHA-256
`0a4ef600332836a269c0ccdb2a293f018bc3d9ed3d3e48ac07584edb4e938460`.
No simulator run was made for this preparation.

The `9ae430` loader calls `aabd70` at `9af965` after writing all 504 initial
segments. The return site is `9af96a`; the container is runtime `+0xde8`.
Direct retained instructions at `aac290..aac349` show both maps allocated
and initialized to identity before the call. At `aabd70` entry, `+0xc` is
504 and the node pointer is null. The builder reserves node capacity at
`aabda1..aabdc0`, then recursively partitions and reorders segments before
returning at `aac289`. The independent existing later tree had 495 nodes;
the recorder admits at most 1,007 allocation slots, the structural maximum
for 504 leaves. It does not infer that every allocated slot is used.

[`capture_initial_segment_bvh.py`](../../tyres/tools/capture_initial_segment_bvh.py)
verifies three code signatures against the exact PE without attachment.
The capture command first checks an idle, loaded, byte-identified stock R1
TGM (SHA-256
`df045992c91ef8b4a930b77081d1c87b0a857bf767910ddc573de2ada73655e1`)
through the existing read-only tTool snapshot. It arms a single Frida hook
for `aabd70` with matching argument `runtime+0xde8`, caller return
`base+0x9af96a`, caller register R13, 504 segment count, empty node pointer
and both identity maps. The next UI reload must select that same TGM while
physics and automation remain off. On return, it requires the same
thread/container and map allocation identities, a newly allocated reordered
segment array, 504 output segments and two complete inverse permutations.
The bridge detaches after one return or any failure/timeout.

Entry packet: 40-byte container, 24,192 segment bytes and two 1,008-byte
maps, maximum 26,248 bytes. Return packet: same container, at most 32,224
node-allocation bytes, 24,192 reordered segment bytes and two maps, maximum
58,472 bytes. The saved packet includes range addresses, exact byte counts,
SHA-256, process/thread/caller identity, before/after snapshots and a
manifest. The Python validator rejects changed hashes, phase order, caller,
pointer identities, map duplicates and noninverse output maps. Source
instrumentation and decoder syntax checks, static signature verification and
two targeted packet tests passed. The initial preparation had no native packet.

To collect one, first load the stock R1 TGM in a fresh idle tTool window,
then arm:

```powershell
python tyres/tools/capture_initial_segment_bvh.py verify-static
python tyres/tools/capture_initial_segment_bvh.py capture <pid> 'C:\Program Files (x86)\Steam\steamapps\common\rFactor 2\pTool\BFGoodrich_g-ForceR1_205-50-R15x7.tgm' --out tyres/output/reconstruction/r1-initial-bvh-<run-id> --timeout 180
```

Wait for `ARMED initial 504-segment BVH oracle`, then reload that same file
once through tTool's `Load File` control. The pre/post snapshots check the
profile geometry and runtime identity, but cannot alone prove the exact UI
filename chosen if a different file has identical geometry. Preserve the UI
selection evidence with the capture. A successful packet would establish the
initial builder's native input/output boundary; an independent builder still
must reproduce every node, map and reordered segment byte before the runtime
collision path can claim source-only parity.

## Captured result, 2026-11-30

The same-load R1 packet now exists at
`tyres/output/reconstruction/r1-initial-bvh-20261130-55164/`: entry SHA-256
`a4bfb0ca50902228d0e7b520e13e800e83fac2516e71b3e9b572cb9025f0ed2a`,
return SHA-256
`4ad35abca29b46c6bfa46d658282df81aff857d1606bcdcf62417cb427f59db0`.
The independent builder reproduces every node, map and reordered segment
byte for this R1 load; see `initial-bvh-builder-native-parity-20261130.md`.
The separate TGM-to-initial-segment replay is in
`r1-initial-segments-source-parity-20261130.md`.
