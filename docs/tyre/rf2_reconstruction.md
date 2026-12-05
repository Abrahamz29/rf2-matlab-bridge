# rFactor 2 reconstruction ledger

Status: the original four-package completion plan is verified in its stated
scenario scope and secured by pushed milestone `bf1b5578d319506b54d1525febf6337f31112113`.
The Sport225 one-point diagnostic matrix
pipeline now contains 110 genuinely converged source contact tests, all eleven
source R/D cases, and a generated 220-word Lookup. Its actual diagnostic TGM
bundle was read and bit-checked in MATLAB R2025b. This is not a finite
production-grid Lookup or a complete independent QSA/runtime tyre model. Target:
installed 1.1.3.4, with exact executable identity recorded
by the inventory command. File version alone is not a reproducible identity.

For the complete input-to-matrix-to-runtime chain, see
[`rf2_matrix_pipeline.md`](rf2_matrix_pipeline.md).
For physical entities, state variables and the properties required by an
independent implementation, see
[`rf2_physical_model_map.md`](rf2_physical_model_map.md).
For the exact-force boundary and the distinct meanings of native parity,
QSA residual and physical validation, see
[`rf2_force_exactness.md`](rf2_force_exactness.md).
The current parallel work packages and acceptance criteria are recorded in
[`rf2_completion_workplan.md`](rf2_completion_workplan.md).
A German illustrated walkthrough is available in
[`rf2_model_explained.html`](rf2_model_explained.html).

## Evidence rules

Every finding records artifact SHA-256, file offset or RVA, observation method,
interpretation, counter-test and remaining uncertainty. Static code inspection
does not establish observed runtime behavior. Similar output curves alone do
not establish an identical algorithm.

The original extractor's row hypothesis has now been checked against the
Dedicated reader and consumers: pressure is slowest and rotation fastest,
with 24 header doubles and four doubles per declared node. This does not prove
every field's physical meaning or equivalence of Dedicated and Mod Mode.
Keep raw offsets authoritative, including unknown fields. Files whose declared
node counts disagree with their payload size must not be reshaped as valid data.

## Verified progress, updated 2026-12-05

- **Current Sport225 Actual110 checkpoint:** The frozen warm V7 and actual V8
  series completed all 110 distinct contact-load integrations (eleven cases,
  ten tests each). The immutable [full110 manifest](../../tyres/output/reconstruction/sport225-patch-warm-all-actual-v8-manifest-full110-20261205.json)
  has SHA-256 `dee9a6e33eb4c93d8f5f5926d81492db1c69056169f1bac6ad806a2ac476316e`.
  Eleven source R/D wrappers were produced from the corresponding actual case
  states. The posthoc per-case native oracle totals are R88/176 and
  D84,077/84,084 bit-identical words, with maximum D difference 0.015625 Pa;
  no native R/D result was fed into source production. The fresh 70-test
  Lookup input is derived from and SHA-bound to the full110 manifest.
- **Current diagnostic export:** The final source Lookup V5 contains 220
  binary64 words (payload SHA-256
  `a726ec21af9ff94fc59c642a70842525671594e51643803d221c33a3c45d61b7`).
  The Actual110 bundle manifest has SHA-256
  `94743433c425f649cd8bd9eec18994547d1174202669801ef5d4339c9f68a276`.
  MATLAB R2025b verified Lookup1×220, R11×16 and D11×49×12×13, exact MAT
  word-bit roundtrip, and 44 R plus 44 D index witnesses read from individual
  source case files before concatenation. Its [review report](../../tyres/output/reconstruction/sport225-actual110-matlab-review-20261205.json)
  has SHA-256 `54b14a131329b8c892a6a85d76e3db54641a2c630a9d885b890d0f57ea82c5f2`.
  The three singleton volume headers remain NaNs; the TGM is diagnostic only.
  The separate [aggregate native Bundle observer](../../tyres/output/reconstruction/sport225-actual110-bundle-vs-native-20261205.json)
  subsequently passed its provenance, payload, Lookup CRC and all eleven
  Patch CRC gates (report SHA-256
  `a9ced5ca0d6ab0bc705bf912e5781471a40d48a4c4821c54e1421be418d16c49`).
  Its native word comparison is Lookup12/220, R88/176 and D84,077/84,084,
  with maximum D difference 0.015625 Pa. The complete Actual110 diagnostic
  data pipeline is thus checked, while native-seeded initial controls/grid,
  three nonfinite singleton Lookup words, lack of a general R1 QSA solver and
  lack of physical tyre measurements remain explicit limits. End audit and
  repository integration are separate. See the [Actual110 evidence](../../references/rf2-reconstruction/sport225-actual110-diagnostic-export-20261205.md)
  and [MATLAB interface](rf2_reconstruction_matlab.md).

### Earlier evidence and historical work-in-progress states

The following entries retain their original observation-time status. The
earlier Warm20, cold singleton-equivalence and synthetic transport-fixture
results remain useful lineage and method checks; their then-open 110-test
statements are superseded by the Actual110 checkpoint above.

- Warm20 is complete: all actual Case0/1 fits and their R/D records are
  retained. Case1 D is byte-identical to the native result (7,644/7,644
  words); Root checked all 30,576 bytes directly. The additive actual V8
  series has already converged its genuine Case2/Test0 at 12,800 steps;
  its remaining Cases2..10 are integrated individually. See the
  [Warm20 and V8-start evidence](../../references/rf2-reconstruction/sport225-warm20-and-actual-v8-start-20261205.md).

- Completion-scope audit against the first workplan (`7feff7e`) confirms
  110 explicitly named contact-load cases. The final dataset will contain
  110 actual integrations: completed V7 Cases0/1, then ongoing additive V8 Cases2..10
  with the unchanged V7/C4 solver. The five singleton-equivalent cases will
  also be genuinely computed. The earlier equivalence results remain
  separate diagnostics and are not counted as additional integrations.

- The first complete native-order warm Patch case is now Case0: the genuine
  legacy Test0 plus nine V7 successors supply all ten equilibria. Unchanged
  V3 processing gives 7,643/7,644 bit-identical D values, maximum error
  0.015625 Pa and RMS error 0.000178714 Pa; R is exact in 8/16 fields.
  Root independently reproduced the report and all four payloads byte for
  byte. Case1 has entered its fresh Test0 and continues separately; its
  cycle proof and the four tangential series remain open. See the
  [warm Case0 result](../../references/rf2-reconstruction/sport225-case0-warm-source-patch-rd-20261205.md).
- A native Patch transition audit found a real workflow difference: Test0
  resets its mesh, Test1 restores terminal positions, and Tests2..9 use
  `2*latest-previous` when the sequential cache is valid. Two controlled
  source-only computations with retained native-seeded input ancestry reduce
  Case7/Test1 and Test2 final-load differences from 1.63/3.40 N to about
  1.3e-8 N, and volume differences below 5e-16 m³. The V6 cold series is
  preserved and stopped after Case7/Test4. Additive V7 entry/handoff/solver
  code keeps the same C4 kernel, and passes zero/nonzero-force parity plus
  an independently checked direct-200 vs resumed-100+100 full-state test.
  The new native-order full series and its own equivalence certificate are
  still required. See the [reset audit](../../references/rf2-reconstruction/sport225-patch-native-test-reset-audit-20261205.md)
  and [causal comparison](../../references/rf2-reconstruction/sport225-patch-case7-warm-start-causal-probe-20261205.md).
- The preserved cold-source fixed-force Patch Case7/Test0 converges at step
  30,800. The original V5 resource ceiling at 30,000 remains preserved as
  an incomplete parent. An additive V6 counter adapter reuses the unchanged
  C4 DLL, with independent full-state/reference comparisons across aligned
  and unaligned boundaries. Root and the journaled series reproduce the
  same completed state. Final native contact-load/volume errors are
  9.68e-9 N and 9.72e-17 m³. V6 is stopped after Test4; the remaining
  Cases7..10 require the new warm workflow.
  See `../../references/rf2-reconstruction/sport225-patch-v6-60k-boundary-20261205.md`.
- The historical cold singleton source Lookup contains all 220 diagnostic words. Twenty
  genuinely integrated Case0/1 contact tests and a certified deterministic
  equivalence supply the seven volume cases. A genuine Case2/Test0 run
  confirms the representative physical state. Cases2..6 are labelled
  derived; their global counter advances correctly without invented solver
  checkpoints. The hardened certificate binds complete history, ramp,
  damping and predecessor hashes at every handoff. Root and an independent
  agent reproduce the full 1760-byte record exactly. Header9..11 have the
  same three IEEE NaN bit patterns as native; this remains a nonfinite
  diagnostic record, not a production lookup. See
  `../../references/rf2-reconstruction/sport225-source-singleton-lookup-record-v3-20261205.md`.
- Source Patch Case0 has completed all ten contact equilibria. Its R16 and
  49×12×13 D payload are now generated from verified source checkpoints;
  the initial structural/controller ancestry remains native-seeded.
  An input-boundary error was found and preserved: D load density needs
  the original TGM profile area, while plane preparation needs the inflated
  structural profile. The corrected V3 producer reduces the D RMS error
  from 2929.08 Pa to 97.44 Pa (0.03387% of native RMS); 8/16 R fields match
  bitwise. Root independently reproduced all four output payloads, the
  report and all 81 loaded source digests. Other cases continue in the
  provenance-preserving C block series. See
  `../../references/rf2-reconstruction/sport225-source-patch-rd-area-correction-v3-20261205.md`.
