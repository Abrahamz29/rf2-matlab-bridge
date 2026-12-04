# Sport225 Case 2: source-only entry

Generated 2026-12-01 with
`python tyres/tools/capture_source_sport_case2_entry.py --out tyres/output/reconstruction/sport225-case2-source-entry-20261201`.
The checkpoint and report are in
`tyres/output/reconstruction/sport225-case2-source-entry-20261201/`.
Manifest SHA-256: `689073639616f3b5ac063635890a9c09daf60c5cf751ee27403510df9cc8c888`.

The script validates the pinned TGM, the Case-1 terminal report and its
48,000-step checkpoint before building Case 2 from fresh TGM geometry. It
reuses the Case-1 global adaptive history (counter 68,000), ramp 1,
damping 0.9994810743991545, and the observed Case-1 success display counter
69. Case 2 is axisymmetric with zero selected force and X torque
141.39063403059978 Nm (`total_mass * 12.5`). Its initial step counter is
`0xffffffff`, with zero velocities and forces, 11,956 nodes, 5,856 bulk cells
and 58,560 tetrahedral records. Pressure is 335,425 Pa absolute and carcass
temperature 353.15 K.

`state.json.gz` saves every node and all dynamic bulk rotations;
`bulk.jsonl.gz` saves every bulk cell with reference positions, thermal scale,
tetrahedral rotations, gradients, Lamé coefficients and geometry maps.
`control.json` saves the carried controller and display values. The manifest
hashes each file and binds the previous Case-1 checkpoint/report, source
provenance, TGM, executable identity and Case-2 settings. Readback reproduced
the entire dynamic state and every bulk cell.

This is a **source-only** pre-step entry. It uses no future native Case-2
measurement. The actual native Case-2 entry display counter and any UI/getter
effects remain unobserved; compare them when the same-process native handoff
is captured. If native entry shows additional display ticks, retain this
checkpoint as the pre-UI source state and model those ticks explicitly.

Sources: local pinned TGM, validated Case-1 source checkpoint/report and
the project's reconstructed `structural_settings`/`prepare_structural_test`
code. No external source was used.
