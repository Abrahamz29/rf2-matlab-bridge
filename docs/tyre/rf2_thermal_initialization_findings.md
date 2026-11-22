# Thermal/viscoelastic initialization: bounded native findings

2026-11-22. Offline analysis of saved Dedicated pseudocode only. No new REA
calls, no runtime observation and no speculative constitutive law implemented.
Artifact identity and file hashes: `references/rf2-reconstruction/thermal_initialization_sources.json`.

Implemented bounded primitives in `tyres/reconstruction/thermal_initialization.py`:
`prepare_wlf(values)` / `prepare_wlf_from_tgm(path)` produce exactly the three
prepared runtime constants below, with source line/hash when loaded from TGM.
`initialize_temperature_layers(T)` produces the observed 9x72x5 uniform double
temperature array only. Both expose an explicit partial-reconstruction status.
Four focused tests, including the actual R1 WLF source, pass. Positive finite
Kelvin admission is an API policy, not a claimed native validation branch.

## Reader-to-initializer bridge

In `0x140501be0.c`, line 341 establishes `pdVar16 = (double*)(root+0xce8)`;
this is the Realtime parameter block populated by the reader. Therefore
`pdVar16[k]` corresponds to reader byte offset `8*k`, not a runtime offset.
Source block and target runtime object must not be conflated.

| Input | Reader block offsets | Observed initialization |
|---|---|---|
| ThermalDepthAtSurface | 0x210 | source index 0x42 |
| ThermalDepthBelowSurface | 0x218 | source index 0x43 |
| StaticDiffusiveAdhesion | 0x250,0x258,0x260 | target 0x738 = ln(2)/max(first,1e−9) |
| SlidingDiffusiveAdhesion | 0x268,0x270,0x278 | target 0x740 = ln(2)/max(first,1e−9) |
| WLFParameters | 0x300,0x308,0x310,0x318 | target 0x7f0=w0+w1; 0x7f8=w2; 0x800=w3+w1 |
| InternalGasHeatTransfer | 0x8d0,0x8d8,0x8e0 | region fields 0x24..0x26 copy source indices0x11a..0x11c |
| ExternalGasHeatTransfer | 0x8e8,0x8f0,0x8f8 | region fields0x27..0x29 copy indices0x11d..0x11f |
| GroundConductance | 0x900,0x908 | target0x7d0 copies first; region0x2b = second / surface-cell area |
| WetConductance | 0x910,0x918 | target0x7d8/0x7e0 copies both |
| DampingHeatEnergy | 0x7c8,0x7d0,0x7d8 | scaled by inverse thermal capacities into region0x21..0x23 |

R1 WLF input `(238.15,50,-8.86,51.5)` thus gives the exact prepared constants
`(288.15,-8.86,101.5)`. These are not a complete WLF shift-factor evaluator.
Its temperature/velocity-dependent use must be recovered from runtime consumers
of target offsets0x7f0/0x7f8/0x800. No standard textbook WLF formula is substituted.

## Material sampling has a fixed reference temperature

`0x1404f2cb0.c` calls `FUN_140091f50` four times per sampled segment, for
bulk/tread properties of adjacent nodes (lines412,418,435,440).
The passed double bit pattern `0x4072a26666666666` is **298.15 K**.
It is not the initial carcass temperature passed to the outer initializer.

The available helper `0x140091f50.c` linearly interpolates six property values
using the interval/fraction from `0x140093cd0`. Singleton selection copies
six values; an invalid selection returns six zeros. In the reader, the first
of seven BulkMaterial/TreadMaterial values is stored in the temperature axis;
the remaining six form the value record. The existing input parser preserves
the original entries and their line numbers.

`0x1404f2cb0` then integrates piecewise midpoint-interpolated properties across
each region's arc segments, normalizes by the region's outer arc length, and
applies the per-node anisotropic carcass-conductivity multipliers. This is
additional material averaging beyond selecting seven node centers. Existing
runtime52 node sampling alone does not yet supply these aggregate descriptors.

## Spatial thermal arrangement

The initializer allocates **9 transverse regions** (left sidewall, seven tread
regions, right sidewall) and **72 circumferential stations**. Each temperature
state begins with **five doubles all assigned the supplied initial temperature**
(lines1584–1592). The source loop and pointer grid establish 9×72 states; this
is separate from the 72×7 mechanical bristle storage.

For a region let `b` be its averaged non-tread thickness, `t` its averaged
tread thickness, `s=ThermalDepthAtSurface`, `d=ThermalDepthBelowSurface` and
`H=b+t`. Five geometric boundaries are interpolated at fractions:

`0, b/H, 1−(s+d)/H, 1−s/H, 1`.

The four thickness intervals are `b`, `t−s−d`, `d`, `s`. The middle interval
is split into two half-thickness thermal cells, giving five thermal capacities.
Boundary widths and circumferential lengths are interpolated linearly between
the region's inner/outer geometry. Circumferential lengths use `abs(2*pi*r/72)`.

Observed capacity structure (lines1456–1467) is `rho * cp * thickness * width
* circumferential_length + FLT_MIN`. The two bulk-tread interior cells use
quarter/three-quarter positions; the other cells use midpoints. The constant
`FLT_MIN` here is exactly `1.1754943508222875e−38`, although the arithmetic is
double. Do not replace it with double epsilon.

Conductance/capacity ratios populate adjacent-depth and spatial-neighbour
couplings. Several final coefficients are capped at **23.4375** (lines1476–1620),
including per-station terms that additionally divide by remaining tread
thickness or its square. The numeric cap is established; its relationship to
the thermal timestep is not yet established. Edge-neighbour contributions
use a factor0.5 where interior contributions use1.0.

## Narrow next implementation boundary

Immediately reconstructable without new native helpers:

1. WLF preparation is implemented. Diffusive-adhesion decay preparation is
   separately recoverable from the exact expressions above.
2. Implement six-field material interpolation through the already recovered
   interval helper, at the observed fixed298.15K reference.
3. Extend the seven-node sampler with the nine-region material/arc integrals
   from saved `0x1404f2cb0`; keep geometry, density, heat capacity and directional
   conductivity separately observable.
4. Build five capacities and capped depth/spatial couplings per region,
   preserving arithmetic order and the native tiny constant.

Steps3–4 still require careful translation of the saved descriptor fields and
inner/outer arc boundaries. They are not missing binary data: both source
functions are available. They should be validated against captured native
descriptors before claiming a validated thermal state initializer.

Still missing for a functioning thermal solver: the time-update consumer of
these coupling fields; heat-source partition, external transfer and radiation
application; temperature-dependent contact/WLF evaluation; wear-driven geometry
updates; and the mapping of CSV temperature/heat-history diagnostics. The
positive Abrasion Rate with Wear=0 and the exported −273.15°C weather-track
value are observations requiring those consumers, not invitations to invent
fallback physics.
