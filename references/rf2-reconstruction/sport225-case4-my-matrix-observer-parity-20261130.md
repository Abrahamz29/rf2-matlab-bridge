# Sport225 Case 4: My matrix rows from solved native nodes

Checked 2026-11-30 with local ModMode one-point packets
`tyres/output/reconstruction/sport225-onepoint-native-matrix-20261130/`
and `sport225-onepoint-native-matrix-repeat-20261130/`, the pinned one-point
Sport225 TGM and SHA-gated installed ModMode executable. The isolated audit
is `tyres/tools/audit_sport_case4_matrix_from_state.py`. It validates each
packet and manifest, reads all 11,956 solved node positions/masses from the
Case-4 return, applies TGM ring weights/reference geometry, and uses the
bounded CRT `atan2` plus section sin/cos helpers. **Native solved nodes are
inputs**; this is an observer/reduction check, not an independent Case-4
structural solution.

The source reduction reproduces all **8/8** Case-4-derived 6x6 compliance
entries bitwise in both distinct native invocations. These are row-major
indices `25,26,28,29,31,32,34,35`: My and symmetry-generated Mz rows in
response columns y,z,ry,rz. The first row values are
`(-2.284600728252029e-08, -2.8275065838899273e-10,
2.116717007794513e-05, 2.7826428879237867e-12)` in the native column
order. Translation entries have units m/(Nm), rotation entries rad/(Nm).
The other row follows the native sign/permutation rule and is also bitwise
equal. Packet SHA-256 values were `b3166b7d90ebfd4e591bb083e549a3370543ce7a3c4af02dfad82f544a61e821`
and `86f7a5f7034509ee21382086a0dea5e986469427bdf2a93afdf6e9525c595e57`.

Together with the earlier 36/36 observer/reduction result after Cases 1–2,
this proves the X-row observations and My/Mz rows from retained solved
states. The **Case-3 Fy solved state was not retained** in the Sport225
packets found here. Its eight Fy/Fz entries cannot be independently
recomputed from solved nodes; copying them from the final native matrix
would be circular. The complete 6x6 matrix observer/reduction path therefore
remains unverified for Case 3 until a same-return state is captured.

Reproduce the two checks:

```powershell
python -B tyres/tools/audit_sport_case4_matrix_from_state.py tyres/output/reconstruction/sport225-onepoint-native-matrix-20261130 tyres/scenarios/qsa_matrix_validation/sport225_onepoint_legacy.tgm 'C:\Program Files (x86)\Steam\steamapps\common\rFactor 2\Bin64\rFactor2 Mod Mode.exe'
python -B tyres/tools/audit_sport_case4_matrix_from_state.py tyres/output/reconstruction/sport225-onepoint-native-matrix-repeat-20261130 tyres/scenarios/qsa_matrix_validation/sport225_onepoint_legacy.tgm 'C:\Program Files (x86)\Steam\steamapps\common\rFactor 2\Bin64\rFactor2 Mod Mode.exe'
```
