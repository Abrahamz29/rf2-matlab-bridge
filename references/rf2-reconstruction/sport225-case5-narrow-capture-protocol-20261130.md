# Sport225 case-5 narrow state and rotation protocol

Prepared 2026-11-30 from the retained installed ModMode `.text`, the successful
same-invocation case-5 midpoint packet (PID 32156),
`capture_rf2_sport_case5_midpoints.*`, and the verified step-512 bulk-cell
layout in `capture_rf2_sport_patch_rotation_refresh.*`. This is a prepared
protocol; **no new native run or parity result** is claimed.

The PID 32156 source comparison is bitwise exact at counter 64 and divergent
at the next selected counter 128. The new read-only recorder samples case-5
counters **64, 65, 95, 96, 97 and 128**, each immediately after the integration
step and after its adaptive scheduler update. Every phase retains the complete
11,956 node records, QSA header, process scheduler globals and all persisted
rotations: 5,856 cells × 10 tetrahedra × 9 binary64 values = **527,040
rotation words** (4,216,320 bytes) per phase. Each cell packet also carries
its eight node pointers (374,784 bytes per phase), so the comparator can
verify native cell order against source topology. Rotation records come from
each cell's `+0x108 + tetra*0x118` field, split into twelve 512-cell or shorter
chunks. The capture is about 80 MB before JSON metadata.

The hook checks the installed executable signatures at the structural caller,
step, force, bulk and bulk-call site; exact TGM/compact lookup; virgin stopped
Sport225 idle state; one-point axes; case ID 5; full three-dimensional mode;
step call site and thread; sequential counters; node, profile and cell
allocation bounds. The bridge requires the ordered 12 state phases and 144
rotation/topology chunks, each atomically written and SHA-256-labelled. The Python
validator checks their shape, identities, hashes and common allocation, and
requires every exit/scheduled rotation/topology chunk pair to be byte-identical.
Nothing in these tools clicks tTool or writes to its process.

For a separately authorized fresh tTool run, attach to its new PID while
`Run Automated` is off. After `ARMED`, start one automated run in that same
window; stop it after the recorder reports completion:

```powershell
python -B tyres/tools/capture_rf2_sport_case5_narrow.py <fresh-pid> 'C:\Program Files (x86)\Steam\steamapps\common\rFactor 2\pTool\sp1.tgm' --out tyres/output/reconstruction/sport225-case5-narrow-<run-id> --timeout 7200
```

Then compare against the retained current-format source counter-32 checkpoint,
distinct native start/step-512 fixtures, exact TGM and vetted bulk helper:

```powershell
python -B tyres/tools/capture_rf2_sport_case5_narrow_compare.py tyres/output/reconstruction/sport225-case5-narrow-<run-id> tyres/output/reconstruction/sport225-case5-source-counter32-current-20261130 tyres/output/reconstruction/sport225-patch-step-20261130-41896 tyres/output/reconstruction/sport225-step512-rotation-20261130-30684 tyres/scenarios/qsa_matrix_validation/sport225_onepoint_legacy.tgm tyres/output/reconstruction/native/rf2_bulk.dll tyres/output/reconstruction/sport225-native-bulk-parity-20261130.json --out tyres/output/reconstruction/sport225-case5-narrow-comparison-<run-id>.json --deadline-seconds 1800
```

The comparator requires counter-64 node **and rotation** parity before
interpreting later selected states. It compares all node position, velocity,
current and previous force words plus controls/scheduler at each selection;
persisted source rotations are compared at **all six selected counters**, at
both phase barriers. The result identifies rotations as the first mismatched
field when that is the earliest selected difference. A mismatch at 65 isolates
the first single step after the last
known exact state. If 65 remains exact, 95/96/97 bracket the next 32-step
rotation refresh. A difference inside any unselected interval still needs a
closer oracle. These records do not include transient forces *inside* a bulk
call, and cannot alone localize an initial/bulk/link/pressure phase mismatch.

Offline verification: four synthetic unit tests pass (rotation packet shape,
tamper detection, scheduler-rotation stability, and one-word comparator mismatch);
the Python files compile
and both JavaScript files pass `node --check`. Synthetic packets do not prove
that a live native hook will complete or that the source trajectory matches.
