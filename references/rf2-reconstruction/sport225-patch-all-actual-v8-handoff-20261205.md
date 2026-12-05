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

Case3/Test0–9 also converged. The immutable 40-test snapshot
`tyres/output/reconstruction/sport225-patch-warm-all-actual-v8-manifest-case3full-20261205.json`
has SHA-256 `ccd9bc3f1dbd48b185abd81576847eec3aea861a65352a830756ca4aad2cd96e`.
Its frozen V3 R/D report SHA-256 is
`a56400c0f425e9e4411cefaa3ba4f3d79b6c5da5aaf986e7463968f559ce34cd`;
the actual V8 wrapper report SHA-256 is
`b0100aabd1f21ecf6bb74181a7e544f6568561a08caf7b0acde1a32aec4a25db`.
The posthoc native oracle again agrees in all 7,644 PatchD float32 words
and 8 of 16 PatchR binary64 words. This raises the retained actual count to
40; Cases4–10 and the 70-fit Lookup remain open.

Case4/Test0–9 subsequently converged. The immutable combined50 snapshot
`tyres/output/reconstruction/sport225-patch-warm-all-actual-v8-manifest-case4full-20261205.json`
has SHA-256 `455c70f89900e7a99cd074f1693c5be047b6cc9194c4fee98e919c328a489b2f`.
It has 50 eligible actual R/D test records; an already completed Case5/Test0
appears only in the partial inventory. The Case4 frozen V3 R/D report SHA-256
is `4e87381ccd648b0068fce07350485f053d88c4d72774259f24765f3724c088f6`;
the actual V8 wrapper report SHA-256 is
`1da2317d657bf90eb0deaa6f37f6380bc4a49c4612c15dbbdb8208d834527bcd`.
The separate final native oracle agrees in all 7,644 PatchD float32 words
and 8 of 16 PatchR binary64 words. Cases5–10 and the 70-fit Lookup remain
open.

Case5/Test0–9 subsequently converged. The immutable combined60 snapshot
`tyres/output/reconstruction/sport225-patch-warm-all-actual-v8-manifest-case5full-20261205.json`
has SHA-256 `78cb9a8e3bd737db8ec6d6a116f177f8efec078ac2cf47268a6c6d81f40e9902`.
Its 60 entries are six complete groups; no Case6 partial result enters R/D.
The Case5 frozen V3 R/D report SHA-256 is
`dbeaeaca3301d0de7e16f090dd6e4757525397de284ed40a518d54dcfdf6725f`;
the actual V8 wrapper report SHA-256 is
`8e00ab87975a39d8a1d5f0b7ccc34b2096e883af39a082d2d1c0dad389922565`.
The separate final native oracle agrees in all 7,644 PatchD float32 words
and 8 of 16 PatchR binary64 words. Cases6–10 and the 70-fit Lookup remain
open.

A root posthoc interpretation of Case5's nonidentical R words is retained in
`tyres/output/reconstruction/sport225-case5-warm-actual-r-physical-delta-20261205.json`.
It pins the source R/report and native R11 hashes. The largest relative
per-field difference is `2.050781103559684e-9`; the eight different fields
are the corrected intercepts/slopes and volume-fit coefficients. Evaluating
both volume polynomials at the same ten actual source loads
(`434.1529456583731` to `14804.059844691381` N) gives at most
`2.643718577388654e-15` m³ difference. This measures the numerical effect
behind the 8/16 bit count for this case; it is not a new integration or a
bound between samples. No native coefficient was fed back into the source
producer.

For this check, Case5's `crt_executable_sha256` and the final native
manifest/report `source_sha256` both identify
`0a4ef600332836a269c0ccdb2a293f018bc3d9ed3d3e48ac07584edb4e938460`.
Thus the supplied CRT tables and this native oracle refer to the same
executable bytes; this is a version identity check, not an extra fit test.

Case6/Test0–9 subsequently converged, completing the seventy real fit tests
used by the one-point Lookup volume producer. The immutable combined70
manifest `tyres/output/reconstruction/sport225-patch-warm-all-actual-v8-manifest-case6full-20261205.json`
has SHA-256 `1841fafe7cba8078de5b54a069088109ffae89597ab408364e95147f8b448127`.
The separate 0–6 Lookup input
`tyres/output/reconstruction/sport225-patch-warm-all-actual-v8-lookup-subset70-20261205.json`
has SHA-256 `983ac0788208f04cf0e02ab630dd119c108c30b94b06ff7b40133b594af407d8`;
its ordered seventy entries equal the parent entries and it binds the parent
SHA. `derived_cases=[]` in both. The Case6 frozen V3 R/D report SHA-256 is
`29e7cd26c41b942aae769a221b64ca4e62bb7f5345b77a877a84b37e8d078651`;
the actual V8 wrapper report SHA-256 is
`bf559ad234762fec0949de0a48a49e14e52808973029c6dee7875f8f494f34bf`.
The separate final native oracle agrees in all 7,644 PatchD float32 words
and 8 of 16 PatchR binary64 words. This does not complete the 110-test
objective: Cases7–10 remain genuine integrations to finish, and no final
Actual110 Lookup or bundle has been exported.

