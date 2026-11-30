# One-point diagnostic route to a native QSA matrix

Prepared 2026-11-30. A first native load attempt for the R1 one-point
candidate ended before acceptance could be established; no native convergence
has been observed for either candidate. The installed ModMode EXE SHA-256 is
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
Its **native tTool acceptance and Fy/My convergence remain unconfirmed**.

## First native load attempt

A fresh ModMode `+tTool +multiple +trace=2` process (PID 2236) launched with
the game root as its working directory. The short file
`C:\Program Files (x86)\Steam\steamapps\common\rFactor 2\pTool\r1p.tgm`
was byte-identical to the diagnostic candidate above. Its name was entered
in the tTool File Name control by individual keypresses, then Load File was
clicked. The process exited. The latest ModDev trace,
`C:\Program Files (x86)\Steam\steamapps\common\rFactor 2\ModDev\UserData\log\trace_2026_11_30_02_04_35-75.txt`
(SHA-256 `d593f35fc135a7985cd51cab22f085b1918d0c25a6033d6b57e9a0d1f1c6b22f`),
ends at `74.23s main.cpp 358: onFatalError 11`. It has no line identifying
the TGM parser, the diagnostic file, or a completed QSA test. The cause of
the exit is unknown; this attempt does not prove either acceptance or
rejection of the one-point TGM.

## Controlled native load comparison

A fresh process (PID 16032) loaded the byte-identical original `pTool/r1.tgm`
through the same File Name and Load File controls. The UI reported 69 profile
nodes, and a read-only QSA snapshot confirmed two layers, 210 sections and
8.409968908207121 kg total mass. The snapshot is retained under ignored
`tyres/output/reconstruction/r1-native-load-control-20261130.json`.

In that process, `pTool/r1a.tgm` (SHA-256
`085a797596e416c9defa2731723b064761f4f76dc4e0f719e10bd57bd5858c36`)
kept all original QSA axes but removed LookupV2 and PatchV1. Clicking Load
File ended the process. Its trace
`C:\Program Files (x86)\Steam\steamapps\common\rFactor 2\ModDev\UserData\Log\trace_2026_11_30_02_07_45-62.txt`
(SHA-256 `85014c0e3d8cbc8ac791d915c5b342070cb7d53eb7d48130196ee02b81adbd19`)
ends at `70.18s main.cpp 358: onFatalError 11`. The same exit with unchanged
axes points to the removed generated payload as a relevant difference; the
trace does not identify the precise failure.

A second fresh process (PID 12000) loaded `pTool/r1c.tgm` (SHA-256
`65e740452927f2fa2549959881dedc73599518f9d7cd2c265a9e48decd92a7e3`),
which retains the original LookupV2/PatchV1 bytes but reduces the QSA axes to
one point each. The UI showed 69 nodes. A read-only QSA snapshot confirmed
the original mass and dimensions; bounded live vector reads returned exactly
one pressure `210000 Pa`, one temperature `348.15 K`, and one squared rotation
`0`. The snapshot is retained under ignored
`tyres/output/reconstruction/r1-native-onepoint-original-payload-load-20261130.json`.
This proves native loading and axis parsing for this *load-only* variant.
Its stored lookup still represents the original 5×3×4 grid, so no physics or
Automated run has been started with it.

The next variant `tyres/scenarios/qsa_matrix_validation/r1_onepoint_matching_lookup.tgm`
(SHA-256 `5f5edf9455e58bb2514d9a3bd6080110b41744817c17684b0964d9a6cfddba0f`)
contains exactly the original grid record at index 28, selected for the
one-point axes and re-encoded as a single-record LookupV2. The decoded record
is 2400 bytes (SHA-256
`91b6d6d965d89158f4a54689e947c097327ac5c855c96764bb63139bca3150f5`).
Its PatchV1 suffix is byte-exact from the source. The local container audit
finds one expected and one actual lookup record with matching checksum and
all Patch checksums valid. tTool loaded this file as `pTool/r1d.tgm` in PID
12000, retained 69 nodes, two layers, 210 sections and the original mass.
A bounded live read of the native lookup base returned the same 2400 bytes,
bit for bit. A fresh process (PID 47972) loaded the same file and passed
the recorder's virgin-state, TGM hash, profile and live-axis gates before
Run Automated was started. The 900-second bounded run completed baseline,
Fx and Mx, then remained at automated test index 3 (Fy). The recorder timed
out and produced only its pre-run `before.json`, not a matrix packet. The
last observed native step counter was 150622; the UI convergence percentage
oscillated near 2.7--2.8%, so it was not a measure of elapsed progress.
Run Automated was stopped afterward. The one-point file is therefore proven
to load with matching lookup bytes, but no new matrix or force validation is
claimed from this run. The ignored capture directory is
`tyres/output/reconstruction/r1-onepoint-native-matrix-20261130`.

## Bounded native experiment

1. Copy the matching-lookup one-point TGM to a dedicated pTool work directory, load it in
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
python tyres/tools/capture_rf2_qsa_matrix_probe.py <verified-pid> tyres/scenarios/qsa_matrix_validation/r1_onepoint_matching_lookup.tgm --out tyres/output/reconstruction/r1-onepoint-native-matrix-<run-id> --timeout 900
```

The generated TGM is a prepared experiment, **not** a validated physical tyre
model. The hook is opt-in and read-only; it does not start or stop the solver.
Eight targeted recorder-gate and 14 container tests pass. An actual
completed case-4 packet would validate one matrix record, not all original
R1 grid points, patch/volume fits, runtime forces or physical tyre behavior.

Local evidence: `docs/tyre/rf2_sport_source_initialization_audit.md`,
`references/rf2-reconstruction/qsa-matrix-native-validation-route-20261130.md`,
`tyres/tools/capture_rf2_qsa_snapshot.py`,
`tyres/tools/capture_rf2_qsa_matrix.py/.js` and
`tyres/tools/audit_native_qsa_matrix.py`.
