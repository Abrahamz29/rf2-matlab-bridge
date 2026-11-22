# First five Auto-QSA structural tests

`tyres/tools/run_qsa_structural.py` drives a source-backed frame state machine in
`qsa_structural_pipeline.py`. It initializes fresh geometry/materials for baseline,
Fx,Mx,Fy,My, runs native1000/100-step blocks, and advances only after the exact
completion metric reaches100. Initialization occupies its own frame, with no
relaxation batch. The baseline and X cases are axisymmetric; Y cases use the full
assembly. No patch suite or complete generated TGM is claimed.

The config JSON requires `settings` (existing source-step schema), `condition`
with `gauge_pressure`, `temperature`, `rotation_squared`, explicit `adaptive_history`
(counter, previous_mean, previous_previous_mean, reference_mean, stagnant_samples),
`display_counter`, `rounding_policy`="nearest_even", and `initialization_provenance`.
Unknown native global values must be supplied and identified, not silently zeroed.
CVTSD2SI rounding follows explicit default-MXCSR nearest-even; other modes are not
implemented. Ramp/damping carry between fresh tests, as the initializer does not
reset those fields.

Example command structure (requires an actual reviewed config):

```powershell
python tyres/tools/run_qsa_structural.py path/to/source.tgm --config path/to/config.json --frames 1 --out-dir path/to/fresh-output --sse-helper tyres/output/reconstruction/native/rf2_sse.dll
```

Each frame writes an atomic metadata marker after the compressed dynamic-state
checkpoint. Resume with `--resume path/to/checkpoint-000001` and a fresh output
directory. Source/config/helper and compressed-state hashes are checked; complete
mass/vector/rotation validation uses the shared checkpoint reader. Contact state,
case index, completion history, global adaptive history and display counter are
carried. Checkpoint iteration here means controller frame, not integration step.

At completion, native ring observers read the entire current allocation BEFORE
that frame's optional UI expansion. No extra all-sector expansion is injected for
convenience. The verified every-eighth-frame display helper then updates geometry.
Baseline yields header0..11, all five cases yield ring center/rotation, and existing
compliance assembly exposes the20assignedentries, four intermediate matrices,
six Gaussian solves and header12..23. Outer-node coordinate/normal record packing
and the later patch/volume-polynomial suite remain separate work.

Tests cover fresh-source scheduling, completion gating, five correct modes,
analytic observation-to-inverse wiring, and split checkpoint/resume identity.
Synthetic observations verify orchestration only. The real R1 structural suite
has NOT been executed by this tool; the ongoing bounded relaxation has different
initial force/history/controller semantics and is not relabeled as Auto output.

Sources: `references/rf2-reconstruction/qsa-automatic-schedule.md` and
`qsa-automated-transition-audit.md`, local99f260 and7dc350 pseudocode/ASM.
