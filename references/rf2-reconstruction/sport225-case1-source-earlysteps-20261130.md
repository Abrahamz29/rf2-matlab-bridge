# Sport225 Case-1 source early-step phase capture (2026-11-30)

## Purpose and identity

The bounded diagnostic `tyres/tools/capture_source_sport_case1_earlysteps.py`
starts from the independently completed source Case-0 checkpoint and the
observed zero-recompute Case-1 entry. It uses the same `_source_start(0)`,
`_recompute(..., 0)`, `axisymmetric_step`, `completion_metric`, and
`adaptive_update` calls as `solve_sport_case1_bounded.py`. The source
provenance in `report.json` binds the TGM, ModMode executable, Case-0 report
and checkpoint, linked native entry comparison, source files, Python runtime,
and entry/display controls. The capture script's own SHA-256 is also recorded.

The ignored local output is
`tyres/output/reconstruction/sport225-case1-source-earlysteps-20261130/`.
Its manifest SHA-256 is
`aa7a8de79e8a07be23c8b9f73b30b8660d6cec96bf1c2df5fa20d52e873965cd`.
The manifest binds eight full dynamic-state checkpoints, eight contact
vectors, eight active previous-force vectors, and the report. Every state
checkpoint is read back against the prepared static model immediately after
writing. The diagnostic stops after exactly 100 local integrations; it does
not create a lookup record.

## Phase definitions

- `exit`: directly after `axisymmetric_step` for completed local step
  1, 2, 8, or 100, before the modeled adaptive scheduler update.
- `scheduled_model`: after `completion_metric` and `adaptive_update` have
  updated history and ramp, before the next source integration. No display
  expansion occurs in these first 100 steps.

These are source analogues of native `9a3cd0` return and the next call entry.
The source does **not** model a native UI-getter force rewrite between those
events. This output must be compared phase by phase with the native early-step
packets before claiming parity. The source `StepResult` exposes previous-force
history for the 98 active nodes; it does not retain native-style previous-force
slots for every inactive node. The full source position, velocity, stored-force,
mass, bulk rotation and control state is in each checkpoint; all 11,956
contact magnitudes are in a separate little-endian float64 vector.

| Completed step | Source force error (N) | Ramp | Damping | Exit scheduler counter | Scheduled-model counter |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 182.0808957551621 | 0.9037999999999831 | 0.9995 | 20,000 | 20,001 |
| 2 | 151.6730003973403 | 0.903999999999983 | 0.9978196499865567 | 20,001 | 20,002 |
| 8 | 132.7797199272031 | 0.9051999999999829 | 0.993271817993652 | 20,007 | 20,008 |
| 100 | 80.99231615501668 | 0.9235999999999809 | 0.99 | 20,099 | 20,100 |

For all four source pairs, position, velocity, stored-force, contact, and
active previous-force vector hashes are unchanged from `exit` to
`scheduled_model`; only the modeled scheduler state can change. This is a
property of this source path, not an assertion about the native inter-call
boundary. The existing native midpoint capture at step 5,000 instead observed
a 294-row stored-force rewrite between return and next call entry.

## Verification and next comparison

`python -m py_compile` passed for the capture and test scripts. The narrow
two-step test passed checkpoint roundtrip, phase order, scheduler count,
known first-step force error, and rejection of a damaged contact vector.
The full 100-step run and manifest validation completed successfully.

The next comparison should first check the native Case-1 entry against the
source entry, then compare each native `counter{0,1,7,99}_exit` to the
corresponding source `exit` at the same completed step. Compare all positions,
velocities and stored forces, separating the 98 active nodes from the inactive
nodes; compare contact magnitudes, ramp, damping, force error, and active
previous-force history. Next compare native `scheduled` to source
`scheduled_model` and describe any native-only inter-call transition. The
earliest unequal field and phase is the next stage to investigate. The source
output alone does not establish native integration parity or Case-1 convergence.

Reproduce with a fresh output directory:

```powershell
python -B tyres/tools/capture_source_sport_case1_earlysteps.py --out tyres/output/reconstruction/<new-source-earlysteps-run>
python -B tyres/tools/test_capture_source_sport_case1_earlysteps.py
```

All inputs and evidence for this diagnostic are local project files; no
external source was used.
