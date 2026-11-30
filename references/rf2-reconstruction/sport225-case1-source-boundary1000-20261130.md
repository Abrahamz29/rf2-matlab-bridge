# Sport225 Case-1 source phases around step 1,000 (2026-11-30)

Historical counter-19 source capture: this run carried display counter 19
from the Case-0 checkpoint without the measured entry alignment. A matched
20,000-step native capture now establishes Case-1 entry counter 22; see
`sport225-case0-success-display-counter-source-fix-20261130.md`. The first
display update is non-expanding in both source runs. This report's projected
first expansion at Case-1 step 5,000 applies only to its old counter-19
source branch; the matching native branch first expands at step 2,000.

## Input and capture

`tyres/tools/capture_source_sport_case1_boundary1000.py` starts from the
independently completed source Case-0 checkpoint and the measured zero-force-
recompute Case-1 entry. It runs `axisymmetric_step`, `completion_metric`,
`adaptive_update`, then the modeled controller display update in the same
order as `solve_sport_case1_bounded.py`. The `report.json` source provenance
binds the TGM and executable SHA-256 values, source Case-0 report/checkpoint,
source modules, Python runtime and entry/display controls.

The ignored run directory is
`tyres/output/reconstruction/sport225-case1-source-boundary1000-20261130/`.
Its manifest SHA-256 is
`e11bb99c39473d1359b6bf4a36a710e08931456fd9d10ca4c8e7babbd2c23421`.
Seven full-state checkpoints, contact vectors and active previous-force
vectors cover integration `exit` and post-scheduler `scheduled_model` at
completed steps 999, 1,000 and 1,001, plus `after_display_model` at 1,000.
Each checkpoint passed immediate readback; offline report and artifact-hash
validation passed. The script does not use a native Case-1 return state as a
seed and does not model native UI-getter force rewrites.

## Source result

| Completed steps | Source force error (N) | Ramp | Damping | Exit / scheduled global counter |
| ---: | ---: | ---: | ---: | ---: |
| 999 | 14.738381607312814 | 1.0 | 0.99 | 20,998 / 20,999 |
| 1,000 | 14.727075733681735 | 1.0 | 0.99 | 20,999 / 21,000 |
| 1,001 | 14.714405615580906 | 1.0 | 0.99 | 21,000 / 21,001 |

The Case-1 display counter starts at 19. At the first 1,000-step controller
update it increments to 20; `update_axisymmetric_display` reports
`expanded=false`. All 11,956 position, velocity and force rows are unchanged
from `scheduled_model` to `after_display_model` at this boundary. Their
vector hashes are also equal. The independent, earlier source series reports
the exact same step-1,000 force error, ramp and damping.

The first actual modeled display expansion is at counter 24 after 5,000
completed steps. That modeled event alters positions and velocities, whereas
the previously captured native 5,000-step exit-to-next-entry event changes
stored forces in 294 rows. These are separate observations; the 1,000-step
native packet is needed to determine when the trajectories first diverge and
whether the native UI getter has any state effect at the first periodic update.

Verification:

```powershell
python -m py_compile tyres/tools/capture_source_sport_case1_boundary1000.py
python -B tyres/tools/capture_source_sport_case1_boundary1000.py --out tyres/output/reconstruction/<new-source-boundary-run>
```

The completed run passed the script's manifest validation. No external
information was used for this diagnostic.
