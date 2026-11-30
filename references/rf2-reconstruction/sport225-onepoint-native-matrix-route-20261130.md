# Sport225 one-point native matrix route

Local source and native-code route, 2026-11-30. The exact one-point legacy
Sport225 input is documented in `sport225-onepoint-legacy-build-20261130.md`.
The original Sport225 idle native load has 49 profile nodes, two layers and
122 sections (`sport225-native-load-20261130.md`). The one-point diagnostic
also loaded natively in a fresh tTool process (PID 52016), with the same
49 × 2 × 122 state dimensions, mass 11.311250722447982 kg and virgin flags.
Its idle snapshot is
`tyres/output/reconstruction/sport225-onepoint-native-load-20261130/qsa-snapshot.json`
(SHA-256 `7fa81707ddf328478326127b00248fdb29eae7e6d46a387e72c53dc5978cebdb`).

`tyres/tools/capture_rf2_sport_qsa_matrix_probe.py` is a separate, opt-in,
read-only one-shot recorder for successful structural case 4. It requires the
exact generated one-point TGM (SHA-256
`eb5aebde5123541c0ff8765c2eb70e45a39962e6d4732af2f6d22fbf596e7506`),
the installed ModMode source hash, a virgin zero-force/velocity state, stable
zero adaptive history and no running physics. Its live hook also checks the
one-point QSA axes, dimensions, source profile, and the native 1,760-byte
compact lookup record against the selected source legacy record (SHA-256
`1c57c5693b4a5f41fb0c0602754af4820f2c97a2aefe26a0edae82b90c315d25`).
The latter check is specifically needed because the on-disk legacy record is
15,872 bytes; ModMode's reader compacts it before QSA uses it.

Run only against a fresh idle tTool process with the exact diagnostic file
loaded, after checking the native profile and before Run Automated starts:

```powershell
python tyres/tools/capture_rf2_sport_qsa_matrix_probe.py <verified-pid> 'C:\Program Files (x86)\Steam\steamapps\common\rFactor 2\pTool\sp1.tgm' --out tyres/output/reconstruction/sport225-onepoint-native-matrix-<run-id> --timeout 900
```

The script prints `ARMED` only after those gates pass. Start Run Automated
separately in tTool, then stop it after packet capture or timeout. The output
requires a successful native case-4 return, checks packet hashes/ranges,
condition (335,425 Pa absolute, 353.15 K, zero rotation) and same-return
matrix/lookup identity. The captured matrix validates this diagnostic
operating point only. It does not prove original-grid parity, long-term
force behavior or physical validity. The source TGM's original checksum is
not used as a validity claim for the shortened legacy diagnostic.

## Native completion and same-record algebra

Run output: `tyres/output/reconstruction/sport225-onepoint-native-matrix-20261130/`.
The completed native case-4 return at grid index 0 produced all 36 row-major
compliance-matrix values and all 12 packed inverse values. It used 335,425 Pa
absolute pressure, 353.15 K, zero angular speed and 11,956 state nodes. The
raw packet SHA-256 is
`b3166b7d90ebfd4e591bb083e549a3370543ce7a3c4af02dfad82f544a61e821`.
The recorder verified the exact compact legacy source record against the
loaded native lookup before the run, and `matrix-ranges.json` binds matrix,
header and state to one case-4 return.

The following command recomputed the inverse from those 36 native matrix
values:

```powershell
python tyres/tools/audit_native_qsa_matrix.py tyres/output/reconstruction/sport225-onepoint-native-matrix-20261130
```

All 12 resulting
header differences are exactly zero in double precision; the maximum
identity residual is `3.8706584228150895e-18`. This directly verifies the
captured matrix-to-stored-header algebra for this point. Three targeted
offline recorder tests and Python syntax compilation also pass.

## Comparison with original Sport lookup record 28

The source legacy record and the new run share the selected axes, but their
computed fields differ. Source header K00 is `477522.1870761241` versus
native `479455.74441574625`; K11 is `2026659.3415856913` versus native
`1963656.2638354788`. The source baseline X is
`9.841845639279197e-06` m versus native `9.876542536343862e-06` m.
Completing the source's 12-field inverse with the established native block
pattern and inverting it yields diagonal C values
`(2.094769222679368e-06, 4.934533533460919e-07,
4.93453353346092e-07, 7.738966629966032e-06,
2.2999450440461323e-05, 2.299945044046132e-05)`.
The captured native diagonal is
`(2.086402929716259e-06, 5.092807164952667e-07,
5.092807164952667e-07, 7.69027226818519e-06,
2.116717007794513e-05, 2.116717007794513e-05)`;
the largest diagonal relative difference is 7.97%.

Thus this run verifies construction and inversion at the diagnostic point,
while exact reproduction of the original stored record remains unproven. The
stored source record does not contain its solver history, so this comparison
alone does not identify which upstream initialization or convergence choice
causes the difference. It also does not validate physical force behavior,
the complete lookup grid or PatchV1.
