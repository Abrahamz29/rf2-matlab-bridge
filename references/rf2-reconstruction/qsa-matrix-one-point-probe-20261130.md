# One-point diagnostic route to a native QSA matrix

Prepared 2026-11-30. No tTool load or native convergence has been observed
for either candidate described here. The installed ModMode EXE SHA-256 is
`0a4ef600332836a269c0ccdb2a293f018bc3d9ed3d3e48ac07584edb4e938460`.

## Source candidates

The stock `BFGoodrich_g-ForceSport_225-50-R16x7__aad9761f6030.tgm`
(SHA-256 `aad9761f60301472fd6159acea918b78a67cdbcebe75b6a7e684beb973542171`)
has 49 profile nodes, 122 sections and two layers: 11,956 state nodes. It
declares 5 pressures, 3 temperatures and 4 squared rotations, hence 300
structural test IDs before patch tests. Its independent 298.15 K source
initialization was rerun locally; masses are finite and positive, and the
computed/stored total-mass difference is `1.7763568394002505e-15 kg`.
The rerun JSON is retained under ignored
`tyres/output/reconstruction/sport225-source-audit-20261130.json`
(SHA-256 `7ddd118ce3f3fbe7199058948f4cee3277bb8ab677aa01b8e5fe450d3dbe073b`).
The stock source has legacy `[LookupData]`. Its acceptance by the installed
ModMode tTool has **not** been observed. The existing idle QSA snapshot
requires exactly 69 profile nodes and 68 cells per section, so it cannot
verify this 49-node source without a separately reviewed generalization.
The completed-matrix packet decoder itself derives dimensions from identity
and is reusable after that gate is extended. A smaller mesh alone does not
guarantee Fy convergence.

The immediately instrumentable diagnostic candidate is
`tyres/scenarios/qsa_matrix_validation/r1_210k_348k_0omega.tgm`
(SHA-256 `8b642f6b8db4c43ab1095771b571314d1a0be33559ec11e15da544ef67456347`).
`build_qsa_matrix_probe.py` derives it from the hash-pinned R1 source
`df045992c91ef8b4a930b77081d1c87b0a857bf767910ddc573de2ada73655e1`.
It retains a single original pressure `210000 Pa`, carcass temperature
`348.15 K`, and squared rotation `0`, removing the other QSA axis rows and
the original 5×3×4 LookupV2/PatchV1 payloads. All Node and Realtime source
records remain byte-for-byte identical. The sidecar manifest lists the exact
transform. The strict parser and source initializer accept the candidate:
at 348.15 K its 28,980 positions, masses and prepared profiles equal the
unchanged original R1 source at the same temperature; all masses are finite
and positive. This is an algorithmic diagnostic, not a replacement R1 tyre.
Its **native tTool acceptance and Fy/My convergence remain untested**.

## Bounded native experiment

1. Copy the diagnostic TGM to a dedicated pTool work directory, load it in
   a *fresh* ModMode tTool process, and confirm its cross-section appears.
   Leave Run Physics and Run Automated off. Do not reuse a process after a
   prior automated test: a TGM reload can retain adaptive history/force.
2. Arm `capture_rf2_qsa_matrix_probe.py` with that PID and the exact
   diagnostic TGM path (or byte-identical copy). It calls the existing
   read-only 69-node idle snapshot and refuses a nonvirgin step counter,
   nonzero force/velocity/prior force or adaptive counter, changed executable,
   changed TGM, profile or dimensions. It then uses the existing one-shot
   matrix hook with structural limit **5**, not the original R1's 300.
3. Start Run Automated in the UI. If the five cases complete, the hook
   retains one same-return case-4 packet: native 36 matrix doubles, 12 saved
   inverse coefficients, selected lookup record, state/profile and source
   controls. It requires one pressure/temperature/rotation axis and the exact
   `210000 Pa`, `348.15 K`, `0 rad/s` condition. Stop Run Automated after
   capture. The script has a bounded timeout; if Fy stalls, stop the run and
   report the last observed convergence barrier rather than inventing a
   matrix. The existing `audit_native_qsa_matrix.py` checks inverse algebra
   on a completed packet only.

```powershell
python tyres/tools/capture_rf2_qsa_matrix_probe.py <verified-pid> tyres/scenarios/qsa_matrix_validation/r1_210k_348k_0omega.tgm --out tyres/output/reconstruction/r1-onepoint-native-matrix-<run-id> --timeout 900
```

The generated TGM is a prepared experiment, **not** an accepted native tyre
file. The hook is opt-in and read-only; it does not start or stop the solver.
Five offline generator/recorder-gate tests and Python syntax pass. An actual
completed case-4 packet would validate one matrix record, not all original
R1 grid points, patch/volume fits, runtime forces or physical tyre behavior.

Local evidence: `docs/tyre/rf2_sport_source_initialization_audit.md`,
`references/rf2-reconstruction/qsa-matrix-native-validation-route-20261130.md`,
`tyres/tools/capture_rf2_qsa_snapshot.py`,
`tyres/tools/capture_rf2_qsa_matrix.py/.js` and
`tyres/tools/audit_native_qsa_matrix.py`.
