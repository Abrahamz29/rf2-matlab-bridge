# Local RCPS S oracle for the R1 special terrain grid

Prepared 2026-11-30 from local source and the installed x64 machine. The
special-grid interpolation at ModMode RVA `0xaacd74`, `0xaacd8c` and `0xaacdae`
uses x86 `rcpss` after converting each operand to binary32. Python division is
not an exact substitute for this approximate instruction; see
`r1-aac590-grid-static-rules-20261130.md`.

The local source `tyres/tools/native/rf2_rcpss.c` calls `_mm_rcp_ss` and exports
one scalar float32 operation. `tyres/tools/build_rf2_rcpss.py` accepts only the
previously used local GNU Octave MinGW x64 GCC whose SHA-256 is
`25c282d3ad4880f11f381d07316e65e21a42d691887e9cc580fd9196b492b1d3`.
It requires an x64 host, compiles with `-O2 -fno-fast-math -msse2 -mno-avx`,
and checks the exported disassembly for exactly one `rcpss` and no call. The
recorded instruction bytes are `f3 0f 53 c0`. Its build manifest binds source,
compiler and DLL SHA-256. `runtime_terrain_rcpss.load_rcpss` checks that
manifest before loading the local DLL and returns a callback compatible with
`special_triangle_height`.

The ignored local build is
`tyres/output/reconstruction/native/rf2_rcpss.dll`, SHA-256
`6319807d84b5967184ef386fe0939ae17317c4927d9317879f55e5a9a0101e22`.
On this host the instruction gives `rcpss(1.0)=0.999755859375` and
`rcpss(2.0)=0.4998779296875`, illustrating the difference from exact division.
Three targeted tests check float32 results and instruction provenance, exercise
the terrain interpolation callback, and reject a changed compiler hash.

Build with a fresh output path:

```powershell
python -B tyres/tools/build_rf2_rcpss.py --compiler 'C:\Program Files\GNU Octave\Octave-10.1.0\mingw64\bin\gcc.exe' --out tyres/output/reconstruction/native/rf2_rcpss-<new-id>.dll
```

This reproduces the **same-host hardware instruction**, not a native terrain
sample. The installed game could run on a different CPU or with different MXCSR
state; the remaining 49-sample same-call native oracle must still validate the
full interpolation, primitive selection and heights.
