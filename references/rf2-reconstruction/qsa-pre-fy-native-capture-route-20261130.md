# Native intermediate matrix after Mx

Local code/static evidence, 2026-11-30. The installed ModMode `0x14099f260`
source export is `tyres/output/reconstruction/modmode-runtime/0x14099f260.c`.
On successful structural test 2, it has written the Fx and Mx coefficients
`C00`, `C03`, `C30`, `C33` into the six-by-six QSA matrix at `qsa+0x2b8`.
Its reset initialized the remaining entries as identity. The native caller
performs six solves and stores the twelve selected inverse fields after each
completed structural test. It writes Fy and My coefficients only after their
own successful tests 3 and 4, respectively. An intermediate test-2 packet can
therefore validate the pre-Fy stages, but it cannot be called the final
structural matrix.

`tyres/tools/capture_rf2_qsa_pre_fy.py` is a separate, opt-in, read-only
recorder. It reuses the exact one-point R1 diagnostic TGM identity, idle virgin
snapshot, live QSA axis gates, process hash and one-shot native hook from
`capture_rf2_qsa_matrix_probe.py`. The selector is restricted to test ID 2,
with return value 1. The retained packet contains the same-return QSA header,
full state/profile, mass, lookup record and adaptive history. Its decoder
checks byte hash, ranges, QSA/controller, source profile, dimensions, operating
point, the four possibly changed matrix positions and the stored inverse
fields. The decoded report includes the maximum absolute difference between
the native stored twelve inverse values and the reconstructed six-solve result.
No artificial Fy/My result is inserted.

Run only on a fresh tTool process with the exact matching-lookup diagnostic
TGM loaded, before Run Automated starts:

```powershell
python tyres/tools/capture_rf2_qsa_pre_fy.py <verified-pid> 'C:\Program Files (x86)\Steam\steamapps\common\rFactor 2\pTool\r1d.tgm' --out tyres/output/reconstruction/r1-onepoint-pre-fy-<run-id> --timeout 900
```

Start Run Automated in tTool only after the recorder prints `ARMED`. The
prepared route originally inherited two case-4-only gates: the full-state flag
and the transport's test-ID check. Two fresh diagnostic runs reached case 2
but failed these gates before a packet was saved. The corrected route requires
the case-2 axisymmetric flag and explicitly passes test ID 2 to the transport;
its default remains case 4.

A third fresh process (PID 45240) loaded the hash-pinned `r1d.tgm`. The
recorder retained one successful same-return case-2 packet under ignored
`tyres/output/reconstruction/r1-onepoint-pre-fy-20261130-final/`: 5,153,584
raw bytes, SHA-256
`16aef85e277df0404beedaa028ce3a4cec77f406b1077b9e54735160c5d89fab`.
The QSA condition was 311,325 Pa absolute pressure (=210,000 Pa gauge),
348.15 K and zero rotation. The four non-identity row-major C entries are:

| Entry | Native value |
| --- | ---: |
| C00 | 1.939548063625703e-6 |
| C03 | 1.1421760434838317e-7 |
| C30 | 6.739040395824234e-8 |
| C33 | 5.146565145373639e-6 |

All other entries retain the native reset identity values. The twelve stored
inverse fields have maximum absolute difference **0** from an independent
six-solve inverse of this intermediate matrix. The packet source SHA is
`0a4ef600332836a269c0ccdb2a293f018bc3d9ed3d3e48ac07584edb4e938460`;
the diagnostic TGM SHA is
`5f5edf9455e58bb2514d9a3bd6080110b41744817c17684b0964d9a6cfddba0f`.
The manifest repeats the validated raw SHA and decoded values. Run Automated
was stopped after capture. Existing original-TGM record-28 inverse analysis
in `r1-stored-matrix-analysis.md` remains a separate conditional
reconstruction, not a same-epoch measurement of this diagnostic run. A final
native 6×6 matrix still requires successful Fy and My tests.

If a decoder check fails after `matrix.bin` and `matrix-ranges.json` are
retained, `--decode-existing` validates and finalizes those same bytes without
starting another native run. The pressure gate uses the QSA's absolute
pressure at `+0x48`, while the TGM axis stores gauge pressure.
