# Bounded Sport225 step-512 rotation-refresh oracle

Prepared and executed 2026-11-30. The need for this measurement follows from `sport225-step538-bulk-native-parity-20261130.md`: all nonrotating TGM-prepared cell fields and step-538 bulk force arithmetic match native bitwise when the historical rotations are supplied. The executable and one-point TGM identities are pinned by `capture_rf2_sport_patch_rotation_refresh.py` and its inherited Sport225 source gates.

The read-only hook selects automated test ID 5, full three-dimensional QSA mode and solver counter **512** in a virgin run. It verifies five live code signatures, including the `0xb84f8` bulk call instruction and its return address `0xb84fd`, plus source/TGM hashes, controller/QSA allocation, one-point axes, stopped-to-running transition, same thread, step sequence and refresh flag `1`. It scans at most 1,000 steps and has a bounded timeout. The retained analysis PE supplies the callsite bytes; the installed on-disk executable is packed, so the live signature is checked again before arming. The hook does not control the UI.

At `FUN_1400ba210` **entry**, packet `pre` stores QSA controls and all 11,956 node records, including the current positions needed by `FUN_140998610`. At the **return of that same call**, packets `groups`, `cells-00`…`cells-11`, and `post` store the eight color-list order, all 5,856 complete prepared cells (including all 527,040 refreshed rotation doubles), and the post-bulk state. The 22.2 MB total packet budget is divided into at most 1.57 MB cell chunks. Complete cells retain native geometry maps so a mismatch in source rotation arithmetic can be distinguished from a mismatch in prepared inputs. The packet validator checks hashes, lengths, allocation/thread identity, chunk addresses and exact eight-color coverage.

Run against a **fresh** matching idle Sport225 tTool instance. After `ARMED`, trigger one automated run and stop it after the packet completion:

```powershell
python tyres/tools/capture_rf2_sport_patch_rotation_refresh.py <pid> tyres/scenarios/qsa_matrix_validation/sport225_onepoint_legacy.tgm --out tyres/output/reconstruction/sport225-step512-rotation-<run-id>
python tyres/tools/compare_sport_step512_rotation_refresh.py tyres/output/reconstruction/sport225-step512-rotation-<run-id> tyres/scenarios/qsa_matrix_validation/sport225_onepoint_legacy.tgm --out tyres/output/reconstruction/sport225-step512-rotation-<run-id>/comparison.json
```

The comparator checks native post-refresh rotations against source `update_hex_rotations` using **same-call native current positions and native prepared geometry maps**, and separately compares TGM-built reference positions, thermal scales and maps. If an inverted tetrahedron invokes the `RSQRTSS` branch, pass a verified local helper with `--sse-helper`; otherwise the report lists uncomputed cells and cannot claim full parity. A matching step-512 refresh does not generate its incoming positions from source or establish the complete 512-step trajectory.

## Native result

The virgin PID 30684 capture succeeded at counter 512. Its 15 packets total 22,199,488 bytes; the raw directory is `tyres/output/reconstruction/sport225-step512-rotation-20261130-30684/` and manifest SHA-256 is `3d4826095182f4eefa8333a6cce4b7d5ab59fc7f5119c8532ae029b7a9f2b91e`. The comparison report `comparison-source.json` has SHA-256 `7ffbdab5123178cc502d624184adc6e22dcea9c934200874db1b71bca15d68a3`.

| Field | Bitwise equality |
| --- | ---: |
| All source `update_hex_rotations` outputs versus native post-refresh matrices | **527,040/527,040 float64 components** |
| TGM-built versus native cell reference positions | **140,544/140,544 float64 components** |
| TGM-built versus native thermal scales | **5,856/5,856 float64 components** |
| TGM-built versus native tetra geometry maps | **702,720/702,720 float64 components** |

No tetra entered the inverted-deformation fallback during this measured step (`uncomputed_inverted_cells=[]`). This closes the isolated **step-512 rotation-refresh calculation**, and together with the step-538 same-call bulk replay explains that step's retained-rotation dependency. It does not yet calculate the **incoming step-512 node positions** from the initial tyre and prior solver trajectory, nor the intervening 26 nonrefresh steps solely from source. The observed identical result should not be generalized to different loads, temperatures, tyres or inverted tetrahedra without additional cases.
