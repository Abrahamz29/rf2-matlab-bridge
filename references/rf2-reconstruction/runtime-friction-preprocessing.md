# Runtime contact coefficient preprocessing

Source: authorized ModMode analysis hybrid, function `140989870`, retrieved
2026-11-22. Local C and assembly are under
`tyres/output/reconstruction/modmode-runtime/0x140989870.*`; immutable bundle
and binary hashes are indexed in `modmode-evidence-index.json`.
This is a prepared-input reconstruction: several terrain/scalar producers
remain unidentified. Offset names below are authoritative; physical labels
are provisional until their source parameter assignments are traced.

## Curve evaluation

Each curve has nine used doubles within a 0x60-byte block: split, lowX,
lowY, lowC2, lowC3, highX, highY, highC2, highC3. Below split choose the low
branch, otherwise high. Clamp below lowX / above highX to the corresponding
Y. Within the branch set t=x-X and evaluate `(t*C3+C2)*(t*t)+Y`.
Assembly computes t squared separately; the decompiler's left-associated
`...*t*t` is not a rounding-faithful translation.
Runtime blocks 0x838 use temperature; 0x898, 0x8f8 and 0x958 use the
log-speed/WLF coordinate saved at contact+0x100. Its exact 64-entry float32
table is in `runtime-logspeed-table.json`.

## History and effective load

Let S=curve838(T), K=curve898(logCoordinate), material M denote the selected
0x1cf8-byte descriptor, and Astatic/Akinetic the prepared adhesion scales.
The current history is promoted from contact+0xb8+4*j float32.

- State 0: reset stored history to zero and compute provisional history
  `staticRelax*0.5*(S*M[0x1c0]+M[0x1b8])*Astatic`.
- State 1: `h += ((S*M[0x1c0]+M[0x1b8])*Astatic-h)*staticRelax`.
- State 2: `h += ((K*M[0x1d0]+M[0x1c8])*Akinetic-h)*kineticRelax`.

Effective load starts as `max(normalLoad-h,0)` and is subsequently multiplied
by the prepared contact area weight (`local_15a8[1]`). When history exceeds
normal load the native code also zeros intermediate normal/load-heating
quantities; reproducing only the clamp is insufficient for the thermal path.
The subsequent bristle transition can update history again; see
`runtime-bristle-evidence.md`.

## Pressure factor (ASM 14098bb24..14098bb96)

Set x=`effectiveLoad*2*M[0x50]`. The bin comes from CVTSD2SI of
`double(runtime.float[0x7c8])*x`, respecting MXCSR rounding (normally nearest,
ties even), followed by an unsigned comparison with 7. It is not truncation.
Set xf=float32(x). For bins 0..6, take four float32 coefficients at
`runtime+0x758+0x10*bin`, and evaluate `((xf*c0+c1)*xf+c2)*xf+c3` with
individual MULSS/ADDSS rounding. Otherwise evaluate float32
`runtime.float[0x7cc]/(xf+runtime.float[0x7d0])`.

## Final static and kinetic coefficients

Let B be the prepared multiplicative grip factor before pressure correction,
P the pressure factor promoted to double, and G=B*P. Let a=`local_1748`,
b=`local_17f0`, c=`local_1640`, d=`local_15e0`; terrain floats are addressed
relative to the terrain descriptor at `*(local_1858+8)`.

```
base = a*G*S
mix = (terrain18*c*curve8f8(log)
       + terrain14*K*b
       + d*curve958(log)*terrain1c)*G - base
muStatic  = surfaceStatic*mix + base
muKinetic = surfaceKinetic*mix + base
```

Surface factors come from runtime+0x9a0+0x18*surfaceIndex (static), +0x9a8
(kinetic), +0x9b0 (sliding-energy multiplier). For surfaceIndex zero with
nonzero `local_17e0`, native code interpolates each factor from entry zero to
entry one using that scalar. No additional coefficient clamp appears here.
Native names/units of a,b,c,d and all B producers remain to be proven.
