# Fixed-control Patch continuation, 2026-12-06

This CPU experiment reduces the number of regular integration steps for a full two-layer tyre mesh. It runs outside the production builder. Each published experimental endpoint passed one independent 100-step ordinary C workspace with that target's original numerical controls, adaptive history, actual loads and freshly evaluated rotations. Each target has its own pressure, material, angular speed and plane. A previous factor supplies search directions only.

## Measured Sport225 endpoints

The anchor started from the 11,956 undeformed nodes built from the uncalculated TGM's geometry. The test parameters, plane and controller came from a previously completed and authenticated structural/Patch run. The older Patch endpoints supplied independent comparisons after the candidate gates. This is a fixed-control solver experiment. It does not time the preceding structure build, serial propagation of histories through 110 new tests, checkpoint publication or drive-response validation.

| Condition | Ordinary steps | Candidate C steps | Numerical solve (s) | Δ normal force (N) | Δ volume (m³) | Largest absolute moment component difference (Nm) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| MID, depth 5, fresh anchor | 12,900 | 100 | 5.579 | +0.03159 | −1.176e−9 | 2.28e−6 |
| Lower pressure, same depth | 13,600 | 100 | 0.089 | −0.24036 | +8.523e−10 | 1.28e−5 |
| Lower temperature, same depth | 13,200 | 100 | 0.066 | +0.19635 | +6.764e−10 | 7.85e−7 |
| Lower speed, same depth | 13,600 | 100 | 0.099 | −0.24146 | +5.017e−10 | 1.16e−5 |
| Higher speed, same depth | 13,300 | 100 | 0.081 | +0.23151 | +5.891e−10 | 7.70e−6 |
| MID, depth 6, same depth-5 factor | 14,700 | 100 | 1.039 | −0.09310 | +1.679e−9 | 5.82e−6 |
| MID, depth 7, same depth-5 factor | 15,000 | 100 | 2.160 | +0.02138 | +1.338e−10 | 6.85e−4 |

The largest difference in individual contact force was 0.01025 N across these seven endpoints. The loaded node masks matched in all seven. Position differences were at most 1.77 µm. Moments are summed contact moments about the axle origin, computed from the actual per-node locations and normal forces. The JSON from a reproduction also reports contact counts, integrated and RMS nodal force differences and each signed moment component. The samples quantify the measured endpoint differences. Release requires comparison over the full build.

The cold anchor used 0.150 s to prepare inputs, 0.285 s and 19 native force calls for the Fourier/contact inverse, then 439 target force calls including the final static check. Its C pilot took 0.166 s. At this confirmed state one colored sparse tangent cost 0.269 s for its graph, 0.321 s for finite differences and 0.462 s for LU. Its 93 native calls include a centered directional check (relative error 2.79e−6). The four same-depth variants needed 5–7 target calls each including a separate initial metric in the measurement script, followed by 0.152–0.169 s for each C pilot. The reusable runner omits that duplicate initial metric.

At the next depths, plain inverse-secant updates failed their target-force line search. Direct target-equation Newton–GMRES with the same depth-5 factor needed 55 and 111 calls including the initial metric, plus C pilots of 0.173 and 0.167 s. Those two numerical timings exclude the rejected secant attempt. The runner below automatically tries secant first and includes its cost on rejection. No sparse factor was rebuilt in these six target tests. The regressions used NumPy 2.5.5 and SciPy 1.18.1 with single-thread BLAS, six physical C workers and a Windows x64 process. Wall times are single measurements.

## Other construction

On the 210-section, 69-profile R1 205/50-R15 (86,940 DOFs), the Fourier/contact inverse occupied 56.04 MB of persistent arrays, excluding transient work and the active-contact solve. It exploits a cylindrical approximation to the free carcass and adds the geometric active-contact spring correction. The optional full sparse factor exceeds the existing 512 MiB estimated-storage gate for this mesh.