- A prospectively frozen warm R1 run now extends the evidence to 256 steps
  at 90 °C. It exposes a missing constructor degradation-history update:
  the unchanged v3 fails full-state parity from step 1 (0/256). The direct
  frozen force error reaches 0.588 N; Root's independent comparison report
  is byte-identical. The native cache generation wraps 255→0 at step 256.
  The failure and exact frozen sources are preserved; diagnosis and repair
  remain separate. See
  `../../references/rf2-reconstruction/r1-v3-warm256-prospective-capture-20261205.md`.
- The separate post-capture R1 v4 supplies the constructor history tick and
  TGM degradation table. Root independently repeated both the native-hub
  comparison and the source-only straight-hub 256-step scene. The latter
  differs by at most 1.09e-9 N and 2.83e-10 Nm. Strict full-state parity is
  12/256 because a native uninitialized removal scratch slot changes contact
  administration from step 13. Defined source initialization is retained;
  active contact sets differ by up to three contacts. Step256 local
  temperature/thickness/history maxima are 1.94e-12 K, 8.68e-19 m and
  3.26e-19. This 0.107-s transient check leaves the archived prospective
  failure intact. See
  `../../references/rf2-reconstruction/r1-warm256-v4-source-result-20261205.md`.
- The first native fixed-force Patch Case7 step confirms −2500 N, automatic
  width −1→−2 and all 35,868 force components against source-built reference
  geometry. A separate setup version enables Cases7–10 without changing
  hashed Case0–6 checkpoints. This isolates the first force/setup boundary;
  full fixed-force contact trajectories are still required. See
  `../../references/rf2-reconstruction/sport225-case7-fixed-force-native-capture-plan-20261205.md`.
- R1 runtime v3 now initializes from the pinned TGM and an explicit flat
  scene without a native capture setup. All nine material records,
  including both sidewall Patch tables, are generated from source
  (66,744/66,744 compared bytes exact). Root independently rechecked all
  three 16-step trajectories at 50%, 0% and 25% slip, plus a TGM-only run
  and zero file opens after initialization. Native hub poses are external
  prescribed motion in the bitwise comparisons; the independently
  prescribed straight-hub force series differs by at most 1.05e-11 N.
  The scope remains this R1 TGM, flat material-zero terrain and 2400 Hz.
  See `../../references/rf2-reconstruction/r1-tgm-scene-runtime-v3-20261205.md`.
- The complete native Sport225 singleton-axis run has now finished all
  115 tests. A twice-checked idle snapshot preserves eleven final PatchR
  and PatchD blocks, all 110 test headers and the 220-word Lookup record.
  Header 9..11 are actually NaN (0xfff8000000000000), confirming the
  predicted zero-over-zero blend branch. Native F/V samples reproduce all
  44 final volume-fit coefficients bitwise. This is formula parity with
  native samples, separate from completing the source contact trajectories.
  The singleton dataset is not a finite production lookup export. See
  `../../references/rf2-reconstruction/sport225-final-patch-volume-oracle-20261205.md`.
- The Sport225 initial QSA controls no longer require a native idle seed
  in the new source branch. Thirteen source calibration trials reproduce
  the native relaxation time exactly; Root also independently recomputed
  it. A fresh source-only 100-step Case0 run matches the established first
  four-step state/controller checks and the available step-100 metrics.
  Its bounded continuation genuinely converges at step 22,000 with residual
  0.000125183 N below 0.000193113 N. Root rechecked all 24 parent hash links,
  the terminal metric and an independent four-step continuation. This remains
  separate from the older converged lineage; no mixed-lineage C is claimed.
  See `../../references/rf2-reconstruction/sport225-case0-source-idle-terminal-20261205.md`.
- The source LookupV2 precursor now derives 217 indexed words from the
  independently integrated Case0 and complete source compliance matrix.
  Header 9..11 remain absent. A separate provenance-checked producer
  derives their contact-load/air-volume samples and cubic fit from completed
  source Patch tests. Cases0/1 supply twenty actual tests. The original
  strict producer still requires seventy; a separate certified-equivalence
  assembler now closes the singleton diagnostic record without presenting
  derived cases as additional integrations. The singleton-axis validation TGM has a native
  volume-blend 0/0 branch when a selected side's constant coefficient is
  positive; the completed native run now confirms NaN in all three words,
  as documented above. See
  `../../references/rf2-reconstruction/sport225-source-lookup-precursor217-20261205.md`
  and `../../references/rf2-reconstruction/sport225-onepoint-volume-zero-division-branch-20261205.md`.
- A genuinely prospective R1 operating point at 40 mm deflection and zero
  prescribed slip failed at 1/16 full-state steps. It exposed a missing
  positive PatchV1 axis scale and a native post-force cache sweep. Both
  were reconstructed from retained code; the repaired version now matches
  all sixteen steps on both existing native runs. The frozen failure is
  preserved and is not relabelled as a heldout success. A third prediction,
  45 mm/25% slip, binds all 97 loaded source files and its comparator before
  native capture. That prospective 25% run subsequently passed all sixteen
  full-state steps; its exact frozen sources are archived separately. See
  `../../references/rf2-reconstruction/r1-heldout04-branch-and-cache-repair-20261205.md`
  and `../../references/rf2-reconstruction/r1-heldout045-slip25-capture-plan-20261205.md`.
- All five Sport225 one-point structural source tests now converge. Case4
  completes at step 12,400 with residual 0.014251043798718815 N, enabling
  the complete 6×6 compliance and compact inverse from five computed states.
  Compliance matches 32/36 native words; all new Fy/My fields are exact.
  Four prior Fx/Mx differences are at most 1.09e-17. Inverting native C
  reproduces all twelve stored native inverse words exactly, isolating the
  source inverse differences to those four C inputs. MATLAB independently
  reproduces all twelve source compact inverse values and their MAT roundtrip.
  Native idle initialization ancestry and the missing direct Case4 node
  trajectory comparison remain declared. See
  `../../references/rf2-reconstruction/sport225-case4-source-setup-20261205.md`
  and [the MATLAB interface](rf2_reconstruction_matlab.md).
- The earlier standalone R1 engine advances sixteen connected tyre steps without
  opening a file after initialization. An independent native sixteen-step
  recording validates every step's force/torque, defined contact-pool bytes,
  active list, friction cache, thermal sides, four gas scalars and all ten
  ring fields bitwise. Ninety-five observed removal reads use call-local
  scratch assigned earlier in the same force invocation; previous-call
  scratch carry is unnecessary. Explicit scene geometry and the TGM now
  generate initial segments, BVH topology/maps, sector layout and thirteen
  Patch-axis controls. Unresolved reader/material descriptors and sparse
  initial controls were one-time fixture inputs in that version. The TGM-only
  v3 initializer above closes that initialization boundary for the stated scene.
  See `../../references/rf2-reconstruction/r1-independent-runtime-engine-20261205.md`
  and `../../references/rf2-reconstruction/r1-runtime16-scratch-capture-20261205.md`.
- Sport225 Patch Case0/Test0 now genuinely converges after 13,700 source
  integration steps, with residual 0.0169666478015305 N below its
  0.019311250722448 N threshold. The next-test handoff independently
  recomputes this metric from checkpoint forces and masses. The retained
  native final record supplies 637 outer nodes: maximum position difference
  is 4.14e-14 m and maximum contact-load difference is 5.54e-10 N.
  Source geometry also produces the record's first sixteen doubles,
  summed contact load and air volume. Exact native terminal step/full inner
  mesh are unavailable, and initial control/history ancestry remains native.
  See `../../references/rf2-reconstruction/sport225-patch-batch-contact-20261205.md`
  and `../../references/rf2-reconstruction/sport225-patch-source-record-summary-20261205.md`.
- Patch Case0/Test1 also converges, at step 13,400. Against the 637 observed
  native outer nodes, maximum position error is 1.215 µm and summed-load
  difference is 0.396 N at approximately 1759 N. The source Case0 structural
  profile already supplies the Patch grid. A separate source Case4 terminal
  adapter reproduces all 26 consumed Patch-T0 control fields and five history
  fields bitwise; existing native-seeded checkpoints retain their lineage.
  See `../../references/rf2-reconstruction/sport225-patch-test1-fast-source-20261205.md`
  and `../../references/rf2-reconstruction/sport225-case4-patch-controller-handoff-20261205.md`.
- The R1 single-loop composer now carries its actual generated contact force
  through coupling and ring integration into the next prefix, together with
  its contact pool, active list, cache, thermal sides, gas and force feedback.
  TGM/scenario initializers generate the defined contact bytes, initial ring
  and empty cache. Neutral uninitialized log slots do not affect the four
  checked steps; their comparison mask ends on each slot's first source write.
  All valid pool bytes, forces/moments, gas and compared rigid states match.
  Sector weights and wear mass/moment coefficients also come from the TGM.
  Full header parity and an arbitrary capture-independent trajectory are not
  implied. See
  `../../references/rf2-reconstruction/r1-linked-four-step-contact-thermal-gas-source-20261205.md`.
