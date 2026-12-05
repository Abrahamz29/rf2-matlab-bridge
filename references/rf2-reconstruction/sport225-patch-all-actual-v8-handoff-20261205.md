# Sport225 Patch all-actual warm handoff

Source plan and tool review, 2026-12-05. The original matrix pipeline goal
requires 110 genuine converged Patch contact tests (11 cases × 10 tests).
The earlier singleton-equivalence route remains a separate diagnostic result:
it proves a quotient-state relationship but does not itself constitute 110
distinct integrations.

`tyres/tools/build_sport225_patch_warm_all_actual_v8_manifest.py` joins a
completed, frozen warm Case0/1 manifest (20 actual tests, including the
explicit legacy Case0/Test0) with the new V8 series of real Case2–10 tests.
It rechecks the Case1/Test9→Case2/Test0 parent, the V7 position-selector
branch (`fresh_test0`, `restored_latest_test1`, then two-terminal
extrapolation), report/checkpoint/entry hashes, recomputed V7 provenance and
the contact/volume completion sample. Only complete ten-test case groups
enter `entries`; `derived_cases=[]`. The exact V8 journal bytes are embedded
in the output manifest, so `validate_manifest(path, required_cases=...)`
can revalidate a fixed snapshot after the live journal advances.

After Case6/Test9, `lookup_subset()` writes a separate compatible input with
exactly seventy real Cases0–6 records. The frozen source volume and Lookup
processors accept only cases0–6; tangential Cases7–10 remain in the full
manifest for their separate R/D production. The full manifest reaches 110
only after Case10/Test9 genuinely converges.

`tyres/tools/wrap_sport225_patch_warm_actual_v8.py` takes each complete
Case2–10, validates the manifest's ten actual V7 reports and position proofs,
and wraps frozen V3 Patch R/D bytes under the explicit kind
`sport225_source_patch_case_warm_actual_v8`. No representative case is copied
into another case, and the final native R/D remains a downstream oracle.

Both new tools passed Python syntax checks and the V8 schema was independently
checked against the runner. The frozen warm Case0/1 series subsequently
completed all twenty genuine tests. The full20 manifest is
`tyres/output/reconstruction/sport225-patch-warm01-manifest-full20-20261205.json`
(SHA-256 `428ffc0e2d1f328c92b7779f2f3935c81eedd850cd3014984d70c792ea7f2a49`).
Case1's frozen V3 R/D report is
`tyres/output/reconstruction/sport225-case1-source-patch-rd-warm-v7-20261205/report.json`
(SHA-256 `2adf91907dd9308fca78f61b2bfc283b0388f9670f3a3d3a314438bb32037683`);
the warm wrapper report SHA-256 is
`3d7d18ca99066c7fe411f9b8a67ce37ea3164c16eabcf1193695b43806ff0450`.
The final native R/D snapshot, used only after production, agrees in all
7,644 PatchD float32 words and 8 of 16 PatchR binary64 words. This is a
Case1 result, not a 110-test completion. V8 has since genuinely completed
Case2/Test0. Root independently built the combined manifest snapshot:
21 completed tests in its inventory, with only the twenty records of the
two full ten-test groups eligible for R/D. Attempting to wrap the partial
Case2 group was correctly rejected without writing output. The remaining
Case2–10 tests and the final all-110 validation are still required.

Case2/Test0–9 subsequently converged as ten genuine V8 integrations. The
immutable 30-test snapshot is
`tyres/output/reconstruction/sport225-patch-warm-all-actual-v8-manifest-case2full-20261205.json`
(SHA-256 `6338d18b70bee3b1c754857bf10f3b4697b03e24199a23f7e4a4d8553318c872`).
The frozen V3 Case2 R/D report SHA-256 is
`e0fc17d27c323f35a80899221747a0fb0aa5814f3dd7ecd7a0cd554b4d54468f`;
the actual V8 wrapper report SHA-256 is
`5af34db942e35dff450a6d834786e91ce9f91ee7f5399196a2d151960fb31992`.
The independent final native oracle agrees in all 7,644 PatchD float32 words
and 8 of 16 PatchR binary64 words. This validates the first V8 manifest and
wrapper against a real completed group; Cases3–10 and the 70-fit Lookup remain
open.
