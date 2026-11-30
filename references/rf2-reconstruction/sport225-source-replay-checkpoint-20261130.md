# Sport225 source replay checkpoint

Implemented 2026-11-30 for `tyres/tools/compare_sport_case5_start_to512.py`.
The replay can save a state after a selected counter and resume from that
counter plus one. A checkpoint stores all 11,956 position, velocity and force
triples, 5,856 cells × 10 tetrahedra × 9 rotation doubles, the QSA ramp,
damping, plane, patch feedback, width and counter, plus the five-field
adaptive history. Static masses and cell coefficients are rebuilt from the
exact TGM at load time. Payload size is 5,077,252 bytes, little-endian typed
integers and binary64 values; no serialized Python objects are executed.

The manifest checks payload SHA-256, start/target native manifest SHA-256,
TGM and executable SHA-256, controls, the active QSA source dependency closure,
Python/runtime identity, and optional bulk DLL and parity-report hashes.
Changed solver code or inputs cause a resume rejection. The checkpoint is
written to a fresh directory, with the manifest written last. It preserves
source state, **not** a native step state; it cannot cure the current
start-to-512 divergence.

The source fingerprint was narrowed after the initial implementation. It
now follows the transitive Python import closure of the active QSA preparation,
step, adaptive/convergence and optional bulk modules, and includes the TGM
parser and replay/checkpoint scripts explicitly. It does not include unrelated
`runtime_*` reconstruction modules. A targeted fake-tree test verifies that
changing an imported QSA module or the TGM parser changes the digest, while
changing an unrelated runtime module does not. This fingerprint revision is
a **version boundary**: checkpoints written with the earlier all-module
fingerprint will be rejected and must be regenerated. The loader does not
accept a weaker legacy hash.

Targeted verification used the existing Sport225 case-5 start and counter-512
captures, exact TGM, hash-bound bulk DLL and its full-step parity report.
An uninterrupted four-step replay and a 0–1 then 2–3 resumed replay produced
identical terminal payload bytes and SHA-256. First-force comparisons agreed.
A deliberately altered payload was rejected by its SHA gate. The focused
test `python -m unittest tyres.tools.test_qsa_replay_checkpoint` passed in
56.585 seconds. This establishes checkpoint fidelity for the first four
steps and the tested environment; it does not validate a later native epoch.

A complete source checkpoint at counter 32 was then generated in 57.76 s:
`tyres/output/reconstruction/sport225-case5-source-counter32-checkpoint-20261130/`,
payload SHA-256
`26b7206c6134592040b25cb93e4dfd086eae2bdef18055f0afd63cee75b05f30`.
Its counter-0, 3, 31 and 32 dynamic diagnostics match the earlier uninterrupted
0-to-512 report exactly after excluding wall-clock fields. This is a prepared
**source** state for the future native scheduler comparison, not a captured
native counter-32 state.

The same counter-32 checkpoint was resumed through counter 512 in 836.49 s.
All 20 recorded dynamic checkpoints, excluding wall-clock fields, match the
earlier uninterrupted 0-to-512 replay exactly, including the counter-512
position, velocity and previous-force comparison with native. The resumed
report is `tyres/output/reconstruction/sport225-case5-resumed32-to512-20261130.json`,
SHA-256 `c947c1efc6d54d30d8dcfff4034ee850d3bb06f778082bd1c74527af1512505d`.
This verifies the saved source trajectory over the full remaining interval;
it does not turn its historical counter-512 comparison into parity. That
comparison used a native pre-integration bulk packet against a source
post-integration state, so its reported position/velocity gap includes one
step of motion (`sport225-step512-cross-run-phase-audit-20261130.md`). A
later phase-aligned native midpoint capture matches this source exactly at
selected counter 64 and first differs at selected counter 128; its
counter-512 position gap is at most 7.103e-9 m.

Usage, with a fresh checkpoint directory:

```powershell
python tyres/tools/compare_sport_case5_start_to512.py tyres/output/reconstruction/sport225-patch-step-20261130-41896 tyres/output/reconstruction/sport225-step512-rotation-20261130-30684 tyres/scenarios/qsa_matrix_validation/sport225_onepoint_legacy.tgm --out tyres/output/reconstruction/start-to32.json --max-steps 33 --deadline-seconds 300 --bulk-helper tyres/output/reconstruction/native/rf2_bulk.dll --parity-report tyres/output/reconstruction/sport225-native-bulk-parity-20261130.json --checkpoint-at 32 --checkpoint-out tyres/output/reconstruction/start-to32-checkpoint
python tyres/tools/compare_sport_case5_start_to512.py tyres/output/reconstruction/sport225-patch-step-20261130-41896 tyres/output/reconstruction/sport225-step512-rotation-20261130-30684 tyres/scenarios/qsa_matrix_validation/sport225_onepoint_legacy.tgm --out tyres/output/reconstruction/start-to512-resumed.json --max-steps 513 --deadline-seconds 3600 --bulk-helper tyres/output/reconstruction/native/rf2_bulk.dll --parity-report tyres/output/reconstruction/sport225-native-bulk-parity-20261130.json --resume-from tyres/output/reconstruction/start-to32-checkpoint
```

Local source inputs: the two capture directories above,
`tyres/reconstruction/qsa_step.py`, `qsa_automated.py`,
`qsa_force_assembly.py`, `qsa_bulk.py` and the replay script. No external
source was used.
