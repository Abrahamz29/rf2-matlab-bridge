# Sport225 case-5 midpoint source comparison

Prepared 2026-11-30 for the future native midpoint recorder in
`sport225-case5-midpoint-capture-protocol-20261130.md`. The comparator is
`tyres/tools/compare_sport_case5_midpoints.py`; no new native midpoint run was
used to build it.

## Current source anchor

The original source counter-32 checkpoint used an older, broader source-file
fingerprint. The current loader correctly rejects that manifest. A new typed
counter-32 checkpoint was generated offline from the retained PID-41896
start packet, PID-30684 counter-512 anchor, exact one-point TGM, and verified
bulk DLL/parity report:

```powershell
python -B tyres/tools/compare_sport_case5_start_to512.py tyres/output/reconstruction/sport225-patch-step-20261130-41896 tyres/output/reconstruction/sport225-step512-rotation-20261130-30684 tyres/scenarios/qsa_matrix_validation/sport225_onepoint_legacy.tgm --max-steps 33 --deadline-seconds 300 --bulk-helper tyres/output/reconstruction/native/rf2_bulk.dll --parity-report tyres/output/reconstruction/sport225-native-bulk-parity-20261130.json --checkpoint-at 32 --checkpoint-out tyres/output/reconstruction/sport225-case5-source-counter32-current-20261130 --out tyres/output/reconstruction/sport225-case5-source-counter32-current-report-20261130.json
```

The regenerated payload is 5,077,252 bytes with SHA-256
`26b7206c6134592040b25cb93e4dfd086eae2bdef18055f0afd63cee75b05f30`,
**identical** to the old payload. Its new source digest is
`ed42544c0510490ac6196659f0a7a01f374f13b6f08e35c0b3a712bfb3d94a7a`.
The 33-step run took 81.85 s and reproduced the native first force in
35,868/35,868 components. These ignored artifacts preserve a current-format
source anchor without accepting the old manifest.

## New native packet comparison

After the separately approved midpoint capture is complete, run with fresh
output path:

```powershell
python -B tyres/tools/compare_sport_case5_midpoints.py tyres/output/reconstruction/sport225-case5-midpoints-<run-id> tyres/output/reconstruction/sport225-case5-source-counter32-current-20261130 tyres/output/reconstruction/sport225-patch-step-20261130-41896 tyres/output/reconstruction/sport225-step512-rotation-20261130-30684 tyres/scenarios/qsa_matrix_validation/sport225_onepoint_legacy.tgm tyres/output/reconstruction/native/rf2_bulk.dll tyres/output/reconstruction/sport225-native-bulk-parity-20261130.json --out tyres/output/reconstruction/sport225-case5-midpoint-comparison-<run-id>.json --deadline-seconds 1800
```

The comparator revalidates all native packet hashes, dimensions, case ID,
chronology, thread/allocation, executable/TGM/compact input and generated
Frida-script hash. It requires a distinct native midpoint PID and the same
stable QSA controls as the TGM-built source start. The typed checkpoint loader
requires current Python runtime, active source digest, start/anchor manifests,
TGM/EXE, DLL parity and exact controls. Counter 32 must match the **new**
native invocation before later differences are interpreted.

At each selected counter the comparison reports bitwise binary64 counts for
position, velocity and **current force** at node offsets `+0x30`, `+0x18`
and `+0x00`. Starting at counter 33, it also compares the prior source force
with the native **previous-force** slot `+0x98`; counter 32 lacks the source
counter-31 force vector. It compares ramp, damping, plane offset and scheduler
history before and after adaptive scheduling. The first mismatched selected
counter and field give an interval bounded by the last exact selected counter.
A gap between selected counters still requires a narrower native oracle.

Verification: three focused tests passed, including 35,868/35,868 bitwise
position, velocity and current-force words at the retained same-invocation
counter-32 packet using the regenerated checkpoint. Python compilation and
`git diff --check` passed. This verifies the comparator's anchor and field
mapping, not any unrecorded midpoint or completed Patch solution.
