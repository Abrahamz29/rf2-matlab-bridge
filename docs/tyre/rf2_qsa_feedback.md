# Native load feedback and automatic patch width

`tyres/reconstruction/qsa_feedback.py` reconstructs ModMode `0x140991540`.
The function prepares the two patch loads and width consumed by
`qsa_initial_forces.py`; it is not a complete equilibrium solver.

Inputs retain native meanings: solver+98/+a0 are X/Z position targets,
+b8/+c0 patch X/Z forces, +b0 width, +88 plane offset. First update X force
if target X is nonzero, then update Z force if target Z is nonzero:
`(target - weighted_position) * 10000000 - weighted_velocity * 2500`.
A zero target preserves the existing force. Four mean helpers select only
the first sector's outer-layer nodes whose original geometry Y is strictly
below `0.95 * min(0, all geometry Y)`. Products and sums follow profile order.
The denominator is the selected mass. Native unguarded zero division is
retained as NaN rather than replaced with a zero mean.

After both force updates, if either force is nonzero and width is nonpositive,
automatic width is recomputed. The squared reference radius is the maximum
geometry-Y square among inclusive profile indices floor(3N/7)..floor(4N/7).
With radius R, compute `1 - ((-R - plane_offset) * 0.41) / -R`, apply the
native lower/upper comparison branches to clamp to [0,1], take acos, multiply
by `2 * sections * 0.15915494309189535`, clamp with the native order to at
least 2 then at most sections/4, and store its negative. Negative width marks
the automatic mode and is recalculated on subsequent calls.

The acos helper `0x14055d75c` is confirmed by its endpoint and series behavior.
`native_acos_unit_interval` transcribes its positive-domain rational polynomial,
square-root reduction, and truncation of the root's low 32 bits. Only [0,1]
is needed here; native CRT error callbacks and exception-status flags are not
implemented. Optional `angle_function` permits an independent numeric comparison.

Local evidence under `tyres/output/reconstruction/modmode-runtime/`:
`0x140991540.c`, `0x1409a5260.c` (mean X), `0x1409a5160.c` (mean Z),
`0x140997250.c` (mean Vx), `0x140997150.c` (mean Vz), `0x14055d75c.c`.
Inspected 2026-11-22. Input validation is an explicit offline wrapper policy;
native pointer validation is not claimed.

Validation: `python -m unittest tyres.tools.test_qsa_feedback` passes six tests
covering selected sector/layer, equality exclusion, feedback arithmetic, zero
targets, force-update/width ordering, radius window, width limits/recomputation,
degenerate NaN propagation, and acos branch boundaries. This is static-code
and analytical validation; a live executable parity test remains outstanding.