For the actual prescribed −5,000 N target, a zero-prescribed-load auxiliary anchor took 0.502 s for its 19-call Fourier setup, 7.613 s for 11 Newton iterations and 341 target force calls, then 0.445 s for its C pilot. Starting there, the full-load equation took 0.509 s for its 19-call Fourier setup, 20.128 s for 22 iterations and 861 target force calls, then 0.467 s for its C pilot. Each pilot adds one independent static assembly before the 100 C steps. The full-load native residual was 0.004981 N at a threshold of 0.016410 N. The pristine ordinary comparison reached its 60,000-step limit at 2.11208 N after 295.25 s. A converged ordinary R1 endpoint for this case is outstanding. These R1 timings describe the larger-mesh experiment in the local raw logs; the portable procedure below reproduces the fresh-anchor and shared-factor Sport experiment.

The portable runner also exercised genuine R1 MID/test 2, using its original TGM parameters and solved structural profile to place the plane. The cold Fourier setup took 0.557 s, Newton took 7.830 s (307 target calls before confirmation), and the native C pilot took 0.457 s. Its residual was 0.000949 N with 237 loaded nodes and 2,642.10 N normal force. A paired ordinary endpoint was unavailable for this case.

A previous, separately implemented Sport195 case reached a regular endpoint after 16,600 C steps. Its sparse candidate differed by 4.68 N and 0.00612 Nm about Z. That comparison used its stored structural profile to set its contact plane. [Earlier Sport195 paired observations](../generic-patch-static-parity-20261206.json)

## Reproduction

Run from the repository root in an environment with NumPy and SciPy. The interpreter uses the active environment and its standard PYTHONPATH. A working native installation needs the authenticated ordinary core with its build manifest, the static-force sidecar with its own manifest, and the project's standard bulk and force libraries. These are produced by the repository's [native builder](../../../tyres/tools/build_rf2_native_core.py). Supply a completed ordinary grid job, its admitted core, and a core with the verified static sidecar. The two paths may be identical.

```powershell
$study = 'references/rf2-reconstruction/patch-solver-continuation-20261206/study.py'
$inputs = 'tyres/output/patch-continuation-inputs'
$run = (Get-ChildItem -Directory tyres/output/target43-reference-3e2bc9e/jobs | Select-Object -First 1).FullName
$runCore = 'tyres/output/target43-reference-3e2bc9e/core/rf2_native_core.dll'
$solveCore = 'tyres/output/fast-43s-production/native-construction/rf2_native_core.dll'
$sourceTgm = (Get-Content -Raw (Join-Path $run 'structure.json') | ConvertFrom-Json).sourceTgm
foreach ($key in 5,15,35,55,65,6,7) {
    python $study export --run $run --dll $runCore --case ([int][Math]::Floor($key/10)) --test ($key%10) --key $key --out $inputs
    if ($LASTEXITCODE) { throw "Cannot export $key" }
}
python $study run --tgm $sourceTgm --dll $solveCore --inputs $inputs --base 5 --targets 15 35 55 65 6 7 --out "$inputs/replay.json"
```

The example keys map selected ordinal numbers from this job into its documented case/test layout. The solver receives exports and determines the stencil, Fourier modes, active contact and factor compatibility from their actual meshes and controls. Exported start files contain the fixed native inputs plus the admitted controller. The fresh anchor reconstructs its proposed positions from the TGM and the targets take starting coordinates from its newly confirmed endpoint. Each separate `verify-*.npz` is read after accepting the target. For an independent prescribed case with an existing solved TGM profile, use `export --tgm FILE --case C --test T --key LABEL` with its fresh source controller.

A replay of these commands with the complete regular grid's source TGM (`d474f14c…`) confirmed all seven C100 endpoints and all seven contact masks, with a maximum normal force difference of 0.24146 N. [Replayed anchor and targets](../../../tyres/output/target43-reference-3e2bc9e/portable-patch-replay/replay.json)

Measured local raw outputs are under `tyres/output/patch-continuation-study`: `sport-fresh-mid.json`, `sport-fresh-mid-variants.json`, `sport-fresh-mid-neighbor-krylov.json`, `r1-normal-cold.json`, `r1-fixed-accepted.json`, and `r1-fixed-reference.json`. The uncalculated Sport TGM SHA-256 was `6e5ca448f1f5cbdb04ef8103bd0003df1fbd0b689802dd558c62254d03960153`, the ordinary DLL was `7acb4321d50e184d129210258785f5395c43e95c20713e111ec1d178b6994fe3`, and the static sidecar was `0fc4549f3c68097cccbe05d6c3bc8bfa3f68c74e1bd651c6acbf93004c72346d`.
