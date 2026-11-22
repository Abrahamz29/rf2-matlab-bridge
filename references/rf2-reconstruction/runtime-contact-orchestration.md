# Two-bristle contact execution order

Source: `140989870` C/ASM, inspected 2026-11-22; retained ModMode exports.

Once per admitted contact, compute all three geometry samples, depths and
projected points using the incoming remaining thickness. Compute terrain
channels, terrain temperature, wet/damp/groove factors, a/b/c/d, area weight,
and tangent basis. These geometry values remain fixed for both bristles even
if the first bristle later removes material.

For j=0 then j=1, native order is:

1. Read the old two-bit code from contact67. Compute patch half-load, point
   velocity and normal damping, and accumulate normal-load diagnostics.
2. For admitted bristles, read **current** contact20, contactf0 and contactf8.
   Form mixed temperature, B, WLF/log-speed coordinate and static/kinetic
   adhesion scales. Evaluate S and K and compute the old-state-specific
   provisional history. This may zero normal/heat quantities and updates f88.
3. Thermal pre-pass: normal damping heat into T0/T3 when enabled; half-step
   five-depth exchange; thermal-history decrement; gas exchange into T4.
4. Multiply effective load by area weight. Evaluate pressure factor and final
   static/kinetic coefficients using the already computed S/K/log coordinate,
   not the temperature changed by step3. Dispatch the bristle state branch.
5. Scale sliding power by the selected surface energy factor. Store history
   as float32 at b8+4*j and add power/log diagnostics. Positive sliding power
   triggers abrasion interpolation; optional wear updates thickness and f8;
   optional sliding heat updates T4, followed by damping heat into T0/T3.
6. Update optional display diagnostics. Continue to j+1. Only after both
   bristles store the combined new packed state byte at67.

Thus j1 observes T4 and wear multiplier f8 changed by j0, but still uses the
geometry/depth computed before j0. Contactf0 is re-read per bristle but not
written by989870 itself; its thermal-history producer runs earlier.

## Persistent state and outputs

| State | Contact offset/type |
|---|---|
| code j | `(u8[67]>>(2*j))&3` |
| anchor | three float64 at `68+18*j` |
| previous tangent velocity | float64 `98+8*j`, `a8+8*j` |
| micro-history | float32 `b8+4*j` |
| five temperatures | float64 `0,8,10,18,20` |
| thermal history / remaining thickness | float64 `28 / 30` |
| thickness reciprocal / exchange coefficients | float64 `38 / 40..58` |
| degradation coordinate / wear multiplier | float64 `f0 / f8` |

Contact-force accumulation targets runtime e20/e28/e30 and torque f38/f40/f48.
The later `988a30` modifies these same totals; post-step totals cannot be
claimed as pure bristle outputs without reconstructing that later stage.
Within989870, reset-and-accumulate diagnostic fields are13d8 normal damping
power,13e0 tangent damping power,13e8 surface-scaled sliding power,13f0 abrasion
volume-rate expression, and13f8 summed log coordinate. Later-call preservation
must be checked before using them as an independent native oracle.

## Normal thermal arguments

`initial_history.normal_heat_input` is the **normal damping force**, not its
power. `auxiliary_normal` is patchHalfLoad before normal damping. normal_load
is patchHalfLoad minus normal damping. History suppression zeroes all three.
The thermal pre-pass forms `(normal_heat_input*vn)*dt`;13d8 accumulates
normal_heat_input*vn. Auxiliary normal feeds a separate normal-only torque
accumulator later. Transition-state history recalculations use
`max(normal_load-newHistory,0)` without repeating initial area weighting.

## Exact tTool Single Timestep duration

Callback7e7660 is `MOV word ptr [RCX+8],0x100; RET`: it clears Run Physics
byte8 and sets pending-single byte9. In ordinary mode (controller signed
int+c<=-2),7dc350 consumes byte9 and advances elapsed time by
`1/controller.double48` (SampleRate). TimeMult at40 does not multiply a single
step. Controller50 is accumulated elapsed time; old/new step counts use
CVTSD2SI(time*SampleRate). Each dispatched9ac770 receives exactly1/SampleRate,
forwarded to989870. At2400 this is binary64 `0.0004166666666666667`.
Capture controller8/9 bytes,c int32,40/48/50 doubles to verify the actual
mode and sample rate; do not infer dt from UI labels alone.
