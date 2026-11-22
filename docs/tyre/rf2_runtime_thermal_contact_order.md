# Bounded thermal/wear caller ordering

`runtime_thermal_contact.py` connects the two native depth helpers in the two
proven phases surrounding a bristle update in140989870. It does not place the
bristle update itself, contact creation or the complete runtime thermal loop.
Unknown producers retain native local/offset labels and all coefficients are
explicit. Runtime flags13d0 and13d1 correspond to thermal and wear enablement.

Before the bristle update, the normal diagnostic adds prepared force times
local1898 regardless of thermal enablement. With thermal enabled, multiply
that product by full dt, add its M110/M118 portions to T0/T3, and save T4.
Run depth transfer with **dt*0.5**, then decrement state+28 by the same half
timestep. For positive pre-area effective load only, add prepared exchange
coefficient times(dt*0.5) times(temperature1780−savedT4) timesM150 to T4.
Critically, savedT4 precedes the depth-transfer update. The local temperature
producer is not silently renamed ambient gas or road temperature in the API.

After the bristle update, scale its sliding power by the explicit surface
energy multiplier. Positive sliding power enters a32-entry abrasion table:
compute `(coordinate-a48)*a50`, truncate to integer, clamp index to0..30, but
retain the unbounded fractional remainder. Interpolate A, set Q=A*power,
report abrasion-rate increment M50*Q, and request removal `(Q*dt)*M50`.
The diagnostic is computed even when wear is disabled. If wear is enabled,
call0b2210 before thermal heating and update the native wear-grip table using
remaining thickness. This second table has no invented index clamp; invalid
prepared ranges are rejected.

Thermal enablement then adds slidingPower*dt*M100 to T4. Finally it adds
dampingPower*dt*M110 andM118 to T0/T3 even when sliding power is nonpositive.
Wear enablement and thermal enablement are independent. Results expose the
phase states, scaled power, abrasion diagnostic, requested/used removal,
table index/fraction and wear grip. External aggregate accumulators remain
caller-owned; this API returns increments instead of inventing initial values.

Four tests cover all four flag combinations, saved-temperature semantics,
half-step timing, negative abrasion coordinate extrapolation, ordered wear
before heat, and damping heating without sliding. Native callback/trajectory
comparison remains outstanding. No energy conservation claim is made across
externally supplied heat sources or material removal.

Evidence: retained140989870.c lines1045..1064 and1414..1454; assembly98ba82..
98bb17 and98ce41..98cf28. Associated source hashes are recorded in
`references/rf2-reconstruction/runtime_bristle_trial_sources.json`; helper
hashes are in runtime_heat_wear_sources.json. Binary-specific helper formulas
are additionally documented in runtime-heat-wear.md under references.
