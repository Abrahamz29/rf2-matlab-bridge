# Sector thermal update: native 14098d510

2026-11-22. Source: authorized Mod Mode hybrid, SHA and immutable evidence
bundle in `modmode-evidence-index.json`. Local retained C and ASM:
`tyres/output/reconstruction/modmode-runtime/0x14098d510.{c,asm}`;
caller `0x1409ac770.asm`. This records observed algorithms, not original source.

## Layout and caller

Runtime R holds nine material records at pointer1248, stride1cf8: two sidewalls
(indices0,8) and seven tread regions1..7. Pointer grid d98 has72*9 pointers to
DepthState records (temperatures0,8,10,18,20). Tread contact pool708 has
72*7 records of108 bytes; sidewall arrays d80/d88 have60-byte records.
Sector record400+index*60 begins with TEN uint16 angular-cell indices. Only
the first nine receive full updates; the tenth is a circumferential neighbor.

Arguments are R, sector, fixed dt=0.005333333333333333, incoming gasT,
gas factor1268/(Cp*12b8), unused/scratch slot, incoming angular-speed magnitude.
The last is sqrt((R ef0 squared + R ef8 squared)+R f00 squared), computed
before the inertia update. Convection base is magnitude*R718.

## Ordered phases

1. First nine cells times seven tread materials accumulate removed mass and
   moments into sector18..48. Removed mass=(M68-contact30)*Ma0. Positions use
   Ma8 and Mb0 times the native circumferential sin/cos table.
2. Sum old T0 across first nine cells per material, then weighted sum by M98
   into sector50. Save old sector58 and reset sector58 to zero.
3. If thermal enabled, distribute (old58*(1/144))*M108 into each first-nine
   sidewall T0 (separate M0 and M8 coefficients). Snapshot T0 and T4 of all
   TEN cells and all nine materials after this addition.
4. For each first-nine tread record, run 0b2380 with remaining contact28;
   reset28 to fixed dt above. If wear enabled, update contactf0 to
   min(30.999999, oldf0+max(0,T2-Rb58)*Rb60), using updated T2 at contact+10.
   Sidewalls receive 0b2380 with fixed dt.
5. Cross-width T0 exchange, first nine cells, adjacent material pairs:
   difference=(oldT0[right]-oldT0[left])*dt;
   leftT0 += difference*Mleft170; rightT0 -= difference*Mright168.
6. Circumferential T0 exchange, nine successive pairs in the TEN-cell list,
   all nine materials: delta=((oldT0[next]-oldT0[current])*dt)*M160;
   currentT0+=delta; nextT0-=delta. Both exchange stages use snapshots.
7. Gas/external convection, then radiation, first-nine cells/all materials.

## ASM corrections and coefficient order

Convection uses an inline SSE binary32 log2/exp2 approximation, not CRT pow.
Base is narrowed to float; exponent M130 (internal) or M148 (external) is
narrowed to float. The exp coordinate is floored at float bits c2fdffff;
CVTSS2SI(z-0.5) obeys MXCSR. Preserve every MULSS/ADDSS rounding.
Exact instruction sequence is 98e728..98e9b2.

Internal coefficient=(double(powApprox)*M128+M120)*((M28*M00)*dt).
External coefficient=(double(powApprox)*M140+M138)*((M48*M20)*dt).
For each cell/material: q=(incomingGasT-oldT0)*internalCoefficient;
R12c0 -= q*gasFactor; T0 += q*Mf8;
T4 += ((298.15-oldT4)*externalCoefficient)*M100.
The decompiler's first material internal coefficient literal zero is WRONG:
98ea2f multiplies by the computed stack slot [RSP+20].

Radiation precomputes coefficient=((M48*M20)*((dt*5.67037321e-08)*R1250))*M100.
Then T4 += (7902040563.763504-(oldT4*oldT4)^2)*coefficient.
This grouping is established by 98ee34..98efb8; the C expression's sequential
multiplication by the temperature difference is not instruction-equivalent.

Full numerical reproduction requires exact native coefficient bits and
the SSE approximation, all sidewall state, and the tenth-cell boundary.
An unaffected-contact subset must exclude all TEN cells, not only nine.

The isolated approximation is now implemented in
`tyres/reconstruction/runtime_sector_pow.py`, with exact extracted words from
`runtime-sector-pow-constants.json`. Seven targeted tests cover coefficient
identity, CVTSS2SI ties, the lower clamp, zero/subnormal decomposition, finite
domain bounds, and analytic approximation sanity. This is instruction-based
reconstruction, not a comparison against captured native pow outputs. Admitted
MXCSR behavior is nearest-even with gradual underflow, without FTZ/DAZ.

`runtime_sector_thermal.py` now executes the thermal phases on explicit ten-cell
DepthState inputs and nine prepared materials. It returns sequential gas change,
sector50, cleared58, timer/history arrays, convection/radiation coefficients,
and stage traces. Seven analytic tests exercise boundary exchange, snapshot
semantics, disabled behavior, first-sidewall convection, radiation grouping,
and history temperature selection. Removed mass/inertia18..48 and caller gas
Cp preparation remain outside this module. The bounded native comparison below
validates one captured sector update.

## Native single-step checkpoint

The subsequent captured R1 comparison validates sector2, cells18..27, with
thermal and wear enabled: all450 temperatures across90 states match exactly,
including both sidewalls and the tenth boundary cell. All70 tread timers and
history coordinates,90 thicknesses/reciprocals,360 transfer coefficients and
sector50 also match exactly. These cells are outside the union of pre/post
active contacts, excluding later989870 mutations. This establishes this actual
sector update, not complete runtime or standalone pow parity over all inputs.

CLI: `tyres/tools/compare_native_sector_thermal.py BEFORE AFTER --output REPORT`.
Native pair under `tyres/output/reconstruction/r1-native-sector-cp-{before,after}-20261122/qsa-snapshot.json`.
Before SHA256:4272137331107e6d26b3d109fbf7249a61b5be09bff78d5334f94035ee169402.
After SHA256:4e0fa97453f6846fb7120260f1ca14a2bb3d4965b4cd11ca2ee42dcb11d1ba7c.
Report: `tyres/output/reconstruction/r1-sector-thermal-comparison.json`.
Cp vector is dereferenced, with16-byte (x,inverseStep) axis records and double
values; four float32 boundary policies follow the axis vector header. Here
Cp=720.8946853984364 and gasFactor=0.018114678652173064. Gas output itself is
not compared because later9894d0 changes it. Comparator checks pair identity,
stable flags/controller, exact phase, unique full grid and nonempty oracle set.
