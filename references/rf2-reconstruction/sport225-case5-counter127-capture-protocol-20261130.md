# Sport225 Case 5: counter-127 bracket protocol

Prepared 2026-11-30 from the successful same-invocation Case-5 capture and
source comparison in `sport225-case5-narrow-native-comparison-20261130.md`.
That run is bitwise exact through counter 97 and differs at selected counter
128. This protocol was written before the new run; the completed measurement
and conditional replay are documented in
`sport225-case5-counter127-conditional-parity-20261130.md`. The recorder targets one
fresh invocation at counters **97, 112, 127 and 128**, each immediately after
integration and at the following entry after adaptive scheduler update.

The read-only recorder is `tyres/tools/capture_rf2_sport_case5_127.py` with
its adjacent Frida script and Node bridge. It captures the 0x2a0 QSA header,
0x30 scheduler globals, all 11,956 node records at 0xb0 bytes, and all
5,856 cells' ten 9-double persisted rotations plus eight node pointers.
There are eight state phases and 96 rotation chunks; the binary payload is
53,568,640 bytes before metadata. The last packet is counter-128 scheduled,
then the hook detaches before integration of step 129.

The Python preflight requires the exact installed ModMode executable and
one-point `sp1.tgm` hashes, compact lookup, virgin idle controller and
source/profile identity. The hook checks function signatures, pressure,
temperature, zero rotation, dimensions, Case ID 5, call site, thread,
sequential step counter and stable state/profile/cell allocations. The bridge
enforces phase and chunk order and writes SHA-256 labelled packets atomically.
The validator checks hashes, ranges, complete node and rotation coverage,
thread/allocation identity and byte-identical state/rotations between each
exit and scheduled packet. This tool never starts or stops tTool.

After a fresh `+tTool +multiple +trace=2` process loads byte-identical
`pTool/sp1.tgm`, confirm 49 profile nodes and `Run Automated` off. Start the
recorder against **that** new PID, wait for `ARMED Sport case-5 counter-127
recorder`, then start one automated tTool run in the same window. Stop
`Run Automated` after the recorder writes its manifest:

```powershell
python -B tyres/tools/capture_rf2_sport_case5_127.py <fresh-pid> 'C:\Program Files (x86)\Steam\steamapps\common\rFactor 2\pTool\sp1.tgm' --out tyres/output/reconstruction/sport225-case5-127-<run-id> --timeout 7200
```

The independent source comparison resumes the hash-bound, current-format
counter-32 checkpoint and requires a bitwise counter-97 numeric anchor before
interpreting later phases. Its result reports cross-run plane-offset and
absolute scheduler-counter differences separately:

```powershell
python -B tyres/tools/compare_rf2_sport_case5_127.py tyres/output/reconstruction/sport225-case5-127-<run-id> tyres/output/reconstruction/sport225-case5-source-counter32-current-20261130 tyres/output/reconstruction/sport225-patch-step-20261130-41896 tyres/output/reconstruction/sport225-step512-rotation-20261130-30684 tyres/scenarios/qsa_matrix_validation/sport225_onepoint_legacy.tgm tyres/output/reconstruction/native/rf2_bulk.dll tyres/output/reconstruction/sport225-native-bulk-parity-20261130.json --out tyres/output/reconstruction/sport225-case5-127-comparison-<run-id>.json --deadline-seconds 1800
```

If counter 127 is exact and 128 differs within this same run, the first
divergence is step 128; capture pre/post rotation refresh and force/bulk
phases there. If 127 differs, counter 112 divides the interval into
98–112 and 113–127. A first mismatch at 112 still needs a closer phase
oracle. A difference at counter 97 invalidates the source anchor and
withholds later parity claims. The first mismatching **field** at a selected
boundary is observational and does not by itself establish cause.

Offline verification: three targeted Python tests pass, including retained
native counter-97 and counter-128 packet validation and one-byte rotation
tamper rejection. The three Python modules compile and both JavaScript files
pass `node --check`. These checks establish prepared recorder integrity,
not successful attachment or a future solver result.
