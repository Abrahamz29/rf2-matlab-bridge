# R1 first-Fy-step prepared bulk-cell capture

Prepared 2026-11-30. Source is the local installed ModMode executable with
SHA-256 `0a4ef600332836a269c0ccdb2a293f018bc3d9ed3d3e48ac07584edb4e938460`
and the R1 TGM with SHA-256
`df045992c91ef8b4a930b77081d1c87b0a857bf767910ddc573de2ada73655e1`.
The bulk layout and object path are documented in `ttool-live-object-path.md`;
the first-step force error and exact integrator replay are documented in
`r1-fy-first-step-integration-precision-20261130.md`. The retained local
decompilation of native `0x1400b82e0` calls bulk dispatcher `0x1400ba210`
before links/pressure/feedback. Dispatcher `0x1400ba210` calls cell rotation
`0x140998610` on a refresh step, then cell force `0x140998380`. This was a
static call-path claim when the recorder was prepared. The later native
measurement and its limits are recorded in
`r1-fy-first-step-bulk-parity-20261130.md`.

`tyres/tools/capture_rf2_fy_bulk_seed.py` is an opt-in, read-only Frida
recorder. It reuses the existing exact executable/TGM, untouched-prologue,
virgin-idle, automatic case-sequence, same-thread, QSA dimension, profile,
load and state-allocation gates. It targets only **Fy integration step 1**.
It records force entry, post-bulk and final force vectors and, at force entry
and post-bulk, 15 selected 0xbf8-byte bulk cells. Each cell contains eight
state pointers, 24 reference-position doubles, one thermal scale and ten
35-double tetra records. The raw packet and every cell get SHA-256 digests;
the offline decoder checks exact cell addresses against QSA+0x168/+0x170,
state-pointer membership and alignment, thread/phase order and immutable
topology across entry/post-bulk. It does not alter tyre data or call a target
function. Frida installs transient code hooks, which can affect timing; they
detach after the one selected step.

The bulk-cell index is `section * 68 + profile_cell`, with 210 sections, 69
profile nodes, two layers, and one layer pair. The selected indices are
0, 34, 14279, plus every combination of sections 28, 29, 30 with profile
cells 0, 1, 66, 67. This includes cells adjacent to the early observed
sector-30/profile-0 force difference and later sector-29/profile-68 hotspot,
plus three control cells. Total selected bulk payload per cell-bearing phase
is `15 * 0xbf8 = 45,960` bytes, rather than the 43,753,920-byte full vector.

To acquire, first select a newly verified virgin R1 tTool instance with
Run Physics and Run Automated off. Arm the recorder with a **new** output
directory, then start Run Automated in the UI. The script itself never starts
the solver. Once the recorder reports completion, stop Run Automated in the UI
and compare raw native entry/post-bulk cells with the source-prepared cells
and updated rotations using the same TGM and first-step state. Do not reuse
the old PID 57124 instance: loading a file left its adaptive history and
force buffer nonvirgin. Instance identities from earlier runs must be
revalidated rather than assumed to remain live.

```powershell
python tyres/tools/capture_rf2_fy_bulk_seed.py <verified-pid> tyres/cache/tgm/BFGoodrich_g-ForceR1_205-50-R15x7__df045992c91e.tgm --out tyres/output/reconstruction/r1-native-fy-bulk-seed-<run-id>
```

The packet tests exercise accepted bounded cells, invalid node pointers and
wrong raw hashes without attaching to a process. Python and both JavaScript
files pass syntax checks. The later live capture observed all selected hooks
and cells; its comparison is reported separately. Fifteen cells do
not cover all 14,280 prepared cells or establish a completed QSA matrix. If
the first mismatch lies outside the selected cells, a second bounded capture
must use a newly justified index set; broad unbounded heap reads are not
implied.
