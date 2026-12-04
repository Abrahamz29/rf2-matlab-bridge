# Sport225 Case 3: source-only full-3D entry from completed Case 2

Generated 2026-12-04 with
`tyres/tools/capture_source_sport_case3_entry.py` under
`tyres/output/reconstruction/sport225-case3-source-entry-20261204/`.
The input is the source-only Case-2 completion report
`tyres/output/reconstruction/sport225-case2-source-bounded-seg03-20261204.json`
and matching `.checkpoint` directory. The initializer checks the checkpoint
manifest and source provenance, reloads the full dynamic state, recomputes
the Case-2 completion metric, and requires the report's exact metric, step,
adaptive counter and display to agree. Case 2 completed at **30,000** local
steps/global **98,000**, residual **0.00016560232559769636 N** below
**0.00019311250722447982 N**. An earlier valid but incomplete 999-step
Case-2 checkpoint was separately rejected before any output was created.

Case 3 rebuilds the tyre from pinned TGM geometry as a **full 3D** structural
test. Its 11,956 nodes retain the virgin positions and masses, while all
initial forces and velocities are zero and the local step counter is −1.
The prescribed load is `Fy=452.45002889791925 N = 40×TotalMass`; other
force and all torque components are zero. Pressure is 335,425 Pa absolute
and carcass temperature is 353.15 K. The Case-2 adaptive history, global
counter 98,000, ramp 1.0, damping 0.9994915039122506 and display counter
100 are carried as controls. Case-3 native display/getter transition remains
an observation to apply at first-step replay, not an assertion of this
source initializer.

The output includes `state.json.gz`, `bulk.jsonl.gz`, `control.json`,
`manifest.json` and `report.json`. The manifest SHA-256 is
`6132c8e4f22135d6824624d8a5c6172117b9d574750eac1fe88caf1d3d3f772a`.
It binds the completed Case-2 checkpoint/report, source code and settings,
TGM and executable identity. Checkpoint readback verified all 5,856 bulk
cells and 58,560 tetra records, as well as the dynamic state. This is a
source-only initial condition; it does not yet prove Case-3 first-step or
later native parity.

Reproduce from repository root with a fresh output folder:

```powershell
python -B tyres/tools/capture_source_sport_case3_entry.py --out tyres/output/reconstruction/FRESH_CASE3_SOURCE_ENTRY --case2-report tyres/output/reconstruction/sport225-case2-source-bounded-seg03-20261204.json --case2-checkpoint tyres/output/reconstruction/sport225-case2-source-bounded-seg03-20261204.checkpoint
```

Sources are the pinned local Sport225 TGM and source Case-2 checkpoint. No
external source was used.