- The new single-process R1 bundle captures construction, terrain, all late
  candidates, admission, the first force boundary and the following heat/gas
  phases. Its two late triangles each reproduce 21 candidates and all 336
  candidate fields bitwise from the captured updated tree, 504 segments and
  pool map. They account for all 42 admitted contacts; the six grid rows are
  empty in this run. The whole force-exit pool equals the thermal contact
  packet, and heat/wear fields persist for all 42 contacts to the next sector.
  The bounded sector replay matches 450 temperatures and 70 timer/history
  fields; the gas replay matches four state fields. The newly reconstructed
  lazy cache initializer produces both terrain-cache records and all contact
  associations exactly; a conditional first-force replay then matches force,
  torque and the compared contact fields. Its static terrain descriptor was
  only captured at force leave and remains an explicitly declared scenario
  input. These are connected native observations and bounded source replays,
  not an independent full trajectory. See
  `../../references/rf2-reconstruction/r1-linked-runtime-capture-plan-20261205.md`
  and `tyres/output/reconstruction/r1-linked-runtime-source-comparison-20261205-run3.json`.
- The Run3 composer now passes its generated contact heat grid directly into
  the sector solver and the resulting gas temperature into the gas solver.
  All 7,776 thermal-grid fields, 450 sector temperatures and four gas fields
  remain exact. A one-kelvin input perturbation changes downstream sector
  temperatures and gas pressure, confirming the actual data flow. Motion and
  remaining sector controls are still explicit captured inputs. See
  `../../references/rf2-reconstruction/r1-linked-runtime-run3-20261205.md`.
- A four-step R1 run at 50% slip contains positive wear in step 3 and the
  following force step. Source wear reproduces all eight first positive
  thickness changes and all 33 changes in step 4. The eight source thicknesses
  persist bitwise into the next force entry. Ring/body coupling and caller-tail
  integration match all 56 and 41 observed scalars at each step. The composer
  feeds its first generated contact force directly through both ring phases;
  later collision/sector inputs are still captured. See
  `../../references/rf2-reconstruction/r1-source-force-ring-composition-20261205.md`.
- Source caller preparation now reproduces all 208 lookup floats and 184
  prefix scalars across those four R1 steps. Generated profiles and ring
  frames produce all 12,096 moving-segment doubles; BVH refit and persistent
  prune/admission reproduce all pool bytes and active lists. The first-step
  composer passes these generated collision results into force and ring
  integration. A separate four-step composition carries each generated ring
  state into the next prefix; later contact/sector inputs remain explicit
  native inputs. See
  `../../references/rf2-reconstruction/r1-source-caller-next-step-20261205.md`.
- The Patch producer now composes structural-grid interpolation, thirteen
  circumferential projections, ten imposed plane heights, raw contact
  reduction, area/fallback/cross-profile processing and PatchR/PatchD output.
  With the retained native solved structural record, all 6,370 prepared
  penetrations match bitwise. With ten native solved contact states, all
  25,480 processed doubles and the complete PatchD payload match; only one
  final PatchR field was observed. A converged source Case0 profile also feeds
  the plane setup directly (maximum penetration drift 1.21e-13 m) and its
  first contact force matches all 35,868 native components. The contact solver
  has bounded, hash-bound resume, verified by a two-step split. Structural
  cells, inherited Case4 history and 110 converged contact tests still prevent
  an independent full Patch grid. Cases 7–10 remain explicitly gated pending
  fixed-force/automatic-width validation. See
  `../../references/rf2-reconstruction/sport225-unified-patch-producer-20261205.md`.
- The optional whole-mesh C dispatcher preserves the established eight-color
  cell order and includes the reconstructed rotation refresh. Against the
  existing per-cell compiled path, a real Case3 state remains bitwise equal
  through step 100 and both following force getters, including all 58,560
  tetra rotations. This validates the acceleration path. Reports:
  `tyres/output/reconstruction/sport225-case3-batch-verify100-20261205.json`.
- A fresh native Case3 run converges after 12,400 local steps with residual
  0.017985685187355695 N. At the first 100-step scheduled boundary, the
  independent source trajectory matches all 11,956 node forces, positions,
  velocities, masses and contact values, plus adaptive history, bitwise.
  The native display stays 101; two force getters occur per nonterminal
  block. An explicit checkpoint migration corrects only the source display
  counter and preserves the physical state. The independent source now also
  converges at step 12,400 with the same residual; all 11,956 final force,
  position, velocity, mass and contact rows and the full adaptive controller
  match bitwise. Its eight new Fy compliance entries are exact; four older
  Fx/Mx words differ by at most 1.09e-17. Case4 is the remaining structural
  solve. See
  `../../references/rf2-reconstruction/sport225-case3-bounded-source-20261205.md`.

## Earlier verified progress, 2026-12-04

- A fresh linked R1 capture now spans tyre construction and the first realtime
  step in one tTool process. The initial 648 thermal cells match the
  TGM-derived source grid bitwise in all 7,776 double fields. Eight constructor
  sector calls initialize 504 tread-pool timers without changing cell
  temperatures. The first runtime step has no active contact or thermal-sector
  call; its gas volume, temperature and pressure nevertheless change. This
  validates the virgin-grid and first-step phase boundary. See
  `../../references/rf2-reconstruction/r1-first-linked-thermal-trajectory-20261201.md`.
- A second linked R1 capture spans two realtime steps at 0.0372 m deflection.
  The first step admits 41 contacts; the second enters thermal sector 1 with
  43 active contacts. The captured current sector inputs and TGM-derived
  material fields reproduce 450/450 temperatures and all checked timers,
  histories, thickness and coupling fields bitwise. Its following gas update
  reproduces volume, amount, temperature and absolute pressure bitwise. These
  are bounded phase replays: collision admission, force heat production and
  incoming rigid state still come from the native packets. No positive wear
  increment occurred at the measured boundaries. See
  `../../references/rf2-reconstruction/r1-contact-active-thermal-source-replay-20261201.md`.
- In those two R1 steps, collision admits 41 then 43 contacts without changing
  total force. Force appears in the following contact phase, while only three
  tread-pool records enter the established two-bristle state and continue in
  the next step. This separates active-contact count from established
  bristle pairs. Terrain and cache payloads are absent, so the linked force input
  cannot yet be generated independently from this capture. See
  `../../references/rf2-reconstruction/r1-contact-force-link-20261204.md`.
- Replaying that linked R1 step's gas update from the TGM and the previously
  validated TGM-to-Runtime52 table reproduces its four exit gas fields
  bitwise (volume, amount, temperature and absolute pressure). The new packet
  did not itself serialize the lookup table, so its input provenance relies
  on the separate R1 table comparison. See
  `../../references/rf2-reconstruction/r1-first-linked-gas-source-replay-20261201.md`.
- The TGM-derived Sport225 Case-1 source solve and a new same-process native
  run both reach genuine convergence at local step 48,000, after Case 0 at
  20,000 and Case-1 entry with display counter 22. The native run records 136
  UI getter calls and ends with global scheduler counter 68,000. Their final
  residuals differ by 4.27e-10 N; forces match bitwise in 11,662 of 11,956
  node rows, while positions differ by at most 3.75e-15 m. The force history
  is therefore close but not bitwise identical, and independent Cases 3–4
  source convergence remains open. See
  `../../references/rf2-reconstruction/sport225-case1-source-success-and-native-oracle-limit-20261201.md`.
- A phase-aligned Case-1 bracket keeps all 11,956 stored-force rows and the
  convergence residual bitwise equal at sampled steps through 14,000. The
  first sampled force/residual difference appears at step 16,000 integration
  exit, before that step's display/getter calls. Tiny velocity and
  previous-force differences already exist at step 10,000, so this bracket
  does not prove the first divergent arithmetic operation. The drift remains
  far below the completion threshold. See
  `../../references/rf2-reconstruction/sport225-case1-late-bracket-comparison-20261201.md`.
- After that Case-1 success, a source-only fresh Sport225 Case-2 initializer
  matches the native setup and first-step entry bitwise in all 11,956 node
  force, velocity, position, mass and contact rows and all 54,000 decoded
  values in 144 selected bulk cells. The native transition makes two getters
  under the old Case-1 ID at display 70, then enters Case 2 at display 71;
  no Case-2 getter intervenes. Case-1 damping and scheduler means retain their
  small source/native drift. The first independently computed Case-2
  integration reproduces all 11,956 node force, velocity, position, mass and
  contact rows bitwise at entry, exit and scheduling; 54,000 decoded values
  in 144 selected bulk cells also match at each phase. The exit residual is
  exactly 182.08096521710706 N in both runs. Later Case-2 convergence is
  compared below. See
  `../../references/rf2-reconstruction/sport225-case2-native-entry-comparison-20261201.md`.
  First-step details:
  `../../references/rf2-reconstruction/sport225-case2-native-firststep-comparison-20261204.md`.
  The first bounded source continuation reached local step 999 before the
  next display/getter boundary, with residual 14.298914705376008 N
  against a 0.00019311250722447982 N threshold. The subsequent comparisons
  below extend this earlier bounded result. See
  `../../references/rf2-reconstruction/sport225-case2-bounded-source-20261204.md`.
- A new native invocation follows that same 20k/48k Case-0/1 branch through
  genuine Case-2 convergence at 30,000 local steps, global counter 98,000
  and display 100. Its residual is 0.00016560232559769636 N, below the
  0.00019311250722447982 N threshold. All 29 intervening Case-2 display
  buckets contain two getters. The first is captured before and after:
  display 71→72 and scheduler 68,999→69,000. The packet contains solved
  nodes but ends its QSA header before the stored compliance matrix. See
  `../../references/rf2-reconstruction/sport225-case2-native-success-20261204.md`.
