# Bounded 98f150 segment-producer oracle

2026-11-29. Local ModMode source SHA-256:
`0a4ef600332836a269c0ccdb2a293f018bc3d9ed3d3e48ac07584edb4e938460`.
Retained analysis PE SHA-256:
`f691415989272ff52276cfda631dd4cb81d723d6a6d6c3abac9768f8c95f55fa`.
Instruction evidence: `tyres/output/reconstruction/modmode-runtime/0x14098f150.asm`
and `.c`; the failed first capture, invalid V2 frame and valid V3 capture are
distinguished below.

The separate opt-in `capture_segment_producer.py` observes one loaded, idle,
source/TGM-gated `98f150` invocation. The entry hook at `98f150` selects the
explicit runtime pointer. At `98f4a6`, immediately after `ab3790` returns, it
records the predicted local ring frame, seven Runtime52 float32 profiles,
runtime+710, the fifth argument, the native angle table, df8/e00 pointers and
the 504-entry e00 permutation. At `9904a5`, after the 72-by-7 store loop exits
and before the AABB update, it rechecks the long-lived inputs and records
all 504 six-double df8 records plus the pointer header. The two snapshots must
have the same runtime, thread, RBP stack root and `RBP+2b8` frame object;
nested matching calls fail.

The first live attempt reached the output hook but had no completed output:
the original generic stability check reported `Producer input changed before
output`. Static ASM identifies an expected stack lifetime transition. At
`98f4a6` the fifth argument is still stored at `RBP+5350` and is read into
XMM11 for the scale. At `98fbca` the same eight-byte slot is overwritten with
the profile-6 projected X component, then read at `98ffd3` for the segment
loop. The original fifth argument was already consumed and is retained in the
input epoch. The revised recorder checks all seven other input ranges again;
it records whether this one stack slot changed and its first changed byte,
without requiring it to remain constant. Any other changed range fails with
its name and first changed byte offset. The first attempt's input payload SHA
was `3df539765c973ebeabb67d0ae659c2392e012ed834f34ce19eacd890e494117a`;
there is no output payload or parity claim from it.

The next live attempt (`r1-native-segment-producer-v2-20261129`) captured both
epochs, but its `comparison.json` is **invalid evidence for producer parity**.
It used the wrong local-frame base: the hook's `RBP` is the stack root, while
`98f486` and `98f49a` pass `RBP+2b8` to `0b1560` and `ab3790`. The copied
rigid body's position and row-major orientation are at object+40 and+90,
hence actual `RBP+2f8` and `RBP+348`. The recorder instead read `RBP+40`
and `RBP+90`, yielding position `(0, 1.202e49, 3.906e-312)` and orientation
with `1e7`/`7.709e218` components. It also read the fifth argument from
`RBP+5608` rather than `RBP+5350`. The first reported mismatch (slot 0 X:
predicted 1,019,747.91 m versus native -0.05959 m) therefore does not test
the producer formula. Raw input/output and manifest are retained unchanged;
their SHA-256 values are respectively
`848b39c666912ba7a2575a89b2ee20b7d805a5fbbf0744d7fc4e14f39a1c4db6`,
`44a587c487b3662642fe9b382fb43011cdbe24e9a23e6ccd9cadc7178f155626`,
and `23853fb2dc1f40c29ba9f418740bff01a6f328af32616be19c0b2467321d583b`.

The corrected hook now records both `stack=RBP` and `frame=RBP+2b8` in each
epoch and reads the fifth parameter from `stack+5350`. The bridge and offline
schema require this exact relation and unchanged invocation identity. Offline
frame gates require coordinates within 1,000 km and orientation rows with
bounded magnitude/norm and near-orthogonality; they reject the v2 values
before comparison. A fresh native step is needed for a valid 504-segment
parity claim.

Three loaded-code signatures are checked before installing hooks. The source
image has also been checked offline with `verify-static`, which confirms the
retained PE hash, all signature bytes and the virtual range of the 432-double
table. The table's runtime values are not available from the packed source
file; the opt-in capture reads 3,456 bytes from its bounded address. The C
source starts its pointer at `141645b88`: the first pair is seven doubles
before it, then one pair every six doubles, nine pairs per 54-double group,
eight groups total. This is why the bounded range starts at RVA `1645b50`.

The exact input payload is 4,704 bytes; output is 24,208 bytes. Segment and
map pointers must be aligned, in user address range and bounded for 504 records;
the map must be a permutation of 0..503. The bridge persists each epoch by
exclusive temporary file/rename, verifies phase order and identity, and unloads
the script/detaches on success, failure or a 60-second maximum timeout.
Partial failures have no completed comparison. The offline schema freshly
checks raw SHA-256, range layout and addresses, same thread/frame, stable header,
bounded stack-reuse metadata, finite data and complete mapping. The comparator calls
`runtime_segment_producer.py` and checks all 3,024 binary64 coordinates by bit
pattern, reporting the first divergent slot, endpoint and axis.

Static preparation, without attachment:

```powershell
python tyres/tools/capture_segment_producer.py verify-static
python -m unittest discover -s tyres/tools -p test_rf2_segment_producer_schema.py
```

Later live use requires a fresh tTool instance with the byte-identical R1 TGM
loaded, `Run Physics` off, 0.0372 m deflection and one initial single step.
While the UI is idle, start the command below with its actual PID, wait for
`ARMED`, then click `Run Single timestep` exactly once. The host stores raw
files and `comparison.json` in a fresh ignored output directory.

```powershell
python tyres/tools/capture_segment_producer.py capture PID tyres/cache/tgm/BFGoodrich_g-ForceR1_205-50-R15x7__df045992c91e.tgm --out tyres/output/reconstruction/r1-native-segment-producer-FRESH --timeout 60
```

The V3 capture at
`tyres/output/reconstruction/r1-native-segment-producer-v3-20261129` passed
the corrected stack/frame schema. Fresh offline replay produced
**3,024/3,024 bitwise equal coordinates**; see
[the compact report](r1-native-segment-producer-comparison.json). Its manifest
SHA-256 is
`44892cbbc8a9554cd65870b1f03dd8b55a34821945271619455545fe978319f5`.
The capture is not a TGM-only prediction. Profiles, predicted frame, table,
depth, extension and e00 are still prepared native inputs; their upstream
construction must be reconstructed and validated separately. Interception
changes code/timing, and the ordered reads are not process-wide atomic.
