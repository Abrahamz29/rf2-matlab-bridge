# QSA six-property material interpolation

`tyres/reconstruction/qsa_material.py` implements Dedicated `0x140091f50`, with
native axis search `0x140093cd0` reused through `lookup_runtime.Axis`.
Source: `tyres/output/reconstruction/0x140091f50.c` and call sites in
`0x1404f0350.c`. Binary identity remains the Dedicated evidence index identity.

The native material object has a temperature axis and a parallel vector of
0x30-byte records: six doubles per temperature. Given intervali and fractiont,
each output is `(next-current)*t+current` in double arithmetic. A single row
copies six doubles directly; an empty table returns six zeros. The wrapper
retains interval/fraction as observable intermediates. It rejects malformed or
nonfinite inputs; it does not replace native behavior with a fitted constitutive
model. Extrapolation factors/limits are explicit, with documented clamp defaults.

## Verified call-site mapping

In0x1404f0350 the ply vector is node+0xd0..0xd8 with records of0x58 bytes.
For each record, `pdVar13+3` is the axis object and `pdVar13+8` is the property
vector descriptor. The helper is invoked first at bit pattern
0x4072a26666666666 (=298.15K), producing six doubles at local_248..local_220;
it is invoked again at state+0x60, producing six doubles at
local_2a0..local_278. Both arrays are passed to0x1404f5c10 while angular weights
and connection flags distribute the ply contribution across link directions.

Later bulk-cell preparation invokes the same helper on node+0x20 (axis) and
node+0x48 (property vector), at298.15K and state+0x60. Adjacent-node property0
is averaged at each temperature. The reference/current average ratio is raised
to1/3 (or uses1 if current average is zero) and passed into element setup.
The contact-stiffness branch uses node+0x80/+0xa8, state+0x60 and output1.
These offsets distinguish material tables without assigning unsupported physical
names to their six fields in this primitive.

The parser's original material property order must be retained. This module
accepts seven-column source rows `(temperature, six properties)` and never swaps
columns based on magnitude. Conversion from those properties to ply stiffness,
bulk mechanics, heat conduction or nodal mass remains separate work.

Five tests verify all six interpolated fields, empty/single cases, default clamps,
explicit extrapolation, the298.15K reference/current pair and invalid inputs.
No dynamic original-process material comparison has yet been performed.
