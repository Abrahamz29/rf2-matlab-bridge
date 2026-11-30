# Sport225 Case 3: solved Fy state to compliance matrix

Compared 2026-11-30 against the same-return native Case-3 packet in
`tyres/output/reconstruction/sport225-case3-fy-linked-20261130-1955`.
The packet SHA-256 is
`77be3386030a185e4bf9d02d3a65908336933b88e843d7b9bb8d665321e355b4`;
its manifest SHA-256 is
`a5ce473398bd425889fc5d87a9a5a1d8fa30dadd444fce6dda619ec65aae823a`.
The source TGM SHA-256 is
`eb5aebde5123541c0ff8765c2eb70e45a39962e6d4732af2f6d22fbf596e7506`;
the installed ModMode PE SHA-256 is
`0a4ef600332836a269c0ccdb2a293f018bc3d9ed3d3e48ac07584edb4e938460`.
The native force criterion passed after 12,400 full-state steps; see
`sport225-case3-fy-linked-native-result-20261130.md`.

`audit_sport_case3_matrix_from_state.py` reads all 11,956 solved node
positions and masses from that packet. It rebuilds the ring center and
rotation with the source TGM's ring weights, the observed profile, and the
installed build's checked CRT angle/sine/cosine behavior. With
`F = 40 * TotalMass`, the Fy row is
`(Cy/F, Cz/F, Ry/F, Rz/F)` at row-major indices `7,8,10,11`;
the symmetric Fz row is
`(-Cz/F, Cy/F, -Rz/F, Ry/F)` at `13,14,16,17`.
All **8/8 binary64 matrix fields match bitwise**, with maximum absolute
error zero. The source ring center is
`(9.864871146459273e-6, 2.3042407489543647e-4,
-1.8637246890177573e-11) m`; its Y/Z rotation is
`(-1.1157088528814335e-5, 1.0571404637268232e-7) rad`.

Reproduce without a native process:

```powershell
python -B tyres/tools/audit_sport_case3_matrix_from_state.py tyres/output/reconstruction/sport225-case3-fy-linked-20261130-1955 tyres/scenarios/qsa_matrix_validation/sport225_onepoint_legacy.tgm 'C:\Program Files (x86)\Steam\steamapps\common\rFactor 2\Bin64\rFactor2 Mod Mode.exe' --out FRESH_REPORT.json
```

The retained local comparison is
`tyres/output/reconstruction/sport225-case3-fy-observer-comparison-20261130-1955.json`.
This verifies **reduction of native solved nodes to the matrix**, not
independent convergence of the Case-3 Fy structure. The native input state
and profile are explicitly retained inputs; source-only Fy dynamics and
subsequent full-record generation remain open.