- Source Case-2 step 1000 matches all 11,956 node force, velocity, position,
  mass and contact rows bitwise at integration exit, plus 54,000 decoded
  values in selected bulk cells and all scheduler fields. After the measured
  display and two getters, forces, active states, contacts, bulk and controls
  still match bitwise. Only 96 inactive velocity and 97 inactive position
  rows differ, by at most 1.11e-16 m/s and 5.55e-17 m respectively. See
  `../../references/rf2-reconstruction/sport225-case2-first-display-source-parity-20261204.md`.
- The independent source Case-2 solve now converges at the same local
  30,000/global 98,000/display 100 boundary and has the exact native
  0.00016560232559769636 N residual. All 11,956 force rows, masses and
  contacts, all active position/velocity rows, selected bulk doubles and
  scheduler fields match bitwise. Inactive node last-bit differences remain.
  The two compliance values formed from independent source Case-0/2 states
  differ from the captured native values by 1.09e-17 and -1.78e-18,
  respectively; this is close matrix agreement, not bitwise identity.
  The same observer fed native Case-0/2 states gives both captured entries
  bitwise; the remaining source-state contribution is not localized. See
  `../../references/rf2-reconstruction/sport225-case2-source-success-and-matrix-20261204.md`.
- A later same-process Case-2→3 capture includes the actual 6×6 compliance
  bytes and confirms C[3,0]=5.262657077345896e-08 and
  C[3,3]=7.69027226818519e-06. It records full-3D Case-3 setup and first
  integration, with zero Case-3 getters before integration and scheduler
  98,000→98,001. See
  `../../references/rf2-reconstruction/sport225-case3-linked-native-firststep-20261204.md`.
- From the independently converged Case-2 checkpoint, the fresh full-3D
  Case-3 source initializer and first step now match native entry, integration
  exit and scheduling bitwise in all 11,956 force, velocity, position, mass,
  contact and previous-force rows. All 54,000 decoded selected bulk values
  and every checked scheduler/control field match. The initial 3D residual
  is exactly 182.08090931677563 N in both runs, still unconverged. No native
  dynamic state was substituted. Full Case-3/4 source convergence remains
  open. See
  `../../references/rf2-reconstruction/sport225-case3-source-firststep-parity-20261204.md`.
- A fresh Sport225 Case-0 native run now brackets setup, two initial UI
  convergence getters and the first integration in one invocation. Each
  getter calls the axisymmetric force assembler without rotation refresh;
  the two calls change 294 and 196 stored-force rows while leaving the
  selected bulk cells unchanged. An independent TGM-built replay matches
  force, position and velocity components bitwise at all seven compared
  boundaries (35,868/35,868 each), plus all 11,956 masses and plane-contact
  fields. The first-step tracked state also matches the earlier 20,000-step
  native branch. This establishes that start sequence but does not yet prove
  why a separate run converged after 18,000 steps. That run's failed
  recorder retained no getter log, so its initial getter count is unknown;
  a same-boundary start packet from that branch remains missing. See
  `../../references/rf2-reconstruction/sport225-case0-initial-getter-native-parity-20261201.md`.
- A separate fresh Sport225 Case-0 run captured 26 full-state phases through
  counter 65. At counter 3 it already differs from the previously source-
  matched native run in exactly 294 active node rows, despite equal checked
  idle settings, profile and zero-force preflight. The first differing
  post-preflight action is unobserved, so these midpoints cannot diagnose
  later microscopic source drift. See
  `../../references/rf2-reconstruction/sport225-case0-midpoint-run-variability-20261130.md`.
- A native Sport225 Case-3 Fy return contains all 11,956 solved node states
  after 12,400 full-state steps and passes the measured force threshold.
  Recomputing the ring center and rotation from those nodes reproduces all
  eight Fy/Fz compliance-matrix fields bitwise. This closes the observed
  solved-state-to-matrix reduction for Case 3; its source-only convergence
  trajectory remains open. See
  `../../references/rf2-reconstruction/sport225-case3-fy-linked-native-result-20261130.md`
  and `../../references/rf2-reconstruction/sport225-case3-fy-matrix-observer-parity-20261130.md`.
- A linked Sport225 native invocation reached Case 0 convergence at step
  20,000 and entered Case 1 without a new axisymmetric force-assembler call
  before the first integration. Case 1 resets position, velocity and force
  fields while carrying the scheduler counter, ramp and damping. Replaying
  that initializer from the captured Case 0 state and its measured control
  scalars matches every compared Case 1 entry field bitwise. The current-source
  Case 0 also converged at 20,000 steps without later native state seeding.
  Its trajectory is numerically close but not bitwise exact; its carried
  damping and scheduler means differ slightly. The source-built Case 1 entry
  has exact position, velocity, mass, force and contact magnitudes with zero
  extra force recomputes. The early Case-1 integrations are now compared below;
  later convergence remains open. See
  `../../references/rf2-reconstruction/sport225-case1-linked-entry-result-20261130.md`
  and `../../references/rf2-reconstruction/sport225-case0-case1-independent-linked-comparison-20261130.md`.
- A fresh native/source Case-1 bracket now compares full state after 1, 2, 8
  and 100 integrations from independently prepared but numerically identical
  entries. At steps 1, 2 and 8, all 11,956 force, velocity and position triples
  match bitwise in both exit and scheduled phases. At step 100 every position
  and 98/98 active previous-force triples still match bitwise; two force and
  three velocity triples differ by at most 1.8e-15 N and 5.6e-17 m/s.
  Force error, ramp and damping match exactly at all four points. This proves
  the bounded early integration path; the separate 48,000-step comparison
  above now establishes later numerical convergence. See
  `../../references/rf2-reconstruction/sport225-case1-earlystep-native-source-parity-20261130.md`,
  `../../references/rf2-reconstruction/sport225-case1-native-earlysteps-20261130.md`
  and `../../references/rf2-reconstruction/sport225-case1-source-earlysteps-20261130.md`.
- A fresh same-run Sport225 capture now brackets native Case-1 integration
  exits and the following scheduler entries at 5,000, 5,100, 5,300 and 5,500
  completed steps. At 5,000, only stored forces in the active and two adjacent
  sectors change between these phases (294 state records); the other sampled
  pairs retain identical state records. The earlier source controller's
  step-5,000 error differed because its Case-1 display counter began at 19;
  a matched counter-22 source trajectory now reproduces the 5,000-step
  native residual and all stored-force triples exactly, as detailed below. See
  `../../references/rf2-reconstruction/sport225-case1-native-midpoint-force-refresh-20261130.md`.
- At the first Case-1 display boundary, the native UI makes two force-only
  getter calls after integration 1,000. The source controller now reassembles
  forces twice at fixed positions and velocities after its display update.
  The resulting 11,956 stored-force triples and force-error scalar match the
  native scheduled packet bitwise/exactly; the next integration exit and
  scheduler at step 1,001 retain full force parity. All positions match;
  three velocity triples differ by at most 2.8e-17 m/s, already present before
  the getter. This closes the tested first periodic getter boundary, not the
  later Case-1 trajectory or the complete QSA/runtime model. See
  `../../references/rf2-reconstruction/sport225-case1-getter-controller-validation-20261130.md`.
- The completed Case-0 source checkpoint holds display counter 19 before
  the controller's success-path display ticks. A matched 20,000-step native
  run directly measured counter 20 at Case-0 success, 22 at Case-1 entry,
  and display expansion at Case-1 step 2,000 (23→24). The source Case-1
  controller now starts at measured 22; its provenance binds the native
  manifest and both transition metadata packets. The source checkpoint's
  19→22 alignment does not identify all intervening native tick phases.
  The earlier native run with Case 0 completing at 18,000 had entry counter
  20 and expansion at Case-1 step 4,000, so those two run branches must not
  be mixed. A fresh source trajectory from the 20,000-step Case-0 checkpoint
  now matches native scheduled residual, damping and all 11,956 stored-force
  triples exactly at Case-1 steps 2,000, 4,000 and 5,000. At step 5,000 all
  active positions and velocities also match bitwise; only inactive display
  sector projections differ at roundoff scale (≤1.11e-16). The five adaptive
  scheduler history fields match exactly at all three points. This verifies
  the sampled Case-1 trajectory through 5,000 steps for Sport225, while
  later convergence and remaining structural cases are still open. See
  `../../references/rf2-reconstruction/sport225-case1-counter22-getter5000-source-parity-20261201.md`
  and
  `../../references/rf2-reconstruction/sport225-case0-success-display-counter-source-fix-20261130.md`.
- A fresh R1 single step now joins source TGM lookup preparation and rigid
  precontact state with the same native terrain-producer invocation. The
  source replay matches all 52 runtime lookup floats and all 35 compared
  rigid-state fields exactly. From the captured flat terrain BVH and query,
  the regular traversal independently selects the same two ordered triangles;
  the no-special-grid path reproduces all 1,568 grid bytes. This is a
  same-call terrain-input replay, not terrain generation from the TGM. All
  49 material-height grid slots were null, so this run does not exercise the
  height helper or establish a contact-force trajectory. See
  `../../references/rf2-reconstruction/r1-precontact-terrain-linked-native-result-20261130.md`
  and `../../references/rf2-reconstruction/r1-aac590-linked-default-replay-20261130.md`.
