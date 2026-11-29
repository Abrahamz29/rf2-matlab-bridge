# R1 late-triangle candidate storage: native comparison

2026-11-29. The opt-in `--admission` capture at
`tyres/output/reconstruction/r1-native-triangle-admission-20261129` recorded
one `98f150` triangle invocation before the `991197` candidate-storage loop
and after that loop at `99127d`. The full [machine-readable result](r1-native-triangle-admission-comparison.json)
contains source/TGM and all twelve capture-file SHA-256 hashes.

`compare_native_triangle_admission.py` freshly decodes the raw triangle and
pre/post admission payloads, checks the stored observation and manifest
against that decode, then replays the ordered 17 `aab010` candidates through
`runtime_collision_admission.admit_prepared_candidates`. For noncandidate
active contacts it supplies only the slot needed by that function; their
unrecorded depth or other fields are **not** claimed reconstructed. It checks
all 40 active-list slots, the 17 candidate active indices and the 102 raw
64-bit fields at `contact+c0..e8`, including signed zero and the opaque
primitive-pointer bits.

Result: **40/40 active slots, 17/17 indices and 102/102 fields bit-exact**;
no first divergence. All 17 candidate pre-depths contain the source sentinel
bits, and all 17 are selected for update. The primitive pointer and computed
plane constant match in each final record.

All 17 candidate contacts were **already active** before this triangle
(40 active before and after). This capture validates the selected depth branch
and field mutation for established candidates. It does not observe an
inactive-to-active append, prove that the sentinel was newly written by this
invocation, reconstruct the 504 segment inputs or BVH candidate set, or test
later `989870` contact removal/persistence. A separate controlled case with
an inactive candidate is needed for that admission branch.

Reproduce without native attachment:

```powershell
python tyres/tools/compare_native_triangle_admission.py tyres/output/reconstruction/r1-native-triangle-admission-20261129 --tgm tyres/cache/tgm/BFGoodrich_g-ForceR1_205-50-R15x7__df045992c91e.tgm --out FRESH_REPORT.json
```

Twenty targeted unit tests passed across the new comparator, the admission
model and the recorder schema, including primitive-bit, signed-zero and
active-order divergences. The report itself was produced by the same
fresh-decode CLI.
