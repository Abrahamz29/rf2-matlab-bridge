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

For the retained ModMode build, `--crt-atan-source "path/to/rFactor2 Mod Mode.exe"`
loads the verified source-hashed CRT atan table and pairs it with the native
section sin/cos routine for ring rotation. The observer callbacks are local to
the pipeline; they do not replace process-wide math functions. Checkpoints
record the executable SHA-256 and the combined observer-code SHA-256 and
reject resume with a different observer backend or source. This reproduces
Sport225 Case-0 header word 4 bitwise from
the retained native solved state. The atan helper reconstructs ordinary small
ratios, finite subnormal/underflow paths and non-NaN axis/infinity values from
the retained source
([small-ratio audit](../../references/rf2-reconstruction/sport225-crt-atan-small-corner-audit-20261130.md),
[underflow audit](../../references/rf2-reconstruction/sport225-crt-atan-underflow-source-20261130.md)); this measured
Sport225 observer parity is not universal CRT exactness and does not establish
the reconstructed solver trajectory as native-exact.

At completion, native ring observers read the entire current allocation BEFORE
that frame's optional UI expansion. No extra all-sector expansion is injected for
convenience. The verified every-eighth-frame display helper then updates geometry.
Baseline yields header0..11, all five cases yield ring center/rotation, and existing
compliance assembly exposes the20assignedentries, four intermediate matrices,
six Gaussian solves and header12..23. Outer-node coordinate/normal record packing
is now emitted as `lookup_profile_f64`: four doubles per outer-layer profile
node in native LookupV2 order. Its 196 Sport225 values match the retained
native solved Case-0 state bitwise; the independently solved source endpoint
still has small drift, so this is not full record parity
([profile audit](../../references/rf2-reconstruction/sport225-case0-profile-direction-parity-20261130.md)). The later patch and
volume-polynomial suite remain separate work.

Tests cover fresh-source scheduling, completion gating, five correct modes,
analytic observation-to-inverse wiring, and split checkpoint/resume identity.
Synthetic observations verify orchestration only. The real R1 structural suite
has subsequently been started with this tool; its baseline has converged and
the first loaded case is still running, as recorded below. The separate bounded
relaxation has different initial force/history/controller semantics and is not
relabeled as Auto output.

Sources: `references/rf2-reconstruction/qsa-automatic-schedule.md` and
`qsa-automated-transition-audit.md`, local99f260 and7dc350 pseudocode/ASM.

## First actual R1 Auto block

Config `tyres/scenarios/qsa_structural_r1_captured_history.json` binds the stable
five captured zero-valued adaptive globals to the native snapshot hash. Zero was
measured, not inferred. The after-read displaycounter1461460 is an explicitly
selected offline phase: its capture was not stable. MXCSR was not captured;
nearest-even remains a documented assumption, so native trajectory equality is
not claimed.

The condition is source-grid indices(0,0,0):0Pa gauge,273.15K,rotation-squared0.
Initialization uses101325Pa absolute internal/ambient pressure. Captured timestep
7.304299170703125e-6s, multiplier0.13, ramp1, damping0.9995 and goalLoad-1 are
retained where99f260 does not overwrite them. Native structural settings replace
plane with(0,1,0),offset-2 and enable fixedpressure/autodamping. Goal-1 remains
disabled; no fit or force target adjustment is applied.

Actual execution completed one initialization frame plus one1000-step block.
Initial checkpoint confirms all force/velocity/contact entries zero and counter
FFFFFFFF. Final error1.048517106N exceeds0.000164099689N; progress1.251025%, hence
no completed baseline, no case advancement and no matrix record generated.
There were250adaptive samples, no divergence resets or stagnation caps, final
ramp1, damping0.9973631859 and contact0. All28,980statevectors/contact values were
reopened and finite. Frame2/checkpoint000002 is resumable under identical config.
Full adaptive trace and artifact hashes:
`references/rf2-reconstruction/r1-auto-first-block.json`.

The separate150kPa/298.15K bounded-relaxation trajectory is not this Auto test.

## First converged actual baseline

