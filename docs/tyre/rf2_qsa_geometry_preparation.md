# TGM to prepared structural inputs

`prepare_qsa_structure.py` joins strict source admission, inner-profile
construction, mesh topology and nine-region material integration. No mesh mass,
ply stiffness or equilibrium result is invented to complete missing stages.

```powershell
python tyres/tools/prepare_qsa_structure.py tyres/cache/tgm/BFGoodrich_g-ForceR1_205-50-R15x7__df045992c91e.tgm --out tyres/output/reconstruction/r1-prepared-structure.json
python -m unittest discover -s tyres/tools -p test_prepare_qsa_structure.py
```

The actual R1 input has69 profile nodes,210 circumference sections and2 layers:
28,980 state nodes and28,560 surface quads across both layers. Both coordinate
arrays, overrides, all neighbor indices and nine integrated material descriptors
are exported with source SHA256 and explicit incomplete status.

The native eight-node ordering from `1409917e0` additionally yields14,280 bulk
cells and142,800 tetrahedra. The cell index follows section/layer/profile order;
the last section wraps to the first without reordering the cell's eight nodes.

```powershell
python tyres/tools/audit_qsa_bulk.py tyres/cache/tgm/BFGoodrich_g-ForceR1_205-50-R15x7__df045992c91e.tgm tyres/output/reconstruction/r1-prepared-structure.json --out tyres/output/reconstruction/r1-raw-bulk-audit.json
```

At298.15K this reconstructs7.847436168775793kg of raw bulk mass and
0.006552149519845118m³ of bulk material volume. All nodal mass contributions
are positive. Ply displacement/addition is not included, so this is not the
tyre's TotalMass and the material volume is not its air volume. Four selected
cells at their unmodified reference geometry have maximum residual forces below
5e-13N. This checks geometry/material arithmetic; it is not native state parity.

## Inner profile

ModMode `140996870` calls angle helper `140996a60`. Each node's incoming and
outgoing profile directions determine half-angle `h`; if `h <= 0`, pi is added.
Without `InnerGeometryOverride`, the inner coordinate is

`outer - thickness / sin(h) * (cos(incoming+h), sin(incoming+h))`.

An override is retained exactly. Endpoint directions use the native pi-offset
construction. The first coordinate and second coordinate are not exchanged or
sign-flipped. The trigonometric helpers were identified as cos (`14055e720`)
and sin (`14055eed0`) from their implementations. Python uses its own libm;
bit equality of transcendental results remains unverified.

This corrects a tempting shortcut: thickness is not generally a radial offset
or a constant normal distance at a sharp profile corner. The `1/sin(h)` term
is part of the observed construction. Degenerate zero divisors are rejected
offline rather than propagated into a mesh.

## Material and validation boundaries

The material preprocessing samples at298.15K, following the observed native
path. Queries outside a multi-point material table are rejected here because
target-specific extrapolation defaults have not been established. Empty or
single-point behavior remains that of the separately reconstructed helper.
Anisotropic conductivity and tread depth are read explicitly from raw TGM
assignments, with no locale repair or guessed defaults.

Tests cover straight/corner profiles, overrides, rigid translation, actual R1
symmetry, all mesh neighbor reversals, section/layer/profile ordering, source
immutability and malformed conductivity rejection. These are code and geometry
checks; they do not certify physical tyre behavior or native descriptor equality.

Evidence: `references/rf2-reconstruction/modmode-runtime-capture.json` and
`modmode-evidence-index.json`; local function exports under
`tyres/output/reconstruction/modmode-runtime/`. Material integration provenance
and scope are described in `rf2_thermal_material_regions.md`.
