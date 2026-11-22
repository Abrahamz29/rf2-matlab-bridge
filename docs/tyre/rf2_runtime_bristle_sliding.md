# Prepared sliding continuation

`runtime_bristle_sliding.py` extends the prepared sticking trial using retained
ModMode140989870 C and assembly. It implements failed-stick entry1→2,
continuing state2, and direction reversal2→1. Coefficients, effective loads,
basis vectors and velocity history remain explicit native-prepared inputs.

The speed input is float32 of `(v0*v0+FLT_MIN)+v1*v1`. RSQRTSS at98c0fa/98c2e6
produces an approximate float32 reciprocal square root. Native code flips its
float32 sign, converts to double, then multiplies kinetic coefficient and
effective load. The module therefore requires an injected `rsqrtss` callable;
it never substitutes1/sqrt. Initial PATH discovery found no compiler; a GCC
installation was subsequently located under GNU Octave10.1.0 for a separate
native SSE backend. This module retains callback injection. Its tests use an
explicitly labelled deterministic test double,
and do not validate hardware reciprocal-root accuracy or cross-CPU bit parity.

Kinetic tangent force is velocity times that negative scale. Anchor is rewritten
from force times native inverse springs using T0+N*0+T1+point addition order.
For existing sliding, `v1*history1+v0*history0>0` retains state2, updates history
and computes `-(v1*f1+v0*f0)` sliding power. A nonpositive dot selects state1,
retains old direction history and recomputes spring-minus-damping trial force.
Only a strictly exceeded static capacity clamps its magnitude; equality does
not clamp. Native keeps the first kinetic anchor if unclamped; clamping causes
another anchor rewrite. Torque uses the final anchor minus ring center.

The prepared history helper evaluates
`target=(material_input*slope+intercept)*adhesion_scale`, blends current history
halfway toward the stored float32 history, then applies `(relaxation*0.5)` to
the remaining target difference. Effective load is max(0,normalLoad-newHistory).
The stored history is float32, but effective load uses the binary64 intermediate.
This helper does not assign an unproven physical meaning or units to history h.

New sliding and reversal do not add continuing-slide power. Native damping
power from a failed sticking trial is retained separately; the surrounding
consumer later scales sliding power by prepared local1938 before aggregation.
The module exposes unscaled power and does not invent that upstream scale.
It does not pack the two-bristle contact state byte or implement state0 contact
creation/deletion. Negative preprocessed loads are rejected; zero kinetic load
is valid after the native clamp. Earlier force-branch admission remains the
caller responsibility.

Four tests cover force/anchor/power, reversal equality versus strict clamp,
history retention, new-slide power, primitive-contract admission and history
blending. Source hashes are in
`references/rf2-reconstruction/runtime_bristle_trial_sources.json`, shared with
the preceding state1 trial. An actual native contact trajectory remains
required before claiming a complete bristle law.

## Local hardware primitive

`tyres/reconstruction/native_sse.py` supplies `load_rsqrtss(path)` for the
locally compiled helper in `tyres/tools/native/rf2_sse.c`. The existing Octave
MinGW compiler builds the DLL; no compiler installation is needed. Disassembly
is checked for a direct scalar `rsqrtss` instruction and no helper call.
The DLL stays in ignored generated output. Its source, compiler and binary
hashes and finite samples are recorded in
`references/rf2-reconstruction/native_sse_build_20261122.json`.

Build with `python tyres/tools/build_rf2_sse.py --compiler "C:/Program Files/GNU Octave/Octave-10.1.0/mingw64/bin/gcc.exe" --out tyres/output/reconstruction/native/rf2_sse.dll`.
The builder refuses to overwrite an existing binary; choose another output
for a new build. `python -m unittest tyres.tools.test_native_sse` runs two
actual-hardware checks, including the prepared sliding continuation. These
checks establish executable instruction integration, not parity with a native
game contact trace or identical approximation on every CPU architecture.