- The flat R1 grid supplies six source-predicted broadphase row bounds. The
  retained packet does not contain the updated segment BVH or the matching
  native row results, so no same-invocation broadphase parity follows. See
  `../../references/rf2-reconstruction/r1-default-grid-broadphase-oracle-limit-20261130.md`.
- Source-built R1 segment topology and pool IDs, plus 504 moving segments
  generated from the TGM and a captured rigid-ring frame, reproduce all
  15,840 bytes of the later packet's updated segment BVH. The ring frame and
  operating state remain captured inputs; this does not close the same-call
  broadphase/contact chain. See
  `../../references/rf2-reconstruction/r1-source-topology-updated-bvh-refit-20261130.md`.
- In the Sport225 diagnostic tTool viewport, the lower dotted ring appears
  only with `Display 3D` off. Turning it on shows one dense tyre mesh and
  removes that ring; the TGM's paired structural layers are only 5.7-17 mm
  apart. The dotted graphic is therefore not a separate physical tyre layer.
  Its exact off-mode drawing purpose remains unknown. See
  `../../references/rf2-reconstruction/sport225-ttool-display-off-ghost-20261130.md`.
- Two fresh, virgin-process Sport225 one-point runs produce the same 36
  compliance values, twelve inverse values, 24 lookup header values and 196
  per-node values bitwise. Their complete 1,760-byte output records are
  byte-identical despite different process/raw-packet hashes. The historical
  source-record difference is therefore not observed repeat noise under these
  controls; generating executable and prior grid trajectory remain unknown.
  See `../../references/rf2-reconstruction/sport225-fresh-matrix-repeat-result-20261130.md`.
- A fresh two-pressure Sport225 run reuses the exact target input record and
  physical condition from the one-point run. One preceding pressure point
  changes four of 36 compliance-matrix values, four of twelve inverse values,
  and all 196 per-node lookup values. This establishes a grid-context effect;
  it does not isolate the scheduler from other preceding-state causes or
  reproduce the original 60-point grid. See
  `../../references/rf2-reconstruction/sport225-two-pressure-matrix-route-20261130.md`.
- A fresh run of all 60 original Sport225 QSA points reached target case 144.
  The complete preceding grid changes the current target output, but all
  twelve stored inverse fields and all 196 per-node fields still differ from
  the historical TGM record. Thus the current full-grid trajectory is not
  sufficient to reproduce that record; its generating executable and earlier
  process state are unknown. See
  `../../references/rf2-reconstruction/sport225-full-grid-record28-route-20261130.md`.
- The installed Sport225 TGM matches the cached source bytewise, but its
  copyright marker, LookupData format version and checksum do not identify
  the executable that generated historical record 28. The current ModMode
  binary and Steam build identify only the rerun environment. A candidate
  older binary would need a controlled point test followed by full-grid
  confirmation. See
  `../../references/rf2-reconstruction/sport225-historical-record28-provenance-audit-20261130.md`.
- An R1 Fy step-24 capture now includes the live prepared profile in the same
  call as the post-bulk and pre-pressure states. Replaying 57,330 structural
  links reproduces all 86,940 post-link force components bitwise. Ghidra-guided
  arithmetic ordering now also builds all 1,092 compared prepared profile
  doubles bitwise from the TGM at 348.15 K, without substituting live profile
  coefficients. Bulk force and complete equilibrium remain open. See
  `../../references/rf2-reconstruction/r1d-fy24-link-rest-arithmetic-parity-20261130.md`.
- A fresh native R1 one-point Fy step-24 capture separates link-complete,
  pressure-complete and anchor-complete force vectors in the same call. Source
  gauge pressure 210,000 Pa plus external 101,325 Pa gives the selected inner
  pressure; the virgin snapshot's 251,325 Pa value predates test selection.
  Replaying 28,560 pressure quads from the native entry state matches all
  86,940 native post-pressure force components bitwise. The upstream
  bulk force and Fy convergence remain open. See
  `../../references/rf2-reconstruction/r1d-fy24-native-pressure-parity-20261130.md`.
- A second native R1 one-point Fy capture at the 24th force call isolates the
  anchor loop after displacement. It changes only 840 endpoint states; all
  28,140 non-endpoint records remain byte-identical. Mean endpoint anchor
  contribution is 46.4457 N, opposing the pre-anchor force at every endpoint,
  and mean endpoint force norm falls from 43.7745 to 2.89169 N. This is a
  local stage measurement, not convergence or net tyre force. A direct
  Ghidra-formula replay matches all 2,520 native endpoint force components
  bitwise at step 24 and at the virgin first step. See
  `../../references/rf2-reconstruction/r1-onepoint-fy-anchor-step24-route-20261130.md`.
- The Ghidra-observed PatchV1 preparation now has an explicit local-profile
  area, thirteen-sample plane-load density, reverse test fallback and
  cross-profile fill. A fresh one-point Sport225 run completed ten contact
  tests and captured their processed records with the D vector in the same
  native return. Replaying the current D producer matches all 7,644 float32
  values bitwise after correcting the first-depth-only clamp. The generation
  of those ten contact records from TGM inputs remains open. See
  `../../references/rf2-reconstruction/sport225-patch-case0-capture-route-20261130.md`.
- The preceding PatchV1 setup selects eleven cases with ten contact tests
  each. Ghidra identifies the normalized QSA settings, projected profile,
  imposed plane heights and stored deflection spacing. The present capture
  contains processed records after test 14; the ten raw solver outputs and
  their force equation still require an earlier native boundary. See
  `../../references/rf2-reconstruction/patch-contact-input-route-20261130.md`.
- A live R1 one-point Fy force call was captured at exact instruction
  boundaries before and after the native anchor loop. The 28,980 complete
  node-state records are byte-identical: first-step anchor contribution is
  exactly zero despite nonzero endpoint tether stiffness. This narrows the
  initial force question but says nothing yet about later displaced steps.
  See `../../references/rf2-reconstruction/r1-onepoint-fy-anchor-first-step-20261130.md`.
- For a separate native R1 collision-segment invocation, seven profile rows
  (28 float32 values) derived from the source TGM and pre-inertia state match
  exactly, as do source BristleLength and incoming angular speed. Replacing
  those three captured inputs still reproduces all 3,024 endpoint doubles of
  504 native segments exactly. The predicted frame, angle pairs, BVH mapping
  and terrain/contact admission remain captured inputs. See
  `../../references/rf2-reconstruction/r1-source-profile-to-segments-20261130.md`.
- The initial R1 runtime segments are now reconstructed from the source TGM:
  all 3,024 endpoint doubles match the same-load native entry. The BVH
  builder then matches all 3,960 node words, 504 reordered segments and both
  504-entry maps bytewise. This closes the observed initial-profile-to-BVH
  path for that load. A full TGM-and-scenario force trajectory still needs
  independently generated updated frame/segments, terrain contact and
  persistent dynamics. See
  `../../references/rf2-reconstruction/r1-initial-segments-source-parity-20261130.md`
  and `../../references/rf2-reconstruction/initial-bvh-builder-native-parity-20261130.md`.
- In a captured native 40-contact R1 force step, the complete 52-value runtime
  lookup vector was rebuilt from the original TGM at the *pre-inertia* query
  epoch. All 52 float32 values match exactly. Replacing the captured lookup
  vector with this source-derived vector retains exact force, moment, active
  contact list and checked persistent-state replay. Collision geometry and
  dynamic inputs still come from the native capture; this is a stronger
  source-to-prepared-force boundary, not an independent full tyre simulation.
  See `../../references/rf2-reconstruction/r1-source-runtime52-force-overlay-20261130.md`.
- The 49-node Sport225 one-point diagnostic loaded in native tTool and its
  automated QSA reached completed case 4. A bounded same-return capture saved
  all 36 entries of the native 6x6 matrix and 12 lookup inverse fields at
  335,425 Pa absolute, 353.15 K and zero rotation. Independent inversion of
  that matrix reproduces the 12 saved fields exactly (identity residual
  3.87e-18). The earlier source lookup record differs, including a baseline
  X displacement of 9.841845639e-6 m versus 9.876542536e-6 m in this rerun;
  the cause is not yet established. This proves a diagnostic single-point
  matrix-to-lookup boundary, not original-grid parity or physical force
  validity. See
  `../../references/rf2-reconstruction/sport225-onepoint-native-matrix-route-20261130.md`.
- The legacy Sport225 TGM was independently loaded in native tTool. A
  read-only source-hash-gated idle snapshot confirmed 49 profile nodes, two
  layers, 122 sections, 11,956 state nodes and 11.311250722447982 kg total
  mass. No structural or force run has been inferred from that load. See
  `../../references/rf2-reconstruction/sport225-native-load-20261130.md`.
- A native one-point R1 variant with a matching single-record LookupV2 loads
  in tTool, retains the original 69-node/210-section structure, and exposes
  the byte-identical selected 2400-byte lookup record. Its bounded automated
  run completed baseline, Fx and Mx, but remained at Fy until the 900-second
  recorder timeout; no new final 6x6 matrix was captured. A read-only stopped
  state had a 95.707 N force residual against the unchanged 0.016410 N
  threshold, with the largest contributions near the profile endpoints.
  A calculated endpoint-force partition shows that the stiff tether largely
  cancels stronger opposing terms in this stopped state; weakening it is not
  a justified remedy. The producer and time evolution of the opposing force
  remain unverified. A separate opt-in recorder captured the native
  intermediate matrix after successful Mx. Its four computed C entries and
  twelve stored inverse fields agree exactly with an independent inversion;
  Fy/My retain reset identity values. See
  `../../references/rf2-reconstruction/qsa-matrix-one-point-probe-20261130.md`,
  `../../references/rf2-reconstruction/r1-onepoint-fy-stopped-20261130.md`,
  `../../references/rf2-reconstruction/r1-onepoint-fy-endpoint-force-partition-20261130.md`
  and `../../references/rf2-reconstruction/qsa-pre-fy-native-capture-route-20261130.md`.
