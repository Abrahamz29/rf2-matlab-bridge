# Packed triangular factors for Patch continuation

## Four physical endpoints

The isolated CPU trial started from the newly solved, C-confirmed Sport225 MID equilibrium at deflection level 5. It computed the ordinary colored finite-difference Jacobian in double precision and factorized the symmetrically reordered matrix with SuperLU. The two triangular factors retain their complete symbolic structure. Their off-diagonal coefficients are stored in IEEE binary16 after normalizing the upper columns by their actual diagonal. The column and row permutations and double inverse diagonal are retained. Before applying the factor, one working window expands the binary16 coefficients to binary32. The triangular solve accumulates in binary64. Static residuals, contact, rotations, Newton acceptance and the subsequent 100 integration steps always use the target's full double-precision native C routines.

| Actual target, same depth | Restore (s) | Correct (s) | C100 (s) | Target force calls before C100 | C100 residual (N) | Δ normal force vs converged ordinary C (N) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Lower pressure | 0.0512 | 0.0773 | 0.1658 | 6 | 0.000220 | −0.24036 |
| Lower temperature | 0.0492 | 0.0540 | 0.1650 | 5 | 0.000355 | +0.19626 |
| Lower angular speed | 0.0539 | 0.0918 | 0.1682 | 7 | 0.0000665 | −0.24146 |
| Higher angular speed | 0.0503 | 0.0676 | 0.1659 | 6 | 0.000339 | +0.23135 |

All gates used the target threshold of 0.019311 N and the admitted target's original adaptive history. Restore, correction and C100 together took 0.268–0.314 s per target, excluding shared input preparation, native binding, checkpoint writing and observation. The anchor's exact LU construction plus compression took 0.874 s after assembling the physical tangent. The four converged ordinary counterparts used 13,600, 13,200, 13,600 and 13,300 steps. Compared with those endpoints, all four contact masks matched. Maximum absolute differences were 8.52e−10 m³ volume, 1.26e−5 Nm for any contact moment component, 0.00983 N single-node normal force and 1.77 µm node displacement. These measurements cover four normal-load equations.

## Memory and alternatives

For the freshly solved 110-case Sport225 chronology, all ten unloaded MID depth levels yielded equal lower index arrays and equal upper index arrays under the selected ordering. The audit verified each terminal report through the completed 110-report digest chain, checked the state against its manifest, and matched the actual fixed-coefficient digest before recomputing that level's tangent. The two layouts totalled 52,052,024 bytes. Each level required 26,456,424 additional bytes for its values, permutations and inverse diagonal. Ten levels therefore used 316,616,264 bytes in the archive and 368,381,336 bytes (351.3 MiB) including one active decode window. These are array payloads. Graph construction, exact factorization, conversion scratch, prepared native cases and the Python process require additional memory.

Share a layout only after checking both compressed-column pointers and row indices, including their order. A different layout requires its own arrays. Without sharing, the ten measured factors would need 785,084,480 bytes before activation, or 836,849,552 bytes with one expanded window. As a smaller alternative, store the reordered unfactored CSC matrices and refactor only the selected entry. Those matrices used 18,010,132 bytes each in binary64 or 12,054,580 in binary32. On six actual pressure variants, restoring an exact binary64 LU that way, binding the target, correcting and confirming in C took 1.053–1.509 s (median 1.193). Binary32 LU with the same full-precision physical checks took 0.894–1.288 s (median 0.946). All 12 trials passed C100.

Earlier dropping during factorization gave a different result. On four genuine equations with two incompletely factorized binary32 SuperLU matrices (`drop_tol=1e-4`, `fill_factor=2.5` or `4`), none of eight trials passed within the 0.75 s inverse-secant and 2 s Krylov correction budgets. The retained factors had 3.58–5.70 million entries. This rules out those settings and budgets for that workload.

## Reproduce

Use the [original experiment's export procedure](README.md#reproduction) to create the scenario inputs and independent completed C endpoints. Build the small triangular apply kernel into the experiment output directory using a Windows x64 GCC toolchain. The ordinary core and static-force sidecar retain their normal source and artifact verification. The local research DLL is explicitly selected only by this script.

```powershell
$lab = 'references/rf2-reconstruction/patch-solver-continuation-20261206'
gcc -std=c11 -O3 -fno-fast-math -ffp-contract=off -shared "$lab/apply_triangular.c" -o "$inputs/triangular.dll"
python "$lab/packed_probe.py" --dll $solveCore --triangular "$inputs/triangular.dll" --inputs $inputs --tgm $sourceTgm --base 5 --targets 15 35 55 65 --out "$inputs/packed-replay.json"
```

Local test sources and raw outputs are `tyres/output/patch-continuation-study/half_portable.py` / `packed-half.json`, `verify_patterns.py` / `packed-layouts.json`, `csc_window.py` / `csc-window.json`, `ilu_window.py` / `ilu-window.json`, and the separately rerun portable checker output `packed-portable-replay.json`. The latter includes each lazy restore in its correction time and reports the measured activation times separately.

The packed-factor comparison covers Sport225. The 210-section R1 mesh exceeds the current full sparse factor storage limit. The separate continuation experiment showed drive-response differences across its full grid. Validation across constructions and the 43.22 s cold-build target remain open.
