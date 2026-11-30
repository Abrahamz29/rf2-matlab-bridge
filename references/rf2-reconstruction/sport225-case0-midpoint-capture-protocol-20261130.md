# Sport225 structural Case-0 midpoint protocol

Prepared 2026-11-30 from the retained local ModMode callsite disassembly,
`capture_rf2_sport_combined_firststeps.*`, the successful fresh Case-0 packet
`sport225-case0-firststeps-combined-20261130-pid46568`, and the corrected
source runner. The current source trajectory matches the native run bitwise
through counter 3 but differs slightly at the independently converged
step-20,000 return; see
`sport225-case0-completed-native-comparison-20261130.md`.
**No new native attachment or tTool run has been made for this protocol.**

`tyres/tools/capture_rf2_sport_case0_midpoints.py` is a read-only recorder
for a separately authorized *fresh* one-point Sport225 automated run. It
selects Case 0 at `0x14099f260`, verifies the integration call at
`0x1409a3cd0` comes from `0x1409a09bc` with mode 1, and records counters
**3, 4, 5, 7, 15, 16, 17, 31, 32, 33, 63, 64 and 65**. Each counter has
an integration-exit packet and a next-entry packet after the adaptive
scheduler. The first selected counter rechecks the already known exact
boundary in the *new* process. Counters 31–33 and 63–65 surround the
32-step cell-rotation refresh.

Each phase stores the 0x2a0-byte QSA header, 0x30-byte scheduler globals and
all 11,956 node records at 0xb0 bytes each. The 26 packets total 54,729,376
raw bytes. The hook gates executable code signatures, exact one-point TGM
and compact lookup, virgin idle controller, pressure/temperature/rotation,
Case ID, dimensions, thread, callsite and allocation stability. The bridge
writes each packet atomically with a SHA-256 label. The Python validator
checks packet shape, identity, counter sequence and byte-identical node state
between exit and scheduled phases; it rejects a changed scheduler count.
It detaches on the entry after counter 65. It never clicks or writes tTool.

After a fresh tTool instance is loaded and `Run Automated` is still off,
start the recorder and wait for `ARMED`. Then start exactly one automated
run in that same instance; stop that UI run after recorder completion:

```powershell
python -B tyres/tools/capture_rf2_sport_case0_midpoints.py <fresh-pid> tyres/scenarios/qsa_matrix_validation/sport225_onepoint_legacy.tgm --out tyres/output/reconstruction/sport225-case0-midpoints-<run-id> --timeout 7200
```

The companion comparison independently initializes Case 0 from the TGM,
performs the two pre-integration force recomputes, advances the native-derived
scheduler and compares each selected phase without seeding dynamic native
node state:

```powershell
python -B tyres/tools/compare_sport_case0_midpoints.py tyres/output/reconstruction/sport225-case0-midpoints-<run-id> tyres/scenarios/qsa_matrix_validation/sport225_onepoint_legacy.tgm --out tyres/output/reconstruction/sport225-case0-midpoint-comparison-<run-id>.json
```

The first mismatching selected phase identifies a bounded interval, not
automatically the exact instruction or step. These packets do not contain
persisted cell rotations or within-step force stages. A mismatch at counter
4 gives an immediate one-step target; if 4 and 5 remain exact, later selected
phases bracket the drift and a narrower capture can follow.

Offline checks: the retained native counter-3 exit/scheduled pair passes the
new shape validator; a one-byte packet mutation is rejected. An independent
TGM replay matches that retained pair bitwise. Three targeted Python tests,
Python syntax compilation and both JavaScript syntax checks pass. These
checks validate the prepared path, not a future live hook completion.
