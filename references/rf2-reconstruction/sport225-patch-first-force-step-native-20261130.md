# Sport225 PatchV1 first contact force step: native observation

Measured 2026-11-30 in a fresh one-point Sport225 tTool process
(PID 41896). The bounded capture is retained locally under ignored
`tyres/output/reconstruction/sport225-patch-step-20261130-41896/`.
Its `manifest.json` SHA-256 is
`62417a295416dd1264e418d93cffa9940f276728bddf4835b84026275aa9f807`.
The installed ModMode executable SHA-256 is
`0a4ef600332836a269c0ccdb2a293f018bc3d9ed3d3e48ac07584edb4e938460`;
the source one-point TGM SHA-256 is
`eb5aebde5123541c0ff8765c2eb70e45a39962e6d4732af2f6d22fbf596e7506`.
The idle compact lookup SHA-256 is
`1c57c5693b4a5f41fb0c0602754af4820f2c97a2aefe26a0edae82b90c315d25`.
The four phase files' SHA-256 values match the manifest and decoder,
in order: `step_entry` `e7ecf80832c7df31a2e0bea4346caabbb7fbc7be8859c7861cc568a29d76b8d3`,
`force_entry` `e90b2205c07cf23f9fe5d4cb07096d95bd86aa03c35182a182b436d2f8c14e65`,
`post_bulk` `d19b176d621af9aab366830bc86f7675450db4586fec1fb9ac4f1dd32e5cddaa`,
and `force_exit` `7a0f62fdb70dde74e4d36292dde87b66f01233af944b1bcbc67a5808c7253e14`.
Every phase contains all 11,956 `0xb0`-byte node records from the same
allocation/thread, pressure 335425 Pa absolute, carcass 353.15 K, zero
angular speed, plane normal `(0,1,0)` and height
`-0.3163563045299788` m.

The first step's `step_entry` state is byte-identical to
`force_entry`, although `QSA+0x4` advances from `0xffffffff` to 0.
The position (`+0x30..0x40`), velocity (`+0x18..0x28`) and mass
(`+0x48`) fields remain bitwise unchanged for all 11,956 nodes from
`force_entry` to `post_bulk` and `force_exit`. Thus these force-stage
snapshots use the same dynamic state. The native force vector
(`+0..0x10`) changes at all 11,956 nodes across both stages. The largest
component change is 104.80478256852196 N from entry to post-bulk,
64.7567908192216 N from post-bulk to force exit, and
112.88093730711478 N across the entire force routine. These are
per-node internal force changes, not net tyre forces at the road.
The `+0x90` plane-contact scalar remains zero in all nodes at this
first step; this does not imply zero contact after convergence.

The retained `0x1400b82e0.c` completes bulk, links, pressure, anchors
and plane force work before returning. Its caller `0x1409a3cd0.c` then
updates node velocities/positions at source lines 127–137. Therefore
`force_exit` precedes the caller's integration, consistent with the
observed fixed position/velocity fields. The earlier protocol note
`sport225-patch-first-force-step-oracle-20261130.md` gives the hook
addresses and packet layout.

One decoder correction was required: the original `observation.json`
interpreted process-global `0x144d1bfc8` as a 64-bit counter and reported
`42949795760`. Ghidra assembly `0x14099f260.asm:1283–1285` reads
and writes a **dword** there. The correct native step counter is
`122800`; the adjacent high dword is 10 and is not part of that counter.
The decoder now reads `<I`, with a regression test using a nonzero
adjacent dword. The original raw phase files and manifest remain unchanged.
The corrected phase audit is
`tyres/output/reconstruction/sport225-patch-step-20261130-41896/phase-audit-v2.json`,
SHA-256
`54b01e08cb6a5c7705805431782dd013d27080a9346dd377a531ee9a792bfc81`.

Reproduce the corrected audit with a fresh output path:

```powershell
python tyres/tools/audit_sport_patch_step_phases.py tyres/output/reconstruction/sport225-patch-step-20261130-41896 --out tyres/output/reconstruction/sport225-patch-step-20261130-41896/phase-audit-again.json
python -m unittest tyres.tools.test_capture_rf2_sport_patch_step -v
```

This is a **single first-step force oracle**, not the solved ten-test
PatchV1 contact series. The 5,856 prepared bulk cells, full convergence
trajectory, and source-only replay of forces from TGM/initial state are
still unverified. The capture makes a bounded same-state comparison
possible; force/moment curve validity against measured tyres remains
separate.
