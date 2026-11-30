# Local RSQRTSS oracle for `aac390`

Date: 2026-11-30. Sources: retained local Mod Mode disassembly of
`0x140aac390..0x140aac582` (PE SHA-256
`f691415989272ff52276cfda631dd4cb81d723d6a6d6c3abac9768f8c95f55fa`),
the established `tyres/tools/build_rf2_rcpss.py` provenance pattern, and
`tyres/tools/native/rf2_sse.c`. These are local project artifacts; no network
source or native tTool UI was used.

The new standalone source `tyres/tools/native/rf2_rsqrtss.c` exports one
`_mm_rsqrt_ss` call. `tyres/tools/build_rf2_rsqrtss.py` accepts only the
previously vetted local GCC SHA-256
`25c282d3ad4880f11f381d07316e65e21a42d691887e9cc580fd9196b492b1d3`,
requires a fresh DLL path, compiles without fast-math/AVX, confirms one
`rsqrtss` and no call in the export's disassembly, and records source,
compiler, output and instruction hashes/details. The loader
`tyres/tools/runtime_terrain_rsqrtss.py` verifies the source, compiler,
output, architecture and recorded instruction before loading. This is build
provenance, not a signature of game behavior.

The local output `tyres/output/reconstruction/native/rf2_rsqrtss.dll` has
SHA-256 `b99ad6890698e51bb649714e3b6bac19dcf2782563dd60b30efd9836b979b39d`.
Its source SHA-256 is
`1708f878812fb85e4a7fd54060d620db949140704dde2f95d06126f04271328d`.
To reproduce on this host with a fresh destination:

```powershell
python -B -m tyres.tools.build_rf2_rsqrtss --compiler 'C:\Program Files\GNU Octave\Octave-10.1.0\mingw64\bin\gcc.exe' --out 'tyres/output/reconstruction/native/rf2_rsqrtss-NEW.dll'
```

`runtime_terrain_distance.triangle_metric` and `distance_provider` accept an
explicit callback or load the verified default DLL. They still require
populated terrain arrays and one prepared primitive: no terrain sampling,
triangle selection or tTool state was added. Three focused hardware/gate
tests plus four metric tests pass locally. Same-host instruction results may
vary on another CPU; native same-call numerical parity is still unmeasured.
