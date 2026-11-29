# Native PatchR midpoint correction

Inspected 2026-11-29. Local source: retained ModMode
`tyres/output/reconstruction/modmode-runtime/0x14099f260.c`, SHA256
`428849b4c1896996d6bdd6a348f3b82fc0e8e1f817ce3c22b923895029a688fb`,
approximately lines 1060–1221. The executable identity is described in
`modmode-runtime-capture.json`. This is a static code reconstruction, not a
fresh native PatchR comparison.

For each Patch case, the code copies 16 doubles from its first of ten test
records (stride 0xb8) to the case's 128-byte R block. Test-record vectors
at offset +0xa0 have 0x1a0-byte records. Let their count be n. The source
reads double +0xc0 from records `(n-1)//2` and `n//2`, then averages them
to obtain `x0` for test0 and `x9` for test9. For odd n, both indices coincide.

Only when `x9-x0>0`, it computes:

```
inv = 1 / (x9-x0)
R14 = (test9[0]-test0[0]) * inv
R15 = (test9[6]-test0[6]) * inv
R0  = test0[0] - x0*R14
R6  = test0[6] - x0*R15
```

Otherwise R0, R6, R14 and R15 retain the first test's copied values.
All other copied slots remain unchanged until the already reconstructed
four-point contact-load/volume solver overwrites R10..R13. The implementation
is `patch_r_from_test_records` in `qsa_volume.py`. Tests cover even/odd center
pairs, both branches and the combined volume fit.

The physical interpretation of R0/R6/R14/R15 is not inferred from this
arithmetic alone. The ten native test records and their center-state vectors
for a newly calculated R1 case have not been captured, so this does not
validate a generated PatchV1 block. The 11-case D contact fields and all
P/T/omega² lookup records remain separate required work.
