# Native QSA matrix and lookup call chain (bounded audit)

Inspected 2026-11-30, read-only, against the retained Ghidra ModMode image
`tyres/output/reconstruction/modmode-runtime/modmode.analysis.pe` (SHA-256
`f691415989272ff52276cfda631dd4cb81d723d6a6d6c3abac9768f8c95f55fa`)
and its `0x1407dc350.c`, `0x14099f260.c`, `0x1409a97b0.c` exports.
The corresponding installed executable is recorded as SHA-256
`0a4ef600332836a269c0ccdb2a293f018bc3d9ed3d3e48ac07584edb4e938460`.
This audit adds no live measurement. Code addresses and line numbers below
refer to the retained exports, whose decompilation is evidence of control
flow but not a full proof of floating-point execution order.

## Controller to saved body

1. `FUN_1407dc350` calls `FUN_14099f260(QSA, automated_id, filename)`
   at `7dc350.c:107`. A return value zero leaves the ID unchanged; a
   successful return advances it (`7dc350.c:107-111`). The controller limit
   is `5 * (P*T*R + 22)` (`7dc350.c:95-103`): five structural cases per
   grid point and 110 later contact tests.
2. `FUN_14099f260` maps the structural ID to `(p,t,r,case)` in
   `99f260.c:224-251`. `case=0` writes baseline inertia, ring center and
   rotation, ring inertia, and gas volume at record header offsets `0x00`
   through `0x58`; it also writes four doubles per profile node at `0xc0`
   onward (`99f260.c:334-457`). Cases 1-4 fill the one 6x6 QSA compliance
   matrix at `QSA+0x2b8` and solve `C*v=e_i` six times (`:459-584`). The
   twelve selected inverse values are copied to header offsets `0x60`
   through `0xb8` (`:585-596`). These writes occur only after the
   convergence gate returns 100; incomplete blocks return zero (`:258-327`).
3. Original IDs `5*P*T*R` through `5*(P*T*R+22)-1` take the contact path.
   The first 110 IDs are internally mapped to eleven cases of ten tests
   (`99f260.c:2008-2017`). Each successful test writes one `0xb8`-byte
   temporary header and per-node 13-section samples. The tenth test of a
   case derives its Patch R and D bodies (`:796-1694`). The first seven cases
   also provide the load-versus-gas-volume coefficients later used in lookup
   headers 9-11 (`qsa_volume.py`, `rf2_qsa_volume_pipeline.md`). This is a
   separate dependency after the structural matrix: a completed case-4
   record is not necessarily a final lookup record.
4. `FUN_1409a97b0` serializes `[LookupV2]` from `QSA+0xb48` using
   `P*T*R*(N+6)*32` bytes (`9a97b0.c:351-358`). The following checksum
   iterates its 16-bit words (`:358-378`). `[PatchV1]` then writes each
   case's R (128 bytes) and the actual D vector length (`:380-404`). A
   successful writer invocation proves serialization of current buffers,
   not convergence of all earlier cases.

## Dimensions, order, and runtime boundary

- A compact lookup record has `24+4*N` float64 values, or `192+32*N`
  bytes. Its index is `(p*T+t)*R+r`; pressure is the slow axis, rotation
  the fast axis. For Sport225 `P=5,T=3,R=4,N=49`, the matrix-containing
  compact body is `60*1760=105600` bytes. Original legacy `[LookupData]`
  uses larger records; the installed loader compacts each node slot, so
  its on-disk byte length must not be confused with the working `[LookupV2]`
  size (`sport225-onepoint-legacy-build-20261130.md`).
- Native `C` rows are load cases `Fx,Fy,Fz,Mx,My,Mz`; columns are ring
  responses `x,y,z,rx,ry,rz`. Y tests supply Z rows by signed permutation.
  The stored inverse indices are
  `0,3,7,8,10,11,18,21,25,26,28,29` (`qsa_compliance.py`).
- Runtime preparation reduces every record to 24 float32 header values plus
  seven four-value profile samples: 52 float32 values. Runtime queries
  blend eight P/T/R corners in order `000,001,010,011,100,101,110,111`.
  The volume coefficients at header 8-11 use a separate double-weighted
  query path (`lookup_runtime.py`). Neither lookup axis is slip; the 13
  Patch samples are circumferential positions.

## Evidence boundary and next discriminating checks

- Two fresh Sport225 one-point runs yielded bitwise-identical 1760-byte
  compact output, and inversion of a same-return native 36-value matrix
  reproduces all twelve saved inverse entries. The two-pressure and full
  original-grid runs alter four C fields and all 196 profile doubles at
  the common target. The fresh full-grid output still differs from the
  historical TGM target (`sport225-onepoint-native-matrix-route-20261130.md`,
  `sport225-full-grid-record28-route-20261130.md`). This isolates a real
  history/provenance gap rather than a record-order or inverse-index bug.
- The process-global residual scheduler in `99f260.c:258-319` can change
  ramp after every fourth integration step. A source-only grid generator
  must carry that history through cases and points. The current 26-step
  Sport225 replay starts from a captured step-512 state; it does not yet
  generate that state from TGM (`sport225-step512-to538-source-replay-20261130.md`).
