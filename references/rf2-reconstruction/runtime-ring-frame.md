# Ring mass-center and integration caller

2026-11-23; local Mod Mode 1409ac770 ASM 1409acd39..1409ad080,
retained under `tyres/output/reconstruction/modmode-runtime/0x1409ac770.asm`.
Source hash and analysis provenance are in `modmode-evidence-index.json`.

After 988a30 coupling, runtime13d2 gates the entire tail. Disabled means no
tail changes. Enabled reads eight sector first moments at sector20/28/30,
sector base400 and stride60 hexadecimal. Accumulate negative moments in sector
order, then multiply by runtime e68 inverse mass. X starts with sign-bit
negation of sector0; Y and Z start with subtraction from positive zero.
These are local mass-center offsets, transformed by orientation ea0..ee0 with
each row's Y product plus X product, then Z product.

Subtract oldWorldOffset cross currentForce from torque f38/f40/f48, before
adding mass e18 times external acceleration (caller argument7) to force
e20/e28/e30. Call ab3d40 and ab3790 with the same dt. Recompute world offset
using the updated orientation, then each position becomes
`(oldWorldOffset-newWorldOffset)+integratedPosition`.
No velocity correction accompanies this final position-frame adjustment.
Mass and inverse mass are separately provided native fields, not reconstructed
reciprocals. Earlier lookup, collision, thermal, gas and coupling phases remain
the caller's responsibility.

Implementation `tyres/reconstruction/runtime_ring_frame.py` connects the two
rigid primitives with this exact tail. Five analytic tests cover disabled
behavior, acceleration, lever sign and ordering, preservation of world mass
center under rotation, and shape rejection. The tail itself has no native
entry/leave comparison yet; native 35/35 comparisons apply to the nested
impulse/drift phases only at that initial analytic checkpoint. The subsequent
caller capture below now validates the connected observed tail too.

## Prepared bounded capture

`tyres/tools/capture_ring_frame_phase.py` and its separate JS/Node bridge are
prepared for explicit execution only. Enter hook is 9acd39 before the enabled
flag check; leave hook is 9ad088 after the last position store at9ad080. Both
require the source/profile-gated RDI runtime and the same thread/RBP frame.
The prologue sets RBP=entryRSP-47hex; argument7 is at RBP+7f, exactly as
9acf53 loads it. Only its three acceleration doubles are read, together with
eight named sector moment triples, mass e18, flag13d2 and the rigid fields.
The enabled branch is required. The third hook atab37fe observes actual dt
from the native ab3790 stack spill, checked against the idle controller.
All hooks unload/detach in the bridge finally block. Interceptor changes code
and timing; capture is not described as noninstrumented observation.
Five mock decoder tests and both JS syntax checks pass. No capture was executed
while preparing these tools.

## Native connected-tail comparison

The parent executed the capture, with cleanup, into
`tyres/output/reconstruction/r1-native-ring-frame-20261123`.
`compare_native_ring_frame.py` freshly decodes raw bytes, binds their SHA-256
to the manifest, checks source/TGM/runtime/hook/dt identities and unchanged
tail inputs, then compares all shaped finite outputs. Result: **41/41 scalars
exact**, comprising 35 rigid-state values plus three forces and three torques.
No model correction was needed. The mass-center offset is nonzero and changes
under rotation. Captured external acceleration is zero, so its nonzero branch
remains analytically tested rather than numerically established by this pair.
dt is 0.0004166666666666667. Report:
`tyres/output/reconstruction/r1-native-ring-frame-comparison.json`.
An offline rerun on 2026-11-29 again matched all 41 scalars exactly; its compact
tracked report is `references/rf2-reconstruction/r1-native-ring-frame-comparison.json`.
All 14 targeted frame implementation, capture-decoder and comparator tests pass.

- Entry SHA-256: `fca63cbc08c81a06f8d1a81cb441efe951a69a00d13908aa19ae7e65cb71ea4c`
- Leave SHA-256: `b2041756b8b9e95234c6aa2d9679ba7359ced34dac8778fb6c195f04e6fa4c33`

Four comparator tests cover fresh decoding despite untrusted predecoded JSON,
raw-byte tampering, dt mismatch and hook-address mismatch. This comparison
starts after coupling and does not validate upstream force production within
the same invocation or unobserved general-angle trigonometric branches.
