# Sport225 ring rotation: CRT atan table closes early matrix parity

Checked 2026-11-30 from local ModMode function decompilations
`tyres/output/reconstruction/modmode-runtime/0x1400b6840.{c,asm}` and
`0x14055df6c.c`, the installed executable
`C:/Program Files (x86)/Steam/steamapps/common/rFactor 2/Bin64/rFactor2 Mod Mode.exe`
(SHA-256 `0a4ef600332836a269c0ccdb2a293f018bc3d9ed3d3e48ac07584edb4e938460`),
and retained Sport225 native structural Case-0-to-2 return packets in
`tyres/output/reconstruction/sport225-case0-firststeps-combined-20261130-pid46568/`.
No network or external analysis service was used.

The ring observer at `0x1400b6840` calls ModMode's `0x14055df6c` for six
projected `atan2` values per node. For ordinary finite ratios above 1/16,
that routine uses a 241-entry high/low arctangent table at VAs
`0x140eef8c0` and `0x140ef0050` (indices 16..256), a denominator split,
and a cubic correction. Its quadrant reconstruction uses separately rounded
pi and pi/2 constants. `tyres/reconstruction/qsa_native_crt_atan.py`
reproduces this **table branch** and reads the numerical table from the
SHA-gated local PE at analysis time. It does not commit extracted PE bytes.
The existing `qsa_native_crt_trig.sin_cos` supplies the section sin/cos pair.

On the same native solved Case-0-to-2 node states, the isolated audit
`tyres/tools/audit_sport_early_matrix_crt_atan.py` now reproduces the stored
baseline X ring rotation **bitwise**, and the 6x6 compliance matrix after
Case 1 and after Case 2 at **36/36 binary64 fields each**. Previously, Python
`math.sin/cos/atan2` produced 35/36 and 34/36 fields respectively; native
section sin/cos alone gave 35/36 and 35/36. The test uses native solved node
states as inputs, so it validates the observer and reduction arithmetic,
not independent structural convergence or the later matrix rows.

The helper deliberately delegates zero arguments, ratios at most 1/16,
subnormal denominators and exceptional values to Python `math.atan2`.
Those paths were not reconstructed or directly sampled as standalone native
function returns. The complete output parity for these particular captured
states does not make the helper a general bit-exact CRT `atan2` implementation.
The source observer remains unchanged; this audit temporarily substitutes
the bounded functions only inside its own process.

Reproduce against the installed build:

```powershell
python -B tyres/tools/audit_sport_early_matrix_crt_atan.py tyres/output/reconstruction/sport225-case0-firststeps-combined-20261130-pid46568 tyres/scenarios/qsa_matrix_validation/sport225_onepoint_legacy.tgm 'C:\Program Files (x86)\Steam\steamapps\common\rFactor 2\Bin64\rFactor2 Mod Mode.exe'
```
