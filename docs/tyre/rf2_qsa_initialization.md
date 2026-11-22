# Partial QSA initialization and missing material links

Implemented portions of Dedicated `0x1404f0350` are in
`tyres/reconstruction/qsa_initialization.py`. Source facet:
`tyres/output/reconstruction/0x1404f0350.c`; binary identity/evidence index are
shared with the Dedicated reconstruction. No new external sources.

## Verified geometry and connectivity

Native state index is `((section*NumLayers+layer)*NumNodes+node)` with0xb0-byte
state records. Geometry interpolates between node offsets0xe8/0xf0 and0/8 by
layer/(NumLayers-1), using0 for a single layer. The second coordinate is revolved
as(y,z)=(radius*cos(angle),radius*sin(angle)), angle=section*2*pi/NumSections.

Eight same-layer neighbor pointers at state offsets0x50..0x88 are:

| Slot | Section offset | Profile-node offset |
|---:|---:|---:|
|0|+1|0|
|1|+1|+1|
|2|0|+1|
|3|-1|+1|
|4|-1|0|
|5|-1|-1|
|6|0|-1|
|7|+1|-1|

Section indices wrap; profile endpoints have null missing neighbors. Axial-link
force assembly visits slots0..3 only and updates both endpoints. Pressure quads
use current node plus slots0,1,2. The implementation exports geometry/connectivity
without assigning fabricated physical masses; the native constructor's temporary
mass value is not a usable final mass.

## Verified final coefficient pairing

After material/bulk assembly, node slots of stride0x38 are paired with their
opposite slots. Tension/compression contributions are added independently.
The transition bypass flag is:
`abs(kt-kc) < (abs(kc)+abs(kt)+1e-16)*1e-8`.
Reduced mass is `1/(1/mB+1/mA)` and damping is
`(sqrt(kt/reduced_mass)*reduced_mass)*2`, preserving native operation order.
Both rest lengths are multiplied by
`pow((currentB+currentA)/(referenceB+referenceA),1/3)`;
a zero denominator gives factor1. Inputs are named for accumulator roles only;
physical provenance must not be guessed.

## Precise outstanding dependencies

- `0x1404f4210` initializes geometry-related prerequisites; its effects must be
  traced before deriving inner geometry automatically from arbitrary TGMs.
- The earlier material/ply loop in0x1404f0350 calls `0x1404f5c10` to accumulate
  direction-weighted coefficients in eight per-node slots. That helper's exact
  material, angle, compression and mass formulas remain required.
- `0x140091f50` interpolates material rows. Its outputs feed this initializer;
  a generic Young-modulus spring formula is not an admissible replacement.
- Bulk cells are created through `0x1404fbae0` and `0x1404fb580`; their contribution
  to nodal masses and forces remains unresolved. Cell storage stride is0xbf8;
  count is section_count*(layer_count-1)*(node_count-1).
- The initializer adjusts first-layer masses with node+0x2b8/+0x2c0 and state+0x90
  before clearing the latter. Their material/ply meaning must be reconstructed.
- Contact stiffness node+0x2c8 uses a sum of neighboring cross-product norms/12,
  an interpolated material output and node+0x78. Complete material typing is still
  necessary before feeding the plane-penalty primitive from arbitrary inputs.
- Force helpers invoked before the axial loop (`0x1404efe30`, `0x1404efd30`,
  `0x140098ff0`, `0x1404ecfb0`, `0x140099350`, `0x140099370`) remain outside the
  assembled reference. Partial modules are not a complete equilibrium solver.

Five tests verify flat indexing, wrapped/endpoint stencils, reciprocal neighbors,
ordered pressure quads, layer revolution, coefficient pairing and invalid inputs.
Offline validation rejects fewer than3 sections and invalid masses rather than
replicating malformed-input behavior. No live original mesh comparison yet.