- A fresh R1 tTool Fy run yielded eight bounded native states from the first
  lateral-load case through integration step 32. The offline replay agrees to
  5.30e-8 N after step 4, then its largest force difference grows to
  0.003100077 N at step 24 and 0.323262 N at step 32. A separate native
  force-stage capture at step 24 has a final force vector bitwise identical
  to the first run. Given the same native entry state, the reconstructed
  post-bulk and final forces differ by at most 6.54e-14 N and 2.36e-8 N,
  respectively. This localizes the millinewton difference to accumulated
  trajectory state, without proving its initial cause or full-run convergence.
  See `../../references/rf2-reconstruction/r1-fy-virgin-divergence-20261130.md`
  and `../../references/rf2-reconstruction/r1-fy-stage24-same-entry-20261130.md`.
- The first Fy integrator update reproduces all 86,940 native velocity and
  86,940 position components bitwise when supplied the captured native
  assembled forces. The first observed discrepancy is therefore upstream of
  that update. A further virgin first-step capture matches all 5,625 checked
  double fields in 15 selected prepared bulk cells both before and after the
  rotation update; the same-entry post-bulk force differs by at most
  6.55e-14 N. Replaying from the native post-bulk force reproduces all
  84,420 non-anchor force components exactly; only 24 of 2,520 anchor
  components differ, by at most 2.36e-8 N. A separate bounded native capture
  recorded all 210 first-Fy anchor sine/cosine pairs: six values differ from
  Python by one binary64 ULP, exactly at the six discrepant sectors. Supplying
  these captured pairs to the same-entry anchor replay removes all 24 force
  differences. The resulting first-step force, velocity and position vectors
  each match all 86,940 native components bitwise. A source-based finite-angle
  CRT reconstruction also matches the 420 first-Fy and 144 independent
  runtime angle outputs exactly and is now used by the QSA anchor force.
  With this change the continuous 32-step replay's endpoint force difference
  falls from 0.323262 N to 4.01e-14 N, with position and velocity differences
  at most 1.07e-19 m and 1.40e-14 m/s. The replay still begins from a native
  dynamic snapshot; exact CRT behavior outside the observed angles and a
  complete Fy equilibrium remain unproved. See
  `../../references/rf2-reconstruction/r1-fy-first-step-integration-precision-20261130.md`
  `../../references/rf2-reconstruction/r1-fy-native-anchor-angle-parity-20261130.md`
  and `../../references/rf2-reconstruction/r1-fy-native-crt-trajectory-20261130.md`.
- A bounded direct call sweep in an idle disposable ModMode instance matched
  the reconstructed CRT sine/cosine outputs at 1,472/1,472 values across 736
  finite angles. Applying that same CRT path to the TGM source initializer
  yields 86,940/86,940 native R1 start positions and 28,980/28,980 node
  masses bitwise; the ring total mass also matches. Profile link rest lengths
  and current-volume sums retain small rounding residuals. This removes the
  native position/mass snapshot dependency for that R1 start condition, not
  the remaining profile, controller or equilibrium dependencies. See
  `../../references/rf2-reconstruction/native-crt-trig-sweep-plan-20261130.md`
  and `../../references/rf2-reconstruction/r1-fy-source-start-crt-parity-20261130.md`.

- The captured runtime caller's ring frame correction, impulse, drift and
  position update now match all 41 measured state, force and torque values in
  one invocation. External acceleration was zero in this capture; its nonzero
  path and a connected multi-step run remain open. See
  `../../references/rf2-reconstruction/runtime-ring-frame.md`.
- Source TGM abrasion and wear-grip preparation matches 66/66 native doubles.
  Nine material groups' circumferential/cross-width thermal coefficients add
  27/27 exact values, bringing source thermal preparation to 462/462. The
  complete 54-contact replay still matches its captured force, torque and
  persistent state. See
  `../../references/rf2-reconstruction/runtime-source-wear-sector.md`.
- The six R1 TGM internal-gas heat-capacity samples and their prepared
  intervals reproduce 18/18 same-invocation native binary64 values. Replaying
  the gas call with those source values retains exact volume, temperature and
  pressure. The descriptor's source default molar mass of 0.02897 and its
  reciprocal runtime gas factor also match the same packet bitwise. The
  stored LookupV2 to Runtime52 conversion supplies all 3,120 volume-table
  values exactly; substituting that table retains exact gas volume,
  temperature and pressure across nine coefficient queries. Extrapolation
  policies and incoming state remain captured inputs, so this is not a
  source-only thermal trajectory. See
  `../../references/rf2-reconstruction/r1-source-gas-cp-linked-comparison-20261130.md`
  `../../references/rf2-reconstruction/r1-source-gas-factor-linked-comparison-20261130.md`
  and `../../references/rf2-reconstruction/r1-source-gas-volume-linked-comparison-20261130.md`.
- The ordered collision admission and first terrain-grid geometric candidate
  branch have source-based implementations and focused analytic tests. Neither
  establishes native candidate parity yet; terrain query, broadphase,
  primitive selection and the later triangle helper remain open. In a new
  loaded R1 step, all six native `aaac90` terrain rows returned zero new
  segment candidates despite force-bearing contacts. The hook identity and all
  six row counts were observed. A separately gated next R1 step captured the
  later `aab010` path: its first of two ground triangles produced 17 candidate
  records. A further bounded capture supplied each accepted leaf's segment
  endpoints and pool ID from the same invocation. The isolated `aab010` leaf
  arithmetic now reproduces all 17 candidate IDs, depths, points and normals
  bitwise (136 compared fields). The `98f150` segment producer now reconstructs
  all 504 segments from same-invocation prepared inputs with 3,024/3,024
  bitwise matching coordinates. A separate bounded full-tree capture replayed
  the BVH traversal and all 16 ordered candidates of a later triangle call,
  with 128/128 bitwise matching fields. The preparation of the segment inputs
  and the BVH tree remains open. A same-call six-row R1 broadphase capture
  matches all six query boxes bytewise. Direct installed-build disassembly
  shows `aaac90` compares X/Y, whereas the first source replay erroneously
  compared X/Z. After correcting that axis, all six ordered empty native
  segment lists match exactly. This does not test nonempty traversal; every
  captured query has a Y bound far below the BVH root. A separate native
  admission capture replayed
  the ordered 17 candidates against the selected-pool branch: all 40 active slots,
  17 candidate indices and 102 stored qwords matched bitwise. All candidates
  were already active, so new-contact insertion and subsequent persistence
  remain open. See
  `../../references/rf2-reconstruction/runtime-collision-candidate-producer.md`
  `../../references/rf2-reconstruction/collision-bucket-capture-plan.md` and
  `../../references/rf2-reconstruction/r1-native-accepted-leaves-comparison.json`
  `../../references/rf2-reconstruction/r1-native-segment-producer-comparison.json`,
  `../../references/rf2-reconstruction/r1-native-full-bvh-comparison.json`,
  `../../references/rf2-reconstruction/r1-samecall-broadphase-recorder-20261130.md`,
  `../../references/rf2-reconstruction/r1-broadphase-xy-axis-correction-20261130.md`,
  `../../references/rf2-reconstruction/r1-native-triangle-admission-comparison.md`
  and `../../references/rf2-reconstruction/runtime-df8-segment-upstream.md`.
- The reconstructed offline first Auto-QSA source condition now has its
  zero-load baseline, Fx and Mx cases converged. Fx crossed the unchanged native
  criterion after 80,000 loaded integration steps at frame 100:
  0.00015815913349500132 N against 0.0001640996890820712 N. This is the
  solver's own node-force residual, not a measured discrepancy against tTool.
  Mx crossed after 20,000 loaded steps at frame 121: 0.00015436989401451618 N
  against the same threshold. Fy was safely checkpointed at frame 128 after
  600 full-state steps; its 21.20547 N residual is still above the distinct
  0.016410 N full-state threshold. The last 100 steps used an optional
  bitwise-tested link/pressure backend and preserved all input identities.
  The residual changed 22.16746 to 21.20547 N over the latest 100 steps.
  A read-only diagnosis shows that this does not establish a plateau: maximum
  and mean residual moved in opposite directions, and the nodes continued to
  oscillate over only 0.283 ms of modeled time at frame 127. A further bounded
  frame 128 still shows an oscillation, so native multistep Fy parity is the
  next gate before a longer offline run. See
  `../../references/rf2-reconstruction/r1-fy-frame128-decision.md`.
  My remains unstarted; no full compliance
  matrix record exists yet. The
  offline result is not a native tTool end-state comparison.
  A source-identical bulk-topology cache reduced the measured 128-step R1
  runtime by about 29-32% in two alternating comparisons. See
  `rf2_structural_pipeline.md` and `rf2_axisymmetric_topology_cache.md`.
