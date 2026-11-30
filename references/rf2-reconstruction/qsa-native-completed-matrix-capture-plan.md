# Completed native QSA matrix capture boundary

Prepared 2026-11-29, offline only. Primary source is the retained ModMode
`tyres/output/reconstruction/modmode-runtime/0x14099f260.c/.asm` (image SHA-256
`f691415989272ff52276cfda631dd4cb81d723d6a6d6c3abac9768f8c95f55fa`).
The executable/TGM hashes and same-process identity are checked by
`tyres/tools/capture_rf2_qsa_matrix.py`. No process was attached while this
recorder was written or tested.

The native `99f260` automated caller runs exactly 100 full steps per call for
Fy/My, checks `9a46b0`, returns zero below completion and writes its result
before returning one. Its global test ID is flattened as
`5 * ((pressure*nTemperature + temperature)*nRotation + rotation) + case`, with
case 0 baseline, 1 Fx, 2 Mx, 3 Fy, 4 My. The recorder hooks the caller's
**return**, selects only case 4 and return value 1, and then copies the QSA
header through +0x3d8, all 28,980 native state records, 69 profile records,
mass, five adaptive globals, and exactly one LookupV2 record. The 36 matrix
doubles occupy QSA+0x2b8..0x3d7. That grid record starts at
`*(QSA+0xb48) + floor(testID/5)*(24+4*69)*8` and contains the baseline
header, twelve selected inverse values, and per-node fields. A synchronous
`onLeave` packet keeps these values in the same native epoch, before the UI
caller advances to the next test or refreshes display forces.

The entry gate uses the same PID and idle identity snapshot produced when the
R1 Fy trajectory recorder was armed. At capture time it rechecks the native
function prologue, controller vtable/QSA embedding, R1 profile triples, full
state dimensions, positive axis-vector bounds and the 300 structural-test
indices for this R1 grid (five pressures × three temperatures × four
rotations × five cases), fixed
pressure, Run Automated on, test ID and completed return. Its packet ceiling
is 5.3 MB. The bridge writes one raw packet and range metadata using a fresh
output directory, then unloads and detaches. The host rechecks range
addresses/lengths, raw hash, matrix and record finiteness, source/TGM hashes
and profile identity before writing compact observation/manifest JSON.

For the already running PID 57124, the parent may arm with the existing
same-process Fy `before.json` **only after reviewing the current runtime
identity and deciding that another hook is appropriate**:

```powershell
python tyres/tools/capture_rf2_qsa_matrix.py 57124 tyres/cache/tgm/BFGoodrich_g-ForceR1_205-50-R15x7__df045992c91e.tgm --identity tyres/output/reconstruction/r1-native-fy-trajectory-20261129/before.json --out tyres/output/reconstruction/FRESH_MATRIX_CAPTURE --timeout 7200
```

The packet observes one completed operating point; it does not prove the
offline matrix, generate the rest of the lookup grid, or validate real tyre
physics. A comparison must independently rebuild that point's five converged
structural observations, 36 compliance entries, six inverse solves and twelve
stored values under matching P/T/omega² and source state. The captured final
state/profile allow a same-epoch observer check; the record header supplies
the native baseline subtrahend. A capture started after all structural cases
will time out without an observation rather than treat a partial test as a
matrix.

Preparation checks: `python -m unittest tyres.tools.test_capture_rf2_qsa_matrix`,
`python -m py_compile tyres/tools/capture_rf2_qsa_matrix.py`, and `node --check`
on both JavaScript files. A live capture has not been performed by this agent.
