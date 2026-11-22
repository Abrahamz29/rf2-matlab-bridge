# Five-temperature exchange and wear-depth update

Evidence: ModMode hybrid functions `1400b2380`, `1400b2210`, caller
`140989870`; retrieved 2026-11-22. Binary hashes and immutable evidence bundle
are in `modmode-evidence-index.json`. C and assembly files use these addresses
under `tyres/output/reconstruction/modmode-runtime/`.

S denotes a contact-state address, M its material descriptor. All following
fields are double. Temperatures T0..T4 occupy S+0,8,10,18,20 (hex). Remaining
thickness is S+30; its cached inverse S+38; depth-dependent exchange factors
S+40,48,50,58. Physical naming of individual five depths awaits constructor
mapping; their order and equations are directly observed.

## Exchange helper 0b2380

The third argument is a supplied time increment in XMM2. Compute all four
`qi=(T[i+1]-T[i])*dt` from the original five temperatures, then:

```
T0 = q0*M178 + T0
T1 = (T1-q0*S40) + q1*S48
T2 = (T2-q1*S50) + q2*S58
T3 = (T3-q2*M1a0) + q3*M1a8
T4 = T4-q3*M1b0
```

These are explicit Euler transfers, not sequentially recomputed gradients.
Unweighted temperature sum need not be conserved. A weighted energy sum is
conserved by each interface only if its two capacity-times-rate products
agree. The helper itself neither enforces that relation nor limits dt.

## Wear helper 0b2210

Let w be the requested removed depth (third argument XMM2). Native MINSD
operations set `w=min(w,S30)` followed by `w=min(w,M88)`; no lower clamp.
Use original T1,T2,T3,T4 and original cached inverse S38:

```
T4 = (w*M90)*(oldT3-oldT4)+oldT4
T3 = (w*M80)*(oldT2-oldT3)+oldT3
T2 = (T1-oldT2)*(w*oldS38)+oldT2
S30 = S30-w
S38 = 1/(S30+1.1754943508222875e-38)
S40 = min(23.4375,S38*M180)
S48 = min(23.4375,(S38*S38)*M188)
S50 = min(23.4375,(S38*S38)*M190)
S58 = min(23.4375,S38*M198)
```

ASM `1400b22b0..1400b22d3` proves the grouping `(T1-oldT2)*(w*oldS38)`;
the decompiler presents a differently associated product. T0,T1 are unchanged.
Only positive physical inputs should be assumed by a high-level wrapper;
that is a wrapper constraint, not a clamp inferred from native code.

## Observed caller order

In each bristle pass of 989870, runtime byte+13d0 gates thermal writes.
Prepared normal/damping heat first increments T0 and T3 via M110/M118.
Call at `14098ba95` exchanges heat with **dt*0.5**; S28 is reduced by that
half interval, then a gas-side update affects T4 using its saved pre-exchange
temperature. Bristle force/state evaluation follows.

Positive sliding power enters an abrasion table interpolation and accumulates
runtime+13f0 even when wear updates are disabled. Byte+13d1 gates the wear
helper at `14098ce92`. When enabled it precedes the remaining heat writes:
sliding heat into T4 via M100, then damping heat into T0/T3 via M110/M118.
After wear, a separate runtime+c68 table updates the wear-grip factor S+f8.
The full thermal/abrasion producers and all table boundary policies remain
outside these two bounded helpers.

### Prepared caller equations

Pre-bristle normal heat uses `E=(normalPower*area)*dt`; when heat is enabled,
T0+=E*M110 and T3+=E*M118. The normal-power accumulator receives
normalPower*area regardless of the heat flag. Save T4, exchange with dt*0.5,
decrement S28 by dt*0.5. For positive effective load before area weighting:
`G=((L*M158+runtime7e0)+a*runtime7e8)+b*runtime7f0`, and
`T4+=((G*(dt*0.5))*(gasTemperature-savedT4))*M150`.
Here a=local1650, b=local17e0, gasTemperature=local1780 are prepared inputs;
the saved temperature predates exchange, rather than its updated result.

Post-bristle, let P be the already surface-scaled sliding power. For P>0 set
`x=(abrasionCoordinate-runtimea48)*runtimea50`, truncate x toward zero and
clamp only the table index i to 0..30. The interpolation fraction x-i remains
unclamped, so endpoint extrapolation is possible. With the 32 doubles at
runtime+a58, `A=(table[i+1]-table[i])*(x-i)+table[i]`, `Q=A*P`.
Accumulate abrasion rate `M50*Q` regardless of wear enable. Requested removed
depth is **(Q*dt)*M50**, which the wear helper then clips. When heat is enabled,
add `(P*dt)*M100` to T4. Finally add `(dampingPower*dt)*M110` to T0 and the
same energy times M118 to T3, also when P<=0. No extra half exchange occurs
in this post-bristle segment. The contact kernel repeats its bristle loop.
