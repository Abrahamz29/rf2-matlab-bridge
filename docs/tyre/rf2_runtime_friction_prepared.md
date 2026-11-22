# Prepared pressure and friction coefficient mixing

`runtime_friction.py` implements three bounded989870 operations documented in
`references/rf2-reconstruction/runtime-friction-preprocessing.md`.

Pressure x is `effectiveLoad*2*material50`. Float32 runtime7c8 times binary64 x
is converted with default CVTSD2SI nearest-even rounding. The bin is compared
unsigned with7; negative bins and int32-overflow indefinite results take the
rational branch. Each of seven cubic rows contains four float32 coefficients,
evaluated with separate MULSS/ADDSS rounding using float32 x. The fallback
uses float32 numerator divided by float32(x+offset). All converted inputs,
signed/unsigned bin values, branch and rounded stages are returned.

The four prepared curve blocks838/898/8f8/958 use their nine proven doubles,
not a generic interpolation guess. Split equality selects the high branch;
low/high endpoint equality selects the constant value. Interior evaluation
forms t² separately, then `(t*c3+c2)*t²+y`. Temperature feeds838; the actual
LogSpeedResult.coordinate (or explicit coordinate) feeds898,8f8,958.

Mixing exposes all curve outputs, pressure-adjusted G, base, three mix terms,
mix and final static/kinetic coefficients. Unknown producers retain native
names local1748/17f0/1640/15e0 and preparedB. Terrain14/18/1c are rounded as
native float32 inputs. Surface factors are explicit already-prepared inputs;
surface-index interpolation remains external. No friction coefficient clamp
or inferred TGM mapping is added.

Four tests exercise nearest-even halfway cases, bin6/7 transition, unsigned
negative-bin fallback, finite int32 overflow, all six rounded cubic operations,
curve split/endpoints, the LogSpeedResult interface and analytic coefficient
mixing. NaN/nonfinite inputs, zero fallback denominator and non-default MXCSR
rounding modes are explicitly rejected. This is offline admission policy,
not a claim about native exceptional-state recovery. Actual native contact
state comparison remains necessary before a complete friction-law claim.

Source C/assembly hashes are shared with
`references/rf2-reconstruction/runtime_bristle_trial_sources.json`; the detailed
native formula reference identifies pressure instructions14098bb24..14098bb96.
