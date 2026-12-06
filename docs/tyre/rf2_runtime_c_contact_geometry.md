# Prepared contact geometry and normal-load C kernels

The standalone sources are
`tyres/tools/native/rf2_runtime_contact_geometry.h` and
`tyres/tools/native/rf2_runtime_contact_geometry.c`. The shared native
builder includes these two allocation-free kernels for `hybrid_c_contact`:

- `rf2_rt_contact_geometry`: binary32 profile storage, wear correction,
  three sample directions/offsets, plane penetration and projection, positive
  depth count, and the native tangent basis including its small norm guard.
- `rf2_rt_normal_contact_load`: projected-point velocity from angular/linear
  motion, tangent/normal velocities, clamped normal hysteretic damping, final
  normal load, nonnegative diagnostic lanes and dispatch admission.

The geometry C interface takes three explicit sine/cosine pairs. It does not
perform collision detection or create the angular sampling table. The Python
adapter accepts either pairs or a native geometry-cell index; the latter still
uses the existing Python `geometry_sample_pairs` helper. Existing live callers
currently pass the cell index. Patch half-load interpolation, patch weights,
source damping-parameter generation, material preparation and downstream
friction/thermal/wear operations remain outside these two kernels.

All input/output values retain the established native world coordinates and
units. Input normals are not renormalized. The profile rounds to float32 before
widened arithmetic. The geometric projection preserves the ordered
`offset + center` before normal correction; cancellation-sensitive order is
tested. State codes are 0, 1 or 2. Invalid input returns -1; a nonfinite result
returns -2. Outputs are only written on success.

`tyres/tools/runtime_c_contact_geometry.py` owns the ctypes boundary and
checks the library/source digests against a build manifest. Importing it
does not enable the kernels. Its explicit installation context redirects the
geometry caller aliases in first/two-bristle replay, prepared contacts and
lazy friction-cache admission, and the first-bristle normal-load call.
The context is process-global and intended for isolated single-runtime worker
processes, not concurrent Python threads.

## Verification

```powershell
python tyres/tools/verify_runtime_c_contact_geometry.py --compiler "C:/Program Files/GNU Octave/Octave-10.1.0/mingw64/bin/gcc.exe" --out tyres/output/reconstruction/runtime-c-contact-geometry-20261206
```

The output directory must be new. This builds only the standalone new C file
with strict arithmetic, no FMA contraction and no reassociation, and rejects
FMA instructions in disassembly. It does not edit the shared native builder.

The check covers randomized non-unit/nonorthogonal prepared vectors,
float32 rounding, wear, a degenerate tangent basis, signed zeros, normal-velocity
clamp boundaries and a large-coordinate cancellation case. The live wrapper
compares every returned scalar's bits against the Python reference, then sends
the C-produced result to the original downstream caller.

The retained first-bristle native fixture verifies 29 states/anchors/histories.
The cold .045 m/.25-slip captured-hub native fixture checks 16 full physical
steps. Source-only runs then compare every carried state and row over three
cold16 cases and one warm256 case, including pool/header/side/cache bytes,
gas and ring state. Native captures are verification inputs, not production
runtime inputs. Existing source-prescribed-hub and warm-native limitations
remain; the port does not expand generic tyre or endurance coverage.
