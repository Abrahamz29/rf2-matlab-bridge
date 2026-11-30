# Sport225 structural case 0: bounded offline convergence

**Superseded trajectory:** the 2,507–12,000-step run below used the virgin UI
pressure/temperature and omitted two pre-integration force recomputes. It is
retained as a trace of that mismatched experiment, not evidence for convergence
of the native Case 0. The corrected inputs and bit-exact first steps are in
`sport225-case0-entry-recompute-parity-20261130.md`; the old checkpoint is
rejected by the corrected runner.

Local source run, 2026-11-30. Script:
`tyres/tools/solve_sport_case0_bounded.py`; machine-readable report:
`tyres/output/reconstruction/sport225-case0-bounded-source-20261130.json`.
The resumable checkpoint is adjacent to the report. Its current format contains
only JSON and compressed JSON, with SHA-256 digests for both data files and an
explicit digest for each active QSA Python source file. Loading rebuilds the
static model from the TGM and verifies the runtime, input identities, dynamic
array sizes, step, contact magnitudes, adaptive history and display counter.

Input gates: one-point Sport225 TGM SHA-256
`eb5aebde5123541c0ff8765c2eb70e45a39962e6d4732af2f6d22fbf596e7506`,
virgin native idle snapshot SHA-256
`63f71b2672daa309a13392ea41c9460e10a2e5d3f0f57aba2c45baad1e108259`,
and ModMode executable SHA-256
`0a4ef600332836a269c0ccdb2a293f018bc3d9ed3d3e48ac07584edb4e938460`.
The runner requires stable zero adaptive globals and checks source mass and
all TGM-built start positions against the native snapshot. It uses the
axisymmetric source assembly, the native-derived adaptive update and the
documented 1,000-step block completion rule. This run used no native output
as an iteration seed.

With a 240-second budget, 2,507 source steps completed in 241.4 seconds.
The combined completion error fell from 61.8593 after step 1 to 6.62795 at
step 1,000, 1.77369 at step 2,000 and 0.827886 at step 2,507. The required
threshold is 0.0001931125. The source case therefore **has not completed**.
The monotone trend over this window is encouraging but does not establish
that it will converge or that its completed profile will match native.

The existing native one-point packet reports baseline X/Rx of
`9.876542536343862e-06` m and `8.742740175191248e-09` rad at its completed
case-4 return. A source baseline/header/profile comparison is intentionally
deferred until case 0 reaches a valid 1,000-step completion boundary and the
result reduction is computed. This bounded run cannot establish matrix or
force parity.

Verification: Python syntax compilation passed; the run wrote a finite
machine-readable trend and resumable checkpoint. That first run stopped at
its stated time budget.

## Checkpoint hardening and bounded continuation

The original local pickle checkpoint at step 2,507 had SHA-256
`c73bb28ad259e07fa603feb1c8e6aabeb91bb213f581865d982bb4b06b1be49a`.
It was migrated once through a restricted unpickler permitting only the four
known QSA data classes. Migration checked the fixed pickle digest, TGM/native
input identity, masses, state dimensions, step and exact latest completion
metric against the existing report. Normal resume does not deserialize pickle.
The data-only format and checks live in `tyres/tools/sport_case0_checkpoint.py`.

`tyres/tools/test_sport_case0_checkpoint.py` verified an 8-step continuous run
against a split 4+4-step run. Decompressed state bytes and control bytes were
identical. Modified state bytes, modified control bytes and a mismatched source
identity were each rejected. Python syntax compilation also passed.

A second 240-second budget resumed at step 2,507 and reached step 4,900 in
241.5 seconds. The completion error fell to 0.0787992, still 408 times the
threshold 0.0001931125. Case 0 is still unconverged, so the native baseline
header/profile comparison remains deferred. The latest report and data-only
checkpoint supersede the original bounded run state; the old pickle is retained
only as a traceable migration input.

## Further bounded source trajectory

Three further local continuations reached steps 7,499, 10,142 and 12,000.
Their final combined force errors were respectively `0.009907033964067669`,
`0.009463386471937014`, and `0.00397552244917132` N against the unchanged
`0.00019311250722447982` N threshold. The 100-step samples oscillate:
step 9,000 was `0.002736033`, 9,700 `0.014536796`, 10,600 `0.003871901`,
11,200 `0.007366473`, and 12,000 `0.003975522` N. This is neither a
settled source case nor evidence of a fixed residual floor. The separate
`sport225-case0-source-oscillation-audit-20261130.md` describes the trend.

The retained step-12,000 report SHA-256 is
`98d51c194a2c0a1e84d9d9ad9ff08af319a54c5f15f0895f1aeeb7728` and its
data-only checkpoint manifest SHA-256 is
`08d3fbfbadce9d6f61c5f567ed1c0a1e84d3678f3a4cd46ce2e36a1116ea9782`.
An attempted direct continuation above 12,000 was rejected by the
checkpoint's explicit step bound before writing a replacement checkpoint.
The step-12,000 state is no longer loadable with the corrected source identity.
No baseline/profile parity claim follows from it. The native case-0 return
after 20,000 steps *did* satisfy its stored-force numeric test, as verified
in `sport225-structural-return-gate-20261130.md`.
