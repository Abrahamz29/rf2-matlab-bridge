# Sport225 case 0: first force phase recorder

Prepared 2026-11-30 from the retained installed ModMode `.text` at
`tyres/output/reconstruction/modmode-runtime/loaded-text.bin` (SHA-256
`898974211881c8ec55aed4bb391bab6909b9fcb820a9d34f87865dd409474486`),
the decompilation `0x1400b7280.c`, and the existing first-call bracket protocol.
The executable SHA-256 is `0a4ef600332836a269c0ccdb2a293f018bc3d9ed3d3e48ac07584edb4e938460`.
These sources establish the call order and three exact callable boundaries;
they do not establish an observed phase measurement.

The new `tyres/tools/capture_rf2_sport_case0_force_phases.py` admits only the
exact Sport225 one-point TGM, matching installed executable, virgin idle QSA,
the same first-step return site `0x9a3ed6`, same thread, pressure, refreshed
rotations, fixed state/profile allocations, exact compact lookup and selected
loaded code prologues. It captures forces for all 98 nodes in each of sectors
0, 1, and 121 (294 vectors, 7,056 bytes per phase). It never changes native
memory or controls tTool. A fresh run requires a new output directory and the
operator starts `Run Automated` only after `ARMED`.

| Snapshot | Exact boundary | What the difference contains |
| --- | --- | --- |
| `entry` | first `0b7280` entry | carried pre-step current forces |
| `after_bulk` | return from the `0b9d20` call inside that `0b7280` | initial overwrite plus complete axisymmetric bulk |
| `exit` | first `0b7280` return | links, both pressure sectors, anchors, plane combined |

The retained decompilation places links, sector-121 and sector-0 pressure,
anchors, and plane after the bulk call. It does not provide instruction
addresses for their precise boundaries; this recorder deliberately does not
label an arbitrary instruction as one of those phases. Obtaining a trusted
assembly listing of `0b7280` with these loop exits is the next static step.
Once verified, add narrowly signed instruction hooks and compare node-0 force
after initial, each link group, each pressure sector, anchors and plane. The
earliest native/source phase difference identifies where to inspect the
operator. A native `entry→after_bulk` mismatch against the source initial +
bulk path points upstream; a matching `after_bulk` with divergent `exit`
points into the later combined block.

The three previously sampled native prepared bulk cells (0, 24, 5832) have
bitwise identical node IDs, reference positions and tetra records to the
TGM-built source. Cell 0 touches node 0. Sector-121 cell 5808 is not among
those samples; bulk input parity there is still unproven.

Synthetic admission tests and JavaScript syntax checks pass. No native run
was performed while preparing the recorder.
