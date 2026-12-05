# Sport225 Patch Cases 7–10: V5 Source R/D input manifest

Source: `tyres/tools/build_sport225_patch_v5_case_manifest.py`, 2026-12-05.
The live journal is `tyres/output/reconstruction/sport225-patch-cases7to10-block-v5-20261205/journal.json`.
The producer validates the complete singleton equivalence certificate
`sport225-patch-singleton-equivalence-v1-complete-v2-20261205.json` and the
certified Case7/Test0 entry before reading V5 completions. It binds the V5
solver, handoff and series source hashes, TGM and structural grid hashes,
entry derivation and certificate SHA, report and checkpoint hashes, and the
recomputed completion residual from each checkpoint. The journal's mutable
snapshot SHA records exactly which completed rows were inventoried.

Only ten genuine, consecutive, converged `fast_block_v5` tests for one case
enter `entries`. Missing or still running tests are listed under `inventory`
and `missing_tests_by_case`. The output uses the existing
`sport225_source_patch_volume_input` entry schema so the frozen V3 Patch R/D
producer can consume it **for Cases 7–10**. Its `purpose` and
`do_not_pass_to_volume_0_6` fields exclude treating this as the Cases 0–6
volume-fit manifest. `source_only=false` and `source_native_seeded` are kept:
the solver's starting controls and ancestry remain native seeded.

Initial check: `python -m py_compile tyres/tools/build_sport225_patch_v5_case_manifest.py`
passed. Running the producer while Case7/Test0 was still in progress produced
`tyres/output/reconstruction/sport225-patch-v5-rd-manifest-partial-v2-20261205.json`:
zero complete cases, zero R/D entries, and all ten tests still missing for
each Case7–10. No R/D values are inferred from this partial state.

When ten tests of a case finish, create a **new** manifest snapshot and run
`build_sport225_source_patch_cases_v3.py` for that case. Its native comparison
is a separate, downstream call to `compare_sport225_source_patch_cases_v2_oracle.py`.
Neither comparison data nor final native R/D enters this manifest producer.

The retained V5 journal later stopped at its 30000-step resource ceiling
without a completed Test0. Root repeated this manifest's partial inventory
and confirmed zero entries. The additive V6 continuation has its own
[manifest handoff](sport225-patch-v6-rd-handoff-20261205.md); no V5 completion
or checkpoint is relabelled to manufacture a successful case.
