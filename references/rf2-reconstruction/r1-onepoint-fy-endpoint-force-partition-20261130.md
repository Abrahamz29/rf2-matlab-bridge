# One-point R1 Fy endpoint force partition

Local read-only calculation, 2026-11-30, from the stopped native QSA snapshot
`tyres/output/reconstruction/r1-onepoint-fy-stopped-20261130.json/qsa-snapshot.json`
(SHA-256 `ca9171950f8c407e07839bec7a808fc9a7f73e0df5ebdba044d167649cfe4dc5`).
The exact source, condition, dimensions, and idle-state limitation are in
`r1-onepoint-fy-stopped-20261130.md`.

`tyres/reconstruction/qsa_pressure.py:anchor_force` implements the observed
native positional-tether contribution. I evaluated it from each captured
endpoint position, inner/outer profile geometry, 850 MN/m stiffness, and
section angle using the source-reconstructed CRT trigonometric path. This is a
**calculated contribution**, not a separately captured native stage vector.
The corresponding decompiled ModMode loop is in
`tyres/output/reconstruction/modmode-runtime/0x1400b82e0.c` (the `pdVar16[0x19]`
branch); its subsequent plane branch stores zero at state `+0x90` when the
penetration depth is nonpositive.
The 420 outer endpoint nodes all have zero stored plane-penalty magnitude, so
the peak below has no indicated final plane correction.

At the largest residual, state index 26357 (section 190, outer layer, node 68):

| Force vector | X (N) | Y (N) | Z (N) |
| --- | ---: | ---: | ---: |
| Captured final | -67.32334267 | +54.72822761 | -39.11183602 |
| Calculated tether | +65.33393496 | -54.25153198 | +38.78689114 |
| Final minus tether | -132.65727763 | +108.97975959 | -77.89872716 |

Across all 840 inner/outer endpoint nodes, the maximum norm is 95.1701 N in
the captured final force, 93.5521 N in the calculated tether, and 188.528 N
in final-minus-tether. The corresponding mean norms are 4.72987 N for final
and 92.8212 N for final-minus-tether. The force is therefore the residual of
large opposing terms at these endpoints. Removing the tether would *increase*
this snapshot's endpoint imbalance; its stiffness alone does not explain the
nonconvergence.

This partition identifies a concrete, falsifiable next native measurement:
on the same Fy test and step, capture the endpoint force immediately before
and after the native anchor loop, together with its position, geometry and
plane magnitude. If the difference matches the calculated tether bitwise,
the unresolved part is upstream (bulk, links, pressure, initial/feedback) or
the time evolution of the opposing terms. If it does not, the tether formula
or captured controls need revision. Repeat at several bounded step barriers
to identify which term's oscillation grows first. A single stopped state
cannot establish the first divergent step or a final converged matrix.
