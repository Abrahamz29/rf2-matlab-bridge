# C sector frame over carried state buffers

The 2026-12-06 combined C core includes the sector frame. MATLAB `tyreTest`
uses it with `hybrid_c_sector` and `hybrid_c_force`.

`native/rf2_runtime_sector_frame.c/.h` implements the full existing `_sector`
stage in one call: fixed-point sector selection, removed mass/first moments/
diagonal inertia, five-depth thermal transfer, history, width/circumferential
exchange, instruction-ordered float32 convection power, gas exchange and
radiation. It writes the actual header, pool and sidewall records. Static
material coefficients and native angle pairs are prepared once by the adapter.
It uses no heap allocation or native capture and performs no file I/O.

The C input receives the current header (after collision), prior header
(lagged angular velocity and thermal phase), full contact/side buffers, static
materials/angles, timestep, gas state, evaluated Cp and gas factor. It preserves
the source's frozen gas reference and sequential gas accumulator. The tenth
cell remains the boundary cell. Normal sector integration remains
0.005333333333333333 s; the runtime timestep determines only sector selection.
Outputs are published only after successful validation/computation.

The numerical environment requires nearest-even SSE with gradual underflow;
unsupported rounding/FTZ/DAZ is rejected. Strict build flags disable fast-math,
contraction, vectorization and AVX. Nonfinite inputs/results and invalid cells
are rejected. This is the existing fixed 72×7 layout, not a configurable mesh.

Build and run the complete verification:

```powershell
python tyres/tools/build_runtime_sector_frame.py --out tyres/output/tyrecore-sector-frame-final-20261206
python tyres/tools/verify_runtime_c_sector_frame.py --dll tyres/output/tyrecore-sector-frame-final-20261206/rf2_runtime_sector_frame.dll --out tyres/output/reconstruction/runtime-c-sector-frame-20261206
```

The standalone verification build requires a fresh output directory. For a
regular MATLAB run, build the combined core and pass its DLL:

```matlab
options = struct('backend','hybrid_c_sector','nativeLibrary',nativeLibrary);
result = tyreTest(tgm,programme,options);
```

The raw-state interface avoids rebuilding Python depth objects and packing
hundreds of scalar outputs in each frame.

Verification report:
`tyres/output/reconstruction/runtime-c-sector-frame-20261206/report.json`.

- 304 full carried R1 states and diagnostic rows bitwise identical to the
  unchanged source runtime, including warm 256.
- All 16 physical states exact against the retained held-out native fixture,
  using native hub motion only as exogenous input.
- Five exact raw-buffer variants: normal, thermal off, wear off, no selected
  sector and five sectors crossing the schedule wrap.
- 63 exact convection-power cases including zero/subnormal bases.
- Four invalid calls leave the entire output unchanged.

Fresh profiling of 64 warm steps with the current `hybrid_c_pool` backend put
`_sector` at 0.354 s of 4.905 s cumulative `advance` time (~7.2%). Setup was
profiled separately. The direct real-state benchmark, including adapter/data
copies, measured median 5.116 ms for Python versus 54.86 microseconds for C
(~93.25× for one selected-sector call). Full hybrid ABBA timing is stored in
`runtime-c-sector-frame-20261206/hybrid-benchmark.json`.
That ABBA warm128 run measured baseline 5.310/7.758 s and C-sector
5.793/4.657 s, excluding setup. The median ratio was 1.251, but the large
live-machine spread does not establish a reliable 25% whole-runtime gain.
All result arrays, hub reactions and final state/digests matched exactly.

Source/native evidence: `references/rf2-reconstruction/runtime-c-sector-frame-20261206.md`.
