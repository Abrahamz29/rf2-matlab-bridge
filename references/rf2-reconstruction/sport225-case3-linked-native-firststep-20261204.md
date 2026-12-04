# Sport225 Case 2 → Case 3: linked native matrix and first 3D step

Captured 2026-12-04 in one fresh ModMode tTool process under
`tyres/output/reconstruction/sport225-case3-linked-firststep-20261204-run1/`.
The independent offline validator in
`tyres/tools/capture_rf2_sport_case3_firststep.py` reopens all packets,
verifies their SHA-256 values, process/QSA/controller/thread identity,
dimensions, allocation and getter chronology, and recomputes Case-2
convergence from stored native force vectors. The installed PE SHA-256 is
`0a4ef600332836a269c0ccdb2a293f018bc3d9ed3d3e48ac07584edb4e938460`;
the pinned one-point Sport225 TGM SHA-256 is
`eb5aebde5123541c0ff8765c2eb70e45a39962e6d4732af2f6d22fbf596e7506`.

The native sequence passed Case 0 at 20,000/display 20 and Case 1 at
48,000/display 69 before Case 2. Case 2 genuinely completed at 30,000 local
steps/global counter 98,000; its force residual is
`0.00016560232559769636 N`, below the
`0.00019311250722447982 N` threshold. At that return, an additional
same-callback `QSA+0x2a0..0x3d7` packet contains the full 6×6 compliance
matrix. Its row-major `C[3,0]` and `C[3,3]` are respectively
**`5.262657077345896e-08`** and **`7.69027226818519e-06`**. Both match the
earlier separate native structural capture bitwise. This capture now directly
contains these fields in the same process as the following Case-3 step;
the prior Case-2 success recorder lacked that matrix range.

| Phase | QSA test ID | QSA step | Global scheduler | Display | Cumulative getters |
| --- | ---: | ---: | ---: | ---: | ---: |
| Case-3 setup exit | 2 | −1 | 98,000 | 101 | 198 |
| Case-3 first 3D integration entry | 3 | −1 | 98,000 | 101 | 198 |
| First integration exit | 3 | 0 | 98,000 | 101 | 198 |
| Next scheduled entry | 3 | 0 | 98,001 | 101 | 198 |

Two UI getters run **after** Case-2 success under the old test ID 2 at
display 101 and counter 98,000. No getter occurs between Case-3 setup and
the first integration. The setup and first entry have identical full
11,956-node state hashes and identical selected-bulk hashes. Exit and next
scheduled entry likewise have identical node and selected-bulk hashes; the
adaptive scheduler increments between them. The 36 captured matrix doubles
are bitwise unchanged through setup and the first integration entry.

Case 3 switches QSA mode to full 3D (`QSA+0x00=0`). Its applied load is
`Fy=452.45002889791925 N = 40×11.311250722447982 kg`; the other force
components and all applied torque components are zero. The first step's
native node state is a new oracle for the independent nonaxisymmetric source
solver. This capture does not establish source Case-3 first-step or later
convergence parity by itself.

Revalidate from repository root:

```powershell
python -B -c "import sys,json,pathlib; sys.path.insert(0,'tyres/tools'); from capture_rf2_sport_case3_firststep import validate_capture; p=pathlib.Path('tyres/output/reconstruction/sport225-case3-linked-firststep-20261204-run1'); d=validate_capture(p,json.loads((p/'before.json').read_text())); print(d['case2_matrix_c_3_0'],d['case2_matrix_c_3_3'],d['case3_phases'])"
```

Sources are the local native packets and project reconstruction code. No
external source was used.
