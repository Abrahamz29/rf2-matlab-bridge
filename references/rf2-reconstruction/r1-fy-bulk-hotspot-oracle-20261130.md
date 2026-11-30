# R1 first-Fy bulk mismatch localization and bounded next oracle

Analyzed 2026-11-30 from the retained native first-step packet in
`tyres/output/reconstruction/r1-native-fy-bulk-seed-20261130/` and the same
R1 TGM and ModMode PE identities in `r1-fy-first-step-bulk-parity-20261130.md`.
The raw native entry/post-bulk packet SHA-256 values remain
`15c699164a89198c6ed708109f44b9bbf6084a0400b62a50b155aceb1967c23e`
and `8cccfa36320c6ade0849288627fa86b9a781886cd4ac9ce4f4566b9b8b18dfc9`.
No simulator was run for this localization.

Monkeypatching only the comparator's reporting function retained all unequal
source/native components. Its source replay still uses the unchanged
`compare_native_fy_bulk_seed.py` computation. Exactly 119 of 86,940 post-bulk
force components differ, at 44 of 28,980 nodes, with maximum vector error
`6.549826576191286e-14 N`. The force mismatch after all assembly stages is
109 components at the same 44 nodes. The full component list and adjacent
cell indices are retained in the ignored local artifact
`tyres/output/reconstruction/r1-native-fy-bulk-seed-20261130/bulk-mismatch-localization.json`.

The 44 nodes touch only 88 of 14,280 tetrahedral hex cells according to the
verified native cell topology. **None of those 88 cells belongs to the 15
prepared cells captured previously.** Thus the 5,625/5,625 exact prepared
words in the earlier capture do not validate a contributing cell for the
remaining force differences. The sparse residual may arise from unverified
cell preparation, an exceptional force arithmetic path, or another input;
the current packets do not discriminate these possibilities. Changing the
bulk kernel based only on the small error would be speculative.

`tyres/tools/capture_rf2_fy_bulk_hotspots.py` selects precisely those 88
adjacent cells and reuses the original same-step entry, post-bulk, final
hooks, source hash, exact TGM hash, virgin-state, caller, case, thread,
dimension, profile and pointer guards. Its distinct JS/bridge scripts raise
the bounded packet ceiling from 5.4 to 5.5 MB: the largest entry packet is
5,420,472 bytes. The expected cell payload is 88 x 3,064 = 269,632 bytes at
each of the two cell-bearing phases. No later bulk cells are read. The tool
does not launch or control tTool.

When a fresh exact-source R1 process is available, load the tyre, arm the
capture before `Run Automated`, then compare after a successful packet:

```powershell
python tyres/tools/capture_rf2_fy_bulk_hotspots.py <fresh-pid> 'C:\Program Files (x86)\Steam\steamapps\common\rFactor 2\pTool\BFGoodrich_g-ForceR1_205-50-R15x7.tgm' --out tyres/output/reconstruction/r1-fy-bulk-hotspots-<run-id>
python tyres/tools/compare_rf2_fy_bulk_hotspots.py tyres/output/reconstruction/r1-fy-bulk-hotspots-<run-id> 'C:\Program Files (x86)\Steam\steamapps\common\rFactor 2\pTool\BFGoodrich_g-ForceR1_205-50-R15x7.tgm' --virgin tyres/output/reconstruction/r1-native-fy-divergence-virgin-20261130 --out tyres/output/reconstruction/r1-fy-bulk-hotspots-<run-id>/comparison.json
```

The comparator checks all 33,000 non-pointer double words in the selected
cell payloads at entry and after rotation refresh, topology, source identity,
and native force against the independent virgin capture. If any cell differs,
the first byte offsets separate preparation/rotation from force assembly.
If all selected cells match, the residual is in the force kernel or its
dispatch inputs/order, and instruction-level arithmetic can be isolated with
a single-cell force entry/return capture. The 88-cell test is a first-step
boundary, not a completed QSA matrix or physical tyre-force validation.