- For a complete generated matrix, compare native and source at the same
  settled epoch for all five structural cases: convergence status, ring
  observations, 36 C doubles, six solver results, twelve K fields, and
  4*N profile values. Then complete ten contact tests in each of eleven
  Patch cases, the volume polynomial, final lookup bytes and Runtime52.
  Until those inputs and histories are independently generated, exact
  algebra and an exact stored-record decode do not imply full TGM-to-force
  parity. The historical Sport225 record's generating version and solver
  state remain unknown.

Local source use: the three retained decompilations for controller/record/
writer structure; `tyres/reconstruction/qsa_compliance.py`,
`qsa_volume.py`, and `lookup_runtime.py` for executable reconstruction;
the cited run notes for native comparisons. No new external source was used.

## Existing Sport225 case-5 success packet is a partial state oracle

`tyres/output/reconstruction/sport225-patch-raw-20261130-18132/test-5-ranges.json`
lists pre/post controls, one temporary header, 637 test samples, and the
13 outer sections near the plane. It does **not** contain the whole 11,956
node state, all cell rotations, or the five process-global scheduler fields
at the successful end. The step-512 and step-538 packets have full state and
cells but precede convergence. Therefore these three captures cannot by
themselves validate an independently replayed step-512-to-success trajectory.

The minimal added success boundary is a same-invocation ID-5 capture after
the completion gate and before/at the raw record write: full state vector
`[*(QSA+0x150),*(QSA+0x158))`, QSA controls including step counter `+0x04`,
ramp `+0x18`, damping `+0x28`, plane `+0x88`, goal `+0x90`, the five globals
`0x144d1bfb0/b8/c0/c8/d0`, and the case-5 temporary header/samples.
Capture all cell rotations as well if bitwise verification of any refresh
between step 538 and convergence is required. They are **not a prerequisite**
for a 512-to-convergence source replay: the TGM-built static cells and the
verified source rotation-refresh operation can generate subsequent rotations
from each source state, and the final full node state can be compared
bitwise. Without final rotations, a mismatch would be harder to localize,
and equality of node state would not independently establish every hidden
cell value. Bind the success packet to one thread,
QSA pointer, test ID, exact executable/TGM, and successful native return.
Case 5 is the first **Patch** test; it does not produce a new 6x6 matrix.
Matrix parity needs the structural IDs 0-4 and their settled observations
in the same scheduler history.

## Prepared bounded ID-5 completion recorder

`tyres/tools/capture_rf2_sport_patch_success.py` and its JavaScript bridge
implement the added read-only boundary. They require the exact one-point
Sport225 TGM, installed executable, compact loaded lookup, 49×2×122
geometry, virgin state and zero stable scheduler before attaching. The hook
selects only `FUN_14099f260(QSA,5)` and waits for a return value of one.
At that return it copies a 0x400-byte QSA header, all 11,956 state records
(`0xb0` bytes each), the five scheduler globals in their 0x28-byte span,
the 0xb8-byte test header and all 637 raw samples (`0x20` bytes each).
The bounded packet is 2,125,888 bytes; the length is independently checked
against the five declared ranges by the bridge and Python decoder. The
record must be marked complete, and all pointers, allocation lengths,
operating axes, test ID, thread and packet digest are checked. On success,
failure or timeout the bridge unloads the hook and detaches. No UI or
process was used while preparing this recorder.

Later, against a fresh idle, verified tTool process with the one-point TGM
loaded, arm before Run Automated:

```powershell
python tyres/tools/capture_rf2_sport_patch_success.py <verified-pid> 'C:\Program Files (x86)\Steam\steamapps\common\rFactor 2\pTool\sp1.tgm' --out tyres/output/reconstruction/sport225-id5-success-<run-id> --timeout 7200
```

The operator must see `ARMED bounded Sport ID5 success recorder` before
starting the run. This captures an oracle for the first successful Patch
test, not a source-generated completion. Three synthetic packet gates and
Python/JavaScript syntax checks passed on 2026-11-30.

For the planned **single fresh run** collecting both early scheduler and
successful ID-5 boundaries, use the combined recorder instead of arming the
standalone scheduler and success scripts together. The combined script has
one `0x14099f260` hook and one `0x1409a3cd0` hook in one Frida session. It
retains the seven counter-0/3/32 scheduler packets, then waits for the
successful ID-5 return and emits the full-state packet above. One bridge
checks packet order, thread, state/profile allocation and digest, and always
unloads/detaches at completion, failure or timeout. The standalone scripts
remain useful for isolated investigations; their coexistence in two live
Frida sessions has not been tested and is not assumed.

```powershell
python tyres/tools/capture_rf2_sport_patch_combined.py <verified-pid> 'C:\Program Files (x86)\Steam\steamapps\common\rFactor 2\pTool\sp1.tgm' --out tyres/output/reconstruction/sport225-case5-combined-<run-id> --timeout 7200
```

The combined runner must print `ARMED bounded Sport case-5 combined recorder`
before Run Automated. Its seven stage packets and one success packet are
checked again offline by `validate_combined`. This is prepared code only;
the planned native run has not occurred. Five targeted synthetic decoder/
binding tests and Python/JavaScript syntax checks passed.
