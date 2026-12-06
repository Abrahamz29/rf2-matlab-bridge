# Prepared C thermal and wear phases

`tyres/tools/native/rf2_runtime_heat_wear.c/.h` implements the five-depth transfer and removal helpers, plus both prepared thermal/wear phases around the per-bristle force solve. The C functions are allocation-free and expose caller-owned structs. They preserve scalar arithmetic order and require a build without fast-math, FMA contraction or reduction reassociation.

The prepared inputs remain explicit: five temperatures, remaining thickness, cached reciprocal, four depth coefficients, material scalars, the two 32-entry abrasion/wear-grip tables, thermal/wear flags and the existing caller-local power/load values. Offset names are retained where physical interpretation is not independently established.

The pre-bristle phase performs normal heat, half-step depth transfer, timer decrement and conditional exchange using the saved surface temperature from before transfer. The post-bristle phase performs sliding-power scaling, abrasion diagnostics, optional removal/mixing/coefficient refresh, optional sliding heat, then damping heat. Abrasion index truncation and clamping preserve the unbounded interpolation fraction. Wear-grip indexing fails outside the admitted table domain. Signed requested removal, ordered upper caps and the old reciprocal used in temperature mixing are preserved.

`runtime_c_heat_wear.CHeatWear` supplies an explicit installation context for the existing Python runtime. It redirects the pre/post aliases in `runtime_two_bristles` and depth transfer in `runtime_sector_thermal`, and restores them on exit. Importing it changes no backend. The two depth primitives are also independently callable. Existing force calculation, material preparation, sector scheduling/exchange, gas solve and final state packing remain with their current callers. This is progress toward a complete native solver, not a native-only runtime or a fitted brush-model generator.

## Verification

`verify_runtime_c_heat_wear.py` builds a separate DLL and manifest, checks disassembly for FMA instructions, and compares every returned scalar/stage against the existing source implementation during actual runtime calls. It checks full carried-state hashes for the established cold50/cold40/cold45/warm45 series (304 steps) and the existing 16-step native cold fixture with captured prescribed hub inputs. Synthetic coverage includes enabled/disabled thermal and wear combinations, nonpositive sliding power, positive/nonpositive load, endpoint extrapolation, zero thickness, negative removal, ordered caps, invalid inputs and unchanged output bytes after C errors. Verification does not strengthen the existing warm/native-state claim.

Run with the installed compiler:

```powershell
python tyres/tools/verify_runtime_c_heat_wear.py --compiler 'C:/Program Files/GNU Octave/Octave-10.1.0/mingw64/bin/gcc.exe' --out tyres/output/reconstruction/runtime-c-heat-wear-check
```

The output directory must be new. It contains the DLL, source/compiler/artifact hashes, native comparison details and the report. C validation admits finite prepared state; it is not an implicit material-model generator or a statement of physical energy conservation for arbitrary supplied coefficients.

## Kernel-boundary timing

`benchmark_runtime_c_heat_wear.py` captures real cold16 caller inputs and measures repeated pre/post calls separately. The 2026-12-06 run (5 x 5,000 calls, median) measured prepared C at about 1.0/1.3 microseconds versus Python at 17.3/22.4 microseconds. The full Python adapter, including packing and result reconstruction, took 28.5/41.7 microseconds. These are isolated call timings under concurrent workload, not whole-solver speedups. The adapter is useful for verification and optional integration; a fastest-default backend should retain its current route until prepared material/table reuse, batching or resident C state eliminates that crossing cost. Raw data: `tyres/output/reconstruction/runtime-c-heat-wear-20261206-final/kernel-timing.json`.

Evidence provenance: [C-port source note](../../references/rf2-reconstruction/runtime-c-heat-wear-20261206.md).
