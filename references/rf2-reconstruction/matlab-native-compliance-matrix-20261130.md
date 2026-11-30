# MATLAB inversion of a captured native QSA matrix

Checked 2026-11-30 in MATLAB R2025b Update 5 (`25.2.0.3177638`) against the
completed Sport225 one-point native case-4 packet in
`tyres/output/reconstruction/sport225-onepoint-native-matrix-20261130/`.
That packet is bound to the `sp1.tgm` SHA-256
`eb5aebde5123541c0ff8765c2eb70e45a39962e6d4732af2f6d22fbf596e7506`;
its raw matrix packet SHA-256 is
`b3166b7d90ebfd4e591bb083e549a3370543ce7a3c4af02dfad82f544a61e821`.
See `sport225-onepoint-native-matrix-route-20261130.md` for the native capture
gates and the Python same-record audit.

`tyres/matlab/functions/rf2NativeComplianceSmoke.m` reads the native
`observation.json`, validates the completed case-4 scope and dimensions,
reconstructs the row-major 6×6 matrix and applies
`rf2ReconstructedComplianceInverse`. All **12/12 stored inverse header values**
match the native binary64 words exactly. The smoke returned exit code 0:

```powershell
$env:MATLAB_PREFDIR=(Join-Path (Get-Location) 'tyres/output/matlab-prefdir')
matlab -batch "addpath('tyres/matlab/functions'); rf2NativeComplianceSmoke('tyres/output/reconstruction/sport225-onepoint-native-matrix-20261130/observation.json');"
```

Result: `{"test_id":4,"grid_index":0,"exact_binary64_header_values":12}`.
The local preference directory avoids a sandbox write failure. An earlier
license-service error cleared on retry; the passing run above used MATLAB,
not Octave. Octave 10.1 produced four tiny last-bit differences and is not
used as the exact-parity oracle.

This verifies the matrix-to-stored-header algebra for one native condition.
It does not prove that the independent source solver produced the 36 native
matrix entries or converged across the full lookup grid.