- A second source/profile-gated tTool single-step capture recorded five bounded
  gas, coupled-body and frame input snapshots in one invocation, as well as
  actual native dt = 1/2400 s. The prepared gas tables did not change between
  phase entry and exit; the coupled body did receive force and torque. This
  supplies missing inputs for a connected replay. Reusing the existing models
  on this same invocation reproduces gas volume, temperature and pressure 3/3,
  and nonnull-body ring coupling 57/57 scalars exactly. Earlier contact and
  sector states are still captured inputs, so this is not source-only end-to-end
  parity. See `../../references/rf2-reconstruction/r1-native-linked-replay-inputs.json`
  and `../../references/rf2-reconstruction/r1-linked-gas-coupling-replay.md`.
- The linked invocation began with zero active contacts; its unchanged contact
  force accumulators do not validate a loaded contact-force chain. A bounded
  opt-in capture for active contact order and descriptors at collision leave,
  sector leave and contact entry/exit then observed 20 positive collision
  candidates. All have negative projected depths at the three bristle sites
  using same-epoch Runtime52 and material inputs, so they take the early
  native no-op branch. This explains zero bristle force for this specific
  captured state. Raising measured Realtime Deflection from 0.0300 to 0.0372 m
  produced a subsequent same-invocation capture with 42 active contacts, six
  established bristles, six changed descriptors and nonzero contact force.
  Gas 3/3 and body coupling 57/57 remain bitwise exact downstream. In the next
  loaded step, the connected `--force-phase` capture replayed all 40 entry
  contacts with exact accumulated force and torque (three components each),
  active list, packed states and checked contact history/thermal fields. This
  validates force integration from the captured contact inputs; producing
  every input from TGM and prior state remains open.
  See `../../references/rf2-reconstruction/linked-contact-boundary-gap.md`.

- The complete prepared `989870` contact invocation matches native output:
  all54contacts, active-list order and indices, three force and three torque
  components, bristle states/history, five-depth temperatures and wear fields
  are exact. Inter-contact scratch-state carry and the axial normal-torque
  correction are included. This is a function-boundary comparison with captured
  collision/cache/runtime52 and thermal-material inputs, not a source-only tyre
  simulation. See `../../references/rf2-reconstruction/runtime-force-phase-capture.md`.
- Prepared ring/body coupling is reconstructed with six spring/damping loads,
  explicit accumulator seeds, lever-arm signs and eight sector heat updates.
  Ten analytic tests cover rotated coordinates and all twelve lookup
  coefficients; native non-null-body coupling output remains unvalidated.
  See `../../references/rf2-reconstruction/runtime-ring-coupling.md`.
- Isolated native impulse and rotation phases each reproduce35/35 captured
  state scalars exactly, including orientation, angular momentum, inverse world
  inertia and rotation counter. The measured timestep comes from the native
  drift stack save. A connected caller-frame capture is summarized above;
  nonzero external acceleration, general-angle CRT behavior and long
  trajectories remain separate gates.
  See `../../references/rf2-reconstruction/runtime-rigid-integration.md`.
- The optional compiled bulk-force kernel matches300deformed hex cases and
  two complete R1 Python steps exactly. It accelerates the unchanged structural
  solver and is explicitly selected on checkpoint resume; see
  `rf2_compiled_bulk.md`.

- 2026-11-23: the reconstructed offline first structural baseline converged after 18,000
  integration steps, without changing its native residual threshold. The fresh
  Fx case is running; the complete five-case compliance matrix is still pending.
- 2026-11-23: sector heat is connected to both bristles. A native overlapping
  sector case reproduces 94 bristles and 235 temperatures exactly, including
  28 active contacts changed by the sector phase and six positive wear events.
  See `rf2_sector_contact_chain.md` for the remaining collision-list limits.
- 2026-11-23: the four-correction gas solver matches native pressure, temperature
  and volume exactly in four single-step cases. All 240 prepared volume
  coefficients match the source table. The contact-load sum is still a captured
  intermediate; see `../../references/rf2-reconstruction/runtime-gas-pressure.md`.
- 2026-11-23: the sector removed-mass update matches all seven native mass,
  first-moment and diagonal-inertia fields exactly, with 19 nonzero wear
  contributions. See `../../references/rf2-reconstruction/runtime-sector-mass.md`.
- Ordered two-bristle thermal replay also matches native persistent state,
  including a wear-enabled continuing-slide case with positive rubber removal.
  See `rf2_two_bristle_replay.md` for measured coverage and remaining contact
  lifecycle exclusions. The separate sector solver matches 450 temperatures
  in the captured 90-state sector. Later gas-pressure validation is described above.
- A source/prepared first-bristle replay now matches28/28 native persistent
  states, anchors, velocity histories and micro histories exactly:23 sticking,
  three sticking-to-sliding and two continuing-sliding cases. Activation,
  re-sticking, outer removal and second-bristle thermal coupling are not covered
  by this result. See `rf2_first_bristle_replay.md`.
- Source pressure sensitivity now generates the seven native cubic segments
  through the original4x5 Gaussian construction and the rational tail. R1
  matches31/31 stored float32 coefficients exactly. The table-input branch is
  analytically tested but has no captured native tyre case; host `pow` parity
  is not established universally. See
  `references/rf2-reconstruction/runtime-source-pressure.md`.
- Terrain fixed-point channel interpolation and contact friction input
  preparation now expose wetness, groove effects, area weighting, temperature,
  degradation and adhesion scales. Their six focused tests include uint32
  wrap and connection to the existing coefficient mixer. The complete prepared
  force-phase comparison above now covers one native invocation; independent
  collision/cache generation remains open. See `rf2_runtime_contact_friction.md`.
- Source WLF preparation, four cubic friction-curve blocks (including native
  base-coefficient scaling), and seven materials' adhesion coefficients now
  match68/68 captured binary64 fields exactly on R1. The adapter exposes
  constructor inputs, unscaled/scaled blocks and source assignment provenance.
  Contact-dependent friction preparation and complete force trajectories remain
  open. See `references/rf2-reconstruction/runtime-source-friction.md`.
- The source normal-damping initializer matches8/8 captured binary64 fields.
  Prepared patch interpolation and projected-point velocity/normal-load
  producers are implemented, including the post-lookup angular-velocity update.
  One native step matches both load sums exactly; the next matches damped load
  exactly and patch load within9.095e-13N. These are aggregate comparisons with
  captured contact/patch inputs, not complete collision or force validation.
  See `references/rf2-reconstruction/runtime-contact-load.md`.
- MATLAB now executes the six native-order compliance solves and exposes all
  pivot/row traces and header12..23. An actual R2025b run matches835 synthetic
  Python solver values bitwise, including singular cases. A second R2025b run
  uses a completed native Sport225 case-4 matrix and matches all twelve
  stored inverse header words bitwise. This verifies the matrix-to-header
  algebra for one native condition, not independent structural equilibrium.
  See `../../references/rf2-reconstruction/matlab-native-compliance-matrix-20261130.md`.
- Modern and legacy containers decoded; modern lookup and patch checksums
  reproduced on real files. The ModMode writer establishes the patch checksum
  algorithm. Both available version-1.103 legacy Sport lookup checksums match
  the compact record stream, rather than the full `Bin` stream. All 44 R1/GY
  patch streams match; GY remains structurally invalid. See
  `../../references/rf2-reconstruction/legacy-lookup-compact-checksum-20261130.md`.
- Modern LookupV2/PatchV1 serialization implemented from the captured ModMode
  writer. R1 lookup bytes and all patch R/D/C lines roundtrip exactly. This
  serializes supplied payloads; it does not generate new equilibrium results.
- Native axis search, extrapolation, 52-float interpolation and four-coefficient
  polynomial evaluation implemented. Initial source-to-runtime reduction into
  52 floats is implemented with explicit size/inertia settings and seven
  geometry-selected samples. One controlled R1 runtime step now reproduces
  all52 native interpolated fields exactly. A second experiment also matches
  all52 with all eight corner weights positive, including interior temperature.
  Extrapolation and double-volume-coefficient comparisons remain open.
- Six real R1 tTool cases recorded, including three loaded repeats. See
  `rf2_r1_baseline_20261122.md`. This is a stationary baseline, not validation
  of lateral/longitudinal forces, transients, thermal behavior or wear.
- Gas initialization and geometry-derived air volume are implemented. The
  non-axisymmetric step computes pressure from current volume when selected;
  temperature evolution and native transient validation remain open.
- QSA relaxation, force history, residual and full ordered force assembly are
  implemented. A non-axisymmetric step connects pressure, rotation refresh,
  assembly, integration and plane-load control with explicit settings. One
  native initial-state step now matches positions within 8.33e-17 m and
  velocities within 8.91e-11 m/s. The first five automatic structural tests now
  have a frame scheduler, fresh-source initialization, completion gates,
  checkpoint/resume and observation-to-compliance wiring. The first baseline
  converged; loaded-case convergence and multiframe native equivalence remain
  open, as do loaded/transient native
  comparisons. See `rf2_structural_pipeline.md`.
  Its first real R1 Auto block (1000 steps at the first source grid condition)
  finished with residual1.048517106N versus threshold0.000164099689N; no completed
  test or matrix record was accepted at that first checkpoint. Later baseline
  convergence is recorded above. The captured global history and explicit
  rounding/display assumptions are recorded in the scenario and
  `references/rf2-reconstruction/r1-auto-first-block.json`.
