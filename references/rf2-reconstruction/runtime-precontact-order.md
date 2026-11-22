# Pre-contact state changes within a runtime step

Source: ModMode `9ac770`, `ab41f0`, `ab4180`, `ab1e00`, `ab4330`,
`0e1c80`, `98f150`, `989870`; C and relevant ASM inspected 2026-11-22.
Exports reside under `tyres/output/reconstruction/modmode-runtime`.

The lookup query uses the incoming angular velocity. Immediately afterwards,
`ab41f0(runtime+e10, lookup[5:8]-oldRuntime[f70:f80])` changes principal inertia,
rebuilds world inverse inertia, and recomputes angular velocity from existing
world angular momentum at runtime `f20/f28/f30`. Consequently the subsequent
contact/patch query does NOT in general use the incoming angular velocity.

Let O have rows `(ea0,ea8,eb0)`, `(eb8,ec0,ec8)`, `(ed0,ed8,ee0)`.
Principal reciprocal inertia is `1/(double(lookup[5+i])-oldCachedInertia[i])`.
`ab1e00` constructs the six unique entries of `J=O diag(invI) O^T`, adding
Y-column contribution, then X-column, then Z-column. Preserve individual
products: first row entries are weighted before off-diagonal multiplication;
Jxx uses `Oy*(Oy*invIy)+Ox*(Ox*invIx)+Oz*(Oz*invIz)`; Jyy/Jzz weight with
`invI*rowComponent` then multiply that component again.

With momentum L, `0e1c80` computes:

```
omegaX = (Lx*Jxx + Ly*Jxy) + Lz*Jxz
omegaY = (Ly*Jyy + Lx*Jxy) + Lz*Jyz
omegaZ = (Lx*Jxz + Ly*Jyz) + Lz*Jzz
```

The later `ab4180` changes inertia again after the eight segment-inertia
contributions are summed, but preserves this angular velocity and updates
angular momentum (`ab4330`). Neither operation changes orientation or center.

Next `98f150` refreshes collision candidates and contact planes before
thermal processing and `989870`. A before/after comparison must account for
new active records and refreshed plane coefficients. Using pre-step planes
with the new lookup silently mixes stages. Inside `989870`, a contact enters
the two-bristle loop only if its packed state byte is nonzero or at least one
of its three geometry samples has positive depth.

Runtime `12e8/12f0` are read at the start of `989870` and written at its tail.
For a one-step comparison their incoming values are correct, unlike refreshed
collision planes. Additional before-capture fields needed for exact angular
velocity preparation are only momentum `f20/f28/f30` and cached inertia
`f70/f78/f80`, provided orientation and the updated 52-value lookup are present.
