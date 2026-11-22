# Inputs and boundaries for thermal replay

Source: retained ModMode989870 ASM,9ac770,98d510 and9894d0;
inspected2026-11-22. All offsets below are hexadecimal.

Contact DepthState maps temperatures to0,8,10,18,20; thickness30;
reciprocal38; four transfer coefficients40,48,50,58. Contact28 is the
remaining thermal interval. Thermal/wear enable flags are runtime bytes13d0/13d1.

Pre-bristle material doubles:110,118,178,1a0,1a8,1b0,158,150.
Runtime doubles:7e0,7e8,7f0. Supply post-history normal damping FORCE, local vn,
effective load before area multiplication, proven dt, and terrain-derived damp,
wet and ground temperature. This surface exchange temperature is
`channel3*85+265.1499938964844`, not gas temperature12c0. Save T4 before the
half-step depth transfer for its exchange difference. ASM98ba27..98bb17
matches the current pre_bristle_thermal operation order.

Post-bristle material doubles:50,68,70,80,88,90,100,110,118,180,188,190,198.
Runtime abrasion axis a48/a50 and32-entry table a58; wear-grip32-entry tablec68.
Supply dispatcher damping power and unscaled sliding power, surface energy
multiplier, and the prethermal frozen log coordinate. ASM98ce5d..98cf55 matches
current post_bristle_thermal grouping. Both bristles update the same DepthState.

## Earlier sector heat phase

Pre-step contact temperatures are not necessarily first-bristle input values.
9ac770 runs98d510 before989870;98d510 can change contact temperature and history.
For honest subset admission, capture runtime3f8 uint32 and the first ten uint16
angular-cell indices in each of eight records at400+sector*60. These indices
are bounded0..71. Starting phase is3f8&0x7ffff; target is phase plus
CVTSD2SI(dt*98304000). While target-phase>0xffff, add0x10000 to phase and update
sector(phase>>16)&7. If phase>>16 differs from target>>16, update the target
sector too. Finally store target. At2400Hz the increment is40960, so a step
updates zero or one sector. A contact is unaffected only if its angular cell
is absent from every selected ten-cell sector list. The first nine cells receive the full update; the tenth receives circumferential T0 exchange. This subset rule does not replace
the missing full98d510 reconstruction.

Runtime1270 is the gas specific-heat interpolation axis, not a scheduler.
The earlier phase uses Cp interpolated from1298 at gas temperature12c0 and
factor1268/(Cp*12b8). Full sector-heat reconstruction requires that additional
material/neighbor state and must not be inferred from an unaffected subset.

## Persistent diagnostic oracle

After989870,9894d0 updates gas pressure12c8, gas temperature12c0 andvolume12b0;
it reads normal-load diagnostic12d8 but does not write13d8..13f8. Retained
988a30 and9ac770 also contain no writes to those power/log diagnostics. This
supports their persistence along the direct runtime-step call path, without
claiming that arbitrary later UI observers cannot modify them.
