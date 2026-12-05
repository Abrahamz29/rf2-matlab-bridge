# MATLAB diagnostic bundle transport

Local source, 2026-12-05:
`tyres/output/reconstruction/sport225-export-matlab-transport-fixture-20261205/manifest.json`.
The fixture explicitly declares `fixture_only=true`: it repeats one real
Source Case1 R/D under all eleven case names to test transport, and proves no
Case7–10 solver completion. Lookup words retain the one-point diagnostic
negative quiet-NaN volume coefficients at zero-based indices 9, 10 and 11.

`tyres/matlab/functions/rf2SourceDiagnosticBundleRead.m` validates schema,
diagnostic scope, names, SHA-256, byte lengths and little-endian arrays. It
returns Lookup 1×220 double, Patch R 11×16 double, Patch D
11×49×12×13 single in case/node/depth/circumference order. The three
Lookup NaNs must have exact word `fff8000000000000`; all other values must be
finite. Its `runtimeSafe=false` output prevents treating the one-point NaN
Lookup as a usable runtime table.

`rf2SourceDiagnosticBundleSmoke.m` saves these arrays to MAT v7, loads them
and compares every double/single word. MATLAB R2025b run:

```powershell
$env:MATLAB_PREFDIR=(Join-Path (Get-Location) 'tyres/output/matlab-prefdir')
matlab -batch "addpath('tyres/matlab/functions'); rf2SourceDiagnosticBundleSmoke('tyres/output/reconstruction/sport225-export-matlab-transport-fixture-20261205');"
```

Result: shapes 1×220, 11×16, 11×49×12×13; all file hashes accepted;
negative quiet-NaN slots accepted; MAT word roundtrip exact; reported
`fixture_only=true`, `diagnostic_only=true`, `runtime_safe=false`. MATLAB
required access to installed MathWorks services; the sandboxed attempt
stopped at service error 5202 before running code, and the approved local
batch run passed. A future complete eleven-case Source bundle must be tested
separately; this fixture is transport evidence only.

The final Python-exporter transport fixture
`sport225-exporter-transport-fixture-v3-20261205` was also checked in MATLAB
R2025b. It adds `files.tgm`, whose SHA and byte count the reader verified;
the same shapes, negative NaN bits, case names and MAT word roundtrip passed.
The container retains the original gMa signature as its first line. A later
review of `export_sport225_source_diagnostic_bundle.py` tightened Source
lineage gates: generic integrated R/D is limited to Cases0/1, Cases2–6
require the checked representative/derived certificate chain, cold generic
Cases7–10 are rejected, and an eleven-case export with the old cold Lookup is
rejected. The partial Cases0–6 inventory still lists Cases7–10 missing; no
warm solver result or Source-only completion is claimed.
