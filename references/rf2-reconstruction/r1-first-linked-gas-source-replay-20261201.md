# R1 first linked realtime gas update: source replay

Checked 2026-12-01 with
`tyres/tools/compare_r1_first_gas_trajectory.py`. Raw same-process input and
exit packets are in
`tyres/output/reconstruction/r1-first-thermal-trajectory-20261201-run1/`;
the detailed report is
`tyres/output/reconstruction/r1-first-gas-trajectory-comparison-20261201-validated.json`.
The recorder revalidates all 25 packet hashes, allocation pointers, phase
order, ModMode SHA-256
`0a4ef600332836a269c0ccdb2a293f018bc3d9ed3d3e48ac07584edb4e938460`,
and R1 TGM SHA-256
`df045992c91ef8b4a930b77081d1c87b0a857bf767910ddc573de2ada73655e1`.

The source TGM produces all six prepared gas-Cp axis/value pairs: 18/18
binary64 scalars match the vectors recorded at this gas entry, byte for byte.
The source molar-mass reciprocal is `34.51846738004833`, also bitwise equal to
runtime offset `+0x1268`. The incoming gas state, carcass temperature
`298.15000000000003 K`, zero contact load and old angular speed come from the
same runtime invocation. In particular, squared speed is formed from the
**runtime-entry** angular velocity and equals `1049.0255536068448 rad²/s²`;
the angular velocity visible at gas entry has already changed. The current
volume descriptors have grid counts 5×3×4 and captured boundary controls
`(1,0,1,1)` on all three axes. The Cp boundary controls are
`(1,-FLT_MAX,1,FLT_MAX)`.

The 60×52 float32 volume table comes from the pinned TGM's stored LookupV2
via the existing source converter. Its packed SHA-256 is
`5d67224e44ae3380a66e39876ebee5646e3d008f01aa671c243ec0ba548b3518`.
That complete table was previously checked 3,120/3,120 against a separate
native R1 invocation
(`r1-source-runtime52-full-table-parity-20261130.md`). This first-step
recorder captured the table pointer, dimensions and boundary policies, **but
not the table or axis-record payloads**. Thus using the source table and TGM
axis values here is a cross-invocation input, not a new same-process table
comparison.

With these inputs, the unchanged `runtime_gas_pressure.update_gas_pressure`
and `lookup_runtime.interpolate_coefficients` perform nine volume queries.
The final volume `0.02423436026050665 m³`, gas temperature
`298.1056331063041 K`, absolute pressure `251194.073425222 Pa`, and
unchanged amount `2.4560436592588992 mol` are **4/4 bitwise equal** to the
native gas-leave packet. This establishes this gas phase for the measured
inputs. It does not derive the preceding rigid motion, initial gas state,
stored LookupV2, or a heat/wear/contact trajectory from only TGM and controls.

Reproduce from repository root:

```powershell
python -B tyres/tools/compare_r1_first_gas_trajectory.py
```

Local sources only: the pinned R1 TGM, the retained ModMode phase packets,
`tyres/reconstruction/runtime_gas_pressure.py`,
`runtime_source_gas_cp.py`, `runtime_source_gas_factor.py`,
`lookup_runtime.py`, and the earlier full-table comparison cited above.
