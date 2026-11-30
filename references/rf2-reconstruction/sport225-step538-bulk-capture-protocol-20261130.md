# Bounded same-call Sport225 step-538 bulk capture

Prepared and executed 2026-11-30. The validated native result is in `sport225-step538-bulk-native-parity-20261130.md`; the dependency and Ghidra addresses are in `sport225-step538-bulk-history-audit-20261130.md`. Target is exact installed ModMode SHA-256 `0a4ef600332836a269c0ccdb2a293f018bc3d9ed3d3e48ac07584edb4e938460` and exact Sport225 one-point legacy TGM SHA-256 `eb5aebde5123541c0ff8765c2eb70e45a39962e6d4732af2f6d22fbf596e7506`.

`capture_rf2_sport_patch_bulk_history.py` requires a virgin, idle Sport225 test setup with the compact one-point lookup. The read-only Frida hook verifies the live controller/QSA allocation, mode, dimensions, axes, gas mode, test ID 5, sequence of step counters, thread, and four live code signatures. It scans at most 1,000 steps by default, targets step 538, and times out after 1,800 seconds by default. It does not press tTool controls. The target call is `FUN_1400ba210` inside the full-mode force assembly, with refresh flag false, at QSA counter 538.

The bulk recorder's idle gate requires step counter `0xffffffff`, stopped UI flags, zero velocities and previous forces, and zero stable scheduler history. It permits **current force scratch** while idle: a fresh process loaded with `sp1.tgm` had 35,769 nonzero force components in one read, then different force values in a second read with position, velocity and mass unchanged. `FUN_1409917e0` recreates the node vector before ID5; the bulk packet is captured only after that setup. The earlier first-contact recorder's stricter idle-force gate is unchanged.

At **entry** to that single bulk call the hook writes:

| Packet | Native data | Budget |
| --- | --- | ---: |
| `pre` | QSA header and all 11,956 node state records | 2,104,928 bytes |
| `groups` | Eight color-group lists of cell pointers | 46,848 bytes |
| `cells-00`…`cells-11` | All 5,856 complete `0xbf8`-byte prepared cell records, in 512-cell chunks | 17,942,784 bytes total; at most 1,568,768 bytes per chunk |
| `post` | QSA header and all node state records on return from the **same** bulk call | 2,104,928 bytes |

Complete cell records are captured rather than only the 4,216,320 rotation bytes. Each record includes the ten nine-double tetra rotation matrices and the reference/material fields; this lets the later comparison distinguish missing rotation history from other prepared-cell inputs. `validate_packets` checks packet hashes, lengths, same thread and allocations, fixed operating point, chunk addresses, and that the eight color lists cover every cell address exactly once. If the hook, bridge, or checksum fails, no manifest is written. The recorder never writes target memory, but instrumentation affects timing.

The prior first-contact `force_entry.bin` QSA header independently shows the cell vector at `QSA+0x168` spans exactly 17,942,784 bytes (5,856 cells), and the color-list lengths at `QSA+0x180` are `(1464,1464,0,0,1464,1464,0,0)`. The recorder gates these exact dimensions; empty color vectors may have null begin/end pointers.

Run only against a fresh matching idle tTool process with a fresh output directory, and trigger automated tests **after** the recorder reports `ARMED`:

```powershell
python tyres/tools/capture_rf2_sport_patch_bulk_history.py <pid> tyres/scenarios/qsa_matrix_validation/sport225_onepoint_legacy.tgm --out tyres/output/reconstruction/sport225-step538-bulk-<run-id>
```

The existing first-positive-contact packet at `tyres/output/reconstruction/sport225-first-contact-20261130-56536/` is an independent run, so it must not be mixed as a same-call post-bulk oracle. Compare this recorder's `pre` and `post` node-force fields after seeding the source bulk replay with the captured cell records and group order. A match would establish this one bulk invocation, not the source-only generation of its step-512 rotation history or 538-step trajectory.
