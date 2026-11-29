# Opt-in late-triangle admission recorder

Prepared and run 2026-11-29 for the same hashed Mod Mode EXE and R1 TGM admitted by
`capture_late_triangle.py`. The bounded live capture is under ignored
`tyres/output/reconstruction/r1-native-triangle-admission-20261129`.
The source is retained `0x14098f150.asm`, branch `991181..99127d`; the
companion [accepted-leaf capture](aab010-segment-provenance.md) tests the
preceding geometric leaf arithmetic but does not observe contact admission.

`--admission` adds a bounded observation at `991181` (after `aab010` has
produced the candidate vector and before the `991197` nonempty admission
loop) and at `99127d` (after that loop or its empty branch, before the next
triangle ordinal). The `99127d` code signature is
`41ffc6488b87a80d0000482b87a00d0000`, checked in the loaded EXE. The
existing source/TGM/profile/idle gate, owner thread, caller frame, selected
triangle, candidate-vector address and fresh-output policy stay in force.
`--admission` and `--accepted-leaves` are mutually exclusive so their
barrier orders cannot silently interleave.

Each pre/post payload contains only:

- pool count at runtime+700 and pool allocation pointer at +708;
- active count at +d68, active-list pointer at +d70 and its bounded pointer
  prefix (`count*8` bytes, at most 504 entries);
- for each **distinct pool ID actually present in that triangle's output**,
  the signed active index at contact+60 (2 bytes) and six raw 64-bit fields
  contact+c0..e8 (48 bytes). Repeated candidates are represented once in the
  selected pool snapshot; the original candidate list remains in
  `triangle_output`.

The fixed payload size is `28 + active_count*8 + unique_candidate_count*52`,
at most 30,268 bytes per barrier. It neither dumps the 504-record pool nor
dereferences contact+e8's primitive pointer. The offline schema checks SHA,
exact size, source allocation bounds, active pointer membership/uniqueness,
candidate-ID order, signed index versus active slot, unchanged pool allocation,
and that any appended active ID belongs to this triangle's candidates.
The bridge accepts only `triangle_input`, `triangle_output`,
`admission_pre`, `admission_post` in that order (or the original explicit
empty-list outcome), with the same invocation/thread/frame/primitive identity.
Partial or failed captures do not produce a validated `observation.json`.

Reproduction after a separately admitted idle R1 setup:

```powershell
python tyres/tools/capture_late_triangle.py PID tyres/cache/tgm/BFGoodrich_g-ForceR1_205-50-R15x7__df045992c91e.tgm --out FRESH_DIRECTORY --timeout 60 --admission
```

The capture tests whether each candidate initializes/updates the pool record
as the static `9911bc..99125f` branch predicts. The selected-field branch
matches exactly for 17 already active candidates; see
[the comparison](r1-native-triangle-admission-comparison.md). It does not
prove candidate generation, arbitrary terrain coverage, later `989870`
removal or multi-step persistence. The opt-in code has not yet been validated
for an inactive-to-active append.

Verification: 25 focused Python recorder/schema tests passed,
including a synthetic full directory with one newly admitted contact and
rejections for wrong hashes, sizes, indices, pointer membership, active-list
reordering and noncandidate appends. Node syntax checks passed for the main
recorder, extension and bridge.