- A bounded 32-step full-resolution source run reduced the combined force
  residual from 25.88 to 14.71 N without converging. Checkpoints can be restored
  with strict source/settings identity; split-run tests reproduce uninterrupted
  states. A separate native-style axisymmetric assembler and step are now
  implemented. One native initial axisymmetric step matches all 414 active
  position and 414 active velocity components exactly. A 128-step source run
  remains unconverged (9.91 N versus 0.0001641 N). Longer trajectories and loaded
  equilibrium remain unvalidated. See `rf2_axisymmetric.md`.
- Native six-by-six compliance assignments, identity initialization, six
  Gaussian solves per test and twelve-field lookup packing are connected.
  Ring observers, initial force distribution, load feedback and automatic patch
  width are implemented. Native initial mass and inertia observer comparisons
  match exactly; full-state force comparison is described below.
- Strict R1 source preparation now yields28980 mesh nodes,28560 surface quads
  and nine material regions from actual geometry, overrides and material data.
  Full ply scheduling, mass displacement and paired link coefficients are now
  source-driven. All 546 paired tension, compression and damping coefficients
  match the R1 capture exactly; maximum mass error is 8.67e-19 kg. Native bulk
  initialization matches all 1,050 captured double values. See
  `rf2_source_mass_link_initialization.md` and `rf2_qsa_bulk.md`.
- Full initial forces for 28,980 nodes match the native capture with maximum
  vector error 2.36e-8 N using TGM-derived masses, links and bulk parameters.
  Positions, anchors and controls remain native inputs; no contact branch is
  active. This does not validate deformed equilibrium or runtime handling.
  See `rf2_qsa_force_assembly.md` and `rf2_qsa_step.md`.
- All 69 R1 tread-plane stiffness values match native data exactly, including
  fully source-generated geometry. Thermal bulk preparation uses the native
  density ratio; source material tables now retain native linear extrapolation.
  See `rf2_qsa_preparation.md`.
- Two additional legacy Sport tyres independently reproduce stored mass and
  inertia within 1.78e-15 kg and 1.11e-16 kg m^2 respectively. This broadens
  initialization evidence, not force or transient validation.
- The native 13-trial timestep calibration schedule is connected to actual
  source-driven preparation and integration. Coarse-mesh results and explicit
  controls are documented in `rf2_source_calibration_backend.md`. A full
  210-section run completed. After replacing an explicit scenario override
  with the TGM-derived transition blend, its final 7.304299170703125-microsecond
  timestep exactly matches the native capture. Per-trial native trajectory
  comparison remains open.
- Native UI force getters can overwrite force arrays even when integration is
  idle. The step comparison uses stored force history and repeated stable
  captures after collapsing the display, rather than assuming atomic reads.
  See `rf2_native_step_validation.md`.
- The controller also expands the active symmetric sector around the whole
  circumference every eighth display update. This is separate from integration,
  which synchronizes only the two neighboring sectors. `qsa_display.py` models
  the display branch while preserving forces, contact state and bulk rotations.
  See `rf2_qsa_display.md`.
- Runtime sticking, sliding continuation, direction-reversal re-sticking and
  prepared history updates are implemented. A local compiled RSQRTSS helper
  executes the actual host instruction for the kinetic branch. Native table
  log-speed/WLF, pressure correction and prepared friction mixing are also
  implemented with exposed intermediate values. Contact creation, upstream
  material/state producers and native contact trajectory validation remain
  open; this is not yet a complete runtime model. See the runtime bristle,
  log-speed and prepared-friction notes.
- Five-depth heat exchange and removed-material temperature mixing are
  implemented with native operation ordering and explicit prepared coefficients.
  Their helper tests do not establish complete thermal, pressure or wear
  evolution. See `rf2_runtime_heat_wear.md` for caller-integration status.
- The earlier retained-source audit inferred that eight zero-timestep
  constructor-sector calls leave the initial 648-by-5 temperature projection
  unchanged. The linked native capture cited above now verifies that
  projection and its timer changes in one process. The later linked
  contact-active two-step capture validates a bounded sector/gas replay, but
  an independent multistep heat/pressure/wear trajectory remains open. See
  `../../references/rf2-reconstruction/r1-constructor-thermal-projection-audit-20261130.md`.
- The interpolated52-float record now maps explicitly to seven contact profiles.
  Native72-cell angular sampling, wear-corrected geometry, plane projection and
  tangent basis are reconstructed. Prepared contact activation connects to a
  dispatcher for sticking, sliding and reversal, with exposed state/history.
  Geometry-to-activation and multi-branch tests pass; collision admission,
  complete material preprocessing and native contact trajectories remain open.
  See `rf2_runtime_contact_geometry.md` and `rf2_runtime_bristle_dispatch.md`.
- A loaded native runtime step now validates all42 prepared spring, inverse-
  spring and damping values exactly across seven materials. Inputs were captured
  before the step and outputs after; the old contact counter85 differs from the
  resulting81. Initial history/load and pressure/friction input production are
  connected with explicit upstream constants. The R1 source adapter now also
  reproduces all39 coefficient constants and the resulting42 runtime values
  exactly from its TGM/defaults. Source descriptor areas are connected, with
  all28 R1 width/arc/area/inverse-area values matching native exactly. An actual
  modern per-unit-area source executes offline; its native comparison and
  whole-force parity remain open. See
  `rf2_runtime_bristle_input_production.md`.
- Twelve stationary observations and seven lateral-velocity cases are captured.
  The lateral cases have nonzero longitudinal slip even with FreeRolling;
  exported averages do not establish convergence. The three cumulative CSVs
  contain 19 unique R1 observations, all at one pressure/temperature/camber
  setting. No independent real-tyre force/moment measurements were found in
  the checked corpus. See `rf2_r1_lateral_velocity_20261122.md`, the
  load-settling report and
  `../../references/rf2-reconstruction/r1-measurement-validation-inventory.md`.
- MATLAB imports and exports the 60-by-52 R1 table with a verified R2025b
  roundtrip. MATLAB now also reconstructs contact geometry from52 runtime
  values:63 captured candidates and2961 intermediate values match Python within
  2.23e-16 in an actual R2025b run. This is not MATLAB end-to-end simulation.
- `query_runtime_table.py` exposes interval selection, all eight row indices
  and float64/float32 weights, interpolated fields and cubic coefficients.
  It rejects out-of-grid queries until actual extrapolation settings are known.
- Primary GY input rejected for solver use: malformed geometry and a mismatch
  between declared nodes and generated lookup/patch data. R1 is the first
  measured reference; historical GY tables remain codec evidence only.

No general finite production-grid lookup or MATLAB end-to-end tyre solver is
complete. The generated Sport225 one-point Lookup above is a diagnostic
replacement record with three NaN volume headers. The remaining milestones
below retain their original scope.

## Required milestones

1. Inventory and reversible byte codecs for LookupData, LookupV2 and PatchV1.
2. Identify readers/writers, checksum rules, typed fields and actual indexing.
3. Identify structure assembly, degrees of freedom, equilibrium solver,
   convergence and reduction into lookup records.
4. Identify runtime interpolation, patch construction, bristle state, force and
   moment integration and time stepping.
5. Reconstruct heat, pressure, abrasion and degradation state updates.
6. Implement each proven subsystem in Python with exposed intermediate values;
   export results to MATLAB and compare against withheld cases.

Each milestone remains incomplete until its evidence and tests exist. Unknown
algorithms must not silently become fitted substitutes.

## Reference experiments

Use G_9.2-20.0-13x10_Soft_Slick_1975 as the discovery tyre. Use BFGoodrich
g-ForceR1 205/50 R15 as an independent modern-format check and g-ForceSport
195/55 R15 for legacy serialization. Hash the actual source for each run;
copies in rf2-main can differ despite identical filenames.

Start with three identical unloaded and loaded baseline repetitions. Determine
load through the official deflection procedure before slip sweeps. Preserve raw
CSV headers, units and test-index values; do not assume the index is integral.
The existing 20-row CSV is unloaded and cannot validate loaded contact forces.

Then vary one input at a time: pressure, carcass temperature, rotation squared,
one geometric coordinate and one material stiffness. Freeze every other input.
Retain original and modified TGM, generated tables, run settings, completion and
convergence evidence, tool version, hashes and result CSV. Axis order probes
require unequal axis counts and distinctive values, subject to accepted tTool
input ranges. A rejected or unconverged run supplies no valid solver reference.

Proceed through deflection, rolling resistance, lateral and longitudinal sweep,
combined slip, camber, transient excitation, heating/cooling and wear. Use the
actual ODS sheet names (the installed workbook uses `6 CombinedCurves`).

## Acceptance

Native R1 sector-heat checkpoint: 450/450 temperatures across 90 affected
states match exactly for one captured thermal/wear-enabled step, including
sidewalls and the tenth boundary cell. Timers, history and sector50 also match.
See [sector thermal evidence](../../references/rf2-reconstruction/runtime-sector-thermal.md)
for hashes, CLI, selection gates and excluded later gas/contact mutations.

Codec roundtrips are byte-exact. Numerical comparisons use identical initial
states, coordinates and inputs. Report per-channel errors, repeatability and
convergence separately. Initial behavioral targets are 1% stationary and 5%
transient error normalized by reference peak magnitude; near-zero channels
require an explicit unit-bearing noise floor established from baseline repeats.
Do not declare success for channels that were not observable or remained zero.
Use withheld tyres and intermediate grid locations without refitting.

Simulator agreement is separate from validation against physical measurements.
An independent runtime model and a simulator-loadable TGM writer are separate
deliverables; neither follows merely from successful payload decoding.
