# Prepared df8 segment writer (2026-11-29)

Source: retained `tyres/output/reconstruction/modmode-runtime/0x14098f150.asm`
and `.c` from the locally installed ModMode executable, SHA-256
`0a4ef600332836a269c0ccdb2a293f018bc3d9ed3d3e48ac07584edb4e938460`.
This is a static reconstruction with analytic tests, not native parity for the
complete producer. The existing native accepted-leaf replay proves the
subsequent `aab010` leaf math for its captured inputs.

`tyres/reconstruction/runtime_segment_producer.py` implements the bounded
`98f150` writer for 72 angles x 7 profiles, returning all 504 start/end pairs
in `df8` slot order. It accepts explicit data from the same invocation:

- seven current `(x,r,nx,nr)` float32 Runtime52 profiles at runtime+1080;
- predicted e10 ring position and row-major orientation after `0b1560` copy
  and `ab3790(param3-param2)` drift;
- 72 binary64 pairs from the runtime angle table at VA `141645b88`;
- double runtime+710 `d`, fifth `98f150` argument `u`, and the complete
  e00 sample-to-slot permutation.

The predicted orientation uses its first column for the axial profile
coordinate, second and third columns for the angular direction. Every profile
float is widened to double before computing
`xs=x-nx*d`, `rs=r-nr*d`, `xe=x*(u*u*1e-7+1.033)`, and
`re=r*(u*u*1e-7+1.033)`. The angular direction is computed once per angle as
`cos_like*column1 + sin_like*column2`, preserving the native arithmetic order.
Six profiles use `(coordinate*axis+center)+radial*radius` for each component.
The seventh profile's end Z uses `(radial*re+center)+xe*axis`, as seen at
`99007d..9900a2`; an analytic large-value case detects that different
floating-point association. The e00 uint16 values select the output slots.

The function rejects incomplete/duplicate mappings, nonfinite values and
wrong dimensions. Its tests check float32 widening, angle orientation,
permutation, all 504 records, input bounds and the last profile's exceptional
Z order. They do **not** establish bitwise equivalence to a native 98f150 run:
the captured accepted-leaf observation has segment endpoints but not the
same-invocation predicted frame, `u`, `d`, complete angle table, profiles and
e00 mapping. A future bounded capture at the segment-write boundary should
pair those inputs with all 504 output records and compare them without fitting.
`aab9d0` BVH construction remains a separate stage.
