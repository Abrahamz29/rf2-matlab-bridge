# Sport225 source bundle index witnesses

2026-12-05. Local source artifacts only; no external source.

`tyres/tools/build_sport225_source_bundle_index_witness_v1.py` reads each
case's individual warm actual wrapper R16 and D49×12×13 payload **before**
the 11-case concatenation. It records SHA-256, nonzero finite word bits and
zero-based R or `(case,node,depth,circumferential)` coordinates. The D witness
is constrained to tread nodes 18–30, depths 4–11 and circumferential slots
4–8. Shared centre anchors compare cases; case-specific locations exercise
all four array strides. An identical value across cases is possible on the
singleton grid; Case0 versus Case1 does differ at D(24,4,6).

`tyres/matlab/functions/rf2SourceDiagnosticBundleIndexWitnessSmoke.m` checks
those independently sourced bits against the decoded bundle
`patchR(case,index)` and `patchD(case,node,depth,circ)`, and requires the
actual-110 export specification and completed 110-test manifest identity.
It rejects a fixture or a partial witness; a full positive MATLAB check
requires all eleven genuine source R/D cases and their final bundle.

Development artifact
`tyres/output/reconstruction/sport225-source-bundle-index-witness-partial4-20261205.json`
contains only Cases0–3 (`full_actual_110_proof=false`, 40 actual tests).
Its 16 R and 16 D words map exactly into a local concatenation of the
four individual source payloads. The fixed centre D anchor differs between
Case0 and Case1. MATLAB R2025b `checkcode` found zero issues, and the callable
smoke correctly rejected the partial witness with `rf2:BundleWitnessScope`.
This is a layout development check, not a full-110 or runtime validation.

Final source witness: after the genuine 110-test V8 series completed, the
unchanged producer read the explicit Actual110 export specification and
revalidated the full 110-test manifest before selecting words from each
individual case wrapper. Output
`tyres/output/reconstruction/sport225-source-actual110-index-witness-20261205.json`
has SHA-256 `7b04736d467e1764f3b6ca5b5ebcf9eb6dae3b94e3d432df8d853d10bddbbbee`.
It records `full_actual_110_proof=true`, eleven cases, 44 nonzero finite R
word witnesses and 44 nonzero finite D word witnesses. The pinned export
specification SHA-256 is
`d5135bad7306a43add7bded4d30d8c5154dfd3cf0f70c2099a5d2942c23c2ab9`;
the full actual manifest SHA-256 is
`dee9a6e33eb4c93d8f5f5926d81492db1c69056169f1bac6ad806a2ac476316e`.
This verifies the individual source files before concatenation. The joined
Actual110 diagnostic bundle has manifest SHA-256
`94743433c425f649cd8bd9eec18994547d1174202669801ef5d4339c9f68a276`.
MATLAB R2025b then loaded its Lookup1×220, R11×16 and D11×49×12×13 arrays,
preserved all word bits through MAT save/load, and matched all 44 R and 44 D
external index witnesses exactly. The positive MATLAB report is
`tyres/output/reconstruction/sport225-actual110-matlab-review-20261205.json`
(SHA-256 `54b14a131329b8c892a6a85d76e3db54641a2c630a9d885b890d0f57ea82c5f2`).
Its separate provenance report is
`tyres/output/reconstruction/sport225-actual110-matlab-review-provenance-20261205.json`
(SHA-256 `12d684cf49cfd5e7b29d94b6c4c4be3b6aad23698960cad0a71e49ccd2d67db1`).
Both reports identify the same bundle and witness. This proves diagnostic
transport shape, case axis, node/depth/circumferential indexing and exact
word preservation in MATLAB. The native aggregate comparison is a separate
check, now passed in `sport225-actual110-bundle-vs-native-20261205.json`
(SHA-256 `a9ced5ca0d6ab0bc705bf912e5781471a40d48a4c4821c54e1421be418d16c49`).
The three singleton Lookup NaNs keep the bundle unsuitable for simulator runtime use.