Frame19 completes the first source condition after18,000integration steps:
error0.0001528099282N <= threshold0.0001640996891N. The original criterion was
not changed. Header0..11 and native ring observations are stored. Airvolume is
0.023725375624645034m³. This is the actual Auto baseline at0Pa gauge/273.15K/zero
rotation, not the separate bounded150kPa/298.15K trajectory.

`references/rf2-reconstruction/r1-auto-baseline-converged.json` records metrics,
header, captured-history/config bindings and checkpoint hashes. Frame20 starts
Fx from fresh source geometry: allforce/velocity/contact entries zero,counter
FFFFFFFF, force40*TotalMass. Four loaded cases still must converge before the
matrix can be regarded as generated from this condition.

## Verified continuation with compiled bulk forces

Frame34 reaches14,000 Fx integration steps with residual0.020341999557N;
the loaded case has not converged. The finite checkpoint and batch hashes are
recorded in `references/rf2-reconstruction/r1-auto-frames27-34.json`.
The next bounded continuation uses the optional compiled hex-force kernel.
It preserves the force operation order and matched the complete Python state
in two full R1 steps, including a rotation-refresh step; see
`docs/tyre/rf2_compiled_bulk.md`. This changes execution cost, not the stopping
criterion, initialization, scheduler or meaning of the eventual matrix.

The compiled continuation through frame50 is stored in
`references/rf2-reconstruction/r1-auto-frames35-42-compiled.json` and
`references/rf2-reconstruction/r1-auto-frames43-50-compiled.json`. The latter
records verified finite checkpoint files and the Fx residual after30,000 loaded
steps:0.008956480490487135N against the unchanged0.0001640996890820712N
threshold. Fx was still incomplete at frame50.

The next bounded continuation completed frame58 and is recorded in
`references/rf2-reconstruction/r1-auto-frames51-58-compiled.json`. Fx then had
38,000 loaded integration steps and residual0.005698118973534848N against the
same0.0001640996890820712N threshold. The checkpoint is finite and resumable;
Fx remains incomplete. Subsequent blocks may use the separately parity-checked
bulk-topology index described in `rf2_axisymmetric_topology_cache.md`.

Further bounded continuations are recorded in
`references/rf2-reconstruction/r1-auto-frames59-66-compiled.json` and
`references/rf2-reconstruction/r1-auto-frames67-74-compiled.json`. At frame74,
54,000 Fx integration steps give a combined node-force residual of
0.001701580029578592 N against the unchanged 0.0001640996890820712 N
threshold. The 28,980-node checkpoint is finite and resumable; Fx has not
converged and the 6x6 compliance matrix has not yet been assembled. This
residual measures the current structural relaxation, not an observed force
error between the reconstruction and native tTool.

Three more bounded batches reached frame98 with Fx residual
0.00019259917876181148 N after78,000 loaded steps; see
`references/rf2-reconstruction/r1-auto-frames75-82-compiled.json`,
`references/rf2-reconstruction/r1-auto-frames83-90-compiled.json` and
`references/rf2-reconstruction/r1-auto-frames91-98-compiled.json`.
At frame100, Fx **converged** after80,000 loaded steps: maximum node force
0.00010116461446456077 N plus mean0.00005699451903044056 N equals
0.00015815913349500132 N, below the unchanged0.0001640996890820712 N
threshold. The finite checkpoint, ring observations and source/config hashes
are recorded in `references/rf2-reconstruction/r1-auto-fx-converged.json`.
This is an offline reconstructed QSA result, not native tTool end-state parity.
The runner initialized Mx next; all five completed structural tests are still
required before full compliance-matrix reduction.

The compiled continuation through frame122 is in
`references/rf2-reconstruction/r1-auto-frames107-114-compiled.json` and
`references/rf2-reconstruction/r1-auto-frames115-122-compiled.json`. Mx
converged at frame121 after20,000 loaded steps: maximum force
0.00011078744999733541 N plus mean0.000043582444017180774 N gives
0.00015436989401451618 N, below the same threshold. Its finite checkpoint,
ring observation and hashes are in
`references/rf2-reconstruction/r1-auto-mx-converged.json`. Frame122 freshly
initializes full-circumference Fy; no Fy integration has yet occurred there.
Baseline, Fx and Mx are the three completed offline observations, while the
full6x6 reduction still requires Fy and My.
