# Measured route to a positive projected bristle depth

2026-11-29, offline only. Current evidence is the20-contact no-op diagnosis
and retained tTool UI/PE artifacts. No process attachment or UI action.

At the latest contacts-enter geometry, ring centerY is0.295m. The largest of
the40actual bristle depths (samples0/1, excluding diagnostic sample2) is
-0.0061692843425451005m. These are conditional depths because the current
profile52/material68 extension has not yet been captured. With unchanged
geometry and contact normal(0,1,0), lowering the center bydelta increases each
projected depth bydelta. A measured initial target for one positive bristle is
therefore delta≈0.007169284m, giving+0.001m and centerY≈0.287830716m.
This is not a force target or an assertion of exact live equivalence.

## Native Deflection mapping

UI registration7e36e0 names Realtime Deflection(m), setter7e9380/getter7e93a0.
Read-only PE byte inspection confirms the getter:

```
7e93a0  f2 0f 10 42 58          movsd xmm0,[rdx+58]
7e93a5  f2 0f 5c 82 e8 00 00 00 subsd xmm0,[rdx+e8]
7e93ad  f2 0f 11 01             movsd [rcx],xmm0
```

Setter7e9380 loads the supplied double intoXMM1, moves user-data pointerRDX
toRCX and jumps7e22a0. Its prefix loads controller58 intoXMM3, subtractsXMM1
and writes controllere8. Thus the setter directly requests vertical coordinate
`controller58 - requestedDeflection`; getter displays the reverse difference.
NominalRadius getter7e9400 reads controller58 (UI registration in7e36e0).
Only this prefix was checked; subsequent initialization/dirty-flag side effects
are not fully reconstructed and may rebuild runtime state/history.

Artifact: `tyres/output/reconstruction/modmode-runtime/modmode.analysis.pe`,
SHA256 `f691415989272ff52276cfda631dd4cb81d723d6a6d6c3abac9768f8c95f55fa`.
Bytes were located through the PE section RVA mapping, not executed.

## Bounded parent/UI experiment

1. Capture exact contacts-enter profile52/material68 using the prepared option
   before treating the negative-depth margin as definitive. Read UI Nominal
   Radius, Deflection and Goal Load; keep physics/automation off.
2. If the exact maximum bristle depth remains near-6.17mm, increase the current
   Realtime Deflection by about7.17mm, or set it to displayedNominalRadius minus
   targetY0.28783m. Do not substitute QSA Surface Height or an assumed nominal
   radius. Record/read back the actual value.
3. Perform a single observed bootstrap timestep. Measure actual ring center,
   profile and projected depths from the new gated snapshot/boundary capture.
   Accept success only if an actual sample0/1 depth is positive and the next
   contacts-leave establishes a nonzero packed bristle state or nonzero load.
4. If geometry remains outside the surface, compute a new correction from the
   measured depth, not from elapsed simulation time. If the setter changes
   other inputs or the requested coordinate is not reached, stop and document
   that discrepancy instead of blindly increasing deflection.
5. Arm the final connected capture only after preflight finds established
   bristles. Maintain the same TGM, pressure, temperature, velocity and camber.
   A Goal Load controller can counteract a coordinate request; its getter and
   setter callbacks are known but its behavior must be observed before mixing
   load-control and deflection-control experiments.

The expected center≈0.28783m is close to, but distinct from, the historical
loaded referenceY0.282894m. That prior run supports feasibility, not an exact
reproduction recipe. Start with the smaller measured penetration target; do
not jump directly to the larger historical deflection or claim a target force.
