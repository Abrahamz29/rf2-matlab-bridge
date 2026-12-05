# Sport225 Patch V6 completion to R/D handoff

Static review and first real partial check, 2026-12-05. The V6 series runs at
`tyres/output/reconstruction/sport225-patch-cases7to10-block-v6-20261205/journal.json`.
It resumes genuine Case7/Test0 V5 step 30000 through an explicit migration;
all subsequent tests begin from true converged V6 predecessors. The journal
was not yet present at the start of this review.

`build_sport225_source_patch_volume.py::source_sample` has no 30000-step
ceiling. Its `%100` boundary, `step_counter+1 == steps`, 49×122×2 contact
dimensions and checkpoint/metric/hash checks also admit the V6 maximum 60000.
`patch_contact_checkpoint_v6.py` retains `state.json.gz`, `control.json`,
`manifest.json`, the same contact/history control fields and SHA provenance;
its upper step bound is 60000. The frozen V3 Patch R/D producer is backend
agnostic and uses Case7–10 `state.patch_force` as its source tangential load.

For a converged C4 block, `rf2_qsa_fast_block_v3.c` checks its metric and
breaks before the two extra force getters. Thus a completed report's metric
corresponds to its saved force state, which `source_sample` recomputes.
Incomplete segments may include the getter after the boundary; they do not
enter `completed[]` or R/D. The first genuine Case7/Test0 completion at
30800 steps has now passed this checkpoint/metric gate in both Root's
independent run and the journaled series.

New `tyres/tools/build_sport225_patch_v6_case_manifest.py` is separate from
the frozen V5 manifest and V3 R/D producer. It validates certificate, journal
source SHA, TGM/grid, migration and initial entry, each completed V6 report,
checkpoint and entry, and `source_sample` before releasing a full ten-test
case. Its schema feeds only Cases7–10 Patch R/D; partial cases remain an
inventory. Syntax and the first real V6 journal check passed:
`tyres/output/reconstruction/sport225-patch-v6-rd-manifest-partial1-20261205.json`
contains the genuine Case7/Test0 completion at 30800 steps, missing Tests1–9,
and zero R/D entries. Native final Patch R/D remains a separate downstream
oracle.

At the subsequent deliberate pause after Case7/Test4, the fresh
`sport225-patch-v6-rd-manifest-partial5-20261205.json` independently validates
all five actual V6 `completed[]` rows. It lists Tests5–9 as missing and still
releases zero R/D entries. The current cold-position handoff is an independent
source equilibrium trajectory; retained `99f260.c:2433–2493` shows the native
automated caller reuses the preceding solved positions for Test1 and computes
`2 * previous_end - previous_previous_end` for Test2–9 when its sequential
cache is valid. This difference is under separate Source-handoff review; it
does not authorize partial R/D or native state substitution.

Independent downstream endpoint check by the root agent:
`sport225-case7-test0-source-native-fv-root-review-20261205.json` reports
Source load 412.5383141011543 N versus native 412.53831409147773 N
(difference 9.68e-9 N), and Source gas volume 0.03174510651953636 m³
versus native 0.03174510651953646 m³ (difference -9.71e-17 m³). These native
values were not used by the Source manifest or R/D producer.
