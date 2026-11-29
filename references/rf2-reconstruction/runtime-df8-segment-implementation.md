# Prepared df8 segment writer (2026-11-29)

Source: retained `tyres/output/reconstruction/modmode-runtime/0x14098f150.asm`
and `.c` from the locally installed ModMode executable, SHA-256
`0a4ef600332836a269c0ccdb2a293f018bc3d9ed3d3e48ac07584edb4e938460`.
The static reconstruction was subsequently compared against one bounded
native invocation: all 3,024 segment coordinates matched bitwise. The
existing native accepted-leaf replay independently proves the subsequent
`aab010` leaf math for its captured inputs.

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
The seventh profile's end Z uses `radial*re+(center+xe*axis)`: `98fc32`
completes the base in XMM12 before `990481` adds it to the radial product.
The decompiler's unparenthesized expression can suggest the incorrect
`(radial*re+center)+xe*axis` order. An analytic large-value case distinguishes
these associations. The e00 uint16 values select the output slots.

The function rejects incomplete/duplicate mappings, nonfinite values and
wrong dimensions. Its tests check float32 widening, angle orientation,
permutation, all 504 records, input bounds and the last profile's Z order.
The V3 bounded capture pairs all prepared inputs with all 504 native outputs:
after correcting this one source-backed parenthesization, all 3,024 double
fields match bitwise. This validates the segment writer for that captured
invocation. It does not establish TGM-only generation of its prepared inputs.
The ignored raw capture is
`tyres/output/reconstruction/r1-native-segment-producer-v3-20261129`;
input/output SHA-256 are
`a15c19b21d75fac2ac212b25e43a0f9cdc3aba0ccfa6d2cf5a67b93f9af3b97d`
and `3d0c15ff57d0f1225a91f46cc93522c47295f0d0b1bbce6687b40709adf374c8`.
Replaying it with `compare_native_segment_producer.py` yields
`status=exact`, `exact_fields=3024`, `compared_fields=3024`,
`first_divergence=null`. The prior V3 report's 13 one-ULP mismatches were
all profile-6 end-Z stores at different angles; no other field differed.
`aab9d0` BVH construction remains a separate stage.