The subsequent actual tangential Case7/Test0 converged in 30,800 steps
(residual `0.019049747` N); Test1, which uses the previous terminal
positions, converged in 13,200 steps (residual `0.018822461` N). Separate
posthoc observers `sport225-patch-v8-case7-test0-posthoc-fv-20261205.json`
and `sport225-patch-v8-case7-test1-posthoc-fv-20261205.json` in the same
reconstruction output root give load/volume errors of approximately
`9.68e-9` N / `9.71e-17` m³ and `1.2521e-8` N / `2.359e-16` m³.
Their report SHA-256 values are respectively
`63c5d24c8643691bc5400f3bf28edcbfcbeef1fcf87154a12a9873a80d59b5d2`
and `107e02efc59b4d85f6b6693562e56e89b23ca3574fcdce46ecd2f258180f1ee9`.
These are two real endpoints in the fixed tangential-force branch and
the continuous Case6→7 handoff. They do not yet constitute the complete
Case7 ten-test R/D input, and native observations did not replace any
source integration.

Case7/Test0–9 subsequently converged as the first complete tangential
group. The immutable combined80 manifest
`tyres/output/reconstruction/sport225-patch-warm-all-actual-v8-manifest-case7full-20261205.json`
has SHA-256 `5af382b496c58e69f75957e0b9d92383aefee245e5f9379622ea1e49f6d17ba5`.
The Case7 frozen V3 R/D report SHA-256 is
`2b16b63ec8da6958968ca09606831ec7b1c88fb6c9c2803ee833a2b825dd7e3d`;
the actual V8 wrapper report SHA-256 is
`abdfc8f9b124dc3d3d7ef6df9e5cdc2a6e380c40221f651e8cb09d18345528c9`.
The separate final native oracle has 8/16 exact R binary64 words and
7,642/7,644 exact D float32 words. The two D differences are
`+2.86102294921875e-6` Pa at `(node23,depth0,circ7)` and
`-0.0009765625` Pa at `(node33,depth5,circ2)`; max absolute difference is
`0.0009765625` Pa and RMS difference `1.11697015205843e-5` Pa.
This remains a postproduction comparison, not a native input. The R15
witness is nonzero (`-0.138102055159433`), so the index witness producer
needed no adjustment. Cases8–10 remain for the full 110-test objective.

Case8/Test0–9 subsequently converged. The immutable combined90 manifest
`tyres/output/reconstruction/sport225-patch-warm-all-actual-v8-manifest-case8full-20261205.json`
has SHA-256 `48a1cbe275202472b5abce7cbbde4568e992484fdeaba6cff0c8e768d969e63e`.
The Case8 frozen V3 R/D report SHA-256 is
`88391942b11343aac36b18a88f75f42939bae96353b69061693cf9233fc3cd17`;
the actual V8 wrapper report SHA-256 is
`512d7ac27cc5b94349493021029316ec3983ed2b150431ee0e6ad5ff8318cf0a`.
The separate final native oracle has 8/16 exact R binary64 words and
7,643/7,644 exact D float32 words. The single D difference is
`+0.001953125` Pa at `(node24,depth5,circ12)`; RMS difference is
`2.23393071714686e-5` Pa. Fixed R witness indices 0, 10 and 15 are all
finite and nonzero in the source Case8 payload. Cases9–10 remain for the
full 110-test objective.

Case9/Test0–9 subsequently converged. The immutable combined100 manifest
`tyres/output/reconstruction/sport225-patch-warm-all-actual-v8-manifest-case9full-20261205.json`
has SHA-256 `84e3c2f9f39c70072edb2986659092cce5b0a175e9aae68abcc9fa6f38919956`.
The Case9 frozen V3 R/D report SHA-256 is
`98f82bd6e441cccd709368e8c72418d635ae854c7963687c2744ab208a5cf59d`;
the actual V8 wrapper report SHA-256 is
`c9dfc8e775fd220e7f0ce8155729a65b765b15495dd1f2c68b3c98edf1103cf1`.
The separate final native oracle has 8/16 exact R binary64 words and
7,642/7,644 exact D float32 words. The two D differences are
`-0.015625` Pa at `(node34,depth2,circ11)` and `-6.103515625e-5` Pa at
`(node35,depth3,circ7)`; RMS difference is `0.000178715820849652` Pa.
Fixed R witness indices 0, 10 and 15 remain finite and nonzero. Case10
and the final 110-parent Lookup subset remain open.

Case10/Test0–9 subsequently converged, completing **110 genuine contact
fit tests**. The immutable full manifest
`tyres/output/reconstruction/sport225-patch-warm-all-actual-v8-manifest-full110-20261205.json`
has SHA-256 `dee9a6e33eb4c93d8f5f5926d81492db1c69056169f1bac6ad806a2ac476316e`.
It holds eleven complete ten-test groups and no derived cases. The new
0–6 Lookup subset, explicitly derived from this final 110-test parent,
`tyres/output/reconstruction/sport225-patch-warm-all-actual-v8-lookup-subset70-from-full110-20261205.json`
has SHA-256 `17461ae5facc00d7bab75a459b14e7284261759adf510d2cdc516c33a6df6456`;
its `subset_of_sha256` equals the full-manifest digest. The Case10 frozen
V3 R/D report SHA-256 is
`50e4229b803dcbab8f24da0362ec954bcbde84dcc4791aa713633b23fd920aa4`;
the actual V8 wrapper report SHA-256 is
`c37dcf571cb213a0570271ea3a5cf3e2480218000a6177d50606cbd85b290894`.
The separate final native oracle has 8/16 exact R binary64 words and
7,643/7,644 exact D float32 words. The single D difference is
`+0.00390625` Pa at `(node24,depth5,circ12)`; RMS difference is
`4.46786143429373e-5` Pa. Fixed R witness indices 0, 10 and 15 remain
finite and nonzero. The full actual source-test condition is now met;
final Lookup, diagnostic container, MATLAB layout and aggregate native
comparison are separate downstream checks.
