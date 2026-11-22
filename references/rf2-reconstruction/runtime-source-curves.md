# Native friction curve construction

Source: authorized ModMode hybrid `1400b2480` C/ASM and `1409ae430` ASM,
2026-11-22; exports in `tyres/output/reconstruction/modmode-runtime`.

Six input doubles `(x0,y0,xmid,ymid,x1,y1)` become nine stored doubles:
`(xmid,x0,y0,a0,b0,x1,y1,a1,b1)`. For each side use
`d=xmid-xEndpoint`, `dy=ymid-yEndpoint`, `a=(dy*3)/(d*d)`,
`b=(dy*-2)/((d*d)*d)`. If d is zero, write both coefficients as zero.
ASM `0b24cf..24f6` and `0b2537..2568` confirm operation grouping. The
UCOMISD/JNZ branch also takes the zero branch for unordered differences;
finite source values should be required by a source adapter.

Initializer curve evaluation uses `((b*delta+a)*(delta*delta))+y`, not
successive multiplication of the polynomial by delta twice. See
`9b0ffa..9b101b`. Preserve endpoint/split branch semantics in the evaluator.

Material adhesion fields, with A the proven descriptor area, q the third
DiffusiveAdhesion input, s its second input and C the associated temperature
curve evaluated at its split, are `1b8=-(((1-q)*A)*s)` and
`1c0=-((q*A)*(s/C))` for static adhesion. Sliding uses analogous `1c8/1d0`.
ASM `9b1030..9b10af` confirms multiplication grouping and final XOR sign.
The first input separately controls the already documented relaxation rate.
