# Sport225 Patch first force assembly: same-entry parity (2026-11-30)

The native first-step packet is `tyres/output/reconstruction/sport225-patch-step-20261130-41896/` (ignored local output). It comes from one virgin ModMode automated ID 5, QSA full mode, 49 profile nodes, 2 layers, 122 sections, 11,956 state records. The installed executable SHA-256 is `0a4ef600332836a269c0ccdb2a293f018bc3d9ed3d3e48ac07584edb4e938460`; the exact one-point Sport225 TGM SHA-256 is `eb5aebde5123541c0ff8765c2eb70e45a39962e6d4732af2f6d22fbf596e7506`. The packet manifest SHA-256 is `62417a295416dd1264e418d93cffa9940f276728bddf4835b84026275aa9f807`.

The new `tyres/tools/compare_sport_patch_first_force.py` validates the four packet SHA-256 values against the manifest, decoder observations, matching thread/QSA/state/profile allocations, first-step counter and the nonforce state across the assembly. The original saved observation read the 32-bit global scheduler counter as a 64-bit word including its next field; the comparator accepts that specific old representation only when it equals the packet's raw 64-bit word, then uses the corrected 32-bit decoder. It does not relax any force or phase check.

The replay supplies native **current** positions, velocities, masses, QSA controls and prepared profile/link/plane coefficients at `FUN_1400b82e0` entry. The complete bulk reference mesh, material and tetra records are independently regenerated from the hashed TGM by `initialize_source` and `source_bulk_groups`. Because the post-increment QSA step counter is zero, this first call refreshes bulk rotations, so no unobserved prior rotation history enters this comparison. It runs the existing `assemble_forces` implementation, then compares all three float64 force components of all 11,956 nodes to the native post-`FUN_1400ba210` and final `FUN_1400b82e0` packets.

| Boundary | Bitwise equal force components | Maximum vector error | RMS vector error |
|---|---:|---:|---:|
| Step entry vs force entry (native identity check) | 35,868 / 35,868 | 0 N | 0 N |
| After bulk | **35,868 / 35,868** | **0 N** | **0 N** |
| Final force assembly | **35,868 / 35,868** | **0 N** | **0 N** |

Result: `tyres/output/reconstruction/sport225-patch-step-20261130-41896/force-comparison-initial.json`, SHA-256 `4acb06c60f4b131091661af324426e14564fe7d32c0c7e3ca6504c17fb5de587`. Reproduce with a **fresh** output path:

The final comparator revision also checks all 11,956 stored contact-load doubles: 11,956/11,956 bitwise equal, with zero positive nodes and zero summed load. Its report is `force-comparison-final.json` in the same directory, SHA-256 `b1b18ed7bcd6ca01778d4266d1ed6c06c4012c983553e5b8c100a233abdf29e1`.

```powershell
python tyres/tools/compare_sport_patch_first_force.py tyres/output/reconstruction/sport225-patch-step-20261130-41896 tyres/scenarios/qsa_matrix_validation/sport225_onepoint_legacy.tgm --out tyres/output/reconstruction/sport225-patch-step-20261130-41896/force-comparison-repeat.json
```

`python -m py_compile tyres/tools/compare_sport_patch_first_force.py` and `git diff --check` passed. No simulator was controlled for this offline comparison.

This establishes the **first force call** at the exact captured native entry state. The native final packet has zero positive `node+0x90` contact loads and zero total contact load, so the active plane-penalty branch was **not exercised** in this step. It does not establish independently produced pre-solve state, later nonlinear integration, active contact-force parity, adaptive scheduler history, force convergence, final 13-section raw Patch samples, or PatchV1 across other cases. The first force call contains no observed divergence; the next discriminating boundary is the first `FUN_1409a3cd0` return (positions/velocities/contact loads and plane) and subsequent force calls under the evolving state.
