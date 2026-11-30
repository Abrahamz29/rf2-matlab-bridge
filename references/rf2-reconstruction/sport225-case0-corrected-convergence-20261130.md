# Sport225 corrected source Case 0 convergence

Measured 2026-11-30 from the source runner
`tyres/tools/solve_sport_case0_bounded.py` and the one-point Sport225 TGM.
The TGM-grid condition, two pre-integration force recomputes and early
native/source bitwise parity are established in
`sport225-case0-entry-recompute-parity-20261130.md`.

The source trajectory completed at **step 20,000**, exactly the captured
ModMode structural Case-0 return step. Its combined stored-force error is
`0.0001459764799952879 N`, below the unchanged
`0.00019311250722447982 N` threshold. The captured native return error was
`0.00014597656711589103 N`; the two values differ by about `8.71e-11 N`.
This similarity is evidence about the numerical trajectory, not bitwise
end-state parity. A separate checkpoint-to-native node/profile comparison is
required before using the source return to claim exact matrix generation.

The completed report is
`tyres/output/reconstruction/sport225-case0-corrected-extended-20261130.json`
(SHA-256 `5f8d25947a14fb3d40067a9fdd7f5893140af677696d455bb70506feb7744f0d`).
The corresponding data-only checkpoint manifest SHA-256 is
`b6fb78bad0a3bb2b3b6c9e55e7ae2bde13ab622399f382b86a9bb86c15acfe6a`;
its control record also states step 20,000 and the same completion error.

The first extended run hit a stale 12,000-step validation bound in
`sport_case0_checkpoint.py` after writing a valid checkpoint at step 12,000.
The bound was raised to 30,000 to match the runner. The old manifest
(`b8f184b957726e2d38efe5ef381365bc0d9277b82791923d234821b0bc64ebdf`)
and all source hashes were verified before
`migrate_sport_case0_checkpoint_bound.py` wrote a separate new-provenance
checkpoint. The old folder remains unchanged. A real migrated-checkpoint
readback and the 8-step split/resume tamper test passed. No iteration state
was substituted from a native later-step capture.
